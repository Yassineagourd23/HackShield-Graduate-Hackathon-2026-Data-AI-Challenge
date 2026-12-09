"""Hybrid Legal RAG over insurance contract clauses (BM25 + Dense Semantic + Negation/Rule Matcher)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import numpy as np
from rank_bm25 import BM25Okapi

from app.config import settings
from app.schemas import EvidenceStore, RetrievedClause


_EMBEDDER: Any = None
_EMBEDDER_FAILED = False


def _get_dense_embedder():
    """Load multilingual sentence-transformer lazily; graceful lexical fallback if offline."""
    global _EMBEDDER, _EMBEDDER_FAILED
    if _EMBEDDER_FAILED:
        return None
    if _EMBEDDER is None:
        try:
            from sentence_transformers import SentenceTransformer

            _EMBEDDER = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")
        except Exception:
            _EMBEDDER_FAILED = True
            return None
    return _EMBEDDER


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-zA-Z0-9_-]+", text.lower())


class HybridContractRAG:
    """Section-aware legal RAG combining BM25, dense cosine similarity (RRF), and legal rule triggers."""

    def __init__(self, contract_path: Path | None = None, enable_dense: bool = True) -> None:
        self.contract_path = contract_path or (
            settings.synthetic_data_dir / "contracts" / "auto-policy-synthetic.md"
        )
        self.enable_dense = enable_dense
        self.clauses: dict[str, dict[str, str]] = {}
        self._clause_order: list[str] = []
        self._bm25: BM25Okapi | None = None
        self._dense_matrix: np.ndarray | None = None
        self._load_contract(self.contract_path)

    def _load_contract(self, path: Path) -> None:
        raw = path.read_text(encoding="utf-8")
        self.parse_markdown_contract(raw)

    def parse_markdown_contract(self, markdown_text: str) -> None:
        """Section-aware parser preserving clause IDs (C-01..C-XX), titles, and legal text."""
        self.clauses = {}
        self._clause_order = []
        pattern = re.compile(r"^##\s+Clause\s+(C-\d+)\s*[-—:]\s*(.+)$", re.M)
        matches = list(pattern.finditer(markdown_text))
        for i, m in enumerate(matches):
            cid = m.group(1).strip()
            title = m.group(2).strip()
            start = m.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(markdown_text)
            body = markdown_text[start:end].strip()
            self.clauses[cid] = {"clause_id": cid, "title": title, "text": body}
            self._clause_order.append(cid)

        corpus_tokens = [
            _tokenize(f"{self.clauses[cid]['clause_id']} {self.clauses[cid]['title']} {self.clauses[cid]['text']}")
            for cid in self._clause_order
        ]
        self._bm25 = BM25Okapi(corpus_tokens) if corpus_tokens else None
        self._dense_matrix = None  # computed lazily if dense enabled

    def _ensure_dense_index(self) -> np.ndarray | None:
        if not self.enable_dense or not self._clause_order:
            return None
        if self._dense_matrix is not None:
            return self._dense_matrix
        embedder = _get_dense_embedder()
        if embedder is None:
            return None
        docs = [
            f"{self.clauses[cid]['title']}: {self.clauses[cid]['text']}"
            for cid in self._clause_order
        ]
        vecs = embedder.encode(docs, normalize_embeddings=True, show_progress_bar=False)
        self._dense_matrix = np.asarray(vecs, dtype=np.float32)
        return self._dense_matrix

    def all_clause_ids(self) -> set[str]:
        return set(self.clauses.keys())

    def get_clause(self, clause_id: str) -> dict[str, str] | None:
        return self.clauses.get(clause_id)

    def retrieve(self, evidence_store: EvidenceStore, top_k: int = 5) -> list[RetrievedClause]:
        """Hybrid retrieval strictly from EvidenceStore (zero raw file access)."""
        if not self._clause_order:
            return []

        # Build query purely from structured EvidenceStore text & flags
        query_parts = [ev.claim for ev in evidence_store.evidences]
        query_parts.extend(evidence_store.consistency.issues)
        query_parts.extend(evidence_store.fraud.signals)
        query_text = " ".join(query_parts)

        # 1) Lexical BM25 scores
        bm25_scores = np.zeros(len(self._clause_order), dtype=np.float32)
        if self._bm25 is not None:
            raw_bm25 = np.asarray(self._bm25.get_scores(_tokenize(query_text)), dtype=np.float32)
            max_b = float(np.max(raw_bm25)) if len(raw_bm25) else 0.0
            if max_b > 0:
                bm25_scores = raw_bm25 / max_b

        # 2) Dense semantic similarity
        dense_scores = np.zeros(len(self._clause_order), dtype=np.float32)
        dense_index = self._ensure_dense_index()
        method_tag = "bm25_rules"
        if dense_index is not None:
            embedder = _get_dense_embedder()
            if embedder is not None:
                q_vec = embedder.encode([query_text], normalize_embeddings=True, show_progress_bar=False)[0]
                sims = np.dot(dense_index, q_vec)
                dense_scores = np.clip((sims + 1.0) / 2.0, 0.0, 1.0)
                method_tag = "hybrid_bm25_dense_rrf_rules"

        # 3) Reciprocal Rank Fusion (RRF)
        rrf_scores = np.zeros(len(self._clause_order), dtype=np.float32)
        for score_vec in (bm25_scores, dense_scores):
            if float(np.max(score_vec)) <= 0:
                continue
            ranks = np.argsort(-score_vec)
            for rank_pos, idx in enumerate(ranks, start=1):
                rrf_scores[idx] += 1.0 / (10.0 + rank_pos)
        if float(np.max(rrf_scores)) > 0:
            rrf_scores = rrf_scores / float(np.max(rrf_scores))

        # 4) Legal negation & condition booster (handles insurance exclusions/deductibles precisely)
        ev_map = evidence_store.evidence_map()
        form_details = ev_map.get("ev-form-incident-details")
        policy_ev = ev_map.get("ev-policy-coverage-status")
        incident_type = (
            str(form_details.attributes.get("incident_type", "collision")).lower()
            if form_details
            else "collision"
        )
        has_pdf_estimate = any(
            e.source_type == "pdf" and e.attributes.get("amount_eur") is not None
            for e in evidence_store.evidences
        )
        has_image_evidence = any(
            e.source_type == "image" and not e.attributes.get("low_quality")
            for e in evidence_store.evidences
        )
        has_fraud_or_conflict = (
            evidence_store.fraud.score >= settings.fraud_review_threshold
            or evidence_store.consistency.status == "inconsistent"
        )
        has_missing_evidence = (
            (not has_pdf_estimate and incident_type == "collision")
            or evidence_store.consistency.status == "ambiguous"
            or any(e.attributes.get("missing") or e.attributes.get("low_quality") for e in evidence_store.evidences)
        )
        in_dates = bool(policy_ev.attributes.get("incident_within_policy_dates", True)) if policy_ev else True
        has_collision_cov = bool(policy_ev.attributes.get("has_collision_coverage", True)) if policy_ev else True

        rule_boosts: dict[str, tuple[float, list[str]]] = {}
        # C-01: Collision damage
        if incident_type == "collision":
            signals = ["incident_type=collision"]
            if in_dates and has_collision_cov:
                signals.append("policy_active_with_collision_coverage")
            rule_boosts["C-01"] = (0.85, signals)

        # C-02: Mechanical failure exclusion
        if "mechanical" in incident_type or "engine" in (form_details.attributes.get("declared_zones", []) if form_details else []):
            rule_boosts["C-02"] = (1.0, ["incident_type=mechanical_failure", "exclusion_triggered"])

        # C-03: Evidence requirement (missing repair estimate or low quality)
        if has_missing_evidence or not has_image_evidence:
            signals = []
            if not has_pdf_estimate:
                signals.append("missing_repair_estimate")
            if not has_image_evidence:
                signals.append("missing_or_low_quality_image")
            if evidence_store.consistency.status == "ambiguous":
                signals.append("consistency_ambiguous")
            rule_boosts["C-03"] = (0.95 if not has_pdf_estimate else 0.70, signals)

        # C-04: Fraud review on material contradictions
        if has_fraud_or_conflict:
            rule_boosts["C-04"] = (
                1.0,
                [f"fraud_score={evidence_store.fraud.score:.2f}", f"consistency={evidence_store.consistency.status}"],
            )

        # C-05: Deductible when covered collision is complete & consistent
        if (
            incident_type == "collision"
            and in_dates
            and has_collision_cov
            and has_pdf_estimate
            and not has_fraud_or_conflict
        ):
            rule_boosts["C-05"] = (0.90, ["covered_collision_deductible_applicable"])

        results: list[RetrievedClause] = []
        for idx, cid in enumerate(self._clause_order):
            boost, matched_signals = rule_boosts.get(cid, (0.0, []))
            combined = 0.45 * float(rrf_scores[idx]) + 0.55 * boost
            clause = self.clauses[cid]
            results.append(
                RetrievedClause(
                    clause_id=cid,
                    title=clause["title"],
                    text=clause["text"],
                    score=round(min(1.0, combined), 4),
                    retrieval_method=method_tag,
                    matched_signals=matched_signals,
                )
            )

        results.sort(key=lambda c: c.score, reverse=True)
        return results[:top_k]

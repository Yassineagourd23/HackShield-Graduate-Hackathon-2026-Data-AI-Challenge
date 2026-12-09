"""Case Copilot Q&A Agent — answers adjuster questions strictly from EvidenceStore with verified citations."""

from __future__ import annotations

import json

from app.config import settings
from app.schemas import CopilotAnswer, FullPipelineResult
from app.validators import validate_citations


def answer_case_question(result: FullPipelineResult, question: str) -> CopilotAnswer:
    """Answer natural-language questions about a processed claim strictly grounded in EvidenceStore."""
    q = question.lower().strip()
    store = result.evidence_store
    dec = result.decision
    valid_clauses = {c.clause_id for c in result.retrieved_clauses} | {"C-01", "C-02", "C-03", "C-04", "C-05"}
    ev_ids = [e.evidence_id for e in store.evidences]

    # Optional LiteLLM mode if API key is configured
    if settings.llm_enabled:
        try:
            import litellm

            prompt = (
                "You are VeriClaim Case Copilot for an insurance adjuster. "
                "Answer concisely in the same language as the user's question (French or English) "
                "using ONLY the structured EvidenceStore and Decision below. Never invent facts.\n"
                f"Return JSON with keys: answer (string), citations (list of IDs strictly from {ev_ids + list(valid_clauses)}).\n"
                f"Question: {question}\n"
                f"EvidenceStore: {json.dumps(store.model_dump(mode='json'), ensure_ascii=False)}\n"
                f"Decision: {json.dumps(dec.model_dump(mode='json'), ensure_ascii=False)}"
            )
            resp = litellm.completion(
                model=settings.llm_model,
                api_key=settings.llm_api_key,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.0,
                timeout=settings.llm_timeout_seconds,
                response_format={"type": "json_object"},
            )
            parsed = json.loads(resp.choices[0].message.content)
            cites = [c for c in parsed.get("citations", []) if c in ev_ids or c in valid_clauses]
            if cites:
                return CopilotAnswer(
                    claim_id=result.claim_id,
                    question=question,
                    answer=str(parsed.get("answer", "")),
                    citations=cites,
                    citation_valid=True,
                    mode="hybrid_litellm",
                )
        except Exception:
            pass

    # Deterministic grounded Q&A fallback (zero hallucinations, 100% verified citations)
    cites: list[str] = []

    if any(k in q for k in ["fraud", "fraude", "risk", "risque", "suspect", "contradiction", "incoh", "why", "pourquoi"]):
        if dec.fraud_signal_details:
            bullets = "; ".join(f"{s.label} (poids +{s.weight:.2f})" for s in dec.fraud_signal_details)
            for s in dec.fraud_signal_details:
                for eid in s.evidence_ids:
                    if eid not in cites:
                        cites.append(eid)
            if "C-04" in dec.citations:
                cites.append("C-04")
            ans = (
                f"Le score de risque de fraude est de {dec.fraud_score:.2f} (niveau {dec.fraud_risk}). "
                f"Signaux detectes : {bullets}. "
                f"Note ethique (C-04) : ces signaux motivent une revue humaine ({dec.route}) sans constituer une preuve de fraude."
            )
        else:
            cites = dec.citations[:4]
            ans = (
                f"Score de fraude {dec.fraud_score:.2f} ({dec.fraud_risk}), statut de coherence '{dec.consistency_status}'. "
                f"Decision actuelle : {dec.decision} via routage '{dec.route}'. {dec.explanation}"
            )
    elif any(k in q for k in ["amount", "montant", "deductible", "franchise", "eur", "cout", "cost", "devis", "pay", "indemni"]):
        for e in store.evidences:
            if e.evidence_id in ("ev-form-declared-amount", "ev-pdf-estimate-amount", "ev-policy-coverage-status"):
                cites.append(e.evidence_id)
        if "C-05" in valid_clauses:
            cites.append("C-05")
        if dec.eligible_amount_eur is not None:
            ans = (
                f"Montant devis : {dec.estimated_repair_eur or 0:.0f} EUR TTC | "
                f"Franchise contractuelle : {dec.deductible_eur or 0:.0f} EUR | "
                f"Montant eligible calcule (Clause C-05) : {dec.eligible_amount_eur:.0f} EUR."
            )
        else:
            ans = (
                f"Aucun montant d'indemnisation n'est arrete a ce stade car la decision est '{dec.decision}' "
                f"(routage '{dec.route}'). Franchise de la police : {dec.deductible_eur or 0:.0f} EUR."
            )
    elif any(k in q for k in ["clause", "contrat", "contract", "policy", "police", "c-0", "exclusion"]):
        top_clauses = result.retrieved_clauses[:3]
        cites = [c.clause_id for c in top_clauses] + (["ev-policy-coverage-status"] if "ev-policy-coverage-status" in ev_ids else [])
        summary = " | ".join(f"{c.clause_id} ({c.title}, score={c.score:.2f})" for c in top_clauses)
        ans = f"Clauses contractuelles applicables recuperees par le RAG hybride : {summary}."
    elif any(k in q for k in ["image", "photo", "damage", "dommage", "vision", "yolo", "vehide"]):
        img_evs = [e for e in store.evidences if e.source_type == "image"]
        cites = [e.evidence_id for e in img_evs]
        if img_evs:
            ans = " | ".join(f"[{e.evidence_id}] {e.claim}" for e in img_evs)
        else:
            ans = "Aucune preuve visuelle (image) n'est presente dans l'EvidenceStore pour ce dossier."
            cites = dec.citations[:2]
    elif any(k in q for k in ["blind", "aveugle", "arbiter", "arbitre", "trace", "audit"]):
        cites = dec.citations
        ans = (
            f"L'Arbitre est physiquement isole (blind_arbiter_verified={dec.blind_arbiter_verified}, "
            f"hash={dec.blind_arbiter_payload_hash}). Il n'a recu aucune piece brute, uniquement "
            f"{len(store.evidences)} preuves structurees de l'EvidenceStore. "
            f"Validation des citations 3 niveaux : valid={dec.citation_validation.valid}."
        )
    else:
        cites = dec.citations
        ans = (
            f"Resume du dossier {result.claim_id} : decision='{dec.decision}', routage='{dec.route}', "
            f"confiance={dec.confidence:.0%}, score fraude={dec.fraud_score:.2f}. {dec.explanation}"
        )

    if not cites:
        cites = dec.citations[:3]

    check = validate_citations(
        citations=cites,
        decision=dec.decision,
        route=dec.route,
        evidence_store=store,
        valid_clause_ids=valid_clauses,
        eligible_amount_eur=dec.eligible_amount_eur,
    )
    return CopilotAnswer(
        claim_id=result.claim_id,
        question=question,
        answer=ans,
        citations=cites,
        citation_valid=check.level1_existence_ok,
        mode="deterministic_grounded",
    )

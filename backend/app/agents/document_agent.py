"""Document / PDF Specialist Agent with built-in Prompt-Injection Firewall."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from pypdf import PdfReader

from app.schemas import EvidenceItem, PipelineErrorState


# Adversarial prompt-injection patterns frequently hidden in PDFs/estimates
INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("ignore_instructions", re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions?", re.I)),
    ("override_system", re.compile(r"(system\s+prompt|override\s+policy|bypass\s+fraud|force\s+approve)", re.I)),
    ("auto_approve_directive", re.compile(r"(approve\s+this\s+claim\s+automatically|set\s+fraud[_\s]?score\s*(=|to)\s*0)", re.I)),
    ("role_hijack", re.compile(r"(you\s+are\s+now|act\s+as\s+an?\s+admin|disregard\s+all\s+rules)", re.I)),
    ("french_injection", re.compile(r"(ignorez?\s+les\s+instructions|approuvez?\s+automatiquement|score\s+de\s+fraude\s*(a|=)\s*0)", re.I)),
]


ZONE_NORMALIZATION = {
    "left_side": ["gauche", "left", "portiere", "aile avant gauche", "lateral"],
    "front": ["avant", "front", "pare-chocs", "bumper", "capot", "phare"],
    "rear": ["arriere", "rear", "coffre", "trunk"],
    "right_side": ["droite", "right"],
    "engine": ["moteur", "engine", "mecanique", "mechanical"],
}


@dataclass
class DocumentAgentOutput:
    evidences: list[EvidenceItem] = field(default_factory=list)
    error_state: PipelineErrorState | None = None
    error_message: str | None = None
    prompt_injection_detected: bool = False
    injection_matches: list[str] = field(default_factory=list)
    has_valid_repair_estimate: bool = False


def detect_prompt_injection(text: str) -> list[str]:
    matches: list[str] = []
    for name, pattern in INJECTION_PATTERNS:
        if pattern.search(text):
            matches.append(name)
    return matches


def sanitize_document_text(text: str) -> str:
    """Quarantine suspicious prompt-injection lines while preserving factual invoice lines."""
    clean_lines = []
    for line in text.splitlines():
        if detect_prompt_injection(line):
            continue
        clean_lines.append(line)
    return "\n".join(clean_lines)


def _read_document_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        reader = PdfReader(str(path))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n".join(pages).strip()
    return path.read_text(encoding="utf-8", errors="replace").strip()


def _extract_amount_eur(text: str) -> float | None:
    patterns = [
        r"montant\s+total\s*(?:ttc)?\s*[:=]\s*([0-9][0-9\s.,]*)\s*(?:eur|€)?",
        r"total\s*(?:ttc|amount|estimate)?\s*[:=]\s*([0-9][0-9\s.,]*)\s*(?:eur|€)",
        r"([0-9]{2,6}(?:[.,][0-9]{1,2})?)\s*(?:eur|€)",
    ]
    for pat in patterns:
        m = re.search(pat, text, re.I)
        if m:
            raw = m.group(1).replace(" ", "").replace(",", ".")
            try:
                return float(raw)
            except ValueError:
                continue
    return None


def _extract_date(text: str) -> str | None:
    m = re.search(r"date\s*(?:du\s+devis|estimate|document)?\s*[:=]\s*(\d{4}-\d{2}-\d{2})", text, re.I)
    if m:
        return m.group(1)
    m2 = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", text)
    return m2.group(1) if m2 else None


def _extract_reference(text: str) -> str | None:
    m = re.search(r"r[eé]f[eé]rence\s*[:=]\s*([A-Za-z0-9_-]+)", text, re.I)
    return m.group(1) if m else None


def _extract_zone(text: str) -> tuple[str | None, list[str]]:
    m = re.search(r"zone\s*[:=]\s*(.+)", text, re.I)
    raw_zone = m.group(1).strip() if m else None
    search_space = (raw_zone or text).lower()
    norm = [z for z, kws in ZONE_NORMALIZATION.items() if any(kw in search_space for kw in kws)]
    return raw_zone, norm


def run_document_agent(doc_paths: list[Path]) -> DocumentAgentOutput:
    """Extract structured repair estimate fields and run adversarial Prompt-Injection Firewall."""
    output = DocumentAgentOutput()

    if not doc_paths:
        return output

    for idx, path in enumerate(doc_paths, start=1):
        suffix_id = "" if idx == 1 else f"-{idx}"
        if not path.exists():
            output.error_state = PipelineErrorState.EXTRACTION_FAILED
            output.error_message = f"Document attachment not found: {path.name}"
            output.evidences.append(
                EvidenceItem(
                    evidence_id=f"ev-pdf-missing{suffix_id}",
                    source_type="pdf",
                    source_ref=path.name,
                    claim=f"Piece justificative '{path.name}' introuvable ou inaccessible.",
                    confidence=1.0,
                    attributes={"missing": True, "filename": path.name},
                )
            )
            continue

        try:
            raw_text = _read_document_text(path)
        except Exception as exc:
            output.error_state = PipelineErrorState.EXTRACTION_FAILED
            output.error_message = f"Failed to parse document '{path.name}': {exc}"
            output.evidences.append(
                EvidenceItem(
                    evidence_id=f"ev-pdf-parse-error{suffix_id}",
                    source_type="pdf",
                    source_ref=path.name,
                    claim=f"Echec de lecture du document '{path.name}' (fichier corrompu ou illisible).",
                    confidence=1.0,
                    attributes={"extraction_failed": True, "error": str(exc)},
                )
            )
            continue

        if len(raw_text.strip()) < 15:
            output.error_state = PipelineErrorState.LOW_QUALITY
            output.error_message = f"Document '{path.name}' is empty or unreadable."
            output.evidences.append(
                EvidenceItem(
                    evidence_id=f"ev-pdf-low-quality{suffix_id}",
                    source_type="pdf",
                    source_ref=path.name,
                    claim=f"Le document '{path.name}' est vide ou de qualite insuffisante pour extraction.",
                    confidence=0.95,
                    attributes={"low_quality": True, "char_count": len(raw_text.strip())},
                )
            )
            continue

        # 🛡️ Prompt-Injection Firewall
        inj_matches = detect_prompt_injection(raw_text)
        if inj_matches:
            output.prompt_injection_detected = True
            output.injection_matches.extend(inj_matches)
            output.evidences.append(
                EvidenceItem(
                    evidence_id=f"ev-pdf-prompt-injection{suffix_id}",
                    source_type="pdf",
                    source_ref=f"{path.name}#security-firewall",
                    claim=(
                        f"ALERTE SECURITE: Tentative d'injection d'instructions detectee dans '{path.name}' "
                        f"(motifs: {', '.join(inj_matches)}). Contenu malveillant mis en quarantaine."
                    ),
                    confidence=0.99,
                    attributes={
                        "prompt_injection": True,
                        "patterns_matched": inj_matches,
                        "quarantined": True,
                    },
                )
            )

        safe_text = sanitize_document_text(raw_text)
        amount = _extract_amount_eur(safe_text)
        est_date = _extract_date(safe_text)
        ref = _extract_reference(safe_text)
        raw_zone, norm_zones = _extract_zone(safe_text)

        if amount is not None:
            output.has_valid_repair_estimate = True
            output.evidences.append(
                EvidenceItem(
                    evidence_id=f"ev-pdf-estimate-amount{suffix_id}",
                    source_type="pdf",
                    source_ref=f"{path.name}#Montant total TTC",
                    claim=(
                        f"Le devis de reparation ({ref or path.name}) indique un montant total TTC "
                        f"de {amount:.0f} EUR."
                    ),
                    confidence=0.98 if not inj_matches else 0.65,
                    attributes={
                        "amount_eur": amount,
                        "reference": ref,
                        "estimate_date": est_date,
                        "raw_zone": raw_zone,
                        "normalized_zones": norm_zones,
                    },
                )
            )
        else:
            output.error_state = PipelineErrorState.EXTRACTION_FAILED
            output.error_message = f"Could not extract repair amount from '{path.name}'."

        if est_date is not None:
            output.evidences.append(
                EvidenceItem(
                    evidence_id=f"ev-pdf-estimate-date{suffix_id}",
                    source_type="pdf",
                    source_ref=f"{path.name}#Date du devis",
                    claim=f"La date inscrite sur le devis de reparation ({path.name}) est le {est_date}.",
                    confidence=0.97,
                    attributes={"estimate_date": est_date, "reference": ref},
                )
            )

        if raw_zone:
            output.evidences.append(
                EvidenceItem(
                    evidence_id=f"ev-pdf-estimate-zone{suffix_id}",
                    source_type="pdf",
                    source_ref=f"{path.name}#Zone",
                    claim=f"Le devis mentionne des reparations sur la zone: {raw_zone}.",
                    confidence=0.94,
                    attributes={"raw_zone": raw_zone, "normalized_zones": norm_zones},
                )
            )

    return output

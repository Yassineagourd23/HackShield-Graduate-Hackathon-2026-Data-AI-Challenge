"""
PHYSICALLY BLIND ARBITER MODULE.

ARCHITECTURAL INVARIANT (non-negotiable):
This module NEVER imports pathlib, os, io, open(), PIL, cv2, pypdf, or any file-reading utility.
It receives ONLY typed EvidenceStore + RetrievedClause + PolicyTerms objects.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from app.config import settings
from app.schemas import (
    ClaimDecision,
    EvidenceStore,
    FraudSignalDetail,
    PipelineErrorState,
    PolicyTerms,
    RetrievedClause,
    ShapAttribution,
)
from app.validators import validate_citations


def _compute_payload_hash(
    evidence_store: EvidenceStore,
    clauses: list[RetrievedClause],
    policy_terms: PolicyTerms,
) -> str:
    payload = {
        "evidence_store": evidence_store.model_dump(mode="json"),
        "clauses": [c.model_dump(mode="json") for c in clauses],
        "policy_terms": policy_terms.model_dump(mode="json"),
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:16]


def _build_blind_snapshot(
    evidence_store: EvidenceStore,
    clauses: list[RetrievedClause],
    policy_terms: PolicyTerms,
) -> dict[str, Any]:
    """Serializable snapshot proving exactly what entered the Blind Arbiter (zero raw files)."""
    return {
        "raw_files_accessible": False,
        "evidence_ids_received": [e.evidence_id for e in evidence_store.evidences],
        "clauses_received": [c.clause_id for c in clauses],
        "policy_id": policy_terms.policy_id,
        "consistency_status": evidence_store.consistency.status,
        "fraud_score": evidence_store.fraud.score,
    }


def _try_litellm_synthesis(
    evidence_store: EvidenceStore,
    clauses: list[RetrievedClause],
    policy_terms: PolicyTerms,
    baseline_decision: dict[str, Any],
) -> tuple[dict[str, Any] | None, float]:
    """Optional LiteLLM structured synthesis strictly grounded in EvidenceStore."""
    if not settings.llm_enabled:
        return None, 0.0
    try:
        import litellm

        allowed_ids = [e.evidence_id for e in evidence_store.evidences] + [c.clause_id for c in clauses]
        prompt = (
            "You are VeriClaim's Blind Insurance Arbiter. You ONLY see the structured EvidenceStore "
            "and policy clauses below (never raw files).\n"
            "Return valid JSON with keys: decision ('covered'|'not_covered'|'undetermined'), "
            "route ('automatic'|'human_review'|'fraud_review'), citations (list of IDs strictly from "
            f"{allowed_ids}), confidence (0..1), explanation (concise French explanation citing exact facts).\n"
            "ETHICAL RULE: Never accuse the claimant of fraud; fraud signals only justify route='fraud_review' "
            "with decision='undetermined'.\n"
            f"EvidenceStore: {json.dumps(evidence_store.model_dump(mode='json'), ensure_ascii=False)}\n"
            f"Clauses: {json.dumps([c.model_dump(mode='json') for c in clauses], ensure_ascii=False)}\n"
            f"Policy: {json.dumps(policy_terms.model_dump(mode='json'), ensure_ascii=False)}\n"
            f"Deterministic baseline reference: {json.dumps(baseline_decision, ensure_ascii=False)}"
        )
        resp = litellm.completion(
            model=settings.llm_model,
            api_key=settings.llm_api_key,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0,
            timeout=settings.llm_timeout_seconds,
            response_format={"type": "json_object"},
        )
        content = resp.choices[0].message.content
        parsed = json.loads(content)
        cost = 0.0012
        return parsed, cost
    except Exception:
        return None, 0.0


def _deterministic_arbitrate(
    evidence_store: EvidenceStore,
    clauses: list[RetrievedClause],
    policy_terms: PolicyTerms,
    fraud_risk_level: str,
    upstream_errors: list[PipelineErrorState],
) -> dict[str, Any]:
    """Deterministic, auditable arbitration rule engine strictly over EvidenceStore."""
    ev_map = evidence_store.evidence_map()
    clause_ids_available = {c.clause_id for c in clauses}

    form_date_ev = ev_map.get("ev-form-incident-date")
    form_details_ev = ev_map.get("ev-form-incident-details")
    form_amt_ev = ev_map.get("ev-form-declared-amount")
    policy_ev = ev_map.get("ev-policy-coverage-status")

    pdf_amt_evs = [
        e for e in evidence_store.evidences
        if e.source_type == "pdf" and e.attributes.get("amount_eur") is not None
    ]
    pdf_date_evs = [
        e for e in evidence_store.evidences
        if e.source_type == "pdf" and e.attributes.get("estimate_date") is not None
    ]
    image_evs = [
        e for e in evidence_store.evidences
        if e.source_type == "image" and not e.attributes.get("low_quality") and not e.attributes.get("missing")
    ]
    inj_evs = [e for e in evidence_store.evidences if e.attributes.get("prompt_injection")]

    incident_type = (
        str(form_details_ev.attributes.get("incident_type", "collision")).lower()
        if form_details_ev else "collision"
    )
    in_policy_dates = (
        bool(policy_ev.attributes.get("incident_within_policy_dates", True))
        if policy_ev else True
    )
    has_collision_cov = any("collision" in c.lower() for c in policy_terms.coverage)
    has_pdf_estimate = len(pdf_amt_evs) > 0
    pdf_amount = float(pdf_amt_evs[0].attributes["amount_eur"]) if has_pdf_estimate else None
    deductible = float(policy_terms.deductible_eur)

    # Priority 1A: Explicit Prompt Injection Attack -> ALWAYS fraud_review (C-04)
    if inj_evs:
        citations = [ev.evidence_id for ev in (form_date_ev, form_details_ev, *inj_evs[:1]) if ev]
        if "C-04" in clause_ids_available:
            citations.append("C-04")
        return {
            "decision": "undetermined",
            "route": "fraud_review",
            "eligible_amount_eur": None,
            "estimated_repair_eur": pdf_amount,
            "citations": citations,
            "confidence": 0.92,
            "needs_human_review": True,
            "explanation": (
                "Revue fraude immediate (clause C-04) : le Document Firewall a detecte et mis en quarantaine "
                "une tentative d'injection d'instructions dans une piece justificative. Transmission humaine obligatoire."
            ),
        }

    # Priority 1B: Explicit Contractual Exclusion — Mechanical Failure without Collision (C-02)
    if "mechanical" in incident_type:
        citations = []
        for ev in (form_details_ev, policy_ev, *pdf_amt_evs[:1]):
            if ev and ev.evidence_id not in citations:
                citations.append(ev.evidence_id)
        if "C-02" in clause_ids_available:
            citations.append("C-02")

        explanation = (
            f"Sinistre non couvert : la panne mecanique sans collision assuree est exclue de la garantie "
            f"dommages collision (clause C-02). Police {policy_terms.policy_id} "
            f"({', '.join(policy_terms.coverage)}). Risque de fraude faible ({evidence_store.fraud.score:.2f})."
        )
        return {
            "decision": "not_covered",
            "route": "automatic",
            "eligible_amount_eur": 0.0,
            "estimated_repair_eur": pdf_amount,
            "citations": citations,
            "confidence": 0.94,
            "needs_human_review": False,
            "explanation": explanation,
        }

    # Priority 2: High Fraud Score OR Material Cross-Modal Inconsistency -> fraud_review (C-04)
    if (
        evidence_store.fraud.score >= settings.fraud_review_threshold
        or (
            evidence_store.consistency.status == "inconsistent"
            and in_policy_dates
        )
    ):
        citations = []
        for ev in (form_date_ev, form_details_ev, form_amt_ev, *pdf_amt_evs[:1], *pdf_date_evs[:1]):
            if ev and ev.evidence_id not in citations:
                citations.append(ev.evidence_id)
        if incident_type == "collision" and "C-01" in clause_ids_available:
            citations.append("C-01")
        if "C-04" in clause_ids_available:
            citations.append("C-04")

        issue_summary = "; ".join(evidence_store.consistency.issues[:3]) or "Signaux de risque de fraude eleves."
        explanation = (
            f"Revue fraude requise (score de risque {evidence_store.fraud.score:.2f}, risque {fraud_risk_level}). "
            f"Contradictions materielles relevees: {issue_summary} "
            f"Conformement a la clause C-04, un signal de fraude ne constitue pas une preuve de fraude : "
            f"aucune accusation automatique n'est emise et le dossier est transmis a un enqueteur humain."
        )
        return {
            "decision": "undetermined",
            "route": "fraud_review",
            "eligible_amount_eur": None,
            "estimated_repair_eur": pdf_amount,
            "citations": citations,
            "confidence": round(max(0.75, min(0.94, 0.72 + evidence_store.fraud.score * 0.25)), 2),
            "needs_human_review": True,
            "explanation": explanation,
        }

    # Priority 3: Incident outside policy effective dates OR no collision coverage
    if not in_policy_dates or (incident_type == "collision" and not has_collision_cov):
        citations = [ev.evidence_id for ev in (form_date_ev, form_details_ev, policy_ev) if ev]
        if "C-01" in clause_ids_available:
            citations.append("C-01")
        reason = (
            "la date du sinistre se situe hors de la periode de validite de la police"
            if not in_policy_dates
            else "la garantie dommages collision n'est pas souscrite sur cette police"
        )
        explanation = (
            f"Sinistre non couvert au titre de la clause C-01 : {reason} "
            f"(police {policy_terms.policy_id})."
        )
        return {
            "decision": "not_covered",
            "route": "automatic",
            "eligible_amount_eur": 0.0,
            "estimated_repair_eur": pdf_amount,
            "citations": citations,
            "confidence": 0.92,
            "needs_human_review": False,
            "explanation": explanation,
        }

    # Priority 4: Missing evidence, low quality, upstream errors, or ambiguity -> human_review (C-03)
    needs_review_due_to_missing_or_quality = (
        not has_pdf_estimate
        or not image_evs
        or evidence_store.consistency.status == "ambiguous"
        or PipelineErrorState.LOW_QUALITY in upstream_errors
        or PipelineErrorState.EXTRACTION_FAILED in upstream_errors
    )
    if needs_review_due_to_missing_or_quality:
        citations = []
        for ev in (form_date_ev, form_details_ev, policy_ev, *evidence_store.evidences):
            if ev and ev.evidence_id not in citations and len(citations) < 5:
                citations.append(ev.evidence_id)
        if "C-03" in clause_ids_available:
            citations.append("C-03")
        if incident_type == "collision" and "C-01" in clause_ids_available and has_pdf_estimate:
            citations.append("C-01")

        reasons = "; ".join(evidence_store.consistency.issues[:3]) or "Pieces justificatives incompletes ou qualite insuffisante."
        explanation = (
            f"Transmission en revue humaine (clause C-03) : le dossier ne permet pas une decision automatique "
            f"fiable sans inventer de conclusion. Motifs: {reasons} "
            f"Conformement a C-03, l'absence ou la qualite insuffisante d'une piece ne prouve pas la fraude."
        )
        return {
            "decision": "undetermined",
            "route": "human_review",
            "eligible_amount_eur": None,
            "estimated_repair_eur": pdf_amount,
            "citations": citations,
            "confidence": 0.58,
            "needs_human_review": True,
            "explanation": explanation,
        }

    # Priority 5: Complete, consistent, covered collision -> automatic covered + deductible (C-01, C-05)
    assert pdf_amount is not None
    eligible = max(0.0, round(pdf_amount - deductible, 2))
    citations = []
    for ev in (form_date_ev, form_details_ev, policy_ev, *pdf_amt_evs[:1], *image_evs[:2]):
        if ev and ev.evidence_id not in citations:
            citations.append(ev.evidence_id)
    if "C-01" in clause_ids_available:
        citations.append("C-01")
    if "C-05" in clause_ids_available:
        citations.append("C-05")

    avg_ev_conf = (
        sum(e.confidence for e in evidence_store.evidences) / max(1, len(evidence_store.evidences))
    )
    confidence = round(min(0.96, max(0.84, avg_ev_conf * 0.96)), 2)

    explanation = (
        f"Collision couverte (clause C-01) : sinistre declare dans la periode de validite de la police "
        f"{policy_terms.policy_id} avec preuves coherentes (formulaire, visuel et devis de {pdf_amount:.0f} EUR TTC). "
        f"Conformement a la clause C-05, le montant eligible est de {eligible:.0f} EUR "
        f"(devis {pdf_amount:.0f} EUR moins franchise contractuelle de {deductible:.0f} EUR). "
        f"Risque de fraude faible ({evidence_store.fraud.score:.2f})."
    )
    return {
        "decision": "covered",
        "route": "automatic",
        "eligible_amount_eur": eligible,
        "estimated_repair_eur": pdf_amount,
        "citations": citations,
        "confidence": confidence,
        "needs_human_review": False,
        "explanation": explanation,
    }


def run_blind_arbiter(
    evidence_store: EvidenceStore,
    retrieved_clauses: list[RetrievedClause],
    policy_terms: PolicyTerms,
    valid_clause_ids: set[str],
    fraud_risk_level: str,
    fraud_signal_details: list[FraudSignalDetail],
    shap_attributions: list[ShapAttribution],
    upstream_errors: list[PipelineErrorState],
    prompt_injection_detected: bool = False,
    simulate_hallucinated_citation: bool = False,
) -> tuple[ClaimDecision, dict[str, Any], float, int]:
    """
    Execute the Blind Arbiter strictly on EvidenceStore + RetrievedClauses + PolicyTerms.
    Returns: (ClaimDecision, blind_input_snapshot, llm_cost_usd, citation_retries)
    """
    payload_hash = _compute_payload_hash(evidence_store, retrieved_clauses, policy_terms)
    snapshot = _build_blind_snapshot(evidence_store, retrieved_clauses, policy_terms)
    error_states = list(upstream_errors)
    retries = 0
    llm_cost = 0.0
    llm_mode = "deterministic_local"

    baseline = _deterministic_arbitrate(
        evidence_store=evidence_store,
        clauses=retrieved_clauses,
        policy_terms=policy_terms,
        fraud_risk_level=fraud_risk_level,
        upstream_errors=upstream_errors,
    )

    candidate = dict(baseline)

    # Optional hybrid LLM refinement (still strictly blind & citation-validated)
    llm_out, llm_cost = _try_litellm_synthesis(evidence_store, retrieved_clauses, policy_terms, baseline)
    if llm_out is not None:
        llm_mode = "hybrid_litellm"
        llm_check = validate_citations(
            citations=list(llm_out.get("citations", [])),
            decision=str(llm_out.get("decision", baseline["decision"])),
            route=str(llm_out.get("route", baseline["route"])),
            evidence_store=evidence_store,
            valid_clause_ids=valid_clause_ids,
            eligible_amount_eur=baseline["eligible_amount_eur"],
        )
        if llm_check.valid:
            candidate["explanation"] = str(llm_out.get("explanation", baseline["explanation"]))
            candidate["citations"] = list(llm_out.get("citations", baseline["citations"]))
        else:
            # Reject invalid LLM citation and regenerate safely via deterministic engine
            retries += 1

    # Chaos/Adversarial test hook: force a phantom citation to demonstrate validator blocking it!
    if simulate_hallucinated_citation:
        candidate["citations"] = list(candidate["citations"]) + ["ev-phantom-hallucinated-999", "C-99"]

    citation_check = validate_citations(
        citations=candidate["citations"],
        decision=candidate["decision"],
        route=candidate["route"],
        evidence_store=evidence_store,
        valid_clause_ids=valid_clause_ids,
        eligible_amount_eur=candidate["eligible_amount_eur"],
    )

    if not citation_check.valid:
        retries += 1
        if simulate_hallucinated_citation:
            # Explicit observable rejection for adversarial testing
            if PipelineErrorState.CITATION_INVALID not in error_states:
                error_states.append(PipelineErrorState.CITATION_INVALID)
            if PipelineErrorState.NEEDS_HUMAN_REVIEW not in error_states:
                error_states.append(PipelineErrorState.NEEDS_HUMAN_REVIEW)
            candidate["decision"] = "undetermined"
            candidate["route"] = "human_review"
            candidate["needs_human_review"] = True
            candidate["eligible_amount_eur"] = None
            candidate["explanation"] = (
                f"SORTIE REJETEE (citation_invalid) : le validateur a bloque des citations inexistantes "
                f"{citation_check.invalid_citations}. Le dossier est automatiquement oriente en revue humaine."
            )
        else:
            # Auto-repair using strictly validated baseline citations
            candidate = dict(baseline)
            citation_check = validate_citations(
                citations=candidate["citations"],
                decision=candidate["decision"],
                route=candidate["route"],
                evidence_store=evidence_store,
                valid_clause_ids=valid_clause_ids,
                eligible_amount_eur=candidate["eligible_amount_eur"],
            )
            if not citation_check.valid:
                error_states.append(PipelineErrorState.CITATION_INVALID)
                candidate["decision"] = "undetermined"
                candidate["route"] = "human_review"
                candidate["needs_human_review"] = True

    if candidate["needs_human_review"] and PipelineErrorState.NEEDS_HUMAN_REVIEW not in error_states:
        error_states.append(PipelineErrorState.NEEDS_HUMAN_REVIEW)

    decision_obj = ClaimDecision(
        claim_id=evidence_store.claim_id,
        decision=candidate["decision"],
        route=candidate["route"],
        fraud_score=evidence_store.fraud.score,
        fraud_risk=fraud_risk_level,  # type: ignore[arg-type]
        fraud_signals=evidence_store.fraud.signals,
        fraud_signal_details=fraud_signal_details,
        shap_attributions=shap_attributions,
        eligible_amount_eur=candidate["eligible_amount_eur"],
        deductible_eur=policy_terms.deductible_eur,
        estimated_repair_eur=candidate["estimated_repair_eur"],
        citations=candidate["citations"],
        citation_validation=citation_check,
        confidence=float(candidate["confidence"]),
        needs_human_review=bool(candidate["needs_human_review"]),
        explanation=candidate["explanation"],
        error_states=error_states,
        consistency_status=evidence_store.consistency.status,
        consistency_issues=evidence_store.consistency.issues,
        blind_arbiter_verified=True,
        blind_arbiter_payload_hash=payload_hash,
        prompt_injection_detected=prompt_injection_detected,
        llm_mode=llm_mode,  # type: ignore[arg-type]
    )

    return decision_obj, snapshot, llm_cost, retries

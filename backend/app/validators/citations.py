"""3-Level Citation Validator (Existence -> Scope -> Entailment) preventing hallucinations."""

from __future__ import annotations

import re

from app.schemas import CitationCheckResult, EvidenceStore


CLAUSE_PATTERN = re.compile(r"^C-\d+$")
EVIDENCE_PATTERN = re.compile(r"^ev-[a-z0-9-]+$")


def validate_citations(
    citations: list[str],
    decision: str,
    route: str,
    evidence_store: EvidenceStore,
    valid_clause_ids: set[str],
    eligible_amount_eur: float | None = None,
) -> CitationCheckResult:
    """
    Validate decision citations across 3 strict levels:
      Level 1 (Existence): Every ev-* exists in EvidenceStore; every C-* exists in contract.
      Level 2 (Scope): Decision must cite at least one evidence_id AND at least one clause.
      Level 3 (Entailment): Cited clauses & evidence logically support the decision/route.
    """
    ev_map = evidence_store.evidence_map()
    invalid: list[str] = []
    warnings: list[str] = []
    ev_citations: list[str] = []
    clause_citations: list[str] = []

    # Level 1: Strict Existence
    for cid in citations:
        if EVIDENCE_PATTERN.match(cid):
            if cid in ev_map:
                ev_citations.append(cid)
            else:
                invalid.append(cid)
        elif CLAUSE_PATTERN.match(cid):
            if cid in valid_clause_ids:
                clause_citations.append(cid)
            else:
                invalid.append(cid)
        else:
            invalid.append(cid)

    level1_ok = len(invalid) == 0

    # Level 2: Mandatory Grounding Scope
    level2_ok = len(ev_citations) >= 1 and len(clause_citations) >= 1
    if len(ev_citations) == 0:
        warnings.append("No EvidenceStore evidence_id cited to support decision.")
    if len(clause_citations) == 0:
        warnings.append("No policy clause (C-XX) cited to ground contractual basis.")

    # Level 3: Semantic Entailment Checks
    level3_ok = True
    form_details = ev_map.get("ev-form-incident-details")
    incident_type = (
        str(form_details.attributes.get("incident_type", "")).lower() if form_details else ""
    )

    if decision == "covered":
        if "C-01" not in clause_citations:
            level3_ok = False
            warnings.append("Covered collision decision must cite C-01.")
        if "C-05" not in clause_citations:
            level3_ok = False
            warnings.append("Covered decision with deductible calculation must cite C-05.")
        if eligible_amount_eur is None or eligible_amount_eur < 0:
            level3_ok = False
            warnings.append("Covered decision requires a non-negative eligible_amount_eur.")

    if decision == "not_covered" and "mechanical" in incident_type:
        if "C-02" not in clause_citations:
            level3_ok = False
            warnings.append("Decline for mechanical failure must cite exclusion clause C-02.")

    if route == "fraud_review":
        if "C-04" not in clause_citations:
            level3_ok = False
            warnings.append("Fraud review routing must cite C-04.")
        if decision != "undetermined":
            level3_ok = False
            warnings.append("Ethical guardrail violated: fraud_review must keep decision='undetermined'.")

    if route == "human_review" and any(
        "missing" in issue.lower() or "manqu" in issue.lower() or "devis" in issue.lower()
        for issue in evidence_store.consistency.issues
    ):
        if "C-03" not in clause_citations:
            warnings.append("Missing-evidence human review should cite C-03.")

    return CitationCheckResult(
        valid=level1_ok and level2_ok and level3_ok,
        level1_existence_ok=level1_ok,
        level2_scope_ok=level2_ok,
        level3_entailment_ok=level3_ok,
        invalid_citations=invalid,
        warnings=warnings,
        checked_evidence_citations=ev_citations,
        checked_clause_citations=clause_citations,
    )

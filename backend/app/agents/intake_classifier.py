"""Intake validator and zero-shot / hybrid domain classifier (Auto vs Out-of-Domain)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.schemas import ClaimInput, PipelineErrorState, PolicyInput


AUTO_KEYWORDS = {
    "collision", "parking", "pare-chocs", "bumper", "portiere", "door", "aile", "fender",
    "vehicule", "vehicle", "voiture", "car", "engine", "moteur", "mechanical", "mecanique",
    "windshield", "pare-brise", "glass", "auto", "stationnement", "choc", "lateral", "rear",
    "front", "hood", "capot", "phare", "headlight", "mirror", "retroviseur", "theft", "vol",
    "impact", "devis", "garage", "reparation", "repair", "carrosserie",
}

NON_AUTO_KEYWORDS = {
    "water leak", "degat des eaux", "roof", "toiture", "apartment", "appartement",
    "hospital", "surgery", "dental", "medical", "prescription", "flight", "luggage",
    "fire in kitchen", "incendie maison", "habitation", "sante", "responsabilite civile pro",
}


@dataclass
class IntakeClassificationResult:
    valid: bool
    domain: str
    domain_confidence: float
    error_state: PipelineErrorState | None = None
    error_reason: str | None = None
    classifier_method: str = "keyword_zero_shot_guard"


def validate_and_classify_intake(
    claim: ClaimInput, policy: PolicyInput | None
) -> IntakeClassificationResult:
    """Validate incoming claim structure and verify domain is 'auto'."""
    # Structural validation
    if not claim.claim_id or not claim.claim_id.strip():
        return IntakeClassificationResult(
            valid=False,
            domain="unknown",
            domain_confidence=0.0,
            error_state=PipelineErrorState.INVALID_INPUT,
            error_reason="Missing claim_id.",
        )

    if not claim.incident or not claim.incident.date or not claim.incident.description.strip():
        return IntakeClassificationResult(
            valid=False,
            domain="unknown",
            domain_confidence=0.0,
            error_state=PipelineErrorState.INVALID_INPUT,
            error_reason="Incident date or description is missing.",
        )

    # Validate ISO date syntax YYYY-MM-DD
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", claim.incident.date.strip()):
        return IntakeClassificationResult(
            valid=False,
            domain="unknown",
            domain_confidence=0.0,
            error_state=PipelineErrorState.INVALID_INPUT,
            error_reason=f"Invalid incident date format: '{claim.incident.date}'. Expected YYYY-MM-DD.",
        )

    if policy is None and not claim.policy:
        return IntakeClassificationResult(
            valid=False,
            domain="unknown",
            domain_confidence=0.0,
            error_state=PipelineErrorState.INVALID_INPUT,
            error_reason="No insurance policy found for this claim.",
        )

    # Domain classification (explicit + text guard against out-of-domain adversarial claims)
    declared_domain = (claim.domain or "auto").strip().lower()
    if declared_domain != "auto":
        return IntakeClassificationResult(
            valid=False,
            domain=declared_domain,
            domain_confidence=0.95,
            error_state=PipelineErrorState.INVALID_INPUT,
            error_reason=f"Out-of-domain claim '{declared_domain}'. VeriClaim prototype handles 'auto' claims only.",
        )

    combined_text = f"{claim.incident.type} {claim.incident.description} {claim.incident.location or ''}".lower()
    auto_hits = sum(1 for kw in AUTO_KEYWORDS if kw in combined_text)
    non_auto_hits = sum(1 for kw in NON_AUTO_KEYWORDS if kw in combined_text)

    if non_auto_hits > 0 and auto_hits == 0:
        return IntakeClassificationResult(
            valid=False,
            domain="out_of_domain",
            domain_confidence=0.88,
            error_state=PipelineErrorState.INVALID_INPUT,
            error_reason=(
                "Out-of-domain incident detected from description text (non-automobile keywords matched). "
                "Routed out of automatic auto pipeline."
            ),
        )

    confidence = min(0.99, 0.78 + 0.05 * auto_hits) if auto_hits > 0 else 0.75
    return IntakeClassificationResult(
        valid=True,
        domain="auto",
        domain_confidence=round(confidence, 3),
        classifier_method="deterministic_domain_guard",
    )


def resolve_policy(claim: ClaimInput, policy_lookup: dict[str, PolicyInput]) -> PolicyInput | None:
    """Resolve PolicyInput either from policy registry or inline claim.policy."""
    if claim.policy_id and claim.policy_id in policy_lookup:
        return policy_lookup[claim.policy_id]

    if claim.policy:
        raw: dict[str, Any] = claim.policy
        cov_raw = raw.get("coverage", ["collision_damage"])
        if isinstance(cov_raw, str):
            cov_lower = cov_raw.lower()
            if "collision" in cov_lower:
                cov_list = ["collision_damage"]
            elif "third" in cov_lower or "tiers" in cov_lower:
                cov_list = ["third_party_liability"]
            else:
                cov_list = [cov_raw]
        else:
            cov_list = list(cov_raw)

        return PolicyInput(
            policy_id=str(raw.get("policy_id", claim.policy_id or "POL-INLINE")),
            product=str(raw.get("product", "auto-standard")),
            effective_from=str(raw.get("effective_from", "2026-01-01")),
            effective_to=str(raw.get("effective_to", "2026-12-31")),
            coverage=cov_list,
            deductible_eur=float(raw.get("deductible_eur", 300.0)),
        )

    return None

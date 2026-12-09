"""Form & Policy Specialist Agent — extracts structured evidence from claim form and policy."""

from __future__ import annotations

from datetime import date

from app.schemas import ClaimInput, EvidenceItem, PolicyInput


ZONE_PATTERNS = {
    "left_side": ["lateral", "gauche", "left", "portiere", "door", "aile avant gauche", "cote gauche"],
    "front": ["front", "avant", "pare-chocs", "bumper", "capot", "hood", "headlight", "phare"],
    "rear": ["rear", "arriere", "trunk", "coffre", "tail"],
    "right_side": ["droite", "right", "cote droit"],
    "engine": ["engine", "moteur", "mechanical", "mecanique", "transmission", "panne"],
}


def detect_declared_zones(description: str, incident_type: str) -> list[str]:
    text = f"{incident_type} {description}".lower()
    matched = [zone for zone, kws in ZONE_PATTERNS.items() if any(kw in text for kw in kws)]
    return matched or ["unspecified"]


def detect_declared_severity(description: str) -> str:
    text = description.lower()
    if any(w in text for w in ["major", "majeur", "severe", "grave", "total", "heavy", "destroyed"]):
        return "severe"
    if any(w in text for w in ["minor", "mineur", "light", "leger", "scratch", "rayure", "low speed", "faible"]):
        return "minor"
    return "moderate"


def run_form_agent(claim: ClaimInput, policy: PolicyInput) -> list[EvidenceItem]:
    """Extract typed EvidenceItems from structured claim form and policy metadata."""
    evidences: list[EvidenceItem] = []

    incident_date_str = claim.incident.date.strip()
    evidences.append(
        EvidenceItem(
            evidence_id="ev-form-incident-date",
            source_type="form",
            source_ref=f"{claim.claim_id}#/incident/date",
            claim=f"La date du sinistre declaree dans le formulaire est le {incident_date_str}.",
            confidence=1.0,
            attributes={
                "incident_date": incident_date_str,
                "declared_at": claim.declared_at,
                "reported_by": claim.reported_by,
            },
        )
    )

    incident_type = (claim.incident.type or "collision").strip().lower()
    declared_zones = detect_declared_zones(claim.incident.description, incident_type)
    declared_severity = detect_declared_severity(claim.incident.description)

    evidences.append(
        EvidenceItem(
            evidence_id="ev-form-incident-details",
            source_type="form",
            source_ref=f"{claim.claim_id}#/incident",
            claim=(
                f"Sinistre declare de type '{incident_type}': {claim.incident.description.strip()} "
                f"(zones declarees: {', '.join(declared_zones)}, gravite percue: {declared_severity})."
            ),
            confidence=0.98,
            attributes={
                "incident_type": incident_type,
                "description": claim.incident.description.strip(),
                "location": claim.incident.location,
                "declared_zones": declared_zones,
                "declared_severity": declared_severity,
            },
        )
    )

    est_amount = claim.resolved_estimated_amount()
    if est_amount is not None:
        evidences.append(
            EvidenceItem(
                evidence_id="ev-form-declared-amount",
                source_type="form",
                source_ref=f"{claim.claim_id}#/estimated_amount_eur",
                claim=f"Le montant estime declare par l'assure dans le formulaire est de {est_amount:.0f} EUR.",
                confidence=0.99,
                attributes={"amount_eur": est_amount},
            )
        )

    # Policy validity window check
    try:
        inc_d = date.fromisoformat(incident_date_str)
        eff_from = date.fromisoformat(policy.effective_from)
        eff_to = date.fromisoformat(policy.effective_to)
        in_window = eff_from <= inc_d <= eff_to
        days_since_inception = (inc_d - eff_from).days
    except ValueError:
        in_window = False
        days_since_inception = -1

    has_collision_cov = any(
        "collision" in c.lower() for c in policy.coverage
    )
    evidences.append(
        EvidenceItem(
            evidence_id="ev-policy-coverage-status",
            source_type="contract",
            source_ref=f"{policy.policy_id}#coverage",
            claim=(
                f"Police {policy.policy_id} ({policy.product}), valide du {policy.effective_from} "
                f"au {policy.effective_to}, garanties: {', '.join(policy.coverage)}, "
                f"franchise: {policy.deductible_eur:.0f} EUR. "
                f"Date sinistre dans la periode de validite: {'oui' if in_window else 'non'}."
            ),
            confidence=0.99,
            attributes={
                "policy_id": policy.policy_id,
                "product": policy.product,
                "effective_from": policy.effective_from,
                "effective_to": policy.effective_to,
                "coverage": policy.coverage,
                "has_collision_coverage": has_collision_cov,
                "deductible_eur": policy.deductible_eur,
                "incident_within_policy_dates": in_window,
                "days_since_inception": days_since_inception,
            },
        )
    )

    return evidences

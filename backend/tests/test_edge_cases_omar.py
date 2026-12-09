"""Edge-case unit tests: policy dates, coverage scope, deductible floor, ethical letters."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from app.orchestrator import VeriClaimOrchestrator, load_synthetic_cases
from app.schemas import PolicyInput


ACCUSATORY_TERMS = ("fraudeur", "coupable", "escroc", "fraud proven")

_ESTIMATE_TEMPLATE = """DOCUMENT SYNTHETIQUE - DEVIS DE REPARATION
Reference: DEV-EDGE
Vehicule: modele fictif VC-01
Zone: aile avant gauche et portiere avant gauche
Montant total TTC: {amount:.0f} EUR
Date du devis: {estimate_date}
"""


@pytest.fixture(scope="module")
def orchestrator() -> VeriClaimOrchestrator:
    return VeriClaimOrchestrator(enable_dense_rag=False)


def _base_collision_case() -> tuple:
    claims, policies, _ = load_synthetic_cases()
    claim = next(c for c in claims if c.claim_id == "CLM-SYN-001").model_copy(deep=True)
    policy = policies[claim.policy_id].model_copy(deep=True)
    return claim, policy


def _estimate_file(directory: Path, amount: float, estimate_date: str) -> Path:
    path = directory / "repair-estimate.txt"
    path.write_text(
        _ESTIMATE_TEMPLATE.format(amount=amount, estimate_date=estimate_date),
        encoding="utf-8",
    )
    return path


@pytest.mark.asyncio
async def test_incident_before_policy_effective_date(orchestrator: VeriClaimOrchestrator) -> None:
    claim, policy = _base_collision_case()
    claim.claim_id = "CLM-EDGE-BEFORE-EFFECTIVE"
    claim.incident.date = "2025-12-15"
    policy = PolicyInput(
        policy_id=policy.policy_id,
        product=policy.product,
        effective_from="2026-01-01",
        effective_to="2026-12-31",
        coverage=list(policy.coverage),
        deductible_eur=policy.deductible_eur,
    )

    result = await orchestrator.process_claim(claim, policy_override=policy)

    assert result.decision.decision == "not_covered"
    assert result.decision.route == "automatic"
    assert "C-01" in result.decision.citations


@pytest.mark.asyncio
async def test_collision_without_collision_coverage(orchestrator: VeriClaimOrchestrator) -> None:
    claim, policy = _base_collision_case()
    claim.claim_id = "CLM-EDGE-TPL-ONLY"
    policy = PolicyInput(
        policy_id=policy.policy_id,
        product="auto-basic",
        effective_from="2026-01-01",
        effective_to="2026-12-31",
        coverage=["third_party_liability"],
        deductible_eur=0.0,
    )

    result = await orchestrator.process_claim(claim, policy_override=policy)

    assert result.decision.decision == "not_covered"
    assert "C-01" in result.decision.citations


@pytest.mark.asyncio
async def test_deductible_exceeds_repair_estimate(orchestrator: VeriClaimOrchestrator) -> None:
    claim, policy = _base_collision_case()
    claim.claim_id = "CLM-EDGE-DEDUCTIBLE-FLOOR"
    claim.estimated_amount_eur = 200.0
    claim.incident.estimated_amount_eur = 200.0
    image = next(a for a in claim.attachments if str(a).endswith(".svg"))
    policy = PolicyInput(
        policy_id=policy.policy_id,
        product=policy.product,
        effective_from="2026-01-01",
        effective_to="2026-12-31",
        coverage=["collision_damage"],
        deductible_eur=300.0,
    )

    with tempfile.TemporaryDirectory() as tmpdir:
        estimate = _estimate_file(Path(tmpdir), amount=200.0, estimate_date="2026-11-18")
        claim.attachments = [image, str(estimate)]
        result = await orchestrator.process_claim(claim, policy_override=policy)

    assert result.decision.eligible_amount_eur == 0.0
    assert result.decision.eligible_amount_eur >= 0.0


@pytest.mark.asyncio
async def test_fraud_review_letter_is_ethically_neutral(orchestrator: VeriClaimOrchestrator) -> None:
    claims, policies, _ = load_synthetic_cases()
    claim = next(c for c in claims if c.claim_id == "CLM-SYN-003")
    result = await orchestrator.process_claim(claim, policy_override=policies[claim.policy_id])

    assert result.decision.route == "fraud_review"
    letter = result.decision.settlement_letter.lower()
    assert letter.strip()
    for term in ACCUSATORY_TERMS:
        assert term not in letter

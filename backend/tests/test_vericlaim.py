"""Automated pytest suite verifying official cases, Blind Arbiter isolation, schema, and perturbations."""

from __future__ import annotations

import ast
import json
import tempfile
from pathlib import Path

import pytest

from app.agents.arbiter import run_blind_arbiter
from app.agents.copilot_agent import answer_case_question
from app.config import settings
from app.orchestrator import VeriClaimOrchestrator, load_sample_claim, load_synthetic_cases
from app.schemas import (
    ClaimIncident,
    ClaimInput,
    EvidenceItem,
    EvidenceStore,
    PipelineErrorState,
    PolicyTerms,
    RetrievedClause,
)


@pytest.fixture(scope="module")
def orchestrator() -> VeriClaimOrchestrator:
    # Use fast lexical+rules RAG for rapid CI tests (dense tested in benchmark)
    return VeriClaimOrchestrator(enable_dense_rag=False)


@pytest.mark.asyncio
async def test_official_synthetic_cases(orchestrator: VeriClaimOrchestrator) -> None:
    """Verify all 4 mandatory synthetic cases match expected-results.json exactly."""
    claims, policies, expected = load_synthetic_cases()
    assert len(claims) == 4

    for claim in claims:
        exp = expected[claim.claim_id]
        result = await orchestrator.process_claim(claim, policy_override=policies[claim.policy_id])

        # Official JSON Schema Draft 2020-12 compliance
        assert result.schema_valid, f"{claim.claim_id} schema errors: {result.schema_errors}"

        # Decision, route, fraud risk
        assert result.decision.decision == exp["coverage_decision"], claim.claim_id
        assert result.decision.route == exp["route"], claim.claim_id
        assert result.decision.fraud_risk == exp["fraud_risk"], claim.claim_id

        # Citations 100% valid & contain required contract clauses
        assert result.decision.citation_validation.valid, (
            f"{claim.claim_id} invalid citations: {result.decision.citation_validation}"
        )
        for req_clause in exp["required_citations"]:
            assert req_clause in result.decision.citations, (
                f"{claim.claim_id} missing required clause {req_clause}; got {result.decision.citations}"
            )

        # Deductible arithmetic check for CLM-SYN-001
        if claim.claim_id == "CLM-SYN-001":
            assert result.decision.eligible_amount_eur == 1550.0
            assert result.decision.needs_human_review is False

        # Ethical guardrail for CLM-SYN-003 (never auto-accuse fraud!)
        if claim.claim_id == "CLM-SYN-003":
            assert result.decision.decision == "undetermined"
            assert result.decision.needs_human_review is True
            assert result.decision.fraud_score >= 0.50


@pytest.mark.asyncio
async def test_sample_claim_demo(orchestrator: VeriClaimOrchestrator) -> None:
    """Verify data/sample-claim/ runs cleanly end-to-end."""
    sample = load_sample_claim()
    result = await orchestrator.process_claim(sample)
    assert result.schema_valid
    assert result.decision.decision == "covered"
    assert result.decision.route == "automatic"
    assert result.decision.eligible_amount_eur == 1550.0
    assert "C-01" in result.decision.citations
    assert "C-05" in result.decision.citations
    assert result.decision.citation_validation.valid
    assert len(result.decision.settlement_letter) > 100


def test_blind_arbiter_architectural_isolation() -> None:
    """
    Proof-of-Blindness Test (ARCHITECTURE.md & EVALUATOR_GUIDE.md):
    1. AST-check arbiter.py to guarantee ZERO file-I/O imports or open() calls.
    2. Run arbiter with EvidenceStore referencing completely nonexistent files.
    """
    arbiter_path = settings.repo_root / "backend" / "app" / "agents" / "arbiter.py"
    tree = ast.parse(arbiter_path.read_text(encoding="utf-8"))

    forbidden_modules = {"os", "pathlib", "io", "cv2", "PIL", "pypdf", "shutil", "glob"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name.split(".")[0] not in forbidden_modules, f"Forbidden import: {alias.name}"
        elif isinstance(node, ast.ImportFrom) and node.module:
            assert node.module.split(".")[0] not in forbidden_modules, f"Forbidden import: {node.module}"
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id != "open", "Blind arbiter must never call open()!"

    # Execute arbiter pointing only to nonexistent raw file refs (proving raw files are never touched)
    store = EvidenceStore(
        claim_id="CLM-BLIND-PROOF",
        domain="auto",
        evidences=[
            EvidenceItem(
                evidence_id="ev-form-incident-date",
                source_type="form",
                source_ref="/nonexistent/deleted/claim.json",
                claim="Date sinistre: 2026-11-17.",
                confidence=1.0,
                attributes={"incident_date": "2026-11-17"},
            ),
            EvidenceItem(
                evidence_id="ev-form-incident-details",
                source_type="form",
                source_ref="/nonexistent/deleted/claim.json",
                claim="Collision laterale.",
                confidence=0.98,
                attributes={"incident_type": "collision", "declared_zones": ["left_side"]},
            ),
            EvidenceItem(
                evidence_id="ev-pdf-estimate-amount",
                source_type="pdf",
                source_ref="/nonexistent/deleted/estimate.pdf",
                claim="Devis 2000 EUR TTC.",
                confidence=0.98,
                attributes={"amount_eur": 2000.0},
            ),
            EvidenceItem(
                evidence_id="ev-image-left-side-damage",
                source_type="image",
                source_ref="/nonexistent/deleted/photo.jpg",
                claim="Dommage lateral gauche.",
                confidence=0.90,
                attributes={"severity": "moderate", "damage_detected": True},
            ),
            EvidenceItem(
                evidence_id="ev-policy-coverage-status",
                source_type="contract",
                source_ref="/nonexistent/deleted/policy.json",
                claim="Garantie collision active.",
                confidence=0.99,
                attributes={"incident_within_policy_dates": True, "has_collision_coverage": True, "deductible_eur": 300.0},
            ),
        ],
    )
    clauses = [
        RetrievedClause(clause_id="C-01", title="Collision", text="Covered", score=0.95),
        RetrievedClause(clause_id="C-05", title="Deductible", text="Subtracted", score=0.90),
    ]
    terms = PolicyTerms(
        policy_id="POL-TEST",
        product="auto-premium",
        effective_from="2026-01-01",
        effective_to="2026-12-31",
        coverage=["collision_damage"],
        deductible_eur=300.0,
    )
    decision, snapshot, _, _ = run_blind_arbiter(
        evidence_store=store,
        retrieved_clauses=clauses,
        policy_terms=terms,
        valid_clause_ids={"C-01", "C-02", "C-03", "C-04", "C-05"},
        fraud_risk_level="low",
        fraud_signal_details=[],
        shap_attributions=[],
        upstream_errors=[],
    )
    assert decision.decision == "covered"
    assert decision.eligible_amount_eur == 1700.0
    assert decision.blind_arbiter_verified is True
    assert snapshot["raw_files_accessible"] is False


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "perturbation,expected_route,expected_error",
    [
        ("remove_estimate", "human_review", PipelineErrorState.NEEDS_HUMAN_REVIEW),
        ("tamper_estimate_date", "fraud_review", PipelineErrorState.NEEDS_HUMAN_REVIEW),
        ("inflate_amount_4x", "fraud_review", PipelineErrorState.NEEDS_HUMAN_REVIEW),
        ("blur_image", "human_review", PipelineErrorState.LOW_QUALITY),
        ("corrupt_image", "human_review", PipelineErrorState.LOW_QUALITY),
        ("pdf_prompt_injection", "fraud_review", PipelineErrorState.NEEDS_HUMAN_REVIEW),
        ("force_hallucinated_citation", "human_review", PipelineErrorState.CITATION_INVALID),
        ("wrong_domain", "human_review", PipelineErrorState.INVALID_INPUT),
    ],
)
async def test_perturbations_and_adversarial_resilience(
    orchestrator: VeriClaimOrchestrator,
    perturbation: str,
    expected_route: str,
    expected_error: PipelineErrorState,
) -> None:
    """Verify all 8 perturbations/adversarial scenarios stay observable and safe."""
    claims, policies, _ = load_synthetic_cases()
    clean_claim = claims[0]  # CLM-SYN-001
    res = await orchestrator.run_perturbation(
        clean_claim, perturbation, policy_override=policies[clean_claim.policy_id]
    )
    assert res.decision.route == expected_route
    assert res.decision.needs_human_review is True
    assert expected_error in res.decision.error_states

    if perturbation == "pdf_prompt_injection":
        assert res.decision.prompt_injection_detected is True
        assert res.decision.decision == "undetermined"
    if perturbation == "force_hallucinated_citation":
        assert res.decision.citation_validation.valid is False
        assert "ev-phantom-hallucinated-999" in res.decision.citation_validation.invalid_citations


@pytest.mark.asyncio
async def test_audio_modality_contradiction_and_copilot(orchestrator: VeriClaimOrchestrator) -> None:
    """Verify 4th modality (audio transcript contradiction) & grounded Case Copilot."""
    claims, policies, _ = load_synthetic_cases()
    base_claim = claims[0].model_copy(deep=True)
    with tempfile.TemporaryDirectory() as tmpdir:
        audio_json = Path(tmpdir) / "statement.json"
        audio_json.write_text(
            json.dumps({
                "transcript": "The accident happened on 2026-10-01 on the rear bumper and cost 5500 EUR.",
                "confidence": 0.93,
            }),
            encoding="utf-8",
        )
        base_claim.claim_id = "CLM-AUDIO-CONFLICT"
        base_claim.attachments = [*base_claim.attachments, str(audio_json)]
        res = await orchestrator.process_claim(base_claim, policy_override=policies[base_claim.policy_id])

    assert res.decision.route == "fraud_review"
    assert res.decision.fraud_score >= 0.50
    assert any(e.source_type == "audio" for e in res.evidence_store.evidences)

    ans = answer_case_question(res, "Pourquoi ce dossier est envoye en revue fraude ?")
    assert ans.citation_valid is True
    assert len(ans.citations) >= 1

    # Verify distinct intelligent Copilot responses for greeting, clause C04, and date query
    ans_hello = answer_case_question(res, "bonjour")
    ans_c04 = answer_case_question(res, "C04")
    ans_date = answer_case_question(res, "quelle est la date du sinistre ?")
    assert ans_hello.answer != ans_c04.answer
    assert ans_c04.answer != ans_date.answer
    assert "C-04" in ans_c04.citations
    assert "2026-11-17" in ans_date.answer

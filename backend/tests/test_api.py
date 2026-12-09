"""FastAPI End-to-End Integration Tests (REST API, Upload, Chaos Simulator, Copilot, Review Queue)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health_and_clauses() -> None:
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert set(body["contract_clauses_loaded"]) >= {"C-01", "C-02", "C-03", "C-04", "C-05"}

    rc = client.get("/api/contract/clauses")
    assert rc.status_code == 200
    assert len(rc.json()) >= 5


def test_run_all_four_synthetic_cases_via_api() -> None:
    expected = {
        "CLM-SYN-001": ("covered", "automatic"),
        "CLM-SYN-002": ("undetermined", "human_review"),
        "CLM-SYN-003": ("undetermined", "fraud_review"),
        "CLM-SYN-004": ("not_covered", "automatic"),
    }
    for cid, (exp_dec, exp_route) in expected.items():
        r = client.post(f"/api/cases/{cid}/run")
        assert r.status_code == 200, f"{cid}: {r.text}"
        data = r.json()
        assert data["schema_valid"] is True
        assert data["decision"]["decision"] == exp_dec
        assert data["decision"]["route"] == exp_route
        assert data["decision"]["citation_validation"]["valid"] is True
        assert data["decision"]["blind_arbiter_verified"] is True


def test_chaos_simulator_and_copilot_via_api() -> None:
    # PDF Prompt Injection through Chaos API
    r = client.post(
        "/api/chaos/perturb",
        json={"claim_id": "CLM-SYN-001", "perturbation": "pdf_prompt_injection"},
    )
    assert r.status_code == 200
    payload = r.json()
    assert payload["diff"]["prompt_injection_detected"] is True
    assert payload["perturbed"]["decision"]["route"] == "fraud_review"
    assert payload["perturbed"]["decision"]["decision"] == "undetermined"

    # Case Copilot Q&A
    rc = client.post(
        "/api/copilot/ask",
        json={"claim_id": "CLM-SYN-001", "question": "Quel est le montant eligible et la franchise ?"},
    )
    assert rc.status_code == 200
    ans = rc.json()
    assert ans["citation_valid"] is True
    assert "1550" in ans["answer"]


def test_multimodal_upload_and_human_override() -> None:
    sample_doc = (
        b"DOCUMENT SYNTHETIQUE - DEVIS DE REPARATION\n"
        b"Reference: DEV-API-01\n"
        b"Zone: portiere avant gauche\n"
        b"Montant total TTC: 2100 EUR\n"
        b"Date du devis: 2026-11-18\n"
    )
    r = client.post(
        "/api/claims/upload",
        data={
            "claim_id": "CLM-API-TEST-01",
            "policy_id": "POL-SYN-AUTO-001",
            "incident_date": "2026-11-17",
            "incident_type": "collision",
            "description": "Lateral left door parking impact",
            "estimated_amount_eur": "2100",
        },
        files=[("files", ("estimate.txt", sample_doc, "text/plain"))],
    )
    assert r.status_code == 200
    body = r.json()
    assert body["claim_id"] == "CLM-API-TEST-01"
    assert body["schema_valid"] is True

    # Human Adjuster Override persisted to SQLite
    ro = client.post(
        "/api/runs/CLM-API-TEST-01/override",
        json={
            "reviewer_name": "Omar Chekroun",
            "final_decision": "covered",
            "approved_amount_eur": 1800.0,
            "notes": "Verified photo externally.",
        },
    )
    assert ro.status_code == 200
    assert ro.json()["decision"]["human_override"]["reviewer_name"] == "Omar Chekroun"

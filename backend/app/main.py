"""FastAPI Backend Server for VeriClaim Shield (HackShield Graduate Hackathon 2026)."""

from __future__ import annotations

import json
import tempfile
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from app.agents.copilot_agent import answer_case_question
from app.config import settings
from app.orchestrator import VeriClaimOrchestrator, load_sample_claim, load_synthetic_cases
from app.schemas import (
    ClaimIncident,
    ClaimInput,
    CopilotAnswer,
    CopilotQuestionRequest,
    FullPipelineResult,
    HumanOverrideRequest,
    PerturbationRequest,
    PolicyInput,
)
from app.storage import ClaimStorage


app = FastAPI(
    title="VeriClaim Shield API",
    description=(
        "Multimodal explainable automobile insurance claim arbitration & fraud triage prototype "
        "(AXA HackShield Graduate Hackathon 2026 — Yassine Agourd & Omar Chekroun)."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

orchestrator = VeriClaimOrchestrator(enable_dense_rag=True)
storage = ClaimStorage()


def _find_builtin_claim(claim_id: str) -> tuple[ClaimInput, PolicyInput | None, dict[str, Any] | None]:
    claims, policies, expected = load_synthetic_cases()
    for c in claims:
        if c.claim_id == claim_id:
            return c, policies.get(c.policy_id or ""), expected.get(claim_id)

    sample = load_sample_claim()
    if claim_id == sample.claim_id:
        return sample, None, {
            "claim_id": sample.claim_id,
            "coverage_decision": "covered",
            "route": "automatic",
            "fraud_risk": "low",
            "required_citations": ["C-01", "C-05"],
        }

    # Optional VehiDE real-photo demo cases generated after dataset download
    vehide_cases_file = settings.results_dir / "vehide_demo_claims.json"
    if vehide_cases_file.exists():
        raw_vc = json.loads(vehide_cases_file.read_text(encoding="utf-8"))
        for vc in raw_vc:
            if vc["claim_id"] == claim_id:
                c = ClaimInput(**vc)
                return c, policies.get(c.policy_id or ""), vc.get("_expected")

    raise HTTPException(status_code=404, detail=f"Built-in claim '{claim_id}' not found.")


@app.get("/api/health")
def health() -> dict[str, Any]:
    cuda_available = False
    gpu_name = None
    try:
        import torch

        cuda_available = torch.cuda.is_available()
        if cuda_available:
            gpu_name = torch.cuda.get_device_name(0)
    except Exception:
        pass

    return {
        "status": "ok",
        "service": "VeriClaim Shield",
        "team": "IGOV (Yassine Agourd & Omar Chekroun)",
        "cuda_available": cuda_available,
        "gpu_name": gpu_name,
        "llm_mode": "hybrid_litellm" if settings.llm_enabled else "deterministic_local",
        "vehide_yolo_ready": (settings.models_dir / "vehide_yolo.pt").exists(),
        "fraud_lgbm_ready": (settings.models_dir / "fraud_lgbm.joblib").exists(),
        "contract_clauses_loaded": sorted(orchestrator.rag.all_clause_ids()),
    }


@app.get("/api/contract/clauses")
def list_clauses() -> list[dict[str, str]]:
    return [orchestrator.rag.clauses[cid] for cid in sorted(orchestrator.rag.clauses.keys())]


@app.get("/api/cases")
def list_builtin_cases() -> list[dict[str, Any]]:
    claims, policies, expected = load_synthetic_cases()
    sample = load_sample_claim()
    items: list[dict[str, Any]] = []

    for c in claims:
        pol = policies.get(c.policy_id or "")
        items.append(
            {
                "claim_id": c.claim_id,
                "category": "official_synthetic",
                "incident_date": c.incident.date,
                "incident_type": c.incident.type,
                "description": c.incident.description,
                "estimated_amount_eur": c.resolved_estimated_amount(),
                "policy_id": c.policy_id,
                "deductible_eur": pol.deductible_eur if pol else None,
                "attachments_count": len(c.attachments),
                "expected": expected.get(c.claim_id),
            }
        )

    items.append(
        {
            "claim_id": sample.claim_id,
            "category": "sample_demo",
            "incident_date": sample.incident.date,
            "incident_type": sample.incident.type,
            "description": sample.incident.description,
            "estimated_amount_eur": sample.resolved_estimated_amount(),
            "policy_id": sample.policy.get("policy_id") if sample.policy else "POL-SYN-001",
            "deductible_eur": sample.policy.get("deductible_eur") if sample.policy else 300,
            "attachments_count": len(sample.attachments),
            "expected": {
                "coverage_decision": "covered",
                "route": "automatic",
                "fraud_risk": "low",
                "required_citations": ["C-01", "C-05"],
            },
        }
    )

    vehide_cases_file = settings.results_dir / "vehide_demo_claims.json"
    if vehide_cases_file.exists():
        raw_vc = json.loads(vehide_cases_file.read_text(encoding="utf-8"))
        for vc in raw_vc:
            items.append(
                {
                    "claim_id": vc["claim_id"],
                    "category": "vehide_real_photo",
                    "incident_date": vc["incident"]["date"],
                    "incident_type": vc["incident"]["type"],
                    "description": vc["incident"]["description"],
                    "estimated_amount_eur": vc.get("estimated_amount_eur"),
                    "policy_id": vc.get("policy_id"),
                    "deductible_eur": 300,
                    "attachments_count": len(vc.get("attachments", [])),
                    "expected": vc.get("_expected"),
                }
            )

    return items


@app.post("/api/cases/{claim_id}/run", response_model=FullPipelineResult)
async def run_builtin_case(claim_id: str) -> FullPipelineResult:
    claim, policy, _ = _find_builtin_claim(claim_id)
    result = await orchestrator.process_claim(claim, policy_override=policy)
    storage.save_result(result)
    return result


@app.post("/api/claims/process", response_model=FullPipelineResult)
async def process_json_claim(claim: ClaimInput) -> FullPipelineResult:
    result = await orchestrator.process_claim(claim)
    storage.save_result(result)
    return result


@app.post("/api/claims/upload", response_model=FullPipelineResult)
async def upload_multimodal_claim(
    claim_id: str = Form(default=""),
    policy_id: str = Form(default="POL-SYN-AUTO-001"),
    incident_date: str = Form(default="2026-11-17"),
    incident_type: str = Form(default="collision"),
    description: str = Form(default="Lateral impact while parking."),
    estimated_amount_eur: float = Form(default=1850.0),
    tabular_context_json: str = Form(default=""),
    files: list[UploadFile] = File(default=[]),
) -> FullPipelineResult:
    cid = claim_id.strip() or f"CLM-UPL-{uuid.uuid4().hex[:6].upper()}"
    tabular_ctx = None
    if tabular_context_json.strip():
        try:
            tabular_ctx = json.loads(tabular_context_json)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid tabular_context_json: {exc}") from exc

    with tempfile.TemporaryDirectory(prefix="vericlaim_upload_") as tmpdir:
        tmp = Path(tmpdir)
        saved_paths: list[str] = []
        for uf in files:
            if not uf.filename:
                continue
            safe_name = Path(uf.filename).name
            dest = tmp / safe_name
            dest.write_bytes(await uf.read())
            saved_paths.append(str(dest))

        claim = ClaimInput(
            claim_id=cid,
            policy_id=policy_id,
            domain="auto",
            incident=ClaimIncident(
                date=incident_date,
                type=incident_type,
                description=description,
                estimated_amount_eur=estimated_amount_eur,
            ),
            estimated_amount_eur=estimated_amount_eur,
            attachments=saved_paths,
            tabular_context=tabular_ctx,
            base_dir=str(tmp),
        )
        result = await orchestrator.process_claim(claim)
        storage.save_result(result)
        return result


@app.get("/api/runs")
def list_runs() -> list[dict[str, Any]]:
    return storage.list_runs()


@app.get("/api/runs/{claim_id}", response_model=FullPipelineResult)
def get_run(claim_id: str) -> FullPipelineResult:
    res = storage.get_result(claim_id)
    if res is None:
        raise HTTPException(status_code=404, detail=f"No saved run found for '{claim_id}'.")
    return res


@app.post("/api/runs/{claim_id}/override", response_model=FullPipelineResult)
def human_override(claim_id: str, req: HumanOverrideRequest) -> FullPipelineResult:
    updated = storage.save_override(claim_id, req)
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Claim '{claim_id}' not found in review queue.")
    return updated


@app.post("/api/chaos/perturb")
async def run_chaos_perturbation(req: PerturbationRequest) -> dict[str, Any]:
    """Run 1-click Chaos / Perturbation Simulator and return baseline vs perturbed diff."""
    claim, policy, _ = _find_builtin_claim(req.claim_id)
    baseline = await orchestrator.process_claim(claim, policy_override=policy)
    perturbed = await orchestrator.run_perturbation(claim, req.perturbation, policy_override=policy)
    storage.save_result(perturbed)
    return {
        "perturbation": req.perturbation,
        "baseline": baseline.model_dump(mode="json"),
        "perturbed": perturbed.model_dump(mode="json"),
        "diff": {
            "decision_changed": baseline.decision.decision != perturbed.decision.decision,
            "route_changed": baseline.decision.route != perturbed.decision.route,
            "fraud_score_delta": round(perturbed.decision.fraud_score - baseline.decision.fraud_score, 2),
            "new_error_states": [e.value for e in perturbed.decision.error_states],
            "prompt_injection_detected": perturbed.decision.prompt_injection_detected,
            "citation_valid_after": perturbed.decision.citation_validation.valid,
        },
    }


@app.post("/api/copilot/ask", response_model=CopilotAnswer)
async def ask_copilot(req: CopilotQuestionRequest) -> CopilotAnswer:
    saved = storage.get_result(req.claim_id)
    if saved is None:
        claim, policy, _ = _find_builtin_claim(req.claim_id)
        saved = await orchestrator.process_claim(claim, policy_override=policy)
        storage.save_result(saved)
    return answer_case_question(saved, req.question)


@app.get("/api/benchmark")
def get_benchmark_results() -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, fname in [
        ("pipeline_benchmark", "benchmark_metrics.json"),
        ("vehide_vision_metrics", "vehide_metrics.json"),
        ("fraud_ml_metrics", "fraud_ml_metrics.json"),
    ]:
        p = settings.results_dir / fname
        if p.exists():
            out[key] = json.loads(p.read_text(encoding="utf-8"))
        else:
            out[key] = None
    return out

"""Strict Pydantic v2 schemas and JSON Schema Draft 2020-12 validator for VeriClaim."""

from __future__ import annotations

import json
import re
from enum import Enum
from pathlib import Path
from typing import Any, Literal

from jsonschema import Draft202012Validator
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.config import settings


EVIDENCE_ID_PATTERN = re.compile(r"^ev-[a-z0-9-]+$")


class PipelineErrorState(str, Enum):
    INVALID_INPUT = "invalid_input"
    LOW_QUALITY = "low_quality"
    EXTRACTION_FAILED = "extraction_failed"
    CITATION_INVALID = "citation_invalid"
    NEEDS_HUMAN_REVIEW = "needs_human_review"


class SourceType(str, Enum):
    FORM = "form"
    IMAGE = "image"
    PDF = "pdf"
    AUDIO = "audio"
    CONTRACT = "contract"


class EvidenceItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: str = Field(..., description="Unique evidence ID matching ^ev-[a-z0-9-]+$")
    source_type: Literal["form", "image", "pdf", "audio", "contract"]
    source_ref: str = Field(default="", description="Pointer into source artifact")
    claim: str = Field(..., min_length=1, description="Human-readable extracted assertion")
    confidence: float = Field(..., ge=0.0, le=1.0)
    attributes: dict[str, Any] = Field(default_factory=dict)

    @field_validator("evidence_id")
    @classmethod
    def check_evidence_id(cls, v: str) -> str:
        if not EVIDENCE_ID_PATTERN.match(v):
            raise ValueError(f"evidence_id '{v}' does not match ^ev-[a-z0-9-]+$")
        return v


class FraudAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    score: float = Field(..., ge=0.0, le=1.0)
    signals: list[str] = Field(default_factory=list)


class ConsistencyReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["consistent", "ambiguous", "inconsistent"]
    issues: list[str] = Field(default_factory=list)


class EvidenceStore(BaseModel):
    """Typed boundary conforming strictly to contracts/evidence-store.schema.json."""

    model_config = ConfigDict(extra="forbid")

    claim_id: str = Field(..., min_length=1)
    domain: Literal["auto"] = "auto"
    evidences: list[EvidenceItem] = Field(default_factory=list)
    fraud: FraudAssessment = Field(default_factory=lambda: FraudAssessment(score=0.0, signals=[]))
    consistency: ConsistencyReport = Field(
        default_factory=lambda: ConsistencyReport(status="consistent", issues=[])
    )

    def evidence_map(self) -> dict[str, EvidenceItem]:
        return {e.evidence_id: e for e in self.evidences}

    def get_by_source(self, source_type: str) -> list[EvidenceItem]:
        return [e for e in self.evidences if e.source_type == source_type]


_SCHEMA_CACHE: dict[str, Any] | None = None


def validate_evidence_store_schema(
    store: EvidenceStore, schema_path: Path | None = None
) -> tuple[bool, list[str]]:
    """Validate an EvidenceStore dict against the official JSON Schema Draft 2020-12."""
    global _SCHEMA_CACHE
    path = schema_path or settings.contracts_schema_path
    if _SCHEMA_CACHE is None or schema_path is not None:
        schema = json.loads(path.read_text(encoding="utf-8"))
        if schema_path is None:
            _SCHEMA_CACHE = schema
    else:
        schema = _SCHEMA_CACHE

    validator = Draft202012Validator(schema)
    payload = store.model_dump(mode="json")
    errors = [f"{list(err.path)}: {err.message}" for err in validator.iter_errors(payload)]
    return (len(errors) == 0), errors


# ---------------------------------------------------------------------------
# Input & Policy Models
# ---------------------------------------------------------------------------


class AttachmentRef(BaseModel):
    type: Literal["image", "pdf", "audio", "auto"] = "auto"
    path: str


class ClaimIncident(BaseModel):
    date: str
    type: str = "collision"
    location: str | None = None
    description: str
    estimated_amount_eur: float | None = None


class PolicyInput(BaseModel):
    policy_id: str
    product: str = "auto-standard"
    effective_from: str = "2026-01-01"
    effective_to: str = "2026-12-31"
    coverage: list[str] = Field(default_factory=lambda: ["collision_damage"])
    deductible_eur: float = 300.0


class ClaimInput(BaseModel):
    claim_id: str
    policy_id: str | None = None
    domain: str = "auto"
    declared_at: str | None = None
    incident: ClaimIncident
    estimated_amount_eur: float | None = None
    attachments: list[str | AttachmentRef] = Field(default_factory=list)
    reported_by: str = "policyholder"
    policy: dict[str, Any] | None = None
    tabular_context: dict[str, Any] | None = None
    base_dir: str | None = None

    def resolved_estimated_amount(self) -> float | None:
        if self.estimated_amount_eur is not None:
            return float(self.estimated_amount_eur)
        if self.incident.estimated_amount_eur is not None:
            return float(self.incident.estimated_amount_eur)
        return None


class PolicyTerms(BaseModel):
    """Minimal structured policy summary passed to the Blind Arbiter (no raw files)."""

    policy_id: str
    product: str
    effective_from: str
    effective_to: str
    coverage: list[str]
    deductible_eur: float


# ---------------------------------------------------------------------------
# Downstream Reasoning, Citation, Fraud & Traceability Models
# ---------------------------------------------------------------------------


class RetrievedClause(BaseModel):
    clause_id: str
    title: str
    text: str
    score: float
    retrieval_method: str = "hybrid_bm25_dense_rules"
    matched_signals: list[str] = Field(default_factory=list)


class FraudSignalDetail(BaseModel):
    code: str
    label: str
    weight: float
    severity: Literal["low", "medium", "high", "critical"]
    evidence_ids: list[str] = Field(default_factory=list)
    explanation: str


class ShapAttribution(BaseModel):
    feature: str
    value: Any
    shap_value: float
    direction: Literal["increases_risk", "decreases_risk"]


class CitationCheckResult(BaseModel):
    valid: bool
    level1_existence_ok: bool
    level2_scope_ok: bool
    level3_entailment_ok: bool
    invalid_citations: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    checked_evidence_citations: list[str] = Field(default_factory=list)
    checked_clause_citations: list[str] = Field(default_factory=list)


class AgentTraceStep(BaseModel):
    agent: str
    stage: str
    status: Literal["ok", "warning", "degraded", "failed", "skipped"]
    latency_ms: float
    retries: int = 0
    error_state: PipelineErrorState | None = None
    estimated_cost_usd: float = 0.0
    summary: str = ""
    evidence_ids_produced: list[str] = Field(default_factory=list)


class AnnotatedImageArtifact(BaseModel):
    source_path: str
    filename: str
    evidence_id: str
    annotated_base64: str | None = None
    mime_type: str = "image/png"
    detections: list[dict[str, Any]] = Field(default_factory=list)
    blur_score: float | None = None
    quality_status: Literal["ok", "low_quality", "synthetic_svg"] = "ok"


class ClaimDecision(BaseModel):
    """Decision contract aligned with RESULTS_EXPECTATIONS.md."""

    claim_id: str
    decision: Literal["covered", "not_covered", "undetermined"]
    route: Literal["automatic", "human_review", "fraud_review"]
    fraud_score: float = Field(..., ge=0.0, le=1.0)
    fraud_risk: Literal["low", "medium", "high", "unknown"]
    fraud_signals: list[str] = Field(default_factory=list)
    fraud_signal_details: list[FraudSignalDetail] = Field(default_factory=list)
    shap_attributions: list[ShapAttribution] = Field(default_factory=list)
    eligible_amount_eur: float | None = None
    deductible_eur: float | None = None
    estimated_repair_eur: float | None = None
    citations: list[str] = Field(default_factory=list)
    citation_validation: CitationCheckResult
    confidence: float = Field(..., ge=0.0, le=1.0)
    needs_human_review: bool
    explanation: str
    settlement_letter: str = ""
    error_states: list[PipelineErrorState] = Field(default_factory=list)
    consistency_status: Literal["consistent", "ambiguous", "inconsistent"] = "consistent"
    consistency_issues: list[str] = Field(default_factory=list)
    blind_arbiter_verified: bool = True
    blind_arbiter_payload_hash: str = ""
    prompt_injection_detected: bool = False
    llm_mode: Literal["deterministic_local", "hybrid_litellm"] = "deterministic_local"
    human_override: dict[str, Any] | None = None


class FullPipelineResult(BaseModel):
    claim_id: str
    evidence_store: EvidenceStore
    schema_valid: bool
    schema_errors: list[str] = Field(default_factory=list)
    retrieved_clauses: list[RetrievedClause] = Field(default_factory=list)
    decision: ClaimDecision
    trace: list[AgentTraceStep] = Field(default_factory=list)
    total_latency_ms: float = 0.0
    total_cost_usd: float = 0.0
    annotated_images: list[AnnotatedImageArtifact] = Field(default_factory=list)
    raw_attachments_blocked_for_arbiter: bool = True
    blind_arbiter_input_snapshot: dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Interactive API Requests (Adjuster Review, Chaos Simulator, Copilot)
# ---------------------------------------------------------------------------


class HumanOverrideRequest(BaseModel):
    reviewer_name: str = "AXA Adjuster"
    final_decision: Literal["covered", "not_covered", "escalated_siu", "request_documents"]
    approved_amount_eur: float | None = None
    notes: str = ""


class PerturbationRequest(BaseModel):
    claim_id: str
    perturbation: Literal[
        "remove_estimate",
        "tamper_estimate_date",
        "inflate_amount_4x",
        "blur_image",
        "corrupt_image",
        "pdf_prompt_injection",
        "force_hallucinated_citation",
        "wrong_domain",
    ]


class CopilotQuestionRequest(BaseModel):
    claim_id: str
    question: str


class CopilotAnswer(BaseModel):
    claim_id: str
    question: str
    answer: str
    citations: list[str]
    citation_valid: bool
    mode: str

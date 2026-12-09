export interface EvidenceItem {
  evidence_id: string;
  source_type: "form" | "image" | "pdf" | "audio" | "contract";
  source_ref: string;
  claim: string;
  confidence: number;
  attributes: Record<string, unknown>;
}

export interface EvidenceStore {
  claim_id: string;
  domain: "auto";
  evidences: EvidenceItem[];
  fraud: {
    score: number;
    signals: string[];
  };
  consistency: {
    status: "consistent" | "ambiguous" | "inconsistent";
    issues: string[];
  };
}

export interface RetrievedClause {
  clause_id: string;
  title: string;
  text: string;
  score: number;
  retrieval_method: string;
  matched_signals: string[];
}

export interface FraudSignalDetail {
  code: string;
  label: string;
  weight: number;
  severity: "low" | "medium" | "high" | "critical";
  evidence_ids: string[];
  explanation: string;
}

export interface ShapAttribution {
  feature: string;
  value: unknown;
  shap_value: number;
  direction: "increases_risk" | "decreases_risk";
}

export interface CitationCheckResult {
  valid: boolean;
  level1_existence_ok: boolean;
  level2_scope_ok: boolean;
  level3_entailment_ok: boolean;
  invalid_citations: string[];
  warnings: string[];
  checked_evidence_citations: string[];
  checked_clause_citations: string[];
}

export interface AgentTraceStep {
  agent: string;
  stage: string;
  status: "ok" | "warning" | "degraded" | "failed" | "skipped";
  latency_ms: number;
  retries: number;
  error_state: string | null;
  estimated_cost_usd: number;
  summary: string;
  evidence_ids_produced: string[];
}

export interface AnnotatedImageArtifact {
  source_path: string;
  filename: string;
  evidence_id: string;
  annotated_base64: string | null;
  mime_type: string;
  detections: Array<{
    label: string;
    raw_class?: string;
    confidence: number;
    severity: string;
    bbox: number[];
    estimated_cost_eur?: number;
  }>;
  blur_score: number | null;
  quality_status: "ok" | "low_quality" | "synthetic_svg";
}

export interface ClaimDecision {
  claim_id: string;
  decision: "covered" | "not_covered" | "undetermined";
  route: "automatic" | "human_review" | "fraud_review";
  fraud_score: number;
  fraud_risk: "low" | "medium" | "high" | "unknown";
  fraud_signals: string[];
  fraud_signal_details: FraudSignalDetail[];
  shap_attributions: ShapAttribution[];
  eligible_amount_eur: number | null;
  deductible_eur: number | null;
  estimated_repair_eur: number | null;
  citations: string[];
  citation_validation: CitationCheckResult;
  confidence: number;
  needs_human_review: boolean;
  explanation: string;
  settlement_letter: string;
  error_states: string[];
  consistency_status: "consistent" | "ambiguous" | "inconsistent";
  consistency_issues: string[];
  blind_arbiter_verified: boolean;
  blind_arbiter_payload_hash: string;
  prompt_injection_detected: boolean;
  llm_mode: string;
  human_override?: {
    reviewer_name: string;
    final_decision: string;
    approved_amount_eur: number | null;
    notes: string;
    timestamp: string;
  } | null;
}

export interface FullPipelineResult {
  claim_id: string;
  evidence_store: EvidenceStore;
  schema_valid: boolean;
  schema_errors: string[];
  retrieved_clauses: RetrievedClause[];
  decision: ClaimDecision;
  trace: AgentTraceStep[];
  total_latency_ms: number;
  total_cost_usd: number;
  annotated_images: AnnotatedImageArtifact[];
  raw_attachments_blocked_for_arbiter: boolean;
  blind_arbiter_input_snapshot: Record<string, unknown>;
}

export interface BuiltinCaseItem {
  claim_id: string;
  category: string;
  incident_date: string;
  incident_type: string;
  description: string;
  estimated_amount_eur: number | null;
  policy_id: string | null;
  deductible_eur: number | null;
  attachments_count: number;
  expected?: {
    coverage_decision?: string;
    route?: string;
    fraud_risk?: string;
    required_citations?: string[];
  };
}

export interface HealthResponse {
  status: string;
  service: string;
  team: string;
  cuda_available: boolean;
  gpu_name: string | null;
  llm_mode: string;
  vehide_yolo_ready: boolean;
  fraud_lgbm_ready: boolean;
  contract_clauses_loaded: string[];
}

export interface RunSummary {
  claim_id: string;
  updated_at: string;
  decision: string;
  route: string;
  fraud_score: number;
  latency_ms: number;
  needs_human_review: boolean;
  human_override?: {
    reviewer_name: string;
    final_decision: string;
    notes: string;
  } | null;
}

export interface ChaosResponse {
  perturbation: string;
  baseline: FullPipelineResult;
  perturbed: FullPipelineResult;
  diff: {
    decision_changed: boolean;
    route_changed: boolean;
    fraud_score_delta: number;
    new_error_states: string[];
    prompt_injection_detected: boolean;
    citation_valid_after: boolean;
  };
}

export interface CopilotAnswer {
  claim_id: string;
  question: string;
  answer: string;
  citations: string[];
  citation_valid: boolean;
  mode: string;
}

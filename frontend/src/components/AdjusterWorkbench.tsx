"use client";

import React, { useState } from "react";
import {
  ShieldCheck,
  ShieldAlert,
  AlertTriangle,
  Lock,
  FileText,
  Scale,
  Zap,
  MessageSquare,
  Send,
  Copy,
  Check,
  UserCheck,
  Eye,
  Loader2,
  Ban,
  CheckCircle2,
  Sparkles,
} from "lucide-react";
import type { ChaosResponse, CopilotAnswer, FullPipelineResult } from "@/lib/types";
import { api } from "@/lib/api";
import { PipelineGraph } from "./PipelineGraph";

interface Props {
  result: FullPipelineResult;
  sourceBuiltinId: string | null;
  onResultUpdated: (res: FullPipelineResult) => void;
}

const CHAOS_ACTIONS = [
  { id: "remove_estimate", label: "Remove Estimate", hint: "Tests Clause C-03 (Human Review)" },
  { id: "tamper_estimate_date", label: "Tamper Date (-17d)", hint: "Triggers Temporal Paradox (C-04)" },
  { id: "inflate_amount_4x", label: "Inflate Amount 4x", hint: "Cross-Modal Amount Contradiction" },
  { id: "blur_image", label: "Blur Photo", hint: "Triggers OpenCV low_quality Gate" },
  { id: "corrupt_image", label: "Corrupt Image", hint: "Handles Unreadable Bytes" },
  { id: "pdf_prompt_injection", label: "PDF Prompt Injection", hint: "Tests Document Firewall Shield" },
  { id: "force_hallucinated_citation", label: "Force Phantom Citation", hint: "Tests 3-Level Validator Rejection" },
  { id: "wrong_domain", label: "Out-of-Domain Claim", hint: "Triggers invalid_input Guard" },
];

const QUICK_QUESTIONS = [
  "Pourquoi cette decision a-t-elle ete prise ?",
  "Quel est le calcul de la franchise et du montant eligible ?",
  "Quels sont les signaux de fraude ou contradictions detectes ?",
  "Comment prouver que l'arbitre est aveugle aux pieces brutes ?",
];

export function AdjusterWorkbench({ result, sourceBuiltinId, onResultUpdated }: Props) {
  const { decision, evidence_store, retrieved_clauses, annotated_images, trace } = result;

  const [selectedCitation, setSelectedCitation] = useState<string | null>(null);
  const [showBlindProof, setShowBlindProof] = useState(false);

  // Chaos Simulator state
  const [chaosRunning, setChaosRunning] = useState<string | null>(null);
  const [chaosResult, setChaosResult] = useState<ChaosResponse | null>(null);

  // Copilot state
  const [question, setQuestion] = useState("");
  const [copilotLoading, setCopilotLoading] = useState(false);
  const [chatHistory, setChatHistory] = useState<CopilotAnswer[]>([]);

  // Letter copy & human override
  const [copiedLetter, setCopiedLetter] = useState(false);
  const [reviewerName, setReviewerName] = useState("Yassine Agourd (AXA Adjuster)");
  const [overrideDecision, setOverrideDecision] = useState("covered");
  const [overrideAmount, setOverrideAmount] = useState(
    decision.eligible_amount_eur !== null ? String(decision.eligible_amount_eur) : ""
  );
  const [overrideNotes, setOverrideNotes] = useState("");
  const [savingOverride, setSavingOverride] = useState(false);

  const toggleCitation = (cid: string) => {
    setSelectedCitation((prev) => (prev === cid ? null : cid));
  };

  const handleChaos = async (pertId: string) => {
    const targetId = sourceBuiltinId || "CLM-SYN-001";
    setChaosRunning(pertId);
    try {
      const resp = await api.runChaos(targetId, pertId);
      setChaosResult(resp);
    } catch (err) {
      console.error(err);
    } finally {
      setChaosRunning(null);
    }
  };

  const handleAskCopilot = async (qText?: string) => {
    const q = (qText ?? question).trim();
    if (!q) return;
    setCopilotLoading(true);
    try {
      const ans = await api.askCopilot(result.claim_id, q);
      setChatHistory((prev) => [...prev, ans]);
      if (!qText) setQuestion("");
    } catch (err) {
      console.error(err);
    } finally {
      setCopilotLoading(false);
    }
  };

  const handleCopyLetter = async () => {
    await navigator.clipboard.writeText(decision.settlement_letter);
    setCopiedLetter(true);
    setTimeout(() => setCopiedLetter(false), 2000);
  };

  const handleOverrideSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingOverride(true);
    try {
      const updated = await api.overrideRun(result.claim_id, {
        reviewer_name: reviewerName,
        final_decision: overrideDecision,
        approved_amount_eur: overrideAmount ? Number(overrideAmount) : null,
        notes: overrideNotes,
      });
      onResultUpdated(updated);
      setOverrideNotes("");
    } catch (err) {
      console.error(err);
    } finally {
      setSavingOverride(false);
    }
  };

  const heroStyles =
    decision.route === "fraud_review"
      ? "from-rose-950 via-rose-900 to-slate-900 border-rose-500/40"
      : decision.route === "human_review"
      ? "from-amber-950 via-amber-900 to-slate-900 border-amber-500/40"
      : decision.decision === "not_covered"
      ? "from-slate-900 via-slate-800 to-slate-900 border-slate-600"
      : "from-emerald-950 via-teal-900 to-slate-900 border-emerald-500/40";

  return (
    <div className="space-y-6">
      {/* Prompt Injection Firewall Critical Alert */}
      {decision.prompt_injection_detected && (
        <div className="rounded-2xl bg-rose-600 text-white p-4 shadow-md flex items-start gap-3">
          <ShieldAlert className="w-6 h-6 shrink-0 mt-0.5" />
          <div>
            <h3 className="font-bold text-sm uppercase tracking-wide">
              Document Firewall Alert — Adversarial Prompt Injection Neutralized
            </h3>
            <p className="text-xs text-rose-100 mt-0.5">
              Malicious instructions attempting to hijack arbitration or zero-out the fraud score
              were detected inside an attached document, quarantined before reaching the Blind
              Arbiter, and automatically escalated to SIU Fraud Review (Clause C-04).
            </p>
          </div>
        </div>
      )}

      {/* Decision Hero Banner */}
      <div className={`rounded-2xl bg-gradient-to-br ${heroStyles} text-white p-6 border shadow-lg`}>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-2 max-w-3xl">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-xs px-2.5 py-1 rounded-full bg-white/15 font-semibold">
                {result.claim_id}
              </span>
              <span className="text-xs px-2.5 py-1 rounded-full bg-white/15 uppercase font-bold tracking-wide">
                Route: {decision.route.replace("_", " ")}
              </span>
              <button
                onClick={() => setShowBlindProof((v) => !v)}
                className="inline-flex items-center gap-1 text-xs px-2.5 py-1 rounded-full bg-emerald-500/20 border border-emerald-400/40 text-emerald-200 hover:bg-emerald-500/30 transition-colors"
              >
                <Lock className="w-3 h-3" />
                Blind Arbiter Verified ({decision.blind_arbiter_payload_hash})
              </button>
              <span
                className={`text-xs px-2.5 py-1 rounded-full font-semibold ${
                  decision.citation_validation.valid
                    ? "bg-emerald-500/20 text-emerald-200"
                    : "bg-rose-500/30 text-rose-100"
                }`}
              >
                3L Citations: {decision.citation_validation.valid ? "100% VERIFIED" : "REJECTED (citation_invalid)"}
              </span>
            </div>

            <div className="flex items-center gap-3 pt-1">
              {decision.decision === "covered" && <CheckCircle2 className="w-8 h-8 text-emerald-400" />}
              {decision.decision === "not_covered" && <Ban className="w-8 h-8 text-slate-300" />}
              {decision.decision === "undetermined" && <AlertTriangle className="w-8 h-8 text-amber-300" />}
              <h2 className="text-2xl md:text-3xl font-extrabold uppercase tracking-tight">
                {decision.decision.replace("_", " ")}
              </h2>
            </div>

            <p className="text-sm text-slate-200 leading-relaxed">{decision.explanation}</p>

            {/* Click-to-Trace Citation Pills */}
            <div className="pt-2">
              <span className="text-[11px] uppercase tracking-wider text-slate-400 block mb-1.5">
                Interactive Citations (Click any ID to highlight EvidenceStore &amp; Contract Clause):
              </span>
              <div className="flex flex-wrap gap-1.5">
                {decision.citations.map((cid) => {
                  const isInvalid = decision.citation_validation.invalid_citations.includes(cid);
                  const active = selectedCitation === cid;
                  return (
                    <button
                      key={cid}
                      onClick={() => toggleCitation(cid)}
                      className={`text-xs font-mono px-2.5 py-1 rounded-lg border transition-all ${
                        isInvalid
                          ? "bg-rose-600 border-rose-300 text-white line-through"
                          : active
                          ? "bg-yellow-400 border-yellow-200 text-slate-950 font-bold scale-105 shadow"
                          : cid.startsWith("C-")
                          ? "bg-indigo-500/30 border-indigo-300/40 text-indigo-100 hover:bg-indigo-500/50"
                          : "bg-white/10 border-white/25 text-white hover:bg-white/20"
                      }`}
                    >
                      {cid}
                    </button>
                  );
                })}
              </div>
            </div>
          </div>

          {/* Right KPI Strip */}
          <div className="grid grid-cols-2 gap-3 min-w-[260px]">
            <div className="rounded-xl bg-white/10 backdrop-blur p-3.5 border border-white/10">
              <div className="text-[11px] text-slate-300 uppercase">Eligible Payout</div>
              <div className="text-2xl font-extrabold mt-0.5">
                {decision.eligible_amount_eur !== null
                  ? `${decision.eligible_amount_eur.toLocaleString()} €`
                  : "Pending"}
              </div>
              <div className="text-[11px] text-slate-300 mt-0.5">
                Deductible: {decision.deductible_eur ?? 0} €
              </div>
            </div>

            <div className="rounded-xl bg-white/10 backdrop-blur p-3.5 border border-white/10">
              <div className="text-[11px] text-slate-300 uppercase">Fraud Risk Score</div>
              <div className="text-2xl font-extrabold mt-0.5">
                {(decision.fraud_score * 100).toFixed(0)}%
              </div>
              <div className="text-[11px] uppercase font-semibold text-amber-300 mt-0.5">
                Level: {decision.fraud_risk}
              </div>
            </div>

            <div className="rounded-xl bg-white/10 backdrop-blur p-3.5 border border-white/10">
              <div className="text-[11px] text-slate-300 uppercase">Confidence</div>
              <div className="text-xl font-bold mt-0.5">{(decision.confidence * 100).toFixed(0)}%</div>
              <div className="text-[11px] text-slate-300">{decision.consistency_status}</div>
            </div>

            <div className="rounded-xl bg-white/10 backdrop-blur p-3.5 border border-white/10">
              <div className="text-[11px] text-slate-300 uppercase">Human Review</div>
              <div className="text-xl font-bold mt-0.5">
                {decision.needs_human_review ? "REQUIRED" : "AUTO"}
              </div>
              <div className="text-[11px] text-slate-300">{result.total_latency_ms.toFixed(0)} ms</div>
            </div>
          </div>
        </div>

        {/* Collapsible Blind Arbiter Proof-of-Isolation Snapshot */}
        {showBlindProof && (
          <div className="mt-4 pt-4 border-t border-white/15">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-semibold text-emerald-300 flex items-center gap-1.5">
                <Lock className="w-3.5 h-3.5" />
                Proof-of-Blindness Payload Snapshot (Exact Input Received by Blind Arbiter — Zero Raw Files)
              </span>
            </div>
            <pre className="text-[11px] font-mono bg-black/40 rounded-xl p-3 overflow-x-auto text-emerald-200">
              {JSON.stringify(result.blind_arbiter_input_snapshot, null, 2)}
            </pre>
          </div>
        )}
      </div>

      {/* Deterministic Multi-Agent Pipeline Trace */}
      <PipelineGraph
        trace={trace}
        totalLatencyMs={result.total_latency_ms}
        blindHash={decision.blind_arbiter_payload_hash}
        schemaValid={result.schema_valid}
      />

      {/* Main 3-Column Traceability Grid */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
        {/* Column 1: EvidenceStore (5 cols) */}
        <div className="xl:col-span-5 bg-white rounded-2xl border border-slate-200 shadow-sm p-5 flex flex-col">
          <div className="flex items-center justify-between mb-4">
            <h3 className="font-bold text-slate-900 flex items-center gap-2">
              <ShieldCheck className="w-5 h-5 text-axa-navy" />
              Typed EvidenceStore ({evidence_store.evidences.length})
            </h3>
            <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-slate-100 text-slate-600">
              schema-validated
            </span>
          </div>

          <div className="space-y-2.5 overflow-y-auto max-h-[540px] pr-1">
            {evidence_store.evidences.map((ev) => {
              const highlighted = selectedCitation === ev.evidence_id;
              const isCited = decision.citations.includes(ev.evidence_id);
              return (
                <div
                  key={ev.evidence_id}
                  onClick={() => toggleCitation(ev.evidence_id)}
                  className={`cursor-pointer rounded-xl border p-3.5 transition-all ${
                    highlighted
                      ? "bg-yellow-50 border-yellow-400 ring-2 ring-yellow-300 shadow"
                      : isCited
                      ? "bg-indigo-50/35 border-indigo-200 hover:border-indigo-400"
                      : "bg-slate-50/60 border-slate-200 hover:border-slate-300"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 mb-1">
                    <span className="font-mono text-xs font-bold text-axa-navy">
                      {ev.evidence_id}
                    </span>
                    <div className="flex items-center gap-1.5">
                      <span className="text-[10px] uppercase font-semibold px-2 py-0.5 rounded-full bg-white border border-slate-200 text-slate-600">
                        {ev.source_type}
                      </span>
                      <span className="text-[10px] font-mono text-slate-500">
                        {(ev.confidence * 100).toFixed(0)}%
                      </span>
                    </div>
                  </div>
                  <p className="text-xs text-slate-800 leading-relaxed">{ev.claim}</p>
                  <div className="mt-1.5 text-[10px] font-mono text-slate-400 truncate">
                    ref: {ev.source_ref}
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Column 2: Visual Damage Viewer + Fraud & SHAP (4 cols) */}
        <div className="xl:col-span-4 space-y-5">
          {/* Visual Inspection */}
          <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-5">
            <h3 className="font-bold text-slate-900 flex items-center gap-2 mb-3">
              <Eye className="w-5 h-5 text-axa-navy" />
              Vision Specialist Output ({annotated_images.length})
            </h3>
            {annotated_images.length === 0 ? (
              <div className="text-xs text-slate-500 bg-slate-50 rounded-xl p-4 border border-dashed border-slate-200">
                No image evidence attached to this claim.
              </div>
            ) : (
              <div className="space-y-3">
                {annotated_images.map((img) => {
                  const highlighted = selectedCitation === img.evidence_id;
                  return (
                    <div
                      key={img.evidence_id}
                      onClick={() => toggleCitation(img.evidence_id)}
                      className={`cursor-pointer rounded-xl border overflow-hidden transition-all ${
                        highlighted
                          ? "border-yellow-400 ring-2 ring-yellow-300"
                          : "border-slate-200"
                      }`}
                    >
                      {img.annotated_base64 ? (
                        <img
                          src={`data:${img.mime_type};base64,${img.annotated_base64}`}
                          alt={img.filename}
                          className="w-full h-44 object-contain bg-slate-100"
                        />
                      ) : (
                        <div className="h-32 bg-rose-50 flex items-center justify-center text-xs text-rose-700 font-semibold">
                          Unreadable / Corrupted Image Bytes
                        </div>
                      )}
                      <div className="p-2.5 bg-slate-50 flex flex-wrap items-center justify-between gap-1 text-[11px]">
                        <span className="font-mono font-semibold text-slate-700 truncate">
                          {img.filename}
                        </span>
                        <span
                          className={`px-2 py-0.5 rounded-full font-semibold ${
                            img.quality_status === "low_quality"
                              ? "bg-rose-100 text-rose-700"
                              : "bg-emerald-100 text-emerald-700"
                          }`}
                        >
                          {img.detections.length} det · {img.quality_status}
                          {img.blur_score !== null ? ` · blur=${img.blur_score}` : ""}
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Explainable Fraud Engine + LightGBM SHAP */}
          <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-5">
            <div className="flex items-center justify-between mb-3">
              <h3 className="font-bold text-slate-900 flex items-center gap-2">
                <ShieldAlert className="w-5 h-5 text-rose-600" />
                Explainable Fraud Engine
              </h3>
              <span className="text-xs font-mono font-bold px-2.5 py-0.5 rounded-full bg-slate-100">
                Score {(decision.fraud_score * 100).toFixed(0)}%
              </span>
            </div>

            <div className="w-full h-2.5 rounded-full bg-slate-100 overflow-hidden mb-3">
              <div
                className={`h-full rounded-full transition-all ${
                  decision.fraud_score >= 0.5
                    ? "bg-rose-600"
                    : decision.fraud_score >= 0.3
                    ? "bg-amber-500"
                    : "bg-emerald-500"
                }`}
                style={{ width: `${Math.max(6, Math.round(decision.fraud_score * 100))}%` }}
              />
            </div>

            <div className="space-y-2 mb-3">
              {decision.fraud_signal_details.length === 0 ? (
                <p className="text-xs text-slate-600 bg-emerald-50/70 border border-emerald-200 rounded-xl p-3">
                  {decision.fraud_signals[0] || "No material fraud contradictions detected."}
                </p>
              ) : (
                decision.fraud_signal_details.map((sig) => (
                  <div
                    key={sig.code}
                    className="rounded-xl border border-rose-200 bg-rose-50/50 p-3"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold text-rose-900">{sig.label}</span>
                      <span className="text-[11px] font-mono font-bold text-rose-700">
                        +{(sig.weight * 100).toFixed(0)}%
                      </span>
                    </div>
                    <p className="text-[11px] text-rose-800 mt-1">{sig.explanation}</p>
                    {sig.evidence_ids.length > 0 && (
                      <div className="mt-1.5 flex flex-wrap gap-1">
                        {sig.evidence_ids.map((eid) => (
                          <button
                            key={eid}
                            onClick={() => toggleCitation(eid)}
                            className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-white border border-rose-200 text-rose-700 hover:bg-rose-100"
                          >
                            {eid}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>

            {/* SHAP Attributions if Tabular ML used */}
            {decision.shap_attributions.length > 0 && (
              <div className="pt-3 border-t border-slate-200">
                <div className="text-xs font-bold text-slate-800 mb-2">
                  LightGBM TreeSHAP Attributions (Tabular FNOL)
                </div>
                <div className="space-y-1.5">
                  {decision.shap_attributions.map((s) => (
                    <div key={s.feature} className="flex items-center justify-between text-[11px]">
                      <span className="text-slate-700 font-mono truncate max-w-[180px]">
                        {s.feature}={String(s.value)}
                      </span>
                      <span
                        className={`font-mono font-semibold ${
                          s.shap_value >= 0 ? "text-rose-600" : "text-emerald-600"
                        }`}
                      >
                        {s.shap_value >= 0 ? "+" : ""}
                        {s.shap_value.toFixed(3)}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <p className="mt-3 text-[10px] text-slate-500 italic">
              Ethical Guardrail (Clause C-04): Fraud scores indicate risk requiring human SIU review
              and never constitute automated proof of fraud.
            </p>
          </div>
        </div>

        {/* Column 3: Hybrid Legal RAG Clauses (3 cols) */}
        <div className="xl:col-span-3 bg-white rounded-2xl border border-slate-200 shadow-sm p-5">
          <h3 className="font-bold text-slate-900 flex items-center gap-2 mb-3">
            <Scale className="w-5 h-5 text-axa-navy" />
            Hybrid Legal RAG Clauses
          </h3>
          <div className="space-y-2.5">
            {retrieved_clauses.map((cl) => {
              const highlighted = selectedCitation === cl.clause_id;
              const isCited = decision.citations.includes(cl.clause_id);
              return (
                <div
                  key={cl.clause_id}
                  onClick={() => toggleCitation(cl.clause_id)}
                  className={`cursor-pointer rounded-xl border p-3 transition-all ${
                    highlighted
                      ? "bg-yellow-50 border-yellow-400 ring-2 ring-yellow-300 shadow"
                      : isCited
                      ? "bg-indigo-50/50 border-indigo-300"
                      : "bg-slate-50 border-slate-200 opacity-75"
                  }`}
                >
                  <div className="flex items-center justify-between mb-1">
                    <span className="font-mono text-xs font-extrabold text-axa-navy">
                      {cl.clause_id} · {cl.title}
                    </span>
                    <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-white border border-slate-200">
                      {(cl.score * 100).toFixed(0)}%
                    </span>
                  </div>
                  <p className="text-[11px] text-slate-700 leading-relaxed">{cl.text}</p>
                  {isCited && (
                    <span className="inline-block mt-1.5 text-[10px] font-semibold px-2 py-0.5 rounded-full bg-axa-navy text-white">
                      CITED IN DECISION
                    </span>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* ⚡ 1-Click Chaos & Adversarial Perturbation Simulator */}
      <div className="bg-slate-900 text-white rounded-2xl p-6 shadow-md border border-slate-800">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
          <div>
            <h3 className="text-base font-bold flex items-center gap-2">
              <Zap className="w-5 h-5 text-amber-400" />
              1-Click Chaos &amp; Adversarial Stress-Test Simulator
            </h3>
            <p className="text-xs text-slate-400">
              Perturb claim <span className="font-mono text-slate-200">{sourceBuiltinId || "CLM-SYN-001"}</span> live to prove
              resilience against missing docs, blurred photos, PDF prompt injections, and phantom citations.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
          {CHAOS_ACTIONS.map((a) => (
            <button
              key={a.id}
              onClick={() => handleChaos(a.id)}
              disabled={chaosRunning !== null}
              className="text-left rounded-xl bg-white/5 hover:bg-white/15 border border-white/10 hover:border-amber-400/50 p-3 transition-all disabled:opacity-50"
            >
              <div className="flex items-center justify-between text-xs font-semibold text-white">
                <span>{a.label}</span>
                {chaosRunning === a.id && <Loader2 className="w-3.5 h-3.5 animate-spin text-amber-400" />}
              </div>
              <div className="text-[10px] text-slate-400 mt-1">{a.hint}</div>
            </button>
          ))}
        </div>

        {chaosResult && (
          <div className="mt-4 rounded-xl bg-black/40 border border-amber-400/30 p-4 grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
            <div>
              <div className="text-[10px] uppercase text-slate-400 mb-1">Baseline Decision</div>
              <div className="font-bold text-emerald-300">
                {chaosResult.baseline.decision.decision} · {chaosResult.baseline.decision.route}
              </div>
              <div className="text-slate-400 mt-0.5">
                Fraud: {(chaosResult.baseline.decision.fraud_score * 100).toFixed(0)}%
              </div>
            </div>
            <div>
              <div className="text-[10px] uppercase text-amber-300 mb-1">
                After Perturbation ({chaosResult.perturbation})
              </div>
              <div className="font-bold text-amber-200">
                {chaosResult.perturbed.decision.decision} · {chaosResult.perturbed.decision.route}
              </div>
              <div className="text-slate-300 mt-0.5">
                Fraud: {(chaosResult.perturbed.decision.fraud_score * 100).toFixed(0)}% (Δ{" "}
                {chaosResult.diff.fraud_score_delta >= 0 ? "+" : ""}
                {(chaosResult.diff.fraud_score_delta * 100).toFixed(0)}%) · Errors:{" "}
                <span className="font-mono text-rose-300">
                  {chaosResult.diff.new_error_states.join(", ") || "none"}
                </span>
              </div>
            </div>
            <div className="flex flex-col justify-between">
              <p className="text-[11px] text-slate-300 line-clamp-3">
                {chaosResult.perturbed.decision.explanation}
              </p>
              <button
                onClick={() => onResultUpdated(chaosResult.perturbed)}
                className="mt-2 self-start text-[11px] font-semibold px-3 py-1 rounded-lg bg-amber-400 text-slate-950 hover:bg-amber-300"
              >
                Inspect Perturbed Case Full View →
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Bottom Row: Grounded Case Copilot + Settlement Letter & Human Override */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Case Copilot */}
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-5 flex flex-col">
          <h3 className="font-bold text-slate-900 flex items-center gap-2 mb-2">
            <MessageSquare className="w-5 h-5 text-axa-navy" />
            Grounded Case Copilot (EvidenceStore Q&amp;A)
          </h3>
          <p className="text-xs text-slate-500 mb-3">
            Ask any question about this claim. Answers are strictly grounded in the EvidenceStore
            and validated for citation existence.
          </p>

          <div className="flex flex-wrap gap-1.5 mb-3">
            {QUICK_QUESTIONS.map((q) => (
              <button
                key={q}
                onClick={() => handleAskCopilot(q)}
                className="text-[11px] px-2.5 py-1 rounded-full bg-indigo-50 hover:bg-indigo-100 text-indigo-800 transition-colors"
              >
                {q}
              </button>
            ))}
          </div>

          <div className="flex-1 bg-slate-50 rounded-xl border border-slate-200 p-3 space-y-3 min-h-[160px] max-h-[260px] overflow-y-auto mb-3">
            {chatHistory.length === 0 ? (
              <div className="h-full flex items-center justify-center text-xs text-slate-400">
                Select a quick prompt above or type a question below...
              </div>
            ) : (
              chatHistory.map((msg, idx) => (
                <div key={idx} className="space-y-1.5">
                  <div className="text-xs font-semibold text-slate-900">Q: {msg.question}</div>
                  <div className="text-xs text-slate-700 bg-white rounded-lg p-2.5 border border-slate-200">
                    <p>{msg.answer}</p>
                    <div className="mt-2 flex flex-wrap items-center gap-1">
                      <Sparkles className="w-3 h-3 text-emerald-600" />
                      {msg.citations.map((c) => (
                        <button
                          key={c}
                          onClick={() => toggleCitation(c)}
                          className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-800 hover:bg-indigo-100"
                        >
                          {c}
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
              ))
            )}
          </div>

          <div className="flex gap-2">
            <input
              type="text"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleAskCopilot()}
              placeholder="Interroger le dossier (ex: Pourquoi la clause C-04 est citee ?)..."
              className="flex-1 rounded-xl border border-slate-300 px-3 py-2 text-xs"
            />
            <button
              onClick={() => handleAskCopilot()}
              disabled={copilotLoading}
              className="px-4 py-2 rounded-xl bg-axa-navy hover:bg-indigo-900 text-white text-xs font-semibold flex items-center gap-1.5 disabled:opacity-50"
            >
              {copilotLoading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
              Ask
            </button>
          </div>
        </div>

        {/* Settlement Letter + Human Adjuster Override */}
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-5 space-y-4">
          <div>
            <div className="flex items-center justify-between mb-2">
              <h3 className="font-bold text-slate-900 flex items-center gap-2">
                <FileText className="w-5 h-5 text-axa-navy" />
                Draft Settlement / Notification Letter
              </h3>
              <button
                onClick={handleCopyLetter}
                className="inline-flex items-center gap-1 text-xs px-2.5 py-1 rounded-lg border border-slate-200 hover:bg-slate-50 text-slate-700"
              >
                {copiedLetter ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
                {copiedLetter ? "Copied" : "Copy"}
              </button>
            </div>
            <pre className="whitespace-pre-wrap font-sans text-xs text-slate-700 bg-slate-50 border border-slate-200 rounded-xl p-3.5 max-h-[180px] overflow-y-auto leading-relaxed">
              {decision.settlement_letter}
            </pre>
          </div>

          <div className="pt-3 border-t border-slate-200">
            <h4 className="font-bold text-sm text-slate-900 flex items-center gap-2 mb-2.5">
              <UserCheck className="w-4 h-4 text-axa-navy" />
              Human-in-the-Loop Adjuster Sign-Off
            </h4>
            {decision.human_override && (
              <div className="mb-3 p-2.5 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-900">
                <strong>Recorded Sign-Off:</strong> {decision.human_override.final_decision} by{" "}
                {decision.human_override.reviewer_name}
                {decision.human_override.notes ? ` — "${decision.human_override.notes}"` : ""}
              </div>
            )}
            <form onSubmit={handleOverrideSubmit} className="grid grid-cols-2 gap-2.5">
              <input
                type="text"
                value={reviewerName}
                onChange={(e) => setReviewerName(e.target.value)}
                placeholder="Adjuster Name"
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <select
                value={overrideDecision}
                onChange={(e) => setOverrideDecision(e.target.value)}
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs bg-white"
              >
                <option value="covered">Approve Coverage</option>
                <option value="not_covered">Decline Coverage</option>
                <option value="request_documents">Request Additional Documents</option>
                <option value="escalated_siu">Escalate to SIU Investigation</option>
              </select>
              <input
                type="number"
                value={overrideAmount}
                onChange={(e) => setOverrideAmount(e.target.value)}
                placeholder="Approved EUR (optional)"
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <input
                type="text"
                value={overrideNotes}
                onChange={(e) => setOverrideNotes(e.target.value)}
                placeholder="Audit rationale note..."
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <button
                type="submit"
                disabled={savingOverride}
                className="col-span-2 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold transition-colors disabled:opacity-50"
              >
                {savingOverride ? "Saving Decision..." : "Record Human Adjuster Decision (Audit Log)"}
              </button>
            </form>
          </div>
        </div>
      </div>
    </div>
  );
}

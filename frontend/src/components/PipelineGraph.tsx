"use client";

import React from "react";
import {
  CheckCircle2,
  AlertTriangle,
  XCircle,
  Lock,
  Cpu,
  Clock,
  ShieldAlert,
  MinusCircle,
} from "lucide-react";
import type { AgentTraceStep } from "@/lib/types";

interface Props {
  trace: AgentTraceStep[];
  totalLatencyMs: number;
  blindHash: string;
  schemaValid: boolean;
}

const LABELS: Record<string, string> = {
  intake_classifier: "Intake & Domain Guard",
  form_specialist: "Form & Policy Agent",
  vision_specialist: "Vision (VehiDE GPU)",
  document_specialist: "PDF / Firewall Agent",
  audio_specialist: "Audio (Whisper)",
  consistency_auditor: "Consistency Auditor",
  fraud_aggregator: "Fraud ML + SHAP",
  contract_rag_reasoner: "Hybrid Legal RAG",
  blind_arbiter: "Blind Arbiter + 3L Validator",
  letter_writer: "Settlement Writer",
};

export function PipelineGraph({ trace, totalLatencyMs, blindHash, schemaValid }: Props) {
  const statusIcon = (s: AgentTraceStep["status"]) => {
    switch (s) {
      case "ok":
        return <CheckCircle2 className="w-4 h-4 text-emerald-500 shrink-0" />;
      case "warning":
        return <ShieldAlert className="w-4 h-4 text-amber-500 shrink-0" />;
      case "degraded":
        return <AlertTriangle className="w-4 h-4 text-orange-500 shrink-0" />;
      case "failed":
        return <XCircle className="w-4 h-4 text-rose-500 shrink-0" />;
      default:
        return <MinusCircle className="w-4 h-4 text-slate-400 shrink-0" />;
    }
  };

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-5">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <div className="flex items-center gap-2">
          <Cpu className="w-5 h-5 text-axa-navy" />
          <h3 className="font-semibold text-slate-900">
            Deterministic Multi-Agent Execution Trace
          </h3>
          <span className="text-xs px-2.5 py-0.5 rounded-full bg-indigo-50 text-indigo-700 font-medium">
            Code-Orchestrated Async DAG
          </span>
        </div>
        <div className="flex items-center gap-3 text-xs">
          <span
            className={`px-2.5 py-1 rounded-full font-medium ${
              schemaValid ? "bg-emerald-50 text-emerald-700" : "bg-rose-50 text-rose-700"
            }`}
          >
            JSON Schema 2020-12: {schemaValid ? "VALID" : "INVALID"}
          </span>
          <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-slate-900 text-white font-mono">
            <Lock className="w-3 h-3 text-emerald-400" />
            Blind Hash: {blindHash}
          </span>
          <span className="inline-flex items-center gap-1 text-slate-600 font-medium">
            <Clock className="w-3.5 h-3.5" />
            {totalLatencyMs.toFixed(1)} ms
          </span>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-5 gap-2.5">
        {trace.map((step, i) => {
          const isBlind = step.agent === "blind_arbiter";
          return (
            <div
              key={`${step.agent}-${i}`}
              className={`rounded-xl border p-3 transition-all ${
                isBlind
                  ? "bg-slate-900 text-white border-indigo-500 ring-2 ring-indigo-500/20"
                  : step.status === "warning" || step.status === "degraded"
                  ? "bg-amber-50/60 border-amber-300"
                  : step.status === "failed"
                  ? "bg-rose-50/70 border-rose-300"
                  : "bg-slate-50/70 border-slate-200"
              }`}
            >
              <div className="flex items-center justify-between gap-1.5 mb-1">
                <div className="flex items-center gap-1.5 min-w-0">
                  {statusIcon(step.status)}
                  <span
                    className={`text-xs font-semibold truncate ${
                      isBlind ? "text-white" : "text-slate-800"
                    }`}
                  >
                    {LABELS[step.agent] || step.agent}
                  </span>
                </div>
                <span
                  className={`text-[10px] font-mono shrink-0 ${
                    isBlind ? "text-indigo-300" : "text-slate-500"
                  }`}
                >
                  {step.latency_ms.toFixed(1)}ms
                </span>
              </div>
              <p
                className={`text-[11px] leading-snug line-clamp-2 ${
                  isBlind ? "text-slate-300" : "text-slate-600"
                }`}
                title={step.summary}
              >
                {step.summary}
              </p>
              {step.error_state && (
                <span className="inline-block mt-1.5 text-[10px] font-mono uppercase px-1.5 py-0.5 rounded bg-rose-100 text-rose-800">
                  {step.error_state}
                </span>
              )}
              {step.evidence_ids_produced.length > 0 && (
                <div className="mt-1.5 flex flex-wrap gap-1">
                  {step.evidence_ids_produced.slice(0, 2).map((eid) => (
                    <span
                      key={eid}
                      className="text-[9px] font-mono px-1.5 py-0.5 rounded bg-white border border-slate-200 text-slate-600 truncate max-w-full"
                    >
                      {eid}
                    </span>
                  ))}
                  {step.evidence_ids_produced.length > 2 && (
                    <span className="text-[9px] text-slate-400">
                      +{step.evidence_ids_produced.length - 2}
                    </span>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

"use client";

import React, { useState } from "react";
import {
  Play,
  Upload,
  FileImage,
  FileText,
  Mic,
  Sparkles,
  CheckCircle2,
  AlertTriangle,
  ShieldAlert,
  Ban,
  Loader2,
} from "lucide-react";
import type { BuiltinCaseItem, FullPipelineResult } from "@/lib/types";
import { api } from "@/lib/api";

interface Props {
  cases: BuiltinCaseItem[];
  onResultReady: (res: FullPipelineResult, sourceClaimId?: string) => void;
}

const TABULAR_PRESETS: Record<string, { label: string; json: string }> = {
  none: { label: "No Historical FNOL Profile (Cross-Modal Only)", json: "" },
  low_risk: {
    label: "Low-Risk Policyholder History (LightGBM + SHAP)",
    json: JSON.stringify({
      AccidentArea: "Urban",
      Fault: "Third Party",
      PolicyType: "Sedan - Liability",
      VehiclePrice: "20000 to 29000",
      Deductible: 400,
      PastNumberOfClaims: "none",
      AgeOfPolicyHolder: "36 to 40",
      BasePolicy: "Liability",
      PoliceReportFiled: "Yes",
      WitnessPresent: "Yes",
    }),
  },
  high_risk: {
    label: "High-Propensity FNOL Profile (LightGBM + SHAP Demo)",
    json: JSON.stringify({
      AccidentArea: "Rural",
      Fault: "Policy Holder",
      PolicyType: "Sedan - All Perils",
      VehiclePrice: "more than 69000",
      Deductible: 300,
      PastNumberOfClaims: "more than 4",
      AgeOfPolicyHolder: "26 to 30",
      BasePolicy: "All Perils",
      PoliceReportFiled: "No",
      WitnessPresent: "No",
      Days_Policy_Accident: "1 to 7",
    }),
  },
};

export function ClientIntake({ cases, onResultReady }: Props) {
  const [runningId, setRunningId] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Custom upload form state
  const [policyId, setPolicyId] = useState("POL-SYN-AUTO-001");
  const [incidentDate, setIncidentDate] = useState("2026-11-17");
  const [incidentType, setIncidentType] = useState("collision");
  const [estimatedAmount, setEstimatedAmount] = useState("1850");
  const [description, setDescription] = useState(
    "Lateral collision on front left door while exiting urban parking lot."
  );
  const [tabularPreset, setTabularPreset] = useState("none");
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);

  const handleRunCase = async (claimId: string) => {
    setError(null);
    setRunningId(claimId);
    try {
      const res = await api.runCase(claimId);
      onResultReady(res, claimId);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to run case");
    } finally {
      setRunningId(null);
    }
  };

  const handleUploadSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append("policy_id", policyId);
      fd.append("incident_date", incidentDate);
      fd.append("incident_type", incidentType);
      fd.append("description", description);
      fd.append("estimated_amount_eur", estimatedAmount);
      if (TABULAR_PRESETS[tabularPreset]?.json) {
        fd.append("tabular_context_json", TABULAR_PRESETS[tabularPreset].json);
      }
      for (const f of selectedFiles) {
        fd.append("files", f);
      }
      const res = await api.uploadClaim(fd);
      onResultReady(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  const expectedBadge = (c: BuiltinCaseItem) => {
    const route = c.expected?.route;
    const dec = c.expected?.coverage_decision;
    if (route === "fraud_review") {
      return (
        <span className="inline-flex items-center gap-1 text-[11px] font-semibold px-2 py-0.5 rounded-full bg-rose-100 text-rose-800">
          <ShieldAlert className="w-3 h-3" /> Fraud Review (C-04)
        </span>
      );
    }
    if (route === "human_review") {
      return (
        <span className="inline-flex items-center gap-1 text-[11px] font-semibold px-2 py-0.5 rounded-full bg-amber-100 text-amber-800">
          <AlertTriangle className="w-3 h-3" /> Human Review (C-03)
        </span>
      );
    }
    if (dec === "not_covered") {
      return (
        <span className="inline-flex items-center gap-1 text-[11px] font-semibold px-2 py-0.5 rounded-full bg-slate-200 text-slate-800">
          <Ban className="w-3 h-3" /> Not Covered (C-02)
        </span>
      );
    }
    return (
      <span className="inline-flex items-center gap-1 text-[11px] font-semibold px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800">
        <CheckCircle2 className="w-3 h-3" /> Covered Auto (C-01/C-05)
      </span>
    );
  };

  return (
    <div className="space-y-6">
      {error && (
        <div className="p-4 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-sm">
          {error}
        </div>
      )}

      {/* Official + VehiDE Live Demo Scenarios */}
      <section className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
          <div>
            <h2 className="text-lg font-bold text-slate-900 flex items-center gap-2">
              <Sparkles className="w-5 h-5 text-axa-navy" />
              Official Evaluation &amp; VehiDE Live Scenarios
            </h2>
            <p className="text-sm text-slate-500">
              Launch any mandatory HackShield case or real VehiDE photo claim through the full
              multimodal pipeline and Blind Arbiter.
            </p>
          </div>
          <span className="text-xs px-3 py-1 rounded-full bg-slate-100 text-slate-700 font-medium">
            {cases.length} Ready Scenarios
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {cases.map((c) => (
            <div
              key={c.claim_id}
              className="group rounded-xl border border-slate-200 hover:border-axa-navy/50 hover:shadow-md transition-all p-4 flex flex-col justify-between bg-slate-50/40"
            >
              <div>
                <div className="flex items-center justify-between gap-2 mb-2">
                  <span className="font-mono font-bold text-sm text-slate-900">
                    {c.claim_id}
                  </span>
                  {expectedBadge(c)}
                </div>
                <div className="flex items-center gap-2 text-[11px] text-slate-500 mb-2">
                  <span className="px-1.5 py-0.5 rounded bg-white border border-slate-200 font-mono">
                    {c.policy_id}
                  </span>
                  <span>{c.incident_date}</span>
                  {c.category === "vehide_real_photo" && (
                    <span className="px-1.5 py-0.5 rounded bg-indigo-100 text-indigo-800 font-semibold">
                      Real VehiDE Photo
                    </span>
                  )}
                </div>
                <p className="text-xs text-slate-700 line-clamp-2 mb-3">{c.description}</p>
              </div>

              <div className="flex items-center justify-between pt-3 border-t border-slate-200/80">
                <div className="text-xs text-slate-600">
                  Declared:{" "}
                  <span className="font-semibold text-slate-900">
                    {c.estimated_amount_eur ? `${c.estimated_amount_eur.toLocaleString()} €` : "N/A"}
                  </span>{" "}
                  · {c.attachments_count} file(s)
                </div>
                <button
                  onClick={() => handleRunCase(c.claim_id)}
                  disabled={runningId !== null}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-axa-navy hover:bg-indigo-900 text-white text-xs font-semibold transition-colors disabled:opacity-50"
                >
                  {runningId === c.claim_id ? (
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  ) : (
                    <Play className="w-3.5 h-3.5" />
                  )}
                  Analyze
                </button>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Custom Multimodal Claim Submission (Client Portal) */}
      <section className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6">
        <div className="mb-5">
          <h2 className="text-lg font-bold text-slate-900 flex items-center gap-2">
            <Upload className="w-5 h-5 text-axa-navy" />
            Client Claim Submission Portal (4 Modalities)
          </h2>
          <p className="text-sm text-slate-500">
            Upload real car damage photos (JPG/PNG analyzed by VehiDE YOLOv8s GPU), PDF/TXT repair
            estimates (scanned by Prompt-Injection Firewall), and voice declarations (WAV/MP3/JSON).
          </p>
        </div>

        <form onSubmit={handleUploadSubmit} className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Insurance Policy
                </label>
                <select
                  value={policyId}
                  onChange={(e) => setPolicyId(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white"
                >
                  <option value="POL-SYN-AUTO-001">POL-SYN-AUTO-001 (Premium · 300€ ded.)</option>
                  <option value="POL-SYN-AUTO-002">POL-SYN-AUTO-002 (Premium · 500€ ded.)</option>
                  <option value="POL-SYN-AUTO-003">POL-SYN-AUTO-003 (Standard · 750€ ded.)</option>
                  <option value="POL-SYN-AUTO-004">POL-SYN-AUTO-004 (Basic · Liability only)</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Incident Date
                </label>
                <input
                  type="date"
                  value={incidentDate}
                  onChange={(e) => setIncidentDate(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  required
                />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Incident Type
                </label>
                <select
                  value={incidentType}
                  onChange={(e) => setIncidentType(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white"
                >
                  <option value="collision">Collision</option>
                  <option value="mechanical_failure">Mechanical Failure (Excluded C-02)</option>
                  <option value="glass">Glass / Windshield</option>
                  <option value="theft">Theft</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Declared Estimated Amount (EUR)
                </label>
                <input
                  type="number"
                  value={estimatedAmount}
                  onChange={(e) => setEstimatedAmount(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  required
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Incident Description
              </label>
              <textarea
                rows={3}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                required
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Historical FNOL Risk Profile (Optional LightGBM + SHAP Fusion)
              </label>
              <select
                value={tabularPreset}
                onChange={(e) => setTabularPreset(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm bg-white"
              >
                {Object.entries(TABULAR_PRESETS).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="flex flex-col justify-between space-y-4">
            <div className="border-2 border-dashed border-slate-300 hover:border-axa-navy rounded-2xl p-6 text-center bg-slate-50/70 transition-colors">
              <div className="flex justify-center gap-3 text-slate-400 mb-3">
                <FileImage className="w-7 h-7 text-indigo-500" />
                <FileText className="w-7 h-7 text-emerald-500" />
                <Mic className="w-7 h-7 text-amber-500" />
              </div>
              <p className="text-sm font-semibold text-slate-800 mb-1">
                Attach Multimodal Claim Files
              </p>
              <p className="text-xs text-slate-500 mb-4">
                Vehicle photos (.jpg, .png, .svg), repair quotes (.pdf, .txt), or audio (.wav, .mp3, .json)
              </p>
              <input
                type="file"
                multiple
                accept=".jpg,.jpeg,.png,.webp,.svg,.pdf,.txt,.wav,.mp3,.m4a,.json"
                onChange={(e) => setSelectedFiles(Array.from(e.target.files || []))}
                className="block mx-auto text-xs text-slate-600 file:mr-3 file:py-1.5 file:px-3 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-axa-navy file:text-white hover:file:bg-indigo-900 cursor-pointer"
              />
              {selectedFiles.length > 0 && (
                <div className="mt-4 flex flex-wrap justify-center gap-1.5">
                  {selectedFiles.map((f) => (
                    <span
                      key={f.name}
                      className="text-xs px-2.5 py-1 rounded-full bg-white border border-slate-200 text-slate-700 font-mono"
                    >
                      {f.name} ({Math.round(f.size / 1024)} KB)
                    </span>
                  ))}
                </div>
              )}
            </div>

            <button
              type="submit"
              disabled={uploading}
              className="w-full py-3 px-5 rounded-xl bg-axa-navy hover:bg-indigo-900 text-white font-semibold text-sm flex items-center justify-center gap-2 shadow-sm transition-colors disabled:opacity-50"
            >
              {uploading ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" /> Processing Multimodal Pipeline...
                </>
              ) : (
                <>
                  <Sparkles className="w-4 h-4" /> Submit Claim to VeriClaim Shield
                </>
              )}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}

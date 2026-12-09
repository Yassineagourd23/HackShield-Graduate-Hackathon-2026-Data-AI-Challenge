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

const TABULAR_PRESETS: Record<string, { label: string; json: string }> = {
  none: { label: "Aucun profil historique FNOL (Cross-Modal uniquement)", json: "" },
  low_risk: {
    label: "Profil assuré faible risque (LightGBM + SHAP)",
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
    label: "Profil assuré risque élevé (Démo LightGBM + SHAP)",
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

export function ScenariosView({
  cases,
  onResultReady,
  onError,
}: {
  cases: BuiltinCaseItem[];
  onResultReady: (res: FullPipelineResult, sourceClaimId?: string) => void;
  onError: (msg: string | null) => void;
}) {
  const [runningId, setRunningId] = useState<string | null>(null);

  const handleRunCase = async (claimId: string) => {
    onError(null);
    setRunningId(claimId);
    try {
      const res = await api.runCase(claimId);
      onResultReady(res, claimId);
    } catch (e) {
      onError(e instanceof Error ? e.message : "Erreur lors de l'exécution du dossier");
    } finally {
      setRunningId(null);
    }
  };

  const expectedBadge = (c: BuiltinCaseItem) => {
    const route = c.expected?.route;
    const dec = c.expected?.coverage_decision;
    if (route === "fraud_review") {
      return (
        <span className="inline-flex items-center gap-1 text-[11px] font-semibold px-2.5 py-0.5 rounded-full bg-rose-100 text-rose-800">
          <ShieldAlert className="w-3 h-3" /> Revue Fraude (C-04)
        </span>
      );
    }
    if (route === "human_review") {
      return (
        <span className="inline-flex items-center gap-1 text-[11px] font-semibold px-2.5 py-0.5 rounded-full bg-amber-100 text-amber-800">
          <AlertTriangle className="w-3 h-3" /> Revue Humaine (C-03)
        </span>
      );
    }
    if (dec === "not_covered") {
      return (
        <span className="inline-flex items-center gap-1 text-[11px] font-semibold px-2.5 py-0.5 rounded-full bg-slate-200 text-slate-800">
          <Ban className="w-3 h-3" /> Exclu (C-02)
        </span>
      );
    }
    return (
      <span className="inline-flex items-center gap-1 text-[11px] font-semibold px-2.5 py-0.5 rounded-full bg-emerald-100 text-emerald-800">
        <CheckCircle2 className="w-3 h-3" /> Couvert Auto (C-01/C-05)
      </span>
    );
  };

  return (
    <div className="space-y-5">
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-5">
          <div>
            <h2 className="text-lg font-bold text-slate-900 flex items-center gap-2">
              <Sparkles className="w-5 h-5 text-axa-navy" />
              Scénarios d&apos;Évaluation Officiels &amp; Photos Réelles VehiDE
            </h2>
            <p className="text-sm text-slate-500 mt-0.5">
              Sélectionnez un dossier pour lancer la chaîne multimodale complète et l&apos;Arbitre Aveugle.
            </p>
          </div>
          <span className="text-xs px-3 py-1 rounded-full bg-indigo-50 text-indigo-700 font-semibold">
            {cases.length} dossiers prêts
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {cases.map((c) => (
            <div
              key={c.claim_id}
              className="rounded-xl border border-slate-200 hover:border-axa-navy/60 hover:shadow-md transition-all p-5 flex flex-col justify-between bg-slate-50/40"
            >
              <div>
                <div className="flex items-center justify-between gap-2 mb-2.5">
                  <span className="font-mono font-bold text-sm text-slate-900">
                    {c.claim_id}
                  </span>
                  {expectedBadge(c)}
                </div>
                <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-500 mb-2.5">
                  <span className="px-2 py-0.5 rounded bg-white border border-slate-200 font-mono">
                    {c.policy_id}
                  </span>
                  <span>{c.incident_date}</span>
                  {c.category === "vehide_real_photo" && (
                    <span className="px-2 py-0.5 rounded bg-indigo-100 text-indigo-800 font-semibold">
                      Photo réelle VehiDE (GPU)
                    </span>
                  )}
                </div>
                <p className="text-xs text-slate-700 leading-relaxed mb-4">{c.description}</p>
              </div>

              <div className="flex items-center justify-between pt-3.5 border-t border-slate-200/80">
                <div className="text-xs text-slate-600">
                  Déclaré :{" "}
                  <span className="font-semibold text-slate-900">
                    {c.estimated_amount_eur ? `${c.estimated_amount_eur.toLocaleString()} €` : "N/A"}
                  </span>{" "}
                  · {c.attachments_count} pièce(s)
                </div>
                <button
                  onClick={() => handleRunCase(c.claim_id)}
                  disabled={runningId !== null}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-axa-navy hover:bg-indigo-900 text-white text-xs font-semibold transition-colors disabled:opacity-50"
                >
                  {runningId === c.claim_id ? (
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  ) : (
                    <Play className="w-3.5 h-3.5" />
                  )}
                  Analyser
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

export function UploadClaimView({
  onResultReady,
  onError,
}: {
  onResultReady: (res: FullPipelineResult, sourceClaimId?: string) => void;
  onError: (msg: string | null) => void;
}) {
  const [uploading, setUploading] = useState(false);

  const [policyId, setPolicyId] = useState("POL-SYN-AUTO-001");
  const [incidentDate, setIncidentDate] = useState("2026-11-17");
  const [incidentType, setIncidentType] = useState("collision");
  const [estimatedAmount, setEstimatedAmount] = useState("1850");
  const [description, setDescription] = useState(
    "Choc latéral sur la portière avant gauche lors d'une manœuvre de stationnement."
  );
  const [tabularPreset, setTabularPreset] = useState("none");
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);

  const handleUploadSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    onError(null);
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
      onError(err instanceof Error ? err.message : "Échec de l'envoi du dossier");
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6">

      <div className="mb-6">
        <h2 className="text-lg font-bold text-slate-900 flex items-center gap-2">
          <Upload className="w-5 h-5 text-axa-navy" />
          Déposer un Nouveau Sinistre Multimodal (4 Modalités)
        </h2>
        <p className="text-sm text-slate-500 mt-0.5">
          Joignez vos photos de dommages (analysées par VehiDE YOLOv8s GPU), devis PDF/TXT (filtrés par le
          Document Firewall) et déclaration audio (WAV/MP3/JSON).
        </p>
      </div>

      <form onSubmit={handleUploadSubmit} className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                Police d&apos;assurance
              </label>
              <select
                value={policyId}
                onChange={(e) => setPolicyId(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3 py-2.5 text-sm bg-white"
              >
                <option value="POL-SYN-AUTO-001">POL-SYN-AUTO-001 (Premium · 300€)</option>
                <option value="POL-SYN-AUTO-002">POL-SYN-AUTO-002 (Premium · 500€)</option>
                <option value="POL-SYN-AUTO-003">POL-SYN-AUTO-003 (Standard · 750€)</option>
                <option value="POL-SYN-AUTO-004">POL-SYN-AUTO-004 (Basic · Tiers seul)</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                Date du sinistre
              </label>
              <input
                type="date"
                value={incidentDate}
                onChange={(e) => setIncidentDate(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3 py-2.5 text-sm"
                required
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                Type de sinistre
              </label>
              <select
                value={incidentType}
                onChange={(e) => setIncidentType(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3 py-2.5 text-sm bg-white"
              >
                <option value="collision">Collision</option>
                <option value="mechanical_failure">Panne mécanique (Exclue C-02)</option>
                <option value="glass">Bris de glace</option>
                <option value="theft">Vol</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                Montant estimé déclaré (EUR)
              </label>
              <input
                type="number"
                value={estimatedAmount}
                onChange={(e) => setEstimatedAmount(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3 py-2.5 text-sm"
                required
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1.5">
              Description de l&apos;incident
            </label>
            <textarea
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3 py-2.5 text-sm"
              required
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1.5">
              Historique FNOL (Optionnel — Fusion LightGBM + TreeSHAP)
            </label>
            <select
              value={tabularPreset}
              onChange={(e) => setTabularPreset(e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3 py-2.5 text-sm bg-white"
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
          <div className="flex-1 flex flex-col items-center justify-center border-2 border-dashed border-slate-300 hover:border-axa-navy rounded-2xl p-8 text-center bg-slate-50/70 transition-colors">
            <div className="flex justify-center gap-4 mb-4">
              <FileImage className="w-8 h-8 text-indigo-500" />
              <FileText className="w-8 h-8 text-emerald-500" />
              <Mic className="w-8 h-8 text-amber-500" />
            </div>
            <p className="text-sm font-semibold text-slate-800 mb-1">
              Importer les pièces du dossier
            </p>
            <p className="text-xs text-slate-500 mb-5 max-w-sm">
              Photos (.jpg, .png, .svg), devis (.pdf, .txt — testez les fichiers dans demo_assets/) ou
              déclarations audio (.wav, .mp3, .json)
            </p>
            <input
              type="file"
              multiple
              accept=".jpg,.jpeg,.png,.webp,.svg,.pdf,.txt,.wav,.mp3,.m4a,.json"
              onChange={(e) => setSelectedFiles(Array.from(e.target.files || []))}
              className="block mx-auto text-xs text-slate-600 file:mr-3 file:py-2 file:px-4 file:rounded-xl file:border-0 file:text-xs file:font-semibold file:bg-axa-navy file:text-white hover:file:bg-indigo-900 cursor-pointer"
            />
            {selectedFiles.length > 0 && (
              <div className="mt-5 flex flex-wrap justify-center gap-1.5">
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
            className="w-full py-3.5 px-5 rounded-xl bg-axa-navy hover:bg-indigo-900 text-white font-semibold text-sm flex items-center justify-center gap-2 shadow-sm transition-colors disabled:opacity-50"
          >
            {uploading ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" /> Traitement multimodal en cours...
              </>
            ) : (
              <>
                <Sparkles className="w-4 h-4" /> Soumettre le dossier à VeriClaim Shield
              </>
            )}
          </button>
        </div>
      </form>
    </div>
  );
}

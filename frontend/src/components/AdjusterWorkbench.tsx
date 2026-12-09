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

const CHAOS_ACTIONS = [
  { id: "remove_estimate", label: "Supprimer le devis", hint: "Teste la Clause C-03 (Revue humaine)" },
  { id: "tamper_estimate_date", label: "Antidater le devis (-17j)", hint: "Paradoxe temporel (Clause C-04)" },
  { id: "inflate_amount_4x", label: "Gonfler le montant ×4", hint: "Contradiction formulaire / devis" },
  { id: "blur_image", label: "Flouter la photo", hint: "Déclenche le filtre OpenCV low_quality" },
  { id: "corrupt_image", label: "Corrompre l'image", hint: "Gère un fichier binaire illisible" },
  { id: "pdf_prompt_injection", label: "Injection Prompt PDF", hint: "Active le Document Firewall" },
  { id: "force_hallucinated_citation", label: "Forcer Citation Fantôme", hint: "Rejet par le Validateur 3 niveaux" },
  { id: "wrong_domain", label: "Sinistre Hors-Domaine", hint: "Rejet invalid_input (habitation)" },
];

const QUICK_QUESTIONS = [
  "Pourquoi cette decision a-t-elle ete prise ?",
  "Quel est le calcul de la franchise et du montant eligible ?",
  "Quels sont les signaux de fraude ou contradictions detectes ?",
  "Comment prouver que l'arbitre est aveugle aux pieces brutes ?",
];

/** Compact shared header banner for active claim views */
function ClaimDecisionBanner({
  result,
  selectedCitation,
  onToggleCitation,
}: {
  result: FullPipelineResult;
  selectedCitation?: string | null;
  onToggleCitation?: (cid: string) => void;
}) {
  const { decision } = result;
  const [showBlindProof, setShowBlindProof] = useState(false);

  const heroStyles =
    decision.route === "fraud_review"
      ? "from-rose-950 via-rose-900 to-slate-900 border-rose-500/40"
      : decision.route === "human_review"
      ? "from-amber-950 via-amber-900 to-slate-900 border-amber-500/40"
      : decision.decision === "not_covered"
      ? "from-slate-900 via-slate-800 to-slate-900 border-slate-600"
      : "from-emerald-950 via-teal-900 to-slate-900 border-emerald-500/40";

  return (
    <div className="space-y-4">
      {decision.prompt_injection_detected && (
        <div className="rounded-2xl bg-rose-600 text-white p-4 shadow-md flex items-start gap-3">
          <ShieldAlert className="w-6 h-6 shrink-0 mt-0.5" />
          <div>
            <h3 className="font-bold text-sm uppercase tracking-wide">
              Alerte Document Firewall — Injection de Prompt Neutralisée
            </h3>
            <p className="text-xs text-rose-100 mt-0.5">
              Des instructions malveillantes cachées dans le devis ont été isolées avant d&apos;atteindre
              l&apos;Arbitre Aveugle. Escalade automatique en revue fraude (Clause C-04).
            </p>
          </div>
        </div>
      )}

      <div className={`rounded-2xl bg-gradient-to-br ${heroStyles} text-white p-5 border shadow-md`}>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-2 max-w-2xl">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-xs px-2.5 py-0.5 rounded-full bg-white/15 font-semibold">
                {result.claim_id}
              </span>
              <span className="text-xs px-2.5 py-0.5 rounded-full bg-white/15 uppercase font-bold">
                Routage : {decision.route.replace("_", " ")}
              </span>
              <button
                onClick={() => setShowBlindProof((v) => !v)}
                className="inline-flex items-center gap-1 text-xs px-2.5 py-0.5 rounded-full bg-emerald-500/20 border border-emerald-400/40 text-emerald-200 hover:bg-emerald-500/30 transition-colors"
              >
                <Lock className="w-3 h-3" />
                Arbitre Aveugle ({decision.blind_arbiter_payload_hash})
              </button>
              <span
                className={`text-xs px-2.5 py-0.5 rounded-full font-semibold ${
                  decision.citation_validation.valid
                    ? "bg-emerald-500/20 text-emerald-200"
                    : "bg-rose-500/30 text-rose-100"
                }`}
              >
                Citations 3N : {decision.citation_validation.valid ? "100% VALIDES" : "REJETÉES"}
              </span>
            </div>

            <div className="flex items-center gap-2.5">
              {decision.decision === "covered" && <CheckCircle2 className="w-7 h-7 text-emerald-400" />}
              {decision.decision === "not_covered" && <Ban className="w-7 h-7 text-slate-300" />}
              {decision.decision === "undetermined" && <AlertTriangle className="w-7 h-7 text-amber-300" />}
              <h2 className="text-2xl font-extrabold uppercase tracking-tight">
                {decision.decision.replace("_", " ")}
              </h2>
            </div>

            <p className="text-xs sm:text-sm text-slate-200 leading-relaxed">{decision.explanation}</p>

            {onToggleCitation && decision.citations.length > 0 && (
              <div className="pt-1.5 flex flex-wrap items-center gap-1.5">
                <span className="text-[11px] text-slate-300 mr-1">Cliquer pour tracer :</span>
                {decision.citations.map((cid) => {
                  const isInvalid = decision.citation_validation.invalid_citations.includes(cid);
                  const active = selectedCitation === cid;
                  return (
                    <button
                      key={cid}
                      onClick={() => onToggleCitation(cid)}
                      className={`text-[11px] font-mono px-2 py-0.5 rounded-lg border transition-all ${
                        isInvalid
                          ? "bg-rose-600 border-rose-300 text-white line-through"
                          : active
                          ? "bg-yellow-400 border-yellow-200 text-slate-950 font-bold shadow"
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
            )}
          </div>

          <div className="grid grid-cols-2 gap-2.5 min-w-[235px]">
            <div className="rounded-xl bg-white/10 p-3 border border-white/10">
              <div className="text-[10px] text-slate-300 uppercase">Indemnité Éligible</div>
              <div className="text-xl font-extrabold mt-0.5">
                {decision.eligible_amount_eur !== null
                  ? `${decision.eligible_amount_eur.toLocaleString()} €`
                  : "En attente"}
              </div>
              <div className="text-[10px] text-slate-300">Franchise : {decision.deductible_eur ?? 0} €</div>
            </div>
            <div className="rounded-xl bg-white/10 p-3 border border-white/10">
              <div className="text-[10px] text-slate-300 uppercase">Risque Fraude</div>
              <div className="text-xl font-extrabold mt-0.5">
                {(decision.fraud_score * 100).toFixed(0)}%
              </div>
              <div className="text-[10px] uppercase font-semibold text-amber-300">
                Niveau : {decision.fraud_risk}
              </div>
            </div>
            <div className="rounded-xl bg-white/10 p-3 border border-white/10">
              <div className="text-[10px] text-slate-300 uppercase">Confiance</div>
              <div className="text-lg font-bold">{(decision.confidence * 100).toFixed(0)}%</div>
            </div>
            <div className="rounded-xl bg-white/10 p-3 border border-white/10">
              <div className="text-[10px] text-slate-300 uppercase">Latence</div>
              <div className="text-lg font-bold">{result.total_latency_ms.toFixed(0)} ms</div>
            </div>
          </div>
        </div>

        {showBlindProof && (
          <div className="mt-4 pt-3 border-t border-white/15">
            <div className="text-xs font-semibold text-emerald-300 flex items-center gap-1.5 mb-2">
              <Lock className="w-3.5 h-3.5" />
              Preuve d&apos;Isolation — Entrée Exacte de l&apos;Arbitre Aveugle (0 fichier brut)
            </div>
            <pre className="text-[11px] font-mono bg-black/40 rounded-xl p-3 overflow-x-auto text-emerald-200">
              {JSON.stringify(result.blind_arbiter_input_snapshot, null, 2)}
            </pre>
          </div>
        )}
      </div>
    </div>
  );
}

/** SECTION 4: Decision + EvidenceStore + Legal RAG (Click-to-Trace) */
export function DecisionEvidenceView({ result }: { result: FullPipelineResult }) {
  const { decision, evidence_store, retrieved_clauses } = result;
  const [selectedCitation, setSelectedCitation] = useState<string | null>(null);
  const toggleCitation = (cid: string) => setSelectedCitation((p) => (p === cid ? null : cid));

  return (
    <div className="space-y-5">
      <ClaimDecisionBanner
        result={result}
        selectedCitation={selectedCitation}
        onToggleCitation={toggleCitation}
      />

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* EvidenceStore */}
        <div className="lg:col-span-7 bg-white rounded-2xl border border-slate-200 shadow-sm p-5">
          <div className="flex items-center justify-between mb-4">
            <h3 className="font-bold text-slate-900 flex items-center gap-2">
              <ShieldCheck className="w-5 h-5 text-axa-navy" />
              EvidenceStore Structuré ({evidence_store.evidences.length} preuves)
            </h3>
            <span className="text-[11px] font-mono px-2.5 py-0.5 rounded-full bg-emerald-50 text-emerald-700 font-semibold">
              JSON Schema 2020-12 : {result.schema_valid ? "VALIDE" : "INVALIDE"}
            </span>
          </div>

          <div className="space-y-2.5 max-h-[500px] overflow-y-auto pr-1">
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
                      : "bg-slate-50/70 border-slate-200 hover:border-slate-300"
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
                  <div className="mt-1 text-[10px] font-mono text-slate-400 truncate">
                    source : {ev.source_ref}
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Hybrid Legal RAG Clauses */}
        <div className="lg:col-span-5 bg-white rounded-2xl border border-slate-200 shadow-sm p-5">
          <h3 className="font-bold text-slate-900 flex items-center gap-2 mb-4">
            <Scale className="w-5 h-5 text-axa-navy" />
            Clauses du Contrat (RAG Hybride)
          </h3>
          <div className="space-y-2.5 max-h-[500px] overflow-y-auto pr-1">
            {retrieved_clauses.map((cl) => {
              const highlighted = selectedCitation === cl.clause_id;
              const isCited = decision.citations.includes(cl.clause_id);
              return (
                <div
                  key={cl.clause_id}
                  onClick={() => toggleCitation(cl.clause_id)}
                  className={`cursor-pointer rounded-xl border p-3.5 transition-all ${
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
                  <p className="text-xs text-slate-700 leading-relaxed">{cl.text}</p>
                  {isCited && (
                    <span className="inline-block mt-2 text-[10px] font-semibold px-2 py-0.5 rounded-full bg-axa-navy text-white">
                      CITÉE DANS LA DÉCISION
                    </span>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
}

/** SECTION 5: Vision Output + Explainable Fraud + Multi-Agent Pipeline Trace */
export function VisionFraudPipelineView({ result }: { result: FullPipelineResult }) {
  const { decision, annotated_images, trace } = result;

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Vision Specialist Viewer */}
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-5">
          <h3 className="font-bold text-slate-900 flex items-center gap-2 mb-4">
            <Eye className="w-5 h-5 text-axa-navy" />
            Analyse Visuelle des Dommages ({annotated_images.length})
          </h3>
          {annotated_images.length === 0 ? (
            <div className="text-xs text-slate-500 bg-slate-50 rounded-xl p-6 border border-dashed border-slate-200 text-center">
              Aucune photo jointe à ce dossier.
            </div>
          ) : (
            <div className="space-y-4">
              {annotated_images.map((img) => (
                <div
                  key={img.evidence_id}
                  className="rounded-xl border border-slate-200 overflow-hidden"
                >
                  {img.annotated_base64 ? (
                    <img
                      src={`data:${img.mime_type};base64,${img.annotated_base64}`}
                      alt={img.filename}
                      className="w-full h-56 object-contain bg-slate-100"
                    />
                  ) : (
                    <div className="h-36 bg-rose-50 flex items-center justify-center text-xs text-rose-700 font-semibold">
                      Image corrompue ou illisible
                    </div>
                  )}
                  <div className="p-3 bg-slate-50 flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span className="font-mono font-semibold text-slate-700 truncate">
                      {img.filename}
                    </span>
                    <span
                      className={`px-2.5 py-0.5 rounded-full font-semibold ${
                        img.quality_status === "low_quality"
                          ? "bg-rose-100 text-rose-700"
                          : "bg-emerald-100 text-emerald-700"
                      }`}
                    >
                      {img.detections.length} détection(s) · {img.quality_status}
                      {img.blur_score !== null ? ` · netteté=${img.blur_score}` : ""}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Explainable Fraud + LightGBM SHAP */}
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-5 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-3">
              <h3 className="font-bold text-slate-900 flex items-center gap-2">
                <ShieldAlert className="w-5 h-5 text-rose-600" />
                Moteur de Fraude Explicable
              </h3>
              <span className="text-xs font-mono font-bold px-2.5 py-1 rounded-full bg-slate-100">
                Score {(decision.fraud_score * 100).toFixed(0)}% ({decision.fraud_risk})
              </span>
            </div>

            <div className="w-full h-3 rounded-full bg-slate-100 overflow-hidden mb-4">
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

            <div className="space-y-2.5">
              {decision.fraud_signal_details.length === 0 ? (
                <p className="text-xs text-emerald-900 bg-emerald-50 border border-emerald-200 rounded-xl p-4">
                  {decision.fraud_signals[0] || "Aucune incohérence matérielle détectée."}
                </p>
              ) : (
                decision.fraud_signal_details.map((sig) => (
                  <div key={sig.code} className="rounded-xl border border-rose-200 bg-rose-50/50 p-3.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold text-rose-900">{sig.label}</span>
                      <span className="text-xs font-mono font-bold text-rose-700">
                        +{(sig.weight * 100).toFixed(0)}%
                      </span>
                    </div>
                    <p className="text-xs text-rose-800 mt-1">{sig.explanation}</p>
                    {sig.evidence_ids.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1">
                        {sig.evidence_ids.map((eid) => (
                          <span
                            key={eid}
                            className="text-[10px] font-mono px-2 py-0.5 rounded bg-white border border-rose-200 text-rose-700"
                          >
                            {eid}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>

            {decision.shap_attributions.length > 0 && (
              <div className="mt-4 pt-4 border-t border-slate-200">
                <div className="text-xs font-bold text-slate-800 mb-2">
                  Attributions LightGBM TreeSHAP (Profil FNOL)
                </div>
                <div className="space-y-1.5">
                  {decision.shap_attributions.map((s) => (
                    <div key={s.feature} className="flex items-center justify-between text-xs">
                      <span className="text-slate-700 font-mono truncate max-w-[240px]">
                        {s.feature} = {String(s.value)}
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
          </div>

          <p className="mt-4 text-[11px] text-slate-500 italic bg-slate-50 rounded-xl p-3 border border-slate-200">
            Garde-fou éthique (Clause C-04) : un score élevé signale un risque nécessitant une revue
            humaine spécialisée (SIU) et ne constitue jamais une preuve automatique de fraude.
          </p>
        </div>
      </div>

      {/* Pipeline Trace */}
      <PipelineGraph
        trace={trace}
        totalLatencyMs={result.total_latency_ms}
        blindHash={decision.blind_arbiter_payload_hash}
        schemaValid={result.schema_valid}
      />
    </div>
  );
}

/** SECTION 6: Dedicated 1-Click Chaos & Adversarial Stress-Test Simulator */
export function ChaosLabView({
  sourceBuiltinId,
  onInspectPerturbed,
}: {
  sourceBuiltinId: string | null;
  onInspectPerturbed: (res: FullPipelineResult) => void;
}) {
  const [chaosRunning, setChaosRunning] = useState<string | null>(null);
  const [chaosResult, setChaosResult] = useState<ChaosResponse | null>(null);
  const [targetCase, setTargetCase] = useState<string>(sourceBuiltinId || "CLM-SYN-001");

  const handleChaos = async (pertId: string) => {
    setChaosRunning(pertId);
    try {
      const resp = await api.runChaos(targetCase, pertId);
      setChaosResult(resp);
    } catch (err) {
      console.error(err);
    } finally {
      setChaosRunning(null);
    }
  };

  return (
    <div className="space-y-5">
      <div className="bg-slate-900 text-white rounded-2xl p-6 shadow-md border border-slate-800">
        <div className="flex flex-wrap items-center justify-between gap-4 mb-5">
          <div>
            <h2 className="text-lg font-bold flex items-center gap-2">
              <Zap className="w-5 h-5 text-amber-400" />
              Simulateur Chaos &amp; Tests Adverses en 1 Clic
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Injectez une perturbation en direct (pièce supprimée, date falsifiée, attaque PDF, citation
              hallucinée) et vérifiez la réaction du système avant / après.
            </p>
          </div>
          <div className="flex items-center gap-2 text-xs">
            <span className="text-slate-400">Dossier cible :</span>
            <select
              value={targetCase}
              onChange={(e) => setTargetCase(e.target.value)}
              className="rounded-lg bg-slate-800 border border-slate-700 text-white px-3 py-1.5 font-mono text-xs"
            >
              <option value="CLM-SYN-001">CLM-SYN-001 (Normal couvert)</option>
              <option value="CLM-DEMO-001">CLM-DEMO-001 (Démo)</option>
              <option value="CLM-SYN-004">CLM-SYN-004 (Exclu)</option>
            </select>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {CHAOS_ACTIONS.map((a) => (
            <button
              key={a.id}
              onClick={() => handleChaos(a.id)}
              disabled={chaosRunning !== null}
              className="text-left rounded-xl bg-white/5 hover:bg-white/15 border border-white/10 hover:border-amber-400/60 p-4 transition-all disabled:opacity-50"
            >
              <div className="flex items-center justify-between text-xs font-bold text-white">
                <span>{a.label}</span>
                {chaosRunning === a.id && <Loader2 className="w-4 h-4 animate-spin text-amber-400" />}
              </div>
              <div className="text-[11px] text-slate-400 mt-1.5">{a.hint}</div>
            </button>
          ))}
        </div>
      </div>

      {chaosResult && (
        <div className="bg-white rounded-2xl border border-amber-300 shadow-sm p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-bold text-slate-900">
              Comparaison Avant / Après —{" "}
              <span className="font-mono text-amber-700">{chaosResult.perturbation}</span>
            </h3>
            <button
              onClick={() => onInspectPerturbed(chaosResult.perturbed)}
              className="text-xs font-semibold px-4 py-2 rounded-xl bg-axa-navy hover:bg-indigo-900 text-white transition-colors"
            >
              Ouvrir le dossier perturbé dans Décision &amp; Preuves →
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="rounded-xl bg-emerald-50 border border-emerald-200 p-4">
              <div className="text-[11px] uppercase font-bold text-emerald-800 mb-1">
                1. Baseline (Sain)
              </div>
              <div className="text-base font-extrabold text-emerald-950 uppercase">
                {chaosResult.baseline.decision.decision} · {chaosResult.baseline.decision.route}
              </div>
              <div className="text-xs text-emerald-800 mt-1">
                Risque fraude : {(chaosResult.baseline.decision.fraud_score * 100).toFixed(0)}% ·
                Citations valides : {chaosResult.baseline.decision.citation_validation.valid ? "OUI" : "NON"}
              </div>
            </div>

            <div className="rounded-xl bg-amber-50 border border-amber-300 p-4">
              <div className="text-[11px] uppercase font-bold text-amber-800 mb-1">
                2. Après Perturbation
              </div>
              <div className="text-base font-extrabold text-amber-950 uppercase">
                {chaosResult.perturbed.decision.decision} · {chaosResult.perturbed.decision.route}
              </div>
              <div className="text-xs text-amber-900 mt-1">
                Risque fraude : {(chaosResult.perturbed.decision.fraud_score * 100).toFixed(0)}% (Δ{" "}
                {chaosResult.diff.fraud_score_delta >= 0 ? "+" : ""}
                {(chaosResult.diff.fraud_score_delta * 100).toFixed(0)}%) · États d&apos;erreur :{" "}
                <span className="font-mono font-bold text-rose-700">
                  {chaosResult.diff.new_error_states.join(", ") || "aucun"}
                </span>
              </div>
            </div>
          </div>

          <p className="text-xs text-slate-700 bg-slate-50 rounded-xl p-4 border border-slate-200 leading-relaxed">
            {chaosResult.perturbed.decision.explanation}
          </p>
        </div>
      )}
    </div>
  );
}

/** SECTION 7: Grounded Copilot + Settlement Letter + Human Adjuster Sign-Off */
export function CopilotLetterView({
  result,
  onResultUpdated,
}: {
  result: FullPipelineResult;
  onResultUpdated: (res: FullPipelineResult) => void;
}) {
  const { decision } = result;
  const [question, setQuestion] = useState("");
  const [copilotLoading, setCopilotLoading] = useState(false);
  const [chatHistory, setChatHistory] = useState<CopilotAnswer[]>([]);

  const [copiedLetter, setCopiedLetter] = useState(false);
  const [reviewerName, setReviewerName] = useState("Yassine Agourd (Squad IGOV)");
  const [overrideDecision, setOverrideDecision] = useState("covered");
  const [overrideAmount, setOverrideAmount] = useState(
    decision.eligible_amount_eur !== null ? String(decision.eligible_amount_eur) : ""
  );
  const [overrideNotes, setOverrideNotes] = useState("");
  const [savingOverride, setSavingOverride] = useState(false);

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

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
      {/* Grounded Case Copilot */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-5 flex flex-col">
        <h3 className="font-bold text-slate-900 flex items-center gap-2 mb-1.5">
          <MessageSquare className="w-5 h-5 text-axa-navy" />
          Copilot Dossier — Q&amp;A sur l&apos;EvidenceStore
        </h3>
        <p className="text-xs text-slate-500 mb-3">
          Posez une question en langage naturel sur <span className="font-mono font-semibold">{result.claim_id}</span>.
          Chaque réponse est ancrée sur des citations vérifiées.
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

        <div className="flex-1 bg-slate-50 rounded-xl border border-slate-200 p-3.5 space-y-3 min-h-[220px] max-h-[340px] overflow-y-auto mb-3">
          {chatHistory.length === 0 ? (
            <div className="h-full flex items-center justify-center text-xs text-slate-400">
              Choisissez une question rapide ci-dessus ou saisissez votre question...
            </div>
          ) : (
            chatHistory.map((msg, idx) => (
              <div key={idx} className="space-y-1.5">
                <div className="text-xs font-semibold text-slate-900">Q : {msg.question}</div>
                <div className="text-xs text-slate-700 bg-white rounded-xl p-3 border border-slate-200">
                  <p className="leading-relaxed">{msg.answer}</p>
                  <div className="mt-2 flex flex-wrap items-center gap-1">
                    <Sparkles className="w-3 h-3 text-emerald-600" />
                    {msg.citations.map((c) => (
                      <span
                        key={c}
                        className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-800"
                      >
                        {c}
                      </span>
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
            placeholder="Ex : Pourquoi la clause C-04 est-elle citée ?"
            className="flex-1 rounded-xl border border-slate-300 px-3 py-2 text-xs"
          />
          <button
            onClick={() => handleAskCopilot()}
            disabled={copilotLoading}
            className="px-4 py-2 rounded-xl bg-axa-navy hover:bg-indigo-900 text-white text-xs font-semibold flex items-center gap-1.5 disabled:opacity-50"
          >
            {copilotLoading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
            Envoyer
          </button>
        </div>
      </div>

      {/* Settlement Letter + Human Adjuster Sign-Off */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-5 space-y-5">
        <div>
          <div className="flex items-center justify-between mb-2.5">
            <h3 className="font-bold text-slate-900 flex items-center gap-2">
              <FileText className="w-5 h-5 text-axa-navy" />
              Projet de Lettre Client
            </h3>
            <button
              onClick={handleCopyLetter}
              className="inline-flex items-center gap-1.5 text-xs px-3 py-1 rounded-lg border border-slate-200 hover:bg-slate-50 text-slate-700 font-medium"
            >
              {copiedLetter ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
              {copiedLetter ? "Copié !" : "Copier"}
            </button>
          </div>
          <pre className="whitespace-pre-wrap font-sans text-xs text-slate-700 bg-slate-50 border border-slate-200 rounded-xl p-4 max-h-[220px] overflow-y-auto leading-relaxed">
            {decision.settlement_letter}
          </pre>
        </div>

        <div className="pt-4 border-t border-slate-200">
          <h4 className="font-bold text-sm text-slate-900 flex items-center gap-2 mb-3">
            <UserCheck className="w-4 h-4 text-axa-navy" />
            Validation Humaine (Human-in-the-Loop)
          </h4>
          {decision.human_override && (
            <div className="mb-3 p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-900">
              <strong>Décision enregistrée :</strong> {decision.human_override.final_decision} par{" "}
              {decision.human_override.reviewer_name}
              {decision.human_override.notes ? ` — "${decision.human_override.notes}"` : ""}
            </div>
          )}
          <form onSubmit={handleOverrideSubmit} className="grid grid-cols-2 gap-3">
            <input
              type="text"
              value={reviewerName}
              onChange={(e) => setReviewerName(e.target.value)}
              placeholder="Nom du gestionnaire"
              className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
            />
            <select
              value={overrideDecision}
              onChange={(e) => setOverrideDecision(e.target.value)}
              className="rounded-xl border border-slate-300 px-3 py-2 text-xs bg-white"
            >
              <option value="covered">Approuver la prise en charge</option>
              <option value="not_covered">Refuser la prise en charge</option>
              <option value="request_documents">Demander pièces complémentaires</option>
              <option value="escalated_siu">Escalader enquête SIU</option>
            </select>
            <input
              type="number"
              value={overrideAmount}
              onChange={(e) => setOverrideAmount(e.target.value)}
              placeholder="Montant validé EUR (optionnel)"
              className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
            />
            <input
              type="text"
              value={overrideNotes}
              onChange={(e) => setOverrideNotes(e.target.value)}
              placeholder="Motif / note d'audit..."
              className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
            />
            <button
              type="submit"
              disabled={savingOverride}
              className="col-span-2 py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold transition-colors disabled:opacity-50"
            >
              {savingOverride ? "Enregistrement..." : "Enregistrer la décision humaine (Journal d'audit)"}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}

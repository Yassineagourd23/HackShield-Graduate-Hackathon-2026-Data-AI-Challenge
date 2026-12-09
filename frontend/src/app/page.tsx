"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Shield,
  Sparkles,
  Upload,
  ListChecks,
  ShieldCheck,
  Eye,
  Zap,
  MessageSquare,
  BarChart3,
  Cpu,
  RefreshCw,
  ExternalLink,
  CheckCircle2,
  FolderOpen,
} from "lucide-react";
import { api } from "@/lib/api";
import type {
  BuiltinCaseItem,
  FullPipelineResult,
  HealthResponse,
  RunSummary,
} from "@/lib/types";
import { ScenariosView, UploadClaimView } from "@/components/ClientIntake";
import {
  DecisionEvidenceView,
  VisionFraudPipelineView,
  ChaosLabView,
  CopilotLetterView,
} from "@/components/AdjusterWorkbench";
import { EvaluationDashboard } from "@/components/EvaluationDashboard";

type SectionId =
  | "scenarios"
  | "upload"
  | "queue"
  | "decision"
  | "vision_fraud"
  | "chaos"
  | "copilot"
  | "eval";

const SECTION_META: Record<SectionId, { title: string; subtitle: string }> = {
  scenarios: {
    title: "Scénarios Officiels & VehiDE",
    subtitle: "Lancez les 4 cas HackShield ou de vraies photos VehiDE sur GPU",
  },
  upload: {
    title: "Déposer un Sinistre",
    subtitle: "Soumission multimodale (Formulaire + Photos + PDF + Audio)",
  },
  queue: {
    title: "File de Revue Humaine",
    subtitle: "Historique persisté SQLite & décisions des gestionnaires",
  },
  decision: {
    title: "Décision, Preuves & Contrat",
    subtitle: "Arbitre Aveugle, EvidenceStore & Citations cliquables",
  },
  vision_fraud: {
    title: "Vision GPU, Fraude & Pipeline",
    subtitle: "Détections YOLOv8s, Signaux Fraude/SHAP & Trace DAG",
  },
  chaos: {
    title: "Simulateur Chaos & Sécurité",
    subtitle: "Tests de résilience en 1 clic (Firewall PDF, Citations, Flou)",
  },
  copilot: {
    title: "Copilot, Lettre & Validation",
    subtitle: "Q&A vérifié sur le dossier, lettre client & signature humaine",
  },
  eval: {
    title: "Évaluation & LLMOps",
    subtitle: "Holdout 80 cas, VehiDE mAP@50, LightGBM SHAP & latences",
  },
};

export default function HomePage() {
  const [section, setSection] = useState<SectionId>("scenarios");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [cases, setCases] = useState<BuiltinCaseItem[]>([]);
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [benchmark, setBenchmark] = useState<Record<string, unknown> | null>(null);
  const [currentResult, setCurrentResult] = useState<FullPipelineResult | null>(null);
  const [sourceBuiltinId, setSourceBuiltinId] = useState<string | null>(null);
  const [apiError, setApiError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [lastSynced, setLastSynced] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setRefreshing(true);
    try {
      setApiError(null);
      const [h, cs, rs, bm] = await Promise.all([
        api.health(),
        api.listCases(),
        api.listRuns(),
        api.getBenchmark(),
      ]);
      setHealth(h);
      setCases(cs);
      setRuns(rs);
      setBenchmark(bm);
      setLastSynced(new Date().toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit", second: "2-digit" }));
    } catch (e) {
      setApiError(
        e instanceof Error
          ? e.message
          : "API Backend inaccessible sur http://127.0.0.1:8000. Lancez start_vericlaim.bat."
      );
    } finally {
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleResultReady = async (res: FullPipelineResult, builtinId?: string) => {
    setCurrentResult(res);
    setSourceBuiltinId(builtinId || null);
    setSection("decision");
    try {
      setRuns(await api.listRuns());
    } catch {
      /* ignore */
    }
  };

  const handleOpenSavedRun = async (claimId: string) => {
    try {
      const res = await api.getRun(claimId);
      setCurrentResult(res);
      setSourceBuiltinId(
        claimId.startsWith("CLM-SYN-") || claimId === "CLM-DEMO-001" ? claimId : null
      );
      setSection("decision");
    } catch (e) {
      console.error(e);
    }
  };

  const renderEmptyClaimPrompt = () => (
    <div className="bg-white rounded-2xl border border-slate-200 p-12 text-center space-y-3">
      <FolderOpen className="w-11 h-11 text-slate-300 mx-auto" />
      <h3 className="font-bold text-slate-800">Aucun dossier actif sélectionné</h3>
      <p className="text-xs text-slate-500 max-w-md mx-auto">
        Lancez un scénario officiel depuis <strong>Scénarios Officiels</strong> ou ouvrez un dossier
        depuis la <strong>File de Revue</strong>.
      </p>
      <button
        onClick={() => setSection("scenarios")}
        className="px-4 py-2 rounded-xl bg-axa-navy hover:bg-indigo-900 text-white text-xs font-semibold transition-colors"
      >
        Aller aux Scénarios Officiels
      </button>
    </div>
  );

  return (
    <div className="min-h-screen flex flex-col bg-slate-50">
      {/* Slim Top Executive Bar */}
      <header className="bg-axa-dark text-white border-b border-slate-800 sticky top-0 z-30">
        <div className="max-w-[1440px] mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          <button
            type="button"
            onClick={() => setSection("scenarios")}
            title="Retour à l'accueil (Scénarios & Démo)"
            className="flex items-center gap-3 min-w-0 text-left group hover:opacity-90 transition-opacity cursor-pointer"
          >
            <div className="w-9 h-9 rounded-xl bg-axa-navy group-hover:bg-indigo-700 transition-colors flex items-center justify-center relative border border-indigo-400/30 shrink-0">
              <Shield className="w-5 h-5 text-white" />
              <span className="absolute -top-1 -right-1 w-2.5 h-2.5 rounded-full bg-axa-red border-2 border-axa-dark" />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <h1 className="text-base font-extrabold tracking-tight truncate group-hover:text-indigo-200 transition-colors">
                  VeriClaim Shield
                </h1>
                <span className="hidden sm:inline-block text-[10px] font-mono uppercase px-2 py-0.5 rounded bg-indigo-500/20 text-indigo-200 border border-indigo-400/30">
                  Squad IGOV
                </span>
              </div>
              <p className="text-[11px] text-slate-400 truncate">
                AXA HackShield 2026 · Yassine Agourd &amp; Omar Chekroun
              </p>
            </div>
          </button>

          <div className="flex items-center gap-2 text-[11px]">
            {health ? (
              <>
                <span className="hidden md:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                  <Cpu className="w-3.5 h-3.5" />
                  {health.cuda_available ? health.gpu_name : "CPU"}
                </span>
                <span className="hidden lg:inline-block px-2.5 py-1 rounded-full bg-indigo-500/20 text-indigo-200 border border-indigo-400/30">
                  YOLO : {health.vehide_yolo_ready ? "PRÊT" : "OFF"}
                </span>
                <span className="hidden lg:inline-block px-2.5 py-1 rounded-full bg-teal-500/20 text-teal-200 border border-teal-400/30">
                  SHAP : {health.fraud_lgbm_ready ? "PRÊT" : "OFF"}
                </span>
              </>
            ) : (
              <span className="px-2.5 py-1 rounded-full bg-rose-500/20 text-rose-200">
                API hors ligne
              </span>
            )}

            <button
              onClick={loadAll}
              disabled={refreshing}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-white/10 hover:bg-white/20 text-white font-medium transition-colors disabled:opacity-60"
              title="Actualiser le statut GPU, les dossiers et les métriques"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? "animate-spin text-emerald-300" : ""}`} />
              <span className="hidden sm:inline">
                {refreshing ? "Sync..." : lastSynced ? `Sync ${lastSynced}` : "Actualiser"}
              </span>
            </button>
          </div>
        </div>
      </header>

      {/* Main Workspace + Right-Side Navigation Sidebar */}
      <div className="flex-1 max-w-[1440px] w-full mx-auto px-4 sm:px-6 py-6 flex flex-col-reverse lg:flex-row gap-6 items-start">
        {/* LEFT / MAIN CONTENT AREA */}
        <main className="flex-1 min-w-0 w-full space-y-5">
          {/* Active Section Title Header */}
          <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-200">
            <div>
              <h2 className="text-xl font-extrabold text-slate-900">
                {SECTION_META[section].title}
              </h2>
              <p className="text-xs text-slate-500">{SECTION_META[section].subtitle}</p>
            </div>
            {currentResult && (
              <div className="inline-flex items-center gap-2 text-xs px-3 py-1.5 rounded-xl bg-white border border-slate-200 shadow-sm">
                <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                <span className="text-slate-500">Dossier actif :</span>
                <span className="font-mono font-bold text-axa-navy">{currentResult.claim_id}</span>
              </div>
            )}
          </div>

          {apiError && (
            <div className="rounded-2xl bg-rose-50 border border-rose-200 p-4 text-sm text-rose-800 flex flex-wrap items-center justify-between gap-3">
              <span>{apiError}</span>
              <div className="flex items-center gap-2">
                <button
                  onClick={loadAll}
                  className="px-3 py-1.5 rounded-lg bg-rose-700 hover:bg-rose-800 text-white text-xs font-semibold"
                >
                  Réessayer
                </button>
                <button
                  onClick={() => setApiError(null)}
                  className="px-2.5 py-1.5 rounded-lg border border-rose-300 text-rose-800 text-xs font-semibold hover:bg-rose-100"
                >
                  Fermer
                </button>
              </div>
            </div>
          )}

          {section === "scenarios" && (
            <ScenariosView cases={cases} onResultReady={handleResultReady} onError={setApiError} />
          )}

          {section === "upload" && (
            <UploadClaimView onResultReady={handleResultReady} onError={setApiError} />
          )}

          {section === "queue" && (
            <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6">
              {runs.length === 0 ? (
                <p className="text-sm text-slate-500">
                  Aucun dossier traité pour le moment. Lancez un scénario depuis la section Scénarios.
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead>
                      <tr className="border-b border-slate-200 text-slate-500">
                        <th className="py-2.5 pr-3">Dossier</th>
                        <th className="py-2.5 px-3">Décision</th>
                        <th className="py-2.5 px-3">Routage</th>
                        <th className="py-2.5 px-3">Fraude</th>
                        <th className="py-2.5 px-3">Latence</th>
                        <th className="py-2.5 px-3">Validation Humaine</th>
                        <th className="py-2.5 pl-3 text-right">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {runs.map((r) => (
                        <tr key={r.claim_id} className="hover:bg-slate-50">
                          <td className="py-3 pr-3 font-mono font-bold text-slate-900">
                            {r.claim_id}
                          </td>
                          <td className="py-3 px-3 uppercase font-semibold">{r.decision}</td>
                          <td className="py-3 px-3">
                            <span
                              className={`px-2 py-0.5 rounded-full font-semibold ${
                                r.route === "fraud_review"
                                  ? "bg-rose-100 text-rose-800"
                                  : r.route === "human_review"
                                  ? "bg-amber-100 text-amber-800"
                                  : "bg-emerald-100 text-emerald-800"
                              }`}
                            >
                              {r.route}
                            </span>
                          </td>
                          <td className="py-3 px-3 font-mono">
                            {(r.fraud_score * 100).toFixed(0)}%
                          </td>
                          <td className="py-3 px-3 font-mono text-slate-500">
                            {r.latency_ms.toFixed(1)} ms
                          </td>
                          <td className="py-3 px-3">
                            {r.human_override ? (
                              <span className="text-emerald-700 font-semibold">
                                {r.human_override.final_decision} ({r.human_override.reviewer_name})
                              </span>
                            ) : r.needs_human_review ? (
                              <span className="text-amber-700">En attente</span>
                            ) : (
                              <span className="text-slate-400">Clôturé auto</span>
                            )}
                          </td>
                          <td className="py-3 pl-3 text-right">
                            <button
                              onClick={() => handleOpenSavedRun(r.claim_id)}
                              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-axa-navy text-white font-semibold hover:bg-indigo-900"
                            >
                              Ouvrir <ExternalLink className="w-3 h-3" />
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}

          {section === "decision" &&
            (currentResult ? (
              <DecisionEvidenceView result={currentResult} />
            ) : (
              renderEmptyClaimPrompt()
            ))}

          {section === "vision_fraud" &&
            (currentResult ? (
              <VisionFraudPipelineView result={currentResult} />
            ) : (
              renderEmptyClaimPrompt()
            ))}

          {section === "chaos" && (
            <ChaosLabView
              sourceBuiltinId={sourceBuiltinId}
              onInspectPerturbed={(perturbed) => {
                setCurrentResult(perturbed);
                setSection("decision");
                api.listRuns().then(setRuns).catch(() => {});
              }}
            />
          )}

          {section === "copilot" &&
            (currentResult ? (
              <CopilotLetterView
                result={currentResult}
                onResultUpdated={(updated) => {
                  setCurrentResult(updated);
                  api.listRuns().then(setRuns).catch(() => {});
                }}
              />
            ) : (
              renderEmptyClaimPrompt()
            ))}

          {section === "eval" && <EvaluationDashboard benchmark={benchmark} />}
        </main>

        {/* RIGHT-SIDE PROFESSIONAL NAVIGATION SIDEBAR */}
        <aside className="w-full lg:w-72 shrink-0 lg:sticky lg:top-20 bg-white rounded-2xl border border-slate-200 shadow-sm p-4 space-y-5">
          <NavGroup title="1. Réception & Dossiers">
            <NavItem
              active={section === "scenarios"}
              onClick={() => setSection("scenarios")}
              icon={<Sparkles className="w-4 h-4" />}
              label="Scénarios & Démo"
              badge={cases.length > 0 ? String(cases.length) : undefined}
            />
            <NavItem
              active={section === "upload"}
              onClick={() => setSection("upload")}
              icon={<Upload className="w-4 h-4" />}
              label="Déposer un Sinistre"
            />
            <NavItem
              active={section === "queue"}
              onClick={() => setSection("queue")}
              icon={<ListChecks className="w-4 h-4" />}
              label="File de Revue"
              badge={runs.length > 0 ? String(runs.length) : undefined}
            />
          </NavGroup>

          <NavGroup title="2. Analyse Dossier Actif">
            <NavItem
              active={section === "decision"}
              onClick={() => setSection("decision")}
              icon={<ShieldCheck className="w-4 h-4" />}
              label="Décision & Preuves"
              badge={currentResult ? "ACTIF" : undefined}
            />
            <NavItem
              active={section === "vision_fraud"}
              onClick={() => setSection("vision_fraud")}
              icon={<Eye className="w-4 h-4" />}
              label="Vision, Fraude & Trace"
            />
            <NavItem
              active={section === "chaos"}
              onClick={() => setSection("chaos")}
              icon={<Zap className="w-4 h-4" />}
              label="Simulateur Chaos"
            />
            <NavItem
              active={section === "copilot"}
              onClick={() => setSection("copilot")}
              icon={<MessageSquare className="w-4 h-4" />}
              label="Copilot & Lettre"
            />
          </NavGroup>

          <NavGroup title="3. Performance & Audit">
            <NavItem
              active={section === "eval"}
              onClick={() => setSection("eval")}
              icon={<BarChart3 className="w-4 h-4" />}
              label="Évaluation & LLMOps"
            />
          </NavGroup>

          <div className="pt-3 border-t border-slate-100 text-[11px] text-slate-500 space-y-1">
            <div className="flex justify-between">
              <span>Branche Git</span>
              <span className="font-mono font-semibold text-slate-700">BRANCH_SQUAD_IGOV</span>
            </div>
            <div className="flex justify-between">
              <span>Mode IA</span>
              <span className="font-mono text-emerald-700 font-semibold">
                {health?.llm_mode === "hybrid_litellm" ? "Hybrid LLM" : "Local 100%"}
              </span>
            </div>
          </div>
        </aside>
      </div>

      {/* Executive Footer */}
      <footer className="bg-white border-t border-slate-200 mt-auto">
        <div className="max-w-[1440px] mx-auto px-4 sm:px-6 py-4 flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-slate-500">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-bold text-slate-800">VeriClaim Shield</span>
            <span>·</span>
            <span>AXA HackShield Graduate Hackathon 2026 (2nd Edition)</span>
            <span>·</span>
            <span className="font-medium text-axa-navy">
              Squad IGOV — Yassine Agourd &amp; Omar Chekroun
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-3 text-[11px]">
            <span className="px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 font-medium border border-emerald-200">
              Blind Arbiter Verified
            </span>
            <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 font-mono">
              Zero PII · VehiDE Apache 2.0
            </span>
            <a
              href="http://127.0.0.1:8000/docs"
              target="_blank"
              rel="noreferrer"
              className="text-axa-navy hover:underline font-semibold"
            >
              API Swagger Docs ↗
            </a>
            <a
              href="https://github.com/Yassineagourd23/HackShield-Graduate-Hackathon-2026-Data-AI-Challenge/tree/BRANCH_SQUAD_IGOV"
              target="_blank"
              rel="noreferrer"
              className="text-slate-700 hover:text-axa-navy font-semibold"
            >
              GitHub Fork ↗
            </a>
          </div>
        </div>
      </footer>
    </div>
  );
}

function NavGroup({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div>
      <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400 px-2.5 mb-2">
        {title}
      </div>
      <div className="space-y-1">{children}</div>
    </div>
  );
}

function NavItem({
  active,
  onClick,
  icon,
  label,
  badge,
}: {
  active: boolean;
  onClick: () => void;
  icon: React.ReactNode;
  label: string;
  badge?: string;
}) {
  return (
    <button
      onClick={onClick}
      className={`w-full flex items-center justify-between gap-2 px-3 py-2.5 rounded-xl text-xs font-semibold transition-all ${
        active
          ? "bg-axa-navy text-white shadow-sm"
          : "text-slate-700 hover:bg-slate-100"
      }`}
    >
      <span className="flex items-center gap-2.5 truncate">
        {icon}
        <span className="truncate">{label}</span>
      </span>
      {badge && (
        <span
          className={`text-[10px] font-mono px-1.5 py-0.5 rounded-md ${
            active ? "bg-white/20 text-white" : "bg-slate-100 text-slate-600"
          }`}
        >
          {badge}
        </span>
      )}
    </button>
  );
}

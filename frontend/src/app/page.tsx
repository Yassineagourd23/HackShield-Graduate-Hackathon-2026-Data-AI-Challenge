"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Shield,
  Upload,
  SearchCheck,
  ListChecks,
  BarChart3,
  Cpu,
  RefreshCw,
  ExternalLink,
} from "lucide-react";
import { api } from "@/lib/api";
import type {
  BuiltinCaseItem,
  FullPipelineResult,
  HealthResponse,
  RunSummary,
} from "@/lib/types";
import { ClientIntake } from "@/components/ClientIntake";
import { AdjusterWorkbench } from "@/components/AdjusterWorkbench";
import { EvaluationDashboard } from "@/components/EvaluationDashboard";

type TabId = "intake" | "workbench" | "queue" | "eval";

export default function HomePage() {
  const [activeTab, setActiveTab] = useState<TabId>("intake");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [cases, setCases] = useState<BuiltinCaseItem[]>([]);
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [benchmark, setBenchmark] = useState<Record<string, unknown> | null>(null);
  const [currentResult, setCurrentResult] = useState<FullPipelineResult | null>(null);
  const [sourceBuiltinId, setSourceBuiltinId] = useState<string | null>(null);
  const [apiError, setApiError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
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
    } catch (e) {
      setApiError(
        e instanceof Error
          ? e.message
          : "Backend API unreachable on http://127.0.0.1:8000. Start FastAPI server."
      );
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleResultReady = async (res: FullPipelineResult, builtinId?: string) => {
    setCurrentResult(res);
    setSourceBuiltinId(builtinId || null);
    setActiveTab("workbench");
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
      setSourceBuiltinId(claimId.startsWith("CLM-SYN-") || claimId === "CLM-DEMO-001" ? claimId : null);
      setActiveTab("workbench");
    } catch (e) {
      console.error(e);
    }
  };

  return (
    <div className="min-h-screen flex flex-col">
      {/* Top Executive Navigation Header */}
      <header className="bg-axa-dark text-white border-b border-slate-800 sticky top-0 z-30">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-3.5 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-axa-navy flex items-center justify-center relative shadow-inner border border-indigo-400/30">
              <Shield className="w-6 h-6 text-white" />
              <span className="absolute -top-1 -right-1 w-3 h-3 rounded-full bg-axa-red border-2 border-axa-dark" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-lg font-extrabold tracking-tight">VeriClaim Shield</h1>
                <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded bg-indigo-500/20 text-indigo-200 border border-indigo-400/30">
                  HackShield 2026
                </span>
              </div>
              <p className="text-[11px] text-slate-400">
                Explainable Multimodal Claims Arbitration · Squad IGOV (Yassine Agourd &amp; Omar Chekroun)
              </p>
            </div>
          </div>

          {/* Live System Status Pills */}
          <div className="flex flex-wrap items-center gap-2 text-[11px]">
            {health ? (
              <>
                <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                  <Cpu className="w-3.5 h-3.5" />
                  {health.cuda_available ? health.gpu_name : "CPU Mode"}
                </span>
                <span
                  className={`px-2.5 py-1 rounded-full border ${
                    health.vehide_yolo_ready
                      ? "bg-indigo-500/20 text-indigo-200 border-indigo-400/30"
                      : "bg-amber-500/20 text-amber-200 border-amber-400/30"
                  }`}
                >
                  VehiDE YOLO: {health.vehide_yolo_ready ? "READY" : "TRAINING"}
                </span>
                <span
                  className={`px-2.5 py-1 rounded-full border ${
                    health.fraud_lgbm_ready
                      ? "bg-teal-500/20 text-teal-200 border-teal-400/30"
                      : "bg-slate-700 text-slate-300 border-slate-600"
                  }`}
                >
                  LightGBM+SHAP: {health.fraud_lgbm_ready ? "READY" : "OFF"}
                </span>
              </>
            ) : (
              <span className="px-2.5 py-1 rounded-full bg-rose-500/20 text-rose-200">
                Connecting to API...
              </span>
            )}
            <button
              onClick={loadAll}
              className="p-1.5 rounded-lg bg-white/10 hover:bg-white/20 text-slate-200 transition-colors"
              title="Refresh system status & benchmarks"
            >
              <RefreshCw className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        {/* Tab Strip */}
        <div className="max-w-7xl mx-auto px-4 sm:px-6 flex gap-1 overflow-x-auto">
          <TabButton
            active={activeTab === "intake"}
            onClick={() => setActiveTab("intake")}
            icon={<Upload className="w-4 h-4" />}
            label="Claim Intake & Live Demo"
          />
          <TabButton
            active={activeTab === "workbench"}
            onClick={() => setActiveTab("workbench")}
            icon={<SearchCheck className="w-4 h-4" />}
            label="Adjuster Workbench"
            badge={currentResult ? currentResult.claim_id : undefined}
          />
          <TabButton
            active={activeTab === "queue"}
            onClick={() => setActiveTab("queue")}
            icon={<ListChecks className="w-4 h-4" />}
            label="Review Queue"
            badge={runs.length > 0 ? String(runs.length) : undefined}
          />
          <TabButton
            active={activeTab === "eval"}
            onClick={() => setActiveTab("eval")}
            icon={<BarChart3 className="w-4 h-4" />}
            label="Eval & LLMOps Dashboard"
          />
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-6">
        {apiError && (
          <div className="mb-6 rounded-2xl bg-rose-50 border border-rose-200 p-4 text-sm text-rose-800 flex items-center justify-between">
            <span>{apiError}</span>
            <button
              onClick={loadAll}
              className="px-3 py-1 rounded-lg bg-rose-700 text-white text-xs font-semibold"
            >
              Retry
            </button>
          </div>
        )}

        {activeTab === "intake" && (
          <ClientIntake cases={cases} onResultReady={handleResultReady} />
        )}

        {activeTab === "workbench" &&
          (currentResult ? (
            <AdjusterWorkbench
              result={currentResult}
              sourceBuiltinId={sourceBuiltinId}
              onResultUpdated={(updated) => {
                setCurrentResult(updated);
                api.listRuns().then(setRuns).catch(() => {});
              }}
            />
          ) : (
            <div className="bg-white rounded-2xl border border-slate-200 p-10 text-center space-y-3">
              <SearchCheck className="w-10 h-10 text-slate-300 mx-auto" />
              <h3 className="font-bold text-slate-800">No Claim Selected Yet</h3>
              <p className="text-xs text-slate-500">
                Launch one of the built-in cases or submit a new multimodal claim from the Intake tab.
              </p>
              <button
                onClick={() => setActiveTab("intake")}
                className="px-4 py-2 rounded-xl bg-axa-navy text-white text-xs font-semibold"
              >
                Go to Claim Intake
              </button>
            </div>
          ))}

        {activeTab === "queue" && (
          <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6">
            <h2 className="text-lg font-bold text-slate-900 mb-4">
              Human Review &amp; Audit Queue (SQLite Persisted)
            </h2>
            {runs.length === 0 ? (
              <p className="text-sm text-slate-500">
                No processed claims yet. Run a scenario from the Intake tab.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead>
                    <tr className="border-b border-slate-200 text-slate-500">
                      <th className="py-2 pr-3">Claim ID</th>
                      <th className="py-2 px-3">Decision</th>
                      <th className="py-2 px-3">Route</th>
                      <th className="py-2 px-3">Fraud Score</th>
                      <th className="py-2 px-3">Latency</th>
                      <th className="py-2 px-3">Human Sign-Off</th>
                      <th className="py-2 pl-3 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {runs.map((r) => (
                      <tr key={r.claim_id} className="hover:bg-slate-50">
                        <td className="py-3 pr-3 font-mono font-bold text-slate-900">{r.claim_id}</td>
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
                        <td className="py-3 px-3 font-mono">{(r.fraud_score * 100).toFixed(0)}%</td>
                        <td className="py-3 px-3 font-mono text-slate-500">
                          {r.latency_ms.toFixed(1)} ms
                        </td>
                        <td className="py-3 px-3">
                          {r.human_override ? (
                            <span className="text-emerald-700 font-semibold">
                              {r.human_override.final_decision} ({r.human_override.reviewer_name})
                            </span>
                          ) : r.needs_human_review ? (
                            <span className="text-amber-700">Awaiting review</span>
                          ) : (
                            <span className="text-slate-400">Auto-closed</span>
                          )}
                        </td>
                        <td className="py-3 pl-3 text-right">
                          <button
                            onClick={() => handleOpenSavedRun(r.claim_id)}
                            className="inline-flex items-center gap-1 px-3 py-1 rounded-lg bg-axa-navy text-white font-semibold hover:bg-indigo-900"
                          >
                            Open <ExternalLink className="w-3 h-3" />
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

        {activeTab === "eval" && <EvaluationDashboard benchmark={benchmark} />}
      </main>
    </div>
  );
}

function TabButton({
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
      className={`inline-flex items-center gap-2 px-4 py-2.5 text-xs font-semibold border-b-2 transition-colors whitespace-nowrap ${
        active
          ? "border-axa-red text-white bg-white/5"
          : "border-transparent text-slate-400 hover:text-slate-200"
      }`}
    >
      {icon}
      <span>{label}</span>
      {badge && (
        <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-white/15 text-white">
          {badge}
        </span>
      )}
    </button>
  );
}

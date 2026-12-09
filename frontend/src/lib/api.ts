import type {
  BuiltinCaseItem,
  ChaosResponse,
  CopilotAnswer,
  FullPipelineResult,
  HealthResponse,
  RunSummary,
} from "./types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

async function request<T>(path: string, init?: RequestInit, retries = 1): Promise<T> {
  try {
    const res = await fetch(`${API_BASE}${path}`, {
      ...init,
      cache: "no-store",
    });
    if (!res.ok) {
      const text = await res.text();
      throw new Error(`Erreur serveur (${res.status}) : ${text.slice(0, 200)}`);
    }
    return (await res.json()) as T;
  } catch (err) {
    const isNetwork = err instanceof TypeError;
    if (isNetwork && retries > 0) {
      await new Promise((r) => setTimeout(r, 450));
      return request<T>(path, init, retries - 1);
    }
    if (isNetwork) {
      throw new Error(
        `Serveur API (${API_BASE}) temporairement inaccessible. Vérifiez que la fenêtre Backend FastAPI est ouverte puis cliquez sur Réessayer.`
      );
    }
    throw err;
  }
}

export const api = {
  health: () => request<HealthResponse>("/api/health"),
  listCases: () => request<BuiltinCaseItem[]>("/api/cases"),
  runCase: (claimId: string) =>
    request<FullPipelineResult>(`/api/cases/${encodeURIComponent(claimId)}/run`, {
      method: "POST",
    }),
  uploadClaim: (formData: FormData) =>
    request<FullPipelineResult>("/api/claims/upload", {
      method: "POST",
      body: formData,
    }),
  listRuns: () => request<RunSummary[]>("/api/runs"),
  getRun: (claimId: string) =>
    request<FullPipelineResult>(`/api/runs/${encodeURIComponent(claimId)}`),
  overrideRun: (
    claimId: string,
    payload: {
      reviewer_name: string;
      final_decision: string;
      approved_amount_eur: number | null;
      notes: string;
    }
  ) =>
    request<FullPipelineResult>(`/api/runs/${encodeURIComponent(claimId)}/override`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  runChaos: (claimId: string, perturbation: string) =>
    request<ChaosResponse>("/api/chaos/perturb", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ claim_id: claimId, perturbation }),
    }),
  askCopilot: (claimId: string, question: string) =>
    request<CopilotAnswer>("/api/copilot/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ claim_id: claimId, question }),
    }),
  getBenchmark: () => request<Record<string, unknown>>("/api/benchmark"),
};

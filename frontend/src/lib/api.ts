import type {
  AgentInfo,
  AnalyticsResponse,
  DashboardData,
  EvaluationOverviewResponse,
  NewsResponse,
  OptimizationHistoryResponse,
  PublicSettings,
  PuzzleDetailResponse,
  PuzzleSummary,
  SimulationDetail,
  TrainingRoundsResponse,
  WorkflowState,
} from "./types";

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const err = await res.json();
      detail = err.detail || detail;
    } catch {
      // ignore parse failure
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () =>
    apiFetch<{ status: string; llm_provider: string; active_model: string; workflow_status: string }>(
      "/api/health"
    ),
  dashboard: () => apiFetch<DashboardData>("/api/dashboard"),
  agents: () => apiFetch<{ agents: AgentInfo[]; workflow: WorkflowState }>("/api/agents"),
  agentDetail: (id: string) => apiFetch<AgentInfo>(`/api/agents/${id}`),
  agentLogs: (id: string) => apiFetch<{ agent_id: string; logs: NonNullable<AgentInfo["logs"]> }>(`/api/agents/${id}/logs`),
  workflowStatus: () => apiFetch<{ workflow: WorkflowState; agents: AgentInfo[] }>("/api/workflow/status"),
  startWorkflow: (body: {
    mode: "train" | "evaluate" | "single";
    rounds?: number;
    dates?: string[];
    source_mode?: "live" | "fixture";
    llm_provider?: "groq" | "gemini" | "heuristic";
  }) => apiFetch<WorkflowState>("/api/workflow/start", { method: "POST", body: JSON.stringify(body) }),
  stopWorkflow: () => apiFetch<{ accepted: boolean; message: string }>("/api/workflow/stop", { method: "POST" }),
  puzzles: () => apiFetch<{ puzzles: PuzzleSummary[] }>("/api/puzzles"),
  puzzleDetail: (id: string, includeSolution = true) =>
    apiFetch<PuzzleDetailResponse>(`/api/puzzles/${id}?include_solution=${includeSolution}`),
  generatePuzzle: (body: {
    news_date: string;
    source_mode: "live" | "fixture";
    article_count: number;
    llm_provider?: "groq" | "gemini" | "heuristic";
  }) => apiFetch<{ puzzle: PuzzleDetailResponse["puzzle"]; validation: PuzzleDetailResponse["validation"]; grid_quality: number; intersections: number; topic_distribution: Record<string, number>; article_count: number; source_mode: string }>("/api/puzzles/generate", { method: "POST", body: JSON.stringify(body) }),
  puzzleDownloadUrl: (id: string) => `${API_BASE}/api/puzzles/${id}/download`,
  simulations: () => apiFetch<{ simulations: Array<{ simulation_id: string; puzzle_id: string; news_date: string; persona_scores?: Record<string, number> }> }>("/api/simulations"),
  simulationDetail: (id: string) => apiFetch<SimulationDetail>(`/api/simulation/${id}`),
  startSimulation: (body: { puzzle_id: string; source_mode: "live" | "fixture"; llm_provider?: "groq" | "gemini" | "heuristic" }) =>
    apiFetch<SimulationDetail>("/api/simulation/start", { method: "POST", body: JSON.stringify(body) }),
  trainingRounds: () => apiFetch<TrainingRoundsResponse>("/api/training/rounds"),
  optimizationHistory: () => apiFetch<OptimizationHistoryResponse>("/api/optimization/history"),
  analytics: (params?: { round?: string; persona?: string; news_date?: string; topic?: string }) => {
    const qs = new URLSearchParams();
    if (params?.round && params.round !== "all") qs.set("round", params.round);
    if (params?.persona && params.persona !== "all") qs.set("persona", params.persona);
    if (params?.news_date && params.news_date !== "all") qs.set("news_date", params.news_date);
    if (params?.topic && params.topic !== "all") qs.set("topic", params.topic);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiFetch<AnalyticsResponse>(`/api/analytics${suffix}`);
  },
  evaluations: () => apiFetch<EvaluationOverviewResponse>("/api/evaluations"),
  startEvaluation: (body: { dates: string[]; source_mode: "live" | "fixture"; llm_provider?: "groq" | "gemini" | "heuristic" }) =>
    apiFetch<WorkflowState>("/api/evaluation/start", { method: "POST", body: JSON.stringify(body) }),
  news: (params?: { topic?: string; news_date?: string; source_mode?: string }) => {
    const qs = new URLSearchParams();
    if (params?.topic && params.topic !== "all") qs.set("topic", params.topic);
    if (params?.news_date && params.news_date !== "all") qs.set("news_date", params.news_date);
    if (params?.source_mode) qs.set("source_mode", params.source_mode);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiFetch<NewsResponse>(`/api/news${suffix}`);
  },
  settings: () => apiFetch<PublicSettings>("/api/settings"),
  updateSettings: (body: Record<string, unknown>) =>
    apiFetch<PublicSettings>("/api/settings", { method: "PUT", body: JSON.stringify(body) }),
};

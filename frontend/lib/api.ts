const DEFAULT_PROD_API = "https://swe-agent-syyu.onrender.com";
const isLocalHost =
  typeof window !== "undefined" &&
  (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1");

export const API_BASE = (
  process.env.NEXT_PUBLIC_API_URL ||
  (isLocalHost ? "http://localhost:8080" : DEFAULT_PROD_API)
).replace(/\/+$/, "");

export interface User {
  id?: number;
  login: string;
  name?: string;
  avatar_url?: string;
}

export interface AuthStatus {
  authenticated: boolean;
  user?: User;
  oauth?: boolean;
  session_id?: string;
}

export interface Repo {
  id: number;
  name: string;
  full_name: string;
  description: string;
  language: string;
  stars: number;
  private: boolean;
  updated_at: string;
  html_url: string;
}

export interface ChatSession {
  session_id: string;
  title: string;
  created_at?: number;
}

export interface RepoIssue {
  number: number;
  title: string;
  state: string;
  body: string;
  labels: string[];
  author: string;
  comments: number;
  html_url: string;
  updated_at: string;
}

export interface Run {
  id: string;
  user_id?: number | null;
  repo: string;
  task: string;
  parent_run_id?: string | null;
  status: "queued" | "running" | "completed" | "failed" | "cancelled";
  branch?: string | null;
  pr_url?: string | null;
  steps: number;
  tokens_in: number;
  tokens_out: number;
  error?: string | null;
  trace_url?: string | null;
  created_at: string;
  started_at?: string | null;
  finished_at?: string | null;
}

export interface RunEvent {
  id?: number;
  run_id: string;
  seq: number;
  type: string;
  payload: any;
  created_at?: string | number;
}

async function fetchApi<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const url = `${API_BASE}${endpoint.startsWith("/") ? endpoint : `/${endpoint}`}`;
  const headers = new Headers(options.headers || {});

  if (!headers.has("Content-Type") && options.body && typeof options.body === "string") {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(url, {
    ...options,
    headers,
    credentials: "include",
  });

  if (!res.ok) {
    let errorDetail = `HTTP ${res.status}: ${res.statusText}`;
    try {
      const errJson = await res.json();
      if (errJson.detail) errorDetail = errJson.detail;
      else if (errJson.message) errorDetail = errJson.message;
    } catch {
    }
    throw new Error(errorDetail);
  }

  return res.json();
}

export const api = {
  getAuthStatus: () => fetchApi<AuthStatus>("/auth/status"),
  patLogin: (pat: string) => fetchApi<{ ok: boolean; user: User; session_id?: string }>("/auth/pat-login", {
    method: "POST",
    body: JSON.stringify({ pat }),
  }),
  logout: () => fetchApi<{ ok: boolean }>("/auth/logout", { method: "POST" }),

  getRepos: () => fetchApi<Repo[]>("/repos"),
  getRepoIssues: (owner: string, repo: string, state: string = "open") =>
    fetchApi<RepoIssue[]>(`/repos/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/issues?state=${encodeURIComponent(state)}`),

  getChatSessions: () => fetchApi<{ sessions: ChatSession[] }>("/chat/sessions"),
  getChatSessionHistory: (sessionId: string) => fetchApi<{
    session_id: string;
    history: Array<{ role: string; content: string }>;
  }>(`/chat/sessions/${sessionId}`),
  deleteChatSession: (sessionId: string) => fetchApi<{ ok: boolean }>(`/chat/sessions/${sessionId}`, {
    method: "DELETE",
  }),
  stopChatSession: (sessionId: string) => fetchApi<{ ok: boolean; session_id: string; status: string }>(`/chat/sessions/${sessionId}/stop`, {
    method: "POST",
  }),
  getHealth: () => fetchApi<{
    status: string;
    llm_available: boolean;
    model: string;
    provider: string;
    endpoint: string;
  }>("/health"),

  getRuns: (limit: number = 50) => fetchApi<Run[]>(`/runs?limit=${limit}`),
  getRunDetails: (runId: string) => fetchApi<Run>(`/runs/${runId}`),
  createRun: (repo: string, task: string) => fetchApi<{
    run_id: string;
    status: string;
    repo: string;
    task: string;
    created_at: string;
  }>("/runs", {
    method: "POST",
    body: JSON.stringify({ repo, task }),
  }),
  cancelRun: (runId: string) => fetchApi<{ run_id: string; status: string; message: string }>(`/runs/${runId}/cancel`, {
    method: "POST",
  }),
  continueRun: (runId: string, task: string) => fetchApi<{
    run_id: string;
    parent_run_id: string;
    status: string;
    repo: string;
    task: string;
  }>(`/runs/${runId}/continue`, {
    method: "POST",
    body: JSON.stringify({ task }),
  }),
};

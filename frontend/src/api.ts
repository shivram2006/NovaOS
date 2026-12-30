import type {
  AgentManifest,
  ApprovalItem,
  AuditEntry,
  BrainsOverview,
  BudgetRow,
  ContentCalendarItem,
  DailyReport,
  ExecutionPlan,
  FreelanceTrackerResponse,
  MemoryItem,
  PlanResponse,
  Principal,
  RecipeSummary,
  ResearchArtifactItem,
  SetupProfileResponse,
  SystemStatus,
  TaskDetail,
  TaskItem,
} from "./types";

let csrfToken = "";

export function setCsrfToken(token: string) {
  csrfToken = token;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();
  const headers: Record<string, string> = {
    ...(init.headers as Record<string, string> | undefined),
  };
  if (init.body !== undefined && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  if (!["GET", "HEAD", "OPTIONS"].includes(method) && csrfToken) {
    headers["X-CSRF-Token"] = csrfToken;
  }

  const res = await fetch(path, {
    ...init,
    method,
    headers,
    credentials: "include",
  });

  if (res.status === 204) {
    return undefined as T;
  }
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const errBody = (await res.json()) as { detail?: string };
      if (errBody.detail) detail = errBody.detail;
    } catch {
      // keep default message
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}

export const api = {
  status: () => request<SystemStatus>("/api/status"),
  authStatus: () => request<{ needs_setup: boolean; auth_required?: boolean }>("/api/auth/status"),
  me: () => request<Principal>("/api/auth/me"),
  setup: (username: string, password: string) =>
    request<Principal>("/api/auth/setup", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),
  login: (username: string, password: string) =>
    request<Principal>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),
  logout: () => request<void>("/api/auth/logout", { method: "POST" }),

  dailyReport: () => request<DailyReport>("/api/chief/report/daily"),
  createPlan: (instruction: string) =>
    request<PlanResponse>("/api/chief/plan", {
      method: "POST",
      body: JSON.stringify({ instruction }),
    }),
  executePlan: (plan: ExecutionPlan) =>
    request<{ enqueued_count: number; task_ids: string[] }>("/api/chief/execute", {
      method: "POST",
      body: JSON.stringify(plan),
    }),

  listTasks: (status?: string) =>
    request<TaskItem[]>(status ? `/api/tasks?status=${encodeURIComponent(status)}` : "/api/tasks"),
  getTask: (id: string) => request<TaskDetail>(`/api/tasks/${encodeURIComponent(id)}`),
  taskAction: (id: string, action: "pause" | "resume" | "cancel" | "retry") =>
    request<TaskItem>(`/api/tasks/${encodeURIComponent(id)}/${action}`, { method: "POST" }),

  listApprovals: (status?: string) =>
    request<ApprovalItem[]>(
      status ? `/api/approvals?status=${encodeURIComponent(status)}` : "/api/approvals",
    ),
  editApproval: (id: string, payload: Record<string, unknown>) =>
    request<ApprovalItem>(`/api/approvals/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: JSON.stringify({ payload }),
    }),
  approveItem: (id: string, note = "") =>
    request<ApprovalItem>(`/api/approvals/${encodeURIComponent(id)}/approve`, {
      method: "POST",
      body: JSON.stringify({ note }),
    }),
  rejectItem: (id: string, note = "") =>
    request<ApprovalItem>(`/api/approvals/${encodeURIComponent(id)}/reject`, {
      method: "POST",
      body: JSON.stringify({ note }),
    }),
  batchApprove: (approvalIds: string[], note = "") =>
    request<ApprovalItem[]>("/api/approvals/batch-approve", {
      method: "POST",
      body: JSON.stringify({ approval_ids: approvalIds, note }),
    }),

  listAgents: () => request<AgentManifest[]>("/api/agents"),
  listRecipes: () => request<RecipeSummary[]>("/api/recipes"),

  brainsOverview: () => request<BrainsOverview>("/api/brains"),
  toggleProvider: (id: string, enabled: boolean) =>
    request<{ id: string; enabled: boolean }>(`/api/brains/${encodeURIComponent(id)}/toggle`, {
      method: "POST",
      body: JSON.stringify({ enabled }),
    }),
  testProvider: (id: string) =>
    request<{ id: string; ok: boolean; detail: string }>(
      `/api/brains/${encodeURIComponent(id)}/test`,
      { method: "POST" },
    ),
  listBudgets: () => request<BudgetRow[]>("/api/brains/budgets"),
  upsertBudget: (row: {
    scope: string;
    scope_key: string;
    token_limit: number;
    usd_limit: number;
  }) =>
    request<BudgetRow>("/api/brains/budgets", {
      method: "POST",
      body: JSON.stringify(row),
    }),
  invalidateCache: () =>
    request<{ cleared: number }>("/api/brains/cache/invalidate", { method: "POST" }),

  listAudit: (category?: string) =>
    request<AuditEntry[]>(
      category ? `/api/audit?category=${encodeURIComponent(category)}` : "/api/audit",
    ),

  listMemory: (q = "") =>
    request<MemoryItem[]>(q ? `/api/memory?q=${encodeURIComponent(q)}` : "/api/memory"),
  addMemory: (payload: { category: string; content: string; data_class: string }) =>
    request<{ id: string }>("/api/memory", { method: "POST", body: JSON.stringify(payload) }),
  confirmMemory: (id: string) =>
    request<{ id: string; confirmed: boolean }>(`/api/memory/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: JSON.stringify({ confirmed: true }),
    }),
  deleteMemory: (id: string) =>
    request<void>(`/api/memory/${encodeURIComponent(id)}`, { method: "DELETE" }),
  exportMemory: () => request<MemoryItem[]>("/api/memory/export"),

  getSetupProfile: () => request<SetupProfileResponse>("/api/setup/profile"),
  saveSetupProfile: (fields: Record<string, unknown>) =>
    request<{ saved: string[] }>("/api/setup/profile", {
      method: "POST",
      body: JSON.stringify({ fields }),
    }),

  freelanceTracker: () => request<FreelanceTrackerResponse>("/api/freelance/tracker"),
  freelancePlatforms: () =>
    request<{ platform: string; mode: string; status: string }[]>("/api/freelance/platforms"),

  socialCalendar: () => request<ContentCalendarItem[]>("/api/social/calendar"),
  socialPlatforms: () =>
    request<{ platform: string; mode: string; status: string }[]>("/api/social/platforms"),
  socialGenerate: (brand: string) =>
    request<{ calendar_days: number; approval_ids: string[] }>("/api/social/generate", {
      method: "POST",
      body: JSON.stringify({ brand, post_count: 2 }),
    }),

  researchLibrary: () => request<ResearchArtifactItem[]>("/api/research/library"),
  resumeArtifacts: () => request<ResearchArtifactItem[]>("/api/resume/artifacts"),
};

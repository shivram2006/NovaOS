export interface Principal {
  user_id: string;
  username: string;
  role: string;
  csrf_token: string;
}

export interface SystemStatus {
  app: string;
  version: string;
  profile: "local" | "production";
  phase: number;
  timezone: string;
  paid_limit_usd: number;
  cache_backend: string;
  status: string;
  auth_required?: boolean;
  timestamp_utc: string;
}

export interface TaskItem {
  id: string;
  description: string;
  assigned_agent: string;
  status: string;
  priority: number;
  attempt_count: number;
  needs_approval: boolean;
  blocked_reason: string | null;
  evidence: Record<string, unknown> | null;
  result_summary: string | null;
  created_at: string;
  updated_at: string;
}

export interface TaskDetail {
  task: TaskItem;
  depends_on: string[];
  steps: { step_key: string; status: string; attempt_count: number }[];
  checkpoints: { seq: number; step_key: string; created_at: string }[];
  events: {
    event_type: string;
    from_status: string | null;
    to_status: string | null;
    actor: string;
    message: string;
    created_at: string;
  }[];
}

export interface LiveTaskEvent {
  id: number;
  task_id: string;
  event_type: string;
  from_status: string | null;
  to_status: string | null;
  actor: string;
  message: string;
  created_at: string;
}

export interface PlanTask {
  key: string;
  agent: string;
  description: string;
  depends_on: string[];
  priority: number;
  deadline: string | null;
  inputs: Record<string, unknown>;
  success_criteria: string[];
  data_class: "PUBLIC" | "INTERNAL" | "PERSONAL" | "SECRET";
  needs_approval: boolean;
  max_model_calls: number;
}

export interface ExecutionPlan {
  goal: string;
  language: "en" | "hi" | "hinglish";
  assumptions: string[];
  clarifying_question: string | null;
  blocked_reason: string | null;
  source: "recipe" | "model" | "heuristic" | "blocked";
  recipe_id: string | null;
  tasks: PlanTask[];
}

export interface PlanResponse {
  plan: ExecutionPlan;
  estimated_model_calls: number;
  validation: { valid: boolean; errors: string[]; warnings: string[] };
}

export interface ApprovalItem {
  id: string;
  task_id: string;
  batch_id: string | null;
  action_type: string;
  recipient: string;
  account: string;
  estimated_cost_usd: number;
  reason: string;
  evidence: Record<string, unknown>;
  payload: Record<string, unknown>;
  payload_hash: string;
  status: string;
  auto_approved: boolean;
  expires_at: string;
  decided_by: string | null;
  decided_at: string | null;
}

export interface AgentManifest {
  name: string;
  version: string;
  purpose: string;
  capabilities: string[];
  permissions: string[];
  data_classes: string[];
  default_budget_tokens: number;
  default_max_model_calls: number;
  test_only: boolean;
}

export interface RecipeSummary {
  id: string;
  version: string;
  description: string;
  task_count: number;
  agents: string[];
}

export interface BrainProvider {
  id: string;
  name: string;
  kind: string;
  enabled: boolean;
  status: string;
  data_use_policy: string;
  allows_personal_data: boolean;
  masked_key: string;
  checked_date: string | null;
  cooldown_until: string | null;
  last_success_at: string | null;
  last_error: string | null;
  usage: { calls: number; tokens: number; cost_usd: number };
}

export interface BrainModel {
  id: string;
  provider_id: string;
  name: string;
  tier: string;
  capabilities: string[];
  context_window: number | string;
  input_cost_per_1k: number | string;
  output_cost_per_1k: number | string;
  free_tier_info: string;
  checked_date: string | null;
  enabled: boolean;
}

export interface CacheStats {
  total_calls: number;
  cache_hits: number;
  hit_rate_pct: number;
  tokens_saved: number;
}

export interface BrainsOverview {
  providers: BrainProvider[];
  models: BrainModel[];
  cache_stats: CacheStats;
}

export interface BudgetRow {
  scope: string;
  scope_key: string;
  token_limit: number;
  tokens_used: number;
  usd_limit: number;
  usd_used: number;
}

export interface AuditEntry {
  id: number;
  category: string;
  action: string;
  actor: string;
  target_type: string | null;
  target_id: string | null;
  details: Record<string, unknown>;
  created_at: string;
}

export interface DailyReport {
  generated_at_utc: string;
  window_hours: number;
  completed: {
    task_id: string;
    agent: string;
    description: string;
    evidence: Record<string, unknown> | null;
    completed_at: string | null;
  }[];
  waiting_approvals: {
    approval_id: string;
    task_id: string;
    action_type: string;
    recipient: string;
    expires_at: string;
  }[];
  failures: {
    task_id: string;
    agent: string;
    status: string;
    reason: string;
  }[];
  upcoming_deadlines: {
    task_id: string;
    description: string;
    deadline: string | null;
  }[];
  usage: {
    llm_calls: number;
    prompt_tokens: number;
    completion_tokens: number;
    cost_usd: number;
    cache: CacheStats;
  };
  suggested_next_actions: string[];
}

export interface MemoryItem {
  id: string;
  category: string;
  content: string;
  source: string;
  confidence: number;
  data_class: string;
  confirmed: boolean;
  created_at: string;
}

export interface SetupProfileResponse {
  fields: Record<string, unknown>;
  missing_by_agent: Record<string, string[]>;
}

export interface FreelanceTrackerItem {
  id: string;
  platform: string;
  title: string;
  url: string | null;
  status: string;
  receipt_id: string | null;
  details: Record<string, unknown>;
  created_at: string;
}

export interface FreelanceTrackerResponse {
  stats: {
    total: number;
    submitted: number;
    replied: number;
    won: number;
    win_rate_pct: number;
  };
  items: FreelanceTrackerItem[];
}

export interface ContentCalendarItem {
  id: string;
  brand: string;
  platform: string;
  format: string;
  status: string;
  title: string;
  external_post_id: string | null;
  external_url: string | null;
  created_at: string;
}

export interface ResearchArtifactItem {
  id: string;
  kind: string;
  name: string;
  storage_path: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
}

export type PageId =
  | "core"
  | "overview"
  | "command"
  | "tasks"
  | "approvals"
  | "applications"
  | "private_jobs"
  | "govt_jobs"
  | "leads"
  | "email"
  | "media"
  | "content"
  | "research"
  | "resumes"
  | "agents"
  | "brains"
  | "memory"
  | "setup"
  | "logs"
  | "settings";

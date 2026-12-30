import type { ApprovalItem, LiveTaskEvent, TaskItem } from "../types";

export type CoreShape =
  | "star"
  | "linked_nodes"
  | "pulse_waves"
  | "layered_rings"
  | "stacked_sheets"
  | "radar_sweep"
  | "column_lattice"
  | "hexagon_grid"
  | "folding_planes";

export type AgentVisualState =
  | "idle"
  | "listening"
  | "thinking"
  | "working"
  | "speaking"
  | "approval"
  | "failed"
  | "done"
  | "disconnected";

export interface AgentSpec {
  id: string;
  label: string;
  subtitle: string;
  accent: string;
  orbitAccent: string;
  coreShape: CoreShape;
  voiceCharacter: string;
  radius: number;
  position: [number, number, number];
  isCenter?: boolean;
  /** Default pitch/rate variation so every agent sounds distinct even with shared TTS voices */
  voicePitch: number;
  voiceRate: number;
  sampleHinglish: string;
  aliases: string[];
}

export const AGENT_SPECS: AgentSpec[] = [
  {
    id: "chief",
    label: "NOVA",
    subtitle: "Chief of Staff",
    accent: "#22d3ee",
    orbitAccent: "#f59e0b",
    coreShape: "star",
    voiceCharacter: "Calm, confident",
    radius: 1.45,
    position: [0, 0, 0],
    isCenter: true,
    voicePitch: 1.0,
    voiceRate: 1.0,
    sampleHinglish: "Main NOVA hoon. Aapka plan ready hai, kaam shuru kar rahi hoon.",
    aliases: ["nova", "chief", "chief of staff", "planner"],
  },
  {
    id: "freelance",
    label: "Freelance",
    subtitle: "Business Dev",
    accent: "#22c55e",
    orbitAccent: "#86efac",
    coreShape: "linked_nodes",
    voiceCharacter: "Energetic",
    radius: 0.62,
    position: [4.8, 1.3, 0.9],
    voicePitch: 1.12,
    voiceRate: 1.12,
    sampleHinglish: "Freelance desk ready hai! Best Python projects shortlist ho rahe hain.",
    aliases: ["freelance", "upwork", "freelancer", "fiverr", "bid", "proposal"],
  },
  {
    id: "social_media",
    label: "Social Media",
    subtitle: "Content Factory",
    accent: "#ec4899",
    orbitAccent: "#f9a8d4",
    coreShape: "pulse_waves",
    voiceCharacter: "Lively",
    radius: 0.62,
    position: [3.3, -1.6, 3.0],
    voicePitch: 1.24,
    voiceRate: 1.1,
    sampleHinglish: "Social Media ready hai! Aaj ka Instagram post draft ban raha hai.",
    aliases: ["social", "social media", "instagram", "content", "post", "reel"],
  },
  {
    id: "research",
    label: "Research",
    subtitle: "Deep Research",
    accent: "#3b82f6",
    orbitAccent: "#93c5fd",
    coreShape: "layered_rings",
    voiceCharacter: "Thoughtful",
    radius: 0.62,
    position: [-0.2, 2.2, 4.1],
    voicePitch: 0.92,
    voiceRate: 0.94,
    sampleHinglish: "Research unit online hai. Verified sources check karke report dunga.",
    aliases: ["research", "deep research", "report", "sources"],
  },
  {
    id: "resume",
    label: "Resume",
    subtitle: "Career Docs",
    accent: "#f8fafc",
    orbitAccent: "#bae6fd",
    coreShape: "stacked_sheets",
    voiceCharacter: "Clear, professional",
    radius: 0.62,
    position: [-3.9, 1.5, 2.5],
    voicePitch: 1.0,
    voiceRate: 0.98,
    sampleHinglish: "Resume desk ready hai. Sirf verified facts ke saath ATS resume banega.",
    aliases: ["resume", "cv", "cover letter", "ats"],
  },
  {
    id: "private_jobs",
    label: "Private Jobs",
    subtitle: "Remote Hunter",
    accent: "#14b8a6",
    orbitAccent: "#5eead4",
    coreShape: "radar_sweep",
    voiceCharacter: "Friendly",
    radius: 0.62,
    position: [-4.9, -1.2, -0.6],
    voicePitch: 1.08,
    voiceRate: 1.04,
    sampleHinglish: "Private Jobs ready hai. Fresh remote roles scan kar raha hoon.",
    aliases: ["private jobs", "jobs", "remote jobs", "job hunter", "naukri"],
  },
  {
    id: "govt_jobs",
    label: "Government Jobs",
    subtitle: "Official Boards",
    accent: "#eab308",
    orbitAccent: "#fde047",
    coreShape: "column_lattice",
    voiceCharacter: "Formal, steady",
    radius: 0.62,
    position: [-2.6, 1.8, -3.5],
    voicePitch: 0.85,
    voiceRate: 0.92,
    sampleHinglish: "Government Jobs desk active hai. Official notices aur eligibility check honge.",
    aliases: ["government jobs", "govt jobs", "sarkari", "ssc", "upsc", "rpsc", "isro"],
  },
  {
    id: "leads",
    label: "Leads",
    subtitle: "CRM & Outreach",
    accent: "#f97316",
    orbitAccent: "#fdba74",
    coreShape: "hexagon_grid",
    voiceCharacter: "Warm",
    radius: 0.62,
    position: [1.3, -1.7, -3.9],
    voicePitch: 0.96,
    voiceRate: 1.02,
    sampleHinglish: "Leads desk taiyaar hai. Clean contacts aur compliant drafts milenge.",
    aliases: ["leads", "crm", "clients", "outreach", "whatsapp"],
  },
  {
    id: "email",
    label: "Email",
    subtitle: "Inbox Manager",
    accent: "#a855f7",
    orbitAccent: "#d8b4fe",
    coreShape: "folding_planes",
    voiceCharacter: "Quick, polite",
    radius: 0.62,
    position: [4.1, 0.3, -2.8],
    voicePitch: 1.16,
    voiceRate: 1.14,
    sampleHinglish: "Email desk ready hai. Inbox classify karke safe reply drafts bana dunga.",
    aliases: ["email", "mail", "gmail", "outlook", "inbox"],
  },
];

export interface AgentLiveSnapshot {
  state: AgentVisualState;
  statusText: string;
  activeTask: TaskItem | null;
  pendingApprovals: ApprovalItem[];
  recentTasks: TaskItem[];
  failureReason: string | null;
  beamFromNova: boolean;
}

export function normalizeAgentId(raw: string): string {
  const key = raw.trim().toLowerCase();
  if (key === "chief_of_staff" || key === "nova" || key === "system") return "chief";
  if (key === "social") return "social_media";
  return AGENT_SPECS.some((a) => a.id === key) ? key : "chief";
}

export function deriveAgentSnapshots(args: {
  connected: boolean;
  tasks: TaskItem[];
  approvals: ApprovalItem[];
  liveEvents: LiveTaskEvent[];
  listeningAgentId: string | null;
  speakingAgentId: string | null;
  recentlyDoneIds: Set<string>;
}): Record<string, AgentLiveSnapshot> {
  const { connected, tasks, approvals, listeningAgentId, speakingAgentId, recentlyDoneIds } = args;
  const out: Record<string, AgentLiveSnapshot> = {};

  for (const spec of AGENT_SPECS) {
    const agentTasks = tasks.filter((t) => normalizeAgentId(t.assigned_agent) === spec.id);
    const taskIds = new Set(agentTasks.map((t) => t.id));
    const pendingApprovals = approvals.filter(
      (a) => a.status === "PENDING" && taskIds.has(a.task_id),
    );
    const running = agentTasks.find((t) =>
      ["RUNNING", "ASSIGNED", "RETRYING"].includes(t.status),
    );
    const planning = agentTasks.find((t) => ["PLANNING", "PENDING"].includes(t.status));
    const failed = agentTasks.find((t) => ["FAILED", "BLOCKED"].includes(t.status));

    let state: AgentVisualState = "idle";
    let statusText = "Idle";
    let activeTask: TaskItem | null = running ?? planning ?? failed ?? agentTasks[0] ?? null;
    let failureReason: string | null = failed?.blocked_reason ?? null;
    let beamFromNova = false;

    if (!connected) {
      state = "disconnected";
      statusText = "Disconnected";
      activeTask = null;
      beamFromNova = false;
    } else if (speakingAgentId === spec.id) {
      state = "speaking";
      statusText = "Speaking";
    } else if (listeningAgentId === spec.id) {
      state = "listening";
      statusText = "Listening";
    } else if (pendingApprovals.length > 0) {
      state = "approval";
      statusText = `Approval (${pendingApprovals.length})`;
    } else if (running) {
      state = "working";
      statusText = running.status === "ASSIGNED" ? "Assigned" : "Working";
      beamFromNova = !spec.isCenter;
    } else if (failed && !running) {
      state = "failed";
      statusText = failed.status === "BLOCKED" ? "Blocked" : "Failed";
      failureReason = failed.blocked_reason ?? "Task failed — open panel to inspect";
    } else if (planning) {
      state = "thinking";
      statusText = planning.status === "PLANNING" ? "Planning" : "Queued";
      beamFromNova = !spec.isCenter && planning.status === "PENDING";
    } else if (recentlyDoneIds.has(spec.id)) {
      state = "done";
      statusText = "Done";
    }

    out[spec.id] = {
      state,
      statusText,
      activeTask,
      pendingApprovals,
      recentTasks: agentTasks.slice(0, 8),
      failureReason,
      beamFromNova,
    };
  }

  return out;
}

export function stateLabelColor(state: AgentVisualState): string {
  switch (state) {
    case "listening":
      return "#38bdf8";
    case "thinking":
      return "#67e8f9";
    case "working":
      return "#22d3ee";
    case "speaking":
      return "#a5f3fc";
    case "approval":
      return "#f59e0b";
    case "failed":
      return "#ef4444";
    case "done":
      return "#22c55e";
    case "disconnected":
      return "#64748b";
    default:
      return "#94a3b8";
  }
}

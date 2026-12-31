import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api";
import { useVoiceInput } from "../hooks/useVoiceInput";
import {
  AGENT_SPECS,
  deriveAgentSnapshots,
  normalizeAgentId,
  stateLabelColor,
} from "../scene/agents";
import type { QualityLevel } from "../scene/AgentSphere";
import { NovaScene } from "../scene/NovaScene";
import type {
  ApprovalItem,
  ExecutionPlan,
  LiveTaskEvent,
  PageId,
  TaskItem,
} from "../types";

export interface VoiceHudBridge {
  micLevel: number;
  speakLevel: number;
  listeningAgentId: string | null;
  speakingAgentId: string | null;
  lastHeard: string;
  lastSpoken: string;
  muted: boolean;
  wakeEnabled: boolean;
  activeLabel: string;
  onToggleMute: () => void;
  onToggleWake: () => void;
  onStopSpeaking: () => void;
  onOpenVoiceSettings: () => void;
  onSpeakText?: (agentId: string, romanText: string, priority?: number) => void;
  onHandleVoiceCommand?: (text: string, targetAgentId?: string | null) => boolean;
}

interface NovaCorePageProps {
  connected: boolean;
  liveEvents: LiveTaskEvent[];
  onNavigate: (page: PageId) => void;
  voice?: VoiceHudBridge;
}

const MENU_ITEMS: { id: PageId; label: string }[] = [
  { id: "overview", label: "Overview" },
  { id: "command", label: "Command Centre" },
  { id: "tasks", label: "Tasks" },
  { id: "approvals", label: "Approvals" },
  { id: "applications", label: "Applications" },
  { id: "private_jobs", label: "Private Jobs" },
  { id: "govt_jobs", label: "Government Jobs" },
  { id: "leads", label: "Leads & CRM" },
  { id: "email", label: "Email Centre" },
  { id: "media", label: "Media Studio" },
  { id: "content", label: "Content Calendar" },
  { id: "research", label: "Research Library" },
  { id: "resumes", label: "Resume Manager" },
  { id: "agents", label: "Agents" },
  { id: "brains", label: "Brains & API" },
  { id: "memory", label: "Memory" },
  { id: "setup", label: "First-Run Setup" },
  { id: "logs", label: "Logs" },
  { id: "settings", label: "Settings" },
];

export function NovaCorePage({ connected, liveEvents, onNavigate, voice }: NovaCorePageProps) {
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [approvals, setApprovals] = useState<ApprovalItem[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const [quality, setQuality] = useState<QualityLevel>("medium");
  const [fps, setFps] = useState<number>(0);
  const [command, setCommand] = useState("");
  const [agentCommand, setAgentCommand] = useState("");
  const [planPreview, setPlanPreview] = useState<ExecutionPlan | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [editApprovalId, setEditApprovalId] = useState<string | null>(null);
  const [editPayloadText, setEditPayloadText] = useState("");
  const [recentlyDoneIds, setRecentlyDoneIds] = useState<Set<string>>(new Set());
  const prevDoneRef = useRef<Set<string>>(new Set());

  const refreshData = useCallback(async () => {
    if (!connected) return;
    try {
      const [tList, aList] = await Promise.all([api.listTasks(), api.listApprovals("PENDING")]);
      setTasks(tList);
      setApprovals(aList);

      // Detect newly completed tasks -> trigger one green pulse per agent
      const currentDone = new Set(tList.filter((t) => t.status === "COMPLETED").map((t) => t.id));
      const newAgents = new Set<string>();
      for (const t of tList) {
        if (t.status === "COMPLETED" && !prevDoneRef.current.has(t.id)) {
          newAgents.add(normalizeAgentId(t.assigned_agent));
        }
      }
      prevDoneRef.current = currentDone;
      if (newAgents.size > 0) {
        setRecentlyDoneIds(newAgents);
        window.setTimeout(() => setRecentlyDoneIds(new Set()), 4500);
      }
    } catch {
      // backend may be momentarily disconnected
    }
  }, [connected]);

  useEffect(() => {
    void refreshData();
    const timer = window.setInterval(() => void refreshData(), 4000);
    return () => window.clearInterval(timer);
  }, [refreshData, liveEvents.length]);

  // Esc closes selected agent panel or interrupts active speech
  useEffect(() => {
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === "Escape") {
        voice?.onStopSpeaking();
        if (selectedId) setSelectedId(null);
        if (menuOpen) setMenuOpen(false);
        if (planPreview) setPlanPreview(null);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [selectedId, menuOpen, planPreview, voice]);

  const snapshots = useMemo(
    () =>
      deriveAgentSnapshots({
        connected,
        tasks,
        approvals,
        liveEvents,
        listeningAgentId: voice?.listeningAgentId ?? null,
        speakingAgentId: voice?.speakingAgentId ?? null,
        recentlyDoneIds,
      }),
    [
      connected,
      tasks,
      approvals,
      liveEvents,
      voice?.listeningAgentId,
      voice?.speakingAgentId,
      recentlyDoneIds,
    ],
  );

  const submitCommand = useCallback(
    async (raw: string, targetAgent?: string | null) => {
      const trimmed = raw.trim();
      if (!trimmed) return;
      if (voice?.onHandleVoiceCommand?.(trimmed, targetAgent)) {
        setCommand("");
        setAgentCommand("");
        return;
      }
      setBusy(true);
      setNotice(null);
      const effectiveText =
        targetAgent && targetAgent !== "chief"
          ? `[${AGENT_SPECS.find((a) => a.id === targetAgent)?.label ?? targetAgent}] ${trimmed}`
          : trimmed;
      try {
        const res = await api.createPlan(effectiveText);
        setPlanPreview(res.plan);
        setCommand("");
        setAgentCommand("");
        if (res.plan.blocked_reason) {
          setNotice(res.plan.blocked_reason);
          voice?.onSpeakText?.("chief", res.plan.blocked_reason);
          return;
        }
        if (res.plan.clarifying_question) {
          setNotice(res.plan.clarifying_question);
          voice?.onSpeakText?.("chief", res.plan.clarifying_question);
          return;
        }
        if (res.plan.tasks.length > 0 && res.validation.valid) {
          const enq = await api.executePlan(res.plan);
          setNotice(`Plan accepted — ${enq.enqueued_count} task(s) assigned.`);
          voice?.onSpeakText?.(
            targetAgent || "chief",
            `Plan ready hai. ${enq.enqueued_count} task assign ho gaye hain.`,
          );
          await refreshData();
        }
      } catch (err) {
        const msg = err instanceof Error ? err.message : "Failed to plan instruction";
        setNotice(msg);
        voice?.onSpeakText?.("chief", `Maaf kijiye, error aaya: ${msg}`);
      } finally {
        setBusy(false);
      }
    },
    [refreshData, voice],
  );

  const fallbackMic = useVoiceInput(
    useCallback(
      (transcript: string) => {
        setCommand(transcript);
        void submitCommand(transcript, selectedId);
      },
      [selectedId, submitCommand],
    ),
  );

  const selectedSpec = selectedId ? AGENT_SPECS.find((a) => a.id === selectedId) ?? null : null;
  const selectedSnap = selectedId ? snapshots[selectedId] ?? null : null;

  const handleApprovalAction = async (id: string, kind: "approve" | "reject") => {
    try {
      if (kind === "approve") await api.approveItem(id);
      else await api.rejectItem(id);
      setNotice(`Approval ${kind === "approve" ? "approved" : "rejected"}.`);
      await refreshData();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Approval action failed");
    }
  };

  const handleSaveApprovalEdit = async (id: string) => {
    try {
      const parsed = JSON.parse(editPayloadText) as Record<string, unknown>;
      await api.editApproval(id, parsed);
      setEditApprovalId(null);
      setNotice("Approval payload updated.");
      await refreshData();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Invalid JSON payload");
    }
  };

  return (
    <div className="relative h-screen w-screen overflow-hidden bg-[#02060f] text-slate-100 select-none">
      {/* Full-viewport 3D holographic canvas */}
      <NovaScene
        snapshots={snapshots}
        selectedId={selectedId}
        quality={quality}
        onQualityAutoDrop={setQuality}
        onFpsSample={setFps}
        onSelect={(id) => setSelectedId(id || null)}
        micLevel={voice?.micLevel ?? (fallbackMic.listening ? 0.65 : 0)}
        speakLevel={voice?.speakLevel ?? 0}
        connected={connected}
      />

      {/* Top HUD Bar */}
      <header className="pointer-events-none fixed top-0 inset-x-0 z-20 flex items-center justify-between px-4 py-3">
        <div className="pointer-events-auto flex items-center gap-3 rounded-xl border border-cyan-500/25 bg-[#040d1d]/80 px-3.5 py-2 backdrop-blur-md">
          <span className="h-2.5 w-2.5 rounded-full bg-cyan-400 shadow-[0_0_10px_#22d3ee]" />
          <div>
            <h1 className="text-sm font-bold tracking-[0.22em] text-cyan-200 leading-none">
              NOVAOS
            </h1>
            <p className="text-[10px] font-mono tracking-[0.18em] text-amber-300/90 mt-0.5">
              AI AGENT CORE
            </p>
          </div>
          <span
            className={`ml-2 inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[10px] font-mono ${
              connected
                ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                : "border-red-500/40 bg-red-500/15 text-red-300"
            }`}
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                connected ? "bg-emerald-400" : "bg-red-400"
              }`}
            />
            {connected ? "LIVE" : "DISCONNECTED"}
          </span>
        </div>

        <div className="pointer-events-auto flex items-center gap-2">
          <span className="hidden sm:inline rounded-lg border border-slate-700/70 bg-[#040d1d]/75 px-2.5 py-1.5 text-[11px] font-mono text-slate-300">
            {fps > 0 ? `${fps} FPS` : "— FPS"}
          </span>
          <select
            aria-label="3D Quality"
            value={quality}
            onChange={(e) => setQuality(e.target.value as QualityLevel)}
            className="rounded-lg border border-slate-700/70 bg-[#040d1d]/80 px-2 py-1.5 text-[11px] font-mono text-slate-200 focus:outline-none focus:border-cyan-400"
          >
            <option value="low">Low</option>
            <option value="medium">Medium</option>
            <option value="high">High</option>
          </select>
          {voice && (
            <>
              <button
                type="button"
                onClick={voice.onToggleMute}
                className={`rounded-lg border px-2.5 py-1.5 text-[11px] font-mono transition-colors ${
                  voice.muted
                    ? "border-red-500/40 bg-red-500/15 text-red-300"
                    : "border-cyan-500/30 bg-[#040d1d]/80 text-cyan-200"
                }`}
              >
                {voice.muted ? "Muted" : "Audio On"}
              </button>
              <button
                type="button"
                onClick={voice.onOpenVoiceSettings}
                className="rounded-lg border border-slate-700/70 bg-[#040d1d]/80 px-2.5 py-1.5 text-[11px] font-mono text-slate-200 hover:border-cyan-400"
              >
                Voices
              </button>
            </>
          )}
          <div className="relative">
            <button
              type="button"
              onClick={() => setMenuOpen((o) => !o)}
              className="rounded-lg border border-cyan-500/35 bg-[#040d1d]/85 px-3 py-1.5 text-xs font-semibold text-cyan-200 hover:bg-cyan-500/15"
            >
              Menu
            </button>
            {menuOpen && (
              <div className="absolute right-0 mt-2 w-48 rounded-xl border border-cyan-500/30 bg-[#040d1d]/95 p-1.5 shadow-2xl backdrop-blur-lg z-30">
                {MENU_ITEMS.map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => {
                      setMenuOpen(false);
                      onNavigate(m.id);
                    }}
                    className="w-full rounded-lg px-3 py-1.5 text-left text-xs text-slate-200 hover:bg-cyan-500/15 hover:text-cyan-200"
                  >
                    {m.label}
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>
      </header>

      {/* Slim Right-Side Live Tasks Panel (real DB tasks only — zero fake items) */}
      {!selectedSpec && (
        <aside className="fixed right-4 top-20 bottom-28 z-10 hidden md:flex w-64 flex-col rounded-xl border border-cyan-500/20 bg-[#040d1d]/75 p-3 backdrop-blur-md">
          <div className="flex items-center justify-between border-b border-slate-800 pb-2">
            <span className="text-[11px] font-mono tracking-widest text-cyan-300 uppercase">
              Live Tasks
            </span>
            <span className="text-[11px] font-mono text-slate-400">{tasks.length}</span>
          </div>
          <div className="mt-2 flex-1 overflow-y-auto space-y-2 pr-1 select-text">
            {tasks.length === 0 ? (
              <p className="text-xs text-slate-400 pt-4 text-center">
                No tasks queued yet. Type or say &ldquo;Hey Nova&rdquo; below.
              </p>
            ) : (
              tasks.slice(0, 14).map((t) => {
                const aId = normalizeAgentId(t.assigned_agent);
                const spec = AGENT_SPECS.find((s) => s.id === aId);
                return (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => setSelectedId(aId)}
                    className="w-full rounded-lg border border-slate-800 bg-slate-950/60 p-2 text-left hover:border-cyan-500/40"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span
                        className="text-[10px] font-mono font-semibold"
                        style={{ color: spec?.accent ?? "#22d3ee" }}
                      >
                        {spec?.label ?? t.assigned_agent}
                      </span>
                      <span className="text-[10px] font-mono text-slate-400">{t.status}</span>
                    </div>
                    <p className="text-xs text-slate-200 line-clamp-2 mt-1">{t.description}</p>
                    {t.result_summary && (
                      <p className="text-[10px] text-emerald-300/90 mt-1 line-clamp-1">
                        {t.result_summary}
                      </p>
                    )}
                  </button>
                );
              })
            )}
          </div>
        </aside>
      )}

      {/* Clicked Agent Inspector Panel (Esc returns) */}
      {selectedSpec && selectedSnap && (
        <aside className="fixed right-4 top-20 bottom-28 z-20 flex w-[min(24rem,calc(100vw-2rem))] flex-col rounded-xl border bg-[#040d1d]/92 p-4 shadow-2xl backdrop-blur-lg select-text"
          style={{ borderColor: `${selectedSpec.accent}66` }}
        >
          <div className="flex items-start justify-between border-b border-slate-800 pb-3">
            <div>
              <div className="flex items-center gap-2">
                <span
                  className="h-3 w-3 rounded-full"
                  style={{
                    backgroundColor: selectedSpec.accent,
                    boxShadow: `0 0 12px ${selectedSpec.accent}`,
                  }}
                />
                <h2 className="text-base font-bold text-white">{selectedSpec.label}</h2>
              </div>
              <p className="text-[11px] font-mono text-slate-400 mt-0.5">
                {selectedSpec.subtitle} · Voice: {selectedSpec.voiceCharacter}
              </p>
              <span
                className="inline-block mt-1 text-[11px] font-mono"
                style={{ color: stateLabelColor(selectedSnap.state) }}
              >
                {selectedSnap.statusText}
              </span>
            </div>
            <button
              type="button"
              onClick={() => setSelectedId(null)}
              className="rounded border border-slate-700 px-2 py-0.5 text-[11px] font-mono text-slate-300 hover:border-cyan-400"
            >
              Esc
            </button>
          </div>

          <div className="mt-3 flex-1 overflow-y-auto space-y-4 pr-1 text-xs">
            {selectedSnap.failureReason && (
              <div className="rounded-lg border border-red-500/40 bg-red-500/10 p-2.5 text-red-200">
                {selectedSnap.failureReason}
              </div>
            )}

            {/* Pending Approvals (CLICK-ONLY safety — never approved by voice!) */}
            {selectedSnap.pendingApprovals.length > 0 && (
              <section>
                <h3 className="text-[10px] font-mono uppercase tracking-wider text-amber-300 mb-1.5">
                  Pending Approvals ({selectedSnap.pendingApprovals.length})
                </h3>
                <div className="space-y-2">
                  {selectedSnap.pendingApprovals.map((ap) => (
                    <div
                      key={ap.id}
                      className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-2.5"
                    >
                      <div className="font-semibold text-amber-200">
                        {ap.action_type} → {ap.recipient}
                      </div>
                      <p className="text-[11px] text-slate-300 mt-0.5">{ap.reason}</p>
                      {editApprovalId === ap.id ? (
                        <div className="mt-2 space-y-1.5">
                          <textarea
                            value={editPayloadText}
                            onChange={(e) => setEditPayloadText(e.target.value)}
                            rows={4}
                            className="w-full rounded bg-slate-950 p-1.5 font-mono text-[10px] text-slate-100 border border-slate-700"
                          />
                          <div className="flex gap-1.5">
                            <button
                              type="button"
                              onClick={() => void handleSaveApprovalEdit(ap.id)}
                              className="rounded bg-cyan-600 px-2 py-1 text-[10px] text-white"
                            >
                              Save
                            </button>
                            <button
                              type="button"
                              onClick={() => setEditApprovalId(null)}
                              className="rounded bg-slate-700 px-2 py-1 text-[10px] text-slate-200"
                            >
                              Cancel
                            </button>
                          </div>
                        </div>
                      ) : (
                        <div className="mt-2 flex gap-1.5">
                          <button
                            type="button"
                            onClick={() => void handleApprovalAction(ap.id, "approve")}
                            className="rounded bg-emerald-600 px-2.5 py-1 text-[10px] font-semibold text-white hover:bg-emerald-500"
                          >
                            Approve
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setEditApprovalId(ap.id);
                              setEditPayloadText(JSON.stringify(ap.payload, null, 2));
                            }}
                            className="rounded bg-slate-700 px-2 py-1 text-[10px] text-slate-100 hover:bg-slate-600"
                          >
                            Edit
                          </button>
                          <button
                            type="button"
                            onClick={() => void handleApprovalAction(ap.id, "reject")}
                            className="rounded bg-red-600/80 px-2 py-1 text-[10px] text-white hover:bg-red-500"
                          >
                            Reject
                          </button>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </section>
            )}

            {/* Recent Task History & Results */}
            <section>
              <h3 className="text-[10px] font-mono uppercase tracking-wider text-cyan-300 mb-1.5">
                Recent Work
              </h3>
              {selectedSnap.recentTasks.length === 0 ? (
                <p className="text-slate-400">No tasks recorded for this agent yet.</p>
              ) : (
                <div className="space-y-1.5">
                  {selectedSnap.recentTasks.map((t) => (
                    <div
                      key={t.id}
                      className="rounded-lg border border-slate-800 bg-slate-950/70 p-2"
                    >
                      <div className="flex justify-between font-mono text-[10px]">
                        <span className="text-slate-400">{t.status}</span>
                        <span className="text-slate-500">
                          {new Date(t.updated_at).toLocaleTimeString()}
                        </span>
                      </div>
                      <p className="text-slate-100 mt-0.5">{t.description}</p>
                      {t.result_summary && (
                        <p className="text-emerald-300 text-[11px] mt-0.5">{t.result_summary}</p>
                      )}
                      {t.evidence && (
                        <pre className="mt-1 overflow-x-auto rounded bg-slate-900 p-1 text-[10px] text-cyan-200/90">
                          {JSON.stringify(t.evidence, null, 2)}
                        </pre>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>

          {/* Direct command box for clicked agent */}
          <form
            className="mt-3 flex gap-1.5 border-t border-slate-800 pt-3"
            onSubmit={(ev) => {
              ev.preventDefault();
              void submitCommand(agentCommand, selectedSpec.id);
            }}
          >
            <input
              type="text"
              value={agentCommand}
              onChange={(e) => setAgentCommand(e.target.value)}
              placeholder={`Command ${selectedSpec.label}…`}
              className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white placeholder:text-slate-500 focus:border-cyan-400 focus:outline-none"
            />
            <button
              type="submit"
              disabled={busy || !agentCommand.trim()}
              className="rounded-lg bg-cyan-500 px-3 py-1.5 text-xs font-semibold text-slate-950 disabled:opacity-50"
            >
              Send
            </button>
          </form>
        </aside>
      )}

      {/* Plan preview chip when a new command arrives */}
      {planPreview && planPreview.tasks.length > 0 && (
        <div className="fixed left-4 top-20 z-20 max-w-xs rounded-xl border border-cyan-500/30 bg-[#040d1d]/88 p-3 backdrop-blur-md">
          <div className="flex items-center justify-between">
            <span className="text-[10px] font-mono uppercase tracking-wider text-amber-300">
              Active Plan ({planPreview.tasks.length} steps)
            </span>
            <button
              type="button"
              onClick={() => setPlanPreview(null)}
              className="text-[10px] text-slate-400 hover:text-white"
            >
              ✕
            </button>
          </div>
          <ul className="mt-1.5 space-y-1 text-xs text-slate-200">
            {planPreview.tasks.map((pt) => (
              <li key={pt.key} className="flex items-start gap-1.5">
                <span className="text-cyan-400 font-mono text-[10px] mt-0.5">{pt.agent}:</span>
                <span className="line-clamp-2">{pt.description}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Bottom Floating Command Bar & Live Captions */}
      <div className="fixed bottom-4 inset-x-4 z-20 flex flex-col items-center gap-2 pointer-events-none">
        {(voice?.lastHeard || voice?.lastSpoken || notice) && (
          <div className="pointer-events-auto max-w-2xl w-full rounded-lg border border-cyan-500/25 bg-[#040d1d]/85 px-3 py-1.5 text-xs backdrop-blur-md flex flex-col gap-0.5 select-text">
            {voice?.lastHeard && (
              <p className="text-cyan-200">
                <span className="font-mono text-[10px] text-cyan-400 mr-1.5">HEARD:</span>
                {voice.lastHeard}
              </p>
            )}
            {voice?.lastSpoken && (
              <p className="text-amber-200">
                <span className="font-mono text-[10px] text-amber-400 mr-1.5">NOVA:</span>
                {voice.lastSpoken}
              </p>
            )}
            {notice && !voice?.lastSpoken && <p className="text-slate-200">{notice}</p>}
          </div>
        )}

        <form
          onSubmit={(ev) => {
            ev.preventDefault();
            void submitCommand(command, selectedId);
          }}
          className="pointer-events-auto max-w-2xl w-full flex items-center gap-2 rounded-2xl border border-cyan-500/40 bg-[#040d1d]/90 p-2 shadow-[0_0_30px_rgba(34,211,238,0.18)] backdrop-blur-xl"
        >
          <button
            type="button"
            aria-label="Toggle microphone"
            onClick={voice ? voice.onToggleWake : fallbackMic.toggle}
            className={`h-10 w-10 shrink-0 rounded-xl border flex items-center justify-center transition-all ${
              voice?.listeningAgentId || fallbackMic.listening
                ? "border-cyan-300 bg-cyan-400/25 text-cyan-200 shadow-[0_0_16px_#22d3ee]"
                : "border-slate-700 bg-slate-900/90 text-slate-300 hover:border-cyan-400"
            }`}
            title={voice?.activeLabel ?? "Voice command (mic)"}
          >
            <svg className="h-4 w-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2}>
              <rect x="9" y="3" width="6" height="11" rx="3" />
              <path d="M5 11a7 7 0 0 0 14 0" />
              <line x1="12" y1="18" x2="12" y2="21" />
            </svg>
          </button>

          <input
            type="text"
            value={command}
            onChange={(e) => setCommand(e.target.value)}
            placeholder={
              selectedSpec
                ? `Speak or type for ${selectedSpec.label}…`
                : 'Say "Hey Nova" or type a command (EN / Hindi / Hinglish)…'
            }
            className="flex-1 bg-transparent px-2 text-sm text-white placeholder:text-slate-400 focus:outline-none select-text"
          />

          {voice?.speakingAgentId && (
            <button
              type="button"
              onClick={voice.onStopSpeaking}
              className="rounded-xl border border-amber-400/50 bg-amber-500/20 px-3 py-2 text-xs font-semibold text-amber-200 hover:bg-amber-500/30"
            >
              Stop
            </button>
          )}

          <button
            type="submit"
            disabled={busy || !command.trim()}
            className="rounded-xl bg-gradient-to-r from-cyan-400 to-amber-400 px-4 py-2 text-xs font-bold text-slate-950 transition-opacity disabled:opacity-40"
          >
            {busy ? "Planning…" : "Run"}
          </button>
        </form>
      </div>
    </div>
  );
}

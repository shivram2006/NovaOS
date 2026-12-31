import { useEffect, useState } from "react";
import { api, setCsrfToken } from "./api";
import { AuthGate } from "./components/AuthGate";
import { NavIcon } from "./components/Icons";
import { VoiceSettingsModal } from "./components/VoiceSettingsModal";
import { useEventStream } from "./hooks/useEventStream";
import { useNovaVoice } from "./voice/useNovaVoice";
import { AgentsPage } from "./pages/AgentsPage";
import { ApplicationsPage } from "./pages/ApplicationsPage";
import { ApprovalsPage } from "./pages/ApprovalsPage";
import { BrainsPage } from "./pages/BrainsPage";
import { CommandCentrePage } from "./pages/CommandCentrePage";
import { ContentCalendarPage } from "./pages/ContentCalendarPage";
import { EmailCentrePage } from "./pages/EmailCentrePage";
import { GovtJobsPage } from "./pages/GovtJobsPage";
import { LeadsCrmPage } from "./pages/LeadsCrmPage";
import { LogsPage } from "./pages/LogsPage";
import { MediaStudioPage } from "./pages/MediaStudioPage";
import { MemoryPage } from "./pages/MemoryPage";
import { NovaCorePage } from "./pages/NovaCorePage";
import { OverviewPage } from "./pages/OverviewPage";
import { PrivateJobsPage } from "./pages/PrivateJobsPage";
import { ResearchLibraryPage } from "./pages/ResearchLibraryPage";
import { ResumeManagerPage } from "./pages/ResumeManagerPage";
import { SettingsPage } from "./pages/SettingsPage";
import { SetupPage } from "./pages/SetupPage";
import { TasksPage } from "./pages/TasksPage";
import type { PageId, Principal, SystemStatus } from "./types";

const NAV_ITEMS: { id: PageId; label: string }[] = [
  { id: "core", label: "3D Core (Home)" },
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

export default function App() {
  const [dark, setDark] = useState(() => localStorage.getItem("novaos_theme") !== "light");
  const [page, setPage] = useState<PageId>("core");
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [principal, setPrincipal] = useState<Principal | null>(null);
  const [needsSetup, setNeedsSetup] = useState(false);
  const [booting, setBooting] = useState(true);
  const [voiceModalOpen, setVoiceModalOpen] = useState(false);

  const novaVoice = useNovaVoice({
    onCommand: (text, targetAgentId) => {
      const label = targetAgentId && targetAgentId !== "chief" ? `[${targetAgentId}] ` : "";
      void api
        .createPlan(`${label}${text}`)
        .then(async (res) => {
          if (res.plan.blocked_reason) {
            novaVoice.speak("chief", res.plan.blocked_reason, 5);
            return;
          }
          if (res.plan.clarifying_question) {
            novaVoice.speak("chief", res.plan.clarifying_question, 5);
            return;
          }
          if (res.plan.tasks.length > 0 && res.validation.valid) {
            const enq = await api.executePlan(res.plan);
            novaVoice.speak(
              targetAgentId ?? "chief",
              `Plan ready hai. ${enq.enqueued_count} task shuru ho gaye hain.`,
              4,
            );
          }
        })
        .catch((err) => {
          novaVoice.speak(
            "chief",
            `Error aaya: ${err instanceof Error ? err.message : "unknown"}`,
            5,
          );
        });
    },
  });

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.setItem("novaos_theme", dark ? "dark" : "light");
  }, [dark]);

  useEffect(() => {
    Promise.all([api.status(), api.authStatus()])
      .then(async ([sys, auth]) => {
        setStatus(sys);
        setNeedsSetup(auth.needs_setup);
        if (auth.auth_required === false || sys.auth_required === false) {
          const me = await api.me();
          setCsrfToken(me.csrf_token);
          setPrincipal(me);
          return;
        }
        if (!auth.needs_setup) {
          try {
            const me = await api.me();
            setCsrfToken(me.csrf_token);
            setPrincipal(me);
          } catch {
            setPrincipal(null);
          }
        }
      })
      .catch(() => {
        // leave shell visible
      })
      .finally(() => setBooting(false));
  }, []);

  const sse = useEventStream(principal !== null);
  const timezone = status?.timezone ?? "Asia/Kolkata";

  const handleLogout = async () => {
    try {
      await api.logout();
    } finally {
      setCsrfToken("");
      setPrincipal(null);
    }
  };

  if (booting) {
    return (
      <main className="min-h-screen flex items-center justify-center bg-[#02060f] text-sm text-cyan-300 font-mono">
        Loading NOVAOS…
      </main>
    );
  }

  if (!principal) {
    return (
      <AuthGate
        needsSetup={needsSetup}
        onAuthenticated={(p) => {
          setNeedsSetup(false);
          setPrincipal(p);
        }}
      />
    );
  }

  if (page === "core") {
    return (
      <>
        <NovaCorePage
          connected={sse.connected}
          liveEvents={sse.events}
          onNavigate={setPage}
          voice={{
            micLevel: novaVoice.micLevel,
            speakLevel: novaVoice.speakLevel,
            listeningAgentId: novaVoice.listeningAgentId,
            speakingAgentId: novaVoice.speakingAgentId,
            lastHeard: novaVoice.lastHeard,
            lastSpoken: novaVoice.lastSpoken,
            muted: novaVoice.muted,
            wakeEnabled: novaVoice.wakeEnabled,
            activeLabel: novaVoice.wakeEnabled
              ? 'Listening locally for "Hey Nova" (click to stop)'
              : "Click to start mic / Hey Nova wake listener",
            onToggleMute: () => novaVoice.setMuted((m) => !m),
            onToggleWake: novaVoice.toggleWake,
            onStopSpeaking: novaVoice.stopSpeaking,
            onOpenVoiceSettings: () => setVoiceModalOpen(true),
            onSpeakText: novaVoice.speak,
            onHandleVoiceCommand: novaVoice.handleVoiceCommand,
          }}
        />
        <VoiceSettingsModal
          open={voiceModalOpen}
          onClose={() => setVoiceModalOpen(false)}
          voices={novaVoice.voices}
          settings={novaVoice.settings}
          muted={novaVoice.muted}
          onToggleMute={() => novaVoice.setMuted((m) => !m)}
          onUpdate={novaVoice.updateAgentVoice}
          onTest={(id, text) => novaVoice.speak(id, text, 10)}
        />
      </>
    );
  }

  return (
    <div className="min-h-screen flex bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100">
      <aside
        className={`${
          mobileNavOpen ? "fixed inset-y-0 left-0 z-40 block" : "hidden"
        } md:static md:block w-60 shrink-0 border-r border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 flex flex-col`}
      >
        <div className="flex items-center justify-between px-2 pb-4 border-b border-slate-200 dark:border-slate-800">
          <div>
            <h1 className="text-lg font-semibold tracking-tight text-slate-900 dark:text-white">
              NOVAOS
            </h1>
            <p className="text-[11px] font-mono text-slate-500">
              Phase {status?.phase ?? 4} · {status?.profile ?? "local"}
            </p>
          </div>
          <button
            type="button"
            className="md:hidden text-xs text-slate-500"
            onClick={() => setMobileNavOpen(false)}
          >
            Close
          </button>
        </div>

        <nav aria-label="Primary" className="mt-4 space-y-1 flex-1">
          {NAV_ITEMS.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                setPage(item.id);
                setMobileNavOpen(false);
              }}
              className={`w-full flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                page === item.id
                  ? "bg-indigo-50 text-indigo-700 dark:bg-indigo-950/70 dark:text-indigo-300"
                  : "text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
              }`}
            >
              <NavIcon id={item.id} />
              <span>{item.label}</span>
            </button>
          ))}
        </nav>

        <div className="mt-6 pt-4 border-t border-slate-200 dark:border-slate-800 px-2 flex items-center justify-between text-xs">
          <span
            className={`inline-flex items-center gap-1.5 ${
              sse.connected
                ? "text-emerald-600 dark:text-emerald-400"
                : "text-amber-600 dark:text-amber-400"
            }`}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                sse.connected ? "bg-emerald-500" : "bg-amber-500"
              }`}
            />
            {sse.connected ? "SSE Live" : "Reconnecting"}
          </span>
          <button
            type="button"
            onClick={() => setDark((d) => !d)}
            className="text-slate-500 hover:text-slate-800 dark:hover:text-slate-200"
          >
            {dark ? "Light" : "Dark"}
          </button>
        </div>
      </aside>

      <div className="flex-1 min-w-0 flex flex-col">
        <header className="md:hidden flex items-center justify-between border-b border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 px-4 py-3">
          <button
            type="button"
            onClick={() => setMobileNavOpen(true)}
            className="text-sm font-medium text-indigo-600 dark:text-indigo-400"
          >
            Menu
          </button>
          <span className="text-sm font-semibold">NOVAOS</span>
          <span className="text-xs text-slate-500">{sse.connected ? "Live" : "Offline"}</span>
        </header>

        <main className="flex-1 p-6 md:p-8 max-w-6xl w-full mx-auto">
          {page === "overview" && (
            <OverviewPage timezone={timezone} liveEvents={sse.events} onNavigate={setPage} />
          )}
          {page === "command" && (
            <CommandCentrePage liveEvents={sse.events} onNavigate={setPage} />
          )}
          {page === "tasks" && <TasksPage timezone={timezone} liveEvents={sse.events} />}
          {page === "approvals" && <ApprovalsPage timezone={timezone} />}
          {page === "applications" && <ApplicationsPage />}
          {page === "private_jobs" && <PrivateJobsPage />}
          {page === "govt_jobs" && <GovtJobsPage />}
          {page === "leads" && <LeadsCrmPage />}
          {page === "email" && <EmailCentrePage />}
          {page === "media" && <MediaStudioPage />}
          {page === "content" && <ContentCalendarPage />}
          {page === "research" && <ResearchLibraryPage />}
          {page === "resumes" && <ResumeManagerPage />}
          {page === "agents" && <AgentsPage />}
          {page === "brains" && <BrainsPage />}
          {page === "memory" && <MemoryPage />}
          {page === "setup" && <SetupPage />}
          {page === "logs" && <LogsPage timezone={timezone} liveEvents={sse.events} />}
          {page === "settings" && (
            <SettingsPage
              dark={dark}
              onToggleTheme={() => setDark((d) => !d)}
              status={status}
              principal={principal}
              onLogout={() => void handleLogout()}
            />
          )}
        </main>
      </div>
    </div>
  );
}

import { useCallback, useState, type FormEvent } from "react";
import { api } from "../api";
import { MicIcon } from "../components/Icons";
import { useVoiceInput } from "../hooks/useVoiceInput";
import type { DailyReport, LiveTaskEvent, PageId, PlanResponse } from "../types";

interface Props {
  liveEvents: LiveTaskEvent[];
  onNavigate: (page: PageId) => void;
}

export function CommandCentrePage({ liveEvents, onNavigate }: Props) {
  const [instruction, setInstruction] = useState("");
  const [planResp, setPlanResp] = useState<PlanResponse | null>(null);
  const [enqueuedMsg, setEnqueuedMsg] = useState<string | null>(null);
  const [report, setReport] = useState<DailyReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const onTranscript = useCallback((text: string) => {
    setInstruction((prev) => (prev ? `${prev} ${text}` : text));
  }, []);
  const voice = useVoiceInput(onTranscript);

  const handlePlan = async (e: FormEvent) => {
    e.preventDefault();
    if (!instruction.trim()) return;
    setBusy(true);
    setError(null);
    setEnqueuedMsg(null);
    try {
      const resp = await api.createPlan(instruction.trim());
      setPlanResp(resp);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Planning failed");
    } finally {
      setBusy(false);
    }
  };

  const handleExecute = async () => {
    if (!planResp || !planResp.validation.valid || planResp.plan.source === "blocked") return;
    setBusy(true);
    setError(null);
    try {
      const res = await api.executePlan(planResp.plan);
      setEnqueuedMsg(`Enqueued ${res.enqueued_count} task(s) into the task engine.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to enqueue plan");
    } finally {
      setBusy(false);
    }
  };

  const handleLoadReport = async () => {
    try {
      setReport(await api.dailyReport());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load report");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-900 dark:text-white">Command Centre</h2>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Give one instruction in English, Hindi, or Hinglish. Review the validated plan before enqueueing.
        </p>
      </div>

      <form
        onSubmit={handlePlan}
        className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-4"
      >
        <label
          htmlFor="command-input"
          className="block text-sm font-medium text-slate-700 dark:text-slate-300"
        >
          Instruction
        </label>
        <textarea
          id="command-input"
          rows={3}
          value={instruction}
          onChange={(e) => setInstruction(e.target.value)}
          placeholder="Example: Aaj remote Python jobs dhundo, resume customize karo, CodeSarthi ke liye 2 posts banao..."
          className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 p-3 text-sm text-slate-900 dark:text-slate-100"
        />
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="submit"
            disabled={busy || !instruction.trim()}
            className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
          >
            {busy ? "Planning…" : "Generate Plan"}
          </button>
          <button
            type="button"
            onClick={voice.toggle}
            className={`inline-flex items-center gap-2 rounded-lg border px-3 py-2 text-sm font-medium ${
              voice.listening
                ? "border-rose-500 bg-rose-50 text-rose-700 dark:bg-rose-950/60 dark:text-rose-200"
                : "border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800"
            }`}
          >
            <MicIcon />
            {voice.listening ? "Stop Listening" : voice.supported ? "Voice Input" : "Voice Unavailable"}
          </button>
          <button
            type="button"
            onClick={() => void handleLoadReport()}
            className="rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800"
          >
            Load Daily Report
          </button>
        </div>
        {voice.error && <p className="text-xs text-rose-600 dark:text-rose-400">{voice.error}</p>}
      </form>

      {error && (
        <div className="rounded-lg border border-rose-300 dark:border-rose-800 bg-rose-50 dark:bg-rose-950/60 p-3 text-sm text-rose-700 dark:text-rose-200">
          {error}
        </div>
      )}

      {enqueuedMsg && (
        <div className="rounded-lg border border-emerald-300 dark:border-emerald-800 bg-emerald-50 dark:bg-emerald-950/60 p-3 text-sm text-emerald-800 dark:text-emerald-200 flex items-center justify-between gap-3">
          <span>{enqueuedMsg}</span>
          <button
            type="button"
            onClick={() => onNavigate("tasks")}
            className="underline font-medium"
          >
            View Tasks
          </button>
        </div>
      )}

      {planResp && (
        <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-base font-semibold text-slate-900 dark:text-white">
                Structured Plan
              </h3>
              <p className="text-xs text-slate-500">
                Language: <span className="font-mono">{planResp.plan.language}</span> · Source:{" "}
                <span className="font-mono">{planResp.plan.source}</span> · Estimated model calls:{" "}
                <span className="font-mono tabular-nums">{planResp.estimated_model_calls}</span>
              </p>
            </div>
            <span
              className={`rounded-full px-2.5 py-1 text-xs font-medium ${
                planResp.plan.source === "blocked"
                  ? "bg-rose-100 text-rose-700 dark:bg-rose-950 dark:text-rose-300"
                  : planResp.validation.valid
                    ? "bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300"
                    : "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300"
              }`}
            >
              {planResp.plan.source === "blocked"
                ? "Blocked"
                : planResp.validation.valid
                  ? "Validated"
                  : "Invalid"}
            </span>
          </div>

          {planResp.plan.blocked_reason && (
            <p className="rounded-lg bg-rose-50 dark:bg-rose-950/60 p-3 text-sm text-rose-700 dark:text-rose-200">
              {planResp.plan.blocked_reason}
            </p>
          )}
          {planResp.plan.clarifying_question && (
            <p className="rounded-lg bg-amber-50 dark:bg-amber-950/60 p-3 text-sm text-amber-800 dark:text-amber-200">
              {planResp.plan.clarifying_question}
            </p>
          )}

          {planResp.plan.tasks.length > 0 && (
            <div className="space-y-2">
              {planResp.plan.tasks.map((t) => (
                <div
                  key={t.key}
                  className="rounded-lg border border-slate-200 dark:border-slate-800 p-3 flex flex-wrap items-start justify-between gap-2"
                >
                  <div>
                    <div className="flex items-center gap-2 text-xs font-mono">
                      <span className="font-semibold text-indigo-600 dark:text-indigo-400">
                        {t.key}
                      </span>
                      <span className="text-slate-600 dark:text-slate-300">{t.agent}</span>
                      <span className="rounded bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 text-slate-600 dark:text-slate-300">
                        {t.data_class}
                      </span>
                      {t.depends_on.length > 0 && (
                        <span className="text-slate-400">
                          depends: {t.depends_on.join(", ")}
                        </span>
                      )}
                    </div>
                    <p className="mt-1 text-sm text-slate-800 dark:text-slate-200">
                      {t.description}
                    </p>
                  </div>
                  {t.needs_approval && (
                    <span className="rounded-full bg-amber-100 dark:bg-amber-950 px-2.5 py-0.5 text-xs font-medium text-amber-800 dark:text-amber-300">
                      Approval Required
                    </span>
                  )}
                </div>
              ))}
              <button
                type="button"
                disabled={busy || !planResp.validation.valid}
                onClick={() => void handleExecute()}
                className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
              >
                Enqueue Safe Tasks
              </button>
            </div>
          )}
        </section>
      )}

      {report && (
        <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-2 text-sm">
          <h3 className="text-base font-semibold text-slate-900 dark:text-white">Daily Report</h3>
          <p className="text-slate-600 dark:text-slate-300">
            Completed: <strong>{report.completed.length}</strong> · Waiting approvals:{" "}
            <strong>{report.waiting_approvals.length}</strong> · Failures:{" "}
            <strong>{report.failures.length}</strong> · LLM calls:{" "}
            <strong>{report.usage.llm_calls}</strong> · Cost:{" "}
            <strong>${report.usage.cost_usd.toFixed(4)}</strong>
          </p>
          <ul className="list-disc pl-5 text-slate-700 dark:text-slate-300">
            {report.suggested_next_actions.map((a, i) => (
              <li key={i}>{a}</li>
            ))}
          </ul>
        </section>
      )}

      {liveEvents.length > 0 && (
        <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
          <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
            Live Progress Feed
          </h3>
          <ul className="mt-2 space-y-1.5 text-xs font-mono text-slate-600 dark:text-slate-300">
            {liveEvents.slice(0, 8).map((ev) => (
              <li key={ev.id}>
                [{ev.event_type}] {ev.task_id.slice(0, 8)} — {ev.message}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

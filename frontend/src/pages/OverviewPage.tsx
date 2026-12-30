import { useEffect, useState } from "react";
import { api } from "../api";
import type { DailyReport, LiveTaskEvent, PageId, TaskItem } from "../types";

interface Props {
  timezone: string;
  liveEvents: LiveTaskEvent[];
  onNavigate: (page: PageId) => void;
}

function formatLocal(iso: string | null, tz: string): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString("en-IN", { timeZone: tz });
  } catch {
    return iso;
  }
}

export function OverviewPage({ timezone, liveEvents, onNavigate }: Props) {
  const [report, setReport] = useState<DailyReport | null>(null);
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      const [rep, list] = await Promise.all([api.dailyReport(), api.listTasks()]);
      setReport(rep);
      setTasks(list);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load overview");
    }
  };

  useEffect(() => {
    void load();
  }, [liveEvents.length]);

  const runningCount = tasks.filter((t) => t.status === "RUNNING").length;
  const pendingCount = tasks.filter((t) =>
    ["PENDING", "ASSIGNED", "RETRYING"].includes(t.status),
  ).length;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-slate-900 dark:text-white">Overview</h2>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Real database snapshot ({timezone}) — no simulated metrics.
          </p>
        </div>
        <button
          type="button"
          onClick={() => onNavigate("command")}
          className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500"
        >
          Open Command Centre
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-300 dark:border-rose-800 bg-rose-50 dark:bg-rose-950/60 p-3 text-sm text-rose-700 dark:text-rose-200">
          {error}
        </div>
      )}

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          { label: "Completed (24h)", value: report?.completed.length ?? 0 },
          { label: "Running / Queued", value: `${runningCount} / ${pendingCount}` },
          { label: "Waiting Approvals", value: report?.waiting_approvals.length ?? 0 },
          { label: "Failures / Blocked", value: report?.failures.length ?? 0 },
          { label: "LLM Calls (24h)", value: report?.usage.llm_calls ?? 0 },
          {
            label: "Cache Hit Rate",
            value: `${(report?.usage.cache.hit_rate_pct ?? 0).toFixed(1)}%`,
          },
          { label: "Tokens Saved", value: report?.usage.cache.tokens_saved ?? 0 },
          { label: "Spend (24h)", value: `$${(report?.usage.cost_usd ?? 0).toFixed(4)}` },
        ].map((card) => (
          <div
            key={card.label}
            className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4"
          >
            <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
              {card.label}
            </p>
            <p className="mt-1.5 text-2xl font-semibold tabular-nums text-slate-900 dark:text-white">
              {card.value}
            </p>
          </div>
        ))}
      </div>

      <div className="grid lg:grid-cols-2 gap-6">
        <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
          <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
            Daily Report — Suggested Next Actions
          </h3>
          {report && report.suggested_next_actions.length > 0 ? (
            <ul className="mt-3 space-y-2 text-sm text-slate-700 dark:text-slate-300">
              {report.suggested_next_actions.map((item, idx) => (
                <li
                  key={idx}
                  className="rounded-lg bg-slate-50 dark:bg-slate-800/60 px-3 py-2"
                >
                  {item}
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-3 text-sm text-slate-500">No actions recorded yet.</p>
          )}
          <p className="mt-4 text-xs text-slate-400">
            Generated: {formatLocal(report?.generated_at_utc ?? null, timezone)}
          </p>
        </section>

        <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
          <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
            Recent Live Events (SSE)
          </h3>
          {liveEvents.length === 0 ? (
            <p className="mt-3 text-sm text-slate-500">
              Waiting for task events. Enqueue a plan from Command Centre to watch live updates.
            </p>
          ) : (
            <ul className="mt-3 divide-y divide-slate-100 dark:divide-slate-800 text-sm">
              {liveEvents.slice(0, 6).map((ev) => (
                <li key={ev.id} className="py-2 flex items-start justify-between gap-3">
                  <div>
                    <span className="font-mono text-xs text-indigo-600 dark:text-indigo-400">
                      {ev.event_type}
                    </span>
                    <p className="text-slate-700 dark:text-slate-300">{ev.message || ev.task_id}</p>
                  </div>
                  <span className="shrink-0 text-xs text-slate-400">
                    {formatLocal(ev.created_at, timezone)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}

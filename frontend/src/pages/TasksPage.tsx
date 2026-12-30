import { useEffect, useMemo, useState } from "react";
import { api } from "../api";
import type { LiveTaskEvent, TaskDetail, TaskItem } from "../types";

interface Props {
  timezone: string;
  liveEvents: LiveTaskEvent[];
}

type ViewMode = "table" | "board" | "calendar";

const STATUS_COLUMNS = [
  { key: "PENDING", label: "Queued" },
  { key: "RUNNING", label: "Running" },
  { key: "PAUSED", label: "Paused" },
  { key: "WAITING_FOR_APPROVAL", label: "Waiting Approval" },
  { key: "BLOCKED", label: "Blocked / Failed" },
  { key: "COMPLETED", label: "Completed" },
];

export function TasksPage({ timezone, liveEvents }: Props) {
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [view, setView] = useState<ViewMode>("table");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [selected, setSelected] = useState<TaskDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadTasks = async () => {
    try {
      const data = await api.listTasks(statusFilter || undefined);
      setTasks(data);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load tasks");
    }
  };

  useEffect(() => {
    void loadTasks();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [statusFilter, liveEvents.length]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return tasks;
    return tasks.filter(
      (t) =>
        t.description.toLowerCase().includes(q) ||
        t.assigned_agent.toLowerCase().includes(q) ||
        t.status.toLowerCase().includes(q),
    );
  }, [search, tasks]);

  const openDetail = async (id: string) => {
    try {
      setSelected(await api.getTask(id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load task detail");
    }
  };

  const runAction = async (id: string, action: "pause" | "resume" | "cancel" | "retry") => {
    try {
      await api.taskAction(id, action);
      await loadTasks();
      if (selected?.task.id === id) {
        setSelected(await api.getTask(id));
      }
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : `Failed to ${action} task`);
    }
  };

  const groupedByDate = useMemo(() => {
    const map = new Map<string, TaskItem[]>();
    for (const t of filtered) {
      const day = new Date(t.created_at).toLocaleDateString("en-CA", { timeZone: timezone });
      const arr = map.get(day) ?? [];
      arr.push(t);
      map.set(day, arr);
    }
    return Array.from(map.entries()).sort((a, b) => b[0].localeCompare(a[0]));
  }, [filtered, timezone]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-slate-900 dark:text-white">Tasks</h2>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Search, inspect dependencies/checkpoints, and pause, resume, retry, or cancel tasks.
          </p>
        </div>
        <div className="flex items-center gap-1 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-1">
          {(["table", "board", "calendar"] as ViewMode[]).map((mode) => (
            <button
              key={mode}
              type="button"
              onClick={() => setView(mode)}
              className={`rounded-md px-3 py-1.5 text-xs font-medium capitalize ${
                view === mode
                  ? "bg-indigo-600 text-white"
                  : "text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
              }`}
            >
              {mode}
            </button>
          ))}
        </div>
      </div>

      <div className="flex flex-wrap gap-3">
        <input
          type="search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search description, agent, status…"
          className="flex-1 min-w-[200px] rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm"
        />
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          aria-label="Filter by status"
          className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm"
        >
          <option value="">All statuses</option>
          {[
            "PENDING",
            "RUNNING",
            "PAUSED",
            "RETRYING",
            "WAITING_FOR_APPROVAL",
            "BLOCKED",
            "COMPLETED",
            "FAILED",
            "CANCELLED",
          ].map((st) => (
            <option key={st} value={st}>
              {st}
            </option>
          ))}
        </select>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-300 dark:border-rose-800 bg-rose-50 dark:bg-rose-950/60 p-3 text-sm text-rose-700 dark:text-rose-200">
          {error}
        </div>
      )}

      {filtered.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 p-10 text-center text-sm text-slate-500">
          No tasks found. Enqueue a plan from the Command Centre to create tasks.
        </div>
      ) : view === "table" ? (
        <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 dark:border-slate-800 text-xs text-slate-500">
              <tr>
                <th className="px-4 py-3 font-medium">Description</th>
                <th className="px-4 py-3 font-medium">Agent</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Priority</th>
                <th className="px-4 py-3 font-medium">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {filtered.map((t) => (
                <tr key={t.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                  <td className="px-4 py-3">
                    <button
                      type="button"
                      onClick={() => void openDetail(t.id)}
                      className="text-left font-medium text-indigo-600 dark:text-indigo-400 hover:underline"
                    >
                      {t.description}
                    </button>
                  </td>
                  <td className="px-4 py-3 font-mono text-xs">{t.assigned_agent}</td>
                  <td className="px-4 py-3 font-mono text-xs">{t.status}</td>
                  <td className="px-4 py-3 tabular-nums">{t.priority}</td>
                  <td className="px-4 py-3 space-x-2 text-xs">
                    {t.status !== "PAUSED" &&
                      !["COMPLETED", "CANCELLED", "FAILED"].includes(t.status) && (
                        <button
                          type="button"
                          onClick={() => void runAction(t.id, "pause")}
                          className="text-amber-600 hover:underline"
                        >
                          Pause
                        </button>
                      )}
                    {t.status === "PAUSED" && (
                      <button
                        type="button"
                        onClick={() => void runAction(t.id, "resume")}
                        className="text-emerald-600 hover:underline"
                      >
                        Resume
                      </button>
                    )}
                    {t.status === "FAILED" && (
                      <button
                        type="button"
                        onClick={() => void runAction(t.id, "retry")}
                        className="text-indigo-600 hover:underline"
                      >
                        Retry
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : view === "board" ? (
        <div className="grid md:grid-cols-3 xl:grid-cols-6 gap-3">
          {STATUS_COLUMNS.map((col) => {
            const colTasks = filtered.filter((t) =>
              col.key === "PENDING"
                ? ["PENDING", "ASSIGNED", "RETRYING"].includes(t.status)
                : col.key === "BLOCKED"
                  ? ["BLOCKED", "FAILED"].includes(t.status)
                  : t.status === col.key,
            );
            return (
              <div
                key={col.key}
                className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/60 p-3 space-y-2"
              >
                <h3 className="text-xs font-semibold text-slate-600 dark:text-slate-300 flex justify-between">
                  <span>{col.label}</span>
                  <span className="tabular-nums">{colTasks.length}</span>
                </h3>
                {colTasks.map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => void openDetail(t.id)}
                    className="w-full text-left rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-2.5 text-xs hover:border-indigo-400"
                  >
                    <p className="font-medium text-slate-800 dark:text-slate-100 line-clamp-2">
                      {t.description}
                    </p>
                    <p className="mt-1 font-mono text-[11px] text-slate-400">{t.assigned_agent}</p>
                  </button>
                ))}
              </div>
            );
          })}
        </div>
      ) : (
        <div className="space-y-4">
          {groupedByDate.map(([day, items]) => (
            <div
              key={day}
              className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4"
            >
              <h3 className="text-sm font-semibold font-mono text-slate-700 dark:text-slate-200">
                {day}
              </h3>
              <ul className="mt-2 space-y-1.5 text-sm">
                {items.map((t) => (
                  <li key={t.id} className="flex items-center justify-between gap-2">
                    <button
                      type="button"
                      onClick={() => void openDetail(t.id)}
                      className="text-indigo-600 dark:text-indigo-400 hover:underline text-left"
                    >
                      {t.description}
                    </button>
                    <span className="font-mono text-xs text-slate-400">{t.status}</span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      )}

      {selected && (
        <section className="rounded-xl border border-indigo-300 dark:border-indigo-800 bg-white dark:bg-slate-900 p-5 space-y-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h3 className="text-base font-semibold text-slate-900 dark:text-white">
                {selected.task.description}
              </h3>
              <p className="text-xs font-mono text-slate-500">
                {selected.task.id} · {selected.task.assigned_agent} · {selected.task.status}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setSelected(null)}
              className="text-xs text-slate-500 hover:underline"
            >
              Close
            </button>
          </div>

          <div className="flex flex-wrap gap-2">
            {selected.task.status !== "PAUSED" &&
              !["COMPLETED", "CANCELLED", "FAILED"].includes(selected.task.status) && (
                <button
                  type="button"
                  onClick={() => void runAction(selected.task.id, "pause")}
                  className="rounded-lg border border-amber-400 px-3 py-1.5 text-xs font-medium text-amber-700 dark:text-amber-300"
                >
                  Pause
                </button>
              )}
            {selected.task.status === "PAUSED" && (
              <button
                type="button"
                onClick={() => void runAction(selected.task.id, "resume")}
                className="rounded-lg border border-emerald-400 px-3 py-1.5 text-xs font-medium text-emerald-700 dark:text-emerald-300"
              >
                Resume
              </button>
            )}
            {selected.task.status === "FAILED" && (
              <button
                type="button"
                onClick={() => void runAction(selected.task.id, "retry")}
                className="rounded-lg border border-indigo-400 px-3 py-1.5 text-xs font-medium text-indigo-700 dark:text-indigo-300"
              >
                Retry
              </button>
            )}
            {!["COMPLETED", "CANCELLED"].includes(selected.task.status) && (
              <button
                type="button"
                onClick={() => void runAction(selected.task.id, "cancel")}
                className="rounded-lg border border-rose-400 px-3 py-1.5 text-xs font-medium text-rose-700 dark:text-rose-300"
              >
                Cancel
              </button>
            )}
          </div>

          {selected.depends_on.length > 0 && (
            <p className="text-xs text-slate-600 dark:text-slate-300">
              <strong>Dependencies:</strong>{" "}
              <span className="font-mono">{selected.depends_on.join(", ")}</span>
            </p>
          )}
          {selected.task.evidence && (
            <pre className="rounded-lg bg-slate-50 dark:bg-slate-950 p-3 text-xs overflow-x-auto">
              {JSON.stringify(selected.task.evidence, null, 2)}
            </pre>
          )}
          <div>
            <h4 className="text-xs font-semibold text-slate-500">Event History</h4>
            <ul className="mt-1 space-y-1 text-xs font-mono text-slate-600 dark:text-slate-300">
              {selected.events.map((ev, idx) => (
                <li key={idx}>
                  {ev.event_type} ({ev.actor}) {ev.from_status ?? ""} → {ev.to_status ?? ""}{" "}
                  {ev.message}
                </li>
              ))}
            </ul>
          </div>
        </section>
      )}
    </div>
  );
}

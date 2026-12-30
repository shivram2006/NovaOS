import { useEffect, useState } from "react";
import { api } from "../api";
import type { AuditEntry, LiveTaskEvent } from "../types";

export function LogsPage({
  timezone,
  liveEvents,
}: {
  timezone: string;
  liveEvents: LiveTaskEvent[];
}) {
  const [audit, setAudit] = useState<AuditEntry[]>([]);
  const [category, setCategory] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .listAudit(category || undefined)
      .then((rows) => {
        setAudit(rows);
        setError(null);
      })
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Failed to load audit log");
      });
  }, [category]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-slate-900 dark:text-white">Logs & Audit Trail</h2>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Append-only audit records (secrets redacted) and live SSE event stream.
          </p>
        </div>
        <select
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          aria-label="Filter audit category"
          className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm"
        >
          <option value="">All categories</option>
          {["auth", "approval", "external_action", "brain", "budget", "cache", "chief"].map(
            (cat) => (
              <option key={cat} value={cat}>
                {cat}
              </option>
            ),
          )}
        </select>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-300 dark:border-rose-800 bg-rose-50 dark:bg-rose-950/60 p-3 text-sm text-rose-700 dark:text-rose-200">
          {error}
        </div>
      )}

      <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
            <tr>
              <th className="px-4 py-3">Time</th>
              <th className="px-4 py-3">Category</th>
              <th className="px-4 py-3">Action</th>
              <th className="px-4 py-3">Actor</th>
              <th className="px-4 py-3">Details</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800 font-mono">
            {audit.length === 0 ? (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center text-slate-500 font-sans">
                  No audit records yet.
                </td>
              </tr>
            ) : (
              audit.map((row) => (
                <tr key={row.id}>
                  <td className="px-4 py-2 whitespace-nowrap text-slate-500">
                    {new Date(row.created_at).toLocaleString("en-IN", { timeZone: timezone })}
                  </td>
                  <td className="px-4 py-2">{row.category}</td>
                  <td className="px-4 py-2">{row.action}</td>
                  <td className="px-4 py-2">{row.actor}</td>
                  <td className="px-4 py-2 max-w-md truncate">{JSON.stringify(row.details)}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
        <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
          Live Task Events ({liveEvents.length})
        </h3>
        {liveEvents.length === 0 ? (
          <p className="mt-2 text-sm text-slate-500">No SSE task events received in this session.</p>
        ) : (
          <ul className="mt-2 space-y-1 text-xs font-mono text-slate-600 dark:text-slate-300 max-h-60 overflow-y-auto">
            {liveEvents.map((ev) => (
              <li key={ev.id}>
                #{ev.id} [{ev.event_type}] {ev.task_id.slice(0, 8)} {ev.message}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

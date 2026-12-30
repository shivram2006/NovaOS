import { useEffect, useState } from "react";
import { api } from "../api";
import type { FreelanceTrackerResponse } from "../types";

export function ApplicationsPage() {
  const [tracker, setTracker] = useState<FreelanceTrackerResponse | null>(null);
  const [platforms, setPlatforms] = useState<{ platform: string; mode: string; status: string }[]>(
    [],
  );
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api.freelanceTracker(), api.freelancePlatforms()])
      .then(([t, p]) => {
        setTracker(t);
        setPlatforms(p);
      })
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Failed to load tracker");
      });
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-900 dark:text-white">
          Application Tracker
        </h2>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Real freelance proposals, approval status, replies, and win rate. No live bids sent without approval.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-300 dark:border-rose-800 bg-rose-50 dark:bg-rose-950/60 p-3 text-sm text-rose-700 dark:text-rose-200">
          {error}
        </div>
      )}

      <div className="grid sm:grid-cols-3 gap-3">
        {platforms.map((p) => (
          <div
            key={p.platform}
            className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 text-xs"
          >
            <p className="font-mono font-semibold text-slate-900 dark:text-white">{p.platform}</p>
            <p className="text-slate-500">{p.mode}</p>
            <p className="mt-1 font-mono text-indigo-600 dark:text-indigo-400">{p.status}</p>
          </div>
        ))}
      </div>

      {tracker && (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            {[
              { label: "Total Proposals", value: tracker.stats.total },
              { label: "Submitted", value: tracker.stats.submitted },
              { label: "Replied", value: tracker.stats.replied },
              { label: "Win Rate", value: `${tracker.stats.win_rate_pct.toFixed(1)}%` },
            ].map((stat) => (
              <div
                key={stat.label}
                className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4"
              >
                <p className="text-xs text-slate-500">{stat.label}</p>
                <p className="mt-1 text-2xl font-semibold tabular-nums">{stat.value}</p>
              </div>
            ))}
          </div>

          {tracker.items.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 p-10 text-center text-sm text-slate-500">
              No tracked freelance proposals yet.
            </div>
          ) : (
            <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-200 dark:border-slate-800 text-xs text-slate-500">
                  <tr>
                    <th className="px-4 py-3">Title</th>
                    <th className="px-4 py-3">Platform</th>
                    <th className="px-4 py-3">Suggested Bid</th>
                    <th className="px-4 py-3">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {tracker.items.map((item) => (
                    <tr key={item.id}>
                      <td className="px-4 py-3 font-medium">{item.title}</td>
                      <td className="px-4 py-3 font-mono text-xs">{item.platform}</td>
                      <td className="px-4 py-3 tabular-nums">
                        ${String(item.details.suggested_bid_usd ?? 0)}
                      </td>
                      <td className="px-4 py-3 font-mono text-xs">{item.status}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </div>
  );
}

import { useEffect, useState } from "react";
import { api } from "../api";
import type { BrainsOverview } from "../types";

export function BrainsPage() {
  const [data, setData] = useState<BrainsOverview | null>(null);
  const [testResults, setTestResults] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      setData(await api.brainsOverview());
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load brains");
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const handleToggle = async (id: string, enabled: boolean) => {
    try {
      await api.toggleProvider(id, enabled);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Toggle failed");
    }
  };

  const handleTest = async (id: string) => {
    try {
      const res = await api.testProvider(id);
      setTestResults((prev) => ({
        ...prev,
        [id]: `${res.ok ? "OK" : "FAIL"}: ${res.detail}`,
      }));
    } catch (err) {
      setTestResults((prev) => ({
        ...prev,
        [id]: err instanceof Error ? err.message : "Test failed",
      }));
    }
  };

  const handleClearCache = async () => {
    try {
      const res = await api.invalidateCache();
      setTestResults((prev) => ({ ...prev, _cache: `Cleared ${res.cleared} cached entry(s).` }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Cache clear failed");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-slate-900 dark:text-white">
            Brains & API Settings
          </h2>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Keys are masked (last 4 characters only). Unknown costs/context display as unknown.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void handleClearCache()}
          className="rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-2 text-xs font-medium hover:bg-slate-50 dark:hover:bg-slate-800"
        >
          Invalidate Response Cache
        </button>
      </div>

      {testResults._cache && (
        <p className="text-xs text-emerald-600 dark:text-emerald-400">{testResults._cache}</p>
      )}
      {error && (
        <div className="rounded-lg border border-rose-300 dark:border-rose-800 bg-rose-50 dark:bg-rose-950/60 p-3 text-sm text-rose-700 dark:text-rose-200">
          {error}
        </div>
      )}

      {data && (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
              <p className="text-xs text-slate-500">Total LLM Calls</p>
              <p className="text-2xl font-semibold tabular-nums">{data.cache_stats.total_calls}</p>
            </div>
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
              <p className="text-xs text-slate-500">Cache Hits</p>
              <p className="text-2xl font-semibold tabular-nums">{data.cache_stats.cache_hits}</p>
            </div>
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
              <p className="text-xs text-slate-500">Hit Rate</p>
              <p className="text-2xl font-semibold tabular-nums">
                {data.cache_stats.hit_rate_pct.toFixed(1)}%
              </p>
            </div>
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
              <p className="text-xs text-slate-500">Tokens Saved</p>
              <p className="text-2xl font-semibold tabular-nums">{data.cache_stats.tokens_saved}</p>
            </div>
          </div>

          <div className="space-y-3">
            {data.providers.map((p) => (
              <div
                key={p.id}
                className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 flex flex-wrap items-start justify-between gap-4"
              >
                <div className="space-y-1 text-sm">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="font-semibold text-slate-900 dark:text-white">{p.name}</h3>
                    <span className="rounded-full bg-slate-100 dark:bg-slate-800 px-2 py-0.5 text-[11px] font-mono">
                      {p.status}
                    </span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[11px] ${
                        p.allows_personal_data
                          ? "bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300"
                          : "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300"
                      }`}
                    >
                      {p.allows_personal_data ? "PERSONAL OK" : "No PERSONAL (unless redacted)"}
                    </span>
                  </div>
                  <p className="text-xs font-mono text-slate-500">
                    key: {p.masked_key || "none"} · policy: {p.data_use_policy} · checked:{" "}
                    {p.checked_date ?? "unknown"}
                  </p>
                  <p className="text-xs text-slate-500">
                    Usage: {p.usage.calls} calls · {p.usage.tokens} tokens · $
                    {p.usage.cost_usd.toFixed(4)}
                  </p>
                  {p.last_error && (
                    <p className="text-xs text-rose-600 dark:text-rose-400">
                      Last error: {p.last_error}
                    </p>
                  )}
                  {testResults[p.id] && (
                    <p className="text-xs font-mono text-indigo-600 dark:text-indigo-400">
                      {testResults[p.id]}
                    </p>
                  )}
                </div>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => void handleTest(p.id)}
                    className="rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs"
                  >
                    Test
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleToggle(p.id, !p.enabled)}
                    className={`rounded-lg px-3 py-1.5 text-xs font-medium ${
                      p.enabled
                        ? "bg-emerald-600 text-white"
                        : "bg-slate-200 dark:bg-slate-800 text-slate-700 dark:text-slate-300"
                    }`}
                  >
                    {p.enabled ? "Enabled" : "Disabled"}
                  </button>
                </div>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}

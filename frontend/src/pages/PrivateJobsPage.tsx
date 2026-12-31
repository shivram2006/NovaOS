import { useEffect, useState } from "react";
import { api } from "../api";

export function PrivateJobsPage() {
  const [tracker, setTracker] = useState<Record<string, unknown>[]>([]);
  const [rawJson, setRawJson] = useState("");
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const loadTracker = () => {
    api
      .privateJobsTracker()
      .then(setTracker)
      .catch(() => {});
  };

  useEffect(loadTracker, []);

  const handleAnalyze = async () => {
    setError(null);
    setBusy(true);
    try {
      const listings = JSON.parse(rawJson) as unknown[];
      const res = await api.analyzePrivateJobs({ listings });
      setResult(res as unknown as Record<string, unknown>);
      loadTracker();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid JSON listings");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-semibold">Private &amp; Remote Jobs</h2>
        <p className="text-sm text-slate-500 mt-1">
          Analyze allowed-source listings (alert emails, pasted JSON/links — no LinkedIn scraping).
          Deduplicates, flags scams, and tracks applications.
        </p>
      </div>

      <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-3">
        <label className="block text-sm font-medium">Paste Job Listings JSON Array</label>
        <textarea
          rows={6}
          value={rawJson}
          onChange={(e) => setRawJson(e.target.value)}
          placeholder='[{"id":"j1","source":"wellfound","title":"Python Developer","company":"Acme","url":"https://example.com","description":"Remote FastAPI role","min_salary_lpa":12,"experience_years":1,"skills":["Python","FastAPI"]}]'
          className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 p-2.5 text-xs font-mono"
        />
        <button
          type="button"
          disabled={busy || !rawJson.trim()}
          onClick={() => void handleAnalyze()}
          className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
        >
          {busy ? "Analyzing…" : "Filter, Deduplicate & Rank"}
        </button>
        {error && <p className="text-xs text-red-500">{error}</p>}
        {result && (
          <pre className="max-h-72 overflow-auto rounded-lg bg-slate-950 p-3 text-xs text-cyan-200">
            {JSON.stringify(result, null, 2)}
          </pre>
        )}
      </section>

      <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
        <h3 className="text-sm font-semibold mb-3">Application Tracker ({tracker.length})</h3>
        {tracker.length === 0 ? (
          <p className="text-xs text-slate-500">No private job applications tracked yet.</p>
        ) : (
          <div className="space-y-2 text-xs">
            {tracker.map((item, idx) => (
              <div
                key={String(item.id ?? idx)}
                className="flex items-center justify-between rounded-lg border border-slate-200 dark:border-slate-800 p-2.5"
              >
                <div>
                  <span className="font-semibold">{String(item.title ?? "")}</span>
                  <span className="text-slate-500 ml-2">{String(item.company_or_client ?? "")}</span>
                </div>
                <span className="font-mono text-indigo-500">{String(item.status ?? "")}</span>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

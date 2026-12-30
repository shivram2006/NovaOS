import { useEffect, useState } from "react";
import { api } from "../api";
import type { ContentCalendarItem } from "../types";

export function ContentCalendarPage() {
  const [items, setItems] = useState<ContentCalendarItem[]>([]);
  const [platforms, setPlatforms] = useState<{ platform: string; mode: string; status: string }[]>(
    [],
  );
  const [brand, setBrand] = useState("CodeSarthi");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      const [c, p] = await Promise.all([api.socialCalendar(), api.socialPlatforms()]);
      setItems(c);
      setPlatforms(p);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load content calendar");
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const handleGenerate = async () => {
    setError(null);
    setMessage(null);
    try {
      const res = await api.socialGenerate(brand);
      setMessage(
        `Generated ${res.calendar_days}-day calendar for ${brand} with ${res.approval_ids.length} rendered post(s) queued for approval.`,
      );
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Generation failed");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-slate-900 dark:text-white">
            Content Calendar
          </h2>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Code-rendered HTML posts & carousels. Buffer drafts require approval first.
          </p>
        </div>
        <div className="flex gap-2">
          <select
            value={brand}
            onChange={(e) => setBrand(e.target.value)}
            aria-label="Select brand"
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-xs"
          >
            <option value="CodeSarthi">CodeSarthi</option>
            <option value="CodingNovas">CodingNovas</option>
          </select>
          <button
            type="button"
            onClick={() => void handleGenerate()}
            className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-500"
          >
            Generate 7-Day Plan
          </button>
        </div>
      </div>

      <div className="grid sm:grid-cols-2 gap-3">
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

      {message && <p className="text-sm text-emerald-600 dark:text-emerald-400">{message}</p>}
      {error && (
        <div className="rounded-lg border border-rose-300 dark:border-rose-800 bg-rose-50 dark:bg-rose-950/60 p-3 text-sm text-rose-700 dark:text-rose-200">
          {error}
        </div>
      )}

      {items.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 p-10 text-center text-sm text-slate-500">
          No content items yet. Generate a 7-day plan above.
        </div>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 dark:border-slate-800 text-xs text-slate-500">
              <tr>
                <th className="px-4 py-3">Brand</th>
                <th className="px-4 py-3">Topic</th>
                <th className="px-4 py-3">Format</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Buffer Receipt</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {items.map((item) => (
                <tr key={item.id}>
                  <td className="px-4 py-3 font-mono text-xs">{item.brand}</td>
                  <td className="px-4 py-3 font-medium">{item.title}</td>
                  <td className="px-4 py-3 font-mono text-xs">{item.format}</td>
                  <td className="px-4 py-3 font-mono text-xs">{item.status}</td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-500">
                    {item.external_post_id ?? "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

import { useEffect, useState } from "react";
import { api } from "../api";
import type { ResearchArtifactItem } from "../types";

export function ResearchLibraryPage() {
  const [items, setItems] = useState<ResearchArtifactItem[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .researchLibrary()
      .then((rows) => setItems(rows))
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Failed to load research library");
      });
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-900 dark:text-white">
          Research Library
        </h2>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Verified multi-source research reports exported as PDF, DOCX, XLSX, and CSV.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-300 dark:border-rose-800 bg-rose-50 dark:bg-rose-950/60 p-3 text-sm text-rose-700 dark:text-rose-200">
          {error}
        </div>
      )}

      {items.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 p-10 text-center text-sm text-slate-500">
          No research artifacts saved yet.
        </div>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 dark:border-slate-800 text-xs text-slate-500">
              <tr>
                <th className="px-4 py-3">Report</th>
                <th className="px-4 py-3">Format</th>
                <th className="px-4 py-3">Sources</th>
                <th className="px-4 py-3">Confidence</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {items.map((item) => (
                <tr key={item.id}>
                  <td className="px-4 py-3 font-medium">{item.name}</td>
                  <td className="px-4 py-3 font-mono text-xs">{item.kind}</td>
                  <td className="px-4 py-3 tabular-nums">
                    {String(item.metadata.source_count ?? 0)}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs">
                    {String(item.metadata.confidence ?? "unknown")}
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

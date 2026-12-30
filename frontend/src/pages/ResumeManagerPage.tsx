import { useEffect, useState } from "react";
import { api } from "../api";
import type { ResearchArtifactItem } from "../types";

export function ResumeManagerPage() {
  const [items, setItems] = useState<ResearchArtifactItem[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .resumeArtifacts()
      .then((rows) => setItems(rows))
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Failed to load resumes");
      });
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-900 dark:text-white">Resume Manager</h2>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          ATS-readable DOCX/PDF resumes & cover letters validated against your master profile.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-300 dark:border-rose-800 bg-rose-50 dark:bg-rose-950/60 p-3 text-sm text-rose-700 dark:text-rose-200">
          {error}
        </div>
      )}

      {items.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 p-10 text-center text-sm text-slate-500">
          No tailored resume artifacts generated yet.
        </div>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 dark:border-slate-800 text-xs text-slate-500">
              <tr>
                <th className="px-4 py-3">Document</th>
                <th className="px-4 py-3">Format</th>
                <th className="px-4 py-3">Matched Skills</th>
                <th className="px-4 py-3">Honest Gaps</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {items.map((item) => (
                <tr key={item.id}>
                  <td className="px-4 py-3 font-medium">{item.name}</td>
                  <td className="px-4 py-3 font-mono text-xs">{item.kind}</td>
                  <td className="px-4 py-3 text-xs">
                    {((item.metadata.matched_skills as string[] | undefined) ?? []).join(", ") || "—"}
                  </td>
                  <td className="px-4 py-3 text-xs text-amber-700 dark:text-amber-300">
                    {((item.metadata.missing_skills as string[] | undefined) ?? []).join(", ") || "None"}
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

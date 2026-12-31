import { useEffect, useState } from "react";
import { api } from "../api";

export function GovtJobsPage() {
  const [boards, setBoards] = useState<Record<string, unknown>[]>([]);
  const [dob, setDob] = useState("2001-05-15");
  const [category, setCategory] = useState("UR");
  const [quals, setQuals] = useState("B.Tech CS");
  const [noticesJson, setNoticesJson] = useState("");
  const [evalRes, setEvalRes] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .govtBoards()
      .then(setBoards)
      .catch(() => {});
  }, []);

  const handleEvaluate = async () => {
    setError(null);
    try {
      const notices = JSON.parse(noticesJson) as unknown[];
      const res = await api.evaluateGovtJobs({
        notices,
        candidate: {
          dob: dob || null,
          category,
          qualifications: quals
            .split(",")
            .map((q) => q.trim())
            .filter(Boolean),
        },
      });
      setEvalRes(res as unknown as Record<string, unknown>);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid notice JSON");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-semibold">Government Job Intelligence</h2>
        <p className="text-sm text-slate-500 mt-1">
          Official boards config with hash-diff notice tracking, code-based age/category eligibility
          calculation, and 7/3/1-day deadline reminders.
        </p>
      </div>

      <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
        <h3 className="text-sm font-semibold mb-3">Monitored Official Boards ({boards.length})</h3>
        {boards.length === 0 ? (
          <p className="text-xs text-slate-500">No boards loaded.</p>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 text-xs">
            {boards.map((b, i) => (
              <div
                key={String(b.code ?? i)}
                className="rounded-lg border border-slate-200 dark:border-slate-800 p-2.5"
              >
                <div className="font-bold text-amber-600 dark:text-amber-400">
                  {String(b.code ?? "")}
                </div>
                <div className="text-slate-600 dark:text-slate-300 truncate">
                  {String(b.name ?? "")}
                </div>
                {Boolean(b.official_url) && (
                  <a
                    href={String(b.official_url)}
                    target="_blank"
                    rel="noreferrer"
                    className="text-[11px] text-indigo-500 underline"
                  >
                    Official portal
                  </a>
                )}
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-3">
        <h3 className="text-sm font-semibold">Code-Based Eligibility Evaluator</h3>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 text-xs">
          <label className="flex flex-col gap-1">
            Date of Birth
            <input
              type="date"
              value={dob}
              onChange={(e) => setDob(e.target.value)}
              className="rounded border border-slate-300 dark:border-slate-700 bg-transparent px-2 py-1.5"
            />
          </label>
          <label className="flex flex-col gap-1">
            Category
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-2 py-1.5"
            >
              <option value="UR">UR</option>
              <option value="OBC">OBC</option>
              <option value="SC">SC</option>
              <option value="ST">ST</option>
              <option value="EWS">EWS</option>
            </select>
          </label>
          <label className="flex flex-col gap-1">
            Qualifications (comma-separated)
            <input
              type="text"
              value={quals}
              onChange={(e) => setQuals(e.target.value)}
              className="rounded border border-slate-300 dark:border-slate-700 bg-transparent px-2 py-1.5"
            />
          </label>
        </div>
        <textarea
          rows={5}
          value={noticesJson}
          onChange={(e) => setNoticesJson(e.target.value)}
          placeholder='Paste official GovtNotice JSON array to compute ELIGIBLE / NOT_ELIGIBLE / NEEDS_CHECK…'
          className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 p-2.5 text-xs font-mono"
        />
        <button
          type="button"
          disabled={!noticesJson.trim()}
          onClick={() => void handleEvaluate()}
          className="rounded-lg bg-amber-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
        >
          Check Eligibility &amp; Deadlines
        </button>
        {error && <p className="text-xs text-red-500">{error}</p>}
        {evalRes && (
          <pre className="max-h-72 overflow-auto rounded-lg bg-slate-950 p-3 text-xs text-amber-200">
            {JSON.stringify(evalRes, null, 2)}
          </pre>
        )}
      </section>
    </div>
  );
}

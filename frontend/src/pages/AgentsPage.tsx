import { useEffect, useState } from "react";
import { api } from "../api";
import type { AgentManifest, RecipeSummary } from "../types";

export function AgentsPage() {
  const [agents, setAgents] = useState<AgentManifest[]>([]);
  const [recipes, setRecipes] = useState<RecipeSummary[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api.listAgents(), api.listRecipes()])
      .then(([a, r]) => {
        setAgents(a);
        setRecipes(r);
      })
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Failed to load agents");
      });
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-900 dark:text-white">Agents & Recipes</h2>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Discovered plug-in manifests. Specialist agents arrive in Phases 6–13.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-300 dark:border-rose-800 bg-rose-50 dark:bg-rose-950/60 p-3 text-sm text-rose-700 dark:text-rose-200">
          {error}
        </div>
      )}

      <div className="grid md:grid-cols-2 gap-4">
        {agents.map((a) => (
          <div
            key={a.name}
            className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-2"
          >
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-sm font-semibold font-mono text-slate-900 dark:text-white">
                {a.name} <span className="text-xs font-normal text-slate-400">v{a.version}</span>
              </h3>
              {a.test_only && (
                <span className="rounded-full bg-amber-100 dark:bg-amber-950 px-2 py-0.5 text-[11px] font-medium text-amber-800 dark:text-amber-300">
                  Test-Only Harness
                </span>
              )}
            </div>
            <p className="text-sm text-slate-600 dark:text-slate-300">{a.purpose}</p>
            <p className="text-xs text-slate-500 font-mono">
              Permissions: {a.permissions.join(", ") || "none"} · Data: {a.data_classes.join(", ")}
            </p>
          </div>
        ))}
      </div>

      <section className="space-y-3">
        <h3 className="text-base font-semibold text-slate-900 dark:text-white">
          Loaded YAML Recipes ({recipes.length})
        </h3>
        <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-3">
          {recipes.map((r) => (
            <div
              key={r.id}
              className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 text-sm"
            >
              <p className="font-mono text-xs font-semibold text-indigo-600 dark:text-indigo-400">
                {r.id} (v{r.version})
              </p>
              <p className="mt-1 text-slate-700 dark:text-slate-300">{r.description}</p>
              <p className="mt-2 text-xs text-slate-400 font-mono">
                {r.task_count} task(s) · {r.agents.join(", ")}
              </p>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}

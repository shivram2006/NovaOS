import { useEffect, useState } from "react";

interface SystemStatus {
  app: string;
  version: string;
  profile: "local" | "production";
  phase: number;
  timezone: string;
  paid_limit_usd: number;
  status: string;
  timestamp_utc: string;
}

type FetchState =
  | { kind: "loading" }
  | { kind: "ok"; data: SystemStatus }
  | { kind: "error"; message: string };

export default function App() {
  const [state, setState] = useState<FetchState>({ kind: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    fetch("/api/status", { signal: controller.signal })
      .then(async (res) => {
        if (!res.ok) {
          throw new Error(`HTTP ${res.status}`);
        }
        return (await res.json()) as SystemStatus;
      })
      .then((data) => setState({ kind: "ok", data }))
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        const message = err instanceof Error ? err.message : "Unknown error";
        setState({ kind: "error", message });
      });
    return () => controller.abort();
  }, []);

  return (
    <main className="min-h-screen flex items-center justify-center p-6">
      <div className="w-full max-w-xl rounded-xl border border-slate-800 bg-slate-900 p-8 shadow-sm">
        <div className="flex items-center justify-between border-b border-slate-800 pb-4">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-white">
              NOVAOS
            </h1>
            <p className="text-sm text-slate-400">
              Phase 0 scaffold — local-first runtime shell
            </p>
          </div>
          <span
            className={`rounded-full px-3 py-1 text-xs font-medium ${
              state.kind === "ok"
                ? "bg-emerald-950 text-emerald-300 border border-emerald-800"
                : state.kind === "error"
                  ? "bg-rose-950 text-rose-300 border border-rose-800"
                  : "bg-slate-800 text-slate-300 border border-slate-700"
            }`}
          >
            {state.kind === "ok"
              ? "Backend Connected"
              : state.kind === "error"
                ? "Backend Unreachable"
                : "Connecting…"}
          </span>
        </div>

        <section className="mt-6 space-y-3 text-sm">
          {state.kind === "loading" && (
            <p className="text-slate-400">
              Checking backend status at <code className="text-slate-200">/api/status</code>…
            </p>
          )}

          {state.kind === "error" && (
            <div className="rounded-lg border border-rose-900 bg-rose-950/50 p-4 text-rose-200">
              <p className="font-medium">Unable to reach backend API</p>
              <p className="mt-1 text-rose-300">{state.message}</p>
            </div>
          )}

          {state.kind === "ok" && (
            <dl className="grid grid-cols-2 gap-x-4 gap-y-3">
              <dt className="text-slate-400">Version</dt>
              <dd className="font-mono text-slate-100">{state.data.version}</dd>

              <dt className="text-slate-400">Profile</dt>
              <dd className="font-mono text-slate-100">{state.data.profile}</dd>

              <dt className="text-slate-400">Build Phase</dt>
              <dd className="font-mono text-slate-100">{state.data.phase}</dd>

              <dt className="text-slate-400">Timezone</dt>
              <dd className="font-mono text-slate-100">{state.data.timezone}</dd>

              <dt className="text-slate-400">Paid Spend Limit</dt>
              <dd className="font-mono text-slate-100">
                ${state.data.paid_limit_usd.toFixed(2)} / day
              </dd>

              <dt className="text-slate-400">State</dt>
              <dd className="font-mono text-slate-100">{state.data.status}</dd>

              <dt className="text-slate-400">Server Time (UTC)</dt>
              <dd className="font-mono text-xs text-slate-300">
                {state.data.timestamp_utc}
              </dd>
            </dl>
          )}
        </section>

        <footer className="mt-6 border-t border-slate-800 pt-4 text-xs text-slate-500">
          No agents, database, or external APIs are active in Phase 0. Core engine arrives in Phase 1.
        </footer>
      </div>
    </main>
  );
}

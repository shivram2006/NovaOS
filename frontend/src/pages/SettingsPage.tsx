import type { Principal, SystemStatus } from "../types";

interface Props {
  dark: boolean;
  onToggleTheme: () => void;
  status: SystemStatus | null;
  principal: Principal;
  onLogout: () => void;
}

export function SettingsPage({ dark, onToggleTheme, status, principal, onLogout }: Props) {
  return (
    <div className="space-y-6 max-w-2xl">
      <div>
        <h2 className="text-xl font-semibold text-slate-900 dark:text-white">Settings</h2>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Appearance, active operator session, and runtime environment summary.
        </p>
      </div>

      <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 flex items-center justify-between">
        <div>
          <h3 className="text-sm font-semibold text-slate-900 dark:text-white">Theme</h3>
          <p className="text-xs text-slate-500">Current: {dark ? "Dark mode" : "Light mode"}</p>
        </div>
        <button
          type="button"
          onClick={onToggleTheme}
          className="rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-2 text-xs font-medium"
        >
          Switch to {dark ? "Light" : "Dark"}
        </button>
      </section>

      <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-2 text-sm">
        <h3 className="font-semibold text-slate-900 dark:text-white">Runtime</h3>
        <dl className="grid grid-cols-2 gap-y-2 text-xs">
          <dt className="text-slate-500">Version</dt>
          <dd className="font-mono">{status?.version ?? "—"}</dd>
          <dt className="text-slate-500">Profile</dt>
          <dd className="font-mono">{status?.profile ?? "—"}</dd>
          <dt className="text-slate-500">Phase</dt>
          <dd className="font-mono">{status?.phase ?? "—"}</dd>
          <dt className="text-slate-500">Timezone</dt>
          <dd className="font-mono">{status?.timezone ?? "—"}</dd>
          <dt className="text-slate-500">Cache Backend</dt>
          <dd className="font-mono">{status?.cache_backend ?? "—"}</dd>
          <dt className="text-slate-500">Paid Spend Limit</dt>
          <dd className="font-mono">${(status?.paid_limit_usd ?? 0).toFixed(2)} / day</dd>
        </dl>
      </section>

      <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 flex items-center justify-between">
        <div>
          <h3 className="text-sm font-semibold text-slate-900 dark:text-white">Operator Session</h3>
          <p className="text-xs text-slate-500 font-mono">
            {principal.username} ({principal.role})
          </p>
        </div>
        <button
          type="button"
          onClick={onLogout}
          className="rounded-lg border border-rose-400 px-3 py-2 text-xs font-medium text-rose-700 dark:text-rose-300"
        >
          Sign Out
        </button>
      </section>
    </div>
  );
}

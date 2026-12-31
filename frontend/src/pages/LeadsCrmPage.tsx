import { useEffect, useState } from "react";
import { api } from "../api";

export function LeadsCrmPage() {
  const [leads, setLeads] = useState<Record<string, unknown>[]>([]);
  const [suppressed, setSuppressed] = useState<Record<string, unknown>[]>([]);
  const [waStatus, setWaStatus] = useState<string>("Checking…");
  const [csvText, setCsvText] = useState("");
  const [supValue, setSupValue] = useState("");
  const [supChannel, setSupChannel] = useState<"email" | "whatsapp">("email");
  const [msg, setMsg] = useState<string | null>(null);

  const refresh = () => {
    api.listLeads().then(setLeads).catch(() => {});
    api.listSuppression().then(setSuppressed).catch(() => {});
    api
      .whatsappStatus()
      .then((s) => setWaStatus(s.status))
      .catch(() => setWaStatus("UNAVAILABLE"));
  };

  useEffect(refresh, []);

  const handleImportCsv = async () => {
    setMsg(null);
    try {
      const res = await api.importLeads({ csv_text: csvText, channel: "email", daily_limit: 10 });
      setMsg(
        `Imported & drafted ${res.drafts.length} compliant lead(s) (skipped ${res.skipped.length}).`,
      );
      setCsvText("");
      refresh();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "CSV import failed");
    }
  };

  const handleSuppress = async () => {
    if (!supValue.trim()) return;
    await api.addSuppression({ channel: supChannel, value: supValue.trim(), reason: "opt_out" });
    setSupValue("");
    refresh();
  };

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between">
        <div>
          <h2 className="text-2xl font-semibold">Lead Generation &amp; CRM</h2>
          <p className="text-sm text-slate-500 mt-1">
            CSV import, phone normalization, deduplication, max 10 reviewed first contacts/day,
            mandatory opt-out, and suppression enforcement.
          </p>
        </div>
        <span className="rounded-full border border-slate-300 dark:border-slate-700 px-3 py-1 text-xs font-mono">
          WhatsApp: {waStatus}
        </span>
      </div>

      <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-3">
        <label className="block text-sm font-medium">Import CSV Leads</label>
        <textarea
          rows={5}
          value={csvText}
          onChange={(e) => setCsvText(e.target.value)}
          placeholder="business_name,phone,email,category,source,public_info"
          className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 p-2.5 text-xs font-mono"
        />
        <button
          type="button"
          disabled={!csvText.trim()}
          onClick={() => void handleImportCsv()}
          className="rounded-lg bg-orange-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
        >
          Clean, Score &amp; Draft (Max 10/day)
        </button>
        {msg && <p className="text-xs text-emerald-500">{msg}</p>}
      </section>

      <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
        <h3 className="text-sm font-semibold mb-3">CRM Contacts ({leads.length})</h3>
        {leads.length === 0 ? (
          <p className="text-xs text-slate-500">No leads stored yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="text-left text-slate-500 border-b border-slate-200 dark:border-slate-800">
                <tr>
                  <th className="py-2 pr-3">Business</th>
                  <th className="py-2 pr-3">Category</th>
                  <th className="py-2 pr-3">Contact</th>
                  <th className="py-2 pr-3">Opt-in / Status</th>
                </tr>
              </thead>
              <tbody>
                {leads.map((l, idx) => (
                  <tr key={String(l.id ?? idx)} className="border-b border-slate-100 dark:border-slate-800/60">
                    <td className="py-2 pr-3 font-medium">{String(l.company ?? l.name ?? "")}</td>
                    <td className="py-2 pr-3">{String(l.category ?? "")}</td>
                    <td className="py-2 pr-3 font-mono">{String(l.email ?? l.phone ?? "")}</td>
                    <td className="py-2 pr-3">
                      {l.suppressed ? (
                        <span className="text-red-500 font-semibold">SUPPRESSED</span>
                      ) : l.whatsapp_opt_in ? (
                        <span className="text-emerald-500">WA Opt-In</span>
                      ) : (
                        <span className="text-slate-400">Active</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-3">
        <h3 className="text-sm font-semibold">Suppression List ({suppressed.length})</h3>
        <div className="flex gap-2">
          <select
            value={supChannel}
            onChange={(e) => setSupChannel(e.target.value as "email" | "whatsapp")}
            className="rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-2 py-1.5 text-xs"
          >
            <option value="email">email</option>
            <option value="whatsapp">whatsapp</option>
          </select>
          <input
            type="text"
            value={supValue}
            onChange={(e) => setSupValue(e.target.value)}
            placeholder="Email or phone to suppress…"
            className="flex-1 rounded border border-slate-300 dark:border-slate-700 bg-transparent px-2.5 py-1.5 text-xs"
          />
          <button
            type="button"
            onClick={() => void handleSuppress()}
            className="rounded bg-red-600 px-3 py-1.5 text-xs font-medium text-white"
          >
            Suppress
          </button>
        </div>
      </section>
    </div>
  );
}

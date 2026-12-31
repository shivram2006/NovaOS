import { useEffect, useState } from "react";
import { api } from "../api";

export function EmailCentrePage() {
  const [providers, setProviders] = useState<
    { provider: string; configured: boolean; status: string; default_scopes: string[] }[]
  >([]);
  const [rawMail, setRawMail] = useState("");
  const [triaged, setTriaged] = useState<Record<string, unknown> | null>(null);
  const [to, setTo] = useState("");
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [msg, setMsg] = useState<string | null>(null);

  useEffect(() => {
    api
      .emailStatus()
      .then(setProviders)
      .catch(() => {});
  }, []);

  const handleTriage = async () => {
    setMsg(null);
    try {
      const messages = JSON.parse(rawMail) as unknown[];
      const res = await api.triageEmails({ messages });
      setTriaged(res);
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Invalid email JSON array");
    }
  };

  const handleRequestApproval = async () => {
    setMsg(null);
    try {
      const res = await api.requestEmailApproval({ to, subject, body, provider: "gmail" });
      setMsg(`Queued for click-only approval (approval_id=${res.approval_id}).`);
      setTo("");
      setSubject("");
      setBody("");
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Request failed");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-semibold">Email Centre</h2>
        <p className="text-sm text-slate-500 mt-1">
          Gmail-first &amp; Outlook adapters with untrusted-mail prompt-injection defense (G2),
          opt-out auto-suppression, and approval-gated sends.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {providers.map((p) => (
          <div
            key={p.provider}
            className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 text-xs"
          >
            <div className="flex items-center justify-between">
              <span className="text-sm font-semibold capitalize">{p.provider}</span>
              <span className="font-mono text-amber-500">{p.status}</span>
            </div>
            <p className="text-slate-500 mt-1">
              Default scopes: {p.default_scopes.join(", ")}
            </p>
          </div>
        ))}
      </div>

      <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-3">
        <h3 className="text-sm font-semibold">Safe Triage (Untrusted Mail JSON)</h3>
        <textarea
          rows={5}
          value={rawMail}
          onChange={(e) => setRawMail(e.target.value)}
          placeholder='[{"message_id":"m1","thread_id":"t1","sender":"a@example.com","recipient":"me@local","subject":"Hello","body":"Inquiry about website"}]'
          className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 p-2.5 text-xs font-mono"
        />
        <button
          type="button"
          disabled={!rawMail.trim()}
          onClick={() => void handleTriage()}
          className="rounded-lg bg-violet-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
        >
          Classify &amp; Draft Safely
        </button>
        {triaged && (
          <pre className="max-h-72 overflow-auto rounded-lg bg-slate-950 p-3 text-xs text-violet-200">
            {JSON.stringify(triaged, null, 2)}
          </pre>
        )}
      </section>

      <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-2.5">
        <h3 className="text-sm font-semibold">Draft Outbound Email (Requires Approval)</h3>
        <input
          type="email"
          value={to}
          onChange={(e) => setTo(e.target.value)}
          placeholder="Recipient email"
          className="w-full rounded border border-slate-300 dark:border-slate-700 bg-transparent px-2.5 py-1.5 text-xs"
        />
        <input
          type="text"
          value={subject}
          onChange={(e) => setSubject(e.target.value)}
          placeholder="Subject"
          className="w-full rounded border border-slate-300 dark:border-slate-700 bg-transparent px-2.5 py-1.5 text-xs"
        />
        <textarea
          rows={3}
          value={body}
          onChange={(e) => setBody(e.target.value)}
          placeholder="Email body…"
          className="w-full rounded border border-slate-300 dark:border-slate-700 bg-transparent px-2.5 py-1.5 text-xs"
        />
        <button
          type="button"
          disabled={!to.trim() || !subject.trim() || !body.trim()}
          onClick={() => void handleRequestApproval()}
          className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
        >
          Queue for Approval
        </button>
        {msg && <p className="text-xs text-emerald-500">{msg}</p>}
      </section>
    </div>
  );
}

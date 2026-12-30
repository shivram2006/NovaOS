import { useEffect, useState } from "react";
import { api } from "../api";
import type { ApprovalItem } from "../types";

export function ApprovalsPage({ timezone }: { timezone: string }) {
  const [items, setItems] = useState<ApprovalItem[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draftJson, setDraftJson] = useState("");
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      setItems(await api.listApprovals());
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load approvals");
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const toggleSelect = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id],
    );
  };

  const handleSaveEdit = async (id: string) => {
    try {
      const parsed = JSON.parse(draftJson) as Record<string, unknown>;
      await api.editApproval(id, parsed);
      setEditingId(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid JSON payload");
    }
  };

  const handleDecision = async (id: string, kind: "approve" | "reject") => {
    try {
      if (kind === "approve") await api.approveItem(id);
      else await api.rejectItem(id);
      setSelectedIds((prev) => prev.filter((x) => x !== id));
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : `Failed to ${kind}`);
    }
  };

  const handleBatch = async () => {
    if (selectedIds.length === 0) return;
    try {
      await api.batchApprove(selectedIds);
      setSelectedIds([]);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Batch approve failed");
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-slate-900 dark:text-white">Approvals</h2>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Hash-bound approvals. Editing any payload resets status to PENDING.
          </p>
        </div>
        {selectedIds.length > 0 && (
          <button
            type="button"
            onClick={() => void handleBatch()}
            className="rounded-lg bg-emerald-600 px-3 py-2 text-xs font-medium text-white hover:bg-emerald-500"
          >
            Approve Selected ({selectedIds.length})
          </button>
        )}
      </div>

      {error && (
        <div className="rounded-lg border border-rose-300 dark:border-rose-800 bg-rose-50 dark:bg-rose-950/60 p-3 text-sm text-rose-700 dark:text-rose-200">
          {error}
        </div>
      )}

      {items.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 p-10 text-center text-sm text-slate-500">
          No approval requests waiting. External actions always pause here before sending.
        </div>
      ) : (
        <div className="space-y-4">
          {items.map((a) => (
            <article
              key={a.id}
              className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3"
            >
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="flex items-start gap-3">
                  {a.status === "PENDING" && (
                    <input
                      type="checkbox"
                      aria-label={`Select approval ${a.id}`}
                      checked={selectedIds.includes(a.id)}
                      onChange={() => toggleSelect(a.id)}
                      className="mt-1"
                    />
                  )}
                  <div>
                    <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
                      {a.action_type} → {a.recipient || "unspecified"}
                    </h3>
                    <p className="text-xs text-slate-500">
                      Account: {a.account || "—"} · Cost: ${a.estimated_cost_usd.toFixed(2)} ·
                      Expires: {new Date(a.expires_at).toLocaleString("en-IN", { timeZone: timezone })}
                    </p>
                  </div>
                </div>
                <span className="rounded-full bg-slate-100 dark:bg-slate-800 px-2.5 py-0.5 text-xs font-mono">
                  {a.status}
                </span>
              </div>

              {a.reason && <p className="text-xs text-slate-600 dark:text-slate-300">{a.reason}</p>}
              <p className="text-[11px] font-mono text-slate-400">
                hash: {a.payload_hash.slice(0, 16)}…
              </p>

              {editingId === a.id ? (
                <div className="space-y-2">
                  <textarea
                    rows={4}
                    aria-label="Edit approval payload JSON"
                    value={draftJson}
                    onChange={(e) => setDraftJson(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 p-2 font-mono text-xs"
                  />
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() => void handleSaveEdit(a.id)}
                      className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white"
                    >
                      Save Payload
                    </button>
                    <button
                      type="button"
                      onClick={() => setEditingId(null)}
                      className="rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              ) : (
                <pre className="rounded-lg bg-slate-50 dark:bg-slate-950 p-3 text-xs overflow-x-auto">
                  {JSON.stringify(a.payload, null, 2)}
                </pre>
              )}

              {a.status === "PENDING" && editingId !== a.id && (
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => void handleDecision(a.id, "approve")}
                    className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white"
                  >
                    Approve
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setEditingId(a.id);
                      setDraftJson(JSON.stringify(a.payload, null, 2));
                    }}
                    className="rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs"
                  >
                    Edit
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleDecision(a.id, "reject")}
                    className="rounded-lg border border-rose-400 px-3 py-1.5 text-xs text-rose-700 dark:text-rose-300"
                  >
                    Reject
                  </button>
                </div>
              )}
            </article>
          ))}
        </div>
      )}
    </div>
  );
}

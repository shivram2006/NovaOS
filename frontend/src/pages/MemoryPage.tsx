import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import type { MemoryItem } from "../types";

export function MemoryPage() {
  const [items, setItems] = useState<MemoryItem[]>([]);
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("personal_profile");
  const [content, setContent] = useState("");
  const [dataClass, setDataClass] = useState("INTERNAL");
  const [error, setError] = useState<string | null>(null);

  const load = async (q = query) => {
    try {
      setItems(await api.listMemory(q));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load memory");
    }
  };

  useEffect(() => {
    void load("");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleAdd = async (e: FormEvent) => {
    e.preventDefault();
    if (!content.trim()) return;
    try {
      await api.addMemory({ category, content: content.trim(), data_class: dataClass });
      setContent("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save memory");
    }
  };

  const handleExport = async () => {
    const exported = await api.exportMemory();
    const blob = new Blob([JSON.stringify(exported, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "novaos-memory-export.json";
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-slate-900 dark:text-white">Memory</h2>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Operator-entered facts are locked from model overwrite. Secrets are blocked.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void handleExport()}
          className="rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-2 text-xs font-medium"
        >
          Export JSON
        </button>
      </div>

      <form
        onSubmit={handleAdd}
        className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-3"
      >
        <div className="flex flex-wrap gap-2">
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            aria-label="Memory category"
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-xs"
          >
            {["personal_profile", "business_profile", "task", "knowledge", "agent"].map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
          <select
            value={dataClass}
            onChange={(e) => setDataClass(e.target.value)}
            aria-label="Memory data class"
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-xs"
          >
            {["PUBLIC", "INTERNAL", "PERSONAL"].map((dc) => (
              <option key={dc} value={dc}>
                {dc}
              </option>
            ))}
          </select>
        </div>
        <textarea
          rows={2}
          value={content}
          onChange={(e) => setContent(e.target.value)}
          placeholder="Add a verified fact (never passwords or OTPs)…"
          className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 p-2.5 text-sm"
        />
        <button
          type="submit"
          className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-500"
        >
          Save Fact
        </button>
      </form>

      <div className="flex gap-2">
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search memory…"
          className="flex-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm"
        />
        <button
          type="button"
          onClick={() => void load(query)}
          className="rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm"
        >
          Search
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-300 dark:border-rose-800 bg-rose-50 dark:bg-rose-950/60 p-3 text-sm text-rose-700 dark:text-rose-200">
          {error}
        </div>
      )}

      {items.length === 0 ? (
        <p className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 p-8 text-center text-sm text-slate-500">
          No memory entries stored yet.
        </p>
      ) : (
        <div className="space-y-2">
          {items.map((m) => (
            <div
              key={m.id}
              className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 flex flex-wrap items-start justify-between gap-3"
            >
              <div className="space-y-1">
                <div className="flex items-center gap-2 text-[11px] font-mono">
                  <span className="text-indigo-600 dark:text-indigo-400">{m.category}</span>
                  <span className="text-slate-400">{m.source}</span>
                  <span className="text-slate-400">{m.data_class}</span>
                  <span
                    className={`rounded-full px-2 py-0.5 ${
                      m.confirmed
                        ? "bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300"
                        : "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300"
                    }`}
                  >
                    {m.confirmed ? "Confirmed" : "Suggestion"}
                  </span>
                </div>
                <p className="text-sm text-slate-800 dark:text-slate-200">{m.content}</p>
              </div>
              <div className="flex gap-2 text-xs">
                {!m.confirmed && (
                  <button
                    type="button"
                    onClick={() => void api.confirmMemory(m.id).then(() => load())}
                    className="text-emerald-600 hover:underline"
                  >
                    Confirm
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => void api.deleteMemory(m.id).then(() => load())}
                  className="text-rose-600 hover:underline"
                >
                  Delete
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

import { useEffect, useState } from "react";
import { api } from "../api";

export function MediaStudioPage() {
  const [status, setStatus] = useState<{
    ffmpeg_available: boolean;
    ffprobe_available: boolean;
    piper_model_configured: boolean;
    windows_sapi_available: boolean;
    cartesia_status: string;
  } | null>(null);
  const [reels, setReels] = useState<Record<string, unknown>[]>([]);
  const [topic, setTopic] = useState("");
  const [brand, setBrand] = useState("CodeSarthi");
  const [format, setFormat] = useState<"9:16" | "1:1" | "16:9">("9:16");
  const [duration, setDuration] = useState(45);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  const refresh = () => {
    api.mediaStatus().then(setStatus).catch(() => {});
    api.listReels().then(setReels).catch(() => {});
  };

  useEffect(refresh, []);

  const handleGenerate = async () => {
    setBusy(true);
    setMsg(null);
    try {
      const jobId = `reel-${Date.now()}`;
      const res = await api.generateReel({
        job_id: jobId,
        topic: topic.trim(),
        brand,
        format,
        target_duration_sec: duration,
        cta: `Follow ${brand} for daily Python & AI build tips.`,
      });
      const insp = res.inspection as { passed?: boolean } | undefined;
      setMsg(`Rendered ${jobId} — QA passed: ${String(insp?.passed ?? false)}.`);
      setTopic("");
      refresh();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Reel render failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-semibold">Media Studio &amp; Reels</h2>
        <p className="text-sm text-slate-500 mt-1">
          11-stage checkpointed local reel pipeline (FFmpeg + code-rendered frames + free TTS +
          procedural CC0 audio + 8 automated QA checks).
        </p>
      </div>

      {status && (
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 text-xs">
          {[
            ["FFmpeg", status.ffmpeg_available ? "READY" : "MISSING"],
            ["ffprobe", status.ffprobe_available ? "READY" : "MISSING"],
            ["Piper Model", status.piper_model_configured ? "READY" : "AWAITING_MODEL"],
            ["Windows SAPI", status.windows_sapi_available ? "READY" : "UNAVAILABLE"],
            ["Cartesia", status.cartesia_status],
          ].map(([k, v]) => (
            <div
              key={k}
              className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-2.5"
            >
              <div className="text-slate-500">{k}</div>
              <div className="font-mono font-semibold mt-0.5">{v}</div>
            </div>
          ))}
        </div>
      )}

      <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-3">
        <h3 className="text-sm font-semibold">Render New Reel</h3>
        <div className="grid grid-cols-1 sm:grid-cols-4 gap-2 text-xs">
          <input
            type="text"
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            placeholder="Reel topic…"
            className="sm:col-span-2 rounded border border-slate-300 dark:border-slate-700 bg-transparent px-2.5 py-2"
          />
          <select
            value={format}
            onChange={(e) => setFormat(e.target.value as "9:16" | "1:1" | "16:9")}
            className="rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-2 py-2"
          >
            <option value="9:16">9:16 (Reels)</option>
            <option value="1:1">1:1 (Square)</option>
            <option value="16:9">16:9 (Landscape)</option>
          </select>
          <input
            type="number"
            min={10}
            max={180}
            value={duration}
            onChange={(e) => setDuration(Number(e.target.value))}
            className="rounded border border-slate-300 dark:border-slate-700 bg-transparent px-2.5 py-2"
          />
        </div>
        <div className="flex items-center gap-2">
          <select
            value={brand}
            onChange={(e) => setBrand(e.target.value)}
            className="rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-2.5 py-2 text-xs"
          >
            <option value="CodeSarthi">CodeSarthi</option>
            <option value="CodingNovas">CodingNovas</option>
          </select>
          <button
            type="button"
            disabled={busy || !topic.trim()}
            onClick={() => void handleGenerate()}
            className="rounded-lg bg-pink-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            {busy ? "Rendering via FFmpeg…" : "Render Reel"}
          </button>
        </div>
        {msg && <p className="text-xs text-emerald-500">{msg}</p>}
      </section>

      <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4">
        <h3 className="text-sm font-semibold mb-3">Exported Reels ({reels.length})</h3>
        {reels.length === 0 ? (
          <p className="text-xs text-slate-500">No exported reels yet.</p>
        ) : (
          <div className="space-y-2 text-xs">
            {reels.map((r, i) => (
              <div
                key={String(r.job_id ?? i)}
                className="flex items-center justify-between rounded-lg border border-slate-200 dark:border-slate-800 p-2.5"
              >
                <div>
                  <span className="font-semibold">{String(r.topic ?? r.job_id ?? "")}</span>
                  <span className="ml-2 font-mono text-slate-500">{String(r.format ?? "")}</span>
                </div>
                <span className="font-mono text-emerald-500">
                  QA: {r.qa_passed ? "PASS" : "CHECK"}
                </span>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

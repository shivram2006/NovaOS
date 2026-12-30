import { AGENT_SPECS, stateLabelColor, type AgentLiveSnapshot } from "./agents";

interface Props {
  snapshots: Record<string, AgentLiveSnapshot>;
  selectedId: string | null;
  onSelect: (id: string) => void;
  reason?: string;
}

/** Accessible 2D holographic fallback if WebGL is unavailable or crashes. */
export function AgentFallback2D({ snapshots, selectedId, onSelect, reason }: Props) {
  const center = AGENT_SPECS[0];
  const orbiting = AGENT_SPECS.slice(1);
  const centerSnap = snapshots[center.id];

  return (
    <div className="absolute inset-0 flex flex-col items-center justify-center p-6 bg-[radial-gradient(circle_at_center,#0b1d3a_0%,#030814_75%)] text-slate-100 overflow-auto">
      {reason && (
        <p className="mb-4 text-xs font-mono text-amber-300/90 border border-amber-500/30 bg-amber-500/10 rounded-full px-3 py-1">
          2D fallback active: {reason}
        </p>
      )}
      <button
        type="button"
        onClick={() => onSelect(center.id)}
        className={`mb-6 h-36 w-36 rounded-full border-2 flex flex-col items-center justify-center transition-transform hover:scale-105 ${
          selectedId === center.id ? "ring-4 ring-cyan-400/50" : ""
        }`}
        style={{
          borderColor: center.accent,
          boxShadow: `0 0 40px ${center.accent}55, inset 0 0 24px ${center.orbitAccent}44`,
          background: "radial-gradient(circle, #0e3a5c 0%, #051126 70%)",
        }}
      >
        <span className="text-lg font-bold tracking-[0.2em] text-cyan-200">{center.label}</span>
        <span className="text-[10px] text-amber-300 uppercase tracking-widest mt-0.5">
          {center.subtitle}
        </span>
        <span
          className="text-[11px] font-mono mt-1.5"
          style={{ color: stateLabelColor(centerSnap?.state ?? "idle") }}
        >
          {centerSnap?.statusText ?? "Idle"}
        </span>
      </button>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 max-w-3xl w-full">
        {orbiting.map((spec) => {
          const snap = snapshots[spec.id];
          const color = stateLabelColor(snap?.state ?? "idle");
          return (
            <button
              key={spec.id}
              type="button"
              onClick={() => onSelect(spec.id)}
              className={`rounded-xl border px-3 py-3 text-left transition-colors bg-slate-950/60 hover:bg-slate-900/80 ${
                selectedId === spec.id ? "ring-2 ring-cyan-400" : ""
              }`}
              style={{
                borderColor: `${spec.accent}66`,
                boxShadow: `0 0 18px ${spec.accent}22`,
              }}
            >
              <div className="flex items-center gap-2">
                <span
                  className="h-3 w-3 rounded-full shrink-0"
                  style={{ backgroundColor: spec.accent, boxShadow: `0 0 10px ${spec.accent}` }}
                />
                <span className="text-sm font-semibold text-white truncate">{spec.label}</span>
              </div>
              <div className="text-[11px] font-mono mt-1 flex items-center justify-between">
                <span style={{ color }}>{snap?.statusText ?? "Idle"}</span>
                {(snap?.pendingApprovals.length ?? 0) > 0 && (
                  <span className="rounded bg-amber-500/20 text-amber-300 px-1.5 py-0.5 text-[10px]">
                    {snap.pendingApprovals.length}
                  </span>
                )}
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
}

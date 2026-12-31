import { useEffect, useState } from "react";
import { api } from "../api";
import { AGENT_SPECS } from "../scene/agents";
import type { AgentVoiceConfig, AvailableVoice, VoiceSettingsMap } from "../voice/useNovaVoice";

interface Props {
  open: boolean;
  onClose: () => void;
  voices: AvailableVoice[];
  settings: VoiceSettingsMap;
  muted: boolean;
  onToggleMute: () => void;
  onUpdate: (agentId: string, patch: Partial<AgentVoiceConfig>) => void;
  onTest: (agentId: string, sampleText: string) => void;
}

export function VoiceSettingsModal({
  open,
  onClose,
  voices,
  settings,
  muted,
  onToggleMute,
  onUpdate,
  onTest,
}: Props) {
  if (!open) return null;

  return (
    <VoiceModalInner
      onClose={onClose}
      voices={voices}
      settings={settings}
      muted={muted}
      onToggleMute={onToggleMute}
      onUpdate={onUpdate}
      onTest={onTest}
    />
  );
}

function VoiceModalInner({
  onClose,
  voices,
  settings,
  muted,
  onToggleMute,
  onUpdate,
  onTest,
}: Omit<Props, "open">) {
  const [engines, setEngines] = useState<{ name: string; status: string; hindi_support: string }[]>(
    [],
  );

  useEffect(() => {
    api
      .voiceStatus()
      .then((rows) => setEngines(rows))
      .catch(() => {});
  }, []);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/65 p-4 backdrop-blur-sm">
      <div className="max-h-[85vh] w-full max-w-3xl flex flex-col rounded-2xl border border-cyan-500/35 bg-[#040d1d] text-slate-100 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 px-5 py-4">
          <div>
            <h2 className="text-base font-bold text-cyan-200 tracking-wide">
              Agent Voice Settings (Hinglish)
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Captions stay in Roman Hinglish; Hindi words convert to Devanagari for speech. Online
              browser voices are labeled clearly.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onToggleMute}
              className={`rounded-lg border px-3 py-1.5 text-xs font-semibold ${
                muted
                  ? "border-red-500/40 bg-red-500/20 text-red-200"
                  : "border-emerald-500/40 bg-emerald-500/15 text-emerald-200"
              }`}
            >
              {muted ? "All Muted" : "Unmuted"}
            </button>
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:border-cyan-400"
            >
              Close
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-3">
          {engines.length > 0 && (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-[10px] font-mono mb-2">
              {engines.map((e) => (
                <div
                  key={e.name}
                  className="rounded-lg border border-slate-800 bg-slate-900/70 px-2.5 py-1.5"
                >
                  <div className="text-cyan-300 font-semibold">{e.name}</div>
                  <div className="text-slate-400">{e.status}</div>
                </div>
              ))}
            </div>
          )}
          {AGENT_SPECS.map((spec) => {
            const cfg = settings[spec.id];
            return (
              <div
                key={spec.id}
                className="rounded-xl border border-slate-800 bg-slate-950/70 p-3 flex flex-col gap-2.5 sm:flex-row sm:items-center"
              >
                <div className="w-44 shrink-0">
                  <div className="flex items-center gap-2">
                    <span
                      className="h-2.5 w-2.5 rounded-full"
                      style={{ backgroundColor: spec.accent }}
                    />
                    <span className="text-sm font-semibold text-white">{spec.label}</span>
                  </div>
                  <p className="text-[11px] font-mono text-slate-400">{spec.voiceCharacter}</p>
                </div>

                <div className="flex-1 grid grid-cols-1 sm:grid-cols-4 gap-2 text-[11px]">
                  <select
                    aria-label={`${spec.label} voice`}
                    value={cfg?.voiceURI ?? ""}
                    onChange={(e) => onUpdate(spec.id, { voiceURI: e.target.value })}
                    className="sm:col-span-2 rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-slate-200"
                  >
                    <option value="">Auto (Hindi / en-IN preferred)</option>
                    {voices.map((v) => (
                      <option key={v.uri} value={v.uri}>
                        {v.name} ({v.lang}){v.localService ? "" : " [Online]"}
                      </option>
                    ))}
                  </select>

                  <label className="flex flex-col text-slate-400">
                    Speed ({(cfg?.rate ?? 1).toFixed(2)}x)
                    <input
                      type="range"
                      min="0.7"
                      max="1.4"
                      step="0.02"
                      value={cfg?.rate ?? 1}
                      onChange={(e) => onUpdate(spec.id, { rate: Number(e.target.value) })}
                    />
                  </label>

                  <label className="flex flex-col text-slate-400">
                    Pitch ({(cfg?.pitch ?? 1).toFixed(2)})
                    <input
                      type="range"
                      min="0.6"
                      max="1.5"
                      step="0.02"
                      value={cfg?.pitch ?? 1}
                      onChange={(e) => onUpdate(spec.id, { pitch: Number(e.target.value) })}
                    />
                  </label>
                </div>

                <button
                  type="button"
                  onClick={() => onTest(spec.id, spec.sampleHinglish)}
                  className="shrink-0 rounded-lg border border-cyan-500/40 bg-cyan-500/15 px-3 py-1.5 text-xs font-semibold text-cyan-200 hover:bg-cyan-500/25"
                >
                  Test
                </button>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}

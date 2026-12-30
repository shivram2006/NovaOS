import { useCallback, useEffect, useRef, useState } from "react";
import { AGENT_SPECS } from "../scene/agents";
import { redactForSpeech, romanToDevanagariForTts, toShortUpdate } from "./hinglish";
import { VoicePriorityQueue } from "./voiceQueue";
import { parseVoiceUtterance } from "./wakeWord";

export interface AgentVoiceConfig {
  voiceURI: string;
  rate: number;
  pitch: number;
  volume: number;
}

export type VoiceSettingsMap = Record<string, AgentVoiceConfig>;

const STORAGE_SETTINGS_KEY = "novaos_voice_settings_v1";
const STORAGE_MUTE_KEY = "novaos_voice_muted_v1";

function defaultSettings(): VoiceSettingsMap {
  const out: VoiceSettingsMap = {};
  for (const spec of AGENT_SPECS) {
    out[spec.id] = {
      voiceURI: "",
      rate: spec.voiceRate,
      pitch: spec.voicePitch,
      volume: 0.9,
    };
  }
  return out;
}

function loadSettings(): VoiceSettingsMap {
  try {
    const raw = localStorage.getItem(STORAGE_SETTINGS_KEY);
    if (!raw) return defaultSettings();
    const parsed = JSON.parse(raw) as VoiceSettingsMap;
    return { ...defaultSettings(), ...parsed };
  } catch {
    return defaultSettings();
  }
}

interface SpeechRecLike {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult: ((ev: { resultIndex: number; results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }> }) => void) | null;
  onerror: ((ev: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

type SpeechCtor = new () => SpeechRecLike;

function getSpeechCtor(): SpeechCtor | null {
  const w = window as unknown as {
    SpeechRecognition?: SpeechCtor;
    webkitSpeechRecognition?: SpeechCtor;
  };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

export interface AvailableVoice {
  uri: string;
  name: string;
  lang: string;
  localService: boolean;
}

export function useNovaVoice(options: {
  onCommand: (text: string, targetAgentId: string | null) => void;
  selectedAgentId?: string | null;
}) {
  const { onCommand, selectedAgentId } = options;
  const [muted, setMuted] = useState<boolean>(() => localStorage.getItem(STORAGE_MUTE_KEY) === "1");
  const [wakeEnabled, setWakeEnabled] = useState(false);
  const [listeningAgentId, setListeningAgentId] = useState<string | null>(null);
  const [speakingAgentId, setSpeakingAgentId] = useState<string | null>(null);
  const [micLevel, setMicLevel] = useState(0);
  const [speakLevel, setSpeakLevel] = useState(0);
  const [lastHeard, setLastHeard] = useState("");
  const [lastSpoken, setLastSpoken] = useState("");
  const [settings, setSettings] = useState<VoiceSettingsMap>(loadSettings);
  const [voices, setVoices] = useState<AvailableVoice[]>([]);

  const queueRef = useRef(new VoicePriorityQueue());
  const isSpeakingRef = useRef(false);
  const recRef = useRef<SpeechRecLike | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const rafRef = useRef<number | null>(null);
  const speakAnimRef = useRef<number | null>(null);
  const wakeRef = useRef(wakeEnabled);
  const selectedRef = useRef(selectedAgentId ?? null);
  wakeRef.current = wakeEnabled;
  selectedRef.current = selectedAgentId ?? null;

  useEffect(() => {
    localStorage.setItem(STORAGE_MUTE_KEY, muted ? "1" : "0");
  }, [muted]);

  useEffect(() => {
    localStorage.setItem(STORAGE_SETTINGS_KEY, JSON.stringify(settings));
  }, [settings]);

  // Enumerate browser TTS voices (marking non-local ones clearly!)
  useEffect(() => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    const load = () => {
      const list = window.speechSynthesis.getVoices().map((v) => ({
        uri: v.voiceURI,
        name: v.name,
        lang: v.lang,
        localService: v.localService,
      }));
      setVoices(list);
    };
    load();
    window.speechSynthesis.addEventListener("voiceschanged", load);
    return () => window.speechSynthesis.removeEventListener("voiceschanged", load);
  }, []);

  const stopSpeaking = useCallback(() => {
    queueRef.current.clear();
    isSpeakingRef.current = false;
    setSpeakingAgentId(null);
    setSpeakLevel(0);
    if (speakAnimRef.current !== null) {
      window.clearInterval(speakAnimRef.current);
      speakAnimRef.current = null;
    }
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
  }, []);

  const drainQueue = useCallback(() => {
    if (isSpeakingRef.current || muted) return;
    const item = queueRef.current.next();
    if (!item) return;
    if (typeof window === "undefined" || !("speechSynthesis" in window)) {
      setLastSpoken(item.captionRoman);
      return;
    }

    isSpeakingRef.current = true;
    setSpeakingAgentId(item.agentId);
    setLastSpoken(item.captionRoman);

    const cfg = settings[item.agentId] ?? defaultSettings()[item.agentId];
    const utter = new SpeechSynthesisUtterance(item.ttsText);
    const allVoices = window.speechSynthesis.getVoices();
    const chosen =
      (cfg?.voiceURI ? allVoices.find((v) => v.voiceURI === cfg.voiceURI) : undefined) ??
      allVoices.find((v) => v.lang.toLowerCase().startsWith("hi")) ??
      allVoices.find((v) => v.lang.toLowerCase().startsWith("en-in")) ??
      allVoices[0];
    if (chosen) {
      utter.voice = chosen;
      utter.lang = chosen.lang;
    } else {
      utter.lang = "en-IN";
    }
    utter.rate = cfg?.rate ?? 1;
    utter.pitch = cfg?.pitch ?? 1;
    utter.volume = cfg?.volume ?? 0.9;

    // Smooth visual envelope strictly while audio is actually speaking
    speakAnimRef.current = window.setInterval(() => {
      setSpeakLevel(isSpeakingRef.current ? 0.35 + Math.random() * 0.55 : 0);
    }, 90);

    const finish = () => {
      isSpeakingRef.current = false;
      setSpeakingAgentId(null);
      setSpeakLevel(0);
      if (speakAnimRef.current !== null) {
        window.clearInterval(speakAnimRef.current);
        speakAnimRef.current = null;
      }
      window.setTimeout(drainQueue, 120);
    };
    utter.onend = finish;
    utter.onerror = finish;
    window.speechSynthesis.speak(utter);
  }, [muted, settings]);

  const speak = useCallback(
    (agentId: string, romanText: string, priority = 1) => {
      const safe = toShortUpdate(redactForSpeech(romanText));
      if (!safe) return;
      setLastSpoken(safe);
      if (muted) return;
      queueRef.current.enqueue({
        agentId,
        captionRoman: safe,
        ttsText: romanToDevanagariForTts(safe),
        priority,
      });
      drainQueue();
    },
    [drainQueue, muted],
  );

  const handleTranscript = useCallback(
    (raw: string, requireWakeWord: boolean, explicitAgentId?: string | null) => {
      // Echo suppression: never hear our own voice as a command!
      if (isSpeakingRef.current) {
        if (/\b(nova[,\s]+stop|stop speaking|ruko)\b/i.test(raw)) {
          stopSpeaking();
        }
        return;
      }
      const parsed = parseVoiceUtterance(raw, {
        requireWakeWord,
        defaultAgentId: explicitAgentId ?? selectedRef.current,
      });
      if (!parsed) return;
      setLastHeard(raw.trim());

      if (parsed.kind === "stop") {
        stopSpeaking();
        return;
      }
      if (parsed.kind === "blocked_approval" || parsed.kind === "unclear") {
        speak(parsed.targetAgentId ?? "chief", parsed.reason ?? "Command blocked.", 10);
        return;
      }
      onCommand(parsed.commandText, parsed.targetAgentId);
    },
    [onCommand, speak, stopSpeaking],
  );

  // Clean up mic stream + analyser on stop
  const stopMicMeter = useCallback(() => {
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    setMicLevel(0);
  }, []);

  const startMicMeter = useCallback(async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      const ctx = new AudioContext();
      const src = ctx.createMediaStreamSource(stream);
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 256;
      src.connect(analyser);
      const buf = new Uint8Array(analyser.frequencyBinCount);
      const tick = () => {
        analyser.getByteTimeDomainData(buf);
        let sum = 0;
        for (let i = 0; i < buf.length; i++) {
          const v = (buf[i] - 128) / 128;
          sum += v * v;
        }
        setMicLevel(Math.min(1, Math.sqrt(sum / buf.length) * 4));
        rafRef.current = requestAnimationFrame(tick);
      };
      tick();
    } catch {
      // Mic permission denied or unavailable; speech recognition may still report status
    }
  }, []);

  const toggleWake = useCallback(() => {
    const Ctor = getSpeechCtor();
    if (!Ctor) {
      setLastHeard("Speech recognition not available in this browser — use typing.");
      return;
    }
    if (wakeEnabled) {
      setWakeEnabled(false);
      setListeningAgentId(null);
      recRef.current?.stop();
      stopMicMeter();
      return;
    }

    const rec = new Ctor();
    rec.lang = "en-IN";
    rec.continuous = true;
    rec.interimResults = false;
    rec.onresult = (ev) => {
      for (let i = ev.resultIndex; i < ev.results.length; i++) {
        const res = ev.results[i];
        if (res?.isFinal && res[0]?.transcript) {
          handleTranscript(res[0].transcript, false);
        }
      }
    };
    rec.onerror = () => {
      setListeningAgentId(null);
    };
    rec.onend = () => {
      if (wakeRef.current) {
        try {
          rec.start();
        } catch {
          setWakeEnabled(false);
          setListeningAgentId(null);
        }
      } else {
        setListeningAgentId(null);
      }
    };
    recRef.current = rec;
    setWakeEnabled(true);
    setListeningAgentId(selectedRef.current ?? "chief");
    void startMicMeter();
    try {
      rec.start();
    } catch {
      setWakeEnabled(false);
      setListeningAgentId(null);
      stopMicMeter();
    }
  }, [handleTranscript, startMicMeter, stopMicMeter, wakeEnabled]);

  useEffect(() => {
    return () => {
      recRef.current?.stop();
      stopMicMeter();
      stopSpeaking();
    };
  }, [stopMicMeter, stopSpeaking]);

  const updateAgentVoice = useCallback((agentId: string, patch: Partial<AgentVoiceConfig>) => {
    setSettings((prev) => ({
      ...prev,
      [agentId]: { ...prev[agentId], ...patch },
    }));
  }, []);

  const handleVoiceCommand = useCallback(
    (text: string, targetAgentId?: string | null) => {
      const parsed = parseVoiceUtterance(text, {
        requireWakeWord: false,
        defaultAgentId: targetAgentId,
      });
      if (!parsed) return false;
      if (parsed.kind === "stop") {
        stopSpeaking();
        return true;
      }
      if (parsed.kind === "blocked_approval") {
        speak("chief", parsed.reason ?? "Approval requires a click.", 10);
        return true;
      }
      return false;
    },
    [speak, stopSpeaking],
  );

  return {
    muted,
    setMuted,
    wakeEnabled,
    toggleWake,
    listeningAgentId,
    speakingAgentId,
    micLevel,
    speakLevel,
    lastHeard,
    lastSpoken,
    voices,
    settings,
    updateAgentVoice,
    speak,
    stopSpeaking,
    handleVoiceCommand,
  };
}

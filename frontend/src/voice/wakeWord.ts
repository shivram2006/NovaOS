import { AGENT_SPECS } from "../scene/agents";

export interface ParsedVoiceCommand {
  kind: "stop" | "command" | "blocked_approval" | "unclear";
  targetAgentId: string | null;
  commandText: string;
  wakeDetected: boolean;
  reason?: string;
}

const STOP_RE = /\b(nova[,\s]+stop|stop speaking|chup ho jao|ruko nova|quiet nova)\b/i;
const WAKE_RE = /\b(hey\s+nova|hi\s+nova|hello\s+nova|ok\s+nova|nova[,:])\s*/i;

// Safety rule (Part 3): voice can NEVER approve or execute irreversible external actions.
const BLOCKED_VOICE_APPROVAL_RE =
  /\b(approve|confirm send|send the email|send email|send message|place bid|submit bid|submit application|pay now|make payment|delete file|delete all|publish post|confirm payment)\b/i;

export function parseVoiceUtterance(
  rawText: string,
  options: { requireWakeWord: boolean; defaultAgentId?: string | null },
): ParsedVoiceCommand | null {
  const text = rawText.replace(/\s+/g, " ").trim();
  if (!text) return null;

  if (STOP_RE.test(text)) {
    return { kind: "stop", targetAgentId: null, commandText: "", wakeDetected: true };
  }

  let body = text;
  let wakeDetected = false;
  const wakeMatch = text.match(WAKE_RE);
  if (wakeMatch) {
    wakeDetected = true;
    body = text.slice((wakeMatch.index ?? 0) + wakeMatch[0].length).trim();
  } else if (options.requireWakeWord) {
    return null;
  }

  // Strictly block any voice approval / send / pay / delete trigger
  if (BLOCKED_VOICE_APPROVAL_RE.test(body)) {
    return {
      kind: "blocked_approval",
      targetAgentId: "chief",
      commandText: body,
      wakeDetected,
      reason:
        "Approval, payment, bid, email send ya delete aawaz se nahi hota — kripya Approval panel mein click karein.",
    };
  }

  // Unclear / too short transcript -> ask instead of guessing
  if (body.length < 3) {
    return {
      kind: "unclear",
      targetAgentId: "chief",
      commandText: text,
      wakeDetected,
      reason: "Aapki baat saaf sunai nahi di. Kripya dobara bolein ya neeche type karein.",
    };
  }

  // Detect agent-directed phrasing: "Freelance agent ko bolo ..."
  let targetAgentId: string | null = options.defaultAgentId ?? null;
  const lower = body.toLowerCase();
  for (const spec of AGENT_SPECS) {
    if (spec.isCenter) continue;
    const hit = spec.aliases.some((alias) => lower.startsWith(`${alias} `) || lower.includes(`${alias} agent`));
    if (hit) {
      targetAgentId = spec.id;
      break;
    }
  }

  return {
    kind: "command",
    targetAgentId,
    commandText: body,
    wakeDetected,
  };
}

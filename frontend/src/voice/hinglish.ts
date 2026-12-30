/** Keeps captions in Roman Hinglish while converting common Hindi words to Devanagari for TTS. */

const HINDI_WORD_MAP: Record<string, string> = {
  main: "मैं",
  hoon: "हूँ",
  hun: "हूँ",
  aapka: "आपका",
  aapki: "आपकी",
  aapke: "आपके",
  mere: "मेरे",
  mera: "मेरा",
  meri: "मेरी",
  liye: "लिए",
  hai: "है",
  hain: "हैं",
  ho: "हो",
  gaya: "गया",
  gaye: "गए",
  gayi: "गई",
  raha: "रहा",
  rahi: "रही",
  rahe: "रहे",
  kaam: "काम",
  shuru: "शुरू",
  kar: "कर",
  karo: "करो",
  kijiye: "कीजिए",
  kripya: "कृपया",
  nahi: "नहीं",
  nahin: "नहीं",
  aaj: "आज",
  kal: "कल",
  abhi: "अभी",
  dhundo: "ढूंढो",
  dhundho: "ढूंढो",
  banao: "बनाओ",
  bana: "बना",
  banega: "बनेगा",
  ready: "ready",
  taiyaar: "तैयार",
  taiyar: "तैयार",
  bhejo: "भेजो",
  bhejne: "भेजने",
  hota: "होता",
  hoti: "होती",
  sirf: "सिर्फ़",
  saath: "साथ",
  aur: "और",
  ya: "या",
  par: "पर",
  mein: "में",
  me: "में",
  se: "से",
  ko: "को",
  ka: "का",
  ki: "की",
  ke: "के",
  kya: "क्या",
  sab: "सब",
  achhe: "अच्छे",
  achha: "अच्छा",
  maaf: "माफ़",
  milenge: "मिलेंगे",
  milega: "मिलेगा",
  check: "check",
  honge: "होंगे",
  dunga: "दूंगा",
  dungi: "दूंगी",
  bolo: "बोलो",
  ruko: "रुको",
  aawaz: "आवाज़",
  ek: "एक",
  do: "दो",
  teen: "तीन",
  paanch: "पाँच",
  panch: "पाँच",
  naya: "नया",
  naye: "नए",
  nayi: "नई",
  jaanch: "जाँच",
  chalu: "चालू",
  band: "बंद",
  sampark: "संपर्क",
  safal: "सफल",
};

const MAX_SPOKEN_CHARS = 240;

export function toShortUpdate(text: string): string {
  const cleaned = text.replace(/\s+/g, " ").trim();
  const sentences = cleaned.split(/(?<=[.!?।])\s+/).slice(0, 2);
  const joined = sentences.join(" ");
  return joined.length > MAX_SPOKEN_CHARS ? `${joined.slice(0, MAX_SPOKEN_CHARS).trim()}…` : joined;
}

export function romanToDevanagariForTts(roman: string): string {
  return roman
    .split(/(\s+|[.,!?;:()—–-]+)/)
    .map((tok) => {
      const key = tok.toLowerCase();
      return Object.prototype.hasOwnProperty.call(HINDI_WORD_MAP, key)
        ? HINDI_WORD_MAP[key]
        : tok;
    })
    .join("");
}

export function redactForSpeech(text: string): string {
  // Never read out API keys, emails, phones, or long drafts aloud.
  return text
    .replace(/\b(sk-[A-Za-z0-9_-]{8,}|AIza[A-Za-z0-9_-]{12,}|AQ\.[A-Za-z0-9_-]{12,})\b/g, "secret key")
    .replace(/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/g, "email address")
    .replace(/\+?\d[\d\s-]{8,}\d/g, "phone number");
}

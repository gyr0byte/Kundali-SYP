import type { Locale } from "../kundali/types";

const DEVANAGARI_DIGITS = ["०", "१", "२", "३", "४", "५", "६", "७", "८", "९"] as const;

function formatLocalizedInteger(value: number, locale: Locale): string {
  const text = String(Math.trunc(value));
  if (locale !== "ne") return text;
  return text.replace(/[0-9]/g, (digit) => DEVANAGARI_DIGITS[Number(digit)] ?? digit);
}

const METADATA_KEYS: Record<string, Record<Locale, string>> = {
  chapter: { en: "Chapter", ne: "अध्याय" },
  page: { en: "Page", ne: "पृष्ठ" },
  verse: { en: "Verse", ne: "श्लोक" },
  canvas: { en: "Canvas", ne: "पृष्ठ छवि" },
  folio: { en: "Folio", ne: "पत्र" },
  section: { en: "Section", ne: "खण्ड" },
  part: { en: "Part", ne: "भाग" },
  line: { en: "Line", ne: "पंक्ति" },
  topic: { en: "Topic", ne: "विषय" },
  planet: { en: "Planet", ne: "ग्रह" },
  house: { en: "House", ne: "भाव" },
  sign: { en: "Sign", ne: "राशि" },
  nakshatra: { en: "Nakshatra", ne: "नक्षत्र" },
  dasha_lord: { en: "Dasha lord", ne: "दशा स्वामी" },
  yoga: { en: "Yoga", ne: "योग" },
  aspect: { en: "Aspect", ne: "दृष्टि" },
  dignity: { en: "Dignity", ne: "अवस्था" },
  image_sha256: { en: "Image SHA-256", ne: "छवि SHA-256" },
  image_url: { en: "Image URL", ne: "छवि URL" },
};

const TOPIC_LABELS: Record<string, Record<Locale, string>> = {
  planet_in_house: { en: "Planet in house", ne: "भावमा ग्रह" },
  planet_in_sign: { en: "Planet in sign", ne: "राशिमा ग्रह" },
  planet_general: { en: "Planet overview", ne: "ग्रह परिचय" },
  house_general: { en: "House overview", ne: "भाव परिचय" },
  sign_general: { en: "Sign overview", ne: "राशि परिचय" },
  nakshatra_general: { en: "Nakshatra overview", ne: "नक्षत्र परिचय" },
  moon_in_nakshatra: { en: "Moon in Nakshatra", ne: "नक्षत्रमा चन्द्र" },
  dasha_general: { en: "Dasha overview", ne: "दशा परिचय" },
  dasha_lord: { en: "Dasha lord", ne: "दशा स्वामी" },
  terminology: { en: "Terminology", ne: "शब्दावली" },
};

const PLANET_LABELS: Record<string, Record<Locale, string>> = {
  sun: { en: "Sun", ne: "सूर्य" },
  moon: { en: "Moon", ne: "चन्द्र" },
  mars: { en: "Mars", ne: "मङ्गल" },
  mercury: { en: "Mercury", ne: "बुध" },
  jupiter: { en: "Jupiter", ne: "बृहस्पति" },
  venus: { en: "Venus", ne: "शुक्र" },
  saturn: { en: "Saturn", ne: "शनि" },
  rahu: { en: "Rahu", ne: "राहु" },
  ketu: { en: "Ketu", ne: "केतु" },
};

const SIGN_LABELS: Record<string, Record<Locale, string>> = {
  aries: { en: "Aries", ne: "मेष" },
  taurus: { en: "Taurus", ne: "वृष" },
  gemini: { en: "Gemini", ne: "मिथुन" },
  cancer: { en: "Cancer", ne: "कर्कट" },
  leo: { en: "Leo", ne: "सिंह" },
  virgo: { en: "Virgo", ne: "कन्या" },
  libra: { en: "Libra", ne: "तुला" },
  scorpio: { en: "Scorpio", ne: "वृश्चिक" },
  sagittarius: { en: "Sagittarius", ne: "धनु" },
  capricorn: { en: "Capricorn", ne: "मकर" },
  aquarius: { en: "Aquarius", ne: "कुम्भ" },
  pisces: { en: "Pisces", ne: "मीन" },
};

const NUMERIC_KEYS = new Set(["chapter", "page", "verse", "house", "line", "part"]);

export function isTechnicalMetadataKey(key: string): boolean {
  const lower = key.toLowerCase();
  return lower.endsWith("_sha256") || lower === "sha256" || lower.endsWith("_hash");
}

export function formatKnowledgeTopic(topic: string, locale: Locale): string {
  return TOPIC_LABELS[topic]?.[locale] ?? topic;
}

export function formatMetadataKey(key: string, locale: Locale): string {
  return METADATA_KEYS[key]?.[locale] ?? key;
}

export function formatMetadataValue(key: string, raw: unknown, locale: Locale): string {
  if (raw === null || raw === undefined) return "—";
  if (typeof raw === "number" && Number.isFinite(raw)) {
    return formatLocalizedInteger(raw, locale);
  }
  const text = String(raw).trim();
  if (!text) return "—";

  if (key === "topic") {
    return formatKnowledgeTopic(text, locale);
  }
  if (key === "planet" || key === "dasha_lord") {
    return PLANET_LABELS[text.toLowerCase()]?.[locale] ?? text;
  }
  if (key === "sign") {
    return SIGN_LABELS[text.toLowerCase()]?.[locale] ?? text;
  }
  if (NUMERIC_KEYS.has(key) && /^\d+$/.test(text)) {
    return formatLocalizedInteger(Number(text), locale);
  }
  return text;
}

export interface MetadataEntry {
  rawKey: string;
  label: string;
  value: string;
  isMono: boolean;
}

export function splitMetadataEntries(
  obj: Record<string, unknown>,
  locale: Locale,
): { readable: MetadataEntry[]; technical: MetadataEntry[] } {
  const readable: MetadataEntry[] = [];
  const technical: MetadataEntry[] = [];

  for (const [rawKey, rawVal] of Object.entries(obj)) {
    if (rawVal === null || rawVal === undefined || String(rawVal).trim() === "") continue;
    const isTech = isTechnicalMetadataKey(rawKey);
    const entry: MetadataEntry = {
      rawKey,
      label: formatMetadataKey(rawKey, locale),
      value: isTech ? String(rawVal) : formatMetadataValue(rawKey, rawVal, locale),
      isMono: isTech || rawKey === "canvas" || rawKey === "image_url",
    };
    if (isTech) {
      technical.push(entry);
    } else {
      readable.push(entry);
    }
  }

  return { readable, technical };
}

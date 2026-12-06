import type { Locale } from "@/lib/kundali/types";

const DEVANAGARI_DIGITS = ["०", "१", "२", "३", "४", "५", "६", "७", "८", "९"] as const;

const NEPALI_MONTHS = [
  "जनवरी",
  "फेब्रुअरी",
  "मार्च",
  "अप्रिल",
  "मे",
  "जुन",
  "जुलाई",
  "अगस्ट",
  "सेप्टेम्बर",
  "अक्टोबर",
  "नोभेम्बर",
  "डिसेम्बर",
] as const;

export function toDevanagariDigits(value: string): string {
  return value.replace(/[0-9]/g, (digit) => DEVANAGARI_DIGITS[Number(digit)] ?? digit);
}

export function formatReviewNumber(value: number, locale: Locale): string {
  const formatted = new Intl.NumberFormat("en").format(value);
  return locale === "ne" ? toDevanagariDigits(formatted) : formatted;
}

/**
 * Format an ISO timestamp in English or Nepali without depending on optional browser ICU
 * locale packs (Chromium builds on Windows may otherwise fall back to English month names).
 */
export function formatReviewTimestamp(
  value: string | null,
  locale: Locale,
  fallback: string,
  showSeconds = false,
): string {
  if (!value) return fallback;
  const ms = Date.parse(value);
  if (!Number.isFinite(ms)) return fallback;
  if (locale === "en") {
    return new Intl.DateTimeFormat("en", {
      dateStyle: "medium",
      timeStyle: showSeconds ? "medium" : "short",
    }).format(ms);
  }
  const date = new Date(ms);
  const year = toDevanagariDigits(String(date.getFullYear()));
  const month = NEPALI_MONTHS[date.getMonth()] ?? "";
  const day = toDevanagariDigits(String(date.getDate()));
  const hours = toDevanagariDigits(String(date.getHours()).padStart(2, "0"));
  const minutes = toDevanagariDigits(String(date.getMinutes()).padStart(2, "0"));
  const seconds = showSeconds ? `:${toDevanagariDigits(String(date.getSeconds()).padStart(2, "0"))}` : "";
  return `${year} ${month} ${day}, ${hours}:${minutes}${seconds}`;
}

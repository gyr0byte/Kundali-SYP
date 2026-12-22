import type { Locale } from "@/lib/kundali/types";

const DEVANAGARI_DIGITS = ["०", "१", "२", "३", "४", "५", "६", "७", "८", "९"] as const;

export const NEPALI_MONTHS = [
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
  timeZone?: "UTC",
): string {
  if (!value) return fallback;
  const ms = Date.parse(value);
  if (!Number.isFinite(ms)) return fallback;
  if (locale === "en") {
    return new Intl.DateTimeFormat("en", {
      dateStyle: "medium",
      timeStyle: showSeconds ? "medium" : "short",
      timeZone,
    }).format(ms);
  }
  const date = new Date(ms);
  const [yearValue, monthIndex, dayValue, hour, minute, second] = timeZone === "UTC"
    ? [date.getUTCFullYear(), date.getUTCMonth(), date.getUTCDate(), date.getUTCHours(), date.getUTCMinutes(), date.getUTCSeconds()]
    : [date.getFullYear(), date.getMonth(), date.getDate(), date.getHours(), date.getMinutes(), date.getSeconds()];
  const year = toDevanagariDigits(String(yearValue));
  const month = NEPALI_MONTHS[monthIndex] ?? "";
  const day = toDevanagariDigits(String(dayValue));
  const hours = toDevanagariDigits(String(hour).padStart(2, "0"));
  const minutes = toDevanagariDigits(String(minute).padStart(2, "0"));
  const seconds = showSeconds ? `:${toDevanagariDigits(String(second).padStart(2, "0"))}` : "";
  return `${year} ${month} ${day}, ${hours}:${minutes}${seconds}`;
}

import en from "@/i18n/landing.en.json";
import ne from "@/i18n/landing.ne.json";
import { getLagnaFact, getPlacementFacts } from "@/lib/kundali/chart-helpers";
import { PLANET_LABELS, ZODIAC_SIGNS } from "@/lib/kundali/constants";
import { SAMPLE_NORTH_LONDON_CHART_FACTS } from "@/lib/kundali/sample-north-london";
import type { Locale } from "@/lib/kundali/types";
import { toDevanagariDigits } from "@/lib/reviews/format";

export const landingMessages = { en, ne } satisfies Record<Locale, typeof en>;
export type LandingMessages = typeof en;

export const artwork = "/art/celestial-heritage";
export const sample = SAMPLE_NORTH_LONDON_CHART_FACTS;
export const placements = getPlacementFacts(sample);
export const lagna = getLagnaFact(sample)!;
export const moon = placements.find(({ planet }) => planet === "Moon")!;
export const grahas = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"] as const;
export type Graha = (typeof grahas)[number];
export const grahaGlyphs = ["☉", "☽", "♂", "☿", "♃", "♀", "♄", "☊", "☋"];

export function grahaName(planet: string, locale: Locale) {
  return locale === "en" ? planet : PLANET_LABELS[planet]?.ne ?? planet;
}

export function signName(index: number, locale: Locale) {
  return ZODIAC_SIGNS[index][locale];
}

export function localizedRoute(path: "/" | "/login" | "/register" | "/user" | "/privacy", locale: Locale) {
  return locale === "ne" ? path + "?lang=ne" : path;
}

export function ephemerisName(source: string, locale: Locale) {
  return source === "swieph" ? landingMessages[locale].source : "Moshier";
}

const months = {
  en: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
  ne: ["जनवरी", "फेब्रुअरी", "मार्च", "अप्रिल", "मे", "जुन", "जुलाई", "अगस्ट", "सेप्टेम्बर", "अक्टोबर", "नोभेम्बर", "डिसेम्बर"],
};

export function sampleDate(instant: string, locale: Locale, time = false) {
  // The archived values are UTC ISO timestamps. Use the same date text during
  // server rendering and hydration, even when browser ICU lacks Nepali.
  const day = Number(instant.slice(8, 10));
  const month = months[locale][Number(instant.slice(5, 7)) - 1];
  const year = instant.slice(0, 4);
  const clock = time ? ", " + instant.slice(11, 16) : "";
  const formatted = `${day} ${month} ${year}${clock}`;
  return locale === "ne" ? toDevanagariDigits(formatted) : formatted;
}

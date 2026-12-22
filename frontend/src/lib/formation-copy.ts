import type { Result } from "./api/yogas";
import type { Locale } from "./kundali/types";
import { PLANET_LABELS, ZODIAC_SIGNS } from "./kundali/constants";
import en from "@/i18n/natal-yogas.en.json";
import ne from "@/i18n/natal-yogas.ne.json";

export function formationCopy(row: Result, locale: Locale) {
  const t = locale === "ne" ? ne : en;
  const { reason, rule, positions, evidence } = row;
  const number = new Intl.NumberFormat(locale === "ne" ? "ne-NP-u-nu-deva" : "en");
  const facts = evidence.map(f => PLANET_LABELS[f.planet][locale] + " · " +
    f.candidate_signs.map(i => ZODIAC_SIGNS[i][locale]).join(t.or));
  const house = evidence[0]?.planet === "Lagna"
    ? t.house + " " + positions.map(n => number.format(n)).join(t.or) : "";
  const warning = reason && reason !== "approximate_time" && reason !== "unknown_time" ? t[reason] : "";
  const status = rule.id === "manglik" && row.status === "detected" ? t.inside
    : rule.id === "manglik" && row.status === "not_detected" ? t.outside : t[row.status];
  return { t, facts, house, warning, heading: t[rule.id].name, status };
}

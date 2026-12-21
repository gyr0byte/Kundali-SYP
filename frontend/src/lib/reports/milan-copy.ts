import { createTranslator } from "next-intl";
import type { MilanResult } from "@/lib/api/milan";
import type { Locale } from "@/lib/kundali/types";
import { summarizeMilan } from "@/lib/milan-summary";
import en from "@/i18n/milan.en.json";
import ne from "@/i18n/milan.ne.json";

const messages = { en, ne };
type Copy = typeof en;

export function milanCopy(result: MilanResult, locale: Locale, hasUnknownTime: boolean, hasApproximateTime: boolean) {
  const m = messages[locale];
  const t = createTranslator({ locale, messages: m });
  const format = new Intl.NumberFormat("en", { numberingSystem: locale === "ne" ? "deva" : "latn" });
  const { total, groups, parts, unavailable } = summarizeMilan(result);
  const summary = m.summary;
  const listNames = (ids: (keyof Copy["kootas"])[]) => {
    const names = ids.map(id => m.kootas[id]);
    return names.length === 1 ? names[0] : t("summary.list", {
      first: names.slice(0, -1).join(", "), last: names[names.length - 1],
    });
  };
  const overview = [
    total !== null ? t("summary.total", {
      total: format.format(total),
      full: format.format(parts.filter(part => part.half_points === part.max_half_points).length),
    }) : parts.length ? summary.incomplete : summary.none,
    ...Array.from(unavailable, ([reason, ids]) => Object.hasOwn(summary.reasons, reason) &&
      t(`summary.reasons.${reason}`, { names: listNames(ids) })),
    (hasApproximateTime || result.certainty === "conditional") && summary.approximate,
    hasUnknownTime && summary.unknown,
  ].filter(Boolean).join(" ");
  const explanation = (part: typeof parts[number]) => {
    if (part.half_points !== 0 && part.half_points !== part.max_half_points) return summary.explains[part.id];
    if (part.id === "nadi") return part.half_points ? summary.nadiFull : summary.nadiZero;
    if (part.id === "bhakoot") return part.half_points ? summary.bhakootFull : summary.bhakootZero;
    return summary.explains[part.id];
  };
  return { m, t, format, total, groups, summary, overview, explanation };
}

import type { MilanResult } from "@/lib/api/milan";
import type { ChartHistoryItem, Locale } from "@/lib/kundali/types";
import { AYANAMSHA_OPTIONS } from "@/lib/kundali/constants";
import { formationCopy } from "../formation-copy";
import { milanCopy } from "./milan-copy";
import { requireVerified, verifyMilan } from "./checks";
import { clay, muted, stationery, wine } from "./paper";

type Selection = { label: string; chart: ChartHistoryItem };

export async function milanReport(locale: Locale, bride: Selection, groom: Selection, displayed: MilanResult,
  compare: () => Promise<MilanResult>, signal: AbortSignal) {
  const a = bride.chart.metadata, b = groom.chart.metadata;
  requireVerified(a && b && a.ayanamsha === b.ayanamsha && bride.chart.profile_id !== groom.chart.profile_id &&
    [bride, groom].every(p => p.chart.is_current_profile_revision && p.chart.metadata?.ephemeris_source === "swieph"));
  const unknown = [a, b].some(p => p.time_certainty === "unknown");
  const approximate = [a, b].some(p => p.time_certainty === "approximate");
  verifyMilan(displayed, approximate);
  const { m, t, format, total, groups, summary, overview, explanation } =
    milanCopy(displayed, locale, unknown, approximate);
  const doc = await stationery(locale, m.title, signal);
  const { page, text, table, section, t: copy } = doc;
  page(m.title);
  text(m.framing, 11.5, muted);
  table([18, 48, 34], [
    [m.bride, bride.label, m[a.time_certainty]],
    [m.groom, groom.label, m[b.time_certainty]],
  ], false, 11, 9);
  text(total === null ? m.noTotal : t("total", {
    score: format.format(total), maximum: format.format(36),
  }), 23, wine, "display");
  section(summary.title);
  text(overview);
  for (const { label, items } of groups) {
    doc.keep(85);
    text(summary[label], 11, clay, "body", 650, 3);
    text(items.map(p =>
      `${m.kootas[p.id]}  ${format.format(p.half_points / 2)}/${format.format(p.max_half_points / 2)}`
    ).join("    ·    "), 11, wine, "body", 550, 4);
    if (label !== "between") text(explanation(items[items.length - 1]), 10.5, muted);
  }
  text(summary.source + "  ·  " + m.demo, 10, muted);
  page(m.breakdown);
  const rows = displayed.components.map(part => {
    const reason = part.reason && (part.id === "yoni" && part.reason === "invalid_classification"
      ? m.yoniLimit : m.reasons[part.reason]);
    requireVerified(part.reason === null || reason);
    return [m.kootas[part.id], part.half_points === null ? m.unavailable :
      format.format(part.half_points / 2), format.format(part.max_half_points / 2),
    [m.rules[part.rule], reason].filter(Boolean).join(" ")];
  });
  table([16, 15, 13, 56], [[m.component, m.points, m.maximum, copy.rule], ...rows], true, 10, 6);
  section(copy.reference, 120);
  const aya = AYANAMSHA_OPTIONS.find(o => o.value === a.ayanamsha);
  requireVerified(aya);
  text(`Swiss Ephemeris  ·  ${locale === "en" ? aya.labelEn : aya.labelNe}  ·  ${displayed.methodology}`, 10, clay);
  text(copy.order, 10);
  text(t("revision", { revision: displayed.methodology_revision }), 9.5, muted);
  text("Maitreya8 8.0  /  Martin Pettau  /  Partner.cpp  ·  Nakshatra.cpp", 9.5, muted);
  const pair = displayed.placements;
  requireVerified(pair && pair.bride.time_certainty === a.time_certainty && pair.groom.time_certainty === b.time_certainty);
  const { t: y } = formationCopy(pair.bride.manglik, locale);
  page(y.manglik.name);
  text(y.manglik.condition);
  text(y.note, 11, muted);
  for (const role of ["bride", "groom"] as const) {
    const { manglik, time_certainty } = pair[role];
    const { status, facts, house, warning } = formationCopy(manglik, locale);
    section(m[role] + " · " + status);
    if (facts.length) text([...facts, house].join("   /   "));
    if (time_certainty !== "exact") text(y[time_certainty], 11, clay);
    if (warning) text(warning, 11, clay);
  }
  const rule = pair.bride.manglik.rule;
  text([y.source, rule.source, rule.methodology].join(" · "), 10, muted);
  const blob = await doc.finish();
  // Replay the exact ordered selection under the live demo and owner gates.
  // Never offer stale bytes if a role, authorization or score has changed.
  requireVerified(JSON.stringify(await compare()) === JSON.stringify(displayed));
  return blob;
}

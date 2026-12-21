import type { MilanResult } from "../api/milan";
import type { DashaResponse } from "../api/dasha";
import type { SupportedChatPart } from "../api/chat";
import type { ChartSnapshot, ChartDignity } from "../kundali/types";
import { milanRules, summarizeMilan } from "../milan-summary.ts";
import { getLagnaFact, getPlacementFacts } from "../kundali/chart-helpers.ts";
import { PLANET_LABELS, ZODIAC_SIGNS } from "../kundali/constants.ts";

export function requireVerified(condition: unknown): asserts condition {
  if (!condition) throw new Error("Report evidence unavailable");
}

export function verifyMilan(result: MilanResult, approximate: boolean) {
  const { total, parts, unavailable } = summarizeMilan(result);
  const missing = Array.from(unavailable.values()).flat();
  const order = Object.keys(milanRules);
  requireVerified(result.methodology === "ashtakoota-maitreya8-eight-v1" &&
    result.methodology_revision === "dc468ded92798638f36a318838fc34eaf8623640" &&
    result.components.length === 8 && parts.length + missing.length === 8 &&
    result.components.every((p, i) => p.id === order[i] && p.max_half_points === 2 * (i + 1)) &&
    (missing.length ? result.total_half_points === null && result.certainty === "unavailable"
      : total !== null && result.certainty === (approximate ? "conditional" : "established")));
}

export type Timed = Extract<ChartSnapshot, {time_certainty: "exact" | "approximate"}>;

export function verifyNatal(snapshot: Timed, dignity: ChartDignity, dasha: DashaResponse) {
  const { chart, time_certainty: certainty, snapshot_id: id } = snapshot;
  const lagna = getLagnaFact(chart);
  const facts = getPlacementFacts(chart);
  const conditional = certainty === "approximate";
  requireVerified(lagna && chart.settings.house_system === "whole_sign" &&
    ZODIAC_SIGNS[lagna.sign_index]?.en === lagna.sign &&
    new Set(facts.map(f => f.planet)).size === 9 && facts.length === 9 &&
    dignity.snapshot_id === id && dignity.time_certainty === certainty &&
    dignity.rule_set === "parashara-ch3-v1" && dignity.placements.length === facts.length);
  for (const f of facts) {
    const d = dignity.placements.find(p => p.planet === f.planet);
    requireVerified(Object.hasOwn(PLANET_LABELS, f.planet) && f.planet !== "Lagna" &&
      ZODIAC_SIGNS[f.sign_index]?.en === f.sign && Number.isFinite(f.degree) &&
      f.house === (f.sign_index - lagna.sign_index + 12) % 12 + 1 &&
      d && (d.classification === null ? d.status === "unsupported"
        : d.status === (conditional ? "conditional" : "established")));
  }
  requireVerified(dasha.snapshot_id === id && dasha.chart_id === chart.chart_id &&
    dasha.profile_revision === snapshot.profile_revision && dasha.is_current_profile_revision &&
    dasha.method === "vimshottari-v1" && dasha.time_certainty === certainty &&
    dasha.is_conditional === conditional && dasha.year_days === chart.settings.year_days &&
    dasha.mahadashas.length === 9 && dasha.mahadashas[0].start_utc === dasha.start_utc &&
    dasha.mahadashas[8].end_utc_exclusive === dasha.end_utc_exclusive &&
    dasha.mahadashas.every((p, i, periods) => p.level === "MD" &&
      Date.parse(p.start_utc) < Date.parse(p.end_utc_exclusive) &&
      (!i || periods[i - 1].end_utc_exclusive === p.start_utc)));
  return { lagna, facts };
}

export function readingFact(snapshot: Timed, part: SupportedChatPart) {
  const claim = part.reviewable_claim;
  requireVerified(part.snapshot?.is_current_profile_revision &&
    part.snapshot.snapshot_id === snapshot.snapshot_id &&
    part.snapshot.time_certainty === snapshot.time_certainty &&
    "basis" in claim && claim.basis.kind === "chart_fact");
  const { target, fact_id } = claim.basis;
  const fact = getPlacementFacts(snapshot.chart).find(f => f.id === fact_id);
  requireVerified(fact && (
    (target.topic === "planet_in_sign" && !target.dignity && target.planet === fact.planet && target.sign === fact.sign) ||
    (target.topic === "nakshatra" && target.body === fact.planet && target.nakshatra === fact.nakshatra)));
  return fact;
}

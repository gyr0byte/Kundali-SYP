import type { Request } from "@/lib/context-question";
import type { Locale } from "@/lib/kundali/types";
import type { ApiClientConfig } from "@/lib/api/client";
import { readChartSnapshot } from "@/lib/api/charts";
import { readChartDivision } from "@/lib/api/divisional";
import { readYogas } from "@/lib/api/yogas";
import { compareWithPlacements } from "@/lib/api/milan";
import { readDailyPanchang } from "@/lib/api/panchang";
import { readMonth } from "@/lib/api/calendar";
import { readIngresses, readTransitOverlay, type HouseOverlay } from "@/lib/api/transits";
import { requireVerified, verifyMilan } from "@/lib/reports/checks";
import { milanCopy } from "@/lib/reports/milan-copy";
import { formationCopy } from "@/lib/formation-copy";
import { panchangMessages, panchangValueLabel } from "./panchangMessages";
import { bodyLabel, signLabel, transitMessages } from "./TransitCommon";
import en from "@/i18n/divisional.en.json";
import ne from "@/i18n/divisional.ne.json";

export type Answer = { text: string; evidence: string[] };

export async function answer(config: ApiClientConfig, signal: AbortSignal,
  { selection: s, topics, issue }: Request, locale: Locale): Promise<Answer> {
  const np = locale === "ne";
  const tr = transitMessages[locale];
  const sign = (n: number) => signLabel(n, locale);
  const wants = (key: string) => topics.includes(key) || topics.includes("all");
  const lines: string[] = [], evidence: string[] = [];
  const reply = () => ({ text: lines.filter(Boolean).join("\n"), evidence: evidence.filter(Boolean) });
  if (issue) {
    const messages = np ? {
      scope: "सन्दर्भ फरक छ। यो बन्द गरेर चाहिएको नतिजाबाट फेरि सोध्नुहोस्।",
      unsupported: "यस गणनाले भविष्य वा सम्बन्धको निर्णय बताउँदैन। थप व्याख्याका लागि प्रमाण उपलब्ध छैन।",
      choose: "कुन विवरण चाहनुहुन्छ? तलको प्रश्न छान्नुहोस्।",
    } : {
      scope: "That needs a different selection. Close this chat and ask from the result you want.",
      unsupported: "I can explain the calculation. I have no verified interpretation or prediction to offer, and cannot advise on a relationship decision.",
      choose: "Which detail do you mean? Choose a question below.",
    };
    return { text: messages[issue], evidence };
  }

  if (s.kind === "division" || s.kind === "formation") {
    const snapshot = await readChartSnapshot(config, s.id, signal);
    requireVerified(snapshot.is_current_profile_revision);
    const certainty = snapshot.time_certainty;
    if (s.kind === "division") {
      const d = await readChartDivision(config, s.id, s.division, snapshot, signal);
      requireVerified(d.is_current_profile_revision && d.profile_revision === snapshot.profile_revision);
      const t = np ? ne : en;
      lines.push(t[d.division] + (np ? " · विभागीय कुण्डली" : " · Divisional chart"));
      if (certainty === "unknown") lines.push(t.moonOnly);
      if (certainty === "approximate") lines.push(t.approximate);
      if (topics.includes("method")) lines.push(t.guide[d.division]);
      if (certainty !== "unknown" && d.lagna?.sign_index == null) lines.push(t.lagnaUnavailable);
      for (const p of [{ ...d.lagna, body: "lagna" as const, house: null }, ...d.placements]) {
        if (!wants(p.body) || (!d.lagna && p.body === "lagna")) continue;
        const name = p.body === "lagna" ? t.lagna : bodyLabel(p.body, locale);
        const position = p.sign_index != null ? sign(p.sign_index) : p.possible_signs?.length
          ? t.possible.replace("{signs}", p.possible_signs.map(sign).join(", ")) : t.unavailable;
        if (p.house && !topics.includes("all")) {
          lines.push(np ? name + " " + position + " राशिमा, भाव " + p.house + " मा छ।"
            : name + " is in " + position + " · " + tr.house + " " + p.house + ".");
        } else lines.push([name, position, p.house && tr.house + " " + p.house, p.reason && t[p.reason]].filter(Boolean).join(" · "));
      }
      evidence.push(t.guide[d.division], [d.method, d.ayanamsha, d.ephemeris_source, tr.wholeSign].filter(Boolean).join(" · "),
        np ? "विभागीय लग्नको राशिबाट पहिलो भाव गनिन्छ।" : "Count the divisional rising sign as house one.",
        d.lagna?.sign_index != null ? t.lagna + " · " + sign(d.lagna.sign_index) : "");
    } else {
      const report = await readYogas(config, s.id, snapshot, signal);
      requireVerified(report.manglik && report.chart_id);
      for (const row of [...report.results, report.manglik]) {
        if (!wants(row.rule.id)) continue;
        const { heading, status, house, facts, warning, t } = formationCopy(row, locale);
        if (!lines.length && certainty !== "exact") lines.push(t[certainty]);
        lines.push([heading, status, house, warning].filter(Boolean).join(" · "));
        if (!topics.includes("all")) lines.push(t[row.rule.id].condition, facts.join(" · "));
        if (row.rule.id === "manglik") lines.push(np ? "केरल परम्परा · लग्नबाट पाँच भाव" : "Kerala five-house convention from Lagna", t.note);
        evidence.push([heading, t[row.rule.id].condition, ...facts.map((f, i) => f + " " + row.evidence[i].fact_id),
          row.rule.source, row.rule.methodology].join(" · "));
      }
    }
    requireVerified(lines.length);
    return reply();
  }
  if (s.kind === "milan") {
    const result = await compareWithPlacements(config, s.roles, signal);
    const certainty = [result.placements.bride.time_certainty, result.placements.groom.time_certainty];
    const approx = certainty.includes("approximate");
    verifyMilan(result, approx);
    const { m, overview, groups, summary, format } = milanCopy(result, locale, certainty.includes("unknown"), approx);
    const points = (n: number, max: number) => format.format(n / 2) + "/" + format.format(max / 2);
    if (wants("total")) lines.push(overview);
    else {
      if (approx) lines.push(summary.approximate);
      if (certainty.includes("unknown")) lines.push(summary.unknown);
      if (result.total_half_points === null) lines.push(m.noTotal);
    }
    if (topics.includes("shares")) {
      for (const group of groups) {
        if (group.label !== "between") lines.push(summary[group.label] + " · " +
          group.items.map(p => m.kootas[p.id] + " " + points(p.half_points, p.max_half_points)).join(", "));
      }
    }
    for (const p of result.components) {
      const name = m.kootas[p.id];
      const score = p.half_points === null ? m.unavailable : points(p.half_points, p.max_half_points);
      const rule = [m.rules[p.rule], p.reason && m.reasons[p.reason]].filter(Boolean).join(" ");
      evidence.push(name + " · " + score + " · " + rule);
      if (wants(p.id)) lines.push(name + " · " + score + (topics.includes("all") ? "" : " · " + rule));
    }
    evidence.push(overview, m.framing, summary.source, result.methodology, result.methodology_revision);
    return reply();
  }
  if (s.kind === "day") {
    const day = await readDailyPanchang(config, s.day, signal);
    requireVerified(day.day.ad === s.day.date && day.timezone === s.day.timezone);
    const t = panchangMessages[locale];
    const point = day.at_sunrise ?? day.reference;
    if (wants("sun")) {
      for (const key of ["sunrise", "sunset"] as const) {
        const value = day[key];
        lines.push(t[key] + " · " + (value.status === "candidate" && value.events.length
          ? value.events.map(e => e.local.slice(11,19)).join(", ") : t.horizonError));
      }
      evidence.push(t.horizonNote);
    }
    if (topics.some(topic => topic !== "sun" && topic !== "changes")) {
      lines.push((day.at_sunrise ? t.atSunrise : t.reference) + " · " + point.time.local.slice(11,19));
      if (wants("vara")) lines.push(t.weekdays[point.vara - 1]);
      for (const key of ["tithi", "nakshatra", "yoga", "karana"] as const) {
        const v = point[key];
        if (wants(key)) lines.push(t.limbs[key] + " · " + (v ? panchangValueLabel(key, v, locale) : t.uncertain));
      }
    }
    if (topics.includes("changes")) {
      lines.push(t.transitions);
      if (day.transition_status === "unavailable") lines.push(t.scanUnavailable);
      else if (!day.transitions.length) lines.push(t.noTransitions);
      else for (const change of day.transitions) {
        lines.push(change.bracket.map(b => b.local.slice(11)).join(" – ") + " · " +
          change.changes.map(c => t.limbs[c.limb] + " → " + panchangValueLabel(c.limb, c.incoming, locale)).join(", "));
      }
      evidence.push(t.transitionNote, day.provenance.transition_method);
    }
    if (day.boundary_uncertain) lines.push(t.boundary);
    if (day.ordering_uncertain) lines.push(t.order);
    evidence.push(t.demo, day.methodology, day.provenance.horizon_method, point.time.utc);
    return reply();
  }
  if (s.kind === "ingress") {
    const data = await readIngresses(config, new URLSearchParams({ start: s.start, end: s.end, planets: s.body }), signal);
    const event = data.events.find(e => e.event_id === s.eventId && e.body === s.body);
    requireVerified(event);
    lines.push([bodyLabel(event.body, locale), tr.events.ingress, event.at_utc,
      sign(event.from_sign_index) + " → " + sign(event.to_sign_index), tr.motions[event.direction]].join(" · "));
    evidence.push(data.method, data.engine_version, data.settings.ayanamsha, event.ephemeris_source);
    if (wants("overlay")) lines.push(np ? "पञ्चाङ्गमा चार्ट छान्नुहोस्।" : "Choose a chart on the Panchang calendar for an overlay.");
    return reply();
  }
  const month = await readMonth(config, s.month, signal);
  const event = month.events?.find(e => e.at_utc === s.event.at_utc && e.body === s.event.body && e.event_type === s.event.event_type);
  requireVerified(event);
  lines.push([bodyLabel(event.body, locale), tr.events[event.event_type], event.local.slice(0, 19).replace("T", " ") + " " + month.timezone,
    (event.event_type === "ingress" ? sign(event.from_sign) + " → " : "") + sign(event.to_sign),
    tr.motions[event.direction]].join(" · "));
  evidence.push(event.at_utc, tr.sources[event.source], np ? "लाहिरी · मध्यम नोड" : "Lahiri · Mean nodes");
  if (wants("overlay")) {
    if (!s.overlay) lines.push(np ? "पहिले चार्ट छान्नुहोस्।" : "Select a chart in the calendar first.");
    else {
      const overlay = await readTransitOverlay(config, s.overlay, event.at_utc, signal);
      requireVerified(overlay.snapshot.is_current_profile_revision && overlay.settings.ayanamsha === "lahiri" &&
        overlay.settings.node_type === "mean" && Date.parse(overlay.at_utc) === Date.parse(event.at_utc));
      const reference = (label: string, value: HouseOverlay) => {
        lines.push([label, tr.states[value.status], ...value.possibilities.map(option => {
          const house = option.houses.find(h => h.body === event.body);
          requireVerified(house);
          return sign(option.reference_sign_index) + " · " + tr.house + " " + house.house;
        })].join(" · "));
        if (value.status === "conditional") lines.push(tr.conditionalNote);
      };
      reference(tr.lagna, overlay.lagna);
      reference(tr.moon, overlay.natal_moon);
      if (overlay.lagna_boundary_sensitive) lines.push(tr.lagnaBoundary);
      evidence.push(tr.wholeSign, overlay.engine_version);
    }
  }
  return reply();
}

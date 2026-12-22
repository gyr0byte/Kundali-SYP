import { apiRequest, type ApiClientConfig } from "@/lib/api/client";
import { matchesChartProfile, readChartSnapshot } from "@/lib/api/charts";
import { parseCompoundChat, type MultipartChatResponse } from "@/lib/api/chat";
import { readDasha, type DashaResponse } from "@/lib/api/dasha";
import { readChartDivision } from "@/lib/api/divisional";
import { formationCopy } from "../formation-copy";
import { readYogas, type Report as Yogas } from "@/lib/api/yogas";
import { getLagnaFact, getPlacementFacts, getSensitivityFact } from "@/lib/kundali/chart-helpers";
import { AYANAMSHA_OPTIONS, NAKSHATRA_NE, NODE_TYPE_OPTIONS, PLANET_LABELS, ZODIAC_SIGNS } from "@/lib/kundali/constants";
import { divisionBodies, type DivisionalChart, type DivisionalPosition } from "@/lib/kundali/divisional";
import type { BirthProfile, ChartCalculationResponse, ChartDignity, ChartSnapshot, Locale } from "@/lib/kundali/types";
import en from "@/i18n/en.json";
import ne from "@/i18n/ne.json";
import dignityEn from "@/i18n/dignity.en.json";
import dignityNe from "@/i18n/dignity.ne.json";
import divisionEn from "@/i18n/divisional.en.json";
import divisionNe from "@/i18n/divisional.ne.json";
import yogaEn from "@/i18n/natal-yogas.en.json";
import yogaNe from "@/i18n/natal-yogas.ne.json";
import milanEn from "@/i18n/milan.en.json";
import milanNe from "@/i18n/milan.ne.json";
import { readingFact, requireVerified, type Timed, verifyNatal } from "./checks";
import { diagrams } from "./diagrams";
import { reportMessages, clay, margin, muted, type Paper, stationery, width, wine } from "./paper";

const utc = (s: string) => new Date(s).toISOString().slice(0, 19).replace("T", " ");
const sign = (i: number, l: Locale) => ZODIAC_SIGNS[i][l];
const star = (name: string, l: Locale) => l === "ne" ? NAKSHATRA_NE[name] ?? name : name;
const planet = (name: string, l: Locale) => PLANET_LABELS[name][l].split(" (")[0];
const workspace = { en: en.userWorkspace, ne: ne.userWorkspace };
const divisionCopy = { en: divisionEn, ne: divisionNe };

function cover(doc: Paper, l: Locale, profile: BirthProfile, snapshot: ChartSnapshot) {
  const { t, page, text, section, table } = doc;
  const w = workspace[l], m = l === "ne" ? milanNe : milanEn;
  const timed = snapshot.time_certainty !== "unknown";
  const s = timed ? snapshot.chart.settings : snapshot.moon;
  const source = timed ? snapshot.chart.metadata.ephemeris_source : snapshot.moon.ephemeris_source;
  const key = l === "ne" ? "labelNe" : "labelEn";
  const aya = AYANAMSHA_OPTIONS.find(o => o.value === s.ayanamsha);
  requireVerified(aya);
  page(timed ? t.kundali : t.partial);
  text(profile.label, 21, clay, "body", 550, 18);
  if (timed) {
    const asc = getLagnaFact(snapshot.chart);
    const moon = getPlacementFacts(snapshot.chart).find(f => f.planet === "Moon");
    requireVerified(asc && moon);
    table([1, 1, 1], [[w.lagnaShort, w.moonWindow.sign, w.colNakshatra],
      [sign(asc.sign_index, l), sign(moon.sign_index, l), star(moon.nakshatra, l) + " · " + moon.pada]], true, 11, 7);
  }
  section(t.profile, 150);
  table([34, 66], [
    [t.date, `${profile.entered_date}  ${profile.input_calendar}` +
      (profile.input_calendar === "BS" && profile.date_ad ? `     /     ${profile.date_ad}  AD` : "")],
    [t.time, [profile.time_local, m[snapshot.time_certainty]].filter(Boolean).join("   ·   ")],
    [t.location, profile.place_name], [t.zone, profile.timezone],
  ], false, 11.5, 8);
  if (snapshot.time_certainty === "approximate") text(t.conditional, 11, clay);
  if (!timed) text(w.moonWindow.explanation, 11, clay);
  section(t.method, 220);
  const rows = [[w.ayanamshaLabel, aya[key]]];
  if (timed) {
    const settings = snapshot.chart.settings;
    const node = NODE_TYPE_OPTIONS.find(o => o.value === settings.node_type);
    requireVerified(node);
    rows.push([w.nodeTypeLabel, node[key]], [t.houses, w.houseSystemFixedValue],
      [w.dasha.yearLength, `${settings.year_days} ${w.dasha.days}`]);
    if (settings.preset) rows.push([w.presetLabel, "Hamro Patro"]);
  }
  rows.push([t.source, source === "swieph" ? w.provenanceSwieph : source === "moshier"
    ? w.provenanceMoshier : source === "mixed" ? w.provenanceMixed : w.provenanceUnknown],
    [t.engine, timed ? snapshot.chart.engine_version : snapshot.moon.method], [t.saved, utc(snapshot.created_at)]);
  table([36, 64], rows, false, 10.5, 6);
  text(w.disclaimer, 10.5, muted);
}

function timeline(doc: Paper, l: Locale, d: DashaResponse) {
  const { t, page, text, section, table } = doc;
  const w = workspace[l].dasha;
  const balance = d.initial_balance.remaining_years;
  page(w.title);
  text(`${w.yearLength}  ·  ${d.year_days} ${w.days}     /     ${d.method}`, 11, clay);
  if (d.is_conditional) text(w.approximate, 11, clay);
  section(w.initialBalance);
  text(`${planet(d.initial_balance.lord, l)}  ·  ${star(d.initial_balance.nakshatra, l)}  ·  ${(balance.numerator / balance.denominator).toFixed(3)} ${w.years}`);
  section(w.timeline);
  doc.block(27, (c, y) => {
    const start = Date.parse(d.start_utc), end = Date.parse(d.end_utc_exclusive);
    const position = (s: string) => (Date.parse(s) - start) * width / (end - start);
    d.mahadashas.forEach((p, i) => {
      const x = margin + position(p.start_utc), span = position(p.end_utc_exclusive) - position(p.start_utc);
      c.fillStyle = i % 2 ? "#e9d6bb" : "#eed9ba";
      c.fillRect(x, y, span - 1, 22);
      c.fillStyle = wine;
      c.textAlign = "center";
      c.font = `650 10px ${doc.fonts.body}`;
      c.fillText(PLANET_LABELS[p.lord][l === "ne" ? "glyphNe" : "glyphEn"], x + span / 2, y + 15);
    });
  });
  table([22, 39, 39], [[w.md, t.from, t.until], ...d.mahadashas.map(p =>
    [planet(p.lord, l), utc(p.start_utc), utc(p.end_utc_exclusive)])]);
  text(t.duration + " " + w.endExclusive, 10, muted);
  const active = d.lookup.periods;
  if (d.lookup.as_of) {
    section(`${w.activeAt}  ·  ${utc(d.lookup.as_of)} UTC`, 75);
    if (active) table([1, 1, 1], [[w.md, w.ad, w.pd],
      [active.mahadasha, active.antardasha, active.pratyantardasha].map(p => planet(p.lord, l))]);
    else text(d.lookup.status === "before_birth" ? w.beforeBirth : w.outside);
  }
}

function divisions(doc: Paper, l: Locale, a: DivisionalChart, b: DivisionalChart) {
  const { page, table, text, t } = doc;
  const w = workspace[l], v = divisionCopy[l];
  const describe = (p: DivisionalPosition) => {
    if (p.sign_index !== null) return sign(p.sign_index, l);
    const values = p.possible_signs.map(i => sign(i, l)).join(", ");
    return [values ? v.possible.replace("{signs}", values) : v.unavailable, p.reason && v[p.reason]].filter(Boolean).join(" · ");
  };
  if (a.mode === "timed") page(t.divisions);
  else doc.section(t.divisions, 130);
  if (a.mode === "timed") {
    const geometry = (d: DivisionalChart) => ({
      label: v[d.division], asc: d.lagna?.sign_index ?? null,
      placements: d.placements.map(p => ({ planet: divisionBodies[p.body], sign_index: p.sign_index })),
    });
    diagrams(doc, l, [geometry(a), geometry(b)]);
    text(t.divGuide, 10, muted);
    if (a.lagna?.sign_index == null || b.lagna?.sign_index == null) text(v.lagnaUnavailable, 10, clay);
    if (a.time_certainty === "approximate") text(v.approximate, 10, clay);
  } else text(v.moonOnly);
  const rows = [[w.colBody, v[a.division], v[b.division]]];
  if (a.lagna && b.lagna) rows.push([w.lagnaShort, describe(a.lagna), describe(b.lagna)]);
  for (const p of a.placements) {
    const other = b.placements.find(q => q.body === p.body);
    requireVerified(other);
    rows.push([planet(divisionBodies[p.body], l), describe(p), describe(other)]);
  }
  table([22, 39, 39], rows, true, 10, 4.5);
  text(`${a.method}   /   ${b.method}`, 9.5, muted, "data");
}

function yogaSection(doc: Paper, l: Locale, report: Yogas) {
  const y = l === "ne" ? yogaNe : yogaEn;
  doc.section(y.title, 130);
  doc.text(y.scope, 10, muted);
  if (report.time_certainty !== "exact") doc.text(y[report.time_certainty], 10, clay);
  for (const row of [...report.results, report.manglik]) {
    const { rule } = row;
    const { warning, facts, house, status } = formationCopy(row, l);
    if (rule.id === "manglik") {
      doc.section(y.manglik.name + " · " + status, 155);
      doc.text(y.note, 10, muted);
    } else {
      doc.keep(110);
      doc.text(`${y[rule.id].name}   /   ${status}`, 12, wine, "body", 650, 3);
    }
    doc.text(y[rule.id].condition, 10.5, wine, "body", 400, 3);
    if (warning) doc.text(warning, 10, clay);
    if (facts.length) doc.text([...facts, house].filter(Boolean).join("   /   "), 10, clay, "body", 550, 3);
    doc.text(`${y.source}  ·  ${rule.source}  ·  ${rule.methodology}`, 9.5, muted);
  }
}

function readings(doc: Paper, l: Locale, snapshot: Timed, result: MultipartChatResponse) {
  const { t, text } = doc;
  doc.section(t.readings, 122);
  const topics = new Set([workspace[l].moonWindow.sign, workspace[l].moonWindow.nakshatra, t.sunSign]);
  for (const part of result.parts) {
    if (part.disposition !== "supported" || !part.approved_passage || !part.citation) continue;
    const fact = readingFact(snapshot, part);
    const c = part.citation;
    requireVerified(c.language === l);
    const value = part.claim.target.topic === "nakshatra" ? star(fact.nakshatra, l) : sign(fact.sign_index, l);
    const locator = [c.chapter && t.chapter + " " + c.chapter, c.verse && t.verse + " " + c.verse,
      c.page && t.page + " " + c.page, t.tier + " " + c.tier, t.revision + " " + c.source_version].filter(Boolean);
    const source = [c.title, ...locator].join("  ·  ");
    doc.keep(42 + doc.measure(part.approved_passage, 10.5) + doc.measure(source, 9, 500) + doc.measure(c.attribution, 9));
    topics.delete(part.claim.target.topic === "nakshatra" ? workspace[l].moonWindow.nakshatra
      : fact.planet === "Moon" ? workspace[l].moonWindow.sign : t.sunSign);
    text(`${planet(fact.planet, l)}  ·  ${value}`, 12, wine, "body", 650, 3);
    text(part.approved_passage, 10.5, wine, "body", 400, 5);
    text(source, 9, muted, "body", 500, 2);
    text(c.attribution, 9, muted, "body", 400, 11);
  }
  if (topics.size) text(t.missing + "  ·  " + [...topics].join(", "), 10, muted);
}

export async function kundaliReport(config: ApiClientConfig, profile: BirthProfile, result: ChartCalculationResponse,
  id: string, l: Locale, signal: AbortSignal) {
  const snapshot = await readChartSnapshot(config, id, signal);
  requireVerified(snapshot.is_current_profile_revision && !profile.is_synthetic_sample &&
    matchesChartProfile(snapshot, profile) && matchesChartProfile(result, profile) &&
    (snapshot.time_certainty === "unknown" ? result.time_certainty === "unknown" &&
      result.moon.chart_id === snapshot.moon.chart_id : result.time_certainty !== "unknown" &&
      result.chart.chart_id === snapshot.chart.chart_id));
  const path = `/charts/${encodeURIComponent(id)}`;
  const [hora, drekkana, saptamsa, dwadashamsa, a, b, yoga] = await Promise.all([
    readChartDivision(config, id, "d2", snapshot, signal),
    readChartDivision(config, id, "d3", snapshot, signal),
    readChartDivision(config, id, "d7", snapshot, signal),
    readChartDivision(config, id, "d12", snapshot, signal),
    readChartDivision(config, id, "d9", snapshot, signal), readChartDivision(config, id, "d10", snapshot, signal),
    readYogas(config, id, snapshot, signal),
  ]);
  requireVerified([hora, drekkana, saptamsa, dwadashamsa, a, b].every(d => d.is_current_profile_revision && d.profile_revision === snapshot.profile_revision));
  const w = workspace[l], v = divisionCopy[l];
  const copy = reportMessages[l];
  const doc = await stationery(l, snapshot.time_certainty === "unknown" ? copy.partial : copy.kundali, signal);
  const { t, page, table, text } = doc;
  cover(doc, l, profile, snapshot);
  if (snapshot.time_certainty === "unknown") {
    const m = snapshot.moon, labels = w.moonWindow;
    page(labels.title);
    table([24, 25, 51], [
      [labels.duration, "", m.duration_seconds / 3600 + " " + labels.hours],
      [labels.sign, labels[m.signs.status], m.signs.possible.map(i => sign(i, l)).join(", ")],
      [labels.nakshatra, labels[m.nakshatras.status], m.nakshatras.possible.map(n => star(n, l)).join(", ")],
      [labels.pada, labels[m.padas.status], m.padas.possible.map(p => star(p.nakshatra, l) + " " + p.pada).join(", ")],
    ], false);
    text(labels.limits);
    text(w.dasha.unknown + " " + (l === "ne" ? dignityNe : dignityEn).unknown);
    divisions(doc, l, hora, drekkana);
    divisions(doc, l, saptamsa, dwadashamsa);
    divisions(doc, l, a, b);
    yogaSection(doc, l, yoga);
  } else {
    const [dignity, dasha, raw] = await Promise.all([
      apiRequest<ChartDignity>(path + "/dignity", { config, signal }),
      readDasha(config, id, new Date().toISOString(), signal),
      apiRequest<unknown>(path + "/report-readings?language=" + l, { config, signal }),
    ]);
    const excerpts = await parseCompoundChat(raw, { question: "", language: l, snapshot_id: id }, signal);
    const { lagna, facts } = verifyNatal(snapshot, dignity, dasha);
    const d = l === "ne" ? dignityNe : dignityEn;
    page(v.d1 + "   /   " + t.placements);
    const geometry = { asc: lagna.sign_index, placements: facts };
    diagrams(doc, l, [{ ...geometry, label: w.northLabel }, { ...geometry, label: w.southLabel, south: true }]);
    text(t.guide, 10, muted);
    if (snapshot.time_certainty === "approximate") text(t.conditional, 10, clay);
    const rows = [lagna, ...facts].map(f => {
      const name = f.type === "lagna" ? "Lagna" : f.planet;
      const retro = f.type === "placement" && f.retrograde;
      const classification = dignity.placements.find(p => p.planet === name)?.classification;
      return [PLANET_LABELS[name][l === "ne" ? "glyphNe" : "glyphEn"] + "  " + planet(name, l) + (retro ? " *" : ""),
        sign(f.sign_index, l), f.degree + "°", String(f.type === "lagna" ? 1 : f.house),
        `${star(f.nakshatra, l)} · ${f.pada}`, classification ? d.labels[classification] : "—"];
    });
    table([18, 16, 15, 10, 23, 18], [[w.colBody, w.colSign, t.degree, w.colHouse, w.colNakshatra, t.dignity], ...rows], true, 9.5, 4.5);
    text("* " + w.retrogradeLabel + "     /     — " + v.unavailable + "     ·     " + d.rule, 9.5, muted, "body", 400, 3);
    text(d.scope, 9.5, muted);
    const sensitivity = getSensitivityFact(snapshot.chart);
    if (sensitivity) text(w.lagnaSensitivityBody.replace("{distance}", String(sensitivity.boundary_distance_degrees)), 10, clay);
    divisions(doc, l, hora, drekkana);
    divisions(doc, l, saptamsa, dwadashamsa);
    divisions(doc, l, a, b);
    timeline(doc, l, dasha);
    page(t.traditional);
    yogaSection(doc, l, yoga);
    readings(doc, l, snapshot, excerpts);
  }
  const blob = await doc.finish();
  const latest = await readChartSnapshot(config, id, signal);
  requireVerified(latest.is_current_profile_revision && JSON.stringify(latest) === JSON.stringify(snapshot));
  return blob;
}

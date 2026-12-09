"use client";

import { useEffect, useRef, useState } from "react";
import type { ApiClientConfig } from "@/lib/api/client";
import { listChartHistory, readChartSnapshot } from "@/lib/api/charts";
import { compareChartPlacements } from "@/lib/kundali/compare-charts";
import type { ChartView } from "@/lib/kundali/divisional";
import { NAKSHATRA_NE, PLANET_LABELS, ZODIAC_SIGNS } from "@/lib/kundali/constants";
import type { BirthProfile, ChartHistoryItem, ChartHistoryPage, ChartSnapshot, ChartStyle, Locale } from "@/lib/kundali/types";
import workspaceEn from "@/i18n/en.json";
import workspaceNe from "@/i18n/ne.json";
import en from "@/i18n/history.en.json";
import ne from "@/i18n/history.ne.json";
import { KundaliSvgChart } from "./KundaliSvgChart";
import { ChartDownloads } from "./ChartDownloads";
import { ChartViewSelector, DivisionalChart } from "./DivisionalChart";
import { MoonWindowPanel } from "./MoonWindowPanel";
import { PlanetaryTable, dignityMessages } from "./PlanetaryTable";
import { useTransitRequest } from "./TransitCommon";
import { useSnapshotDignity } from "./useSnapshotDignity";

const copy = { en, ne };
export const historyMessages = copy;
const workspace = { en: workspaceEn.userWorkspace, ne: workspaceNe.userWorkspace };
const panel = "min-w-0 space-y-3 rounded border border-[var(--kundali-border)] bg-[var(--kundali-surface)] p-4";
const action = "min-h-11 rounded border border-[var(--kundali-border)] px-3 py-1.5 text-sm font-semibold disabled:opacity-50";

function savedDate(value: string, locale: Locale) {
  return new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));
}

function HistoricalChart({ result, locale, heading, config, showDivisions }: {
  result: ChartSnapshot; locale: Locale; heading: string; config: ApiClientConfig; showDivisions: boolean;
}) {
  const labels = workspace[locale];
  const t = copy[locale];
  const [selected, setSelected] = useState<string | null>(null);
  const [style, setStyle] = useState<ChartStyle>("north");
  const [view, setView] = useState<ChartView>("d1");
  const chartRoot = useRef<HTMLDivElement>(null);
  const chart = result.time_certainty === "unknown" ? null : result.chart;
  const dignity = useSnapshotDignity(chart ? result.snapshot_id : null, config);
  const settings = chart?.settings;
  const engine = result.time_certainty === "unknown" ? result.moon.method : result.chart.engine_version;
  const source = result.time_certainty === "unknown" ? result.moon.ephemeris_source : result.chart.metadata.ephemeris_source;
  const ayanamsha = result.time_certainty === "unknown" ? result.moon.ayanamsha : result.chart.settings.ayanamsha;
  return <article className={panel} aria-label={heading}>
    <h3 className="text-lg font-semibold">{heading}</h3>
    <p>{t[result.time_certainty]} · {result.is_current_profile_revision ? t.current : t.historical}</p>
    <dl className="grid gap-2 text-sm">
      <div><dt className="font-semibold">{t.saved}</dt><dd>{savedDate(result.created_at, locale)}</dd></div>
      <div><dt className="font-semibold">{t.revision}</dt><dd>{result.profile_revision} · {t.schema} {result.schema_version}</dd></div>
      <div><dt className="font-semibold">{t.settings}</dt><dd>{ayanamsha}{settings ? ` · ${settings.node_type} · ${settings.house_system}` : ""}</dd>
        {settings && <dd>{t.dashaYear} {settings.year_days}{settings.preset ? ` · ${settings.preset}` : ""}</dd>}
      </div>
      <div><dt className="font-semibold">{t.provenance}</dt><dd className="break-words">{engine} · {source ?? t.unavailable}</dd></div>
    </dl>
    {result.time_certainty === "approximate" && <p className="text-sm">{t.approximateNote}</p>}
    {showDivisions && <ChartViewSelector locale={locale} view={view} onSelect={setView} />}
    {view !== "d1" && showDivisions ? (
      <DivisionalChart key={view} division={view} snapshotId={result.snapshot_id}
        source={result} config={config} locale={locale} style={style} onStyle={setStyle} historical />
    ) : result.time_certainty === "unknown" ? <>
      <MoonWindowPanel result={result.moon} labels={labels.moonWindow} locale={locale} />
      <p className="text-sm">{dignityMessages[locale].unknown}</p>
    </> : <>
      <div role="group" aria-label={labels.chartSectionTitle} className="flex flex-wrap gap-2">
        <button className={action} type="button" aria-pressed={style === "north"} onClick={() => setStyle("north")}>{labels.northLabel}</button>
        <button className={action} type="button" aria-pressed={style === "south"} onClick={() => setStyle("south")}>{labels.southLabel}</button>
      </div>
      <div ref={chartRoot} className="mx-auto w-full max-w-[25rem]">
        <KundaliSvgChart chart={chart} chartStyle={style} locale={locale}
          unknownTimeMode={false} unavailableReason={null} highlightedFactId={selected} onSelectFact={setSelected}
          labels={{ chartTitle: heading, northLabel: labels.northLabel, southLabel: labels.southLabel,
            unknownTimeNoticeTitle: labels.unknownTimeBannerTitle, unknownTimeNoticeBody: labels.unknownTimeBannerBody,
            unavailableTitle: labels.chartEmpty, houseWord: labels.houseWord, lagnaShort: labels.lagnaShort }} />
      </div>
      <ChartDownloads key={`${style}:${locale}`} chart={result.chart} chartRoot={chartRoot}
        style={style} locale={locale} certainty={result.time_certainty}
        historical={!result.is_current_profile_revision} dignity={dignity} />
      <PlanetaryTable dignity={dignity} chart={chart} locale={locale} unknownTimeMode={false} highlightedFactId={selected}
        onSelectFact={setSelected} labels={{ ...labels, caption: labels.tableCaption, emptyNotice: labels.tableEmptyNotice }} />
    </>}
  </article>;
}

function Comparison({ a, b, locale }: { a: ChartSnapshot; b: ChartSnapshot; locale: Locale }) {
  const t = copy[locale];
  const labels = workspace[locale];
  const angle = new Intl.NumberFormat(locale, { maximumFractionDigits: 8, signDisplay: "exceptZero" });
  if (a.time_certainty === "unknown" || b.time_certainty === "unknown") return <p className={panel}>{t.unknownComparison}</p>;
  return <section className={panel} aria-label={t.changes}>
    <h3 className="font-semibold">{t.changes}</h3>
    <ul className="grid gap-3 lg:grid-cols-2">
      {compareChartPlacements(a, b).map(({ planet, left, right, difference, houseChanged }) => {
        const placement = (fact: typeof left) => fact
          ? `${ZODIAC_SIGNS[fact.sign_index]?.[locale] ?? fact.sign} · ${locale === "ne" ? NAKSHATRA_NE[fact.nakshatra] ?? fact.nakshatra : fact.nakshatra} · ${labels.padaWord} ${fact.pada}`
          : t.unavailable;
        return <li className="rounded border border-[var(--kundali-border)] p-3 text-sm" key={planet}>
          <h4 className="font-semibold">{PLANET_LABELS[planet]?.[locale] ?? planet}</h4>
          <p>{t.difference} · {difference === null ? t.unavailable : difference === 0 ? t.unchanged : `${angle.format(difference)}°`}</p>
          <p className="font-medium">{t.motion}</p>
          <p>{t.a} · {placement(left)}</p><p>{t.b} · {placement(right)}</p>
          <p>{t.houseChange} · {houseChanged === null ? t.unavailable :
            houseChanged ? `${left?.house} → ${right?.house}` : t.unchanged}</p>
        </li>;
      })}
    </ul>
  </section>;
}

export function ChartHistory({ config, profiles, locale }: {
  config: ApiClientConfig; profiles: BirthProfile[]; locale: Locale;
}) {
  const t = copy[locale];
  const { state: list, run: load, clear: clearList } = useTransitRequest<ChartHistoryPage>();
  const { state: opened, run: read, clear: close } = useTransitRequest<ChartSnapshot[]>();
  const [filter, setFilter] = useState("");
  const [offset, setOffset] = useState(0);
  const [selection, setSelection] = useState<ChartHistoryItem[]>([]);
  const [requested, setRequested] = useState<ChartHistoryItem[]>([]);
  const page = list.status === "ready" ? list.value : null;
  useEffect(() => {
    void load(signal => listChartHistory(config, filter || null, offset, signal));
  }, [config, filter, load, offset]);

  function changePage(value: number) {
    if (offset === value) return;
    clearList();
    setOffset(value);
  }

  function open(items: ChartHistoryItem[]) {
    setRequested(items);
    close();
    void read(async signal => {
      const results = await Promise.all(items.map(item => readChartSnapshot(config, item.snapshot_id, signal)));
      if (results.some((result, index) => result.profile_id !== items[index].profile_id)) {
        throw new Error("Saved chart profile changed");
      }
      return results;
    });
  }

  if (opened.status !== "idle") return <div className="space-y-4">
    <button className={action} type="button" onClick={close}>{t.close}</button>
    {opened.status === "pending" && <p role="status">{t.reading}</p>}
    {opened.status === "error" && <div className={panel}><p role="alert">{t.openError}</p>
      <button className={action} type="button" onClick={() => open(requested)}>{t.retry}</button></div>}
    {opened.status === "ready" && <>
      <p className="text-sm">{t.readOnly}</p>
      {opened.value.length === 2 && <section><h2 className="text-xl font-semibold">{t.comparison}</h2><p>{t.comparisonNote}</p></section>}
      <div className={opened.value.length === 2 ? "grid gap-4 xl:grid-cols-2" : ""}>
        {opened.value.map((result, index) => <HistoricalChart key={result.snapshot_id} result={result}
          showDivisions={opened.value.length === 1}
          locale={locale} config={config} heading={opened.value.length === 1 ? t.details : index === 0 ? t.a : t.b} />)}
      </div>
      {opened.value.length === 2 && <Comparison a={opened.value[0]} b={opened.value[1]} locale={locale} />}
    </>}
  </div>;

  return <div className="space-y-4">
    <section className={panel}>
      <label className="flex flex-wrap items-center gap-2 font-semibold">
        {t.profile}
        <select className={action} value={filter} onChange={event => {
          clearList(); setFilter(event.target.value); setOffset(0); setSelection([]);
        }}>
          <option value="">{t.all}</option>
          {profiles.map(profile => <option key={profile.id} value={profile.id}>{profile.label}</option>)}
        </select>
      </label>
      <p className="text-sm">{t.selection} ({selection.length}/2)</p>
      <div className="flex flex-wrap gap-2">
        <button className={action} type="button" onClick={() => open(selection)} disabled={selection.length !== 2}>{t.compare}</button>
        {selection.length > 0 && <button className={action} type="button" onClick={() => setSelection([])}>{t.clear}</button>}
      </div>
    </section>
    {(list.status === "idle" || list.status === "pending") && <p role="status">{t.loading}</p>}
    {list.status === "error" && <div className={panel}><p role="alert">{t.error}</p>
      <button className={action} onClick={() => void load(signal => listChartHistory(config, filter || null, offset, signal))}>{t.retry}</button></div>}
    {page?.items.length === 0 && <p role="status">{t.empty}</p>}
    {page && <ul className="grid gap-3 lg:grid-cols-2">{page.items.map(item => {
      const selected = selection.some(entry => entry.snapshot_id === item.snapshot_id);
      const meta = item.metadata;
      const profile = profiles.find(candidate => candidate.id === item.profile_id);
      return <li key={item.snapshot_id} className={panel}>
        <h2 className="break-words font-semibold">{profile?.label ?? t.profile}</h2>
        <p className="text-sm">{savedDate(item.created_at, locale)} · {t.revision} {item.profile_revision} · {t.schema} {item.schema_version}</p>
        <p className="text-sm">{item.is_current_profile_revision ? t.current : t.historical}{meta ? ` · ${t[meta.time_certainty]}` : ""}</p>
        <p className="break-words text-sm">{meta ? [meta.ayanamsha, meta.node_type, meta.house_system, meta.engine, meta.ephemeris_source].filter(Boolean).join(" · ") : t.unavailable}</p>
        <div className="flex flex-wrap gap-2">
          <button className={action} type="button" onClick={() => open([item])}>{t.open}</button>
          <button className={action} type="button" aria-pressed={selected}
            disabled={!selected && (selection.length === 2 || (selection.length > 0 && selection[0].profile_id !== item.profile_id))}
            onClick={() => setSelection(current => selected ? current.filter(entry => entry.snapshot_id !== item.snapshot_id) : [...current, item])}>
            {selected ? t.unselect : t.select}
          </button>
        </div>
      </li>;
    })}</ul>}
    {page && (page.offset > 0 || page.next_offset !== null) && <div className="flex flex-wrap items-center gap-3">
      <button className={action} type="button" disabled={page.offset === 0} onClick={() => changePage(Math.max(0, page.offset - page.limit))}>{t.previous}</button>
      <span>{t.page} {Math.floor(page.offset / page.limit) + 1}</span>
      <button className={action} type="button" disabled={page.next_offset === null} onClick={() => changePage(page.next_offset ?? offset)}>{t.next}</button>
    </div>}
  </div>;
}

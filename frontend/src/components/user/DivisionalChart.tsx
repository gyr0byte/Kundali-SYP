"use client";

import { useEffect, useState } from "react";
import divisionalEn from "@/i18n/divisional.en.json";
import divisionalNe from "@/i18n/divisional.ne.json";
import en from "@/i18n/en.json";
import ne from "@/i18n/ne.json";
import type { ApiClientConfig } from "@/lib/api/client";
import { readChartDivision } from "@/lib/api/divisional";
import { PLANET_LABELS, ZODIAC_SIGNS } from "@/lib/kundali/constants";
import {
  divisionBodies, divisionMethods,
  type ChartView, type Division, type DivisionalChart as DivisionResult,
  type DivisionalPosition,
} from "@/lib/kundali/divisional";
import type { ChartCalculationResponse, ChartStyle, Locale } from "@/lib/kundali/types";
import { KundaliChartPlaceholder, KundaliSvgChart, type ChartGeometry } from "./KundaliSvgChart";

const messages = { en: divisionalEn, ne: divisionalNe };
const workspace = { en: en.userWorkspace, ne: ne.userWorkspace };
const chartViews: ChartView[] = ["d1", ...(Object.keys(divisionMethods) as Division[])];
const control = "min-h-11 rounded border border-[var(--heritage-control-line)] px-3 py-1.5 text-sm font-semibold text-[var(--heritage-text)] hover:bg-[var(--heritage-neutral-bg)] aria-pressed:bg-[var(--heritage-selected)] aria-pressed:text-[var(--heritage-selected-text)]";

export function ChartViewSelector({ locale, view, onSelect }: {
  locale: Locale; view: ChartView; onSelect: (next: ChartView) => void;
}) {
  const t = messages[locale];
  return (
    <div role="group" aria-label={t.chartType} className="flex flex-wrap gap-2">
      {chartViews.map(option => (
        <button key={option} type="button" aria-pressed={view === option}
          className={control} onClick={() => onSelect(option)}>{t[option]}</button>
      ))}
    </div>
  );
}

export function ChartLayoutSelector({ locale, style, onSelect }: {
  locale: Locale; style: ChartStyle; onSelect: (next: ChartStyle) => void;
}) {
  const t = workspace[locale];
  return (
    <div role="group" aria-label={messages[locale].layout}
      className="workspace-chart-format kundali-segments inline-flex max-w-full flex-wrap">
      {(["north", "south"] as const).map(option => (
        <button key={option} type="button" aria-pressed={style === option}
          className="min-h-11 px-2.5 py-1 font-semibold"
          onClick={() => onSelect(option)}>{option === "north" ? t.northLabel : t.southLabel}</button>
      ))}
    </div>
  );
}

type RequestState = { value: DivisionResult } | { error: true };

export function DivisionalChart({ division, snapshotId, source, config, locale, style, onStyle, historical = false }: {
  division: Division;
  snapshotId: string;
  source: ChartCalculationResponse;
  config: ApiClientConfig;
  locale: Locale;
  style: ChartStyle;
  onStyle: (next: ChartStyle) => void;
  historical?: boolean;
}) {
  const [attempt, setAttempt] = useState(0);
  const [loaded, setLoaded] = useState<{
    division: Division; snapshotId: string; config: ApiClientConfig; source: ChartCalculationResponse; state: RequestState;
  }>();
  const [selected, setSelected] = useState<string | null>(null);
  const t = messages[locale];
  const labels = workspace[locale];
  const title = t[division];
  const state = loaded?.config === config && loaded.source === source &&
    loaded.division === division && loaded.snapshotId === snapshotId ? loaded.state : null;

  useEffect(() => {
    const request = new AbortController();
    const save = (state: RequestState) => {
      if (!request.signal.aborted) setLoaded({ division, snapshotId, config, source, state });
    };
    void readChartDivision(config, snapshotId, division, source, request.signal).then(
      value => save({ value }), () => save({ error: true }),
    );
    return () => request.abort();
  }, [attempt, config, division, snapshotId, source]);

  const value = state && "value" in state ? state.value : null;
  const asc = value?.lagna?.sign_index;
  const geometry: ChartGeometry | null = value && asc != null ? {
    lagna: { sign_index: asc },
    placements: value.placements.flatMap(position =>
      position.sign_index === null || position.house === null ? [] : [{
        id: position.body, planet: divisionBodies[position.body],
        sign_index: position.sign_index, house: position.house,
      }],
    ),
  } : null;
  const Heading = historical ? "h4" : "h2";

  return (
    <div className="workspace-chart-stack">
      <section aria-label={title} data-heritage-surface="dark" className="workspace-chart">
        <div className="workspace-chart-heading">
          <Heading className={historical ? "text-lg font-semibold" : undefined}>{title}</Heading>
          {source.time_certainty !== "unknown" &&
            <ChartLayoutSelector locale={locale} style={style} onSelect={onStyle} />}
        </div>
        <p className="mt-3 text-sm leading-relaxed">{t.guide[division]}</p>
        {source.time_certainty === "approximate" && <p className="mt-3 text-sm">{t.approximate}</p>}
        {!state ? (
          <>
            <p role="status" className="mt-3 text-sm">{t.loading}</p>
            {source.time_certainty !== "unknown" && <div className="workspace-instrument-field" aria-busy="true">
              <KundaliChartPlaceholder chartStyle={style} loading />
            </div>}
          </>
        ) : !value ? (
          <div className="mt-3 space-y-2">
            <p role="alert">{t.loadError}</p>
            <button type="button" className={control} onClick={() => {
              setLoaded(undefined);
              setAttempt(current => current + 1);
            }}>{t.retry}</button>
          </div>
        ) : geometry ? (
          <div className="workspace-instrument-field">
            <KundaliSvgChart geometry={geometry} chartStyle={style} locale={locale}
              unknownTimeMode={false} unavailableReason={null} highlightedFactId={selected}
              onSelectFact={setSelected}
              labels={{
                chartTitle: title, northLabel: labels.northLabel, southLabel: labels.southLabel,
                unknownTimeNoticeTitle: labels.unknownTimeBannerTitle, unknownTimeNoticeBody: labels.unknownTimeBannerBody,
                unavailableTitle: labels.chartEmpty, houseWord: labels.houseWord, lagnaShort: labels.lagnaShort,
              }} />
          </div>
        ) : <p className="mt-3 text-sm">{value.mode === "moon_only" ? t.moonOnly : t.lagnaUnavailable}</p>}
        {value && <p className="mt-2 text-sm" translate="no">{value.method}</p>}
      </section>
      {value && <DivisionPlacements value={value} locale={locale} selected={selected}
        onSelect={geometry ? setSelected : undefined} />}
      {source.time_certainty !== "unknown" && <p className="text-sm">{t.downloads}</p>}
    </div>
  );
}

function DivisionPlacements({ value, locale, selected, onSelect }: {
  value: DivisionResult; locale: Locale; selected: string | null; onSelect?: (id: string) => void;
}) {
  const t = messages[locale];
  const labels = workspace[locale];
  const moonOnly = value.mode === "moon_only";
  const number = new Intl.NumberFormat(locale === "ne" ? "ne-NP" : "en");
  const list = new Intl.ListFormat(locale === "ne" ? "ne-NP" : "en");
  const rows = [
    ...(value.lagna ? [{ id: "f_lagna", name: t.lagna, position: value.lagna, house: value.lagna.sign_index === null ? null : 1 }] : []),
    ...value.placements.map(position => ({
      id: position.body, name: PLANET_LABELS[divisionBodies[position.body]][locale],
      position, house: position.house,
    })),
  ];

  function signText(position: DivisionalPosition) {
    if (position.sign_index !== null) return ZODIAC_SIGNS[position.sign_index][locale];
    const signs = position.possible_signs.map(index => ZODIAC_SIGNS[index][locale]);
    return signs.length ? t.possible.replace("{signs}", list.format(signs)) : t.unavailable;
  }

  return (
    <div className="workspace-placements-table min-w-0 rounded border border-[var(--kundali-border)] bg-[var(--kundali-surface)] p-4">
      <table className="w-full table-fixed border-collapse break-words text-left text-sm">
        <caption className="border-b border-[var(--kundali-border-subtle)] pb-2 text-left font-semibold">
          {t.placements}
        </caption>
        <thead>
          <tr>
            <th scope="col" className="w-[35%] py-2 pr-2">{labels.colBody}</th>
            <th scope="col" className="py-2 pr-2">{labels.colSign}</th>
            {!moonOnly && <th scope="col" className="w-[25%] py-2">{labels.colHouse}</th>}
          </tr>
        </thead>
        <tbody>
          {rows.map(({ id, name, position, house }) => (
            <tr key={id} data-selected={selected === id ? "true" : undefined}
              className="border-t border-[var(--kundali-border-subtle)] data-[selected=true]:bg-[var(--kundali-strip)]">
              <th scope="row" className="py-2 pr-2 align-middle font-medium">
                {onSelect && house !== null ? <button type="button" className="min-h-11 text-left underline underline-offset-4"
                  aria-pressed={selected === id} onClick={() => onSelect(id)}>{name}</button> : name}
              </th>
              <td className="py-2 pr-2 align-middle">
                {signText(position)}
                {position.reason && <p className="mt-1 text-xs">{t[position.reason]}</p>}
              </td>
              {!moonOnly && <td className="py-2 align-middle tabular-nums">
                {house === null ? t.unavailable : number.format(house)}
              </td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

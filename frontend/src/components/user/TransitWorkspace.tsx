"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import type { ApiClientConfig } from "@/lib/api/client";
import {
  defaultIngressDays, maxIngressBodyDays, maxIngressDays, readIngresses, readTransitOverlay,
  readTransitPositions, transitBodies,
  type HouseOverlay, type Ingresses, type TransitBody, type TransitOverlay, type TransitPositions,
} from "@/lib/api/transits";
import type { Locale } from "@/lib/kundali/types";
import { formatReviewNumber } from "@/lib/reviews/format";
import {
  BodyPicker, Conventions, RequestFeedback, TransitTime, bodyLabel, signLabel, useTransitRequest,
  type SavedTransitChart, type TransitMessages,
} from "./TransitCommon";
import { AskAssistant } from "./ContextAssistant";
import { TransitPreferences } from "./TransitAlerts";
import { transitStyles as css } from "./transitStyles";

type Props = { locale: Locale; t: TransitMessages; config: ApiClientConfig; chart: SavedTransitChart | null };
const views = ["positions", "upcoming", "overlay", "alerts"] as const;
const millisPerDay = 86_400_000;

function PositionTable({ data, t, locale }: { data: TransitPositions; t: TransitMessages; locale: Locale }) {
  return <div className={css.results}>
    <p className={css.note}>{t.observed} <TransitTime at={data.at_utc} locale={locale} /></p>
    <Conventions value={data.settings} locale={locale} source={data.ephemeris_source} engine={data.engine_version} t={t} />
    <table role="table" className={`${css.table} kt-positions-table tabular-data`}>
      <caption className="sr-only">{t.positions}</caption>
      <thead role="rowgroup" className="sr-only sm:not-sr-only sm:table-header-group">
        <tr role="row"><th scope="col" role="columnheader">{t.body}</th><th scope="col" role="columnheader">{t.longitude}</th><th scope="col" role="columnheader">{t.sign}</th>
          <th scope="col" role="columnheader">{t.motion}</th><th scope="col" role="columnheader">{t.source}</th></tr>
      </thead>
      <tbody role="rowgroup">{data.positions.map(position => <tr role="row" key={position.body}>
        <th scope="row" role="rowheader">{bodyLabel(position.body, locale)}</th>
        <td role="cell" className="whitespace-nowrap">{new Intl.NumberFormat(locale === "ne" ? "ne-u-nu-deva" : "en", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(position.longitude)}°</td>
        <td role="cell">{signLabel(position.sign_index, locale)}</td>
        <td role="cell"><span className={`${css.pill} whitespace-nowrap ${css[position.motion] ?? ""}`}>{t.motions[position.motion]}</span></td>
        <td role="cell" className="max-sm:col-span-2 max-sm:text-xs max-sm:text-[var(--kundali-muted)]">{t.sources[position.ephemeris_source]}</td>
      </tr>)}</tbody>
    </table>
  </div>;
}

function IngressTable({ data, locale, t }: { data: Ingresses; locale: Locale; t: TransitMessages }) {
  const events = [...data.events].sort((a, b) => Date.parse(a.at_utc) - Date.parse(b.at_utc));
  const start = Date.parse(data.start_utc);
  const duration = Date.parse(data.end_utc_exclusive) - start;
  return <div className={css.results}>
    <p className={css.note}>{t.window} <TransitTime at={data.start_utc} locale={locale} /> – <TransitTime at={data.end_utc_exclusive} locale={locale} /> ({t.exclusive})</p>
    <Conventions value={data.settings} locale={locale} engine={data.engine_version} t={t} />
    {Object.entries(data.ephemeris_sources).length > 0 && <p className={css.note}>
      {Object.entries(data.ephemeris_sources).map(([body, source]) => `${bodyLabel(body as TransitBody, locale)} · ${t.sources[source]}`).join(" / ")}
    </p>}
    {events.length === 0 ? <p role="status" className={css.note}>{t.noIngresses}</p> : <>
      <div className="workspace-ingress-track" aria-hidden="true">
        {events.map(event => <i key={event.event_id}
          style={{ insetInlineStart: (Date.parse(event.at_utc) - start) / duration * 100 + "%" }} />)}
      </div>
      <table className={css.table}><caption className="sr-only">{t.upcoming}</caption>
        <thead><tr><th scope="col">{t.eventTime}</th><th scope="col">{t.body}</th><th scope="col">{t.from} / {t.to}</th><th scope="col">{t.motion}</th></tr></thead>
        <tbody>{events.map(event => <tr key={event.event_id}>
          <td><TransitTime at={event.at_utc} locale={locale} /><br />
            <AskAssistant locale={locale} label={[bodyLabel(event.body, locale), t.events.ingress, event.at_utc].join(" · ")}
              selection={{ kind: "ingress", start: data.start_utc, end: data.end_utc_exclusive,
                body: event.body, eventId: event.event_id }} /></td><th scope="row">{bodyLabel(event.body, locale)}</th>
          <td>{signLabel(event.from_sign_index, locale)} → {signLabel(event.to_sign_index, locale)}</td>
          <td><span className={`${css.pill} ${css[event.direction] ?? ""}`}>{t.motions[event.direction]}</span></td>
        </tr>)}</tbody>
      </table>
    </>}
  </div>;
}

function Reference({ heading, data, locale, t }: { heading: string; data: HouseOverlay; locale: Locale; t: TransitMessages }) {
  return <section aria-label={heading}>
    <h3>{heading}</h3><p><span className={`${css.pill} ${css[data.status] ?? ""}`}>{t.states[data.status]}</span></p>
    {data.status !== "established" && <p className={css.note}>{data.status === "conditional" ? t.conditionalNote : t.unavailableNote}</p>}
    {data.possibilities.map(option => <table className={`${css.table} ${css.results}`} key={option.reference_sign_index}>
      <caption>{t.reference} · {signLabel(option.reference_sign_index, locale)}</caption>
      <thead><tr><th scope="col">{t.body}</th><th scope="col">{t.house}</th></tr></thead>
      <tbody>{option.houses.map(item => <tr key={item.body}><th scope="row">{bodyLabel(item.body, locale)}</th>
        <td className="tabular-data">{formatReviewNumber(item.house, locale)}</td></tr>)}</tbody>
    </table>)}
  </section>;
}

export function TransitWorkspace({ locale, t, config, chart }: Props) {
  const [view, setView] = useState<typeof views[number]>("positions");
  const [evaluation, setEvaluation] = useState("");
  const [startDate, setStartDate] = useState("");
  const [days, setDays] = useState(String(defaultIngressDays));
  const [bodies, setBodies] = useState<TransitBody[]>([...transitBodies]);
  const [selectedChart, setSelectedChart] = useState(chart?.id ?? "");
  const [validation, setValidation] = useState<"invalidTime" | "invalidRange" | "anyBody" | null>(null);
  const positions = useTransitRequest<TransitPositions>();
  const ingresses = useTransitRequest<Ingresses>();
  const overlays = useTransitRequest<TransitOverlay>();
  const ingressQuery = useRef<URLSearchParams | null>(null);
  const positionTime = useRef<string | undefined>(undefined);
  const overlayTime = useRef<string | undefined>(undefined);
  const { run: runPositions } = positions;
  const loadCurrent = useCallback(() => {
    positionTime.current = undefined;
    return runPositions(signal => readTransitPositions(config, undefined, signal));
  }, [config, runPositions]);

  useEffect(() => {
    let cancelled = false;
    queueMicrotask(() => {
      if (cancelled) return;
      if (window.location.hash === "#alert-preferences") setView("alerts");
      else void loadCurrent();
    });
    return () => { cancelled = true; };
  }, [loadCurrent]);

  const maxDays = bodies.length ? Math.min(maxIngressDays, Math.floor(maxIngressBodyDays / bodies.length)) : 0;
  const overlay = overlays.state.status === "ready" && overlays.state.value.snapshot.snapshot_id === selectedChart ? overlays.state.value : null;
  const eligibleChart = chart && overlay?.snapshot.is_current_profile_revision &&
    (overlay.lagna.status === "established" || overlay.natal_moon.status === "established") ? chart.id : null;

  function switchView(next: typeof views[number]) {
    if (next === view) return;
    if (positions.state.status === "pending") positions.clear();
    if (ingresses.state.status === "pending") ingresses.clear();
    if (overlays.state.status === "pending") overlays.clear();
    setValidation(null);
    setView(next);
  }

  function evaluationChanged(value: string) {
    setEvaluation(value);
    setValidation(null);
    if (positions.state.status === "pending") positions.clear();
    if (overlays.state.status === "pending") overlays.clear();
  }

  function evaluate(event: FormEvent, mode: "positions" | "overlay") {
    event.preventDefault();
    const parsed = evaluation ? new Date(`${evaluation}Z`) : null;
    if (parsed && !Number.isFinite(parsed.getTime())) { setValidation("invalidTime"); return; }
    setValidation(null);
    const at = parsed?.toISOString();
    if (mode === "positions") {
      positionTime.current = at;
      void positions.run(signal => readTransitPositions(config, at, signal));
    } else if (selectedChart) {
      overlayTime.current = at;
      void overlays.run(signal => readTransitOverlay(config, selectedChart, at, signal));
    }
  }

  function ingressChanged() {
    setValidation(null);
    ingressQuery.current = null;
    if (ingresses.state.status !== "idle") ingresses.clear();
  }

  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const startField = event.currentTarget.elements.namedItem("start");
    if (startField instanceof HTMLInputElement && startField.validity.badInput) {
      setValidation("invalidRange"); return;
    }
    if (!bodies.length) { setValidation("anyBody"); return; }
    const length = Number(days);
    const start = startDate ? new Date(`${startDate}T00:00:00Z`) : new Date();
    const end = new Date(start.getTime() + length * millisPerDay);
    if (!Number.isInteger(length) || length < 1 || length > maxDays ||
      !Number.isFinite(start.getTime()) || !Number.isFinite(end.getTime()) || end.getUTCFullYear() > 9999) {
      setValidation("invalidRange"); return;
    }
    setValidation(null);
    const query = new URLSearchParams({ planets: bodies.join(",") });
    if (startDate || length !== defaultIngressDays) {
      query.set("start", start.toISOString());
      query.set("end", end.toISOString());
    }
    ingressQuery.current = query;
    void ingresses.run(signal => readIngresses(config, query, signal));
  }

  return <div className={css.workspace}>
    <div className={css.navigation} role="group" aria-label={t.title}>
      {views.map(value => <button type="button" key={value} className={css.action} aria-pressed={view === value}
        onClick={() => switchView(value)}>{t[value]}</button>)}
    </div>
    {view === "positions" && <section className={`${css.sheet} ${css.section}`} aria-label={t.positions}>
      <h2>{t.positions}</h2>
      <form className={css.controls} onSubmit={event => evaluate(event, "positions")}>
        <label className={css.field}>{t.evaluation}<input name="evaluated-at" type="datetime-local" value={evaluation} aria-describedby="positions-date-format"
          onChange={event => evaluationChanged(event.target.value)} /></label>
        <button className={css.primary} disabled={positions.busy}>{t.evaluate}</button>
        <button className={css.action} type="button" disabled={positions.busy}
          onClick={() => { setEvaluation(""); setValidation(null); void loadCurrent(); }}>{t.now}</button>
      </form>
      <p id="positions-date-format" className={css.note}>{t.evaluationFormat}</p>
      {validation && <p role="alert" className={css.error}>{t[validation]}</p>}
      <RequestFeedback state={positions.state} t={t} blocked={positions.blocked}
        retry={() => void positions.run(signal => readTransitPositions(config, positionTime.current, signal))} />
      {positions.state.status === "ready" && <PositionTable data={positions.state.value} locale={locale} t={t} />}
    </section>}
    {view === "upcoming" && <section className={`${css.sheet} ${css.section}`} aria-label={t.upcoming}>
      <h2>{t.upcoming}</h2><p className={css.note}>{t.ingressOnly}</p>
      <form onSubmit={search} noValidate>
        <BodyPicker selected={bodies} change={value => { setBodies(value); ingressChanged(); }} locale={locale} t={t} />
        <div className={css.controls}>
          <label className={css.field}>{t.start}<input type="date" name="start" value={startDate} aria-describedby="ingress-date-format" onChange={event => { setStartDate(event.target.value); ingressChanged(); }} /></label>
          <label className={css.field}>{t.days}<input className={css.number} type="number" name="days" min={1} max={maxDays} value={days}
            onChange={event => { setDays(event.target.value); ingressChanged(); }} aria-describedby="ingress-limit" /></label>
          <button className={css.primary} disabled={ingresses.busy}>{t.search}</button>
        </div>
        <p id="ingress-date-format" className={css.note}>{t.startFormat}</p>
        <p id="ingress-limit" className={css.note}>{t.maximum} <span className="tabular-data">{formatReviewNumber(maxDays, locale)}</span></p>
      </form>
      {validation && <p role="alert" className={css.error}>{t[validation]}</p>}
      <RequestFeedback state={ingresses.state} t={t} blocked={ingresses.blocked} retry={() => {
        const query = ingressQuery.current;
        if (query) void ingresses.run(signal => readIngresses(config, query, signal));
      }} />
      {ingresses.state.status === "idle" && !validation && <p className={css.note}>{t.searchPrompt}</p>}
      {ingresses.state.status === "ready" && <IngressTable data={ingresses.state.value} t={t} locale={locale} />}
    </section>}
    {view === "overlay" && <section className={`${css.sheet} ${css.section}`} aria-label={t.overlay}>
      <h2>{t.overlay}</h2>
      {chart ? <>
        <p className={css.note}>{t.chartIntro}</p>
        <form className={css.controls} onSubmit={event => evaluate(event, "overlay")}>
          <div className={css.field}><label htmlFor="transit-snapshot">{t.savedChart}</label><select id="transit-snapshot" name="snapshot" value={selectedChart}
            onChange={event => { overlays.clear(); setSelectedChart(event.target.value); }}>
            <option value="">{t.none}</option><option value={chart.id}>{chart.label}</option>
          </select></div>
          <label className={css.field}>{t.evaluation}<input name="overlay-at" type="datetime-local" value={evaluation} aria-describedby="overlay-date-format"
            onChange={event => evaluationChanged(event.target.value)} /></label>
          <button className={css.primary} disabled={overlays.busy || !selectedChart}>{t.loadOverlay}</button>
        </form>
        <p id="overlay-date-format" className={css.note}>{t.evaluationFormat}</p>
      </> : <p className={css.note}>{t.noChart} <Link href="/user">{t.chartWorkspace}</Link></p>}
      {validation && <p role="alert" className={css.error}>{t[validation]}</p>}
      <RequestFeedback state={overlays.state} t={t} blocked={overlays.blocked} retry={selectedChart ? () =>
        void overlays.run(signal => readTransitOverlay(config, selectedChart, overlayTime.current, signal)) : undefined} />
      {overlay && <OverlayResults overlay={overlay} locale={locale} t={t} />}
    </section>}
    {view === "alerts" && <TransitPreferences locale={locale} t={t} config={config} chart={chart}
      eligibleChart={eligibleChart} inspectChart={() => switchView("overlay")} />}
  </div>;
}

export function OverlayResults({ overlay, locale, t }: { overlay: TransitOverlay; locale: Locale; t: TransitMessages }) {
  return <div className={css.results}>
    <p className={css.metadata}><span className={`${css.pill} ${overlay.snapshot.is_current_profile_revision ? css.established : css.conditional}`}>
      {overlay.snapshot.is_current_profile_revision ? t.current : t.historical}</span>
      <span>{t.revision} <span className="tabular-data">{formatReviewNumber(overlay.snapshot.profile_revision, locale)}</span></span>
      <span>{t.certainty[overlay.snapshot.time_certainty]}</span><span>{t.wholeSign}</span></p>
    <p className={css.note}>{t.observed} <TransitTime at={overlay.at_utc} locale={locale} /></p>
    <Conventions value={overlay.settings} locale={locale} source={overlay.ephemeris_source} engine={overlay.engine_version} t={t} />
    <p className={css.metadata}>
      <span>{t.savedChart} · {t.sources[overlay.snapshot.ephemeris_source ?? "unknown"]}</span>
      {overlay.snapshot.natal_engine_version && <span>{t.engine} <span className="tabular-data">{overlay.snapshot.natal_engine_version}</span></span>}
      {overlay.snapshot.moon_window_method && <span className="tabular-data">{overlay.snapshot.moon_window_method}</span>}
    </p>
    {overlay.lagna_boundary_sensitive && <p className={css.note}>{t.lagnaBoundary}</p>}
    {overlay.node_type_source === "transit_default" && <p className={css.note}>{t.nodeDefault}</p>}
    <div className={`${css.overlays} ${css.results}`}>
      <Reference heading={t.lagna} data={overlay.lagna} locale={locale} t={t} />
      <Reference heading={t.moon} data={overlay.natal_moon} locale={locale} t={t} />
    </div>
  </div>;
}

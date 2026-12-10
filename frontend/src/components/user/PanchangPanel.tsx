"use client";

import { useEffect, useState } from "react";
import type { AuthSessionContextValue } from "@/components/auth/AuthSessionProvider";
import { ApiClientError, resolveApiBaseUrl } from "@/lib/api/client";
import {
  readDailyPanchang, readPanchangAvailability, type DailyPanchang, type PanchangDay,
  type PanchangHorizon, type PanchangInput, type PanchangPoint, type PanchangStamp,
} from "@/lib/api/panchang";
import { createScopedAuthConfig } from "@/lib/api/reviews";
import type { Locale } from "@/lib/kundali/types";
import { panchangMessages, panchangValueLabel } from "./panchangMessages";
import { transitStyles as css } from "./transitStyles";
import { useTransitRequest } from "./TransitCommon";

type Session = Pick<AuthSessionContextValue, "getSnapshot" | "getAccessToken" | "onUnauthorizedRefresh">;
type Draft = Omit<PanchangInput, "latitude" | "longitude"> & { latitude: string; longitude: string };
type Copy = (typeof panchangMessages)[Locale];
const empty: Draft = { calendar: "AD", date: "", timezone: "", latitude: "", longitude: "" };
const limbs = ["tithi", "nakshatra", "yoga", "karana"] as const;

function isLoopback(value: string) {
  const url = new URL(value);
  return ["http:", "https:"].includes(url.protocol) && ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname);
}

export function usePanchangDemo(session: Session | null, ownerId: string | undefined, apiBaseUrl?: string) {
  const { getSnapshot, getAccessToken, onUnauthorizedRefresh } = session ?? {};
  const [checked, setChecked] = useState<{ scope: string; enabled: boolean }>();
  const scope = ownerId ? JSON.stringify([ownerId, apiBaseUrl]) : null;
  useEffect(() => {
    if (!scope || !ownerId || !getSnapshot || !getAccessToken || !onUnauthorizedRefresh) return;
    const request = new AbortController();
    const check = async () => {
      try {
        if (!isLoopback(window.location.origin) || !isLoopback(resolveApiBaseUrl(apiBaseUrl))) return false;
        const config = createScopedAuthConfig({ getSnapshot, getAccessToken, onUnauthorizedRefresh }, ownerId,
          request.signal, { baseUrl: apiBaseUrl });
        return await readPanchangAvailability(config, request.signal);
      } catch {
        return false;
      }
    };
    void check().then(enabled => { if (!request.signal.aborted) setChecked({ scope, enabled }); });
    return () => request.abort();
  }, [scope, ownerId, apiBaseUrl, getSnapshot, getAccessToken, onUnauthorizedRefresh]);
  if (!scope) return "disabled";
  if (checked?.scope !== scope) return "checking";
  return checked.enabled ? "enabled" : "disabled";
}

function Stamp({ time, t }: { time: PanchangStamp; t: Copy }) {
  return <time dateTime={time.utc} className="block break-words tabular-nums" dir="ltr">
    <span className="block">{t.local} {time.local.replace("T", " ")}</span>
    <span className="block text-sm">{t.utc} {time.utc.replace("T", " ").replace(/Z$/, "")}</span>
  </time>;
}

function Horizon({ value, t }: { value: PanchangHorizon; t: Copy }) {
  if (value.status === "candidate") return <>{value.events.map(event => <Stamp key={event.utc} time={event} t={t} />)}</>;
  if (value.reason === "no_event_in_span" || value.reason === "native_no_crossing") return <p>{t.horizonAbsent}</p>;
  return <p>{value.reason === "civil_boundary_uncertain" ? t.horizonUncertain : t.horizonError}</p>;
}

function Elements({ point, locale, title }: { point: PanchangPoint; locale: Locale; title: string }) {
  const t = panchangMessages[locale];
  return <section className={`${css.section} min-w-0`}>
    <h3 className="mb-2 font-semibold">{title}</h3>
    <Stamp time={point.time} t={t} />
    <dl className="mt-3 grid grid-cols-[minmax(0,2fr)_minmax(0,3fr)] gap-x-3 gap-y-2 text-sm">
      <dt className="font-semibold">{t.vara}</dt><dd>{t.weekdays[point.vara - 1]}</dd>
      {limbs.map(limb => {
        const value = point[limb];
        return <div className="contents" key={limb}>
          <dt className="font-semibold">{t.limbs[limb]}</dt>
          <dd>{value ? panchangValueLabel(limb, value, locale) : t.uncertain}</dd>
        </div>;
      })}
    </dl>
  </section>;
}

function Results({ value, locale }: { value: DailyPanchang; locale: Locale }) {
  const t = panchangMessages[locale];
  const p = value.provenance;
  return <div className="grid min-w-0 gap-4">
    <section className={`${css.sheet} ${css.section}`}>
      <h2 className="text-lg font-semibold">{t.horizon}</h2>
      <p className="mt-1 text-sm">{value.day.ad} AD{value.day.bs ? ` · ${value.day.bs} BS` : ""} · {value.timezone}</p>
      <dl className="mt-3 grid gap-3 sm:grid-cols-2">
        <div><dt className="font-semibold">{t.sunrise}</dt><dd><Horizon value={value.sunrise} t={t} /></dd></div>
        <div><dt className="font-semibold">{t.sunset}</dt><dd><Horizon value={value.sunset} t={t} /></dd></div>
      </dl>
      <p className={`${css.note} mt-3`}>{t.horizonNote}</p>
    </section>
    <section className={css.sheet}>
      <div className="grid gap-2 sm:grid-cols-2">
        {value.at_sunrise ? <Elements point={value.at_sunrise} locale={locale} title={t.atSunrise} /> :
          <div className={css.section}><h3 className="font-semibold">{t.atSunrise}</h3><p>{t.noSunrisePoint}</p></div>}
        <Elements point={value.reference} locale={locale} title={t.reference} />
      </div>
      <p className={`${css.note} px-4 pb-4`}>{t.referenceNote} {t.pointNote}</p>
    </section>
    <section className={`${css.sheet} ${css.section}`}>
      <h2 className="text-lg font-semibold">{t.transitions}</h2>
      <p className={`${css.note} mt-2`}>{t.transitionNote}</p>
      {value.boundary_uncertain && <p className="mt-2">{t.boundary}</p>}
      {value.ordering_uncertain && <p className="mt-2">{t.order}</p>}
      {value.transition_status === "unavailable" ? <p className="mt-3">{t.scanUnavailable}</p> :
        value.transitions.length === 0 ? <p className="mt-3">{t.noTransitions}</p> :
          <ol className="mt-3 grid gap-2">
            {value.transitions.map(event => <li key={`${event.bracket[0].utc}:${event.changes[0].limb}`}
              className="grid min-w-0 gap-2 border-t border-[var(--kundali-border)] pt-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
              <p className="text-sm font-semibold">{event.changes.map(({ limb, incoming }) =>
                <span className="block" key={limb}>{t.limbs[limb]} → {panchangValueLabel(limb, incoming, locale)}</span>)}</p>
              <details><summary className="cursor-pointer text-sm">{t.timeBracket} {event.bracket[0].local.slice(11, 19)}</summary>
                {event.bracket.map(time => <Stamp key={time.utc} time={time} t={t} />)}
              </details>
            </li>)}
          </ol>}
    </section>
    <details className={`${css.sheet} ${css.section} break-words`}>
      <summary className="cursor-pointer font-semibold">{t.methodology}</summary>
      <dl className="mt-3 grid min-w-0 gap-2 text-sm">
        <div><dt className="font-semibold">{t.models}</dt><dd className="break-all">{value.methodology} · {p.horizon_method} · {p.transition_method}</dd></div>
        <div><dt className="font-semibold">{t.versions}</dt><dd>{p.native_version} · {p.binding_version} · {p.ephemeris_release} · Lahiri</dd></div>
        <div><dt className="font-semibold">{t.dateSource}</dt><dd>{p.tzdata_version} · {p.bs_calendar} · {p.time_basis}</dd></div>
        <div><dt className="font-semibold">{t.grid}</dt><dd>{p.grid_seconds}</dd></div>
        <div><dt className="font-semibold">{t.root}</dt><dd>{p.root_bracket_seconds}</dd></div>
        <div><dt className="font-semibold">{t.files}</dt>{p.file_sha256.map(([name, hash]) =>
          <dd className="break-all" key={name}>{name} {hash}</dd>)}</div>
      </dl>
    </details>
  </div>;
}

function errorMessage(error: unknown, t: Copy) {
  if (!(error instanceof ApiClientError)) return t.error;
  if (error.status === 401 || error.status === 403) return t.authError;
  if (error.status === 429 || error.responseCode === "busy") return t.busy;
  if (error.responseCode === "source_unavailable") return t.sourceError;
  if (error.responseCode === "invalid_timezone") return t.zoneError;
  if (error.responseCode === "nonexistent_local_date") return t.skippedDate;
  return error.status === 422 ? t.dateError : t.error;
}

export function PanchangPanel({ session, ownerId, locale, apiBaseUrl }: {
  session: Session; ownerId: string; locale: Locale; apiBaseUrl?: string;
}) {
  const [draft, setDraft] = useState(empty);
  const [formError, setFormError] = useState(false);
  const { state, run, clear, busy } = useTransitRequest<DailyPanchang>();
  const t = panchangMessages[locale];
  const result = state.status === "ready" ? state.value : null;
  const update = (patch: Partial<Draft>) => {
    setDraft(current => ({ ...current, ...patch }));
    clear();
    setFormError(false);
  };

  function calculate(input: Draft) {
    const latitude = Number(input.latitude), longitude = Number(input.longitude);
    if (!input.latitude.trim() || !input.longitude.trim() || !Number.isFinite(latitude) ||
        !Number.isFinite(longitude) || Math.abs(latitude) > 90 || Math.abs(longitude) > 180) {
      setFormError(true);
      return;
    }
    setFormError(false);
    const body: PanchangInput = { ...input, latitude, longitude, timezone: input.timezone.trim() };
    void run(signal => readDailyPanchang(createScopedAuthConfig(session, ownerId, signal, { baseUrl: apiBaseUrl }), body, signal));
  }

  const dateInCalendar = (day: PanchangDay | null | undefined, calendar: Draft["calendar"]) =>
    calendar === "AD" ? day?.ad : day?.bs;
  const previous = dateInCalendar(result?.previous, draft.calendar), next = dateInCalendar(result?.next, draft.calendar);
  const navigate = (date: string | null | undefined) => {
    if (!date) return;
    const input = { ...draft, date };
    update(input);
    calculate(input);
  };

  return <div className={`${css.workspace} grid gap-4`} lang={locale}>
    <p className={css.note}>{t.demo}</p>
    <form className={`${css.sheet} ${css.section} grid gap-3`} onSubmit={event => { event.preventDefault(); calculate(draft); }}>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className={css.field}>{t.calendar}<select value={draft.calendar} onChange={event => {
          const calendar = event.target.value as Draft["calendar"];
          update({ calendar, date: dateInCalendar(result?.day, calendar) ?? "" });
        }}><option value="AD">{t.ad}</option><option value="BS">{t.bs}</option></select></label>
        <label className={css.field}>{t.date}<input required maxLength={10} placeholder="YYYY-MM-DD" value={draft.date}
          onChange={event => update({ date: event.target.value })} /></label>
      </div>
      <fieldset className={css.fieldset}>
        <legend>{t.place}</legend>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className={css.field}>{t.lat}<input type="number" required min={-90} max={90} step="any" value={draft.latitude}
            onChange={event => update({ latitude: event.target.value })} /></label>
          <label className={css.field}>{t.lon}<input type="number" required min={-180} max={180} step="any" value={draft.longitude}
            onChange={event => update({ longitude: event.target.value })} /></label>
          <label className={`${css.field} sm:col-span-2`}>{t.zone}<input required maxLength={80} placeholder="Asia/Kathmandu"
            value={draft.timezone} spellCheck={false} autoCapitalize="none" onChange={event => update({ timezone: event.target.value })} /></label>
        </div>
        <button className={`${css.action} mt-3`} type="button"
          onClick={() => update({ latitude: "27.7172", longitude: "85.3240", timezone: "Asia/Kathmandu" })}>{t.sample}</button>
      </fieldset>
      <div className="flex flex-wrap gap-2">
        <button className={css.primary} type="submit" disabled={busy}>{t.calculate}</button>
        <button className={css.action} type="button" disabled={!previous || busy} onClick={() => navigate(previous)}>{t.previous}</button>
        <button className={css.action} type="button" disabled={!next || busy} onClick={() => navigate(next)}>{t.next}</button>
      </div>
      {formError && <p role="alert" className={css.error}>{t.coordinateError}</p>}
      {state.status === "pending" && <p role="status">{t.loading}</p>}
      {state.status === "error" && <p role="alert" className={css.error}>{errorMessage(state.error, t)}</p>}
    </form>
    <div aria-live="polite">{result && <Results value={result} locale={locale} />}</div>
  </div>;
}

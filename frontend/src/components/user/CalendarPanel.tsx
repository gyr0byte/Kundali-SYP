"use client";

import { PlusNote, usePlusAccess } from "../Membership";

import Link from "next/link";
import { useEffect, useState } from "react";
import type { AuthSessionContextValue } from "@/components/auth/AuthSessionProvider";
import { NEPALI_MONTHS, toDevanagariDigits } from "@/lib/reviews/format";
import { listChartHistory } from "@/lib/api/charts";
import { readMonth, type LocalEvent } from "@/lib/api/calendar";
import { readDailyPanchang, type PanchangInput } from "@/lib/api/panchang";
import { createScopedAuthConfig } from "@/lib/api/reviews";
import { alertEventTypes, readTransitOverlay, transitBodies } from "@/lib/api/transits";
import { focusIndex, normalizeJump, shiftMonth, todayIn } from "@/lib/kundali/calendar";
import type { BirthProfile, Locale } from "@/lib/kundali/types";
import { Results, errorMessage } from "./PanchangPanel";
import { panchangMessages, panchangValueLabel } from "./panchangMessages";
import { bodyLabel, signLabel, transitMessages, RequestFeedback, useTransitRequest, type SavedTransitChart } from "./TransitCommon";
import { AskAssistant } from "./ContextAssistant";
import { OverlayResults } from "./TransitWorkspace";
import { useCalendarQuery } from "./useCalendarQuery";


const reference = { latitude: "27.7172", longitude: "85.3240", timezone: "Asia/Kathmandu" };
const copy = {
  en: {
    today: "Today", previous: "Previous month", next: "Next month", jump: "Go", apply: "Apply location",
    everything: "All events", everyone: "All planets", empty: "No matching transits on this date.",
    missing: "Transit data unavailable.", station: "Station", month: "Loading calendar…",
    months: "Baisakh Jestha Asar Shrawan Bhadra Ashwin Kartik Mangsir Poush Magh Falgun Chaitra",
    days: "Sun Mon Tue Wed Thu Fri Sat", reference: "Kathmandu reference", edit: "Change location",
    noBs: "BS conversion unavailable for this date.", calendar: "Panchang and transits",
  },
  ne: {
    today: "आज", previous: "अघिल्लो महिना", next: "अर्को महिना", jump: "जानुहोस्", apply: "स्थान लागू गर्नुहोस्",
    everything: "सबै घटना", everyone: "सबै ग्रह", empty: "यस मितिमा छानिएको गोचर छैन।",
    missing: "गोचर विवरण उपलब्ध छैन।", station: "गति परिवर्तन", month: "पात्रो खुल्दै छ…",
    months: "वैशाख जेठ असार साउन भदौ असोज कात्तिक मंसिर पुस माघ फागुन चैत",
    days: "आइत सोम मङ्गल बुध बिही शुक्र शनि", reference: "काठमाडौं सन्दर्भ", edit: "स्थान बदल्नुहोस्",
    noBs: "यस मितिको वि.सं. रूपान्तरण उपलब्ध छैन।", calendar: "पञ्चाङ्ग र गोचर",
  },
};

type Props = {
  session: Pick<AuthSessionContextValue, "getSnapshot" | "getAccessToken" | "onUnauthorizedRefresh">;
  ownerId: string; locale: Locale; apiBaseUrl?: string; profiles: readonly BirthProfile[];
};
type Mode = PanchangInput["calendar"];

type EventProps = Props & { monthInput: Pick<PanchangInput, "calendar" | "date" | "timezone">; event: LocalEvent; chart: SavedTransitChart | null };

function EventOverlay({ event, chart, session, ownerId, apiBaseUrl, locale }: EventProps) {
  const t = transitMessages[locale];
  const overlay = useTransitRequest<Awaited<ReturnType<typeof readTransitOverlay>>>();
  return <>
      {chart ? <button className="kt-action" disabled={overlay.busy} onClick={() => void overlay.run(async signal => {
        const value = await readTransitOverlay(createScopedAuthConfig(session, ownerId, signal, { baseUrl: apiBaseUrl }), chart.id, event.at_utc, signal);
        if (!value.snapshot.is_current_profile_revision || value.settings.ayanamsha !== "lahiri" ||
            value.settings.node_type !== "mean" || Date.parse(value.at_utc) !== Date.parse(event.at_utc)) {
          throw new Error("Incompatible chart");
        }
        return value;
      })}>
        {t.overlay} · {chart.label}</button> : <Link href="/user">{t.chartWorkspace}</Link>}
      <RequestFeedback state={overlay.state} t={t} blocked={overlay.blocked} />
      {overlay.state.status === "ready" && <OverlayResults overlay={overlay.state.value} locale={locale} t={t} />}
  </>;
}

function EventDetail(props: EventProps) {
  const { event, chart, locale } = props;
  const t = transitMessages[locale];
  const ingress = event.event_type === "ingress";
  return <article className="kc-event">
    <strong><i data-station={!ingress} /> {bodyLabel(event.body, locale)} · {t.events[event.event_type]}</strong>
    <p><time dateTime={event.at_utc}>{event.local.slice(11, 19)}</time> · {ingress && <>{signLabel(event.from_sign, locale)} → </>}
      {signLabel(event.to_sign, locale)} · {t.motions[event.direction]}</p>
    <AskAssistant locale={locale} label={[bodyLabel(event.body, locale), t.events[event.event_type],
      event.local.slice(0, 19).replace("T", " "), props.monthInput.timezone, chart?.label].filter(Boolean).join(" · ")}
      selection={{ kind: "event", month: props.monthInput, overlay: chart?.id,
        event: { at_utc: event.at_utc, body: event.body, event_type: event.event_type } }} />
    <details><summary>{t.types}</summary>
      <p>{event.at_utc} · {t.sources[event.source]}</p>
      <EventOverlay key={chart?.id} {...props} />
    </details>
  </article>;
}

export function PanchangPanel(props: Props) {
  const { session, ownerId, locale, apiBaseUrl, profiles } = props;
  const t = panchangMessages[locale], c = copy[locale], tr = transitMessages[locale];
  const [location, setLocation] = useState(reference);
  const [draft, setDraft] = useState(reference);
  const [locationError, setLocationError] = useState(false);
  const [mode, setMode] = useState<Mode>("AD");
  const [date, setDate] = useState(() => todayIn(reference.timezone));
  const [jump, setJump] = useState(date);
  const [invalid, setInvalid] = useState(false);
  const [body, setBody] = useState("");
  const [category, setCategory] = useState("");
  const [clock, setClock] = useState(() => new Date());
  useEffect(() => {
    const timer = setInterval(() => setClock(new Date()), 30000);
    return () => clearInterval(timer);
  }, []);
  const { timezone } = location;
  const today = todayIn(timezone, clock);
  const ad = mode === "AD";
  const field = ad ? "ad" : "bs";
  const number = (n: number) => locale === "ne" ? toDevanagariDigits(String(n)) : String(n);
  const first = date.slice(0, 7) + "-01";
  const config = (signal: AbortSignal) => createScopedAuthConfig(session, ownerId, signal, { baseUrl: apiBaseUrl });
  const [profileId, setProfileId] = useState("");
  const owned = profiles.filter(p => p.owner_id === ownerId && !p.is_synthetic_sample);
  const profile = owned.find(p => p.id === profileId);
  const history = useCalendarQuery(profile ? JSON.stringify([profile.id, profile.updated_at]) : null, async signal => {
    let offset: number | null = 0;
    while (offset !== null) {
      const page = await listChartHistory(config(signal), profileId, offset, signal);
      const match = page.items.find(item => item.profile_id === profileId && item.is_current_profile_revision &&
        item.metadata?.ayanamsha === "lahiri" && (item.metadata.node_type ?? "mean") === "mean");
      if (match) return match;
      if (page.next_offset !== null && page.next_offset <= offset) throw new Error("Invalid history page");
      offset = page.next_offset;
    }
    return null;
  });
  const chart = profile && history.data?.metadata ? {
    id: history.data.snapshot_id, label: profile.label, certainty: history.data.metadata.time_certainty,
  } : null;
  const plus = usePlusAccess();
  const month = useCalendarQuery(plus ? JSON.stringify([mode, first, timezone]) : null, signal =>
    readMonth(config(signal), { calendar: mode, date: first, timezone }, signal));
  const days = month.data?.days ?? [];
  const day = days.find(day => day[field] === date);
  const daily = useCalendarQuery(!plus || day ? JSON.stringify([mode, date, location]) : null, async signal => {
    const result = await readDailyPanchang(config(signal), {
      calendar: mode, date, timezone, latitude: Number(location.latitude), longitude: Number(location.longitude),
    }, signal);
    if (result.day[field] !== date || result.timezone !== timezone) throw new Error("Panchang response mismatch");
    return result;
  });
  const selected = plus ? day : daily.data?.day;
  const events = month.data?.events?.filter(e => (!body || body === e.body) && (!category || category === e.event_type));
  const onDay = (day: string) => events?.filter(e => e.local.startsWith(day)) ?? [];
  const offset = days.length ? new Date(days[0].ad).getUTCDay() : 0;
  const monthIndex = Number(first.slice(5, 7)) - 1;
  const monthName = !ad ? c.months.split(" ")[monthIndex] : locale === "ne" ? NEPALI_MONTHS[monthIndex]
    : new Intl.DateTimeFormat("en", { month: "long", timeZone: "UTC" }).format(new Date(first));
  const choose = (value: string, calendar = mode) => {
    setInvalid(false);
    setMode(calendar);
    setDate(value);
    setJump(value);
  };
  const min = ad ? "1801-01-01" : "1975-01-01", max = ad ? "2198-12-31" : "2083-12-32";
  const referencePlace = timezone === reference.timezone && location.latitude === reference.latitude &&
    location.longitude === reference.longitude;
  const point = daily.data?.at_sunrise ?? daily.data?.reference;
  const previous = daily.data?.previous?.[field], next = daily.data?.next?.[field];
  return <div className="kt-workspace kc-calendar" lang={locale}>
    <details className="kt-sheet kc-location">
      <summary>{referencePlace ? c.reference : `${location.latitude}, ${location.longitude}`} · {timezone} <span>{c.edit}</span></summary>
      <form onSubmit={e => {
        e.preventDefault();
        if (!todayIn(draft.timezone.trim())) { setLocationError(true); return; }
        setLocationError(false);
        setLocation({ ...draft, timezone: draft.timezone.trim() });
        e.currentTarget.closest("details")!.open = false;
      }}>
        {(["latitude", "longitude", "timezone"] as const).map(key => {
          const limit = key === "latitude" ? 90 : 180;
          return <label key={key} className="kt-field">{key === "latitude" ? t.lat : key === "longitude" ? t.lon : t.zone}
            <input required {...(key === "timezone" ? { maxLength: 80, spellCheck: false, autoCapitalize: "none" } :
              { type: "number", step: "any", min: -limit, max: limit })} value={draft[key]}
              onChange={e => setDraft({ ...draft, [key]: e.target.value })} /></label>;
        })}
        <button className="kt-action" type="button" onClick={() => setDraft(reference)}>{t.sample}</button>
        <button className="kt-primary">{c.apply}</button>
        {locationError && <p role="alert">{t.zoneError}</p>}
      </form>
    </details>

    <div className="kc-layout">
      <section className="kt-sheet kc-board" aria-label={c.calendar}>
        <div className="kc-tools">
          <div role="group" aria-label={t.calendar}>
            {(["AD", "BS"] as const).map(value => <button key={value} title={value === "AD" ? t.ad : t.bs}
              className={mode === value ? "kt-primary" : "kt-action"} aria-pressed={mode === value}
              disabled={value === "BS" && ad && !selected?.bs}
              onClick={() => mode !== value && choose((value === "AD" ? selected?.ad : selected?.bs) ?? today, value)}>{value}</button>)}
          </div>
          <form onSubmit={e => {
            e.preventDefault();
            const value = normalizeJump(jump);
            if (!/^\d{4}-(0[1-9]|1[012])-(0[1-9]|[12]\d|3[012])$/.test(value) || value < min || value > max) setInvalid(true);
            else choose(value);
          }}>
            <label className="kt-field"><span className="sr-only">{t.date}</span>
              <input maxLength={10} required value={jump} onChange={e => setJump(e.target.value)} /></label>
            <button className="kt-action">{c.jump}</button>
          </form>
          <button className="kt-action" onClick={() => {
            const bs = days.find(d => d.ad === today)?.bs;
            if (!ad && bs) choose(bs);
            else choose(today, "AD");
          }}>{c.today}</button>
        </div>
        {selected && !selected.bs && <p className="kt-note">{c.noBs}</p>}
        {(invalid || (month.data && !selected)) && <p role="alert" className="kt-error">{t.dateError}</p>}
        {!plus ? <PlusNote locale={locale} feature="calendar" /> : <>
        <header>
          <button className="kt-action" aria-label={c.previous} disabled={first <= min} onClick={() => choose(shiftMonth(date, -1))}>‹</button>
          <h2 aria-live="polite">{monthName} {number(Number(first.slice(0, 4)))} <small>{mode}</small></h2>
          <button className="kt-action" aria-label={c.next} disabled={first.slice(0, 7) >= max.slice(0, 7)} onClick={() => choose(shiftMonth(date, 1))}>›</button>
        </header>
        {month.error ? <p role="alert">{errorMessage(month.error, t)} <button className="kt-action" onClick={month.retry}>{tr.retry}</button></p> :
          !month.data ? <p className="kc-loading" role="status">{c.month}</p> :
          <div className="kc-grid" role="group" aria-label={monthName}>
            {c.days.split(" ").map(d => <span key={d}>{d}</span>)}
            {days.map((day, i) => {
              const value = day[field]!;
              const matches = onDay(day.ad);
              const ingress = matches.some(e => e.event_type === "ingress");
              const station = matches.some(e => e.event_type !== "ingress");
              return <button key={value} style={i === 0 ? { gridColumnStart: offset + 1 } : undefined}
                aria-label={[value, mode, ...matches.map(e => bodyLabel(e.body, locale) + " " + tr.events[e.event_type])].join(" ")}
                aria-pressed={date === value} aria-current={day.ad === today ? "date" : undefined}
                tabIndex={date === value || (!selected && i === 0) ? 0 : -1}
                onClick={() => choose(value)} onKeyDown={e => {
                  const index = focusIndex(e.key, i, days.length, offset);
                  if (index === null) return;
                  e.preventDefault();
                  e.currentTarget.parentElement?.querySelectorAll("button")[index]?.focus();
                }}>
                {number(Number(value.slice(-2)))}
                <span>{ingress && <i />}{station && <i data-station="true" />}</span>
              </button>;
            })}
          </div>}
        <div className="kc-legend">
          <span><i /> {tr.events.ingress}</span><span><i data-station="true" /> {c.station}</span>
        </div>
        <div className="kc-filters">
          <label className="kt-field">{tr.body}<select value={body} onChange={e => setBody(e.target.value)}>
            <option value="">{c.everyone}</option>
            {transitBodies.map(b => <option key={b} value={b}>{bodyLabel(b, locale)}</option>)}</select></label>
          <label className="kt-field">{tr.event}<select value={category} onChange={e => setCategory(e.target.value)}>
            <option value="">{c.everything}</option>
            {alertEventTypes.map(kind => <option key={kind} value={kind}>{tr.events[kind]}</option>)}</select></label>
        </div>
        <label className="kt-field mb-3">{tr.overlay} · {locale === "ne" ? "पछिल्लो लाहिरी चार्ट (मध्यम नोड)" : "Latest Lahiri chart (mean nodes)"}
          <select value={profile?.id ?? ""} onChange={e => setProfileId(e.target.value)}>
            <option value="">{tr.general}</option>
            {owned.map(p => <option key={p.id} value={p.id}>{p.label}</option>)}
          </select>
        </label>
        {profile && !chart && <p role="status">{history.error ? <>{tr.error} <button className="kt-action" onClick={history.retry}>{tr.retry}</button></>
          : history.data === null ? tr.noChart : tr.loading}</p>}
        </>}
        <Link href="/user/transits#alert-preferences">{tr.alerts} →</Link>
      </section>
      <section className="kt-sheet kc-day" aria-live="polite">
        <h2>{selected ? <>{t.weekdays[(new Date(selected.ad).getUTCDay() + 6) % 7]} · {number(Number(date.slice(-2)))} {monthName}</> : t.title}</h2>
        {!plus && !selected && (daily.error ? <p role="alert">{errorMessage(daily.error, t)}</p> : <p role="status">{t.loading}</p>)}
        {selected && <>
          <p>{selected.ad} AD{selected.bs && ` · ${selected.bs} BS`}</p>
          {daily.data && point ? <dl>
            <dt>{daily.data.at_sunrise ? t.atSunrise : t.reference}</dt>
            <dd>{point.time.local.slice(11, 19)}</dd>
            {(["tithi", "nakshatra", "yoga", "karana"] as const).map(limb => {
              const value = point[limb];
              return <div className="contents" key={limb}><dt>{t.limbs[limb]}</dt>
                <dd>{value ? panchangValueLabel(limb, value, locale) : t.uncertain}</dd></div>;
            })}
            {daily.data.sunset.status === "candidate" && <><dt>{t.sunset}</dt><dd>{daily.data.sunset.events.map(e => e.local.slice(11, 19)).join(", ")}</dd></>}
          </dl> : daily.error ? <p role="alert">{errorMessage(daily.error, t)} <button className="kt-action" onClick={daily.retry}>{tr.retry}</button></p> :
            <p role="status">{t.loading}</p>}
          {daily.data && <AskAssistant locale={locale} label={[t.title, selected.ad + " AD", timezone, location.latitude, location.longitude].join(" · ")}
            selection={{ kind: "day", day: { calendar: "AD", date: selected.ad, timezone,
              latitude: Number(location.latitude), longitude: Number(location.longitude) } }} />}
          {plus && <><h3>{tr.title}</h3>
          <p className="kt-note">{timezone} · {locale === "ne" ? "लाहिरी · मध्यम नोड" : "Lahiri · Mean nodes"}</p>
          {!events ? <p>{c.missing} <button className="kt-action" onClick={month.retry}>{tr.retry}</button></p> :
            onDay(selected.ad).length === 0 ? <p>{c.empty}</p> : onDay(selected.ad).map(e =>
              <EventDetail monthInput={{ calendar: mode, date: first, timezone }} key={[timezone, e.body, e.at_utc, e.event_type].join(":")} {...props} chart={chart} event={e} />)}</>}
        </>}
      </section>
    </div>
    <p className="kt-note">{t.demo}</p>
    {daily.data && <nav className="flex flex-wrap justify-between gap-2">
      <button className="kt-action" disabled={!previous}
        onClick={() => previous && choose(previous)}>‹ {t.previous}</button>
      <button className="kt-action" disabled={!next}
        onClick={() => next && choose(next)}>{t.next} ›</button>
    </nav>}
    {daily.data && <Results value={daily.data} locale={locale} />}
  </div>;
}

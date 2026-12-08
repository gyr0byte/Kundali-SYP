"use client";

import { useId, useState, type CSSProperties } from "react";
import { HeritageMotionProvider } from "@/components/design/HeritageMotionProvider";
import type { Locale } from "@/lib/kundali/types";
import { SAMPLE_NORTH_LONDON_PROFILE } from "@/lib/kundali/sample-north-london";
import { ephemerisName, grahaGlyphs, grahaName, grahas, landingMessages, sampleDate, signName } from "@/lib/landing/content";
import timing from "@/lib/landing/sample-timing.json";
import { MotionPanel } from "./LandingMotion";

type Period = [graha: number, start: string, end: string, children?: Period[]];
type Crossing = (typeof timing.transits)[number];

// The existing offline fixture stores exact ISO boundaries and uses the chart's
// Vimshottari convention. The browser calculates display widths from the range.
const series = timing.periods as Period[];
const fixedAt = Date.parse(timing.asOf);
const windowEnd = Date.parse(timing.searchEnd);
const firstByBody = timing.transits.filter((event, index, all) =>
  all.findIndex(item => item.body === event.body) === index).slice(0, 4);

function FixedDate({ instant, locale, time = false }: { instant: string; locale: Locale; time?: boolean }) {
  return <time dateTime={instant} title={instant}>{sampleDate(instant, locale, time)}</time>;
}

function Timeline({ locale }: { locale: Locale }) {
  const t = landingMessages[locale];
  const input = useId();
  const [selection, setSelection] = useState(timing.active);
  const [level, setLevel] = useState(0);
  const main = series[selection[0] ?? 0];
  const sub = main[3]![selection[1] ?? 0];
  const slots = level === 0 ? series : level === 1 ? main[3]! : sub[3]!;
  const selected = selection[level] ?? 0;
  const [lord, start, end] = slots[selected];
  const from = Date.parse(slots[0][1]);
  const to = Date.parse(slots[slots.length - 1][2]);
  const timeX = (at: number) => (at - from) / (to - from) * 100;
  const sampleMark = timeX(fixedAt);
  const active = timing.active.slice(0, level + 1).every((index, depth) => index === (selection[depth] ?? 0));

  function choose(index: number) {
    setSelection([...Array.from({ length: level }, (_, depth) => selection[depth] ?? 0), index]);
  }

  return <div className="timeline">
    <h3>{t.dasha}</h3>
    <p className="sample-time">
      {t.dateContext} <FixedDate instant={timing.asOf} locale={locale} /> · {timing.yearDays} {t.daysPerYear}<br />
      {t.birthZone} <span lang="en">{SAMPLE_NORTH_LONDON_PROFILE.timezone}</span> · {t.dates}
    </p>
    <div className="level-nav" role="group" aria-label={t.dasha}>
      {t.levels.map((label, index) => <button key={label} type="button" aria-pressed={level === index}
        onClick={() => setLevel(index)}>{label}</button>)}
    </div>
    <MotionPanel key={level} pattern="timeline" className="timeplot">
      <div className="scale-labels" aria-hidden="true"><span>{slots[0][1].slice(0, 4)}</span><span>{slots.at(-1)![2].slice(0, 4)}</span></div>
      <div className="intervals">
        {slots.map(([body, begins, ends], index) => {
          const left = timeX(Date.parse(begins));
          const width = timeX(Date.parse(ends)) - left;
          const style = { "--left": left + "%", "--span": width + "%" } as CSSProperties;
          // Keep the plot proportional. Short segments use the full-size list below.
          if (width < 7) return <span key={begins} className="period-micro" data-current={index === selected} style={style} aria-hidden="true" />;
          return <button key={begins} type="button" aria-pressed={index === selected} style={style}
            aria-label={`${grahaName(grahas[body], locale)} · ${sampleDate(begins, locale)} – ${sampleDate(ends, locale)}`}
            onClick={() => choose(index)}><span aria-hidden="true">{grahaGlyphs[body]}</span></button>;
        })}
        {sampleMark >= 0 && sampleMark < 100 && <span className="time-marker" style={{ left: sampleMark + "%" }} aria-hidden="true" />}
      </div>
    </MotionPanel>
    <div className="period-picker">
      <label htmlFor={input}>{t.period}</label>
      <select id={input} value={selected} onChange={event => choose(Number(event.target.value))}>
        {slots.map(([body, begins], index) => <option key={begins}
          value={index}>{grahaName(grahas[body], locale)} · {sampleDate(begins, locale)}</option>)}
      </select>
      <button type="button" onClick={() => { setSelection(timing.active); setLevel(0); }}>{t.reset}</button>
    </div>
    <div className="period-output" role="status">
      <strong>{grahaName(grahas[lord], locale)}</strong>
      <span><FixedDate instant={start} locale={locale} time /> → <FixedDate instant={end} locale={locale} time /> · {t.dates}</span>
      {active && <em>{t.active}</em>}
    </div>
    <p className="plot-note">{t.proportional}</p>
  </div>;
}

function Transits({ locale }: { locale: Locale }) {
  const t = landingMessages[locale];
  const [selected, setSelected] = useState(timing.transits[0]);
  function row(event: Crossing) {
    return <li key={event.id}>
      <button type="button" aria-pressed={selected.id === event.id} onClick={() => setSelected(event)}>
        <FixedDate instant={event.at} locale={locale} time />
        <span>{grahaName(event.body, locale)} <span aria-hidden="true">→</span> <strong>{signName(event.sign, locale)}</strong></span>
      </button>
    </li>;
  }
  return <div className="transit">
    <h3>{t.transitLabel}</h3><p>{t.transitIntro}</p>
    <p><FixedDate instant={timing.asOf} locale={locale} /> – <FixedDate instant={timing.searchEnd} locale={locale} /></p>
    <div className="transit-track" aria-hidden="true">
      {timing.transits.map(event => <i key={event.id} style={{ left: (Date.parse(event.at) - fixedAt) / (windowEnd - fixedAt) * 100 + "%" }}
        data-active={event.id === selected.id} />)}
    </div>
    <p className="transit-selection" role="status">
      {grahaName(selected.body, locale)} → {signName(selected.sign, locale)} · <FixedDate instant={selected.at} locale={locale} time /> · {ephemerisName(selected.source, locale)}
    </p>
    <ol>{firstByBody.map(row)}</ol>
    <details><summary>{t.allEvents}</summary><ol>{timing.transits.map(row)}</ol></details>
    <p className="alerts">{t.alerts}</p>
  </div>;
}

export function LandingTiming({ locale }: { locale: Locale }) {
  const t = landingMessages[locale];
  return <section className="timing" id="time" aria-labelledby="timing-title">
    <div className="width">
      <div className="section-lead"><h2 id="timing-title">{t.timeTitle}</h2><p>{t.timeIntro}</p></div>
      <div className="timing-grid">
        <HeritageMotionProvider><Timeline locale={locale} /></HeritageMotionProvider>
        <Transits locale={locale} />
      </div>
    </div>
  </section>;
}

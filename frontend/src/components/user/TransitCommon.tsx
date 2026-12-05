"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { ApiClientError } from "@/lib/api/client";
import { transitBodies, type TransitBody, type TransitSettings } from "@/lib/api/transits";
import { AYANAMSHA_OPTIONS, NODE_TYPE_OPTIONS, PLANET_LABELS, ZODIAC_SIGNS } from "@/lib/kundali/constants";
import type { Locale } from "@/lib/kundali/types";
import { formatReviewNumber, formatReviewTimestamp } from "@/lib/reviews/format";
import en from "@/i18n/transit.en.json";
import ne from "@/i18n/transit.ne.json";
import { transitStyles as css } from "./transitStyles";

export type TransitMessages = typeof en;
export const transitMessages: Record<Locale, TransitMessages> = { en, ne };
export type SavedTransitChart = { id: string; label: string; certainty: "exact" | "approximate" | "unknown" };

type RequestState<T> = { status: "idle" | "pending" } | { status: "ready"; value: T } | { status: "error"; error: unknown };

export function useTransitRequest<T>() {
  const active = useRef<AbortController | null>(null);
  const blockedUntil = useRef(0);
  const [blocked, setBlocked] = useState(false);
  const [state, setState] = useState<RequestState<T>>({ status: "idle" });
  const clear = useCallback(() => {
    active.current?.abort();
    active.current = null;
    setState({ status: "idle" });
  }, []);
  useEffect(() => () => {
    active.current?.abort();
    active.current = null;
  }, []);
  useEffect(() => {
    if (!blocked) return;
    let timer: ReturnType<typeof setTimeout>;
    const unlock = () => {
      const wait = blockedUntil.current - Date.now();
      if (wait <= 0) setBlocked(false);
      else timer = setTimeout(unlock, Math.min(wait, 2_147_483_647));
    };
    timer = setTimeout(unlock, 0);
    return () => clearTimeout(timer);
  }, [blocked]);
  const run = useCallback(async (request: (signal: AbortSignal) => Promise<T>) => {
    if (active.current || Date.now() < blockedUntil.current) return;
    const controller = new AbortController();
    active.current = controller;
    setState({ status: "pending" });
    try {
      const value = await request(controller.signal);
      if (!controller.signal.aborted) setState({ status: "ready", value });
      return controller.signal.aborted ? undefined : value;
    } catch (error) {
      if (!controller.signal.aborted) {
        const delay = error instanceof ApiClientError ? error.retryAfterSeconds : null;
        if (delay && delay > 0) {
          blockedUntil.current = Date.now() + delay * 1000;
          setBlocked(true);
        }
        setState({ status: "error", error });
      }
    } finally {
      if (active.current === controller) active.current = null;
    }
  }, []);
  return { state, run, clear, blocked, busy: state.status === "pending" || blocked };
}

export function RequestFeedback({ state, t, retry, blocked }: { state: RequestState<unknown>; t: TransitMessages; retry?: () => void; blocked?: boolean }) {
  if (state.status === "pending") return <p role="status" className={css.note}>{t.loading}</p>;
  if (state.status !== "error") return blocked ? <p role="status" className={css.note}>{t.wait}</p> : null;
  const status = state.error instanceof ApiClientError ? state.error.status : null;
  const messages: Partial<Record<number, string>> = { 401: t.authError, 403: t.forbidden, 404: t.missing,
    409: t.conflict, 422: t.invalid, 429: t.limited, 503: t.busy };
  return <div className={css.error}><p role="alert">{messages[status ?? 0] ?? t.error}{blocked ? ` ${t.wait}` : ""}</p>
    {retry && <button className={css.action} type="button" onClick={retry} disabled={blocked}>{t.retry}</button>}</div>;
}

export function bodyLabel(body: TransitBody, locale: Locale) {
  const name = body[0].toUpperCase() + body.slice(1);
  return PLANET_LABELS[name]?.[locale] ?? body;
}

export function signLabel(sign: number, locale: Locale) {
  return ZODIAC_SIGNS[sign][locale];
}

export function TransitTime({ at, locale }: { at: string; locale: Locale }) {
  return <time dateTime={at} className="tabular-data">
    {formatReviewTimestamp(at, locale, "—")} <span className={css.zone}>{Intl.DateTimeFormat().resolvedOptions().timeZone}</span>
  </time>;
}

export function Conventions({ value, locale, source, engine, t }: { value: TransitSettings; locale: Locale; source?: keyof TransitMessages["sources"]; engine?: string; t: TransitMessages }) {
  const label = locale === "ne" ? "labelNe" : "labelEn";
  return <p className={css.metadata}>
    <span>{AYANAMSHA_OPTIONS.find(option => option.value === value.ayanamsha)?.[label]}</span>
    <span>{NODE_TYPE_OPTIONS.find(option => option.value === value.node_type)?.[label]}</span>
    {source ? <span>{t.sources[source]}</span> : null}
    {engine ? <span>{t.engine} <span className="tabular-data">{engine}</span></span> : null}
  </p>;
}

export function BodyPicker({ selected, change, t, locale, disabled }: { selected: readonly TransitBody[]; change: (bodies: TransitBody[]) => void; t: TransitMessages; locale: Locale; disabled?: boolean }) {
  return <fieldset className={css.fieldset} disabled={disabled}>
    <legend>{t.bodies}</legend><div className={css.bodies}>
      {transitBodies.map((body) => <label key={body} className={css.bodyChoice}>
        <input type="checkbox" name="bodies" value={body} checked={selected.includes(body)}
          onChange={() => change(transitBodies.filter(item => item === body ? !selected.includes(body) : selected.includes(item)))} />
        {bodyLabel(body, locale)}
      </label>)}
    </div>
  </fieldset>;
}

export function TransitHeading({ title, children }: { title: string; children: ReactNode }) {
  return <header className={css.heading}><h1>{title}</h1><p>{children}</p></header>;
}

export function Pager({ offset, total, limit, load, blocked, label, locale, t }: { offset: number; total: number; limit: number; load: (offset: number) => void; blocked: boolean; label: string; locale: Locale; t: TransitMessages }) {
  if (offset === 0 && total <= limit) return null;
  return <nav aria-label={`${t.page} · ${label}`} className={css.pagination}>
    <button className={css.action} type="button" onClick={() => load(Math.max(0, offset - limit))} disabled={offset === 0 || blocked}>{t.previous}</button>
    <span className="tabular-data">{t.page} {formatReviewNumber(1 + Math.floor(offset / limit), locale)} {t.of} {formatReviewNumber(Math.max(1, Math.ceil(total / limit)), locale)}</span>
    <button className={css.action} type="button" onClick={() => load(offset + limit)} disabled={offset + limit >= total || blocked}>{t.next}</button>
  </nav>;
}

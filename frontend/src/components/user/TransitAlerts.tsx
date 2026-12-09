"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import type { ApiClientConfig } from "@/lib/api/client";
import {
  alertEventTypes, alertPageSize, deleteSubscription, listNotifications, listSubscriptions,
  patchSubscription, setNotificationRead, subscribeTransit,
  type AlertEventType, type AlertNotification, type AlertPage, type AlertSubscription, type InboxState, type TransitBody,
} from "@/lib/api/transits";
import type { Locale } from "@/lib/kundali/types";
import { formatReviewNumber } from "@/lib/reviews/format";
import {
  BodyPicker, Conventions, Pager, RequestFeedback, TransitTime, bodyLabel, signLabel, useTransitRequest,
  type SavedTransitChart, type TransitMessages,
} from "./TransitCommon";
import { transitStyles as css } from "./transitStyles";

type CommonProps = { locale: Locale; t: TransitMessages; config: ApiClientConfig };

function Confirmation({ title, action, cancel, t, busy, onConfirm }: { title: string; action: string; cancel: () => void; t: TransitMessages; busy: boolean; onConfirm: () => void }) {
  const first = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const current = document.activeElement;
    first.current?.focus();
    return () => { if (current instanceof HTMLElement && current.isConnected) current.focus(); };
  }, []);
  return <div className={css.confirm} role="alertdialog" aria-label={title} onKeyDown={event => {
    if (event.key === "Escape" && !busy) { event.stopPropagation(); cancel(); }
  }}>
    <p>{title}</p><div className={css.controls}>
      <button ref={first} className={css.action} type="button" onClick={cancel} disabled={busy}>{t.cancel}</button>
      <button className={css.primary} type="button" onClick={onConfirm} disabled={busy}>{action}</button>
    </div>
  </div>;
}

type Edit = { id: string; bodies: TransitBody[] };
type Change = { id: string; action: "delete" | "enable" | "disable" | "emailOn" | "emailOff" }
  | { id: string; action: "bodies"; bodies: TransitBody[] };

export function TransitPreferences({ locale, t, config, chart, eligibleChart, inspectChart }: CommonProps & {
  chart: SavedTransitChart | null; eligibleChart: string | null; inspectChart: () => void;
}) {
  const list = useTransitRequest<AlertPage<AlertSubscription>>();
  const mutation = useTransitRequest<boolean>();
  const [offset, setOffset] = useState(0);
  const [draftBodies, setDraftBodies] = useState<TransitBody[]>(["jupiter", "saturn"]);
  const [eventType, setEventType] = useState<AlertEventType>("ingress");
  const [scope, setScope] = useState("general");
  const [consent, setConsent] = useState(false);
  const [edit, setEdit] = useState<Edit | null>(null);
  const [confirm, setConfirm] = useState<Change | null>(null);
  const [validation, setValidation] = useState<"anyBody" | "consentRequired" | null>(null);
  const [notice, setNotice] = useState<"saved" | "removed" | "emailSaved" | null>(null);
  const { run: runList } = list;
  const load = useCallback((at: number) => {
    setOffset(at);
    void runList(signal => listSubscriptions(config, at, signal));
  }, [config, runList]);
  useEffect(() => {
    let cancelled = false;
    queueMicrotask(() => { if (!cancelled) load(0); });
    return () => { cancelled = true; };
  }, [load]);
  const data = list.state.status === "ready" ? list.state.value : null;
  const busy = mutation.busy || list.busy;

  async function create(event: FormEvent) {
    event.preventDefault();
    setNotice(null);
    if (!draftBodies.length) { setValidation("anyBody"); return; }
    if (!consent) { setValidation("consentRequired"); return; }
    if (scope === "personal" && !eligibleChart) return;
    setValidation(null);
    const ok = await mutation.run(async signal => {
      await subscribeTransit(config, { bodies: draftBodies, event_type: eventType,
        snapshot_id: scope === "personal" ? eligibleChart : null, opt_in: true }, signal);
      return true;
    });
    if (!ok) return;
    setConsent(false);
    setNotice("saved");
    load(0);
  }

  async function apply(change: Change) {
    setNotice(null);
    const ok = await mutation.run(async signal => {
      if (change.action === "delete") await deleteSubscription(config, change.id, signal);
      else if (change.action === "emailOn" || change.action === "emailOff") {
        await patchSubscription(config, change.id, { email_enabled: change.action === "emailOn" }, signal);
      } else {
        await patchSubscription(config, change.id, change.action === "bodies" ?
          { bodies: change.bodies } : { enabled: change.action === "enable" }, signal);
      }
      return true;
    });
    if (!ok) return;
    setConfirm(null);
    setEdit(null);
    setNotice(change.action === "delete" ? "removed" :
      change.action === "emailOn" || change.action === "emailOff" ? "emailSaved" : "saved");
    load(change.action === "delete" && data?.items.length === 1 ? Math.max(0, offset - alertPageSize) : offset);
  }

  function saveEdit(row: AlertSubscription, value: Edit) {
    if (!value.bodies.length) return;
    const change = { action: "bodies", ...value } as const;
    if (row.bodies.some(body => !value.bodies.includes(body))) setConfirm(change);
    else void apply(change);
  }

  return <div className={css.sheet}>
    <section className={css.section} aria-label={t.alerts}>
      <h2>{t.alerts}</h2><p className={css.note}>{t.alertIntro}</p>
      <p className={css.note}>{t.lifecycle} {t.eligibility}</p>
      {!eligibleChart && chart && <button type="button" className={css.action} onClick={inspectChart}>{t.checkChart}</button>}
      <form onSubmit={create}>
        <div className={css.controls}>
          <div className={css.field}><label htmlFor="transit-alert-scope">{t.scope}</label><select id="transit-alert-scope" name="alert-scope" value={scope} disabled={busy}
            onChange={event => setScope(event.target.value)}>
            <option value="general">{t.general}</option>
            {eligibleChart && <option value="personal">{t.personal} · {chart?.label}</option>}
          </select></div>
          <div className={css.field}><label htmlFor="transit-alert-type">{t.event}</label><select id="transit-alert-type" name="alert-type" value={eventType} disabled={busy}
            onChange={event => setEventType(event.target.value as AlertEventType)}>
            {alertEventTypes.map(value => <option key={value} value={value}>{t.events[value]}</option>)}
          </select></div>
        </div>
        <BodyPicker selected={draftBodies} change={value => { setDraftBodies(value); setValidation(null); }} locale={locale} t={t} disabled={busy} />
        <label className={css.bodyChoice}><input name="opt-in" type="checkbox" checked={consent} disabled={busy}
          onChange={event => { setConsent(event.target.checked); setValidation(null); }} />{t.consent}</label>
        {validation && <p className={css.error} role="alert">{t[validation]}</p>}
        <button className={css.primary} disabled={busy || confirm !== null}>{t.create}</button>
      </form>
    </section>
    <section className={css.section} aria-label={t.subscriptions}>
      <h2>{t.subscriptions}</h2>
      {notice && <p role="status" className={css.note}>{t[notice]}</p>}
      <RequestFeedback state={mutation.state} t={t} blocked={mutation.blocked} />
      <RequestFeedback state={list.state} t={t} blocked={list.blocked} retry={() => load(offset)} />
      {data?.items.length === 0 && <p role="status" className={css.note}>{t.noSubscriptions}</p>}
      <ul className={css.list}>
        {data?.items.map(row => {
          const current = row.id === edit?.id ? edit : null;
          const change = confirm?.id === row.id ? confirm : null;
          const enableBlocked = !row.enabled && row.snapshot_id !== null && row.snapshot_id !== eligibleChart;
          const action = row.enabled ? "disable" : "enable";
          const emailAction = row.email_enabled ? "emailOff" : "emailOn";
          const emailEnableBlocked = !row.email_enabled && row.snapshot_id !== null && row.snapshot_id !== eligibleChart;
          return <li className={css.row} key={row.id}>
            <div>
              <div className={css.rowTitle}><strong>{t.events[row.event_type]}</strong><span className={css.pill}>{row.enabled ? t.enabled : t.disabled}</span></div>
              <p className={css.note}>{row.snapshot_id ? `${t.personal} · ${row.snapshot_id === chart?.id ? chart.label : `${t.savedChart} ${row.snapshot_id}`}` : t.general}</p>
              <p className={css.note}>{row.bodies.map(body => bodyLabel(body, locale)).join(" · ")}</p>
              <p className={css.note}>{t.effective} <TransitTime at={row.effective_at} locale={locale} /></p>
              <p className={css.note}>{row.email_enabled ? t.emailEnabled : t.emailDisabled}</p>
              <p className={css.note}>{row.email_availability === "simulation" ? t.emailSimulation : t.emailUnavailable}</p>
              {(enableBlocked || emailEnableBlocked) && <p className={css.note}>{t.checkAgain}</p>}
            </div>
            <div className={css.controls}>
              <button type="button" className={css.action} disabled={busy || confirm !== null}
                onClick={() => setEdit({ id: row.id, bodies: row.bodies })}>{t.edit}</button>
              <button type="button" className={css.action} disabled={busy || enableBlocked || confirm !== null}
                onClick={() => setConfirm({ id: row.id, action })}>{t[action]}</button>
              <button type="button" className={css.action} disabled={busy || emailEnableBlocked || confirm !== null}
                onClick={() => setConfirm({ id: row.id, action: emailAction })}>{t[emailAction]}</button>
              <button type="button" className={css.danger} disabled={busy || confirm !== null}
                onClick={() => setConfirm({ id: row.id, action: "delete" })}>{t.delete}</button>
            </div>
            {current && <div className={css.confirm}>
              <BodyPicker selected={current.bodies} change={value => setEdit({ id: row.id, bodies: value })} locale={locale} t={t} disabled={busy || !!change} />
              <div className={css.controls}>
                <button type="button" className={css.primary} disabled={busy || !current.bodies.length || !!change}
                  onClick={() => saveEdit(row, current)}>{t.save}</button>
                <button type="button" className={css.action} disabled={busy || !!change} onClick={() => setEdit(null)}>{t.cancel}</button>
              </div>
            </div>}
            {change && <Confirmation title={change.action === "bodies" ? t.confirmBodies :
              change.action === "emailOn" ? t.confirmEmailOn : change.action === "emailOff" ? t.confirmEmailOff :
                change.action === "delete" ? t.confirmDelete : change.action === "disable" ? t.confirmDisable : t.confirmEnable}
              action={change.action === "bodies" ? t.save : t[change.action]} cancel={() => setConfirm(null)}
              onConfirm={() => void apply(change)} t={t} busy={busy} />}
          </li>;
        })}
      </ul>
      {data && <Pager {...data} label={t.subscriptions} load={at => { setEdit(null); setConfirm(null); load(at); }} blocked={busy} locale={locale} t={t} />}
    </section>
  </div>;
}

export function TransitInbox({ config, locale, t }: CommonProps) {
  const list = useTransitRequest<AlertPage<AlertNotification>>();
  const mutation = useTransitRequest<boolean>();
  const { run: runList, clear } = list;
  const [query, setQuery] = useState<{ offset: number; filter: InboxState }>({ offset: 0, filter: "all" });
  const [notice, setNotice] = useState(false);
  const pendingQuery = useRef(query);
  const load = useCallback((offset: number, filter: InboxState) => {
    const next = { offset, filter };
    pendingQuery.current = next;
    setQuery(next);
    void runList(signal => listNotifications(config, offset, filter, signal));
  }, [config, runList]);
  useEffect(() => {
    let cancelled = false;
    queueMicrotask(() => { if (!cancelled) load(0, "all"); });
    return () => { cancelled = true; };
  }, [load]);

  const data = list.state.status === "ready" ? list.state.value : null;
  async function toggle(row: AlertNotification) {
    setNotice(false);
    const currentQuery = pendingQuery.current;
    const ok = await mutation.run(async signal => {
      await setNotificationRead(config, row.id, row.read_at === null, signal);
      return true;
    });
    if (!ok || currentQuery !== pendingQuery.current) return;
    setNotice(true);
    const filtered = currentQuery.filter !== "all";
    const offset = filtered && data?.items.length === 1 ? Math.max(0, currentQuery.offset - alertPageSize) : currentQuery.offset;
    load(offset, currentQuery.filter);
  }

  return <div className={css.workspace}>
    <section className={`${css.sheet} ${css.section}`} aria-label={t.inbox}>
      <div className={css.controls}>
        <div className={css.field}><label htmlFor="transit-inbox-state">{t.filter}</label><select id="transit-inbox-state" value={query.filter} name="inbox-state" disabled={mutation.busy || list.blocked}
          onChange={event => { clear(); setNotice(false); load(0, event.target.value as InboxState); }}>
          {(["all", "unread", "read"] as const).map(filter => <option key={filter} value={filter}>{t[filter]}</option>)}
        </select></div>
        <Link href="/user/transits" className={css.action}>{t.title}</Link>
        <Link href="/user/transits#alert-preferences" className={css.action}>{t.manageDelivery}</Link>
      </div>
      <RequestFeedback state={list.state} t={t} blocked={list.blocked} retry={() => load(query.offset, query.filter)} />
      <RequestFeedback state={mutation.state} t={t} blocked={mutation.blocked} />
      {notice && <p role="status" className={css.note}>{t.readChanged}</p>}
      {data?.items.length === 0 && <p role="status" className={css.note}>{t.noNotifications}</p>}
      <ol className={`${css.list} workspace-inbox-list`}>
        {data && [...data.items].sort((a, b) => Date.parse(b.event.at_utc) - Date.parse(a.event.at_utc)).map(row => {
          const event = row.event;
          const personal = row.lagna_house !== null || row.moon_house !== null;
          const read = row.read_at !== null;
          return <li key={row.id} className={css.row} data-unread={!read}>
            <div>
              <div className={css.rowTitle}><strong>{bodyLabel(event.body, locale)} · {t.events[event.event_type]}</strong>
                <span className={`${css.pill} ${read ? "" : css.established}`}>{read ? t.read : t.unread}</span>
              </div>
              <p className={css.metadata}><span><TransitTime at={event.at_utc} locale={locale} /></span>
                <span>{event.event_type === "ingress" ? `${signLabel(event.from_sign_index, locale)} → ` : ""}{signLabel(event.to_sign_index, locale)}</span>
                <span>{t.motions[event.direction]}</span><span>{personal ? t.personal : t.general}</span></p>
              {personal && <p className={`${css.metadata} tabular-data`}>
                {row.lagna_house !== null && <span>{t.lagna} · {t.house} {formatReviewNumber(row.lagna_house, locale)}</span>}
                {row.moon_house !== null && <span>{t.moon} · {t.house} {formatReviewNumber(row.moon_house, locale)}</span>}
              </p>}
              <Conventions value={event.settings} locale={locale} source={event.ephemeris_source} t={t} />
            </div>
            <button className={css.action} type="button" disabled={mutation.busy || list.busy}
              aria-label={`${read ? t.markUnread : t.markRead} · ${bodyLabel(event.body, locale)} · ${t.events[event.event_type]}`}
              onClick={() => void toggle(row)}>{read ? t.markUnread : t.markRead}</button>
          </li>;
        })}
      </ol>
      {data && <Pager {...data} label={t.inbox} load={offset => { setNotice(false); load(offset, query.filter); }}
        blocked={mutation.busy || list.busy} locale={locale} t={t} />}
    </section>
  </div>;
}

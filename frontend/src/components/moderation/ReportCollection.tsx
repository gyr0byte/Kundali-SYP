"use client";

import { useEffect, useId, useRef, useState } from "react";
import { useAuthSession } from "@/components/auth/AuthSessionProvider";
import {
  decideReport, decisionReasons, getReport, listReports, reportIssue, reportReasons, reportStatuses,
  withdrawReport, type Decision, type DecisionReason, type ReportSummary, type ReportView,
} from "@/lib/api/moderation";
import { createScopedAuthConfig } from "@/lib/api/reviews";
import type { Locale } from "@/lib/kundali/types";
import { formatReviewTimestamp } from "@/lib/reviews/format";
import { moderationMessages, ReportEvidence, reportButton, reportPrimary, reportSelect } from "./ReportEvidence";

type Issue = ReturnType<typeof reportIssue>;
const timestamp = (value: string, locale: Locale) => formatReviewTimestamp(value, locale, "—", false, "UTC");

export function ReportCollection({ admin, owner, locale, refreshVersion = 0, onDenied }: {
  admin: boolean; owner: string; locale: Locale; refreshVersion?: number;
  onDenied?: (issue: "expired" | "forbidden") => void;
}) {
  const auth = useAuthSession();
  const t = moderationMessages[locale];
  const id = useId();
  const [status, setStatus] = useState(admin ? "submitted" : "");
  const [reason, setReason] = useState("");
  const [offset, setOffset] = useState(0);
  const [refresh, setRefresh] = useState(0);
  const [page, setPage] = useState<{ key: string; items: ReportSummary[]; next: number | null } | null>(null);
  const [listIssue, setListIssue] = useState<{ key: string; issue: Issue } | null>(null);
  const [selected, setSelected] = useState<ReportView | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [busy, setBusy] = useState(false);
  const [issue, setIssue] = useState<Issue | null>(null);
  const [staleId, setStaleId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState(false);
  const [decision, setDecision] = useState<Decision | "">("");
  const [decisionReason, setDecisionReason] = useState<DecisionReason | "">("");
  const [confirmWithdrawal, setConfirmWithdrawal] = useState(false);
  const request = useRef<AbortController | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const returnFocus = useRef<HTMLButtonElement | null>(null);
  const key = `${status}/${reason}/${offset}/${refresh}/${refreshVersion}`;

  useEffect(() => () => request.current?.abort(), []);
  useEffect(() => { if (selected) heading.current?.focus(); }, [selected]);
  useEffect(() => {
    const controller = new AbortController();
    const active = () => !controller.signal.aborted && auth.getSnapshot().user?.id === owner &&
      (!admin || auth.getSnapshot().user?.role === "admin");
    const config = createScopedAuthConfig(auth, owner, controller.signal);
    void listReports({ config, signal: controller.signal }, admin, offset, status, reason).then(
      (data) => { if (active()) setPage({ key, items: data.items, next: data.next_offset }); },
      (error: unknown) => {
        if (!active()) return;
        const issue = reportIssue(error);
        if ((issue === "expired" || issue === "forbidden") && onDenied) onDenied(issue);
        else setListIssue({ key, issue });
      },
    );
    return () => controller.abort();
  }, [admin, auth, key, offset, onDenied, owner, reason, status]);

  const list = page?.key === key ? page : null;
  const failure = listIssue?.key === key ? listIssue.issue : null;
  const options = selected?.status === "submitted" ? ["confirmed", "dismissed"] as const
    : selected?.status === "confirmed" ? ["resolved"] as const : [];

  function resetDetail() {
    request.current?.abort();
    request.current = null;
    setSelected(null);
    setLoadingDetail(false);
    setIssue(null);
    setStaleId(null);
    setFeedback(false);
    setDecision("");
    setDecisionReason("");
    setConfirmWithdrawal(false);
    setBusy(false);
  }

  async function loadDetail(reportId: string) {
    resetDetail();
    const controller = new AbortController();
    request.current = controller;
    const active = () => request.current === controller && !controller.signal.aborted &&
      auth.getSnapshot().user?.id === owner && (!admin || auth.getSnapshot().user?.role === "admin");
    setLoadingDetail(true);
    try {
      const result = await getReport({
        config: createScopedAuthConfig(auth, owner, controller.signal), signal: controller.signal,
      }, admin, reportId);
      if (active()) setSelected(result);
    } catch (error) {
      if (!active()) return;
      const next = reportIssue(error);
      if ((next === "expired" || next === "forbidden") && onDenied) onDenied(next);
      else setIssue(next);
    } finally {
      if (active()) setLoadingDetail(false);
    }
  }

  async function updateReport() {
    if (!selected || busy || (admin ? !decision || !decisionReason : !confirmWithdrawal)) return;
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    const active = () => request.current === controller && !controller.signal.aborted &&
      auth.getSnapshot().user?.id === owner && (!admin || auth.getSnapshot().user?.role === "admin");
    const context = { config: createScopedAuthConfig(auth, owner, controller.signal), signal: controller.signal };
    setIssue(null);
    setBusy(true);
    try {
      const result = admin && decision && decisionReason
        ? await decideReport(context, selected, decision, decisionReason)
        : await withdrawReport(context, selected);
      if (!active()) return;
      // Refresh the releasable evidence independently after the write. Clear the
      // old evidence while this read is pending or unavailable.
      setSelected(null);
      setRefresh((value) => value + 1);
      setDecision("");
      setDecisionReason("");
      setConfirmWithdrawal(false);
      setFeedback(true);
      const latest = await getReport(context, admin, result.report_id);
      if (active()) setSelected(latest);
    } catch (error) {
      if (!active()) return;
      const next = reportIssue(error);
      if ((next === "expired" || next === "forbidden") && onDenied) onDenied(next);
      else {
        setSelected(null);
        setStaleId(selected.report_id);
        setIssue(next);
      }
    } finally {
      if (active()) setBusy(false);
    }
  }

  return <div className="grid min-w-0 gap-4">
    <div className="flex flex-wrap items-end gap-3">
      {admin ? <>
        <label className="grid min-w-0 flex-1 gap-1 text-sm font-semibold" htmlFor={`${id}-status`}>{t.status}
          <select id={`${id}-status`} className={reportSelect} value={status} disabled={busy}
            onChange={(event) => { resetDetail(); setOffset(0); setStatus(event.target.value); }}>
            <option value="">{t.all}</option>
            {reportStatuses.map((value) => <option key={value} value={value}>{t.statuses[value]}</option>)}
          </select>
        </label>
        <label className="grid min-w-0 flex-1 gap-1 text-sm font-semibold" htmlFor={`${id}-reason`}>{t.reason}
          <select id={`${id}-reason`} className={reportSelect} value={reason} disabled={busy}
            onChange={(event) => { resetDetail(); setOffset(0); setReason(event.target.value); }}>
            <option value="">{t.all}</option>
            {reportReasons.map((value) => <option key={value} value={value}>{t.reasons[value]}</option>)}
          </select>
        </label>
      </> : null}
      <button type="button" className={reportButton} disabled={busy}
        onClick={() => {
          if (selected) void loadDetail(selected.report_id);
          setRefresh((value) => value + 1);
        }}>{t.refresh}</button>
    </div>
    {failure ? <p role="alert">{t.errors[failure]}</p> : !list ? <p role="status">{t.loading}</p> :
      list.items.length === 0 ? <p>{t.empty}</p> : <ul className="min-w-0 divide-y divide-[var(--kundali-border)] rounded border border-[var(--kundali-border)]">
        {list.items.map((item) => <li key={item.report_id} className="flex flex-wrap items-center justify-between gap-2 p-3">
          <div className="min-w-0"><strong>{t.reasons[item.reason]}</strong>
            <p className="text-sm text-[var(--kundali-muted)]">{t.scopes[item.scope]} · {t.statuses[item.status]} · {timestamp(item.created_at, locale)}</p>
          </div>
          <button type="button" className={reportButton} disabled={busy} aria-label={`${t.inspect} ${t.reasons[item.reason]} ${item.report_id}`}
            onClick={(event) => { returnFocus.current = event.currentTarget; void loadDetail(item.report_id); }}>{t.inspect}</button>
        </li>)}
      </ul>}
    {offset > 0 || list?.next != null ? <div className="flex flex-wrap gap-2">
      {offset > 0 ? <button type="button" className={reportButton} disabled={busy}
        onClick={() => { resetDetail(); setOffset(Math.max(0, offset - 10)); }}>{t.previous}</button> : null}
      {list?.next != null ? <button type="button" className={reportButton} disabled={busy}
        onClick={() => { resetDetail(); setOffset(list.next ?? 0); }}>{t.next}</button> : null}
    </div> : null}
    {feedback ? <p role="status" className="font-semibold">{t.updated}</p> : null}
    {issue ? <div role="alert" className="space-y-2">
      <p>{t.errors[issue]}</p>
      {staleId ? <button className={reportButton} type="button" onClick={() => void loadDetail(staleId)}>{t.reloadDetail}</button> : null}
    </div> : null}
    {loadingDetail || busy ? <p role="status">{t.loading}</p> : null}
    {selected ? <section className="min-w-0 space-y-4 rounded border border-[var(--kundali-border)] bg-white p-4" aria-labelledby={`${id}-detail`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 id={`${id}-detail`} ref={heading} tabIndex={-1} className="font-semibold">{t.reportDetail}</h3>
        <button type="button" className={reportButton} disabled={busy}
          onClick={() => { resetDetail(); returnFocus.current?.focus(); }}>{t.close}</button>
      </div>
      <dl className="grid grid-cols-1 gap-2 text-sm sm:grid-cols-2">
        <div><dt className="font-semibold">{t.reason}</dt><dd>{t.reasons[selected.reason]}</dd></div>
        <div><dt className="font-semibold">{t.status}</dt><dd>{t.statuses[selected.status]}</dd></div>
        <div><dt className="font-semibold">{t.expires}</dt><dd>{timestamp(selected.expires_at, locale)} UTC</dd></div>
        {selected.confirmed_at ? <div><dt className="font-semibold">{t.statuses.confirmed}</dt><dd>{timestamp(selected.confirmed_at, locale)} UTC</dd></div> : null}
        {selected.decision_reason && selected.decided_at ? <div><dt className="font-semibold">{t.decisionReason}</dt>
          <dd>{t.decisionReasons[selected.decision_reason]} · {timestamp(selected.decided_at, locale)} UTC</dd></div> : null}
      </dl>
      <ReportEvidence evidence={selected.evidence} state={selected.evidence_state} locale={locale} />
      {admin && options.length > 0 ? <form className="grid gap-3" onSubmit={(event) => {
        event.preventDefault();
        void updateReport();
      }}>
        <p className="text-sm text-[var(--kundali-muted)]">{t.findingScope}</p>
        <label className="grid gap-1 text-sm font-semibold" htmlFor={`${id}-decision`}>{t.decision}
          <select id={`${id}-decision`} className={reportSelect} value={decision} disabled={busy}
            onChange={(event) => { setDecision(event.target.value as Decision | ""); setDecisionReason(""); }}>
            <option value="">{t.chooseDecision}</option>
            {options.map((value) => <option key={value} value={value}>{t.decisions[value]}</option>)}
          </select>
        </label>
        {decision ? <label className="grid gap-1 text-sm font-semibold" htmlFor={`${id}-decision-reason`}>{t.decisionReason}
          <select id={`${id}-decision-reason`} className={reportSelect} disabled={busy} value={decisionReason}
            onChange={(event) => setDecisionReason(event.target.value as DecisionReason | "")}>
            <option value="">{t.chooseReason}</option>
            {decisionReasons[decision].map((value) => <option key={value} value={value}>{t.decisionReasons[value]}</option>)}
          </select>
        </label> : null}
        <div><button className={reportPrimary} type="submit" disabled={busy || !decision || !decisionReason}>{t.record}</button></div>
      </form> : !admin && selected.status !== "withdrawn" ? <div className="space-y-2">
        <label className="flex min-h-11 items-center gap-2 text-sm">
          <input type="checkbox" checked={confirmWithdrawal} disabled={busy}
            onChange={(event) => setConfirmWithdrawal(event.target.checked)} />{t.withdrawConsent}
        </label>
        <button type="button" className={reportButton} disabled={!confirmWithdrawal || busy}
          onClick={() => void updateReport()}>{t.withdraw}</button>
      </div> : null}
    </section> : null}
  </div>;
}

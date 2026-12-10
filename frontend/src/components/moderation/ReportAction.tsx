"use client";

import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { useAuthSession } from "@/components/auth/AuthSessionProvider";
import {
  previewReport, reportIssue, reportReasons, submitReport,
  type Preview, type PreviewInput, type Reason, type ReportSelection, type Scope,
} from "@/lib/api/moderation";
import { createScopedAuthConfig } from "@/lib/api/reviews";
import type { Locale } from "@/lib/kundali/types";
import { formatReviewNumber } from "@/lib/reviews/format";
import { moderationMessages, ReportEvidence, reportPrimary, reportSelect } from "./ReportEvidence";

export function ReportAction({ selection, canCite, locale, owner, onSubmitted, reasonOnly = false }: {
  selection: ReportSelection | null; canCite: boolean; locale: Locale; owner: string;
  onSubmitted: () => void; reasonOnly?: boolean;
}) {
  const auth = useAuthSession();
  const t = moderationMessages[locale];
  const id = useId();
  const [scope, setScope] = useState<Scope | null>(null);
  const [reason, setReason] = useState<Reason | "">("");
  const [includeEvidence, setIncludeEvidence] = useState(!reasonOnly && selection !== null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [consent, setConsent] = useState(false);
  const [status, setStatus] = useState<"idle" | "working" | "submitted">("idle");
  const [issue, setIssue] = useState<ReturnType<typeof reportIssue> | null>(null);
  const pending = useRef<AbortController | null>(null);
  const requestId = useRef<string | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const previewHeading = useRef<HTMLHeadingElement>(null);
  const trigger = useRef<HTMLButtonElement | null>(null);

  useEffect(() => () => pending.current?.abort(), []);
  useEffect(() => { if (scope) heading.current?.focus(); }, [scope]);
  useEffect(() => { if (preview) previewHeading.current?.focus(); }, [preview]);

  function resetPreview() {
    setPreview(null);
    setConsent(false);
    setIssue(null);
    requestId.current = null;
  }

  function begin(next: Scope, button: HTMLButtonElement) {
    trigger.current = button;
    setScope(next);
    setReason("");
    setStatus("idle");
    setIncludeEvidence(!reasonOnly && selection !== null);
    resetPreview();
  }

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!scope || !reason || pending.current || auth.getSnapshot().user?.id !== owner) return;
    const input: PreviewInput = { scope, reason, include_evidence: includeEvidence, selection };
    const controller = new AbortController();
    pending.current = controller;
    const active = () => !controller.signal.aborted && auth.getSnapshot().user?.id === owner;
    setIssue(null);
    setStatus("working");
    const context = { config: createScopedAuthConfig(auth, owner, controller.signal), signal: controller.signal };
    try {
      if (preview && consent && preview.evidence_state !== "unavailable") {
        requestId.current ??= crypto.randomUUID();
        await submitReport(context, { ...input, request_id: requestId.current, preview_binding: preview.binding, consent_granted: true });
        if (active()) {
          setScope(null);
          setPreview(null);
          setConsent(false);
          setStatus("submitted");
          onSubmitted();
          trigger.current?.focus();
        }
      } else {
        const result = await previewReport(context, input);
        if (active()) setPreview(result);
      }
    } catch (error) {
      if (!active()) return;
      const next = reportIssue(error);
      if (next === "stale") resetPreview();
      setIssue(next);
    } finally {
      if (pending.current === controller) pending.current = null;
      if (active()) setStatus((current) => current === "working" ? "idle" : current);
    }
  }

  return <div lang={locale} className="mt-3 min-w-0 space-y-2 border-t border-[var(--kundali-border-subtle)] pt-2">
    <div className="flex flex-wrap gap-2">
      <button type="button" className="chat-action" aria-expanded={scope === "answer"} aria-controls={scope === "answer" ? id : undefined}
        disabled={status === "working"} onClick={(event) => begin("answer", event.currentTarget)}>{t.reportAnswer}</button>
      {canCite ? <button type="button" className="chat-action" aria-expanded={scope === "citation"} aria-controls={scope === "citation" ? id : undefined}
        disabled={status === "working"} onClick={(event) => begin("citation", event.currentTarget)}>{t.reportCitation}</button> : null}
    </div>
    {status === "submitted" ? <p className="text-sm font-semibold" role="status">{t.sent} <a className="underline" href="#assistant-reports">{t.myReports}</a></p> : null}
    {scope ? <form id={id} className="chat-review-form" onSubmit={(event) => void send(event)} aria-labelledby={`${id}-title`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 id={`${id}-title`} ref={heading} tabIndex={-1}>{scope === "answer" ? t.reportAnswer : t.reportCitation}</h4>
        <button type="button" className="chat-action" disabled={status === "working"} onClick={() => {
          setScope(null);
          resetPreview();
          trigger.current?.focus();
        }}>{t.cancel}</button>
      </div>
      <p className="text-sm text-[var(--kundali-muted)]">{t.reportPurpose}</p>
      <label className="grid gap-1 text-sm font-semibold" htmlFor={`${id}-reason`}>{t.reason}
        <select id={`${id}-reason`} className={reportSelect} value={reason} disabled={status === "working"}
          onChange={(event) => { setReason(event.target.value as Reason | ""); resetPreview(); }}>
          <option value="">{t.chooseReason}</option>
          {reportReasons.map((key) => <option value={key} key={key}>{t.reasons[key]}</option>)}
        </select>
      </label>
      {!reasonOnly && selection ? <label className="flex min-h-11 items-center gap-2 text-sm">
        <input type="checkbox" checked={includeEvidence} disabled={status === "working"}
          onChange={(event) => { setIncludeEvidence(event.target.checked); resetPreview(); }} />
        {t.includeEvidence}
      </label> : null}
      {preview ? <>
        <h5 tabIndex={-1} ref={previewHeading}>{t.preview}</h5>
        <p className="text-sm">{t.shared.replace("{reason}", t.reasons[preview.reason])
          .replace("{days}", formatReviewNumber(preview.retention_days, locale))}</p>
        <ReportEvidence evidence={preview.evidence} state={preview.evidence_state} locale={locale} />
        {preview.evidence_state !== "unavailable" ? <label className="flex min-h-11 items-center gap-2 text-sm">
          <input type="checkbox" checked={consent} disabled={status === "working"} onChange={(event) => setConsent(event.target.checked)} />
          {t.consent}
        </label> : <button type="button" className="chat-action" onClick={() => { setIncludeEvidence(false); resetPreview(); }}>{t.switchReasonOnly}</button>}
      </> : null}
      {issue ? <p role="alert" className="text-sm text-[var(--heritage-error)]">{t.errors[issue]}</p> : null}
      <div>
        <button type="submit" className={reportPrimary} disabled={!reason || status === "working" ||
          Boolean(preview && (!consent || preview.evidence_state === "unavailable"))}>
          {status === "working" ? t.loading : preview ? t.submit : t.preview}
        </button>
      </div>
    </form> : null}
  </div>;
}

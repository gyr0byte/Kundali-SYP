"use client";

import Link from "next/link";
import { useEffect, useEffectEvent, useRef, useState } from "react";
import { useAuthSession } from "@/components/auth/AuthSessionProvider";
import type en from "@/i18n/en.json";
import {
  cancelMyReview,
  createScopedAuthConfig,
  getMyReview,
  listMyReviews,
  reviewIssue,
  withdrawMyReviewConsent,
  type ReviewIssue,
  type SubmitterReviewListResponse,
  type SubmitterReviewView,
} from "@/lib/api/reviews";
import type { Locale } from "@/lib/kundali/types";
import { formatReviewNumber, formatReviewTimestamp } from "@/lib/reviews/format";
import type { ReviewCommonMessages } from "../reviews/ReviewEvidenceView";
import { IndependentReviewConsent } from "../reviews/ReviewAgreementPanel";

export type UserReviewMessages = typeof en.userReviews;

const LIMIT = 20;
const sheet = "workspace-review-sheet min-w-0 rounded border border-[var(--kundali-border)] bg-[var(--kundali-surface)]";
const btn = "inline-flex min-h-11 items-center justify-center rounded border border-[var(--kundali-border)] bg-white px-3 py-2 text-sm font-semibold text-[var(--kundali-navy)] hover:bg-[var(--kundali-strip)] disabled:opacity-60";
const dangerBtn = "inline-flex min-h-11 items-center justify-center rounded border border-[var(--kundali-crimson-border)] bg-[var(--kundali-crimson-bg)] px-3 py-2 text-sm font-semibold text-[var(--kundali-crimson)] hover:opacity-90 disabled:opacity-60";
const confirmDangerBtn = "inline-flex min-h-11 items-center justify-center rounded bg-[var(--kundali-crimson)] px-4 py-2 text-sm font-semibold text-white hover:opacity-95 disabled:opacity-60";

type ConfirmAction = { kind: "cancel" | "withdraw"; item: SubmitterReviewView };

function ReviewConfirmDialog({
  pending,
  busy,
  t,
  onClose,
  onConfirm,
}: {
  pending: ConfirmAction;
  busy: boolean;
  t: UserReviewMessages;
  onClose: () => void;
  onConfirm: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current;
    el?.showModal();
    return () => el?.close();
  }, []);

  const isCancel = pending.kind === "cancel";
  return (
    <dialog
      ref={ref}
      aria-labelledby="user-review-dialog-title"
      aria-describedby="user-review-dialog-body"
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) onClose();
      }}
      className="m-auto w-[min(29rem,calc(100%-2rem))] rounded border border-[var(--kundali-border)] bg-white p-5 text-[var(--kundali-ink)] shadow-lg backdrop:bg-[var(--kundali-navy)]/55"
    >
      <h2 id="user-review-dialog-title" className="text-lg font-semibold text-[var(--kundali-navy)]">
        {isCancel ? t.cancelConfirmTitle : t.withdrawConfirmTitle}
      </h2>
      <p className="mt-1 font-mono text-xs text-[var(--kundali-muted)] [overflow-wrap:anywhere]">
        {pending.item.review_id}
      </p>
      <p id="user-review-dialog-body" className="mt-3 text-sm leading-relaxed text-[var(--kundali-ink)]">
        {isCancel ? t.cancelConfirmBody : t.withdrawConfirmBody}
      </p>
      <div className="mt-5 flex flex-wrap justify-end gap-2">
        <button type="button" className={btn} disabled={busy} onClick={onClose}>
          {t.keepOpen}
        </button>
        <button type="button" className={confirmDangerBtn} disabled={busy} onClick={onConfirm}>
          {busy ? (isCancel ? t.cancelling : t.withdrawing) : t.confirmProceed}
        </button>
      </div>
      <p role="status" className="sr-only">
        {busy ? (isCancel ? t.cancelling : t.withdrawing) : ""}
      </p>
    </dialog>
  );
}

export function UserReviewsPanel({
  ownerId,
  locale,
  t,
  common,
  apiBaseUrl,
}: {
  ownerId: string;
  locale: Locale;
  t: UserReviewMessages;
  common: ReviewCommonMessages;
  apiBaseUrl?: string;
}) {
  const session = useAuthSession();
  const [offset, setOffset] = useState(0);
  const [revision, setRevision] = useState(0);
  const [page, setPage] = useState<SubmitterReviewListResponse | null>(null);
  const [selected, setSelected] = useState<SubmitterReviewView | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [errorIssue, setErrorIssue] = useState<ReviewIssue | null>(null);
  const loading = page === null && errorIssue === null;
  const [notice, setNotice] = useState<"cancelSuccess" | "withdrawSuccess" | null>(null);
  const [confirmAction, setConfirmAction] = useState<ConfirmAction | null>(null);
  const [mutating, setMutating] = useState(false);

  const listCtrl = useRef<AbortController | null>(null);
  const detailCtrl = useRef<AbortController | null>(null);
  const mutCtrl = useRef<AbortController | null>(null);

  const runLoad = useEffectEvent(async (signal: AbortSignal) => {
    const cfg = createScopedAuthConfig(session, ownerId, signal, { baseUrl: apiBaseUrl });
    return listMyReviews(cfg, { limit: LIMIT, offset }, signal);
  });

  useEffect(() => {
    const ctrl = new AbortController();
    listCtrl.current = ctrl;
    void runLoad(ctrl.signal)
      .then((res) => {
        if (ctrl.signal.aborted) return;
        if (offset > 0 && offset >= res.total) {
          setOffset(Math.max(0, Math.floor((res.total - 1) / LIMIT) * LIMIT));
          return;
        }
        setPage(res);
        setSelected((prev) =>
          prev ? (res.items.find((row) => row.review_id === prev.review_id) ?? null) : null,
        );
      })
      .catch((err: unknown) => {
        if (ctrl.signal.aborted) return;
        setErrorIssue(reviewIssue(err));
      });
    return () => {
      ctrl.abort();
      if (listCtrl.current === ctrl) listCtrl.current = null;
    };
  }, [ownerId, offset, revision]);

  useEffect(
    () => () => {
      detailCtrl.current?.abort();
      mutCtrl.current?.abort();
    },
    [],
  );

  function refresh(nextOffset = offset, preserveIssue = false) {
    listCtrl.current?.abort();
    setPage(null);
    if (!preserveIssue) setErrorIssue(null);
    setOffset(nextOffset);
    setRevision((n) => n + 1);
  }

  async function openDetail(reviewId: string) {
    detailCtrl.current?.abort();
    const ctrl = new AbortController();
    detailCtrl.current = ctrl;
    setDetailLoading(true);
    setErrorIssue(null);
    try {
      const cfg = createScopedAuthConfig(session, ownerId, ctrl.signal, { baseUrl: apiBaseUrl });
      const fresh = await getMyReview(cfg, reviewId, ctrl.signal);
      if (!ctrl.signal.aborted) setSelected(fresh);
    } catch (err: unknown) {
      if (!ctrl.signal.aborted) {
        setErrorIssue(reviewIssue(err));
      }
    } finally {
      if (!ctrl.signal.aborted) setDetailLoading(false);
    }
  }

  async function executeConfirmed() {
    if (!confirmAction || mutCtrl.current) return;
    const ctrl = new AbortController();
    mutCtrl.current = ctrl;
    setMutating(true);
    setErrorIssue(null);
    setNotice(null);
    try {
      const cfg = createScopedAuthConfig(session, ownerId, ctrl.signal, { baseUrl: apiBaseUrl });
      const updated =
        confirmAction.kind === "cancel"
          ? await cancelMyReview(cfg, confirmAction.item.review_id, ctrl.signal)
          : await withdrawMyReviewConsent(cfg, confirmAction.item.review_id, ctrl.signal);
      if (!ctrl.signal.aborted) {
        setSelected(updated);
        setNotice(confirmAction.kind === "cancel" ? "cancelSuccess" : "withdrawSuccess");
        setConfirmAction(null);
        refresh();
      }
    } catch (err: unknown) {
      if (!ctrl.signal.aborted) {
        const mapped = reviewIssue(err);
        setErrorIssue(mapped);
        setConfirmAction(null);
        if (mapped === "conflict" || mapped === "notFound") refresh(offset, true);
      }
    } finally {
      if (mutCtrl.current === ctrl) mutCtrl.current = null;
      if (!ctrl.signal.aborted) setMutating(false);
    }
  }

  const isOpen = (row: SubmitterReviewView) => row.status === "submitted" || row.status === "assigned";
  const columns = [t.colDate, t.colScope, t.colReason, t.colStatus, t.colDecision, t.colActions];

  return (
    <div className="space-y-4">
      <div
        role="note"
        className="rounded border border-[var(--kundali-border)] bg-[var(--kundali-strip)] px-4 py-3 text-xs leading-relaxed text-[var(--kundali-ink)]"
      >
        {common.honestFraming}
      </div>

      {notice ? (
        <div
          role="status"
          className="rounded border border-[var(--kundali-emerald-border)] bg-[var(--kundali-emerald-bg)] px-4 py-3 text-sm font-medium text-[var(--kundali-emerald)]"
        >
          {t[notice]}
        </div>
      ) : null}

      {errorIssue ? (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-2 rounded border border-[var(--kundali-crimson-border)] bg-[var(--kundali-crimson-bg)] px-4 py-3 text-sm text-[var(--kundali-crimson)]"
        >
          <span>{common.errors[errorIssue]}</span>
          {errorIssue === "session" ? (
            <Link href="/login?redirect=/user/reviews" className="font-semibold underline">
              {t.signInLink}
            </Link>
          ) : null}
        </div>
      ) : null}

      <section className={sheet} aria-labelledby="user-review-requests">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--kundali-border)] px-4 py-3 sm:px-5">
          <h2 id="user-review-requests" className="text-base font-semibold text-[var(--kundali-navy)]">{t.requestsHeading}</h2>
          <div className="flex flex-wrap items-center gap-2">
            <Link href="/user/assistant" className={btn}>
              {t.openAssistant}
            </Link>
            <button type="button" className={btn} disabled={loading} onClick={() => refresh()}>
              {t.refresh}
            </button>
          </div>
        </div>

        {loading && !page ? (
          <p role="status" className="p-5 text-sm text-[var(--kundali-muted)]">
            {t.loading}
          </p>
        ) : page && page.items.length === 0 ? (
          <div className="space-y-3 p-5">
            <h3 className="text-base font-semibold text-[var(--kundali-navy)]">{t.emptyTitle}</h3>
            <p className="max-w-xl text-sm leading-relaxed text-[var(--kundali-muted)]">
              {t.emptyBody}
            </p>
          </div>
        ) : page ? (
          <>
            <table role="table" className="block w-full text-start text-sm sm:table">
              <caption className="sr-only">{t.title}</caption>
              <thead
                role="rowgroup"
                className="sr-only bg-[var(--kundali-strip)] sm:not-sr-only sm:table-header-group"
              >
                <tr role="row">
                  {columns.map((col) => (
                    <th
                      role="columnheader"
                      key={col}
                      scope="col"
                      className="px-3 py-2 text-start font-semibold"
                    >
                      {col}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody role="rowgroup" className="block sm:table-row-group">
                {page.items.map((row) => (
                  <tr
                    role="row"
                    key={row.review_id}
                    className="block border-b border-[var(--kundali-border-subtle)] p-3 last:border-b-0 sm:table-row sm:p-0"
                  >
                    {[
                      <span key="date" className="tabular-data">
                        {formatReviewTimestamp(row.created_at, locale, common.evidence.none)}
                      </span>,
                      common.scopes[row.evidence_scope],
                      common.submissionReasons[row.submission_reason],
                      <div key="status" className="space-y-1">
                        <span className="workspace-review-state" data-state={row.status}>
                          {common.statuses[row.status]}
                        </span>
                        {row.evidence_purged_at ? (
                          <p className="text-xs text-[var(--kundali-muted)]">
                            {t.evidencePurgedNotice}
                          </p>
                        ) : null}
                      </div>,
                      row.decision ? (
                        <div key="dec" className="space-y-0.5">
                          <p className="font-semibold">
                            {common.decisions[row.decision.decision]}
                          </p>
                          {row.decision.reason_code ? (
                            <p className="text-xs text-[var(--kundali-muted)]">
                              {common.reasonCodes[row.decision.reason_code]}
                            </p>
                          ) : null}
                          {row.decision.notes_redacted_at ? (
                            <p className="text-xs text-[var(--kundali-muted)]">
                              {t.notesRedactedNotice}
                            </p>
                          ) : null}
                        </div>
                      ) : (
                        common.evidence.none
                      ),
                      <div key="act" className="flex flex-wrap gap-1.5">
                        <button
                          type="button"
                          className={btn}
                          disabled={detailLoading}
                          onClick={() => void openDetail(row.review_id)}
                        >
                          {t.inspect}
                        </button>
                        {isOpen(row) ? (
                          <button
                            type="button"
                            className={btn}
                            disabled={mutating}
                            onClick={() => setConfirmAction({ kind: "cancel", item: row })}
                          >
                            {t.cancelAction}
                          </button>
                        ) : null}
                        {!row.consent_withdrawn_at ? (
                          <button
                            type="button"
                            className={dangerBtn}
                            disabled={mutating}
                            onClick={() => setConfirmAction({ kind: "withdraw", item: row })}
                          >
                            {t.withdrawAction}
                          </button>
                        ) : null}
                      </div>,
                    ].map((cell, idx) => (
                      <td
                        role="cell"
                        key={columns[idx]}
                        className="grid min-w-0 grid-cols-[minmax(5.5rem,.8fr)_minmax(0,1.2fr)] items-start gap-2 py-1.5 [overflow-wrap:anywhere] sm:table-cell sm:px-3 sm:py-2.5 sm:align-top"
                      >
                        <span
                          aria-hidden="true"
                          className="font-semibold text-[var(--kundali-muted)] sm:hidden"
                        >
                          {columns[idx]}
                        </span>
                        <div className="min-w-0">{cell}</div>
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>

            {page.total > 0 ? (
              <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--kundali-border)] p-3 sm:px-5">
                <p role="status" className="text-sm tabular-data text-[var(--kundali-muted)]">
                  {t.range
                    .replace("{start}", formatReviewNumber(page.items.length ? offset + 1 : 0, locale))
                    .replace("{end}", formatReviewNumber(offset + page.items.length, locale))
                    .replace("{total}", formatReviewNumber(page.total, locale))}
                </p>
                <div className="flex gap-2">
                  <button
                    type="button"
                    className={btn}
                    disabled={offset === 0 || loading}
                    onClick={() => refresh(Math.max(0, offset - LIMIT))}
                  >
                    {t.previous}
                  </button>
                  <button
                    type="button"
                    className={btn}
                    disabled={offset + LIMIT >= page.total || loading}
                    onClick={() => refresh(offset + LIMIT)}
                  >
                    {t.next}
                  </button>
                </div>
              </div>
            ) : null}
          </>
        ) : null}
      </section>

      {selected ? (
        <section className={`${sheet} p-4 sm:p-5`} aria-label={t.detailHeading}>
          {!selected.evidence_purged_at && !selected.consent_withdrawn_at ? (
            <IndependentReviewConsent key={selected.review_id} id={selected.review_id} locale={locale}
              config={(signal) => createScopedAuthConfig(session, ownerId, signal, { baseUrl: apiBaseUrl })} />
          ) : null}
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--kundali-border-subtle)] pb-3">
            <div>
              <h3 className="text-base font-semibold text-[var(--kundali-navy)]">
                {t.detailHeading}
              </h3>
              <p className="font-mono text-xs text-[var(--kundali-muted)] [overflow-wrap:anywhere]">
                {selected.review_id}
              </p>
            </div>
            <button type="button" className={btn} onClick={() => setSelected(null)}>
              {t.closeDetail}
            </button>
          </div>
          <dl className="mt-3 divide-y divide-[var(--kundali-border-subtle)] text-sm">
            <div className="grid gap-1 py-2 sm:grid-cols-[12rem_minmax(0,1fr)] sm:gap-4">
              <dt className="text-xs font-semibold text-[var(--kundali-muted)]">{t.colStatus}</dt>
              <dd>{common.statuses[selected.status]}</dd>
            </div>
            <div className="grid gap-1 py-2 sm:grid-cols-[12rem_minmax(0,1fr)] sm:gap-4">
              <dt className="text-xs font-semibold text-[var(--kundali-muted)]">
                {common.evidence.createdAt}
              </dt>
              <dd className="tabular-data">
                {formatReviewTimestamp(selected.created_at, locale, common.evidence.none)}
              </dd>
            </div>
            {selected.evidence_purged_at ? (
              <div className="grid gap-1 py-2 sm:grid-cols-[12rem_minmax(0,1fr)] sm:gap-4">
                <dt className="text-xs font-semibold text-[var(--kundali-muted)]">
                  {common.evidence.purgedAt}
                </dt>
                <dd className="tabular-data">
                  {formatReviewTimestamp(selected.evidence_purged_at, locale, common.evidence.none)} —{" "}
                  {t.evidencePurgedNotice}
                </dd>
              </div>
            ) : null}
            {selected.consent_withdrawn_at ? (
              <div className="grid gap-1 py-2 sm:grid-cols-[12rem_minmax(0,1fr)] sm:gap-4">
                <dt className="text-xs font-semibold text-[var(--kundali-muted)]">
                  {common.evidence.withdrawnAt}
                </dt>
                <dd className="tabular-data">
                  {formatReviewTimestamp(selected.consent_withdrawn_at, locale, common.evidence.none)} —{" "}
                  {t.consentWithdrawnNotice}
                </dd>
              </div>
            ) : null}
            {selected.decision ? (
              <>
                <div className="grid gap-1 py-2 sm:grid-cols-[12rem_minmax(0,1fr)] sm:gap-4">
                  <dt className="text-xs font-semibold text-[var(--kundali-muted)]">
                    {t.colDecision}
                  </dt>
                  <dd className="font-semibold">{common.decisions[selected.decision.decision]}</dd>
                </div>
                {selected.decision.reviewer_display_name ? (
                  <div className="grid gap-1 py-2 sm:grid-cols-[12rem_minmax(0,1fr)] sm:gap-4">
                    <dt className="text-xs font-semibold text-[var(--kundali-muted)]">
                      {t.reviewerName}
                    </dt>
                    <dd>{selected.decision.reviewer_display_name}</dd>
                  </div>
                ) : null}
                {selected.decision.reason_code ? (
                  <div className="grid gap-1 py-2 sm:grid-cols-[12rem_minmax(0,1fr)] sm:gap-4">
                    <dt className="text-xs font-semibold text-[var(--kundali-muted)]">
                      {common.evidence.reasonCode}
                    </dt>
                    <dd>{common.reasonCodes[selected.decision.reason_code]}</dd>
                  </div>
                ) : null}
                {selected.decision.notes_redacted_at ? (
                  <div className="grid gap-1 py-2 sm:grid-cols-[12rem_minmax(0,1fr)] sm:gap-4">
                    <dt className="text-xs font-semibold text-[var(--kundali-muted)]">
                      {t.reviewerNote}
                    </dt>
                    <dd className="text-[var(--kundali-muted)]">{t.notesRedactedNotice}</dd>
                  </div>
                ) : (
                  <>
                    {selected.decision.reviewer_note ? (
                      <div className="grid gap-1 py-2 sm:grid-cols-[12rem_minmax(0,1fr)] sm:gap-4">
                        <dt className="text-xs font-semibold text-[var(--kundali-muted)]">
                          {t.reviewerNote}
                        </dt>
                        <dd className="whitespace-pre-wrap [overflow-wrap:anywhere]">
                          {selected.decision.reviewer_note}
                        </dd>
                      </div>
                    ) : null}
                    {selected.decision.proposed_text ? (
                      <div className="grid gap-1 py-2 sm:grid-cols-[12rem_minmax(0,1fr)] sm:gap-4">
                        <dt className="text-xs font-semibold text-[var(--kundali-muted)]">
                          {t.proposedText}
                        </dt>
                        <dd className="whitespace-pre-wrap [overflow-wrap:anywhere]">
                          {selected.decision.proposed_text}
                        </dd>
                      </div>
                    ) : null}
                  </>
                )}
              </>
            ) : null}
          </dl>
        </section>
      ) : null}

      {confirmAction ? (
        <ReviewConfirmDialog
          pending={confirmAction}
          busy={mutating}
          t={t}
          onClose={() => setConfirmAction(null)}
          onConfirm={() => void executeConfirmed()}
        />
      ) : null}
    </div>
  );
}

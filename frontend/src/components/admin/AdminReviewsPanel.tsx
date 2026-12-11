"use client";

import { useEffect, useEffectEvent, useRef, useState } from "react";
import { useAuthSession } from "@/components/auth/AuthSessionProvider";
import {
  createScopedAuthConfig,
  getAdminReviewDetail,
  listAdminReviews,
  releaseAdminReview,
  REVIEW_STATUSES,
  reviewIssue,
  type ReviewerQueueListResponse,
  type ReviewerReviewDetailView,
  type ReviewIssue,
  type ReviewStatus,
} from "@/lib/api/reviews";
import type { Locale } from "@/lib/kundali/types";
import { formatReviewNumber, formatReviewTimestamp } from "@/lib/reviews/format";
import { ReviewEvidenceView, type ReviewCommonMessages } from "../reviews/ReviewEvidenceView";
import { ReviewAgreementPanel } from "../reviews/ReviewAgreementPanel";
import { adminButton, adminSheet, type AdminMessages } from "./AdminDataView";

const LIMIT = 20;
const primary = "min-h-11 rounded bg-[var(--kundali-navy)] px-4 py-2 text-sm font-semibold text-white hover:bg-[var(--kundali-navy-hover)] disabled:opacity-60";
const selectClass = "min-h-11 rounded border border-[var(--kundali-border)] bg-white px-2 text-sm";

function AdminReleaseDialog({
  reviewId,
  busy,
  t,
  onClose,
  onConfirm,
}: {
  reviewId: string;
  busy: boolean;
  t: AdminMessages;
  onClose: () => void;
  onConfirm: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current;
    el?.showModal();
    return () => el?.close();
  }, []);

  return (
    <dialog
      ref={ref}
      aria-labelledby="admin-release-title"
      aria-describedby="admin-release-body"
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) onClose();
      }}
      className="m-auto w-[min(28rem,calc(100%-2rem))] rounded border border-[var(--kundali-border)] bg-white p-5 text-[var(--kundali-ink)] shadow-lg backdrop:bg-[var(--kundali-navy)]/55"
    >
      <h2 id="admin-release-title" className="text-lg font-semibold text-[var(--kundali-navy)]">
        {t.releaseAssignment}
      </h2>
      <p className="mt-1 font-mono text-xs text-[var(--kundali-muted)] [overflow-wrap:anywhere]">
        {reviewId}
      </p>
      <p id="admin-release-body" className="mt-3 text-sm leading-relaxed">
        {t.releaseAssignmentBody}
      </p>
      <div className="mt-5 flex flex-wrap justify-end gap-2">
        <button type="button" className={adminButton} disabled={busy} onClick={onClose}>
          {t.cancel}
        </button>
        <button type="button" className={primary} disabled={busy} onClick={onConfirm}>
          {busy ? t.submitting : t.confirm}
        </button>
      </div>
      <p role="status" className="sr-only">
        {busy ? t.submitting : ""}
      </p>
    </dialog>
  );
}

export function AdminReviewsPanel({
  actorId,
  locale,
  t,
  common,
  onDenied,
}: {
  actorId: string;
  locale: Locale;
  t: AdminMessages;
  common: ReviewCommonMessages;
  onDenied: (issue: "expired" | "forbidden") => void;
}) {
  const auth = useAuthSession();
  const [statusFilter, setStatusFilter] = useState<ReviewStatus | "">("");
  const [offset, setOffset] = useState(0);
  const [revision, setRevision] = useState(0);
  const [page, setPage] = useState<ReviewerQueueListResponse | null>(null);
  const [detail, setDetail] = useState<ReviewerReviewDetailView | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [mutating, setMutating] = useState(false);
  const [releaseId, setReleaseId] = useState<string | null>(null);
  const [notice, setNotice] = useState<"releaseDone" | null>(null);
  const [issue, setIssue] = useState<ReviewIssue | null>(null);
  const loadingList = page === null && issue === null;

  const listCtrl = useRef<AbortController | null>(null);
  const detailCtrl = useRef<AbortController | null>(null);
  const mutCtrl = useRef<AbortController | null>(null);

  function refresh(nextOffset = offset, preserveIssue = false) {
    listCtrl.current?.abort();
    setPage(null);
    if (!preserveIssue) setIssue(null);
    setOffset(nextOffset);
    setRevision((n) => n + 1);
  }

  function handleAdminError(err: unknown) {
    const mapped = reviewIssue(err);
    if (mapped === "session" || mapped === "forbidden") {
      setDetail(null);
      setPage(null);
      setReleaseId(null);
      onDenied(mapped === "session" ? "expired" : "forbidden");
      return;
    }
    if (mapped === "notFound") {
      setDetail(null);
    }
    setIssue(mapped);
    if (mapped === "conflict" || mapped === "notFound") refresh(offset, true);
  }

  const onEffectError = useEffectEvent((err: unknown) => {
    handleAdminError(err);
  });

  const runLoad = useEffectEvent(async (signal: AbortSignal) => {
    const cfg = createScopedAuthConfig(auth, actorId, signal);
    return listAdminReviews(
      cfg,
      { statuses: statusFilter ? [statusFilter] : undefined, limit: LIMIT, offset },
      signal,
    );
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
      })
      .catch((err: unknown) => {
        if (!ctrl.signal.aborted) onEffectError(err);
      });
    return () => {
      ctrl.abort();
      if (listCtrl.current === ctrl) listCtrl.current = null;
    };
  }, [actorId, statusFilter, offset, revision]);

  useEffect(
    () => () => {
      detailCtrl.current?.abort();
      mutCtrl.current?.abort();
    },
    [],
  );

  async function inspect(reviewId: string) {
    detailCtrl.current?.abort();
    const ctrl = new AbortController();
    detailCtrl.current = ctrl;
    setLoadingDetail(true);
    setIssue(null);
    setNotice(null);
    try {
      const cfg = createScopedAuthConfig(auth, actorId, ctrl.signal);
      const res = await getAdminReviewDetail(cfg, reviewId, ctrl.signal);
      if (!ctrl.signal.aborted) setDetail(res);
    } catch (err: unknown) {
      if (!ctrl.signal.aborted) handleAdminError(err);
    } finally {
      if (!ctrl.signal.aborted) setLoadingDetail(false);
    }
  }

  async function confirmRelease() {
    if (!releaseId || mutCtrl.current) return;
    const ctrl = new AbortController();
    mutCtrl.current = ctrl;
    setMutating(true);
    setIssue(null);
    setNotice(null);
    try {
      const cfg = createScopedAuthConfig(auth, actorId, ctrl.signal);
      await releaseAdminReview(cfg, releaseId, ctrl.signal);
      if (!ctrl.signal.aborted) {
        setReleaseId(null);
        setNotice("releaseDone");
        if (detail && detail.review_id === releaseId) {
          setDetail({ ...detail, status: "submitted", is_assigned_to_viewer: false, assigned_at: null });
        }
        refresh();
      }
    } catch (err: unknown) {
      if (!ctrl.signal.aborted) {
        setReleaseId(null);
        handleAdminError(err);
      }
    } finally {
      if (mutCtrl.current === ctrl) mutCtrl.current = null;
      if (!ctrl.signal.aborted) setMutating(false);
    }
  }

  const columns = [t.date, t.reviewsScope, t.reviewsReason, t.status, t.reviewsLanguage, t.actions];

  return (
    <div className="space-y-4">
      <ReviewAgreementPanel locale={locale} common={common} inspect={(id) => void inspect(id)} config={(signal) => createScopedAuthConfig(auth, actorId, signal)} />
      <div
        role="note"
        className="rounded border border-[var(--kundali-border)] bg-[var(--kundali-strip)] px-4 py-3 text-xs leading-relaxed text-[var(--kundali-ink)]"
      >
        {t.reviewsReadOnlyNote}
      </div>

      {notice ? (
        <p
          role="status"
          className="rounded border border-[var(--kundali-emerald-border)] bg-[var(--kundali-emerald-bg)] p-3 text-sm font-medium text-[var(--kundali-emerald)]"
        >
          {t[notice]}
        </p>
      ) : null}

      {issue ? (
        <p
          role="alert"
          className="rounded border border-[var(--kundali-crimson-border)] bg-[var(--kundali-crimson-bg)] p-3 text-sm text-[var(--kundali-crimson)]"
        >
          {common.errors[issue]}
        </p>
      ) : null}

      {detail ? (
        <div className="role-oversight space-y-4">
          <div className="role-selection-toolbar flex flex-wrap items-center justify-between gap-2">
            <button type="button" className={adminButton} onClick={() => setDetail(null)}>
              {t.backToReviews}
            </button>
            <div className="flex flex-wrap items-center gap-2">
              <span className="role-state" data-state={detail.status}>
                {common.statuses[detail.status]}
              </span>
              {detail.status === "assigned" ? (
                <button
                  type="button"
                  className={adminButton}
                  disabled={mutating}
                  onClick={() => setReleaseId(detail.review_id)}
                >
                  {t.releaseAssignment}
                </button>
              ) : null}
            </div>
          </div>

          {loadingDetail ? (
            <p role="status" className={`${adminSheet} p-4 text-sm text-[var(--kundali-muted)]`}>
              {t.loading}
            </p>
          ) : (
            <ReviewEvidenceView detail={detail} locale={locale} t={common} />
          )}
        </div>
      ) : (
        <section className={adminSheet} aria-label={t.reviews}>
          <div className="role-filters flex flex-wrap items-end gap-3 border-b border-[var(--kundali-border)] p-3 sm:px-5">
            <div className="grid gap-1 text-sm font-semibold">
              <label htmlFor="admin-review-status">{t.status}</label>
              <select
                id="admin-review-status"
                className={selectClass}
                value={statusFilter}
                onChange={(event) => {
                  const next = REVIEW_STATUSES.find((s) => s === event.target.value) ?? "";
                  listCtrl.current?.abort();
                  setPage(null);
                  setIssue(null);
                  setStatusFilter(next);
                  setOffset(0);
                  setNotice(null);
                  setRevision((n) => n + 1);
                }}
              >
                <option value="">{t.all}</option>
                {REVIEW_STATUSES.map((st) => (
                  <option key={st} value={st}>
                    {common.statuses[st]}
                  </option>
                ))}
              </select>
            </div>
            <button
              type="button"
              className={`${adminButton} ms-auto`}
              disabled={loadingList}
              onClick={() => {
                setNotice(null);
                refresh();
              }}
            >
              {t.refresh}
            </button>
          </div>

          {loadingList && !page ? (
            <p role="status" className="p-4 text-sm text-[var(--kundali-muted)]">
              {t.loading}
            </p>
          ) : page && page.items.length === 0 ? (
            <p role="status" className="p-4 text-sm">
              {t.noRecords}
            </p>
          ) : page ? (
            <>
              <table role="table" className="role-registry block w-full text-start text-sm sm:table">
                <caption className="sr-only">{t.reviews}</caption>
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
                          {formatReviewTimestamp(row.created_at, locale, t.none)}
                        </span>,
                        common.scopes[row.evidence_scope],
                        common.submissionReasons[row.submission_reason],
                        <span key="status" className="role-state" data-state={row.status}>{common.statuses[row.status]}</span>,
                        <span key="lang" className="font-mono text-xs uppercase">
                          {row.language}
                        </span>,
                        <div key="actions" className="flex flex-wrap gap-1.5">
                          <button
                            type="button"
                            className={adminButton}
                            disabled={loadingDetail}
                            onClick={() => void inspect(row.review_id)}
                          >
                            {t.inspect}
                          </button>
                          {row.status === "assigned" ? (
                            <button
                              type="button"
                              className={adminButton}
                              disabled={mutating}
                              onClick={() => {
                                setNotice(null);
                                setReleaseId(row.review_id);
                              }}
                            >
                              {t.releaseAssignment}
                            </button>
                          ) : null}
                        </div>,
                      ].map((cell, idx) => (
                        <td
                          role="cell"
                          key={columns[idx]}
                          className="grid min-w-0 grid-cols-[minmax(5rem,.8fr)_minmax(0,1.2fr)] items-start gap-2 py-1.5 [overflow-wrap:anywhere] sm:table-cell sm:px-3 sm:py-2.5 sm:align-top"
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
                      className={adminButton}
                      disabled={offset === 0 || loadingList}
                      onClick={() => refresh(Math.max(0, offset - LIMIT))}
                    >
                      {t.previous}
                    </button>
                    <button
                      type="button"
                      className={adminButton}
                      disabled={offset + LIMIT >= page.total || loadingList}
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
      )}

      {releaseId ? (
        <AdminReleaseDialog
          reviewId={releaseId}
          busy={mutating}
          t={t}
          onClose={() => setReleaseId(null)}
          onConfirm={() => void confirmRelease()}
        />
      ) : null}
    </div>
  );
}

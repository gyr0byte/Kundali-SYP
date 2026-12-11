"use client";

import contributionEn from "@/i18n/contribution.en.json";
import contributionNe from "@/i18n/contribution.ne.json";

import Link from "next/link";
import { useEffect, useEffectEvent, useRef, useState, type FormEvent } from "react";
import { useAuthSession } from "@/components/auth/AuthSessionProvider";
import type astroEn from "@/i18n/astrologer.en.json";
import {
  claimReview,
  createScopedAuthConfig,
  decideReview,
  getReviewerDetail,
  listReviewQueue,
  MAX_PROPOSED_TEXT_CHARS,
  MAX_REVIEWER_NOTE_CHARS,
  releaseReview,
  REVIEW_DECISIONS,
  REVIEW_REASON_CODES,
  reviewIssue,
  validateDecisionInput,
  type DecisionValidationError,
  type ReviewDecisionType,
  type ReviewerQueueItemView,
  type ReviewerQueueListResponse,
  type ReviewerReviewDetailView,
  type ReviewIssue,
  type ReviewReasonCode,
  type ReviewStatus,
} from "@/lib/api/reviews";
import type { Locale } from "@/lib/kundali/types";
import { formatReviewNumber, formatReviewTimestamp } from "@/lib/reviews/format";
import { ReviewEvidenceView, type ReviewCommonMessages } from "../reviews/ReviewEvidenceView";
import { ReviewAgreementPanel } from "../reviews/ReviewAgreementPanel";

export type AstrologerMessages = typeof astroEn;

type QueueTab = "available" | "assigned" | "completed";

const TAB_STATUSES: Record<QueueTab, readonly ReviewStatus[]> = {
  available: ["submitted"],
  assigned: ["assigned"],
  completed: ["verified", "correction_requested", "rejected"],
};

const LIMIT = 20;
export const initialReviewQueueQuery = { statuses: TAB_STATUSES.available, limit: LIMIT, offset: 0 };
const sheet = "role-sheet min-w-0 rounded border border-[var(--kundali-border)] bg-white";
const btn = "inline-flex min-h-11 items-center justify-center rounded border border-[var(--kundali-border)] bg-white px-3 py-2 text-sm font-semibold text-[var(--kundali-navy)] hover:bg-[var(--kundali-strip)] disabled:opacity-60";
const primary = "inline-flex min-h-11 items-center justify-center rounded bg-[var(--kundali-navy)] px-4 py-2 text-sm font-semibold text-white hover:bg-[var(--kundali-navy-hover)] disabled:opacity-60";

function ReleaseConfirmDialog({
  reviewId,
  busy,
  t,
  onClose,
  onConfirm,
}: {
  reviewId: string;
  busy: boolean;
  t: AstrologerMessages;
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
      aria-labelledby="astro-release-title"
      aria-describedby="astro-release-body"
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) onClose();
      }}
      className="m-auto w-[min(28rem,calc(100%-2rem))] rounded border border-[var(--kundali-border)] bg-white p-5 text-[var(--kundali-ink)] shadow-lg backdrop:bg-[var(--kundali-navy)]/55"
    >
      <h2 id="astro-release-title" className="text-lg font-semibold text-[var(--kundali-navy)]">
        {t.releaseConfirmTitle}
      </h2>
      <p className="mt-1 font-mono text-xs text-[var(--kundali-muted)] [overflow-wrap:anywhere]">
        {reviewId}
      </p>
      <p id="astro-release-body" className="mt-3 text-sm leading-relaxed">
        {t.releaseConfirmBody}
      </p>
      <div className="mt-5 flex flex-wrap justify-end gap-2">
        <button type="button" className={btn} disabled={busy} onClick={onClose}>
          {t.cancel}
        </button>
        <button type="button" className={primary} disabled={busy} onClick={onConfirm}>
          {busy ? t.releasing : t.confirmRelease}
        </button>
      </div>
      <p role="status" className="sr-only">
        {busy ? t.releasing : ""}
      </p>
    </dialog>
  );
}

export function AstrologerReviewPanel({
  userId,
  userRole,
  locale,
  t,
  common,
  onAccessLost,
  initialPage,
  onStartContribution,
}: {
  userId: string;
  userRole: "astrologer" | "admin";
  locale: Locale;
  t: AstrologerMessages;
  common: ReviewCommonMessages;
  onAccessLost: (kind: "auth" | "forbidden") => void;
  initialPage: ReviewerQueueListResponse | null;
  onStartContribution: (reviewId: string) => void;
}) {
  const session = useAuthSession();
  const isPractitioner = userRole === "astrologer";

  const [tab, setTab] = useState<QueueTab>("available");
  const [offset, setOffset] = useState(0);
  const [revision, setRevision] = useState(0);
  const [hasInitialPage] = useState(initialPage !== null);
  const [queuePage, setQueuePage] = useState(initialPage);
  const [detail, setDetail] = useState<ReviewerReviewDetailView | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [mutating, setMutating] = useState(false);
  const [confirmReleaseId, setConfirmReleaseId] = useState<string | null>(null);

  const [notice, setNotice] = useState<"claimedNotice" | "releasedNotice" | "decisionSavedNotice" | null>(null);
  const [issue, setIssue] = useState<ReviewIssue | null>(null);
  const loadingQueue = queuePage === null && issue === null;

  // Decision form state — require deliberate outcome selection.
  const [decision, setDecision] = useState<ReviewDecisionType | "">("");
  const [reasonCode, setReasonCode] = useState<ReviewReasonCode | "">("");
  const [reviewerNote, setReviewerNote] = useState("");
  const [proposedText, setProposedText] = useState("");
  const [formValidation, setFormValidation] = useState<DecisionValidationError | null>(null);

  const queueCtrl = useRef<AbortController | null>(null);
  const detailCtrl = useRef<AbortController | null>(null);
  const mutCtrl = useRef<AbortController | null>(null);

  function refreshQueue(nextOffset = offset, preserveIssue = false) {
    queueCtrl.current?.abort();
    setQueuePage(null);
    if (!preserveIssue) setIssue(null);
    setOffset(nextOffset);
    setRevision((n) => n + 1);
  }

  function handleReviewError(err: unknown) {
    const mapped = reviewIssue(err);
    if (mapped === "session" || mapped === "forbidden") {
      // Never retain inaccessible review evidence after authorisation loss.
      setDetail(null);
      setQueuePage(null);
      setConfirmReleaseId(null);
      onAccessLost(mapped === "session" ? "auth" : "forbidden");
      return;
    }
    if (mapped === "notFound") {
      setDetail(null);
    }
    setIssue(mapped);
    if (mapped === "conflict" || mapped === "notFound") {
      refreshQueue(offset, true);
    }
  }

  const onEffectError = useEffectEvent((err: unknown) => {
    handleReviewError(err);
  });

  const runQueue = useEffectEvent(async (signal: AbortSignal) => {
    const cfg = createScopedAuthConfig(session, userId, signal);
    return listReviewQueue(cfg, { statuses: TAB_STATUSES[tab], limit: LIMIT, offset }, signal);
  });

  useEffect(() => {
    if (hasInitialPage && revision === 0 && tab === "available" && offset === 0) return;
    const ctrl = new AbortController();
    queueCtrl.current = ctrl;
    void runQueue(ctrl.signal)
      .then((res) => {
        if (ctrl.signal.aborted) return;
        if (offset > 0 && offset >= res.total) {
          setOffset(Math.max(0, Math.floor((res.total - 1) / LIMIT) * LIMIT));
          return;
        }
        setQueuePage(res);
      })
      .catch((err: unknown) => {
        if (!ctrl.signal.aborted) onEffectError(err);
      });
    return () => {
      ctrl.abort();
      if (queueCtrl.current === ctrl) queueCtrl.current = null;
    };
  }, [userId, tab, offset, revision, hasInitialPage]);

  useEffect(
    () => () => {
      detailCtrl.current?.abort();
      mutCtrl.current?.abort();
    },
    [],
  );

  function resetFormForDetail(nextDetail: ReviewerReviewDetailView) {
    setDetail(nextDetail);
    setDecision("");
    setReasonCode("");
    setReviewerNote("");
    setProposedText("");
    setFormValidation(null);
  }

  async function inspectItem(reviewId: string) {
    detailCtrl.current?.abort();
    const ctrl = new AbortController();
    detailCtrl.current = ctrl;
    setLoadingDetail(true);
    setIssue(null);
    setNotice(null);
    try {
      const cfg = createScopedAuthConfig(session, userId, ctrl.signal);
      const loaded = await getReviewerDetail(cfg, reviewId, ctrl.signal);
      if (!ctrl.signal.aborted) {
        resetFormForDetail(loaded);
      }
    } catch (err: unknown) {
      if (!ctrl.signal.aborted) handleReviewError(err);
    } finally {
      if (!ctrl.signal.aborted) setLoadingDetail(false);
    }
  }

  async function handleClaim(reviewId: string) {
    if (!isPractitioner || mutCtrl.current) return;
    const ctrl = new AbortController();
    mutCtrl.current = ctrl;
    setMutating(true);
    setIssue(null);
    setNotice(null);
    try {
      const cfg = createScopedAuthConfig(session, userId, ctrl.signal);
      const claimed = await claimReview(cfg, reviewId, ctrl.signal);
      if (!ctrl.signal.aborted) {
        resetFormForDetail(claimed);
        setNotice("claimedNotice");
        setTab("assigned");
        refreshQueue(0);
      }
    } catch (err: unknown) {
      if (!ctrl.signal.aborted) handleReviewError(err);
    } finally {
      if (mutCtrl.current === ctrl) mutCtrl.current = null;
      if (!ctrl.signal.aborted) setMutating(false);
    }
  }

  async function handleConfirmRelease() {
    if (!isPractitioner || !confirmReleaseId || mutCtrl.current) return;
    const ctrl = new AbortController();
    mutCtrl.current = ctrl;
    setMutating(true);
    setIssue(null);
    setNotice(null);
    try {
      const cfg = createScopedAuthConfig(session, userId, ctrl.signal);
      await releaseReview(cfg, confirmReleaseId, ctrl.signal);
      if (!ctrl.signal.aborted) {
        setDetail(null);
        setConfirmReleaseId(null);
        setNotice("releasedNotice");
        setTab("available");
        refreshQueue(0);
      }
    } catch (err: unknown) {
      if (!ctrl.signal.aborted) {
        setConfirmReleaseId(null);
        handleReviewError(err);
      }
    } finally {
      if (mutCtrl.current === ctrl) mutCtrl.current = null;
      if (!ctrl.signal.aborted) setMutating(false);
    }
  }

  async function handleSubmitDecision(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!isPractitioner || !detail || mutCtrl.current) return;
    const validationErr = validateDecisionInput({
      decision,
      reason_code: reasonCode,
      reviewer_note: reviewerNote,
      proposed_text: proposedText,
    });
    setFormValidation(validationErr);
    if (validationErr || !decision) return;

    const ctrl = new AbortController();
    mutCtrl.current = ctrl;
    setMutating(true);
    setIssue(null);
    setNotice(null);
    try {
      const cfg = createScopedAuthConfig(session, userId, ctrl.signal);
      const decided = await decideReview(
        cfg,
        detail.review_id,
        {
          decision,
          expected_evidence_sha256: detail.evidence_sha256,
          reason_code: reasonCode || null,
          reviewer_note: reviewerNote.trim() || null,
          proposed_text: decision === "correction_requested" && proposedText.trim()
            ? proposedText.trim()
            : null,
        },
        ctrl.signal,
      );
      if (!ctrl.signal.aborted) {
        setDetail(decided);
        setNotice("decisionSavedNotice");
        refreshQueue(0);
      }
    } catch (err: unknown) {
      if (!ctrl.signal.aborted) handleReviewError(err);
    } finally {
      if (mutCtrl.current === ctrl) mutCtrl.current = null;
      if (!ctrl.signal.aborted) setMutating(false);
    }
  }

  const columns = [t.colDate, t.colScope, t.colReason, t.colStatus, t.colLanguage, t.colActions];
  const noteChars = [...reviewerNote.trim()].length;
  const proposedChars = [...proposedText.trim()].length;
  const liveValidation = validateDecisionInput({
    decision,
    reason_code: reasonCode,
    reviewer_note: reviewerNote,
    proposed_text: proposedText,
  });
  const liveContentError =
    liveValidation === "personalInfo" ||
    liveValidation === "linksDisallowed" ||
    liveValidation === "noteTooLong" ||
    liveValidation === "proposedTooLong" ||
    liveValidation === "proposedDisallowed"
      ? liveValidation
      : null;
  const activeValidation = formValidation ?? liveContentError;
  const requiresRationale = decision === "correction_requested" || decision === "rejected";
  const canSubmitDecision = !mutating && liveValidation === null;

  const canDecideLoaded =
    isPractitioner &&
    detail !== null &&
    detail.status === "assigned" &&
    detail.is_assigned_to_viewer &&
    detail.decision === null &&
    detail.evidence_available;

  function renderRowActions(row: ReviewerQueueItemView) {
    if (!isPractitioner) {
      return (
        <button
          type="button"
          className={btn}
          disabled={loadingDetail}
          onClick={() => void inspectItem(row.review_id)}
        >
          {t.inspect}
        </button>
      );
    }
    if (row.status === "submitted") {
      return (
        <button
          type="button"
          className={primary}
          disabled={mutating}
          onClick={() => void handleClaim(row.review_id)}
        >
          {mutating ? t.claiming : t.claim}
        </button>
      );
    }
    if (row.status === "assigned" && row.is_assigned_to_viewer) {
      return (
        <div className="flex flex-wrap gap-1.5">
          <button
            type="button"
            className={primary}
            disabled={loadingDetail}
            onClick={() => void inspectItem(row.review_id)}
          >
            {t.inspect}
          </button>
          <button
            type="button"
            className={btn}
            disabled={mutating}
            onClick={() => setConfirmReleaseId(row.review_id)}
          >
            {t.release}
          </button>
        </div>
      );
    }
    return (
      <button
        type="button"
        className={btn}
        disabled={loadingDetail}
        onClick={() => void inspectItem(row.review_id)}
      >
        {t.inspect}
      </button>
    );
  }

  return (
    <div className="space-y-4">
      {isPractitioner ? <ReviewAgreementPanel locale={locale} common={common} config={(signal) => createScopedAuthConfig(session, userId, signal)} /> : null}
      {!isPractitioner ? (
        <div
          role="note"
          className="flex flex-wrap items-center justify-between gap-2 rounded border border-[var(--kundali-border)] bg-[var(--kundali-strip)] px-4 py-3 text-sm text-[var(--kundali-ink)]"
        >
          <p className="min-w-0 flex-1 leading-relaxed">{t.adminReadOnlyNotice}</p>
          <Link href="/admin" className={btn}>
            {t.openAdminReviews}
          </Link>
        </div>
      ) : null}

      {notice ? (
        <div
          role="status"
          className="rounded border border-[var(--kundali-emerald-border)] bg-[var(--kundali-emerald-bg)] px-4 py-3 text-sm font-medium text-[var(--kundali-emerald)]"
        >
          {t[notice]}
        </div>
      ) : null}

      {issue ? (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-2 rounded border border-[var(--kundali-crimson-border)] bg-[var(--kundali-crimson-bg)] px-4 py-3 text-sm text-[var(--kundali-crimson)]"
        >
          <span>{common.errors[issue]}</span>
          {issue === "staleDigest" && detail ? (
            <button
              type="button"
              className={btn}
              disabled={loadingDetail}
              onClick={() => void inspectItem(detail.review_id)}
            >
              {t.reloadEvidence}
            </button>
          ) : null}
        </div>
      ) : null}

      {detail ? (
        <div className="space-y-4">
          <div className="role-selection-toolbar flex flex-wrap items-center justify-between gap-2">
            <button
              type="button"
              className={btn}
              onClick={() => {
                setDetail(null);
                setIssue(null);
                refreshQueue();
              }}
            >
              {t.backToQueue}
            </button>
            <div className="flex flex-wrap items-center gap-2">
              <span className="role-state" data-state={detail.status}>
                {common.statuses[detail.status]}
              </span>
              {isPractitioner && !loadingDetail && detail.evidence_available && detail.decision?.decided_by_viewer &&
                !detail.decision.notes_redacted_at && !detail.consent_withdrawn_at && !detail.evidence_purged_at &&
                (detail.status === "verified" || detail.status === "correction_requested") && (
                  <button type="button" className={btn} disabled={mutating} onClick={() => onStartContribution(detail.review_id)}>{(locale === "ne" ? contributionNe : contributionEn).reviewStart}</button>
                )}
              {canDecideLoaded ? (
                <button
                  type="button"
                  className={btn}
                  disabled={mutating}
                  onClick={() => setConfirmReleaseId(detail.review_id)}
                >
                  {t.release}
                </button>
              ) : null}
            </div>
          </div>

          {canDecideLoaded && !loadingDetail ? (
            <div className="role-review-context flex flex-wrap items-center justify-between gap-x-3">
              <p className="min-w-0 text-xs text-[var(--kundali-muted)]">{t.reviewReference} <span className="font-mono wrap-anywhere">{detail.review_id}</span></p>
              <a href="#practitioner-decision" className="inline-flex min-h-11 items-center rounded text-sm font-semibold text-[var(--kundali-navy)] underline underline-offset-4 xl:hidden">
                {t.decisionHeading}
              </a>
            </div>
          ) : null}

          {loadingDetail ? (
            <p role="status" className={`${sheet} p-5 text-sm text-[var(--kundali-muted)]`}>
              {t.loadingDetail}
            </p>
          ) : (
            <div
              className={
                canDecideLoaded
                  ? "grid min-w-0 items-start gap-4 xl:grid-cols-[minmax(0,1.25fr)_minmax(20rem,0.9fr)]"
                  : "space-y-4"
              }
            >
              <div id="practitioner-evidence" tabIndex={-1} className="min-w-0 scroll-mt-4">
                <ReviewEvidenceView detail={detail} locale={locale} t={common} />
              </div>

              {canDecideLoaded ? (
                <section
                  className={`${sheet} role-decision p-4 sm:p-5`}
                  aria-labelledby="practitioner-decision"
                >
                  <h3 id="practitioner-decision" tabIndex={-1} className="scroll-mt-4 border-b border-[var(--kundali-border-subtle)] pb-2 text-base font-semibold text-[var(--kundali-navy)]">
                    {t.decisionHeading}
                  </h3>
                  <p className="mt-2 text-xs leading-relaxed text-[var(--kundali-muted)]">
                    {t.reviewReference} <span className="font-mono wrap-anywhere">{detail.review_id}</span>
                  </p>
                  <a href="#practitioner-evidence" className="inline-flex min-h-11 items-center py-1 text-sm font-semibold text-[var(--kundali-navy)] underline underline-offset-4 xl:hidden">
                    {common.evidence.claimHeading}
                  </a>
                  <p className="mt-2 text-xs leading-relaxed text-[var(--kundali-muted)]">
                    {common.honestFraming}
                  </p>
                  <form className="mt-4 space-y-3.5" noValidate onSubmit={(e) => void handleSubmitDecision(e)}>
                    <div>
                      <div className="flex flex-wrap items-baseline justify-between gap-2">
                        <label
                          htmlFor="astro-decision-type"
                          className="text-sm font-semibold text-[var(--kundali-navy)]"
                        >
                          {t.decisionTypeLabel}
                        </label>
                        <span className="text-xs font-medium text-[var(--kundali-muted)]">
                          {t.requiredLabel}
                        </span>
                      </div>
                      <select
                        id="astro-decision-type"
                        value={decision}
                        required
                        disabled={mutating}
                        onChange={(e) => {
                          const next = e.target.value as ReviewDecisionType | "";
                          setDecision(next);
                          if (next !== "correction_requested") setProposedText("");
                          setFormValidation(null);
                        }}
                        className="mt-1 min-h-11 w-full rounded border border-[var(--kundali-border)] bg-white px-2 text-sm"
                      >
                        <option value="">{t.selectDecision}</option>
                        {REVIEW_DECISIONS.map((entry) => (
                          <option key={entry} value={entry}>
                            {common.decisions[entry]}
                          </option>
                        ))}
                      </select>
                    </div>

                    <div>
                      <div className="flex flex-wrap items-baseline justify-between gap-2">
                        <label
                          htmlFor="astro-reason-code"
                          className="text-sm font-semibold text-[var(--kundali-navy)]"
                        >
                          {t.reasonCodeLabel}
                        </label>
                        <span className="text-xs font-medium text-[var(--kundali-muted)]">
                          {requiresRationale
                            ? t.requiredLabel
                            : decision === "verified"
                              ? t.optionalLabel
                              : t.requiredForCorrectionOrReject}
                        </span>
                      </div>
                      <select
                        id="astro-reason-code"
                        value={reasonCode}
                        required={requiresRationale}
                        disabled={mutating}
                        onChange={(e) => {
                          setReasonCode(e.target.value as ReviewReasonCode | "");
                          setFormValidation(null);
                        }}
                        className="mt-1 min-h-11 w-full rounded border border-[var(--kundali-border)] bg-white px-2 text-sm"
                      >
                        <option value="">{t.selectReason}</option>
                        {REVIEW_REASON_CODES.map((code) => (
                          <option key={code} value={code}>
                            {common.reasonCodes[code]}
                          </option>
                        ))}
                      </select>
                    </div>

                    <div>
                      <div className="flex flex-wrap items-baseline justify-between gap-2">
                        <label
                          htmlFor="astro-reviewer-note"
                          className="text-sm font-semibold text-[var(--kundali-navy)]"
                        >
                          {t.reviewerNoteLabel}
                        </label>
                        <span className="text-xs tabular-data text-[var(--kundali-muted)]">
                          {requiresRationale
                            ? `${t.requiredLabel} · `
                            : decision === "verified"
                              ? `${t.optionalLabel} · `
                              : ""}
                          {t.charsRemaining
                            .replace("{count}", formatReviewNumber(noteChars, locale))
                            .replace("{max}", formatReviewNumber(MAX_REVIEWER_NOTE_CHARS, locale))}
                        </span>
                      </div>
                      <p className="mt-1 text-xs leading-relaxed text-[var(--kundali-muted)]">
                        {t.privacyGuidance}
                      </p>
                      <textarea
                        id="astro-reviewer-note"
                        rows={4}
                        required={requiresRationale}
                        maxLength={MAX_REVIEWER_NOTE_CHARS}
                        value={reviewerNote}
                        disabled={mutating}
                        onChange={(e) => {
                          setReviewerNote(e.target.value);
                          setFormValidation(null);
                        }}
                        className="mt-1 w-full rounded border border-[var(--kundali-border)] bg-[var(--kundali-cream)] px-3 py-2 text-sm leading-relaxed"
                      />
                    </div>

                    {decision === "correction_requested" ? (
                      <div>
                        <div className="flex flex-wrap items-baseline justify-between gap-2">
                          <label
                            htmlFor="astro-proposed-text"
                            className="text-sm font-semibold text-[var(--kundali-navy)]"
                          >
                            {t.proposedTextLabel}
                          </label>
                          <span className="text-xs tabular-data text-[var(--kundali-muted)]">
                            {t.charsRemaining
                              .replace("{count}", formatReviewNumber(proposedChars, locale))
                              .replace(
                                "{max}",
                                formatReviewNumber(MAX_PROPOSED_TEXT_CHARS, locale),
                              )}
                          </span>
                        </div>
                        <p className="mt-0.5 text-xs text-[var(--kundali-muted)]">
                          {t.optionalForCorrection}
                        </p>
                        <textarea
                          id="astro-proposed-text"
                          rows={4}
                          maxLength={MAX_PROPOSED_TEXT_CHARS}
                          value={proposedText}
                          disabled={mutating}
                          onChange={(e) => {
                            setProposedText(e.target.value);
                            setFormValidation(null);
                          }}
                          className="mt-1 w-full rounded border border-[var(--kundali-border)] bg-[var(--kundali-cream)] px-3 py-2 text-sm leading-relaxed"
                        />
                      </div>
                    ) : null}

                    {activeValidation ? (
                      <p role="alert" className="text-sm text-[var(--kundali-crimson)]">
                        {t.validationErrors[activeValidation]}
                      </p>
                    ) : liveValidation !== null ? (
                      <p className="text-xs leading-relaxed text-[var(--kundali-muted)]">
                        {t.formRequirementHint}
                      </p>
                    ) : null}

                    <button
                      type="submit"
                      className={`${primary} w-full`}
                      disabled={!canSubmitDecision}
                    >
                      {mutating ? t.submittingDecision : t.submitDecision}
                    </button>
                  </form>
                </section>
              ) : null}
            </div>
          )}
        </div>
      ) : (
        <section className={sheet} aria-label={t.reviewQueue}>
          <div className="role-filters flex flex-wrap items-center justify-between gap-2 border-b border-[var(--kundali-border)] p-3 sm:px-5">
            <div role="group" aria-label={t.reviewQueue} className="role-queue-tabs flex flex-wrap gap-1.5">
              {(
                [
                  ["available", t.tabAvailable],
                  ["assigned", t.tabAssigned],
                  ["completed", t.tabCompleted],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  aria-pressed={tab === key}
                  onClick={() => {
                    if (key === tab) return;
                    queueCtrl.current?.abort();
                    setQueuePage(null);
                    setIssue(null);
                    setTab(key);
                    setOffset(0);
                    setRevision((n) => n + 1);
                    setNotice(null);
                  }}
                  className={`min-h-11 rounded border px-3 py-2 text-sm font-semibold ${
                    tab === key
                      ? "border-[var(--kundali-navy)] bg-[var(--kundali-navy)] text-white"
                      : "border-[var(--kundali-border)] bg-white text-[var(--kundali-ink)] hover:bg-[var(--kundali-strip)]"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
            <button
              type="button"
              className={btn}
              disabled={loadingQueue}
              onClick={() => refreshQueue()}
            >
              {t.refresh}
            </button>
          </div>

          {loadingQueue && !queuePage ? (
            <p role="status" className="p-5 text-sm text-[var(--kundali-muted)]">
              {t.loadingQueue}
            </p>
          ) : queuePage && queuePage.items.length === 0 ? (
            <p role="status" className="p-5 text-sm text-[var(--kundali-muted)]">
              {t.emptyQueue}
            </p>
          ) : queuePage ? (
            <>
              <table role="table" className="role-registry block w-full text-start text-sm sm:table">
                <caption className="sr-only">{t.reviewQueue}</caption>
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
                  {queuePage.items.map((row) => (
                    <tr
                      role="row"
                      key={row.review_id}
                      className="block border-b border-[var(--kundali-border-subtle)] p-3 last:border-b-0 sm:table-row sm:p-0"
                    >
                      {[
                        <div key="d" className="role-record">
                          <time dateTime={row.created_at} className="tabular-data">{formatReviewTimestamp(row.created_at, locale, common.evidence.none)}</time>
                          <span className="role-record-id">{t.reviewReference} <span className="font-mono">{row.review_id}</span></span>
                        </div>,
                        common.scopes[row.evidence_scope],
                        common.submissionReasons[row.submission_reason],
                        <span key="status" className="role-state" data-state={row.status}>{common.statuses[row.status]}</span>,
                        <span key="l" className="font-mono text-xs uppercase">
                          {row.language}
                        </span>,
                        renderRowActions(row),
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

              {queuePage.total > 0 ? (
                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--kundali-border)] p-3 sm:px-5">
                  <p role="status" className="text-sm tabular-data text-[var(--kundali-muted)]">
                    {t.range
                      .replace(
                        "{start}",
                        formatReviewNumber(queuePage.items.length ? offset + 1 : 0, locale),
                      )
                      .replace("{end}", formatReviewNumber(offset + queuePage.items.length, locale))
                      .replace("{total}", formatReviewNumber(queuePage.total, locale))}
                  </p>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      className={btn}
                      disabled={offset === 0 || loadingQueue}
                      onClick={() => refreshQueue(Math.max(0, offset - LIMIT))}
                    >
                      {t.previous}
                    </button>
                    <button
                      type="button"
                      className={btn}
                      disabled={offset + LIMIT >= queuePage.total || loadingQueue}
                      onClick={() => refreshQueue(offset + LIMIT)}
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

      {confirmReleaseId ? (
        <ReleaseConfirmDialog
          reviewId={confirmReleaseId}
          busy={mutating}
          t={t}
          onClose={() => setConfirmReleaseId(null)}
          onConfirm={() => void handleConfirmRelease()}
        />
      ) : null}
    </div>
  );
}

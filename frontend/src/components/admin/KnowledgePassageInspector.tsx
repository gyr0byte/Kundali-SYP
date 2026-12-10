"use client";

import { OperationalReveal } from "@/components/design/OperationalReveal";
import { useEffect, useId, useRef, useState } from "react";
import { useAuthSession } from "@/components/auth/AuthSessionProvider";
import {
  approveChunkEditorial,
  approvePassageDisplay,
  knowledgeIssue,
  rejectChunkEditorial,
  reviewPassageExplanation,
  revokePassageDisplay,
  type KnowledgeChunkDetail,
  type KnowledgeIssue,
  type KnowledgeSourceDetail,
} from "@/lib/api/knowledge";
import { createScopedAuthConfig } from "@/lib/api/reviews";
import { splitMetadataEntries } from "@/lib/knowledge/format";
import type { Locale } from "@/lib/kundali/types";
import { formatReviewNumber, formatReviewTimestamp } from "@/lib/reviews/format";
import { adminButton, adminSheet } from "./AdminDataView";
import type { KnowledgeMessages } from "./KnowledgeImportDialog";

const primaryBtn =
  "min-h-11 rounded bg-[var(--kundali-navy)] px-4 py-2 text-sm font-semibold text-white hover:bg-[var(--kundali-navy-hover)] disabled:opacity-60";
const dangerBtn =
  "min-h-11 rounded border border-[var(--kundali-crimson-border)] bg-[var(--kundali-crimson-bg)] px-4 py-2 text-sm font-semibold text-[var(--kundali-crimson)] hover:opacity-90 disabled:opacity-60";

function PassageReasonDialog({
  mode,
  citationId,
  busy,
  kt,
  onClose,
  onConfirm,
}: {
  mode: "reject_editorial" | "revoke_display";
  citationId: string;
  busy: boolean;
  kt: KnowledgeMessages;
  onClose: () => void;
  onConfirm: (reason: string) => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const inputId = useId();
  const [reason, setReason] = useState("");

  useEffect(() => {
    const el = ref.current;
    el?.showModal();
    return () => el?.close();
  }, []);

  const title = mode === "reject_editorial" ? kt.rejectEditorialTitle : kt.revokeDisplayTitle;
  const body = mode === "reject_editorial" ? kt.rejectEditorialBody : kt.revokeDisplayBody;

  return (
    <dialog
      ref={ref}
      aria-labelledby="passage-reason-title"
      aria-describedby="passage-reason-body"
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) onClose();
      }}
      className="m-auto w-[min(30rem,calc(100%-1.5rem))] rounded border border-[var(--kundali-border)] bg-white p-5 text-[var(--kundali-ink)] shadow-lg backdrop:bg-[var(--kundali-navy)]/55"
    >
      <h3 id="passage-reason-title" className="text-lg font-semibold text-[var(--kundali-navy)]">
        {title}
      </h3>
      <p className="mt-1 font-mono text-xs text-[var(--kundali-muted)] [overflow-wrap:anywhere]">
        {citationId}
      </p>
      <p id="passage-reason-body" className="mt-3 text-sm leading-relaxed">
        {body}
      </p>
      <div className="mt-4">
        <label htmlFor={inputId} className="block text-xs font-semibold text-[var(--kundali-ink)]">
          {kt.reasonLabel}
        </label>
        <textarea
          id={inputId}
          rows={3}
          maxLength={500}
          value={reason}
          disabled={busy}
          placeholder={kt.reasonPlaceholder}
          onChange={(event) => setReason(event.target.value)}
          className="mt-1 w-full rounded border border-[var(--kundali-border)] bg-white p-2.5 text-sm text-[var(--kundali-ink)]"
        />
      </div>
      <div className="mt-5 flex flex-wrap justify-end gap-2">
        <button type="button" className={adminButton} disabled={busy} onClick={onClose}>
          {kt.cancel}
        </button>
        <button
          type="button"
          className={dangerBtn}
          disabled={busy || reason.trim().length < 3}
          onClick={() => onConfirm(reason.trim())}
        >
          {busy ? kt.submitting : kt.confirmAction}
        </button>
      </div>
    </dialog>
  );
}

export function KnowledgePassageInspector({
  actorId,
  source,
  chunk,
  locale,
  kt,
  onDenied,
  onUnavailable,
  onUpdated,
  onError,
}: {
  actorId: string;
  source: KnowledgeSourceDetail;
  chunk: KnowledgeChunkDetail;
  locale: Locale;
  kt: KnowledgeMessages;
  onDenied: (issue: "expired" | "forbidden") => void;
  onUnavailable: () => void;
  onUpdated: (signal: AbortSignal, saved: boolean, focus: boolean) => Promise<void>;
  onError: (issue: KnowledgeIssue) => void;
}) {
  const auth = useAuthSession();
  const editorialAckId = useId();
  const editorialRefId = useId();
  const displayAckId = useId();
  const displayRefId = useId();
  const explanationAckId = useId();
  const explanationRefId = useId();
  const mutCtrl = useRef<AbortController | null>(null);

  const [editorialAck, setEditorialAck] = useState(false);
  const [editorialRef, setEditorialRef] = useState("");
  const [showReassess, setShowReassess] = useState(false);
  const [displayAck, setDisplayAck] = useState(false);
  const [displayRef, setDisplayRef] = useState("");
  const [explanationAck, setExplanationAck] = useState(false);
  const [explanationRef, setExplanationRef] = useState("");
  const [dialogMode, setDialogMode] = useState<"reject_editorial" | "revoke_display" | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => () => mutCtrl.current?.abort(), []);

  function reportError(issue: KnowledgeIssue) {
    if (issue === "expired" || issue === "forbidden") onDenied(issue);
    else if (issue === "unavailable") onUnavailable();
    else onError(issue);
  }

  async function runAction(
    task: (signal: AbortSignal) => Promise<void>,
    explanationReview = false,
  ) {
    if (busy) return;
    mutCtrl.current?.abort();
    const ctrl = new AbortController();
    mutCtrl.current = ctrl;
    setBusy(true);
    try {
      await task(ctrl.signal);
      if (!ctrl.signal.aborted) {
        setDialogMode(null);
        setEditorialAck(false);
        setEditorialRef("");
        setShowReassess(false);
        setDisplayAck(false);
        setDisplayRef("");
        setExplanationAck(false);
        setExplanationRef("");
        await onUpdated(ctrl.signal, true, explanationReview);
      }
    } catch (err) {
      if (ctrl.signal.aborted) return;
      const mapped = knowledgeIssue(err);
      reportError(mapped);
      if (explanationReview && mapped === "conflict") {
        setExplanationAck(false);
        setExplanationRef("");
        try {
          await onUpdated(ctrl.signal, false, true);
        } catch (refreshError) {
          if (!ctrl.signal.aborted) reportError(knowledgeIssue(refreshError));
        }
      }
    } finally {
      if (mutCtrl.current === ctrl) mutCtrl.current = null;
      if (!ctrl.signal.aborted) setBusy(false);
    }
  }

  const isRightsWithdrawn =
    source.rights_clearance_status === "withdrawn" || source.rights_status === "excluded";
  const isEditorialWithdrawn = !isRightsWithdrawn && source.withdrawn_at !== null;
  const isWithdrawn = isRightsWithdrawn || isEditorialWithdrawn;
  const activeApproval = chunk.active_display_approval;
  const explanationReviewed = chunk.explanation_status === "reviewed";
  const canReviewExplanation =
    !isWithdrawn && !source.readiness.has_newer_published_version &&
    chunk.explanation_status !== "ineligible";
  const editorialReady =
    chunk.editorial_status === "approved" &&
    Boolean(chunk.editorial_review) &&
    Boolean(chunk.editorial_reviewed_at);
  const displayUnlocked =
    !isWithdrawn &&
    !source.readiness.has_newer_published_version &&
    source.readiness.rights_cleared &&
    editorialReady &&
    !chunk.active_display_approval;

  const locatorParts = splitMetadataEntries(chunk.locator, locale);
  const applicabilityParts = splitMetadataEntries(chunk.applicability, locale);
  const technicalMetadata = [...locatorParts.technical, ...applicabilityParts.technical];

  const editorialLabel =
    chunk.editorial_status === "approved"
      ? kt.editorialApproved
      : chunk.editorial_status === "rejected"
        ? kt.editorialRejected
        : kt.editorialPending;

  return (
    <OperationalReveal className="role-passage-inspector space-y-3 sm:space-y-4">
      <section className={`${adminSheet} p-3.5 sm:p-5`}>
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--kundali-border-subtle)] pb-3">
          <div className="min-w-0">
            <h3 className="text-base font-semibold text-[var(--kundali-navy)] [overflow-wrap:anywhere]">
              {kt.passageHeading}: <span className="font-mono text-sm">{chunk.chunk_key}</span>
            </h3>
            <p className="mt-0.5 font-mono text-xs text-[var(--kundali-muted)] [overflow-wrap:anywhere]">
              {chunk.citation_id}
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5 text-xs font-semibold">
            <span
              className={`rounded border px-2 py-0.5 ${
                chunk.editorial_status === "approved"
                  ? "border-[var(--kundali-emerald-border)] bg-[var(--kundali-emerald-bg)] text-[var(--kundali-emerald)]"
                  : chunk.editorial_status === "rejected"
                    ? "border-[var(--kundali-crimson-border)] bg-[var(--kundali-crimson-bg)] text-[var(--kundali-crimson)]"
                    : "border-[var(--kundali-border)] bg-[var(--kundali-strip)] text-[var(--kundali-ink)]"
              }`}
            >
              {editorialLabel}
            </span>
            {chunk.active_display_approval ? (
              <span className="rounded border border-[var(--kundali-emerald-border)] bg-[var(--kundali-emerald-bg)] px-2 py-0.5 text-[var(--kundali-emerald)]">
                {kt.approvalActive}
              </span>
            ) : null}
          </div>
        </div>

        <div className="mt-3 space-y-3.5">
          <div>
            <h4 className="text-xs font-semibold text-[var(--kundali-muted)]">
              {kt.originalTextHeading}
            </h4>
            <blockquote
              lang={chunk.language}
              className="role-original-text mt-1.5 rounded border border-[var(--kundali-border-subtle)] border-l-2 border-l-[var(--kundali-navy)] bg-[var(--kundali-cream)] px-4 py-3.5 text-[15px] leading-7 text-[var(--kundali-ink)] [overflow-wrap:anywhere]"
            >
              {chunk.content}
            </blockquote>
          </div>

          <div className="grid gap-3 border-t border-[var(--kundali-border-subtle)] pt-3 sm:grid-cols-2 sm:gap-5">
            <div>
              <h4 className="text-xs font-semibold text-[var(--kundali-muted)]">
                {kt.locatorHeading}
              </h4>
              <dl className="mt-2 divide-y divide-[var(--kundali-border-subtle)] text-xs">
                {locatorParts.readable.map((entry) => (
                  <div key={entry.rawKey} className="flex justify-between gap-3 py-1.5 first:pt-0 last:pb-0">
                    <dt className="font-semibold text-[var(--kundali-muted)]">{entry.label}</dt>
                    <dd
                      className={`text-end text-[var(--kundali-ink)] [overflow-wrap:anywhere] ${
                        entry.isMono ? "font-mono" : "tabular-data font-medium"
                      }`}
                    >
                      {entry.value}
                    </dd>
                  </div>
                ))}
              </dl>
            </div>

            <div className="border-t border-[var(--kundali-border-subtle)] pt-3 sm:border-t-0 sm:border-l sm:pt-0 sm:ps-5">
              <h4 className="text-xs font-semibold text-[var(--kundali-muted)]">
                {kt.applicabilityHeading}
              </h4>
              <dl className="mt-2 divide-y divide-[var(--kundali-border-subtle)] text-xs">
                {applicabilityParts.readable.map((entry) => (
                  <div key={entry.rawKey} className="flex justify-between gap-3 py-1.5 first:pt-0 last:pb-0">
                    <dt className="font-semibold text-[var(--kundali-muted)]">{entry.label}</dt>
                    <dd
                      className={`text-end text-[var(--kundali-ink)] [overflow-wrap:anywhere] ${
                        entry.isMono ? "font-mono" : "tabular-data font-medium"
                      }`}
                    >
                      {entry.value}
                    </dd>
                  </div>
                ))}
              </dl>
            </div>
          </div>

          <div
            className={`rounded border px-3 py-2 text-xs ${
              chunk.safety_passed
                ? "border-[var(--kundali-emerald-border)] bg-[var(--kundali-emerald-bg)] text-[var(--kundali-ink)]"
                : "border-[var(--kundali-crimson-border)] bg-[var(--kundali-crimson-bg)] text-[var(--kundali-crimson)]"
            }`}
          >
            <p className="font-semibold">{kt.safetyLabel}</p>
            <p className="mt-0.5">{chunk.safety_passed ? kt.safetyPass : kt.safetyFail}</p>
          </div>

          <details className="rounded border border-[var(--kundali-border-subtle)] bg-[var(--kundali-strip)] px-3 py-2 text-xs">
            <summary className="cursor-pointer font-semibold text-[var(--kundali-navy)]">
              {kt.technicalDigests}
            </summary>
            <dl className="mt-2 space-y-1.5">
              <div>
                <dt className="font-semibold text-[var(--kundali-muted)]">{kt.contentSha}</dt>
                <dd className="font-mono [overflow-wrap:anywhere]">{chunk.content_sha256}</dd>
              </div>
              {technicalMetadata.map((entry) => (
                <div key={entry.rawKey}>
                  <dt className="font-semibold text-[var(--kundali-muted)]">{entry.label}</dt>
                  <dd className="font-mono [overflow-wrap:anywhere]">{entry.value}</dd>
                </div>
              ))}
              {chunk.editorial_review ? (
                <div>
                  <dt className="font-semibold text-[var(--kundali-muted)]">
                    {kt.editorialRefLabel}
                  </dt>
                  <dd className="[overflow-wrap:anywhere]">{chunk.editorial_review}</dd>
                </div>
              ) : null}
              {chunk.editorial_reviewed_at ? (
                <div>
                  <dt className="font-semibold text-[var(--kundali-muted)]">{kt.timestamp}</dt>
                  <dd className="tabular-data">
                    {formatReviewTimestamp(chunk.editorial_reviewed_at, locale, "—")}
                  </dd>
                </div>
              ) : null}
              {chunk.editorial_reviewed_by ? (
                <div>
                  <dt className="font-semibold text-[var(--kundali-muted)]">{kt.actorId}</dt>
                  <dd className="font-mono [overflow-wrap:anywhere]">
                    {chunk.editorial_reviewed_by}
                  </dd>
                </div>
              ) : null}
            </dl>
          </details>
        </div>
      </section>

      {isRightsWithdrawn ? (
        <section className="rounded border border-[var(--kundali-crimson-border)] bg-[var(--kundali-crimson-bg)] p-4 text-sm text-[var(--kundali-crimson)]">
          <p className="font-semibold">{kt.rightsWithdrawnTerminalTitle}</p>
          <p className="mt-1 text-xs leading-relaxed text-[var(--kundali-ink)]">
            {kt.rightsWithdrawnPassageLocked}
          </p>
        </section>
      ) : isEditorialWithdrawn ? (
        <section className="rounded border border-[var(--kundali-amber-border)] bg-[var(--kundali-amber-bg)] p-4 text-sm text-[var(--kundali-ink)]">
          <p className="font-semibold">{kt.editorialWithdrawnTitle}</p>
          <p className="mt-1 text-xs leading-relaxed">{kt.editorialWithdrawnPassageLocked}</p>
        </section>
      ) : (
        <>
          <section className={`${adminSheet} space-y-3 p-3.5 sm:p-5`}>
            <h4 className="role-panel-title text-sm font-semibold text-[var(--kundali-navy)]">
              {kt.editorialAssessmentHeading}
            </h4>

            {editorialReady && !showReassess ? (
              <div className="space-y-2.5 rounded border border-[var(--kundali-emerald-border)] bg-[var(--kundali-emerald-bg)] p-3 text-xs">
                <p className="font-semibold text-[var(--kundali-emerald)]">
                  {kt.editorialApprovedRecordTitle}
                </p>
                <p className="text-[var(--kundali-ink)] [overflow-wrap:anywhere]">
                  {chunk.editorial_review}
                </p>
                <p className="tabular-data text-[var(--kundali-muted)]">
                  {formatReviewTimestamp(chunk.editorial_reviewed_at, locale, "—")}
                </p>
                <div className="flex flex-wrap gap-2 pt-1">
                  <button
                    type="button"
                    className={adminButton}
                    disabled={busy}
                    onClick={() => setShowReassess(true)}
                  >
                    {kt.reassessEditorialButton}
                  </button>
                  <button
                    type="button"
                    className={dangerBtn}
                    disabled={busy}
                    onClick={() => setDialogMode("reject_editorial")}
                  >
                    {kt.rejectEditorialButton}
                  </button>
                </div>
              </div>
            ) : (
              <>
                {chunk.editorial_status === "rejected" && chunk.editorial_review ? (
                  <div className="space-y-1 rounded border border-[var(--kundali-crimson-border)] bg-[var(--kundali-crimson-bg)] p-3 text-xs">
                    <p className="font-semibold text-[var(--kundali-crimson)]">
                      {kt.editorialRejectedRecordTitle}
                    </p>
                    <p className="text-[var(--kundali-ink)] [overflow-wrap:anywhere]">
                      {chunk.editorial_review}
                    </p>
                    {chunk.editorial_reviewed_at ? (
                      <p className="tabular-data text-[var(--kundali-muted)]">
                        {formatReviewTimestamp(chunk.editorial_reviewed_at, locale, "—")}
                      </p>
                    ) : null}
                  </div>
                ) : null}
                <div className="flex items-start gap-2.5">
                  <input
                    id={editorialAckId}
                    type="checkbox"
                    checked={editorialAck}
                    disabled={busy}
                    onChange={(event) => setEditorialAck(event.target.checked)}
                    className="mt-0.5 h-5 w-5 shrink-0 rounded border-[var(--kundali-border)]"
                  />
                  <label
                    htmlFor={editorialAckId}
                    className="text-xs leading-relaxed text-[var(--kundali-ink)]"
                  >
                    {kt.editorialAck}
                  </label>
                </div>
                <div>
                  <label
                    htmlFor={editorialRefId}
                    className="block text-xs font-semibold text-[var(--kundali-ink)]"
                  >
                    {kt.editorialRefLabel}
                  </label>
                  <input
                    id={editorialRefId}
                    type="text"
                    maxLength={500}
                    value={editorialRef}
                    disabled={busy}
                    placeholder={kt.editorialRefPlaceholder}
                    onChange={(event) => setEditorialRef(event.target.value)}
                    className="mt-1 min-h-11 w-full rounded border border-[var(--kundali-border)] bg-white px-3 text-sm text-[var(--kundali-ink)]"
                  />
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    className={primaryBtn}
                    disabled={busy || !editorialAck || editorialRef.trim().length < 3}
                    onClick={() =>
                      void runAction(async (signal) => {
                        await approveChunkEditorial(
                          createScopedAuthConfig(auth, actorId, signal),
                          chunk.source_id,
                          chunk.source_version,
                          chunk.chunk_key,
                          {
                            citation_id: chunk.citation_id,
                            expected_content_sha256: chunk.content_sha256,
                            review_reference: editorialRef.trim(),
                          },
                          signal,
                        );
                      })
                    }
                  >
                    {busy
                      ? kt.submitting
                      : editorialReady
                        ? kt.updateEditorialButton
                        : kt.approveEditorialButton}
                  </button>
                  {editorialReady ? (
                    <button
                      type="button"
                      className={adminButton}
                      disabled={busy}
                      onClick={() => {
                        setShowReassess(false);
                        setEditorialAck(false);
                        setEditorialRef("");
                      }}
                    >
                      {kt.cancelReassessButton}
                    </button>
                  ) : null}
                  <button
                    type="button"
                    className={dangerBtn}
                    disabled={busy}
                    onClick={() => setDialogMode("reject_editorial")}
                  >
                    {kt.rejectEditorialButton}
                  </button>
                </div>
              </>
            )}
          </section>

          <section className={`${adminSheet} space-y-3 p-3.5 sm:p-5`}>
            <h4 className="role-panel-title text-sm font-semibold text-[var(--kundali-navy)]">
              {kt.displayApprovalHeading}
            </h4>
            <p className="text-xs leading-relaxed text-[var(--kundali-muted)]">
              {kt.displayApprovalNote}
            </p>
            <p className="rounded border border-[var(--kundali-border-subtle)] bg-[var(--kundali-strip)] px-3 py-2 font-mono text-xs text-[var(--kundali-ink)] [overflow-wrap:anywhere]">
              {kt.displayBoundSummary
                .replace("{citation}", chunk.citation_id)
                .replace("{version}", formatReviewNumber(chunk.source_version, locale))
                .replace("{language}", chunk.language)}
            </p>

            {chunk.active_display_approval ? (
              <div className="space-y-2 rounded border border-[var(--kundali-emerald-border)] bg-[var(--kundali-emerald-bg)] p-3 text-xs">
                <p className="font-semibold text-[var(--kundali-emerald)]">
                  {kt.activeApprovalSummary}
                </p>
                <p className="[overflow-wrap:anywhere]">
                  {chunk.active_display_approval.explanation_review_reference
                    ?? chunk.active_display_approval.review_reference}
                </p>
                <p className="tabular-data text-[var(--kundali-muted)]">
                  {formatReviewTimestamp(chunk.active_display_approval.approved_at, locale, "—")}
                </p>
                <button
                  type="button"
                  className={dangerBtn}
                  disabled={busy}
                  onClick={() => setDialogMode("revoke_display")}
                >
                  {kt.revokeDisplayButton}
                </button>
              </div>
            ) : source.readiness.has_newer_published_version ? (
              <p className="rounded border border-[var(--kundali-border)] bg-[var(--kundali-cream)] px-3 py-2.5 text-xs text-[var(--kundali-muted)]">
                {kt.supersededBody}
              </p>
            ) : !source.readiness.rights_cleared || !editorialReady ? (
              <p className="rounded border border-[var(--kundali-border)] bg-[var(--kundali-cream)] px-3 py-2.5 text-xs text-[var(--kundali-muted)]">
                {kt.displayPrereqMissing}
              </p>
            ) : (
              <>
                <div className="flex items-start gap-2.5">
                  <input
                    id={displayAckId}
                    type="checkbox"
                    checked={displayAck}
                    disabled={busy || !displayUnlocked}
                    onChange={(event) => setDisplayAck(event.target.checked)}
                    className="mt-0.5 h-5 w-5 shrink-0 rounded border-[var(--kundali-border)]"
                  />
                  <label
                    htmlFor={displayAckId}
                    className="text-xs leading-relaxed text-[var(--kundali-ink)]"
                  >
                    {kt.displayAck}
                  </label>
                </div>
                <div>
                  <label
                    htmlFor={displayRefId}
                    className="block text-xs font-semibold text-[var(--kundali-ink)]"
                  >
                    {kt.displayRefLabel}
                  </label>
                  <input
                    id={displayRefId}
                    type="text"
                    maxLength={500}
                    value={displayRef}
                    disabled={busy || !displayUnlocked}
                    placeholder={kt.displayRefPlaceholder}
                    onChange={(event) => setDisplayRef(event.target.value)}
                    className="mt-1 min-h-11 w-full rounded border border-[var(--kundali-border)] bg-white px-3 text-sm text-[var(--kundali-ink)]"
                  />
                </div>
                <button
                  type="button"
                  className={primaryBtn}
                  disabled={busy || !displayUnlocked || !displayAck || displayRef.trim().length < 3}
                  onClick={() =>
                    void runAction(async (signal) => {
                      await approvePassageDisplay(
                        createScopedAuthConfig(auth, actorId, signal),
                        chunk.source_id,
                        chunk.source_version,
                        chunk.chunk_key,
                        {
                          citation_id: chunk.citation_id,
                          expected_content_sha256: chunk.content_sha256,
                          expected_language: chunk.language,
                          expected_source_version: chunk.source_version,
                          review_reference: displayRef.trim(),
                        },
                        signal,
                      );
                    })
                  }
                >
                  {busy ? kt.submitting : kt.approveDisplayButton}
                </button>
              </>
            )}
          </section>
        </>
      )}

      <section className={`${adminSheet} space-y-3 p-3.5 sm:p-5`}>
        <h4 className="role-panel-title text-sm font-semibold text-[var(--kundali-navy)]">
          {kt.explanationHeading}
        </h4>
        <p role="status" className="text-sm font-semibold text-[var(--kundali-ink)]">
          {canReviewExplanation
            ? explanationReviewed ? kt.explanationReviewed : kt.explanationPending
            : kt.explanationIneligible}
        </p>
        {canReviewExplanation && activeApproval ? (
          <form
            className="space-y-3"
            onSubmit={(event) => {
              event.preventDefault();
              if (!explanationAck || explanationRef.trim().length < 3) return;
              void runAction(async (signal) => {
                await reviewPassageExplanation(
                  createScopedAuthConfig(auth, actorId, signal),
                  chunk,
                  activeApproval.id,
                  explanationReviewed ? "remove" : "attest",
                  explanationRef.trim(),
                  signal,
                );
              }, true);
            }}
          >
            <p className="text-xs leading-relaxed text-[var(--kundali-muted)]">
              {explanationReviewed ? kt.explanationRemovalNote : kt.explanationReviewNote}
            </p>
            <dl className="space-y-2 rounded border border-[var(--kundali-border-subtle)] bg-[var(--kundali-strip)] p-3 text-xs">
              <div>
                <dt className="font-semibold">{kt.explanationApprovalId}</dt>
                <dd className="font-mono [overflow-wrap:anywhere]">{activeApproval.id}</dd>
              </div>
              {activeApproval.approved_by && (
                <div>
                  <dt className="font-semibold">{kt.actorId}</dt>
                  <dd className="font-mono [overflow-wrap:anywhere]">{activeApproval.approved_by}</dd>
                </div>
              )}
            </dl>
            <div className="flex items-start gap-2.5">
              <input
                id={explanationAckId}
                name="confirmed"
                type="checkbox"
                required
                checked={explanationAck}
                disabled={busy}
                onChange={(event) => setExplanationAck(event.target.checked)}
                className="mt-0.5 h-5 w-5 shrink-0 rounded border-[var(--kundali-border)]"
              />
              <label htmlFor={explanationAckId} className="text-sm leading-relaxed">
                {explanationReviewed ? kt.explanationRemoveAck : kt.explanationAttestAck}
              </label>
            </div>
            <div>
              <label htmlFor={explanationRefId} className="block text-xs font-semibold">
                {kt.explanationReviewReference}
              </label>
              <input
                id={explanationRefId}
                name="review_reference"
                type="text"
                autoComplete="off"
                required
                minLength={3}
                maxLength={500}
                value={explanationRef}
                disabled={busy}
                onChange={(event) => setExplanationRef(event.target.value)}
                className="mt-1 min-h-11 w-full rounded border border-[var(--kundali-border)] bg-white px-3 text-sm text-[var(--kundali-ink)]"
              />
            </div>
            <button
              type="submit"
              className={explanationReviewed ? adminButton : primaryBtn}
              disabled={busy || !explanationAck || explanationRef.trim().length < 3}
            >
              {busy ? kt.submitting : explanationReviewed ? kt.explanationRemove : kt.explanationAttest}
            </button>
          </form>
        ) : (
          <p className="text-xs leading-relaxed text-[var(--kundali-muted)]">
            {kt.explanationIneligibleNote}
          </p>
        )}
      </section>

      {dialogMode ? (
        <PassageReasonDialog
          mode={dialogMode}
          citationId={chunk.citation_id}
          busy={busy}
          kt={kt}
          onClose={() => setDialogMode(null)}
          onConfirm={(reason) => {
            if (dialogMode === "reject_editorial") {
              void runAction(async (signal) => {
                await rejectChunkEditorial(
                  createScopedAuthConfig(auth, actorId, signal),
                  chunk.source_id,
                  chunk.source_version,
                  chunk.chunk_key,
                  {
                    citation_id: chunk.citation_id,
                    expected_content_sha256: chunk.content_sha256,
                    reason,
                  },
                  signal,
                );
              });
            } else {
              void runAction(async (signal) => {
                await revokePassageDisplay(
                  createScopedAuthConfig(auth, actorId, signal),
                  chunk.source_id,
                  chunk.source_version,
                  chunk.chunk_key,
                  { citation_id: chunk.citation_id, reason },
                  signal,
                );
              });
            }
          }}
        />
      ) : null}
    </OperationalReveal>
  );
}

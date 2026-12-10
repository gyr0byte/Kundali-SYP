"use client";

import { useEffect, useEffectEvent, useId, useLayoutEffect, useRef, useState } from "react";
import { useAuthSession } from "@/components/auth/AuthSessionProvider";
import {
  clearSourceRights,
  DISPLAY_APPROVAL_STATUSES,
  EDITORIAL_STATUSES,
  getKnowledgeChunkDetail,
  getKnowledgeSourceDetail,
  KNOWLEDGE_TOPICS,
  knowledgeIssue,
  listKnowledgeDisplayApprovals,
  listKnowledgeSourceChunks,
  publishSourceRelease,
  rejectSourceRights,
  withdrawSourceRelease,
  type DisplayApprovalListResponse,
  type DisplayApprovalStatus,
  type EditorialStatus,
  type KnowledgeChunkDetail,
  type KnowledgeChunkListResponse,
  type KnowledgeIssue,
  type KnowledgeSourceDetail,
  type KnowledgeTopic,
} from "@/lib/api/knowledge";
import { createScopedAuthConfig } from "@/lib/api/reviews";
import { formatKnowledgeTopic } from "@/lib/knowledge/format";
import type { Locale } from "@/lib/kundali/types";
import { formatReviewNumber, formatReviewTimestamp } from "@/lib/reviews/format";
import { adminButton, adminSheet } from "./AdminDataView";
import type { KnowledgeMessages } from "./KnowledgeImportDialog";
import { KnowledgePassageInspector } from "./KnowledgePassageInspector";

type DetailTab = "provenance" | "passages" | "publish" | "history";
type SourceNotice =
  | { kind: "actionSaved" }
  | { kind: "withdrawDone"; revoked: number; purged: number };

const PAGE_LIMIT = 20;
const primaryBtn =
  "min-h-11 rounded bg-[var(--kundali-navy)] px-4 py-2 text-sm font-semibold text-white hover:bg-[var(--kundali-navy-hover)] disabled:opacity-60";
const dangerBtn =
  "min-h-11 rounded border border-[var(--kundali-crimson-border)] bg-[var(--kundali-crimson-bg)] px-4 py-2 text-sm font-semibold text-[var(--kundali-crimson)] hover:opacity-90 disabled:opacity-60";
const selectClass = "min-h-11 w-full rounded border border-[var(--kundali-border)] bg-white px-2.5 text-sm";

function blockerText(code: string, kt: KnowledgeMessages): string {
  switch (code) {
    case "already_enabled":
      return kt.blockerAlreadyEnabled;
    case "rights_clearance_required":
      return kt.blockerRightsRequired;
    case "source_withdrawn":
      return kt.blockerWithdrawn;
    case "test_collection_not_publishable":
      return kt.blockerTestCollection;
    case "rights_not_clearable":
      return kt.blockerRightsNotClearable;
    case "newer_version_published":
      return kt.blockerNewerPublished;
    case "no_editorial_approvals":
      return kt.blockerNoEditorial;
    case "no_display_approvals":
      return kt.blockerNoDisplay;
    default:
      return code;
  }
}

function rightsStatusText(status: string, kt: KnowledgeMessages): string {
  switch (status) {
    case "public_domain_mark":
      return kt.rightsPublicDomain;
    case "licensed":
      return kt.rightsLicensed;
    case "project_owned":
      return kt.rightsProjectOwned;
    case "unresolved":
      return kt.rightsUnresolved;
    case "excluded":
      return kt.rightsExcluded;
    default:
      return status;
  }
}

function clearanceStatusText(status: KnowledgeSourceDetail["rights_clearance_status"], kt: KnowledgeMessages) {
  switch (status) {
    case "cleared":
      return kt.clearanceCleared;
    case "rejected":
      return kt.clearanceRejected;
    case "withdrawn":
      return kt.clearanceWithdrawn;
    default:
      return kt.clearancePending;
  }
}

function issueText(issue: KnowledgeIssue, kt: KnowledgeMessages): string {
  switch (issue) {
    case "not_found":
      return kt.notFound;
    case "no_usable_passages":
      return kt.noUsablePassages;
    case "conflict":
      return kt.conflict;
    case "digest_mismatch":
      return kt.digestMismatch;
    case "validation":
      return kt.validationError;
    default:
      return kt.failed;
  }
}

function ConfirmModal({
  title,
  summary,
  needsReason,
  busy,
  danger,
  kt,
  onClose,
  onConfirm,
}: {
  title: string;
  summary: string;
  needsReason: boolean;
  busy: boolean;
  danger: boolean;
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

  return (
    <dialog
      ref={ref}
      aria-labelledby="source-confirm-title"
      aria-describedby="source-confirm-summary"
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) onClose();
      }}
      className="m-auto w-[min(30rem,calc(100%-1.5rem))] rounded border border-[var(--kundali-border)] bg-white p-5 text-[var(--kundali-ink)] shadow-lg backdrop:bg-[var(--kundali-navy)]/55"
    >
      <h3 id="source-confirm-title" className="text-lg font-semibold text-[var(--kundali-navy)]">
        {title}
      </h3>
      <p id="source-confirm-summary" className="mt-3 text-sm leading-relaxed">
        {summary}
      </p>
      {needsReason ? (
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
      ) : null}
      <div className="mt-5 flex flex-wrap justify-end gap-2">
        <button type="button" className={adminButton} disabled={busy} onClick={onClose}>
          {kt.cancel}
        </button>
        <button
          type="button"
          className={danger ? dangerBtn : primaryBtn}
          disabled={busy || (needsReason && reason.trim().length < 3)}
          onClick={() => onConfirm(reason.trim())}
        >
          {busy ? kt.submitting : kt.confirmAction}
        </button>
      </div>
    </dialog>
  );
}

export function KnowledgeSourceDetailView({
  actorId,
  sourceId,
  version,
  locale,
  kt,
  onDenied,
  onUnavailable,
  onBack,
}: {
  actorId: string;
  sourceId: string;
  version: number;
  locale: Locale;
  kt: KnowledgeMessages;
  onDenied: (issue: "expired" | "forbidden") => void;
  onUnavailable: () => void;
  onBack: () => void;
}) {
  const auth = useAuthSession();
  const [tab, setTab] = useState<DetailTab>("provenance");
  const [detailRevision, setDetailRevision] = useState(0);
  const [chunkRevision, setChunkRevision] = useState(0);
  const [approvalRevision, setApprovalRevision] = useState(0);
  const [detail, setDetail] = useState<KnowledgeSourceDetail | null>(null);
  const [chunks, setChunks] = useState<KnowledgeChunkListResponse | null>(null);
  const [selectedChunk, setSelectedChunk] = useState<KnowledgeChunkDetail | null>(null);
  const passageInspection = useRef<HTMLDivElement>(null);
  const focusSelectedPassage = useRef(false);
  const [approvals, setApprovals] = useState<DisplayApprovalListResponse | null>(null);

  const [chunkStatusFilter, setChunkStatusFilter] = useState<EditorialStatus | "">("");
  const [chunkDisplayFilter, setChunkDisplayFilter] = useState<"" | "true" | "false">("");
  const [chunkTopicFilter, setChunkTopicFilter] = useState<KnowledgeTopic | "">("");
  const [chunkSearch, setChunkSearch] = useState("");
  const [chunkOffset, setChunkOffset] = useState(0);

  const [approvalStatusFilter, setApprovalStatusFilter] = useState<DisplayApprovalStatus | "">("");
  const [approvalOffset, setApprovalOffset] = useState(0);

  const [clearanceAck, setClearanceAck] = useState(false);
  const [clearanceRef, setClearanceRef] = useState("");

  const [pubReview, setPubReview] = useState("");
  const [pubAck, setPubAck] = useState(false);

  const [withdrawMode, setWithdrawMode] = useState<"editorial" | "rights">("editorial");
  const [withdrawReason, setWithdrawReason] = useState("");
  const [withdrawAck, setWithdrawAck] = useState(false);

  const [dialog, setDialog] = useState<"reject_rights" | "publish" | "withdraw" | null>(null);
  const [busy, setBusy] = useState(false);
  const [issue, setIssue] = useState<KnowledgeIssue | null>(null);
  const [notice, setNotice] = useState<SourceNotice | null>(null);

  const detailCtrl = useRef<AbortController | null>(null);
  const passageCtrl = useRef<AbortController | null>(null);
  const mutCtrl = useRef<AbortController | null>(null);
  const chunkSearchId = useId();
  const clearanceAckId = useId();
  const clearanceRefId = useId();
  const pubReviewId = useId();
  const pubAckId = useId();
  const withdrawReasonId = useId();
  const withdrawAckId = useId();

  function handleError(err: unknown) {
    const mapped = knowledgeIssue(err);
    if (mapped === "expired" || mapped === "forbidden") {
      onDenied(mapped);
      return;
    }
    if (mapped === "unavailable") {
      onUnavailable();
      return;
    }
    setIssue(mapped);
  }

  const onEffectError = useEffectEvent((err: unknown) => {
    handleError(err);
  });

  const fetchDetailEffect = useEffectEvent((signal: AbortSignal) =>
    getKnowledgeSourceDetail(createScopedAuthConfig(auth, actorId, signal), sourceId, version, signal),
  );

  const fetchChunksEffect = useEffectEvent((signal: AbortSignal) =>
    listKnowledgeSourceChunks(
      createScopedAuthConfig(auth, actorId, signal),
      sourceId,
      version,
      {
        editorial_status: chunkStatusFilter,
        display_approved:
          chunkDisplayFilter === "true" ? true : chunkDisplayFilter === "false" ? false : "",
        topic: chunkTopicFilter,
        q: chunkSearch,
        limit: PAGE_LIMIT,
        offset: chunkOffset,
      },
      signal,
    ),
  );

  const fetchApprovalsEffect = useEffectEvent((signal: AbortSignal) =>
    listKnowledgeDisplayApprovals(
      createScopedAuthConfig(auth, actorId, signal),
      sourceId,
      version,
      {
        status: approvalStatusFilter,
        limit: PAGE_LIMIT,
        offset: approvalOffset,
      },
      signal,
    ),
  );

  useEffect(() => {
    const ctrl = new AbortController();
    detailCtrl.current = ctrl;
    void fetchDetailEffect(ctrl.signal)
      .then((next) => {
        if (!ctrl.signal.aborted) {
          setDetail(next);
        }
      })
      .catch((err) => {
        if (!ctrl.signal.aborted) onEffectError(err);
      })
      .finally(() => {
        if (detailCtrl.current === ctrl) detailCtrl.current = null;
      });
    return () => ctrl.abort();
  }, [actorId, sourceId, version, detailRevision]);

  useEffect(() => {
    if (tab !== "passages") return;
    const ctrl = new AbortController();
    void fetchChunksEffect(ctrl.signal)
      .then((next) => {
        if (!ctrl.signal.aborted) setChunks(next);
      })
      .catch((err) => {
        if (!ctrl.signal.aborted) onEffectError(err);
      });
    return () => ctrl.abort();
  }, [
    tab,
    actorId,
    sourceId,
    version,
    chunkStatusFilter,
    chunkDisplayFilter,
    chunkTopicFilter,
    chunkSearch,
    chunkOffset,
    chunkRevision,
  ]);

  useEffect(() => {
    if (tab !== "history") return;
    const ctrl = new AbortController();
    void fetchApprovalsEffect(ctrl.signal)
      .then((next) => {
        if (!ctrl.signal.aborted) setApprovals(next);
      })
      .catch((err) => {
        if (!ctrl.signal.aborted) onEffectError(err);
      });
    return () => ctrl.abort();
  }, [tab, actorId, sourceId, version, approvalStatusFilter, approvalOffset, approvalRevision]);

  useEffect(() => () => {
    mutCtrl.current?.abort();
    passageCtrl.current?.abort();
  }, []);
  useLayoutEffect(() => {
    if (focusSelectedPassage.current && selectedChunk) {
      focusSelectedPassage.current = false;
      passageInspection.current?.focus();
    }
  }, [selectedChunk]);

  async function selectPassage(chunkKey: string) {
    passageCtrl.current?.abort();
    const ctrl = new AbortController();
    passageCtrl.current = ctrl;
    setIssue(null);
    try {
      const next = await getKnowledgeChunkDetail(
        createScopedAuthConfig(auth, actorId, ctrl.signal),
        sourceId,
        version,
        chunkKey,
        ctrl.signal,
      );
      if (!ctrl.signal.aborted) {
        focusSelectedPassage.current = true;
        setSelectedChunk(next);
      }
    } catch (err) {
      if (!ctrl.signal.aborted) handleError(err);
    }
  }

  async function refreshAllAfterPassageMutation(signal: AbortSignal, saved: boolean, focus: boolean) {
    setDetailRevision((n) => n + 1);
    setChunkRevision((n) => n + 1);
    setApprovalRevision((n) => n + 1);
    if (selectedChunk) {
      const selection = passageCtrl.current;
      const refreshed = await getKnowledgeChunkDetail(
        createScopedAuthConfig(auth, actorId, signal),
        sourceId,
        version,
        selectedChunk.chunk_key,
        signal,
      );
      if (signal.aborted || passageCtrl.current !== selection) return;
      focusSelectedPassage.current = focus;
      setSelectedChunk(refreshed);
    }
    if (saved) {
      setIssue(null);
      setNotice({ kind: "actionSaved" });
    }
  }

  async function runSourceMutation(task: (signal: AbortSignal) => Promise<void>) {
    if (busy) return;
    mutCtrl.current?.abort();
    const ctrl = new AbortController();
    mutCtrl.current = ctrl;
    setBusy(true);
    setIssue(null);
    setNotice(null);
    try {
      await task(ctrl.signal);
      if (!ctrl.signal.aborted) {
        setDialog(null);
        setSelectedChunk(null);
        setDetailRevision((n) => n + 1);
        setChunkRevision((n) => n + 1);
        setApprovalRevision((n) => n + 1);
      }
    } catch (err) {
      if (!ctrl.signal.aborted) handleError(err);
    } finally {
      if (mutCtrl.current === ctrl) mutCtrl.current = null;
      if (!ctrl.signal.aborted) setBusy(false);
    }
  }

  const isRightsWithdrawn =
    detail !== null &&
    (detail.rights_clearance_status === "withdrawn" || detail.rights_status === "excluded");
  const isEditorialWithdrawn =
    detail !== null && !isRightsWithdrawn && !detail.enabled && detail.withdrawn_at !== null;
  const isSuperseded =
    detail !== null &&
    !isRightsWithdrawn &&
    !detail.enabled &&
    detail.readiness.has_newer_published_version;
  const isPublished = detail !== null && detail.enabled;
  const effectiveWithdrawRights =
    isEditorialWithdrawn || isSuperseded ? true : withdrawMode === "rights";

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <button type="button" className={adminButton} onClick={onBack}>
          ← {kt.backToLibrary}
        </button>
        <button
          type="button"
          className={adminButton}
          onClick={() => {
            setDetailRevision((n) => n + 1);
            setChunkRevision((n) => n + 1);
            setApprovalRevision((n) => n + 1);
          }}
        >
          {kt.refresh}
        </button>
      </div>

      {issue ? (
        <p
          role="alert"
          className="rounded border border-[var(--kundali-crimson-border)] bg-[var(--kundali-crimson-bg)] p-3 text-sm text-[var(--kundali-crimson)]"
        >
          {issueText(issue, kt)}
        </p>
      ) : null}

      {notice ? (
        <p
          role="status"
          className="rounded border border-[var(--kundali-emerald-border)] bg-[var(--kundali-emerald-bg)] p-3 text-sm text-[var(--kundali-ink)]"
        >
          {notice.kind === "actionSaved"
            ? kt.actionSaved
            : kt.withdrawDone
                .replace("{revoked}", formatReviewNumber(notice.revoked, locale))
                .replace("{purged}", formatReviewNumber(notice.purged, locale))}
        </p>
      ) : null}

      {!detail ? (
        <p role="status" className={`${adminSheet} p-4 text-sm text-[var(--kundali-muted)]`}>
          {kt.loadingDetail}
        </p>
      ) : (
        <>
          <section className={`${adminSheet} p-3.5 sm:p-5`}>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0">
                <h2 className="text-xl font-semibold text-[var(--kundali-navy)] [overflow-wrap:anywhere]">
                  {detail.title}
                </h2>
                <p className="mt-1 text-sm text-[var(--kundali-muted)] [overflow-wrap:anywhere]">
                  {detail.author}
                  {detail.translator ? ` · ${detail.translator}` : ""} · {detail.edition}
                </p>
                <p className="mt-1 font-mono text-xs text-[var(--kundali-muted)] [overflow-wrap:anywhere]">
                  {detail.source_id} ·{" "}
                  {kt.versionBadge.replace("{version}", formatReviewNumber(detail.version, locale))}
                  {detail.supersedes_version
                    ? ` · ${kt.supersedesBadge.replace("{version}", formatReviewNumber(detail.supersedes_version, locale))}`
                    : ""}
                </p>
              </div>
              <div className="flex flex-wrap gap-1.5 text-xs font-semibold">
                <span className="rounded border border-[var(--kundali-border)] bg-[var(--kundali-strip)] px-2.5 py-1">
                  {detail.tier === 2 ? kt.tier2 : kt.tier3}
                </span>
                <span
                  className={`rounded border px-2.5 py-1 ${
                    isPublished && detail.readiness.retrieval_eligible_count > 0
                      ? "border-[var(--kundali-emerald-border)] bg-[var(--kundali-emerald-bg)] text-[var(--kundali-emerald)]"
                      : isRightsWithdrawn
                        ? "border-[var(--kundali-crimson-border)] bg-[var(--kundali-crimson-bg)] text-[var(--kundali-crimson)]"
                        : isPublished || isEditorialWithdrawn
                          ? "border-[var(--kundali-amber-border)] bg-[var(--kundali-amber-bg)] text-[var(--kundali-ink)]"
                          : "border-[var(--kundali-border)] bg-white text-[var(--kundali-ink)]"
                  }`}
                >
                  {isPublished
                    ? detail.readiness.retrieval_eligible_count > 0
                      ? kt.servingLive.replace(
                          "{count}",
                          formatReviewNumber(detail.readiness.retrieval_eligible_count, locale),
                        )
                      : kt.servingEmptyWarning
                    : isRightsWithdrawn
                      ? kt.servingRightsWithdrawn
                      : isEditorialWithdrawn
                        ? kt.servingEditorialWithdrawn
                        : isSuperseded
                          ? kt.servingSuperseded
                          : kt.servingDraft}
                </span>
              </div>
            </div>

            <p className="mt-3 rounded border border-[var(--kundali-border-subtle)] bg-[var(--kundali-cream)] px-3 py-2 text-xs leading-relaxed text-[var(--kundali-ink)]">
              {kt.boundaryNotice}
            </p>

            {isPublished && detail.readiness.retrieval_eligible_count === 0 ? (
              <p
                role="status"
                className="mt-3 rounded border border-[var(--kundali-amber-border)] bg-[var(--kundali-amber-bg)] px-3 py-2 text-xs font-semibold text-[var(--kundali-ink)]"
              >
                {kt.emptyEnabledBanner}
              </p>
            ) : null}

            <div className="mt-4 border-t border-[var(--kundali-border-subtle)] pt-3">
              <h3 className="text-xs font-semibold text-[var(--kundali-muted)]">
                {kt.readinessHeading}
              </h3>
              <dl className="mt-2 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
                <div>
                  <dt className="text-xs text-[var(--kundali-muted)]">{kt.readinessCleared}</dt>
                  <dd className="mt-0.5 font-semibold">
                    {detail.readiness.rights_cleared ? kt.yes : kt.no}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-[var(--kundali-muted)]">{kt.readinessEditorial}</dt>
                  <dd className="mt-0.5 font-mono tabular-data">
                    {formatReviewNumber(detail.readiness.editorial_approved_count, locale)} /{" "}
                    {formatReviewNumber(detail.chunk_count, locale)}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-[var(--kundali-muted)]">{kt.readinessDisplay}</dt>
                  <dd className="mt-0.5 font-mono tabular-data">
                    {formatReviewNumber(detail.readiness.ready_on_publish_count, locale)}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-[var(--kundali-muted)]">{kt.readinessUsable}</dt>
                  <dd className="mt-0.5 font-mono tabular-data">
                    {formatReviewNumber(detail.readiness.retrieval_eligible_count, locale)}
                  </dd>
                </div>
              </dl>
            </div>
          </section>

          <div
            role="group"
            aria-label={kt.inspectRelease}
            className="grid grid-cols-2 gap-2 sm:flex sm:flex-wrap"
          >
            {(
              [
                ["provenance", kt.tabProvenanceRights],
                ["passages", kt.tabPassages],
                ["publish", kt.tabPublishWithdraw],
                ["history", kt.tabApprovalHistory],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                aria-pressed={tab === key}
                onClick={() => {
                  setTab(key);
                  setIssue(null);
                  setNotice(null);
                }}
                className={`min-h-11 rounded border px-3 py-2 text-center text-sm font-semibold sm:px-3.5 ${
                  tab === key
                    ? "border-[var(--kundali-navy)] bg-[var(--kundali-navy)] text-white"
                    : "border-[var(--kundali-border)] bg-white text-[var(--kundali-navy)] hover:bg-[var(--kundali-strip)]"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          {tab === "provenance" ? (
            <div className="grid items-start gap-4 lg:grid-cols-2">
              <section className={`${adminSheet} space-y-3 p-4 sm:p-5`}>
                <h3 className="text-base font-semibold text-[var(--kundali-navy)]">
                  {kt.bibliographicHeading}
                </h3>
                <dl className="divide-y divide-[var(--kundali-border-subtle)] text-sm">
                  {(
                    [
                      [kt.fieldTitle, detail.title],
                      [kt.fieldAuthor, detail.author],
                      [kt.fieldTranslator, detail.translator],
                      [kt.fieldEditor, detail.editor],
                      [kt.fieldEdition, detail.edition],
                      [kt.fieldPublisher, detail.publisher],
                      [kt.fieldPublication, detail.publication],
                      [kt.fieldLanguage, detail.language],
                      [kt.fieldTradition, detail.tradition],
                      [kt.fieldArchiveId, detail.archive_id],
                      [kt.fieldRetrievedOn, detail.retrieved_on],
                      [kt.fieldFormat, detail.artifact_format],
                      [kt.fieldSelection, detail.selection],
                      [kt.fieldTranscription, detail.transcription],
                    ] as const
                  )
                    .filter(([, val]) => Boolean(val))
                    .map(([label, value]) => (
                      <div key={label} className="grid gap-1 py-2 sm:grid-cols-[10rem_minmax(0,1fr)]">
                        <dt className="text-xs font-semibold text-[var(--kundali-muted)]">
                          {label}
                        </dt>
                        <dd className="min-w-0 [overflow-wrap:anywhere]">{value}</dd>
                      </div>
                    ))}
                  {detail.source_url ? (
                    <div className="grid gap-1 py-2 sm:grid-cols-[10rem_minmax(0,1fr)]">
                      <dt className="text-xs font-semibold text-[var(--kundali-muted)]">
                        {kt.fieldSourceUrl}
                      </dt>
                      <dd className="min-w-0 [overflow-wrap:anywhere]">
                        <a
                          href={detail.source_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="underline"
                        >
                          {detail.source_url}
                        </a>
                      </dd>
                    </div>
                  ) : null}
                  {detail.artifact_url ? (
                    <div className="grid gap-1 py-2 sm:grid-cols-[10rem_minmax(0,1fr)]">
                      <dt className="text-xs font-semibold text-[var(--kundali-muted)]">
                        {kt.fieldArtifactUrl}
                      </dt>
                      <dd className="min-w-0 [overflow-wrap:anywhere]">
                        <a
                          href={detail.artifact_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="underline"
                        >
                          {detail.artifact_url}
                        </a>
                      </dd>
                    </div>
                  ) : null}
                </dl>
                <details className="rounded border border-[var(--kundali-border-subtle)] bg-[var(--kundali-strip)] p-3 text-xs">
                  <summary className="cursor-pointer font-semibold text-[var(--kundali-navy)]">
                    {kt.technicalDigests}
                  </summary>
                  <dl className="mt-2 space-y-1.5">
                    <div>
                      <dt className="font-semibold text-[var(--kundali-muted)]">{kt.manifestSha}</dt>
                      <dd className="font-mono [overflow-wrap:anywhere]">{detail.manifest_sha256}</dd>
                    </div>
                    <div>
                      <dt className="font-semibold text-[var(--kundali-muted)]">{kt.contentSha}</dt>
                      <dd className="font-mono [overflow-wrap:anywhere]">{detail.content_sha256}</dd>
                    </div>
                    <div>
                      <dt className="font-semibold text-[var(--kundali-muted)]">{kt.artifactSha}</dt>
                      <dd className="font-mono [overflow-wrap:anywhere]">{detail.artifact_sha256}</dd>
                    </div>
                  </dl>
                </details>
              </section>

              <section className={`${adminSheet} space-y-4 p-4 sm:p-5`}>
                <h3 className="text-base font-semibold text-[var(--kundali-navy)]">
                  {kt.rightsSectionHeading}
                </h3>

                <div className="space-y-2 rounded border border-[var(--kundali-border-subtle)] bg-[var(--kundali-cream)] p-3 text-xs">
                  <p className="font-semibold text-[var(--kundali-navy)]">
                    {kt.manifestRightsSubheading}
                  </p>
                  <p>
                    <strong>{kt.colAssertedRights}:</strong>{" "}
                    {rightsStatusText(detail.rights_status, kt)}
                  </p>
                  {detail.rights.basis ? (
                    <p className="[overflow-wrap:anywhere]">
                      <strong>{kt.rightsBasis}:</strong> {detail.rights.basis}
                    </p>
                  ) : null}
                  {detail.rights.holder_or_custodian ? (
                    <p className="[overflow-wrap:anywhere]">
                      <strong>{kt.rightsHolder}:</strong> {detail.rights.holder_or_custodian}
                    </p>
                  ) : null}
                  {detail.rights.attribution ? (
                    <p className="[overflow-wrap:anywhere]">
                      <strong>{kt.rightsAttribution}:</strong> {detail.rights.attribution}
                    </p>
                  ) : null}
                  <p className="[overflow-wrap:anywhere]">
                    <strong>{kt.rightsJurisdictions}:</strong>{" "}
                    {detail.rights.jurisdictions.join(", ") || "—"}
                  </p>
                  <p className="[overflow-wrap:anywhere]">
                    <strong>{kt.rightsPermittedUses}:</strong>{" "}
                    {detail.rights.permitted_uses.join(", ") || "—"}
                  </p>
                  {detail.rights.evidence.length > 0 ? (
                    <div>
                      <p className="font-semibold">{kt.rightsEvidenceLinks}:</p>
                      <ul className="mt-1 list-disc space-y-0.5 ps-4">
                        {detail.rights.evidence.map((href) => (
                          <li key={href} className="[overflow-wrap:anywhere]">
                            <a href={href} target="_blank" rel="noopener noreferrer" className="underline">
                              {href}
                            </a>
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                </div>

                <div className="space-y-3 rounded border border-[var(--kundali-border)] p-3.5 text-sm">
                  <p className="font-semibold text-[var(--kundali-navy)]">
                    {kt.humanClearanceSubheading}
                  </p>
                  <p className="text-xs font-semibold">
                    {clearanceStatusText(detail.rights_clearance_status, kt)}
                    {detail.rights_cleared_at
                      ? ` · ${formatReviewTimestamp(detail.rights_cleared_at, locale, "—")}`
                      : ""}
                  </p>
                  {detail.rights_clearance_reference ? (
                    <p className="text-xs text-[var(--kundali-muted)] [overflow-wrap:anywhere]">
                      {detail.rights_clearance_reference}
                    </p>
                  ) : null}

                  {isRightsWithdrawn ? (
                    <p className="rounded border border-[var(--kundali-crimson-border)] bg-[var(--kundali-crimson-bg)] px-3 py-2 text-xs text-[var(--kundali-crimson)]">
                      {kt.rightsWithdrawnNoRepublish}
                    </p>
                  ) : isEditorialWithdrawn ? (
                    <p className="rounded border border-[var(--kundali-amber-border)] bg-[var(--kundali-amber-bg)] px-3 py-2 text-xs leading-relaxed text-[var(--kundali-ink)]">
                      {kt.editorialWithdrawnClearanceNote}
                    </p>
                  ) : !isPublished && !isSuperseded ? (
                    <>
                      <div className="flex items-start gap-2.5 pt-1">
                        <input
                          id={clearanceAckId}
                          type="checkbox"
                          checked={clearanceAck}
                          disabled={busy}
                          onChange={(event) => setClearanceAck(event.target.checked)}
                          className="mt-0.5 h-5 w-5 shrink-0 rounded border-[var(--kundali-border)]"
                        />
                        <label htmlFor={clearanceAckId} className="text-xs leading-relaxed">
                          {kt.clearanceInspectAck}
                        </label>
                      </div>
                      <div>
                        <label htmlFor={clearanceRefId} className="block text-xs font-semibold">
                          {kt.clearanceRefLabel}
                        </label>
                        <input
                          id={clearanceRefId}
                          type="text"
                          maxLength={500}
                          value={clearanceRef}
                          disabled={busy}
                          placeholder={kt.clearanceRefPlaceholder}
                          onChange={(event) => setClearanceRef(event.target.value)}
                          className="mt-1 min-h-11 w-full rounded border border-[var(--kundali-border)] bg-white px-3 text-sm"
                        />
                      </div>
                      <div className="flex flex-wrap gap-2">
                        <button
                          type="button"
                          className={primaryBtn}
                          disabled={busy || !clearanceAck || clearanceRef.trim().length < 3}
                          onClick={() =>
                            void runSourceMutation(async (signal) => {
                              const next = await clearSourceRights(
                                createScopedAuthConfig(auth, actorId, signal),
                                detail.source_id,
                                detail.version,
                                {
                                  review_reference: clearanceRef.trim(),
                                  expected_manifest_sha256: detail.manifest_sha256,
                                },
                                signal,
                              );
                              setDetail(next);
                              setClearanceAck(false);
                              setClearanceRef("");
                              setNotice({ kind: "actionSaved" });
                            })
                          }
                        >
                          {busy ? kt.submitting : kt.clearRightsButton}
                        </button>
                        <button
                          type="button"
                          className={dangerBtn}
                          disabled={busy}
                          onClick={() => setDialog("reject_rights")}
                        >
                          {kt.rejectRightsButton}
                        </button>
                      </div>
                    </>
                  ) : null}
                </div>
              </section>
            </div>
          ) : null}

          {tab === "passages" ? (
            <div className="space-y-3 sm:space-y-4">
              <section className={`${adminSheet} p-3.5 sm:p-4`}>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:flex lg:flex-wrap lg:items-end">
                  <div className="grid gap-1 text-xs font-semibold lg:w-44">
                    <label htmlFor="passages-editorial-filter">{kt.passagesFilterEditorial}</label>
                    <select
                      id="passages-editorial-filter"
                      className={selectClass}
                      value={chunkStatusFilter}
                      onChange={(event) => {
                        setChunkStatusFilter(
                          (EDITORIAL_STATUSES.find((s) => s === event.target.value) ?? "") as
                            | EditorialStatus
                            | "",
                        );
                        setChunkOffset(0);
                      }}
                    >
                      <option value="">{kt.all}</option>
                      <option value="pending">{kt.editorialPending}</option>
                      <option value="approved">{kt.editorialApproved}</option>
                      <option value="rejected">{kt.editorialRejected}</option>
                    </select>
                  </div>
                  <div className="grid gap-1 text-xs font-semibold lg:w-52">
                    <label htmlFor="passages-display-filter">{kt.passagesFilterDisplay}</label>
                    <select
                      id="passages-display-filter"
                      className={selectClass}
                      value={chunkDisplayFilter}
                      onChange={(event) => {
                        const val = event.target.value;
                        setChunkDisplayFilter(
                          val === "true" || val === "false" ? val : "",
                        );
                        setChunkOffset(0);
                      }}
                    >
                      <option value="">{kt.all}</option>
                      <option value="true">{kt.displayApprovedOnly}</option>
                      <option value="false">{kt.displayUnapprovedOnly}</option>
                    </select>
                  </div>
                  <div className="grid gap-1 text-xs font-semibold lg:w-48">
                    <label htmlFor="passages-topic-filter">{kt.passagesFilterTopic}</label>
                    <select
                      id="passages-topic-filter"
                      className={selectClass}
                      value={chunkTopicFilter}
                      onChange={(event) => {
                        setChunkTopicFilter(
                          (KNOWLEDGE_TOPICS.find((item) => item === event.target.value) ?? "") as
                            | KnowledgeTopic
                            | "",
                        );
                        setChunkOffset(0);
                      }}
                    >
                      <option value="">{kt.all}</option>
                      {KNOWLEDGE_TOPICS.map((item) => (
                        <option key={item} value={item}>
                          {formatKnowledgeTopic(item, locale)}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="grid gap-1 text-xs font-semibold sm:col-span-2 lg:min-w-[12rem] lg:flex-1">
                    <label htmlFor={chunkSearchId}>{kt.passagesFilterSearch}</label>
                    <input
                      id={chunkSearchId}
                      type="search"
                      value={chunkSearch}
                      onChange={(event) => {
                        setChunkSearch(event.target.value);
                        setChunkOffset(0);
                      }}
                      className="min-h-11 w-full rounded border border-[var(--kundali-border)] bg-white px-3 text-sm"
                    />
                  </div>
                </div>
              </section>

              <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,32fr)_minmax(0,68fr)]">
                <section id="knowledge-passage-list" tabIndex={-1} aria-label={kt.tabPassages} className={`${adminSheet} role-passage-index scroll-mt-4 overflow-hidden`}>
                  <h3 className="role-panel-title border-b border-[var(--kundali-border-subtle)] px-3.5 py-2.5 text-sm font-semibold">{kt.passageIndexHeading}</h3>
                  {!chunks ? (
                    <p role="status" className="p-4 text-sm text-[var(--kundali-muted)]">
                      {kt.loadingChunks}
                    </p>
                  ) : chunks.items.length === 0 ? (
                    <p role="status" className="p-4 text-sm">
                      {kt.noPassages}
                    </p>
                  ) : (
                    <>
                      <ul className="divide-y divide-[var(--kundali-border-subtle)]">
                        {chunks.items.map((item) => {
                          const selected = selectedChunk?.citation_id === item.citation_id;
                          return (
                            <li key={item.citation_id}>
                              <button
                                type="button"
                                aria-current={selected || undefined}
                                onClick={() => void selectPassage(item.chunk_key)}
                                className={`block w-full p-3.5 text-start hover:bg-[var(--kundali-cream)] ${
                                  selected ? "bg-[var(--kundali-strip)]" : "bg-white"
                                }`}
                              >
                                <div className="flex flex-wrap items-center justify-between gap-2">
                                  <span className="font-mono text-xs font-semibold text-[var(--kundali-navy)] [overflow-wrap:anywhere]">
                                    {item.chunk_key}
                                  </span>
                                  <span className="text-xs font-semibold text-[var(--kundali-muted)]">
                                    {formatKnowledgeTopic(item.topic, locale)}
                                  </span>
                                </div>
                                <p className="mt-1 text-xs leading-relaxed text-[var(--kundali-ink)] [overflow-wrap:anywhere]">
                                  {item.content_preview}
                                </p>
                                <div className="mt-2 flex flex-wrap gap-1.5 text-[11px] font-semibold">
                                  <span className="rounded border border-[var(--kundali-border)] px-1.5 py-0.5">
                                    {item.editorial_status === "approved"
                                      ? kt.editorialApproved
                                      : item.editorial_status === "rejected"
                                        ? kt.editorialRejected
                                        : kt.editorialPending}
                                  </span>
                                  {item.has_active_display_approval ? (
                                    <span className="rounded border border-[var(--kundali-emerald-border)] bg-[var(--kundali-emerald-bg)] px-1.5 py-0.5 text-[var(--kundali-emerald)]">
                                      {kt.approvalActive}
                                    </span>
                                  ) : null}
                                  {item.explanation_status !== "ineligible" && (
                                    <span className="text-xs text-[var(--kundali-muted)]">
                                      {item.explanation_status === "reviewed"
                                        ? kt.explanationReviewed
                                        : kt.explanationPending}
                                    </span>
                                  )}
                                </div>
                              </button>
                            </li>
                          );
                        })}
                      </ul>
                      {chunks.total > PAGE_LIMIT ? (
                        <div className="flex items-center justify-between border-t border-[var(--kundali-border)] p-3 text-xs">
                          <span className="tabular-data">
                            {formatReviewNumber(chunkOffset + 1, locale)}–
                            {formatReviewNumber(chunkOffset + chunks.items.length, locale)} /{" "}
                            {formatReviewNumber(chunks.total, locale)}
                          </span>
                          <div className="flex gap-2">
                            <button
                              type="button"
                              className={adminButton}
                              disabled={chunkOffset === 0}
                              onClick={() => setChunkOffset(Math.max(0, chunkOffset - PAGE_LIMIT))}
                            >
                              {kt.previous}
                            </button>
                            <button
                              type="button"
                              className={adminButton}
                              disabled={chunkOffset + PAGE_LIMIT >= chunks.total}
                              onClick={() => setChunkOffset(chunkOffset + PAGE_LIMIT)}
                            >
                              {kt.next}
                            </button>
                          </div>
                        </div>
                      ) : null}
                    </>
                  )}
                </section>

                <div ref={passageInspection} tabIndex={-1} role="region" aria-label={kt.passageHeading} className="min-w-0 scroll-mt-4">
                  {selectedChunk ? (
                    <>
                    <a href="#knowledge-passage-list" className="mb-2 inline-flex min-h-11 items-center text-sm font-semibold text-[var(--kundali-navy)] underline underline-offset-4 lg:hidden">
                      {kt.tabPassages}
                    </a>
                    <KnowledgePassageInspector
                      key={`${selectedChunk.citation_id}:${selectedChunk.content_sha256}:${selectedChunk.active_display_approval?.id}`}
                      actorId={actorId}
                      source={detail}
                      chunk={selectedChunk}
                      locale={locale}
                      kt={kt}
                      onDenied={onDenied}
                      onUnavailable={onUnavailable}
                      onUpdated={refreshAllAfterPassageMutation}
                      onError={(errIssue) => setIssue(errIssue)}
                    />
                    </>
                  ) : (
                    <p className={`${adminSheet} p-4 text-sm text-[var(--kundali-muted)]`}>
                      {kt.selectPassagePrompt}
                    </p>
                  )}
                </div>
              </div>
            </div>
          ) : null}

          {tab === "publish" ? (
            isRightsWithdrawn ? (
              <section
                aria-label={kt.rightsWithdrawnTerminalTitle}
                className="space-y-3 rounded border border-[var(--kundali-crimson-border)] bg-[var(--kundali-crimson-bg)] p-4 sm:p-5"
              >
                <h3 className="text-base font-semibold text-[var(--kundali-crimson)]">
                  {kt.rightsWithdrawnTerminalTitle}
                </h3>
                <p className="text-sm leading-relaxed text-[var(--kundali-ink)]">
                  {kt.rightsWithdrawnTerminalBody}
                </p>
                <p className="text-xs font-semibold leading-relaxed text-[var(--kundali-crimson)]">
                  {kt.rightsWithdrawnNoRepublish}
                </p>
                {detail.withdrawn_at || detail.withdrawal_reason ? (
                  <dl className="space-y-1.5 border-t border-[var(--kundali-crimson-border)] pt-3 text-xs">
                    <dt className="font-semibold text-[var(--kundali-muted)]">
                      {kt.rightsWithdrawnRecorded}
                    </dt>
                    {detail.withdrawn_at ? (
                      <dd className="tabular-data text-[var(--kundali-ink)]">
                        {formatReviewTimestamp(detail.withdrawn_at, locale, "—")}
                      </dd>
                    ) : null}
                    {detail.withdrawal_reason ? (
                      <dd className="text-[var(--kundali-ink)] [overflow-wrap:anywhere]">
                        {detail.withdrawal_reason}
                      </dd>
                    ) : null}
                  </dl>
                ) : null}
              </section>
            ) : (
              <div className="grid items-start gap-4 lg:grid-cols-2">
                <section className={`${adminSheet} space-y-3 p-3.5 sm:p-5`}>
                  {isPublished ? (
                    <>
                      <h3 className="text-base font-semibold text-[var(--kundali-navy)]">
                        {kt.publishedActiveHeading}
                      </h3>
                      <p className="text-sm leading-relaxed text-[var(--kundali-ink)]">
                        {kt.publishedActiveBody}
                      </p>
                      <dl className="divide-y divide-[var(--kundali-border-subtle)] text-xs">
                        {detail.published_at ? (
                          <div className="flex justify-between gap-3 py-1.5">
                            <dt className="font-semibold text-[var(--kundali-muted)]">
                              {kt.publishedAtLabel}
                            </dt>
                            <dd className="tabular-data text-end">
                              {formatReviewTimestamp(detail.published_at, locale, "—")}
                            </dd>
                          </div>
                        ) : null}
                        {detail.publication_review ? (
                          <div className="flex justify-between gap-3 py-1.5">
                            <dt className="font-semibold text-[var(--kundali-muted)]">
                              {kt.publishedReviewLabel}
                            </dt>
                            <dd className="text-end [overflow-wrap:anywhere]">
                              {detail.publication_review}
                            </dd>
                          </div>
                        ) : null}
                      </dl>
                    </>
                  ) : isSuperseded ? (
                    <>
                      <h3 className="text-base font-semibold text-[var(--kundali-navy)]">
                        {kt.supersededHeading}
                      </h3>
                      <p className="text-sm leading-relaxed text-[var(--kundali-muted)]">
                        {kt.supersededBody}
                      </p>
                    </>
                  ) : isEditorialWithdrawn ? (
                    <>
                      <h3 className="text-base font-semibold text-[var(--kundali-navy)]">
                        {kt.editorialWithdrawnTitle}
                      </h3>
                      <p className="text-sm leading-relaxed text-[var(--kundali-ink)]">
                        {kt.editorialWithdrawnBody}
                      </p>
                      <p className="rounded border border-[var(--kundali-amber-border)] bg-[var(--kundali-amber-bg)] p-3 text-xs leading-relaxed text-[var(--kundali-ink)]">
                        {kt.editorialWithdrawnForwardVersionNote.replace(
                          "{next}",
                          formatReviewNumber(detail.version + 1, locale),
                        )}
                      </p>
                      {detail.withdrawn_at || detail.withdrawal_reason ? (
                        <dl className="space-y-1 border-t border-[var(--kundali-border-subtle)] pt-3 text-xs">
                          <dt className="font-semibold text-[var(--kundali-muted)]">
                            {kt.rightsWithdrawnRecorded}
                          </dt>
                          {detail.withdrawn_at ? (
                            <dd className="tabular-data text-[var(--kundali-ink)]">
                              {formatReviewTimestamp(detail.withdrawn_at, locale, "—")}
                            </dd>
                          ) : null}
                          {detail.withdrawal_reason ? (
                            <dd className="text-[var(--kundali-ink)] [overflow-wrap:anywhere]">
                              {detail.withdrawal_reason}
                            </dd>
                          ) : null}
                        </dl>
                      ) : null}
                    </>
                  ) : (
                    <>
                      <h3 className="text-base font-semibold text-[var(--kundali-navy)]">
                        {kt.publishSectionHeading}
                      </h3>

                      <p className="text-sm font-semibold text-[var(--kundali-ink)]">
                        {kt.publishUsableCount.replace(
                          "{count}",
                          formatReviewNumber(detail.readiness.ready_on_publish_count, locale),
                        )}
                      </p>

                      {detail.readiness.active_predecessor_version !== null ? (
                        <p className="rounded border border-[var(--kundali-amber-border)] bg-[var(--kundali-amber-bg)] p-3 text-xs leading-relaxed text-[var(--kundali-ink)]">
                          {kt.publishSupersessionWarning
                            .replace("{next}", formatReviewNumber(detail.version, locale))
                            .replace(
                              "{prev}",
                              formatReviewNumber(
                                detail.readiness.active_predecessor_version,
                                locale,
                              ),
                            )
                            .replace(
                              "{count}",
                              formatReviewNumber(
                                detail.readiness.active_predecessor_approval_count,
                                locale,
                              ),
                            )}
                        </p>
                      ) : null}

                      {detail.readiness.blockers.length > 0 ? (
                        <ul className="list-disc space-y-1 ps-5 text-xs text-[var(--kundali-muted)]">
                          {detail.readiness.blockers.map((code) => (
                            <li key={code}>{blockerText(code, kt)}</li>
                          ))}
                        </ul>
                      ) : null}

                      {!detail.readiness.can_publish_with_usable_passages ? (
                        <p className="rounded border border-[var(--kundali-border)] bg-[var(--kundali-cream)] px-3 py-2 text-xs text-[var(--kundali-muted)]">
                          {kt.publishDisabledNotice}
                        </p>
                      ) : (
                        <>
                          <div>
                            <label htmlFor={pubReviewId} className="block text-xs font-semibold">
                              {kt.publishReviewLabel}
                            </label>
                            <input
                              id={pubReviewId}
                              type="text"
                              maxLength={500}
                              value={pubReview}
                              disabled={busy}
                              placeholder={kt.publishReviewPlaceholder}
                              onChange={(event) => setPubReview(event.target.value)}
                              className="mt-1 min-h-11 w-full rounded border border-[var(--kundali-border)] bg-white px-3 text-sm"
                            />
                          </div>
                          <div className="flex items-start gap-2.5">
                            <input
                              id={pubAckId}
                              type="checkbox"
                              checked={pubAck}
                              disabled={busy}
                              onChange={(event) => setPubAck(event.target.checked)}
                              className="mt-0.5 h-5 w-5 shrink-0 rounded border-[var(--kundali-border)]"
                            />
                            <label htmlFor={pubAckId} className="text-xs leading-relaxed">
                              {kt.publishAck}
                            </label>
                          </div>
                          <button
                            type="button"
                            className={primaryBtn}
                            disabled={busy || !pubAck || pubReview.trim().length < 3}
                            onClick={() => setDialog("publish")}
                          >
                            {kt.publishButton}
                          </button>
                        </>
                      )}
                    </>
                  )}
                </section>

                <section className={`${adminSheet} space-y-3 p-3.5 sm:p-5`}>
                  <h3 className="text-base font-semibold text-[var(--kundali-navy)]">
                    {isEditorialWithdrawn || isSuperseded
                      ? kt.escalateRightsWithdrawalHeading
                      : kt.withdrawSectionHeading}
                  </h3>

                  {isSuperseded ? (
                    <p className="text-xs leading-relaxed text-[var(--kundali-muted)]">
                      {kt.supersededRightsOnlyNote}
                    </p>
                  ) : null}

                  {!isEditorialWithdrawn && !isSuperseded ? (
                    <fieldset className="space-y-2 text-xs">
                      <legend className="sr-only">{kt.withdrawSectionHeading}</legend>
                      <label className="flex items-start gap-2 rounded border border-[var(--kundali-border-subtle)] p-2.5">
                        <input
                          type="radio"
                          name="withdraw-mode"
                          value="editorial"
                          checked={withdrawMode === "editorial"}
                          onChange={() => {
                            setWithdrawMode("editorial");
                            setWithdrawAck(false);
                          }}
                          className="mt-0.5 h-4 w-4 shrink-0"
                        />
                        <span>{kt.withdrawalModeEditorial}</span>
                      </label>
                      <label className="flex items-start gap-2 rounded border border-[var(--kundali-crimson-border)] bg-[var(--kundali-crimson-bg)]/40 p-2.5">
                        <input
                          type="radio"
                          name="withdraw-mode"
                          value="rights"
                          checked={withdrawMode === "rights"}
                          onChange={() => setWithdrawMode("rights")}
                          className="mt-0.5 h-4 w-4 shrink-0"
                        />
                        <span>{kt.withdrawalModeRights}</span>
                      </label>
                    </fieldset>
                  ) : null}

                  {effectiveWithdrawRights ? (
                    <div className="space-y-2 rounded border border-[var(--kundali-crimson-border)] bg-[var(--kundali-crimson-bg)] p-3 text-xs text-[var(--kundali-crimson)]">
                      <p className="font-semibold">{kt.rightsWithdrawalWarningTitle}</p>
                      <ul className="list-disc space-y-1 ps-4">
                        <li>{kt.rightsWithdrawalPoint1}</li>
                        <li>{kt.rightsWithdrawalPoint2}</li>
                        <li>{kt.rightsWithdrawalPoint3}</li>
                        <li>{kt.rightsWithdrawalPoint4}</li>
                      </ul>
                      <div className="flex items-start gap-2 pt-1 text-[var(--kundali-ink)]">
                        <input
                          id={withdrawAckId}
                          type="checkbox"
                          checked={withdrawAck}
                          disabled={busy}
                          onChange={(event) => setWithdrawAck(event.target.checked)}
                          className="mt-0.5 h-5 w-5 shrink-0 rounded border-[var(--kundali-border)]"
                        />
                        <label htmlFor={withdrawAckId} className="leading-relaxed">
                          {kt.rightsWithdrawalAck}
                        </label>
                      </div>
                    </div>
                  ) : null}

                  <div>
                    <label htmlFor={withdrawReasonId} className="block text-xs font-semibold">
                      {kt.withdrawReasonLabel}
                    </label>
                    <textarea
                      id={withdrawReasonId}
                      rows={3}
                      maxLength={500}
                      value={withdrawReason}
                      disabled={busy}
                      placeholder={kt.reasonPlaceholder}
                      onChange={(event) => setWithdrawReason(event.target.value)}
                      className="mt-1 w-full rounded border border-[var(--kundali-border)] bg-white p-2.5 text-sm"
                    />
                  </div>
                  <button
                    type="button"
                    className={dangerBtn}
                    disabled={
                      busy ||
                      withdrawReason.trim().length < 3 ||
                      (effectiveWithdrawRights && !withdrawAck)
                    }
                    onClick={() => setDialog("withdraw")}
                  >
                    {isEditorialWithdrawn || isSuperseded
                      ? kt.escalateRightsWithdrawalButton
                      : kt.withdrawButton}
                  </button>
                </section>
              </div>
            )
          ) : null}

          {tab === "history" ? (
            <section className={`${adminSheet} overflow-hidden`}>
              <div className="role-filters grid grid-cols-1 gap-3 border-b border-[var(--kundali-border)] p-3 sm:flex sm:flex-wrap sm:items-end sm:px-5">
                <div className="grid gap-1 text-xs font-semibold sm:w-56">
                  <label htmlFor="approval-status-filter">{kt.approvalsFilterStatus}</label>
                  <select
                    id="approval-status-filter"
                    className={selectClass}
                    value={approvalStatusFilter}
                    onChange={(event) => {
                      setApprovalStatusFilter(
                        (DISPLAY_APPROVAL_STATUSES.find((s) => s === event.target.value) ?? "") as
                          | DisplayApprovalStatus
                          | "",
                      );
                      setApprovalOffset(0);
                    }}
                  >
                    <option value="">{kt.all}</option>
                    <option value="active">{kt.approvalActive}</option>
                    <option value="revoked">{kt.approvalRevoked}</option>
                    <option value="superseded">{kt.approvalSuperseded}</option>
                  </select>
                </div>
              </div>
              {!approvals ? (
                <p role="status" className="p-4 text-sm text-[var(--kundali-muted)]">
                  {kt.loadingApprovals}
                </p>
              ) : approvals.items.length === 0 ? (
                <p role="status" className="p-4 text-sm">
                  {kt.noApprovals}
                </p>
              ) : (
                <table role="table" className="role-registry block w-full text-start text-sm sm:table">
                  <thead
                    role="rowgroup"
                    className="sr-only bg-[var(--kundali-strip)] sm:not-sr-only sm:table-header-group"
                  >
                    <tr role="row">
                      <th scope="col" className="px-3 py-2 text-start font-semibold">
                        {kt.colCitation}
                      </th>
                      <th scope="col" className="px-3 py-2 text-start font-semibold">
                        {kt.colApprovalStatus}
                      </th>
                      <th scope="col" className="px-3 py-2 text-start font-semibold">
                        {kt.colReference}
                      </th>
                      <th scope="col" className="px-3 py-2 text-start font-semibold">
                        {kt.colDates}
                      </th>
                    </tr>
                  </thead>
                  <tbody role="rowgroup" className="block sm:table-row-group">
                    {approvals.items.map((item) => (
                      <tr
                        key={item.id}
                        role="row"
                        className="block border-b border-[var(--kundali-border-subtle)] p-3 last:border-b-0 sm:table-row sm:p-0"
                      >
                        <td className="block py-1 font-mono text-xs [overflow-wrap:anywhere] sm:table-cell sm:px-3 sm:py-2.5 sm:align-top">
                          {item.citation_id}
                        </td>
                        <td className="block py-1 text-xs font-semibold sm:table-cell sm:px-3 sm:py-2.5 sm:align-top">
                          {item.status === "active"
                            ? kt.approvalActive
                            : item.status === "superseded"
                              ? kt.approvalSuperseded
                              : kt.approvalRevoked}
                        </td>
                        <td className="block py-1 text-xs [overflow-wrap:anywhere] sm:table-cell sm:px-3 sm:py-2.5 sm:align-top">
                          {item.explanation_review_reference && (
                            <p className="font-semibold">{kt.explanationAttestation}</p>
                          )}
                          <p>{item.explanation_review_reference ?? item.review_reference}</p>
                          {item.revocation_reason ? (
                            <p className="mt-1 text-[var(--kundali-muted)]">
                              {item.revocation_reason}
                            </p>
                          ) : null}
                        </td>
                        <td className="block py-1 text-xs tabular-data sm:table-cell sm:px-3 sm:py-2.5 sm:align-top">
                          <p>{formatReviewTimestamp(item.approved_at, locale, "—")}</p>
                          {item.revoked_at ? (
                            <p className="mt-1 text-[var(--kundali-muted)]">
                              {formatReviewTimestamp(item.revoked_at, locale, "—")}
                            </p>
                          ) : null}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </section>
          ) : null}

          {dialog ? (
            <ConfirmModal
              title={
                dialog === "reject_rights"
                  ? kt.rejectRightsTitle
                  : dialog === "publish"
                    ? kt.publishConfirmTitle
                    : kt.withdrawConfirmTitle
              }
              summary={
                dialog === "reject_rights"
                  ? kt.rejectRightsBody
                  : dialog === "publish"
                    ? `${kt.publishUsableCount.replace("{count}", formatReviewNumber(detail.readiness.ready_on_publish_count, locale))}${
                        detail.readiness.active_predecessor_version !== null
                          ? " " +
                            kt.publishSupersessionWarning
                              .replace("{next}", formatReviewNumber(detail.version, locale))
                              .replace(
                                "{prev}",
                                formatReviewNumber(detail.readiness.active_predecessor_version, locale),
                              )
                              .replace(
                                "{count}",
                                formatReviewNumber(
                                  detail.readiness.active_predecessor_approval_count,
                                  locale,
                                ),
                              )
                          : ""
                      }`
                    : effectiveWithdrawRights
                      ? `${kt.rightsWithdrawalWarningTitle}: ${kt.rightsWithdrawalPoint3}`
                      : kt.withdrawalModeEditorial
              }
              needsReason={dialog === "reject_rights"}
              busy={busy}
              danger={dialog !== "publish"}
              kt={kt}
              onClose={() => setDialog(null)}
              onConfirm={(reason) => {
                if (dialog === "reject_rights") {
                  void runSourceMutation(async (signal) => {
                    const next = await rejectSourceRights(
                      createScopedAuthConfig(auth, actorId, signal),
                      detail.source_id,
                      detail.version,
                      { reason, expected_manifest_sha256: detail.manifest_sha256 },
                      signal,
                    );
                    setDetail(next);
                    setNotice({ kind: "actionSaved" });
                  });
                } else if (dialog === "publish") {
                  void runSourceMutation(async (signal) => {
                    const next = await publishSourceRelease(
                      createScopedAuthConfig(auth, actorId, signal),
                      detail.source_id,
                      detail.version,
                      {
                        publication_review: pubReview.trim(),
                        expected_manifest_sha256: detail.manifest_sha256,
                      },
                      signal,
                    );
                    setDetail(next);
                    setPubReview("");
                    setPubAck(false);
                    setNotice({ kind: "actionSaved" });
                  });
                } else {
                  void runSourceMutation(async (signal) => {
                    const out = await withdrawSourceRelease(
                      createScopedAuthConfig(auth, actorId, signal),
                      detail.source_id,
                      detail.version,
                      {
                        reason: withdrawReason.trim(),
                        rights_withdrawn: effectiveWithdrawRights,
                        expected_manifest_sha256: detail.manifest_sha256,
                      },
                      signal,
                    );
                    setDetail(out.source);
                    setWithdrawReason("");
                    setWithdrawAck(false);
                    if (!effectiveWithdrawRights) {
                      setWithdrawMode("rights");
                    }
                    setNotice({
                      kind: "withdrawDone",
                      revoked: out.revoked_approval_count,
                      purged: out.purged_review_count,
                    });
                  });
                }
              }}
            />
          ) : null}
        </>
      )}
    </div>
  );
}

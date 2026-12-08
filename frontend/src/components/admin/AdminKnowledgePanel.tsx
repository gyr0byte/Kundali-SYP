"use client";

import { useEffect, useEffectEvent, useId, useRef, useState } from "react";
import { useAuthSession } from "@/components/auth/AuthSessionProvider";
import knowledgeEn from "@/i18n/knowledge.en.json";
import knowledgeNe from "@/i18n/knowledge.ne.json";
import {
  knowledgeIssue,
  listKnowledgeSources,
  RIGHTS_CLEARANCE_STATUSES,
  SERVING_STATE_FILTERS,
  type KnowledgeIssue,
  type KnowledgeSourceListResponse,
  type KnowledgeSourceSummary,
  type RightsClearanceStatus,
  type ServingStateFilter,
} from "@/lib/api/knowledge";
import { createScopedAuthConfig } from "@/lib/api/reviews";
import type { Locale } from "@/lib/kundali/types";
import { formatReviewNumber } from "@/lib/reviews/format";
import { adminButton, adminSheet } from "./AdminDataView";
import { KnowledgeImportDialog, type KnowledgeMessages } from "./KnowledgeImportDialog";
import { KnowledgeSourceDetailView } from "./KnowledgeSourceDetail";

const knowledgeMessages = {
  en: knowledgeEn,
  ne: knowledgeNe,
} satisfies Record<Locale, KnowledgeMessages>;

const LIMIT = 20;
const primaryBtn =
  "min-h-11 rounded bg-[var(--kundali-navy)] px-4 py-2 text-sm font-semibold text-white hover:bg-[var(--kundali-navy-hover)] disabled:opacity-60";
const selectClass = "min-h-11 w-full rounded border border-[var(--kundali-border)] bg-white px-2.5 text-sm";

function assertedRightsLabel(status: string, kt: KnowledgeMessages): string {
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

function clearanceLabel(status: RightsClearanceStatus, kt: KnowledgeMessages): string {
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

function servingBadge(row: KnowledgeSourceSummary, kt: KnowledgeMessages, locale: Locale) {
  if (row.enabled && row.retrieval_eligible_count > 0) {
    return (
      <span className="inline-block rounded border border-[var(--kundali-emerald-border)] bg-[var(--kundali-emerald-bg)] px-2 py-0.5 text-xs font-semibold text-[var(--kundali-emerald)]">
        {kt.servingLive.replace(
          "{count}",
          formatReviewNumber(row.retrieval_eligible_count, locale),
        )}
      </span>
    );
  }
  if (row.enabled) {
    return (
      <span className="inline-block rounded border border-[var(--kundali-amber-border)] bg-[var(--kundali-amber-bg)] px-2 py-0.5 text-xs font-semibold text-[var(--kundali-ink)]">
        {kt.servingEmptyWarning}
      </span>
    );
  }
  if (row.rights_clearance_status === "withdrawn" || row.rights_status === "excluded") {
    return (
      <span className="inline-block rounded border border-[var(--kundali-crimson-border)] bg-[var(--kundali-crimson-bg)] px-2 py-0.5 text-xs font-semibold text-[var(--kundali-crimson)]">
        {kt.servingRightsWithdrawn}
      </span>
    );
  }
  if (row.withdrawn_at) {
    return (
      <span className="inline-block rounded border border-[var(--kundali-amber-border)] bg-[var(--kundali-amber-bg)] px-2 py-0.5 text-xs font-semibold text-[var(--kundali-ink)]">
        {kt.servingEditorialWithdrawn}
      </span>
    );
  }
  return (
    <span className="inline-block rounded border border-[var(--kundali-border)] bg-[var(--kundali-strip)] px-2 py-0.5 text-xs font-semibold text-[var(--kundali-ink)]">
      {kt.servingDraft}
    </span>
  );
}

export function AdminKnowledgePanel({
  actorId,
  locale,
  onDenied,
}: {
  actorId: string;
  locale: Locale;
  onDenied: (issue: "expired" | "forbidden") => void;
}) {
  const auth = useAuthSession();
  const kt = knowledgeMessages[locale];
  const searchId = useId();
  const servingId = useId();
  const clearanceId = useId();
  const tierId = useId();

  const [selected, setSelected] = useState<{ sourceId: string; version: number } | null>(null);
  const [importOpen, setImportOpen] = useState(false);

  const [q, setQ] = useState("");
  const [servingState, setServingState] = useState<ServingStateFilter | "">("");
  const [clearance, setClearance] = useState<RightsClearanceStatus | "">("");
  const [tier, setTier] = useState<2 | 3 | "">("");
  const [offset, setOffset] = useState(0);
  const [revision, setRevision] = useState(0);

  const [page, setPage] = useState<KnowledgeSourceListResponse | null>(null);
  const [unavailable, setUnavailable] = useState(false);
  const [issue, setIssue] = useState<KnowledgeIssue | null>(null);
  const [notice, setNotice] = useState<"importInserted" | "importIdenticalNoop" | null>(null);

  const listCtrl = useRef<AbortController | null>(null);

  const loadList = useEffectEvent(async (signal: AbortSignal) => {
    const result = await listKnowledgeSources(
      createScopedAuthConfig(auth, actorId, signal),
      {
        q,
        serving_state: servingState,
        rights_clearance_status: clearance,
        tier,
        limit: LIMIT,
        offset,
      },
      signal,
    );
    return result;
  });

  useEffect(() => {
    if (selected) return;
    const ctrl = new AbortController();
    listCtrl.current = ctrl;
    void loadList(ctrl.signal)
      .then((res) => {
        if (ctrl.signal.aborted) return;
        if (offset > 0 && offset >= res.total) {
          setOffset(Math.max(0, Math.floor((res.total - 1) / LIMIT) * LIMIT));
          return;
        }
        setUnavailable(false);
        setIssue(null);
        setPage(res);
      })
      .catch((err) => {
        if (ctrl.signal.aborted) return;
        const mapped = knowledgeIssue(err);
        if (mapped === "expired" || mapped === "forbidden") {
          onDenied(mapped);
          return;
        }
        if (mapped === "unavailable") {
          setUnavailable(true);
          setIssue(null);
          return;
        }
        setIssue(mapped);
      });
    return () => {
      ctrl.abort();
      if (listCtrl.current === ctrl) listCtrl.current = null;
    };
  }, [actorId, selected, q, servingState, clearance, tier, offset, revision, onDenied]);

  function refreshList(nextOffset = offset) {
    listCtrl.current?.abort();
    setPage(null);
    setUnavailable(false);
    setIssue(null);
    setOffset(nextOffset);
    setRevision((n) => n + 1);
  }

  if (unavailable) {
    return (
      <section className={`${adminSheet} space-y-3 p-5`} role="status">
        <h2 className="text-lg font-semibold text-[var(--kundali-navy)]">{kt.unavailableTitle}</h2>
        <p className="text-sm leading-relaxed text-[var(--kundali-muted)]">{kt.unavailableBody}</p>
        <button type="button" className={adminButton} onClick={() => refreshList(0)}>
          {kt.refresh}
        </button>
      </section>
    );
  }

  if (selected) {
    return (
      <KnowledgeSourceDetailView
        actorId={actorId}
        sourceId={selected.sourceId}
        version={selected.version}
        locale={locale}
        kt={kt}
        onDenied={onDenied}
        onUnavailable={() => {
          setSelected(null);
          setUnavailable(true);
        }}
        onBack={() => {
          setSelected(null);
          refreshList(offset);
        }}
      />
    );
  }

  const hasFilters = Boolean(q.trim() || servingState || clearance || tier);

  return (
    <div className="space-y-4">
      {notice ? (
        <p
          role="status"
          className="rounded border border-[var(--kundali-emerald-border)] bg-[var(--kundali-emerald-bg)] p-3 text-sm text-[var(--kundali-ink)]"
        >
          {kt[notice]}
        </p>
      ) : null}

      <section className={adminSheet} aria-label={kt.colSource}>
        <div className="role-filters grid grid-cols-1 gap-3 border-b border-[var(--kundali-border)] p-3 sm:grid-cols-2 sm:px-5 lg:flex lg:flex-wrap lg:items-end">
          <div className="grid gap-1 text-xs font-semibold sm:col-span-2 lg:min-w-[12rem] lg:flex-1">
            <label htmlFor={searchId}>{kt.searchLabel}</label>
            <input
              id={searchId}
              type="search"
              value={q}
              placeholder={kt.searchPlaceholder}
              onChange={(event) => {
                setQ(event.target.value);
                setOffset(0);
              }}
              className="min-h-11 w-full rounded border border-[var(--kundali-border)] bg-white px-3 text-sm"
            />
          </div>
          <div className="grid gap-1 text-xs font-semibold lg:w-44">
            <label htmlFor={servingId}>{kt.servingStateLabel}</label>
            <select
              id={servingId}
              className={selectClass}
              value={servingState}
              onChange={(event) => {
                setServingState(
                  (SERVING_STATE_FILTERS.find((item) => item === event.target.value) ?? "") as
                    | ServingStateFilter
                    | "",
                );
                setOffset(0);
              }}
            >
              <option value="">{kt.all}</option>
              <option value="serving">{kt.servingLiveFilter}</option>
              <option value="enabled_empty">{kt.servingEmptyWarning}</option>
              <option value="draft">{kt.servingDraft}</option>
              <option value="withdrawn">{kt.servingWithdrawn}</option>
            </select>
          </div>
          <div className="grid gap-1 text-xs font-semibold lg:w-48">
            <label htmlFor={clearanceId}>{kt.rightsClearanceLabel}</label>
            <select
              id={clearanceId}
              className={selectClass}
              value={clearance}
              onChange={(event) => {
                setClearance(
                  (RIGHTS_CLEARANCE_STATUSES.find((item) => item === event.target.value) ?? "") as
                    | RightsClearanceStatus
                    | "",
                );
                setOffset(0);
              }}
            >
              <option value="">{kt.all}</option>
              <option value="pending">{kt.clearancePending}</option>
              <option value="cleared">{kt.clearanceCleared}</option>
              <option value="rejected">{kt.clearanceRejected}</option>
              <option value="withdrawn">{kt.clearanceWithdrawn}</option>
            </select>
          </div>
          <div className="grid gap-1 text-xs font-semibold lg:w-44">
            <label htmlFor={tierId}>{kt.tierLabel}</label>
            <select
              id={tierId}
              className={selectClass}
              value={tier === "" ? "" : String(tier)}
              onChange={(event) => {
                const v = event.target.value;
                setTier(v === "2" ? 2 : v === "3" ? 3 : "");
                setOffset(0);
              }}
            >
              <option value="">{kt.all}</option>
              <option value="2">{kt.tier2}</option>
              <option value="3">{kt.tier3}</option>
            </select>
          </div>
          <div className="flex flex-wrap gap-2 sm:col-span-2 lg:ms-auto lg:w-auto">
            <button type="button" className={`${adminButton} flex-1 sm:flex-none`} onClick={() => refreshList()}>
              {kt.refresh}
            </button>
            <button
              type="button"
              className={`${primaryBtn} flex-1 sm:flex-none`}
              onClick={() => {
                setNotice(null);
                setImportOpen(true);
              }}
            >
              {kt.importButton}
            </button>
          </div>
        </div>

        <p className="border-b border-[var(--kundali-border-subtle)] px-3 py-2 text-xs leading-relaxed text-[var(--kundali-muted)] sm:px-5">
          {kt.boundaryNotice}
        </p>

        {issue ? (
          <p role="alert" className="p-4 text-sm text-[var(--kundali-crimson)]">
            {kt.failed}
          </p>
        ) : null}

        {!page && !issue ? (
          <p role="status" className="p-4 text-sm text-[var(--kundali-muted)]">
            {kt.loading}
          </p>
        ) : null}

        {page && page.items.length === 0 ? (
          <p role="status" className="p-4 text-sm">
            {hasFilters ? kt.emptyFiltered : kt.empty}
          </p>
        ) : null}

        {page && page.items.length > 0 ? (
          <>
            <table role="table" className="role-registry block w-full text-start text-sm sm:table">
              <thead
                role="rowgroup"
                className="sr-only bg-[var(--kundali-strip)] sm:not-sr-only sm:table-header-group"
              >
                <tr role="row">
                  <th scope="col" className="px-3 py-2 text-start font-semibold">
                    {kt.colSource}
                  </th>
                  <th scope="col" className="px-3 py-2 text-start font-semibold">
                    {kt.colAssertedRights}
                  </th>
                  <th scope="col" className="px-3 py-2 text-start font-semibold">
                    {kt.colHumanClearance}
                  </th>
                  <th scope="col" className="px-3 py-2 text-start font-semibold">
                    {kt.colReadiness}
                  </th>
                  <th scope="col" className="px-3 py-2 text-start font-semibold">
                    {kt.colServing}
                  </th>
                  <th scope="col" className="px-3 py-2 text-start font-semibold">
                    {kt.colAction}
                  </th>
                </tr>
              </thead>
              <tbody role="rowgroup" className="block sm:table-row-group">
                {page.items.map((row) => (
                  <tr
                    key={`${row.source_id}@${row.version}`}
                    role="row"
                    className="block border-b border-[var(--kundali-border-subtle)] p-3 last:border-b-0 sm:table-row sm:p-0"
                  >
                    <td className="block py-1.5 sm:table-cell sm:px-3 sm:py-2.5 sm:align-top">
                      <p className="role-source-title font-semibold [overflow-wrap:anywhere]" lang={row.language}>{row.title}</p>
                      <p className="mt-0.5 text-xs text-[var(--kundali-muted)] [overflow-wrap:anywhere]">
                        {row.author} · {row.edition}
                      </p>
                      <p className="mt-0.5 font-mono text-xs text-[var(--kundali-muted)] [overflow-wrap:anywhere]">
                        {row.source_id}@{formatReviewNumber(row.version, locale)} <span className="role-language-code"><span className="sr-only">{kt.fieldLanguage} </span>{row.language}</span>
                      </p>
                    </td>
                    <td className="block py-1 text-xs sm:table-cell sm:px-3 sm:py-2.5 sm:align-top">
                      <span aria-hidden="true" className="role-compact-label sm:hidden">{kt.colAssertedRights}</span>
                      {assertedRightsLabel(row.rights_status, kt)}
                    </td>
                    <td className="block py-1 text-xs sm:table-cell sm:px-3 sm:py-2.5 sm:align-top">
                      <span aria-hidden="true" className="role-compact-label sm:hidden">{kt.colHumanClearance}</span>
                      {clearanceLabel(row.rights_clearance_status, kt)}
                    </td>
                    <td className="block py-1 text-xs tabular-data sm:table-cell sm:px-3 sm:py-2.5 sm:align-top">
                      <span aria-hidden="true" className="role-compact-label sm:hidden">{kt.colReadiness}</span>
                      {kt.passageCountSummary
                        .replace("{approved}", formatReviewNumber(row.editorial_approved_count, locale))
                        .replace("{display}", formatReviewNumber(row.active_display_approval_count, locale))
                        .replace("{usable}", formatReviewNumber(row.retrieval_eligible_count, locale))
                        .replace("{total}", formatReviewNumber(row.chunk_count, locale))}
                    </td>
                    <td className="block py-1 sm:table-cell sm:px-3 sm:py-2.5 sm:align-top">
                      <span aria-hidden="true" className="role-compact-label sm:hidden">{kt.colServing}</span>
                      {servingBadge(row, kt, locale)}
                    </td>
                    <td className="block py-1.5 sm:table-cell sm:px-3 sm:py-2.5 sm:align-top">
                      <button
                        type="button"
                        className={adminButton}
                        onClick={() => {
                          setNotice(null);
                          setSelected({ sourceId: row.source_id, version: row.version });
                        }}
                      >
                        {kt.inspectRelease}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {page.total > LIMIT ? (
              <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--kundali-border)] p-3 sm:px-5">
                <p role="status" className="text-sm tabular-data text-[var(--kundali-muted)]">
                  {formatReviewNumber(offset + 1, locale)}–
                  {formatReviewNumber(offset + page.items.length, locale)} /{" "}
                  {formatReviewNumber(page.total, locale)}
                </p>
                <div className="flex gap-2">
                  <button
                    type="button"
                    className={adminButton}
                    disabled={offset === 0}
                    onClick={() => refreshList(Math.max(0, offset - LIMIT))}
                  >
                    {kt.previous}
                  </button>
                  <button
                    type="button"
                    className={adminButton}
                    disabled={offset + LIMIT >= page.total}
                    onClick={() => refreshList(offset + LIMIT)}
                  >
                    {kt.next}
                  </button>
                </div>
              </div>
            ) : null}
          </>
        ) : null}
      </section>

      {importOpen ? (
        <KnowledgeImportDialog
          actorId={actorId}
          locale={locale}
          kt={kt}
          onDenied={onDenied}
          onUnavailable={() => {
            setImportOpen(false);
            setUnavailable(true);
          }}
          onClose={() => setImportOpen(false)}
          onImported={(result) => {
            setImportOpen(false);
            setNotice(result.inserted ? "importInserted" : "importIdenticalNoop");
            setSelected({ sourceId: result.source_id, version: result.version });
          }}
        />
      ) : null}
    </div>
  );
}

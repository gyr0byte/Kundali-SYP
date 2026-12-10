"use client";

import { useEffect, useEffectEvent, useRef, useState } from "react";
import { useAuthSession } from "@/components/auth/AuthSessionProvider";
import { ApiClientError } from "@/lib/api/client";
import {
  contributionHistory, decideContribution, inspectContribution, inspectPromotion, inspectRevision,
  listAcceptedContributions, listContributions, saveContribution, saveContributionFromReview,
  submitContribution, withdrawContribution,
  type Contribution, type ContributionRevision, type ContributionSummary, type PromotionInspection,
} from "@/lib/api/contributions";
import { createScopedAuthConfig } from "@/lib/api/reviews";
import { AcademicRelease } from "./AcademicRelease";
import type { Locale } from "@/lib/kundali/types";
import {
  button, ContentDetails, contributionMessages, DecisionForm, DraftForm, heading,
  primary, RevisionDetails, sheet, SubmissionForm,
} from "./ContributionForms";

type EntryPage = Awaited<ReturnType<typeof listContributions>>;
type History = Awaited<ReturnType<typeof contributionHistory>>;
type Request = Parameters<typeof listContributions>[0];
type Selection = { kind: "new"; reviewId?: string } | { kind: "owner"; entry: Contribution }
  | { kind: "editor"; entry: ContributionSummary; revision: ContributionRevision }
  | { kind: "promotion"; entry: ContributionSummary; inspection: PromotionInspection };
type Issue = "error" | "denied" | "invalid" | "stale" | "reviewUnavailable" | "reviewTextReused";
type Notice = "saved" | "sent" | "removed" | "withdrawalSaved" | "decisionSaved";

function issueFor(error: unknown): Issue {
  if (!(error instanceof ApiClientError)) return "error";
  if (error.responseCode === "contribution_review_unavailable") return "reviewUnavailable";
  if (error.responseCode === "contribution_review_text_reused") return "reviewTextReused";
  if (error.status === 409 || error.status === 404) return "stale";
  if (error.status === 422 || error.status === 413 || error.status === 400) return "invalid";
  if (error.status === 401 || error.status === 403) return "denied";
  return "error";
}

export function ContributionWorkspace({ actorId, locale, view = "author", reviewId }: {
  actorId: string; locale: Locale; view?: "author" | "queue" | "accepted"; reviewId?: string;
}) {
  const t = contributionMessages[locale];
  const auth = useAuthSession();
  const editorial = view !== "author";
  const [page, setPage] = useState<EntryPage | null>(null);
  const [offset, setOffset] = useState(0);
  const [refreshCount, setRefreshCount] = useState(0);
  const [selected, setSelected] = useState<Selection | null>(() => reviewId ? { kind: "new", reviewId } : null);
  const [editing, setEditing] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [history, setHistory] = useState<History | null>(null);
  const [issue, setIssue] = useState<Issue | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [busy, setBusy] = useState(false);
  const current = useRef<AbortController | null>(null);
  const title = useRef<HTMLHeadingElement>(null);
  const load = useEffectEvent((signal: AbortSignal) => {
    const request = { config: createScopedAuthConfig(auth, actorId, signal), signal };
    return view === "accepted" ? listAcceptedContributions(request, offset) : listContributions(request, editorial, offset);
  });

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal).then((result) => {
      if (!controller.signal.aborted) setPage(result);
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) setIssue(issueFor(error));
    });
    return () => controller.abort();
  }, [offset, refreshCount]);

  useEffect(() => () => current.current?.abort(), []);

  const selectedId = selected?.kind === "new" ? "new" : selected?.entry.id;
  useEffect(() => {
    if (selectedId) title.current?.focus();
  }, [selectedId]);

  async function run<T>(action: (request: Request) => Promise<T>, apply: (result: T) => void) {
    if (current.current) return;
    const controller = new AbortController();
    const { signal } = controller;
    current.current = controller;
    setBusy(true);
    setIssue(null);
    setNotice(null);
    try {
      const result = await action({ config: createScopedAuthConfig(auth, actorId, signal), signal });
      if (!signal.aborted) apply(result);
    } catch (error) {
      if (!signal.aborted) {
        const failure = issueFor(error);
        if (editorial && (failure === "stale" || failure === "denied")) {
          select(null);
          refreshList();
        }
        setIssue(failure);
      }
    } finally {
      if (!signal.aborted) setBusy(false);
      current.current = null;
    }
  }

  function refreshList() {
    setPage(null);
    setRefreshCount((count) => count + 1);
  }

  function select(next: Selection | null) {
    setSelected(next);
    setIssue(null);
    setEditing(false);
    setConfirm(false);
    setHistory(null);
  }

  function open(entry: ContributionSummary) {
    if (view === "accepted") {
      void run((request) => inspectPromotion(request, entry), (inspection) => select({ kind: "promotion", entry, inspection }));
    } else if (editorial) {
      void run((request) => inspectRevision(request, entry), (revision) => select({ kind: "editor", entry, revision }));
    } else {
      void run((request) => inspectContribution(request, entry.id), (result) => select({ kind: "owner", entry: result }));
    }
  }

  function update(entry: Contribution | null, message: Notice) {
    select(entry ? { kind: "owner", entry } : null);
    setNotice(message);
    refreshList();
  }

  function changePage(next: number) {
    setOffset(next);
    setPage(null);
    setIssue(null);
    setNotice(null);
  }

  const number = new Intl.NumberFormat(locale);
  const author = page?.author;
  const ownerEntry = selected?.kind === "owner" ? selected.entry : null;
  const canEdit = ownerEntry && author && (ownerEntry.status === "draft" || ownerEntry.status === "changes_requested");
  const deleting = ownerEntry?.current_revision === 0;
  const withdrawalLabel = deleting ? t.delete : t.withdraw;
  const panelHeading = view === "accepted" ? t.candidates : editorial ? t.queue : t.entries;
  const empty = view === "accepted" ? t.emptyCandidates : editorial ? t.emptyQueue : t.empty;

  return <section className={`${sheet} grid gap-4`} aria-busy={busy}>
    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--kundali-border)] pb-3">
      <h2 ref={title} tabIndex={-1} className={`${heading} min-w-0 break-words`}>
        {selected ? selected.kind === "new" ? selected.reviewId ? t.reviewStart : t.newEntry : <span lang={selected.entry.language}>{selected.entry.title}</span> : panelHeading}
      </h2>
      {selected ? <button className={button} type="button" disabled={busy} onClick={() => { select(null); setNotice(null); }}>{t.back}</button> :
        author && <button className={primary} type="button" disabled={busy} onClick={() => { select({ kind: "new" }); setNotice(null); }}>{t.newEntry}</button>}
    </div>
    {issue && <div className="flex flex-wrap items-center gap-3">
      <p role="alert" className="text-sm text-[var(--kundali-crimson)]">{t[issue]}</p>
      {(issue === "error" || issue === "denied" || issue === "stale") && <button type="button" className={button} disabled={busy} onClick={() => { select(null); refreshList(); }}>{t.refresh}</button>}
    </div>}
    <p role="status" className={notice || busy ? "text-sm text-[var(--kundali-muted)]" : "sr-only"}>{busy ? t.busy : notice ? t[notice] : ""}</p>
    {!selected && (!page ? !issue && <p role="status">{t.loading}</p> : <>
      {!editorial && !author && <p className="text-sm text-[var(--kundali-muted)]">{t.authorRequired}</p>}
      {page.items.length === 0 ? <p className="text-sm">{empty}</p> : (
        <ul className="divide-y divide-[var(--kundali-border-subtle)]">
          {page.items.map((entry) => <li key={entry.id}>
            <button type="button" className="flex min-h-11 w-full flex-wrap items-center justify-between gap-x-4 gap-y-2 rounded px-2 py-3 text-start hover:bg-[var(--kundali-strip)]" disabled={busy} onClick={() => open(entry)}>
              <span lang={entry.language} className="min-w-0 break-words font-semibold text-[var(--kundali-navy)]">{entry.title}</span>
              <span className="text-sm text-[var(--kundali-muted)]">{t[entry.status]} · {t[entry.language]}</span>
            </button>
          </li>)}
        </ul>
      )}
      {(offset > 0 || page.next_offset !== null) && <div className="flex flex-wrap gap-2">
        <button type="button" className={button} disabled={busy || offset === 0} onClick={() => changePage(Math.max(0, offset - 10))}>{t.previous}</button>
        <button type="button" className={button} disabled={busy || page.next_offset === null} onClick={() => changePage(page.next_offset ?? 0)}>{t.next}</button>
      </div>}
    </>)}
    {selected?.kind === "new" && (page && !author ? <p role="status">{t.authorRequired}</p> :
      <DraftForm locale={locale} busy={busy || !author} fromReview={Boolean(selected.reviewId)} onCancel={() => select(null)}
        onSave={(content) => void run((request) => selected.reviewId ? saveContributionFromReview(request, selected.reviewId, content) : saveContribution(request, content),
          (result) => update(result, "saved"))} />)}
    {ownerEntry && (editing ? <DraftForm locale={locale} busy={busy} content={ownerEntry.draft ?? ownerEntry.latest?.content} onCancel={() => setEditing(false)}
      onSave={(content) => void run((request) => saveContribution(request, content, ownerEntry), (result) => update(result, "saved"))} /> : <>
      <p className="w-fit rounded border border-[var(--kundali-border)] bg-[var(--kundali-strip)] px-2 py-1 text-sm font-semibold text-[var(--kundali-navy)]">{t[ownerEntry.status]}</p>
      {ownerEntry.draft && <ContentDetails locale={locale} content={ownerEntry.draft} />}
      {!ownerEntry.draft && ownerEntry.latest && <RevisionDetails locale={locale} revision={ownerEntry.latest} />}
      {ownerEntry.latest && ["accepted", "withdrawn"].includes(ownerEntry.status) && <AcademicRelease
        key={`${ownerEntry.id}:${ownerEntry.version}`} entry={ownerEntry} actorId={actorId} locale={locale}
        digest={ownerEntry.latest.rights.digest} editor={false} />}
      {canEdit && <button type="button" className={`${button} justify-self-start`} disabled={busy} onClick={() => { setEditing(true); setNotice(null); }}>{ownerEntry.draft ? t.edit : t.revise}</button>}
      {ownerEntry.draft && author && <SubmissionForm key={ownerEntry.version} locale={locale} author={author} busy={busy}
        onSubmit={() => void run((request) => submitContribution(request, ownerEntry, author), (result) => update(result, "sent"))} />}
      <div className="flex flex-wrap gap-2">
        {ownerEntry.current_revision > 0 && <button className={button} type="button" aria-expanded={Boolean(history)} disabled={busy} onClick={() => {
          if (history) setHistory(null);
          else void run((request) => contributionHistory(request, ownerEntry.id, 0), setHistory);
        }}>{t.history}</button>}
        {ownerEntry.status !== "withdrawn" && <button className={button} type="button" aria-expanded={confirm} disabled={busy} onClick={() => setConfirm(!confirm)}>{withdrawalLabel}</button>}
      </div>
      {confirm && <div className="grid gap-3 rounded border border-[var(--kundali-crimson)] p-3">
        <p className="text-sm">{deleting ? t.deleteWarning : t.withdrawWarning}</p>
        <div className="flex flex-wrap gap-2">
          <button className={`${button} text-[var(--kundali-crimson)]`} type="button" disabled={busy} onClick={() => void run(
            (request) => withdrawContribution(request, ownerEntry), (result) => update(result, deleting ? "removed" : "withdrawalSaved"),
          )}>{t.confirm} · {withdrawalLabel}</button>
          <button className={button} type="button" disabled={busy} onClick={() => setConfirm(false)}>{t.cancel}</button>
        </div>
      </div>}
      {history && <div className="grid gap-3">
        <h3 className={heading}>{t.history}</h3>
        {history.items.map((revision) => <details key={revision.revision} className="rounded border border-[var(--kundali-border)] px-3">
          <summary className="min-h-11 cursor-pointer py-2 font-semibold">{t.revision.replace("{number}", number.format(revision.revision))} · <span lang={revision.content.language}>{revision.content.title}</span></summary>
          <div className="pb-3"><RevisionDetails locale={locale} revision={revision} /></div>
        </details>)}
        {history.next_offset !== null && <button className={`${button} justify-self-start`} type="button" disabled={busy} onClick={() => void run(
          (request) => contributionHistory(request, ownerEntry.id, history.next_offset ?? 0),
          (next) => setHistory({ ...next, items: [...history.items, ...next.items] }),
        )}>{t.next}</button>}
      </div>}
    </>)}
    {selected?.kind === "editor" && <>
      <p className="text-sm font-semibold text-[var(--kundali-navy)]">{t.revision.replace("{number}", number.format(selected.revision.revision))}</p>
      <RevisionDetails locale={locale} revision={selected.revision} />
      {!selected.revision.editorial && <DecisionForm locale={locale} busy={busy} onDecision={(decision, reason) => void run(
        (request) => decideContribution(request, selected.entry, selected.revision, decision, reason),
        (revision) => { setSelected({ ...selected, revision }); setNotice("decisionSaved"); refreshList(); },
      )} />}
    </>}
    {selected?.kind === "promotion" && <>
      <section className="grid gap-2 rounded border border-[var(--kundali-border)] bg-[var(--kundali-strip)] p-3 text-sm">
        <h3 className={heading}>{t.promotion}</h3>
        <p className="font-semibold">{t[selected.inspection.release_status]}</p>
        <ul className="list-disc space-y-1 ps-5">
          {selected.inspection.blockers.map((blocker) => <li key={blocker}>{t[blocker]}</li>)}
        </ul>
      </section>
      <p className="text-sm font-semibold text-[var(--kundali-navy)]">{t.revision.replace("{number}", number.format(selected.inspection.binding.revision))}</p>
      <RevisionDetails locale={locale} revision={selected.inspection.revision} />
      <AcademicRelease key={selected.entry.id} entry={selected.entry} actorId={actorId} locale={locale}
        digest={selected.inspection.binding.digest} editor />
    </>}
  </section>;
}

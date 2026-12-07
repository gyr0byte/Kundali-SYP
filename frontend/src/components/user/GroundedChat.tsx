"use client";

import Link from "next/link";
import { useLayoutEffect, useRef, useState, type FormEvent } from "react";
import { useAuthSession } from "@/components/auth/AuthSessionProvider";
import { askGroundedChat, chatIssue, CHAT_QUESTION_LIMIT, type ChatResponse } from "@/lib/api/chat";
import {
  createScopedAuthConfig,
  REVIEW_SUBMISSION_REASONS,
  reviewIssue,
  submitReview,
  type ReviewIssue,
  type ReviewSubmissionReason,
  type SubmitterReviewView,
} from "@/lib/api/reviews";
import type { Locale, TimeCertainty } from "@/lib/kundali/types";
import type { ReviewCommonMessages } from "../reviews/ReviewEvidenceView";
import type { UserReviewMessages } from "./UserReviewsPanel";

export interface ChatMessages {
  nextSteps: Record<"snapshot_required" | "unsupported_request" | "insufficient_knowledge", string>;
  title: string;
  intro: string;
  addChart: string;
  viewChart: string;
  context: string;
  tipsGeneral: string;
  tipsUnknown: string;
  tipsChart: string;
  general: string;
  activeChart: string;
  certainty: Record<TimeCertainty, string>;
  independent: string;
  disclaimer: string;
  suggestions: string;
  chartQuestions: string[];
  generalQuestions: string[];
  conversation: string;
  you: string;
  assistant: string;
  clear: string;
  cleared: string;
  question: string;
  placeholder: string;
  send: string;
  sending: string;
  keyboard: string;
  conditional: string;
  historical: string;
  sources: string;
  paraphrase: string;
  sourceLanguage: string;
  sourceLanguages: Record<Locale, string>;
  chapter: string;
  page: string;
  verse: string;
  evaluatedAt: string;
  errors: Record<ReturnType<typeof chatIssue> | "timeout" | "sessionLink", string>;
}

interface ChatChart {
  id: string;
  label: string;
  certainty: TimeCertainty;
}

interface Turn {
  question: string;
  context: ChatChart | null;
  response: ChatResponse;
}

interface Pending {
  question: string;
  chartId: string | null;
  controller: AbortController;
  timer: number;
}

const action = "inline-flex min-h-11 items-center justify-center rounded border border-[var(--kundali-border)] px-3 text-sm font-semibold text-[var(--kundali-navy)] hover:bg-[var(--kundali-strip)] disabled:opacity-60";

interface TurnReviewDraft {
  turnIndex: number;
  reason: ReviewSubmissionReason;
  consentGranted: boolean;
  submitting: boolean;
  error: ReviewIssue | null;
}

export function GroundedChat({
  locale, messages: t, reviewMessages: rt, reviewCommon: rc, owner, chart, backToChart,
}: {
  locale: Locale;
  messages: ChatMessages;
  reviewMessages: UserReviewMessages;
  reviewCommon: ReviewCommonMessages;
  owner: string;
  chart: ChatChart | null;
  backToChart: () => void;
}) {
  const session = useAuthSession();
  const [selected, setSelected] = useState(chart?.id ?? null);
  const context = chart?.id === selected ? chart : null;
  const activeId = context?.id ?? null;
  const [draft, setDraft] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [pending, setPending] = useState<Pending | null>(null);
  const [issue, setIssue] = useState<ReturnType<typeof chatIssue> | "timeout" | null>(null);
  const [notice, setNotice] = useState("");
  const [reviewDraft, setReviewDraft] = useState<TurnReviewDraft | null>(null);
  const [submittedReviews, setSubmittedReviews] = useState<Record<number, SubmitterReviewView>>({});
  const request = useRef<Pending | null>(null);
  const reviewCtrl = useRef<AbortController | null>(null);
  const textarea = useRef<HTMLTextAreaElement>(null);
  const log = useRef<HTMLOListElement>(null);
  const followLatest = useRef(true);
  const isPending = pending !== null && pending.chartId === activeId;

  useLayoutEffect(() => () => {
    if (request.current) {
      request.current.controller.abort();
      window.clearTimeout(request.current.timer);
      request.current = null;
    }
    reviewCtrl.current?.abort();
    reviewCtrl.current = null;
  }, [owner, activeId]);

  useLayoutEffect(() => {
    if (followLatest.current && log.current) log.current.scrollTop = log.current.scrollHeight;
  }, [turns, isPending]);

  function invalidate() {
    if (request.current) {
      request.current.controller.abort();
      window.clearTimeout(request.current.timer);
      request.current = null;
    }
    reviewCtrl.current?.abort();
    reviewCtrl.current = null;
    setReviewDraft(null);
    setPending(null);
    setIssue(null);
  }

  function changeContext(next: string) {
    invalidate();
    setSelected(next || null);
    setNotice("");
  }

  function clearConversation() {
    invalidate();
    setTurns([]);
    setSubmittedReviews({});
    setDraft("");
    followLatest.current = true;
    setNotice(t.cleared);
    textarea.current?.focus();
  }

  async function submitTurnReview(turnIndex: number, response: ChatResponse) {
    const claim = response.reviewable_claim;
    if (!claim || reviewCtrl.current) return;
    if (claim.kind !== "general_explanation" && !response.snapshot?.snapshot_id) return;
    if (!reviewDraft || reviewDraft.turnIndex !== turnIndex) return;
    const ctrl = new AbortController();
    reviewCtrl.current = ctrl;
    setReviewDraft({ ...reviewDraft, submitting: true, error: null });
    try {
      const cfg = createScopedAuthConfig(session, owner, ctrl.signal);
      const created = await submitReview(
        cfg,
        {
          consent_granted: reviewDraft.consentGranted,
          submission_reason: reviewDraft.reason,
          language: response.language,
          snapshot_id: claim.kind === "general_explanation" ? null : (response.snapshot?.snapshot_id ?? null),
          claim,
        },
        ctrl.signal,
      );
      if (!ctrl.signal.aborted) {
        setSubmittedReviews((prev) => ({ ...prev, [turnIndex]: created }));
        setReviewDraft(null);
      }
    } catch (err: unknown) {
      if (!ctrl.signal.aborted) {
        setReviewDraft((prev) =>
          prev && prev.turnIndex === turnIndex
            ? { ...prev, submitting: false, error: reviewIssue(err) }
            : prev,
        );
      }
    } finally {
      if (reviewCtrl.current === ctrl) reviewCtrl.current = null;
    }
  }

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const question = draft.trim();
    const stillOwner = () => {
      const live = session.getSnapshot();
      return live.isAuthenticated && live.user?.id === owner;
    };
    if (!question || question.length > CHAT_QUESTION_LIMIT || request.current || !stillOwner()) return;
    const controller = new AbortController();
    const current: Pending = { question, chartId: activeId, controller, timer: 0 };
    const active = () => request.current === current && stillOwner();
    const finish = () => {
      window.clearTimeout(current.timer);
      request.current = null;
      setPending(null);
    };
    current.timer = window.setTimeout(() => {
      if (!active()) return;
      controller.abort();
      finish();
      setIssue("timeout");
    }, 15_000);
    request.current = current;
    setPending(current);
    setIssue(null);
    setNotice("");
    // A token obtained after an identity change must never carry this question.
    async function scopedToken(getToken: () => Promise<string | null>) {
      if (!active()) return null;
      const token = await getToken();
      return active() && !controller.signal.aborted ? token : null;
    }
    try {
      const response = await askGroundedChat({
        getAccessToken: () => scopedToken(session.getAccessToken),
        onUnauthorizedRefresh: (token) => scopedToken(() => session.onUnauthorizedRefresh(token)),
      }, { question, language: locale, ...(activeId ? { snapshot_id: activeId } : {}) }, controller.signal);
      if (active()) {
        setTurns((previous) => [...previous, { question, context, response }]);
        setDraft("");
      }
    } catch (error) {
      if (active() && !controller.signal.aborted) setIssue(chatIssue(error));
    } finally {
      if (active()) finish();
    }
  }

  const suggestions = context && context.certainty !== "unknown" ? t.chartQuestions : t.generalQuestions;
  const showEmpty = !turns.length && !isPending;
  const dateTime = new Intl.DateTimeFormat(locale === "ne" ? "ne-NP" : "en", {
    dateStyle: "medium", timeStyle: "short", timeZone: "UTC",
  });
  return (
    <div className="grid min-w-0 items-start gap-5 xl:grid-cols-[minmax(0,1fr)_16rem]">
      <aside className="min-w-0 border border-[var(--kundali-border)] bg-[var(--kundali-strip)] p-4 xl:col-start-2 xl:row-start-1">
        <label className="block font-semibold text-[var(--kundali-navy)]" htmlFor="chat-chart">{t.context}</label>
        <select id="chat-chart" value={activeId ?? ""} onChange={(event) => changeContext(event.target.value)}
          className="mt-2 min-h-11 w-full min-w-0 rounded border border-[var(--kundali-border)] bg-white px-2 text-base">
          <option value="">{t.general}</option>
          {chart ? <option value={chart.id}>{t.activeChart}</option> : null}
        </select>
        {context ? <p className="mt-3 wrap-anywhere text-sm font-semibold leading-relaxed">
          {context.label} · {t.certainty[context.certainty]}
        </p> : null}
        <p className="mt-2 text-sm leading-relaxed text-[var(--kundali-muted)]">
          {context ? context.certainty === "unknown" ? t.tipsUnknown : t.tipsChart : t.tipsGeneral}
        </p>
        <Link href="/user" onClick={backToChart} className="mt-2 inline-flex min-h-11 items-center text-sm font-semibold text-[var(--kundali-navy)] underline underline-offset-4">
          {chart ? t.viewChart : t.addChart}
        </Link>
      </aside>

      <section aria-label={t.conversation} className="min-w-0 border border-[var(--kundali-border)] bg-[var(--kundali-surface)] xl:col-start-1 xl:row-start-1">
        <header className="flex min-w-0 flex-wrap items-center justify-between gap-2 border-b border-[var(--kundali-border)] px-4 py-3 sm:px-6">
          <h2 className="text-base font-semibold text-[var(--kundali-navy)]">{t.conversation}</h2>
          <button className={action} type="button" onClick={clearConversation}
            disabled={!turns.length && !isPending && !draft}>{t.clear}</button>
        </header>
        <p className="sr-only" role="status">{notice}</p>
        <p className="px-4 pt-4 text-sm leading-relaxed text-[var(--kundali-muted)] sm:px-6">{t.independent}</p>
        {showEmpty ? (
          <div className="px-4 py-5 sm:px-6">
            <h3 className="text-sm font-semibold text-[var(--kundali-navy)]">{t.suggestions}</h3>
            <ul className="mt-2 flex flex-wrap gap-2">
              {suggestions.map((question) => <li className="min-w-0 max-w-full" key={question}>
                <button type="button" className={`${action} h-auto text-start leading-relaxed`}
                  onClick={() => { setDraft(question); textarea.current?.focus(); }}>
                  {question}
                </button>
              </li>)}
            </ul>
          </div>
        ) : (
          <ol ref={log} tabIndex={0} aria-label={t.conversation} aria-live="polite" aria-relevant="additions text"
            className="max-h-[34rem] overflow-y-auto overscroll-contain px-4 sm:px-6"
            onScroll={(event) => {
              const area = event.currentTarget;
              followLatest.current = area.scrollHeight - area.scrollTop - area.clientHeight < 56;
            }}>
            {turns.map(({ question, response, context }, index) => (
              <li key={index} className="space-y-4 border-b border-[var(--kundali-border-subtle)] py-4 last:border-0">
                <div>
                  <p className="text-sm font-semibold text-[var(--kundali-navy)]">{t.you}</p>
                  <p className="mt-1 whitespace-pre-wrap wrap-anywhere leading-relaxed">{question}</p>
                  <p className="mt-1 wrap-anywhere text-xs leading-relaxed text-[var(--kundali-muted)]">{context?.label ?? t.general}</p>
                </div>
                <div lang={response.language} className="min-w-0">
                  <p className="text-sm font-semibold text-[var(--kundali-navy)]">{t.assistant}</p>
                  <p className="mt-1 max-w-[70ch] whitespace-pre-wrap wrap-anywhere leading-relaxed">
                    {response.approved_passage ? response.claims[0].text : response.answer}
                  </p>
                  {(response.outcome === "snapshot_required" || response.outcome === "unsupported_request" || response.outcome === "insufficient_knowledge") && (
                    <p lang={locale} className="mt-2 max-w-[70ch] text-sm leading-relaxed text-[var(--kundali-muted)]">{t.nextSteps[response.outcome]}</p>
                  )}
                  {response.approved_passage && response.citations.map(({ citation_id, language }) => (
                    <div key={citation_id} className="mt-3 max-w-[70ch]">
                      <p className="text-xs font-medium text-[var(--kundali-muted)]">
                        {t.paraphrase} · {t.sourceLanguage}{" "}
                        {language === "en" || language === "ne" ? t.sourceLanguages[language] : language}
                      </p>
                      <p lang={language} className="mt-1 whitespace-pre-wrap wrap-anywhere leading-relaxed">
                        {response.approved_passage}
                      </p>
                    </div>
                  ))}
                  {response.claims.some((claim) => claim.conditional) ? <p className="mt-2 text-sm font-medium text-[var(--kundali-ink)]">{t.conditional}</p> : null}
                  {response.snapshot && !response.snapshot.is_current_profile_revision ? <p className="mt-2 text-sm text-[var(--kundali-muted)]">{t.historical}</p> : null}
                  {response.evaluated_at ? <p className="mt-2 text-sm text-[var(--kundali-muted)]">
                    {t.evaluatedAt} <time dateTime={response.evaluated_at}>{dateTime.format(new Date(response.evaluated_at))} UTC</time>
                  </p> : null}
                  {response.citations.length ? <details className="group/sources mt-3 border-t border-[var(--kundali-border)]">
                    <summary className="flex min-h-11 cursor-pointer items-center gap-2 text-sm font-semibold text-[var(--kundali-navy)]">
                      <svg aria-hidden="true" className="group-open/sources:rotate-90" width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor"><path d="M6 3l5 5-5 5" /></svg>
                      {t.sources}
                    </summary>
                    <ul className="space-y-3 pb-2 text-sm">
                      {response.citations.map((citation) => <li className="wrap-anywhere leading-relaxed" key={citation.citation_id}>
                        <p lang={citation.language} className="font-semibold">{citation.title}</p>
                        {[citation.author, citation.edition, citation.chapter && `${t.chapter} ${citation.chapter}`,
                          citation.page && `${t.page} ${citation.page}`, citation.verse && `${t.verse} ${citation.verse}`]
                          .filter(Boolean).join(" · ")}
                        <p>{citation.attribution}</p>
                      </li>)}
                    </ul>
                  </details> : null}
                  {response.outcome === "answered" && response.reviewable_claim && (response.reviewable_claim.kind === "general_explanation" || response.snapshot?.snapshot_id) ? (
                    <div className="mt-3 border-t border-[var(--kundali-border-subtle)] pt-3">
                      {submittedReviews[index] ? (
                        <div
                          role="status"
                          className="flex flex-wrap items-center justify-between gap-2 rounded border border-[var(--kundali-emerald-border)] bg-[var(--kundali-emerald-bg)] px-3 py-2 text-xs text-[var(--kundali-emerald)]"
                        >
                          <span className="font-semibold">
                            {rt.submittedSuccess} ({rc.statuses[submittedReviews[index].status]})
                          </span>
                          <Link href="/user/reviews" className="inline-flex min-h-11 items-center font-semibold underline underline-offset-4">
                            {rt.viewInMyReviews}
                          </Link>
                        </div>
                      ) : reviewDraft?.turnIndex === index ? (
                        <div className="space-y-2.5 rounded border border-[var(--kundali-border)] bg-[var(--kundali-cream)] p-3 text-sm">
                          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--kundali-border-subtle)] pb-2">
                            <p className="font-semibold text-[var(--kundali-navy)]">{rt.submitTitle}</p>
                            <button
                              type="button"
                              disabled={reviewDraft.submitting}
                              onClick={() => setReviewDraft(null)}
                              className={action}
                            >
                              {rt.closeForm}
                            </button>
                          </div>
                          <div className="rounded border border-[var(--kundali-border-subtle)] bg-white px-3 py-2 text-xs leading-relaxed text-[var(--kundali-ink)]">
                            <p className="font-semibold text-[var(--kundali-navy)]">{rt.sharedNoticeTitle}</p>
                            <p className="mt-0.5">{rt.sharedItems}</p>
                            <p className="mt-0.5 text-[var(--kundali-muted)]">{rt.excludedItems}</p>
                          </div>
                          <div className="grid gap-2.5 sm:grid-cols-[minmax(0,15rem)_minmax(0,1fr)] sm:items-start">
                            <div>
                              <label htmlFor={`review-reason-${index}`} className="block text-xs font-semibold text-[var(--kundali-navy)]">
                                {rt.reasonLabel}
                              </label>
                              <select
                                id={`review-reason-${index}`}
                                value={reviewDraft.reason}
                                disabled={reviewDraft.submitting}
                                onChange={(event) =>
                                  setReviewDraft({
                                    ...reviewDraft,
                                    reason: event.target.value as ReviewSubmissionReason,
                                  })
                                }
                                className="mt-1 min-h-11 w-full rounded border border-[var(--kundali-border)] bg-white px-2 text-sm"
                              >
                                {REVIEW_SUBMISSION_REASONS.map((reason) => (
                                  <option key={reason} value={reason}>
                                    {rc.submissionReasons[reason]}
                                  </option>
                                ))}
                              </select>
                            </div>
                            <div className="space-y-1 sm:pt-1">
                              <label className="flex items-start gap-2.5 text-xs leading-relaxed text-[var(--kundali-ink)]">
                                <input
                                  type="checkbox"
                                  checked={reviewDraft.consentGranted}
                                  disabled={reviewDraft.submitting}
                                  onChange={(event) =>
                                    setReviewDraft({
                                      ...reviewDraft,
                                      consentGranted: event.target.checked,
                                      error: null,
                                    })
                                  }
                                  className="mt-0.5 h-5 w-5 shrink-0 accent-[var(--kundali-navy)]"
                                />
                                <span>{rt.consentLabel}</span>
                              </label>
                              <p className="ps-7 text-xs text-[var(--kundali-muted)]">{rt.consentHint}</p>
                            </div>
                          </div>
                          {reviewDraft.error ? (
                            <p role="alert" className="text-xs font-medium text-[var(--kundali-crimson)]">
                              {rc.errors[reviewDraft.error]}
                            </p>
                          ) : null}
                          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--kundali-border-subtle)] pt-2">
                            <p className="max-w-[54ch] text-xs leading-relaxed text-[var(--kundali-muted)]">{rc.honestFraming}</p>
                            <button
                              type="button"
                              disabled={!reviewDraft.consentGranted || reviewDraft.submitting}
                              onClick={() => void submitTurnReview(index, response)}
                              className="min-h-11 shrink-0 rounded bg-[var(--kundali-navy)] px-4 text-sm font-semibold text-white hover:bg-[var(--kundali-navy-hover)] disabled:opacity-60"
                            >
                              {reviewDraft.submitting ? rt.submittingButton : rt.submitButton}
                            </button>
                          </div>
                        </div>
                      ) : (
                        <button
                          type="button"
                          onClick={() =>
                            setReviewDraft({
                              turnIndex: index,
                              reason: "user_requested",
                              consentGranted: false,
                              submitting: false,
                              error: null,
                            })
                          }
                          className={action}
                        >
                          {rt.requestReview}
                        </button>
                      )}
                    </div>
                  ) : null}
                </div>
              </li>
            ))}
            {isPending ? <li className="py-4">
              <p className="text-sm font-semibold text-[var(--kundali-navy)]">{t.you}</p>
              <p className="mt-1 whitespace-pre-wrap wrap-anywhere leading-relaxed">{pending.question}</p>
            </li> : null}
          </ol>
        )}
        <form onSubmit={send} className="border-t border-[var(--kundali-border)] px-4 py-4 sm:px-6">
          <label htmlFor="chat-question" className="block text-sm font-semibold text-[var(--kundali-navy)]">{t.question}</label>
          <textarea ref={textarea} id="chat-question" name="question" rows={2} maxLength={CHAT_QUESTION_LIMIT}
            value={draft} readOnly={isPending} placeholder={t.placeholder} aria-describedby="chat-keyboard"
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                event.preventDefault();
                event.currentTarget.form?.requestSubmit();
              }
            }}
            className="mt-2 w-full min-w-0 scroll-my-4 resize-y rounded border border-[var(--kundali-border)] bg-[var(--kundali-cream)] px-3 py-2 text-base leading-relaxed placeholder:text-[var(--kundali-muted)]"
          />
          {issue ? <p role="alert" className="mt-2 text-sm leading-relaxed text-[var(--kundali-crimson)]">
            {t.errors[issue]}
            {issue === "session" ? <Link href="/login?redirect=/user/assistant" className="ms-2 inline-flex min-h-11 items-center underline">{t.errors.sessionLink}</Link> : null}
          </p> : null}
          <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
            <p id="chat-keyboard" className="text-xs leading-relaxed text-[var(--kundali-muted)]">{t.keyboard}</p>
            <button type="submit" disabled={!draft.trim() || isPending}
              className="min-h-11 rounded bg-[var(--kundali-navy)] px-5 text-sm font-semibold text-white hover:bg-[var(--kundali-navy-hover)] active:scale-[.97] motion-reduce:transform-none disabled:opacity-60">
              {isPending ? t.sending : t.send}
            </button>
          </div>
          <p role="status" className="sr-only">{isPending ? t.sending : ""}</p>
          <p className="mt-3 text-xs leading-relaxed text-[var(--kundali-muted)]">{t.disclaimer}</p>
        </form>
      </section>
    </div>
  );
}

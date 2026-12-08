"use client";

import Link from "next/link";
import Image from "next/image";
import { useLayoutEffect, useRef, useState, type FormEvent } from "react";
import { div as MotionDiv, li as MotionItem } from "motion/react-m";
import { useAuthSession } from "@/components/auth/AuthSessionProvider";
import { HeritageMotionProvider, useHeritageMotion } from "@/components/design/HeritageMotionProvider";
import { askGroundedChat, chatIssue, CHAT_QUESTION_LIMIT, type ChatClaimKind, type ChatOutcome, type ChatResponse } from "@/lib/api/chat";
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
import "./grounded-chat.css";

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
  sourceLanguage: string;
  sourceLanguages: Record<Locale, string>;
  chapter: string;
  page: string;
  verse: string;
  evaluatedAt: string;
  welcome: string;
  welcomeBody: string;
  approximate: string;
  chartPlaceholder: string;
  latestReply: string;
  approvedText: string;
  sourceVersion: string;
  reference: string;
  factReference: string;
  periodReference: string;
  claimKinds: Record<ChatClaimKind, string>;
  outcomes: Record<Exclude<ChatOutcome, "answered">, string>;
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

const action = "chat-action";

interface TurnReviewDraft {
  turnIndex: number;
  reason: ReviewSubmissionReason;
  consentGranted: boolean;
  submitting: boolean;
  error: ReviewIssue | null;
}

interface GroundedChatProps {
  locale: Locale;
  messages: ChatMessages;
  reviewMessages: UserReviewMessages;
  reviewCommon: ReviewCommonMessages;
  owner: string;
  chart: ChatChart | null;
  backToChart: () => void;
}

export function GroundedChat(props: GroundedChatProps) {
  return <HeritageMotionProvider><AssistantConversation {...props} /></HeritageMotionProvider>;
}

function AssistantConversation({ locale, messages: t, reviewMessages: rt, reviewCommon: rc, owner, chart, backToChart }: GroundedChatProps) {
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
  const focusAfterReview = useRef<{ index: number; target: "trigger" | "receipt" } | null>(null);
  const reviewIndex = reviewDraft?.turnIndex;
  const isPending = pending !== null && pending.chartId === activeId;
  const enter = useHeritageMotion("evidenceDisclosure");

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
    if (reviewIndex !== undefined) {
      document.getElementById(`chat-review-heading-${reviewIndex}`)?.focus();
    } else if (focusAfterReview.current) {
      const { index, target } = focusAfterReview.current;
      focusAfterReview.current = null;
      document.getElementById(`chat-review-${target}-${index}`)?.focus();
    }
  }, [reviewIndex]);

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
        focusAfterReview.current = { index: turnIndex, target: "receipt" };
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
    <div className="grounded-chat">
      <aside className="chat-context">
        <div className="chat-context-top">
          <label htmlFor="chat-chart">{t.context}</label>
          <select id="chat-chart" value={activeId ?? ""} onChange={(event) => changeContext(event.target.value)}>
            <option value="">{t.general}</option>
            {chart && <option value={chart.id}>{t.activeChart}</option>}
          </select>
        </div>
        <MotionDiv {...enter} key={activeId ?? "general"} className="chat-context-note">
          {context && <>
            <p className="chat-profile-name">{context.label}</p>
            <span className="chat-certainty" data-certainty={context.certainty}>{t.certainty[context.certainty]}</span>
          </>}
          <p>{context?.certainty === "unknown" ? t.tipsUnknown : context?.certainty === "approximate" ? t.approximate : context ? t.tipsChart : t.tipsGeneral}</p>
        </MotionDiv>
        <Link href={locale === "ne" ? "/user?lang=ne" : "/user"} onClick={backToChart} className="chat-chart-link">
          {chart ? t.viewChart : t.addChart} <span aria-hidden="true">↗</span>
        </Link>
      </aside>
      <section className="chat-reading" aria-label={t.conversation}>
        <p className="sr-only" role="status">{notice}</p>
        {showEmpty && (
          <MotionDiv {...enter} className="chat-welcome">
            <div className="chat-welcome-copy">
              <h2>{t.welcome}</h2>
              <p>{t.welcomeBody}</p>
            </div>
            <div className="chat-welcome-mark" aria-hidden="true">
              <Image src="/brand/symbol.svg" width={72} height={72} alt="" unoptimized />
            </div>
            <div className="chat-suggestions">
              <h3>{t.suggestions}</h3>
              <ul>
                {suggestions.map(question => <li key={question}>
                  <button type="button" className="chat-suggestion" onClick={() => {
                    setDraft(question);
                    textarea.current?.focus();
                  }}>
                    {question}<span aria-hidden="true">↗</span>
                  </button>
                </li>)}
              </ul>
            </div>
          </MotionDiv>
        )}
        <form onSubmit={send} className="chat-composer">
          <label htmlFor="chat-question" className="block text-sm font-semibold text-[var(--kundali-navy)]">{t.question}</label>
          <textarea ref={textarea} id="chat-question" name="question" rows={2} maxLength={CHAT_QUESTION_LIMIT}
            value={draft} readOnly={isPending} placeholder={context && context.certainty !== "unknown" ? t.chartPlaceholder : t.placeholder}
            aria-invalid={issue === "invalid" || undefined} aria-describedby={issue ? "chat-keyboard chat-issue" : "chat-keyboard"}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                event.preventDefault();
                event.currentTarget.form?.requestSubmit();
              }
            }}
            className="chat-input"
          />
          {issue ? <p id="chat-issue" role="alert" className="chat-error">
            {t.errors[issue]}
            {issue === "session" ? <Link href="/login?redirect=/user/assistant" className="ms-2 inline-flex min-h-11 items-center underline">{t.errors.sessionLink}</Link> : null}
          </p> : null}
          <div className="chat-composer-tools">
            <p id="chat-keyboard" className="text-xs leading-relaxed text-[var(--kundali-muted)]">{t.keyboard}</p>
            <div className="chat-send-tools">
              <span className="chat-count" aria-hidden="true">{draft.length} / {CHAT_QUESTION_LIMIT}</span>
              <button type="submit" disabled={!draft.trim() || isPending} className="chat-primary">
                {isPending ? t.sending : t.send} <span aria-hidden="true">↑</span>
              </button>
            </div>
          </div>
          <p role="status" className="sr-only">{isPending ? t.sending : ""}</p>
          {turns.length > 0 && <a className="chat-latest" href={`#chat-turn-${turns.length - 1}`}>{t.latestReply} <span aria-hidden="true">↓</span></a>}
          <p className="mt-3 text-xs leading-relaxed text-[var(--kundali-muted)]">{t.disclaimer}</p>
        </form>
        <div className="chat-thread-heading">
          <div><h2>{t.conversation}</h2><p>{t.independent}</p></div>
          <button className={action} type="button" onClick={clearConversation}
            disabled={!turns.length && !isPending && !draft}>{t.clear}</button>
        </div>
        {(!showEmpty) && (
          <ol aria-label={t.conversation} aria-live="polite" aria-relevant="additions" className="chat-thread">
            {turns.map(({ question, response, context }, index) => (
              <MotionItem {...enter} key={index} id={`chat-turn-${index}`} tabIndex={-1} className="chat-turn">
                <div className="chat-question">
                  <div className="chat-question-meta"><strong>{t.you}</strong>
                    <span>{context ? `${context.label} · ${t.certainty[context.certainty]}` : t.general}</span>
                  </div>
                  <p className="whitespace-pre-wrap wrap-anywhere">{question}</p>
                </div>
                <div lang={response.language} className="chat-reply" data-outcome={response.outcome} data-claim={response.claims[0]?.kind}>
                  <ReplyContent response={response} t={t} locale={locale} dateTime={dateTime} />
                  {response.outcome === "answered" && response.reviewable_claim && (response.reviewable_claim.kind === "general_explanation" || response.snapshot?.snapshot_id) ? (
                    <div className="mt-3 border-t border-[var(--kundali-border-subtle)] pt-3">
                      {submittedReviews[index] ? (
                        <div
                          role="status" id={`chat-review-receipt-${index}`} tabIndex={-1} className="chat-receipt"
                        >
                          <span className="font-semibold">
                            {rt.submittedSuccess} ({rc.statuses[submittedReviews[index].status]})
                          </span>
                          <Link href={locale === "ne" ? "/user/reviews?lang=ne" : "/user/reviews"} className="inline-flex min-h-11 items-center font-semibold underline underline-offset-4">
                            {rt.viewInMyReviews}
                          </Link>
                        </div>
                      ) : reviewDraft?.turnIndex === index ? (
                        <MotionDiv {...enter} className="chat-review-form" role="group" aria-labelledby={`chat-review-heading-${index}`}>
                          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--kundali-border-subtle)] pb-2">
                            <h3 id={`chat-review-heading-${index}`} tabIndex={-1}>{rt.submitTitle}</h3>
                            <button
                              type="button"
                              disabled={reviewDraft.submitting}
                              onClick={() => {
                                focusAfterReview.current = { index, target: "trigger" };
                                setReviewDraft(null);
                              }}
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
                        </MotionDiv>
                      ) : (
                        <button
                          id={`chat-review-trigger-${index}`}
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
              </MotionItem>
            ))}
            {isPending ? <li className="chat-question chat-pending">
              <p className="text-sm font-semibold text-[var(--kundali-navy)]">{t.you}</p>
              <p className="mt-1 whitespace-pre-wrap wrap-anywhere leading-relaxed">{pending.question}</p>
              <p className="chat-pending-status">{t.sending}</p>
            </li> : null}
          </ol>
        )}

      </section>
    </div>
  );
}

function ReplyContent({ response, t, locale, dateTime }: {
  response: ChatResponse;
  t: ChatMessages;
  locale: Locale;
  dateTime: Intl.DateTimeFormat;
}) {
  const claim = response.claims[0];
  const reviewable = response.reviewable_claim;
  const basis = reviewable && "basis" in reviewable ? reviewable.basis : reviewable;
  const heading = response.outcome === "answered" ? t.claimKinds[claim.kind] : t.outcomes[response.outcome];
  const nextStep = response.outcome === "snapshot_required" || response.outcome === "insufficient_knowledge" ||
    response.outcome === "unsupported_request" ? t.nextSteps[response.outcome] : null;
  return <>
    <div className="chat-reply-header" lang={locale}>
      <span>{t.assistant}</span>
      <h3>{heading}</h3>
    </div>
    <p className="chat-answer">{response.approved_passage ? claim.text : response.answer}</p>
    {nextStep && <p className="chat-answer-note" lang={locale}>{nextStep}</p>}
    {claim?.conditional && <p className="chat-conditional" lang={locale}>{t.conditional}</p>}
    {response.snapshot && !response.snapshot.is_current_profile_revision && (
      <p className="chat-answer-note" lang={locale}>{t.historical}</p>
    )}
    {(response.evaluated_at || (basis && "fact_id" in basis)) && <dl className="chat-fact-meta" lang={locale}>
      {basis && "fact_id" in basis && <div><dt>{t.factReference}</dt><dd><code>{basis.fact_id}</code></dd></div>}
      {basis && "period_id" in basis && <div><dt>{t.periodReference}</dt><dd><code>{basis.period_id}</code></dd></div>}
      {response.evaluated_at && <div><dt>{t.evaluatedAt}</dt><dd>
        <time dateTime={response.evaluated_at}>{dateTime.format(new Date(response.evaluated_at))} UTC</time>
      </dd></div>}
    </dl>}
    {response.citations.length > 0 && <details className="chat-evidence">
      <summary lang={locale}>{t.sources}</summary>
      <ul>
        {response.citations.map(citation => <li key={citation.citation_id}>
          <h4 lang={citation.language}>{citation.title}</h4>
          <p>{[citation.author, citation.edition, citation.chapter && `${t.chapter} ${citation.chapter}`,
            citation.page && `${t.page} ${citation.page}`, citation.verse && `${t.verse} ${citation.verse}`]
            .filter(Boolean).join(" · ")}</p>
          <p>{citation.attribution}</p>
          <dl className="chat-fact-meta" lang={locale}>
            <div><dt>{t.sourceLanguage}</dt><dd>{citation.language === "en" || citation.language === "ne" ? t.sourceLanguages[citation.language] : citation.language}</dd></div>
            <div><dt>{t.sourceVersion}</dt><dd>{citation.source_version}</dd></div>
            <div><dt>{t.reference}</dt><dd><code>{citation.citation_id}</code></dd></div>
          </dl>
          {response.approved_passage && <div className="chat-passage">
            <p lang={locale}>{t.approvedText}</p>
            <p lang={citation.language}>{response.approved_passage}</p>
          </div>}
        </li>)}
      </ul>
    </details>}
  </>;
}

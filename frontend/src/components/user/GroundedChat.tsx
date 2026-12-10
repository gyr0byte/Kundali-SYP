"use client";

import Link from "next/link";
import Image from "next/image";
import { useLayoutEffect, useRef, useState, type FormEvent } from "react";
import { div as MotionDiv, li as MotionItem } from "motion/react-m";
import { useAuthSession } from "@/components/auth/AuthSessionProvider";
import { HeritageMotionProvider, useHeritageMotion } from "@/components/design/HeritageMotionProvider";
import { askCompoundChat, chatIssue, CHAT_QUESTION_LIMIT, type ChatClaimKind, type ChatOutcome, type ChatResponse, type MultipartChatResponse } from "@/lib/api/chat";
import { PLANET_LABELS, ZODIAC_SIGNS } from "@/lib/kundali/constants";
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
  answerParts: string;
  houseSubject: string;
  partialAnswer: string;
  unavailableAnswer: string;
  compoundHint: string;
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
  response: ChatResponse | MultipartChatResponse;
}

interface Pending {
  question: string;
  chartId: string | null;
  controller: AbortController;
  timer: number;
}

const action = "chat-action";

function replyParts(response: ChatResponse | MultipartChatResponse): { id: string; response: ChatResponse }[] {
  if (!("format" in response)) return [{ id: "legacy", response }];
  const base = { language: response.language, disclaimer: response.disclaimer, snapshot: null, evaluated_at: null };
  if (response.outcome === "fallback" && response.fallback_code && response.message) {
    return [{ id: "fallback", response: {
      ...base, outcome: response.fallback_code, answer: response.message, claims: [], citations: [],
    } }];
  }
  return response.parts.map((part) => ({
    id: part.id,
    response: part.disposition === "supported" ? {
      ...base, outcome: "answered", answer: part.claim.text, claims: [part.claim],
      citations: part.citation ? [part.citation] : [], approved_passage: part.approved_passage,
      snapshot: part.snapshot, evaluated_at: part.evaluated_at, reviewable_claim: part.reviewable_claim,
    } : { ...base, outcome: part.reason, answer: part.message, claims: [], citations: [] },
  }));
}

function generalSubject(claim: ChatResponse["claims"][number] | undefined, locale: Locale, t: ChatMessages) {
  const target = claim?.target;
  switch (target?.topic) {
    case "planet_general": return PLANET_LABELS[target.planet][locale];
    case "sign_general": return ZODIAC_SIGNS.find((sign) => sign.en === target.sign)?.[locale];
    case "house_general": return t.houseSubject.replace("{house}", new Intl.NumberFormat(locale === "ne" ? "ne-NP" : "en").format(target.house));
  }
}

interface TurnReviewDraft {
  partKey: string;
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
  const [previousContext, setPreviousContext] = useState(activeId);
  const [draft, setDraft] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [pending, setPending] = useState<Pending | null>(null);
  const [issue, setIssue] = useState<ReturnType<typeof chatIssue> | "timeout" | null>(null);
  const [notice, setNotice] = useState("");
  const [reviewDraft, setReviewDraft] = useState<TurnReviewDraft | null>(null);
  const [submittedReviews, setSubmittedReviews] = useState<Record<string, SubmitterReviewView>>({});
  const request = useRef<Pending | null>(null);
  const reviewCtrl = useRef<AbortController | null>(null);
  const textarea = useRef<HTMLTextAreaElement>(null);
  const focusAfterReview = useRef<{ partKey: string; target: "trigger" | "receipt" } | null>(null);
  const reviewKey = reviewDraft?.partKey;
  const isPending = pending !== null && pending.chartId === activeId;
  const enter = useHeritageMotion("evidenceDisclosure");

  // The parent can replace the saved chart while this workspace stays mounted.
  if (previousContext !== activeId) {
    setPreviousContext(activeId);
    setPending(null);
    setReviewDraft(null);
    setIssue(null);
  }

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
    if (reviewKey !== undefined) {
      document.getElementById(`chat-review-heading-${reviewKey}`)?.focus();
    } else if (focusAfterReview.current) {
      const { partKey, target } = focusAfterReview.current;
      focusAfterReview.current = null;
      document.getElementById(`chat-review-${target}-${partKey}`)?.focus();
    }
  }, [reviewKey]);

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

  function stillOwner() {
    const live = session.getSnapshot();
    return live.isAuthenticated && live.user?.id === owner;
  }

  async function submitTurnReview(partKey: string, response: ChatResponse) {
    const claim = response.reviewable_claim;
    if (!claim || reviewCtrl.current || !stillOwner()) return;
    if (claim.kind !== "general_explanation" && response.snapshot?.snapshot_id !== activeId) return;
    if (!reviewDraft || reviewDraft.partKey !== partKey || !reviewDraft.consentGranted) return;
    const ctrl = new AbortController();
    reviewCtrl.current = ctrl;
    const active = () => reviewCtrl.current === ctrl && !ctrl.signal.aborted && stillOwner();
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
      if (active()) {
        focusAfterReview.current = { partKey, target: "receipt" };
        setSubmittedReviews((prev) => ({ ...prev, [partKey]: created }));
        setReviewDraft(null);
      }
    } catch (err: unknown) {
      if (active()) {
        setReviewDraft((prev) =>
          prev && prev.partKey === partKey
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
      const response = await askCompoundChat({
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
            aria-invalid={issue === "invalid" || undefined} aria-describedby={issue ? "chat-compound-hint chat-keyboard chat-issue" : "chat-compound-hint chat-keyboard"}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                event.preventDefault();
                event.currentTarget.form?.requestSubmit();
              }
            }}
            className="chat-input"
          />
          <p id="chat-compound-hint" className="chat-answer-note">{t.compoundHint}</p>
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
            {turns.map(({ question, response: turnResponse, context }, index) => {
              const responses = replyParts(turnResponse);
              const multipart = "format" in turnResponse;
              const grouped = multipart && (responses.length > 1 || turnResponse.outcome === "partial" || turnResponse.outcome === "unavailable");
              const renderPart = (response: ChatResponse, partKey: string) => {
                const claim = response.reviewable_claim;
                const ReviewHeading = grouped ? "h5" : "h3";
                const canReview = claim && (claim.kind === "general_explanation" ||
                  (activeId !== null && response.snapshot?.snapshot_id === activeId));
                return <>
                  <ReplyContent response={response} t={t} locale={locale} dateTime={dateTime} nested={grouped} />
                  {canReview ? (
                    <div className="mt-3 border-t border-[var(--kundali-border-subtle)] pt-3">
                      {submittedReviews[partKey] ? (
                        <div role="status" id={`chat-review-receipt-${partKey}`} tabIndex={-1} className="chat-receipt">
                          <span className="font-semibold">
                            {rt.submittedSuccess} ({rc.statuses[submittedReviews[partKey].status]})
                          </span>
                          <Link href={locale === "ne" ? "/user/reviews?lang=ne" : "/user/reviews"} className="inline-flex min-h-11 items-center font-semibold underline underline-offset-4">
                            {rt.viewInMyReviews}
                          </Link>
                        </div>
                      ) : reviewDraft?.partKey === partKey ? (
                        <MotionDiv {...enter} className="chat-review-form" role="group" aria-labelledby={`chat-review-heading-${partKey}`}>
                          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--kundali-border-subtle)] pb-2">
                            <ReviewHeading id={`chat-review-heading-${partKey}`} tabIndex={-1}>{rt.submitTitle}</ReviewHeading>
                            <button type="button" disabled={reviewDraft.submitting} onClick={() => {
                              focusAfterReview.current = { partKey, target: "trigger" };
                              setReviewDraft(null);
                            }} className={action}>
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
                              <label htmlFor={`review-reason-${partKey}`} className="block text-xs font-semibold text-[var(--kundali-navy)]">
                                {rt.reasonLabel}
                              </label>
                              <select id={`review-reason-${partKey}`} value={reviewDraft.reason} disabled={reviewDraft.submitting}
                                onChange={(event) => setReviewDraft({ ...reviewDraft, reason: event.target.value as ReviewSubmissionReason })}
                                className="mt-1 min-h-11 w-full rounded border border-[var(--kundali-border)] bg-white px-2 text-sm"
                              >
                                {REVIEW_SUBMISSION_REASONS.map((reason) => (
                                  <option key={reason} value={reason}>{rc.submissionReasons[reason]}</option>
                                ))}
                              </select>
                            </div>
                            <div className="space-y-1 sm:pt-1">
                              <label className="flex items-start gap-2.5 text-xs leading-relaxed text-[var(--kundali-ink)]">
                                <input type="checkbox" checked={reviewDraft.consentGranted} disabled={reviewDraft.submitting}
                                  onChange={(event) => setReviewDraft({ ...reviewDraft, consentGranted: event.target.checked, error: null })}
                                  className="mt-0.5 h-5 w-5 shrink-0 accent-[var(--kundali-navy)]"
                                />
                                <span>{rt.consentLabel}</span>
                              </label>
                              <p className="ps-7 text-xs text-[var(--kundali-muted)]">{rt.consentHint}</p>
                            </div>
                          </div>
                          {reviewDraft.error && <p role="alert" className="text-xs font-medium text-[var(--kundali-crimson)]">
                            {rc.errors[reviewDraft.error]}
                          </p>}
                          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--kundali-border-subtle)] pt-2">
                            <p className="max-w-[54ch] text-xs leading-relaxed text-[var(--kundali-muted)]">{rc.honestFraming}</p>
                            <button type="button" disabled={!reviewDraft.consentGranted || reviewDraft.submitting}
                              onClick={() => void submitTurnReview(partKey, response)}
                              className="min-h-11 shrink-0 rounded bg-[var(--kundali-navy)] px-4 text-sm font-semibold text-white hover:bg-[var(--kundali-navy-hover)] disabled:opacity-60"
                            >
                              {reviewDraft.submitting ? rt.submittingButton : rt.submitButton}
                            </button>
                          </div>
                        </MotionDiv>
                      ) : (
                        <button id={`chat-review-trigger-${partKey}`} type="button" disabled={reviewDraft?.submitting}
                          aria-describedby={grouped ? `chat-part-claim-${partKey}` : undefined}
                          onClick={() => setReviewDraft({ partKey, reason: "user_requested", consentGranted: false, submitting: false, error: null })}
                          className={action}
                        >{rt.requestReview}</button>
                      )}
                    </div>
                  ) : null}
                </>;
              };
              const first = responses[0].response;
              return (
              <MotionItem {...enter} key={index} id={`chat-turn-${index}`} tabIndex={-1} className="chat-turn">
                <div className="chat-question">
                  <div className="chat-question-meta"><strong>{t.you}</strong>
                    <span>{context ? `${context.label} · ${t.certainty[context.certainty]}` : t.general}</span>
                  </div>
                  <p className="whitespace-pre-wrap wrap-anywhere">{question}</p>
                </div>
                <div lang={turnResponse.language} className="chat-reply" data-outcome={grouped ? turnResponse.outcome : first.outcome} data-claim={grouped ? undefined : first.claims[0]?.kind}>
                  {grouped ? <>
                    <div className="chat-reply-header" lang={locale}>
                      <span>{t.assistant}</span>
                      <h3>{turnResponse.outcome === "partial" ? t.partialAnswer : turnResponse.outcome === "unavailable" ? t.unavailableAnswer : t.answerParts}</h3>
                    </div>
                    <ol className="chat-answer-parts" role="list" aria-label={t.answerParts}>
                      {responses.map(({ id, response }) => <li key={id} className="chat-answer-part"
                        data-disposition={response.outcome === "answered" ? "supported" : "unavailable"}>
                        <div id={`chat-part-claim-${index}-${id}`} className="sr-only">
                          {response.claims[0] && <>
                            {t.claimKinds[response.claims[0].kind]} · {generalSubject(response.claims[0], locale, t) ?? response.claims[0].text}
                          </>}
                        </div>
                        {renderPart(response, `${index}-${id}`)}
                      </li>)}
                    </ol>
                  </> : renderPart(first, String(index))}
                  {multipart && turnResponse.disclaimer && <p className="chat-answer-note">{turnResponse.disclaimer}</p>}
                </div>
              </MotionItem>
              );
            })}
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

function ReplyContent({ response, t, locale, dateTime, nested }: {
  response: ChatResponse;
  t: ChatMessages;
  locale: Locale;
  dateTime: Intl.DateTimeFormat;
  nested: boolean;
}) {
  const claim = response.claims[0];
  const reviewable = response.reviewable_claim;
  const basis = reviewable && "basis" in reviewable ? reviewable.basis : reviewable;
  const heading = response.outcome === "answered" ? t.claimKinds[claim.kind] : t.outcomes[response.outcome];
  const nextStep = response.outcome === "snapshot_required" || response.outcome === "insufficient_knowledge" ||
    response.outcome === "unsupported_request" ? t.nextSteps[response.outcome] : null;
  const Heading = nested ? "h4" : "h3";
  const CitationHeading = nested ? "h5" : "h4";
  const subject = nested ? generalSubject(claim, locale, t) : undefined;
  return <>
    <div className="chat-reply-header" lang={locale}>
      {!nested && <span>{t.assistant}</span>}
      <Heading>{heading}</Heading>
    </div>
    <p className="chat-answer">{subject ?? (response.approved_passage ? claim.text : response.answer)}</p>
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
          <CitationHeading lang={citation.language}>{citation.title}</CitationHeading>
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

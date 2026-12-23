"use client";

import { usePlusAccess } from "../Membership";

import Link from "next/link";
import Image from "next/image";
import { useLayoutEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { div as MotionDiv, li as MotionItem } from "motion/react-m";
import { chartSelection, type Selection } from "@/lib/context-question";
import { ChartQuestion, AskAssistant } from "./ContextAssistant";
import { useAuthSession } from "@/components/auth/AuthSessionProvider";
import { HeritageMotionProvider, useHeritageMotion } from "@/components/design/HeritageMotionProvider";
import { ApiClientError } from "@/lib/api/client";
import { type ChoiceAction, type ChoicePrompt, askCompoundChat, replyLanguage, chatIssue, CHAT_QUESTION_LIMIT, readReviewInvitation, type ReviewInvitation,
  type ChatClaimKind, type ChatOutcome, type ChatResponse, type MultipartChatResponse } from "@/lib/api/chat";
import { createSaved, deleteSaved, listSaved, readSavedTurns, renameSaved, savedError, sendSaved,
  type FollowUp, type SavedConversation, type SavedTurn, type TurnSubmission } from "@/lib/api/conversations";
import { PLANET_LABELS, ZODIAC_SIGNS } from "@/lib/kundali/constants";
import { formatReviewNumber, formatReviewTimestamp } from "@/lib/reviews/format";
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
import { ReportAction } from "../moderation/ReportAction";
import { ReportCollection } from "../moderation/ReportCollection";
import { moderationMessages } from "../moderation/ReportEvidence";
import type { UserReviewMessages } from "./UserReviewsPanel";
import { HostedAssistantDemo } from "./HostedAssistantDemo";
import { AnswerText, Transcript, VerifiedReply } from "./VerifiedReply";
import "./grounded-chat.css";

const conversational = process.env.NEXT_PUBLIC_ASSISTANT_PROTOTYPE_ENABLED === "true";

export interface ChatMessages {
  dialogue: Record<"ready" | "show" | "stop" | "facts" | "method" | "actions" | "welcome" | "placeholder" | "gap" | "career" | "education" | "relationships" | "rulerPlacement" | "wait" | "stopped", string>;
  starters: string[];
  prototype: Record<ChoiceAction | "edit" | "cancelled" | "label" | "expired", string>;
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
  nextStar: string;
  nextEnd: string;
  nextRuler: string;
  nextDignity: string;
  nextPeriod: string;
  nextMoon: string;
  nextMeaning: string;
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
  generatedExplanation: string;
  calculatedFact: string;
  generationFallback: string;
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
  saved: {
    history: string; new: string; stateless: string; statelessMode: string; empty: string; loading: string;
    storage: string; consent: string; title: string; scope: string; chart: string;
    create: string; cancel: string; rename: string; saveName: string; remove: string;
    confirmRemove: string; removed: string; expires: string; revision: string; older: string;
    unavailableAnswer: string; followUp: string; followUpQuestion: string; transient: string;
    refresh: string; errors: Record<ReturnType<typeof savedError>, string>;
  };
}

interface ChatChart {
  id: string;
  label: string;
  certainty: TimeCertainty;
}

interface Turn {
  decision?: string;
  id?: string;
  position?: number;
  question: string;
  context: ChatChart | null;
  response: ChatResponse | MultipartChatResponse | null;
  transient?: boolean;
  followUp?: boolean;
  invitation?: ReviewInvitation;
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
  const base = { generation: response.generation, explanation: response.explanation, caveat: response.caveat,
    language: response.language, disclaimer: response.disclaimer, snapshot: null, evaluated_at: null };
  if (response.outcome === "fallback" && response.fallback_code && response.message) {
    return [{ id: "fallback", response: {
      ...base, outcome: response.fallback_code, answer: response.message, claims: [], citations: [],
    } }];
  }
  return response.parts.map((part) => {
    const reading = response.explanations?.find(item => item.part_id === part.id);
    const qualification: Pick<ChatResponse, "generation" | "explanation" | "caveat"> =
      reading ? { generation: "generated", explanation: reading.explanation, caveat: reading.caveat }
        : response.explanations ? { generation: "fallback" } : {};
    return {
      id: part.id,
      response: part.disposition === "supported" ? {
        ...base, ...qualification, outcome: "answered", answer: part.claim.text, claims: [part.claim],
        citations: part.citation ? [part.citation] : [], approved_passage: part.approved_passage,
        snapshot: part.snapshot, evaluated_at: part.evaluated_at, reviewable_claim: part.reviewable_claim,
      } : { ...base, generation: undefined, outcome: part.reason, answer: part.message, claims: [], citations: [] },
    };
  });
}

function generalSubject(claim: ChatResponse["claims"][number] | undefined, locale: Locale, t: ChatMessages) {
  const target = claim?.target;
  switch (target?.topic) {
    case "planet_general": return PLANET_LABELS[target.planet][locale];
    case "sign_general": return ZODIAC_SIGNS.find((sign) => sign.en === target.sign)?.[locale];
    case "house_general": return t.houseSubject.replace("{house}", formatReviewNumber(target.house, locale));
  }
}

interface TurnReviewDraft {
  partKey: string;
  sampleTicket?: string;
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
  return <HeritageMotionProvider><AssistantConversation key={props.owner} {...props} /></HeritageMotionProvider>;
}

function AssistantConversation({ locale, messages: t, reviewMessages: rt, reviewCommon: rc, owner, chart, backToChart }: GroundedChatProps) {
  const session = useAuthSession();
  const [replyLocale, setReplyLocale] = useState(locale);
  const [token, setToken] = useState<string>();
  const [selected, setSelected] = useState(chart?.id ?? null);
  const [saved, setSaved] = useState<SavedConversation | null>(null);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [reportsOpen, setReportsOpen] = useState(false);
  const [reportRefresh, setReportRefresh] = useState(0);
  const [savedItems, setSavedItems] = useState<SavedConversation[]>([]);
  const [retention, setRetention] = useState<number | null>(null);
  const [historyBefore, setHistoryBefore] = useState<number | null>(null);
  const [historyBusy, setHistoryBusy] = useState(false);
  const [historyError, setHistoryError] = useState<ReturnType<typeof savedError> | null>(null);
  const [editMode, setEditMode] = useState<"create" | "rename" | "delete" | null>(null);
  const [title, setTitle] = useState("");
  const [createSnapshotId, setCreateSnapshotId] = useState("");
  const [consent, setConsent] = useState(false);
  const historyRequest = useRef<AbortController | null>(null);
  const retry = useRef<{ id: string; signature: string; body: TurnSubmission } | null>(null);
  const titleField = useRef<HTMLInputElement>(null);
  const deleteHeading = useRef<HTMLParagraphElement>(null);
  const historyButton = useRef<HTMLButtonElement>(null);
  const activeId = saved ? saved.snapshot_id : (chart?.id === selected ? chart.id : null);
  const context = activeId ? (chart?.id === activeId ? chart : saved?.time_certainty ? {
    id: activeId, label: t.saved.chart, certainty: saved.time_certainty,
  } : null) : null;
  const plus = usePlusAccess();
  const [expanded, setExpanded] = useState<{ selection: Selection; question: string }>();
  const [previousContext, setPreviousContext] = useState(activeId);
  const prototype = conversational && !saved;
  const [fresh, setFresh] = useState<Turn["response"]>(null);
  const [choice, setChoice] = useState<ChoicePrompt | null>(null);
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
    setChoice(null);
    setFresh(null);
    setPreviousContext(activeId);
    setExpanded(undefined);
    setToken(undefined);
    setReplyLocale(locale);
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

  useLayoutEffect(() => () => historyRequest.current?.abort(), [owner]);

  useLayoutEffect(() => {
    if (editMode === "delete") deleteHeading.current?.focus();
    if (editMode === "create" || editMode === "rename") titleField.current?.focus();
  }, [editMode]);

  useLayoutEffect(() => {
    const field = textarea.current;
    if (!conversational || !field) return;
    field.style.height = "auto";
    field.style.height = field.scrollHeight + "px";
  }, [draft, choice]);

  function invalidate() {
    setFresh(null);
    setChoice(null);
    setToken(undefined);
    setReplyLocale(locale);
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

  function resetTranscript() {
    invalidate();
    retry.current = null;
    setTurns([]);
    setSubmittedReviews({});
    setDraft("");
    setNotice("");
  }

  function stillOwner() {
    const live = session.getSnapshot();
    return live.isAuthenticated && live.user?.id === owner;
  }

  function upsertSaved(item: SavedConversation) {
    setSavedItems((previous) => [item, ...previous.filter((old) => old.id !== item.id)].slice(0, 8));
  }

  function unselectSaved() {
    resetTranscript();
    setSaved(null);
    setHistoryBefore(null);
    setEditMode(null);
  }

  function handleSavedFailure(error: unknown, targetId?: string) {
    const code = savedError(error);
    if (code === "access") {
      setSavedItems([]);
      unselectSaved();
    } else if (code === "expired" && targetId) {
      setSavedItems((previous) => previous.filter((item) => item.id !== targetId));
      if (saved?.id === targetId) unselectSaved();
    }
    setHistoryError(code);
  }

  async function withHistory(work: (call: Parameters<typeof listSaved>[0]) => Promise<void>, targetId?: string) {
    if (historyRequest.current || request.current || !stillOwner()) return;
    const controller = new AbortController();
    historyRequest.current = controller;
    setHistoryBusy(true);
    setHistoryError(null);
    try {
      await work({ config: createScopedAuthConfig(session, owner, controller.signal), signal: controller.signal });
    } catch (error) {
      if (!controller.signal.aborted && stillOwner()) handleSavedFailure(error, targetId);
    } finally {
      if (historyRequest.current === controller) {
        historyRequest.current = null;
        if (stillOwner()) setHistoryBusy(false);
      }
    }
  }

  function asTurn(item: SavedTurn, binding: SavedConversation): Turn {
    return { id: item.id, position: item.position, question: item.question, response: item.response,
      followUp: item.follow_up, context: binding.snapshot_id && binding.time_certainty ? {
        id: binding.snapshot_id, label: t.saved.chart, certainty: binding.time_certainty,
      } : null };
  }

  function refreshHistory(openId?: string, before?: number) {
    void withHistory(async (call) => {
      if (openId) {
        if (!before && saved?.id !== openId) unselectSaved();
        const page = await readSavedTurns(call, openId, before);
        if (!stillOwner() || call.signal.aborted) return;
        const items = page.items.map((item) => asTurn(item, page.conversation));
        if (before) {
          setTurns((previous) => [...items, ...previous.filter((turn) => !items.some((item) => item.id === turn.id))]);
        } else {
          resetTranscript();
          setTurns(items);
          setEditMode(null);
          textarea.current?.focus();
        }
        setSaved(page.conversation);
        setHistoryBefore(page.before);
      }
      if (!before) {
        const list = await listSaved(call);
        if (!stillOwner() || call.signal.aborted) return;
        setSavedItems(list.items);
        setRetention(list.retention);
      }
    }, openId);
  }

  function saveDetails(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!title.trim() || (editMode === "create" && (!consent || retention === null ||
      (createSnapshotId && createSnapshotId !== chart?.id)))) return;
    void withHistory(async (call) => {
      const item = editMode === "rename" && saved
        ? await renameSaved(call, saved, title.trim())
        : await createSaved(call, title.trim(), createSnapshotId || null);
      if (!stillOwner() || call.signal.aborted) return;
      if (editMode === "create") {
        resetTranscript();
        setHistoryBefore(null);
      }
      setSaved(item);
      upsertSaved(item);
      setEditMode(null);
      textarea.current?.focus();
    }, editMode === "rename" ? saved?.id : undefined);
  }

  function removeSaved() {
    if (!saved) return;
    void withHistory(async (call) => {
      await deleteSaved(call, saved.id);
      if (!stillOwner() || call.signal.aborted) return;
      setSavedItems((previous) => previous.filter((item) => item.id !== saved.id));
      unselectSaved();
      setNotice(t.saved.removed);
      historyButton.current?.focus();
    }, saved.id);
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
          sample_invitation: reviewDraft.sampleTicket,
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
    const scope = plus && conversational && activeId && !saved && !choice && chartSelection(question, activeId);
    if (scope && stillOwner() && !buttonsBusy) {
      setExpanded({ selection: scope, question });
      setToken(undefined);
      setDraft("");
      return;
    }
    await sendQuestion(question);
  }

  async function sendQuestion(question: string, followUp?: FollowUp, selection?: ChoiceAction | "edit") {
    if ((!followUp && (!question || question.length > CHAT_QUESTION_LIMIT)) || request.current ||
      historyRequest.current || !stillOwner()) return;
    const controller = new AbortController();
    const language = replyLanguage(question, replyLocale);
    const contextToken = token;
    const reply = choice && selection ? { nonce: choice.nonce, action: selection === "edit" ? "cancel" as const : selection } : undefined;
    setToken(undefined);
    setFresh(null);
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
      setChoice(null);
      finish();
      setIssue("timeout");
    }, 15_000);
    request.current = current;
    setPending(current);
    setIssue(null);
    setHistoryError(null);
    setNotice("");
    // A token obtained after an identity change must never carry this question.
    async function scopedToken(getToken: () => Promise<string | null>) {
      if (!active()) return null;
      const token = await getToken();
      return active() && !controller.signal.aborted ? token : null;
    }
    try {
      let invitation: ReviewInvitation | undefined;
      let nextToken: string | undefined;
      const receiveInvitation = (headers: Headers) => {
        invitation = readReviewInvitation(headers);
        const value = headers.get("X-Kundali-Context");
        if (value && /^[A-Za-z0-9_-]{1,2046}={0,2}$/.test(value)) nextToken = value;
      };
      const config = {
        getAccessToken: () => scopedToken(session.getAccessToken),
        onUnauthorizedRefresh: (token?: string) => scopedToken(() => session.onUnauthorizedRefresh(token)),
      };
      if (saved) {
        const input = followUp ? { follow_up: followUp } : { question };
        const signature = JSON.stringify({ ...input, language });
        if (retry.current?.id !== saved.id || retry.current.signature !== signature) {
          retry.current = { id: saved.id, signature, body: {
            ...input, language, expected_revision: saved.revision, request_id: crypto.randomUUID(),
          } };
        }
        const receipt = await sendSaved({ config, signal: controller.signal }, saved.id, retry.current.body, receiveInvitation);
        if (!active()) return;
        retry.current = null;
        setSaved(receipt.conversation);
        upsertSaved(receipt.conversation);
        if (receipt.item) {
          setReplyLocale(language);
          setFresh(receipt.item.response);
          const next = { ...asTurn(receipt.item, receipt.conversation), invitation };
          setTurns((previous) => [...previous.filter((turn) => turn.id !== next.id), next]
            .sort((a, b) => (a.position ?? Infinity) - (b.position ?? Infinity)));
        } else if (receipt.transient) {
          const response = receipt.transient;
          setTurns((previous) => [...previous, { question, context, response, transient: true, followUp: !!followUp }]);
        }
        if (!followUp) setDraft("");
        return;
      }
      const response = await askCompoundChat(config,
        { question, language, ...(activeId ? { snapshot_id: activeId } : {}),
          ...(contextToken ? { context_token: contextToken } : {}) }, controller.signal, receiveInvitation, prototype, reply);
      if (active()) {
        if ("kind" in response) {
          setToken(contextToken);
          setChoice(response);
          return;
        }
        setChoice(null);
        if ("cancelled" in response) {
          setToken(contextToken);
          if (selection !== "edit") setDraft("");
          setNotice(t.prototype.cancelled);
          requestAnimationFrame(() => textarea.current?.focus());
          return;
        }
        if (response.outcome === "answered" || response.outcome === "partial") {
          setToken(nextToken);
          setReplyLocale(language);
        }
        setFresh(response);
        const decision = choice && reply ? [choice.prompt, t.prototype[reply.action]].join(" · ") : undefined;
        setTurns((previous) => [...previous, { question, context, response, invitation, decision }]);
        setDraft("");
      }
    } catch (error) {
      if (active() && !controller.signal.aborted) {
        if (reply) setChoice(null);
        if (prototype && error instanceof ApiClientError && error.status === 409) {
          setNotice(t.prototype.expired);
        } else if (saved) handleSavedFailure(error, saved.id);
        else setIssue(chatIssue(error));
      }
    } finally {
      if (active()) finish();
    }
  }

  const suggestions = context && context.certainty !== "unknown" ? (conversational ? t.starters : t.chartQuestions) : t.generalQuestions;
  const latest = turns.at(-1)?.response;
  const parts = latest && (token || saved) && "format" in latest ? latest.parts : [];
  const target = parts.length === 1 && parts[0].disposition === "supported" ? parts[0].claim.target : null;
  const topic = latest && (token || saved) && "format" in latest ? latest.overview?.topic.kind : null;
  const suggestion = topic === "periods" ? t.nextPeriod
    : topic === "ruler" ? t.nextDignity
    : topic && ["career", "education", "relationships", "house"].includes(topic) ? t.nextRuler
    : topic ? t.nextMoon
    : target?.topic === "dasha" ? t.nextEnd
    : target?.topic === "planet_in_sign" || target?.topic === "planet_in_house" ? t.nextStar
    : target?.topic === "nakshatra" || target?.topic === "pada" ? t.nextMeaning : null;
  const showEmpty = !turns.length && !isPending && !choice;
  const actions: ChoiceAction[] = choice?.kind === "period" ? ["MD", "AD", "PD"]
    : choice?.kind === "action" ? ["lord", "dates"]
    : choice?.kind === "placement" ? ["sign", "house"] : ["confirm"];
  const savedMsg = t.saved;
  const buttonsBusy = historyBusy || isPending;
  function onReportSubmitted() {
    setReportsOpen(true);
    setReportRefresh((version) => version + 1);
  }
  const welcome = <>
        {showEmpty && (
          <MotionDiv {...enter} className="chat-welcome"><>
            <div className="chat-welcome-copy">
              <h2>{conversational ? t.dialogue.welcome : t.welcome}</h2>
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
          </></MotionDiv>
        )}

  </>;
  const composer = <>
        {conversational && notice && <p className="chat-answer-note" role="status">{notice}</p>}
        <form onSubmit={send} className="chat-composer">
          {choice && isPending ? <button className="chat-action" type="button" onClick={event => { event.preventDefault(); invalidate(); }}>{t.dialogue.stop}</button> : choice ? <fieldset className="chat-saved-form" disabled={buttonsBusy}>
            <legend className="font-semibold wrap-anywhere">{draft}</legend>
            <p role="status">{choice.prompt}</p>
            <div className="chat-saved-actions">
              {([...actions, "edit", "cancel"] as const).map(key =>
                <button type="button" key={key} data-choice={key}
                  className={key === "confirm" ? "chat-primary" : action}
                  onClick={() => void sendQuestion(draft.trim(), undefined, key)}>
                  {t.prototype[key]}
                </button>)}
            </div>
          </fieldset> : <>
          <label htmlFor="chat-question" className="block text-sm font-semibold text-[var(--kundali-navy)]">{t.question}</label>
          <textarea ref={textarea} id="chat-question" name="question" rows={conversational ? 1 : 2} maxLength={CHAT_QUESTION_LIMIT}
            value={draft} readOnly={isPending} placeholder={context && context.certainty !== "unknown" ? (conversational ? t.dialogue.placeholder : t.chartPlaceholder) : t.placeholder}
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
          {suggestion && !draft && !buttonsBusy && <button type="button" className="chat-suggestion"
            onClick={() => { setDraft(suggestion); textarea.current?.focus(); }}>{suggestion}</button>}
          <p id="chat-compound-hint" className="chat-answer-note">{t.compoundHint}</p>
          {issue ? <p id="chat-issue" role="alert" className="chat-error">
            {t.errors[issue]}
            {issue === "session" ? <Link href="/login?redirect=/user/assistant" className="ms-2 inline-flex min-h-11 items-center underline">{t.errors.sessionLink}</Link> : null}
          </p> : null}
          <div className="chat-composer-tools">
            <p id="chat-keyboard" className="text-xs leading-relaxed text-[var(--kundali-muted)]">{t.keyboard}</p>
            <div className="chat-send-tools">
              <span className="chat-count" aria-hidden="true">{draft.length} / {CHAT_QUESTION_LIMIT}</span>
              {conversational && isPending ? <button type="button" className="chat-primary chat-stop" key="stop" onClick={(event) => {
                // The send control returns synchronously. Never submit the cancelled draft.
                event.preventDefault();
                invalidate();
                setNotice(t.dialogue.stopped);
                textarea.current?.focus();
              }}>{t.dialogue.stop}</button> : <button key="send" type="submit" disabled={!draft.trim() || buttonsBusy} className="chat-primary">
                {isPending ? t.sending : t.send} <span aria-hidden="true">↑</span>
              </button>}
            </div>
          </div>
          </>}
          <p role="status" className="sr-only">{isPending ? t.sending : conversational && fresh ? t.dialogue.ready : ""}</p>
          {!conversational && turns.length > 0 && <a className="chat-latest" href={`#chat-turn-${turns.at(-1)?.id ?? turns.length - 1}`}>{t.latestReply} <span aria-hidden="true">↓</span></a>}
          <p className="mt-3 text-xs leading-relaxed text-[var(--kundali-muted)]">{t.disclaimer}</p>
        </form>

  </>;

  const heading = <>
        <div className="chat-thread-heading">
          <div><h2>{conversational && !saved ? t.prototype.label : t.conversation}</h2>{!saved && <p>{t.independent}</p>}</div>
          {!saved && <button className={action} type="button" onClick={clearConversation}
            disabled={!turns.length && !isPending && !draft}>{t.clear}</button>}
          {saved && historyBefore !== null && <button className={action} type="button" disabled={buttonsBusy}
            onClick={() => refreshHistory(saved.id, historyBefore)}>{savedMsg.older}</button>}
        </div>

  </>;
  const thread = <>
        {(!showEmpty) && (
          <ol aria-label={t.conversation} aria-live={conversational ? "off" : "polite"} aria-relevant="additions" className="chat-thread">
            {turns.map(({ id, question, response: turnResponse, context, transient, followUp, invitation, decision }, index) => {
              const key = id ?? index;
              const responses = turnResponse ? replyParts(turnResponse) : [];
              const multipart = turnResponse && "format" in turnResponse;
              const overview = multipart ? turnResponse.overview : undefined;
              const grouped = !!(multipart && (overview || responses.length > 1 || turnResponse.outcome === "partial" || turnResponse.outcome === "unavailable"));
              const renderPart = (response: ChatResponse, partKey: string, partId: string) => {
                const claim = response.reviewable_claim;
                const ticket = invitation?.partId === partId ? invitation.ticket : undefined;
                const openReview = (sampleTicket?: string) => setReviewDraft({
                  partKey, sampleTicket, reason: "user_requested", consentGranted: false, submitting: false, error: null,
                });
                const ReviewHeading = grouped ? "h5" : "h3";
                const canReview = claim && (claim.kind === "general_explanation" ||
                  (activeId !== null && response.snapshot?.snapshot_id === activeId));
                return <>
                  <ReplyContent inOverview={!!overview} overviewGap={conversational && !!overview && responses.length === 1 && response.outcome === "insufficient_knowledge"} response={response} t={t} locale={locale} nested={grouped} />
                  {(claim || canReview) && <Disclosure styleName="chat-tools" label={t.dialogue.actions}>
                  {claim && response.outcome === "answered" ? <ReportAction
                    selection={saved && id && !transient && (partId === "part-1" || partId === "part-2" || partId === "part-3")
                      ? { kind: "saved", conversation_id: saved.id, turn_id: id, part_id: partId }
                      : { kind: "unsaved", language: response.language, snapshot_id: response.snapshot?.snapshot_id ?? null, claim }}
                    canCite={response.citations.length > 0} locale={locale} owner={owner} onSubmitted={onReportSubmitted} /> : null}
                  {saved && id && claim?.kind === "general_explanation" && <button type="button" className={action}
                    disabled={buttonsBusy} onClick={() => void sendQuestion(savedMsg.followUpQuestion, { turn_id: id, part_id: partId })}>
                    {savedMsg.followUp}
                  </button>}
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
                        <MotionDiv {...enter} className="chat-review-form" role="group" aria-labelledby={`chat-review-heading-${partKey}`}><>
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
                        </></MotionDiv>
                      ) : (
                        <div className="flex flex-wrap gap-2">
                          {ticket ? <button type="button" disabled={reviewDraft?.submitting} className={action}
                            onClick={() => openReview(ticket)}>
                            {locale === "ne" ? "चयनित उत्तरको वैकल्पिक समीक्षा" : "Optional review of this sampled answer"}
                          </button> : null}
                          <button id={`chat-review-trigger-${partKey}`} type="button" disabled={reviewDraft?.submitting}
                            aria-describedby={grouped ? `chat-part-claim-${partKey}` : undefined}
                            onClick={() => openReview()} className={action}>{rt.requestReview}</button>
                        </div>
                      )}
                    </div>
                  ) : null}
                  </Disclosure>}
                </>;
              };
              const first = responses[0]?.response;
              return (
              <MotionItem {...enter} key={key} id={`chat-turn-${key}`} tabIndex={-1} className="chat-turn"><>
                <div className="chat-question">
                  <div className="chat-question-meta"><strong>{t.you}</strong>
                    <span>{context ? `${context.label} · ${t.certainty[context.certainty]}` : t.general}</span>
                  </div>
                  <p className="whitespace-pre-wrap wrap-anywhere">{followUp && !transient
                    ? generalSubject(first?.claims[0], locale, t) ?? savedMsg.followUpQuestion : question}</p>
                  {decision && <small>{decision}</small>}
                  {transient && <small>{savedMsg.transient}</small>}
                  {followUp && !transient && first?.claims[0] && <small>{savedMsg.followUpQuestion}</small>}
                </div>
                <div lang={turnResponse?.language ?? locale} className="chat-reply" data-outcome={grouped ? turnResponse?.outcome : first?.outcome} data-claim={grouped ? undefined : first?.claims[0]?.kind}>
                  <VerifiedReply fresh={conversational && !!turnResponse && fresh === turnResponse && session.isAuthenticated && turnResponse.outcome !== "fallback"} showAll={t.dialogue.show}>
                  {!turnResponse || (!first && !overview) ? <>
                    <p lang={locale}>{savedMsg.unavailableAnswer}</p>
                    {saved && id && !transient ? <ReportAction
                      selection={null} reasonOnly canCite={false} locale={locale} owner={owner}
                      onSubmitted={onReportSubmitted} /> : null}
                  </> : grouped ? <>
                    <div className="chat-reply-header" lang={locale}>
                      <span>{t.assistant}</span>
                      <h3>{overview ? <span lang={turnResponse.language}>{overview.title}</span>
                        : turnResponse.outcome === "partial" ? t.partialAnswer : turnResponse.outcome === "unavailable" ? t.unavailableAnswer : t.answerParts}</h3>
                    </div>
                    {overview && <section className="grid min-w-0 gap-2 wrap-anywhere">
                      {overview.snapshot.time_certainty === "approximate" &&
                        <p className="chat-conditional" lang={locale}>{t.conditional}</p>}
                      {conversational && (overview.topic.kind === "career" || overview.topic.kind === "education" || overview.topic.kind === "relationships") &&
                        <p className="chat-answer" lang={locale}><AnswerText>{t.dialogue[overview.topic.kind]}</AnswerText></p>}
                      {conversational && responses.map(({ id, response }, i) =>
                        <Passage key={id} response={response} locale={locale}
                          label={t.approvedText + " [" + (i + 1) + "]" +
                            (i === 1 && first?.claims[0]?.target.topic === "house_general" &&
                              response.claims[0]?.target.topic === "planet_in_house"
                              ? " · " + t.dialogue.rulerPlacement.replace("{planet}",
                                PLANET_LABELS[response.claims[0].target.planet][locale]) : "")} />)}
                      <ul className="chat-lines" role="list">
                        {overview.lines.slice(0, conversational ? 2 : undefined).map((line, i) => <li key={i}><AnswerText>{line}</AnswerText></li>)}
                      </ul>
                      <Disclosure styleName="chat-basis" label={t.dialogue.method}>
                        {conversational && <ul>{overview.lines.slice(2).map((line, i) => <li key={i}>{line}</li>)}</ul>}
                        {overview.evaluated_at && <p className="chat-answer-note">{t.evaluatedAt} ·{" "}
                          <time dateTime={overview.evaluated_at}>{overview.evaluated_at}</time></p>}
                        <small>{overview.method}</small>
                      </Disclosure>
                      <p className="chat-answer-note">{overview.limitation}</p>
                      {turnResponse.outcome === "partial" && (!conversational || responses.length !== 1 || first?.outcome !== "insufficient_knowledge") && <strong lang={locale}>{t.partialAnswer}</strong>}
                    </section>}
                    {!!responses.length && <ol className="chat-answer-parts" role="list" aria-label={t.answerParts}>
                      {responses.map(({ id, response }, i) => <li key={id} className="chat-answer-part"
                        data-disposition={response.outcome === "answered" ? "supported" : "unavailable"}>
                        <div id={`chat-part-claim-${key}-${id}`} className="sr-only">
                          {response.claims[0] && <>
                            {t.claimKinds[response.claims[0].kind]} · {generalSubject(response.claims[0], locale, t) ?? response.claims[0].text}
                          </>}
                        </div>
                        {conversational && overview && response.approved_passage && <strong>[{i + 1}]</strong>}
                        {renderPart(response, `${key}-${id}`, id)}
                      </li>)}
                    </ol>}
                  </> : renderPart(first, String(key), responses[0].id)}
                  {multipart && !conversational && turnResponse.disclaimer && <p className="chat-answer-note">{turnResponse.disclaimer}</p>}
                  </VerifiedReply>
                </div>
              </></MotionItem>
              );
            })}
            {isPending ? <li className="chat-question chat-pending">
              <p className="text-sm font-semibold">{t.you}</p>
              <p className="mt-1 whitespace-pre-wrap wrap-anywhere leading-relaxed">{pending.question}</p>
              <p className="chat-pending-status">{conversational ? t.dialogue.wait : t.sending}</p>
            </li> : null}
          </ol>
        )}
  </>;
  return (
    <div className="grounded-chat" data-dialogue={conversational || undefined}>
      {plus && expanded && context && !saved && <ChartQuestion {...expanded} label={context.label}
        locale={replyLocale} close={() => setExpanded(undefined)} />}
      <aside className="chat-context">
        <details id="assistant-reports" className="chat-saved" open={reportsOpen}
          onToggle={(event) => setReportsOpen(event.currentTarget.open)}>
          <summary className="min-h-11 cursor-pointer py-2 text-sm font-semibold">{moderationMessages[locale].myReports}</summary>
          {reportsOpen ? <ReportCollection admin={false} owner={owner} locale={locale} refreshVersion={reportRefresh} /> : null}
        </details>
        <div className="chat-saved">
          <button ref={historyButton} type="button" className={action} aria-expanded={historyOpen}
            aria-controls="chat-saved-panel" onClick={() => {
              setHistoryOpen(!historyOpen);
              if (!historyOpen) refreshHistory();
            }}>{savedMsg.history}</button>
          {!saved && <p className="chat-answer-note">{savedMsg.statelessMode}</p>}
          <div id="chat-saved-panel" hidden={!historyOpen}>
            <div className="chat-saved-actions">
              <button type="button" className={action} disabled={buttonsBusy} onClick={() => {
                setTitle("");
                setCreateSnapshotId("");
                setConsent(false);
                setEditMode("create");
                setHistoryError(null);
                if (retention === null) refreshHistory();
              }}>{savedMsg.new}</button>
              <button type="button" className={action} disabled={buttonsBusy || !saved} onClick={() => {
                unselectSaved();
                setHistoryError(null);
                textarea.current?.focus();
              }}>{savedMsg.stateless}</button>
              <button type="button" className={action} disabled={buttonsBusy}
                onClick={() => refreshHistory(saved?.id)}>{savedMsg.refresh}</button>
            </div>
            {historyBusy ? <p role="status" className="chat-answer-note">{savedMsg.loading}</p> : null}
            {retention !== null && !savedItems.length && !historyBusy ? <p className="chat-answer-note">{savedMsg.empty}</p> : null}
            {savedItems.length > 0 && <ul className="chat-saved-list" aria-label={savedMsg.history}>
              {savedItems.map((item) => <li key={item.id}>
                <button type="button" aria-current={saved?.id === item.id ? "true" : undefined} disabled={buttonsBusy}
                  onClick={() => refreshHistory(item.id)}>
                  <span>{item.title}</span><small>{item.scope === "chart" ? savedMsg.chart : t.general}</small>
                </button>
              </li>)}
            </ul>}
          </div>
          {historyError && <p role="alert" className="chat-error">{savedMsg.errors[historyError]}</p>}
          {saved && <div className="chat-saved-current">
            <strong className="wrap-anywhere">{saved.title}</strong>
            <small>{saved.scope === "chart" ? savedMsg.chart : t.general}</small>
            {saved.snapshot_revision !== null && <small>{savedMsg.revision.replace("{revision}", formatReviewNumber(saved.snapshot_revision, locale))}</small>}
            {saved.is_current_profile_revision === false && <small>{t.historical}</small>}
            <small>{savedMsg.expires.replace("{date}", formatReviewTimestamp(saved.expires_at, locale, "—", false, "UTC"))}</small>
            <div className="chat-saved-actions">
              <button type="button" className={action} disabled={buttonsBusy} onClick={() => {
                setTitle(saved.title);
                setEditMode("rename");
                setHistoryError(null);
              }}>{savedMsg.rename}</button>
              <button type="button" className={action} disabled={buttonsBusy} onClick={() => {
                setEditMode("delete");
                setHistoryError(null);
              }}>{savedMsg.remove}</button>
            </div>
          </div>}
          {editMode === "delete" && <div className="chat-saved-form" role="group" aria-labelledby="chat-delete-heading">
            <p ref={deleteHeading} id="chat-delete-heading" tabIndex={-1}>{savedMsg.confirmRemove}</p>
            <div className="chat-saved-actions">
              <button type="button" className={action} disabled={buttonsBusy} onClick={() => {
                setEditMode(null);
                historyButton.current?.focus();
              }}>{savedMsg.cancel}</button>
              <button type="button" className="chat-primary" disabled={buttonsBusy} onClick={removeSaved}>{savedMsg.remove}</button>
            </div>
          </div>}
          {(editMode === "create" || editMode === "rename") && <form className="chat-saved-form" onSubmit={saveDetails}>
            <label htmlFor="chat-saved-title">{savedMsg.title}</label>
            <input ref={titleField} id="chat-saved-title" maxLength={80} required value={title}
              onChange={(event) => setTitle(event.target.value)} />
            {editMode === "create" && <>
              <label htmlFor="chat-save-scope">{savedMsg.scope}</label>
              <select id="chat-save-scope" value={createSnapshotId} onChange={(event) => setCreateSnapshotId(event.target.value)}>
                <option value="">{t.general}</option>
                {chart && <option value={chart.id}>{savedMsg.chart} · {chart.label}</option>}
                {createSnapshotId && createSnapshotId !== chart?.id && <option value={createSnapshotId}>{savedMsg.errors.expired}</option>}
              </select>
              {retention !== null && <p id="chat-storage" className="chat-answer-note">{savedMsg.storage.replace("{days}", formatReviewNumber(retention, locale))}</p>}
              <label className="chat-storage-check">
                <input type="checkbox" checked={consent} aria-describedby={retention === null ? undefined : "chat-storage"}
                  onChange={(event) => setConsent(event.target.checked)} />{savedMsg.consent}
              </label>
            </>}
            <div className="chat-saved-actions">
              <button type="button" className={action} disabled={buttonsBusy} onClick={() => {
                setEditMode(null);
                historyButton.current?.focus();
              }}>{savedMsg.cancel}</button>
              <button type="submit" className="chat-primary" disabled={buttonsBusy || !title.trim() ||
                (editMode === "create" && (!consent || retention === null || (!!createSnapshotId && createSnapshotId !== chart?.id)))}>
                {editMode === "create" ? savedMsg.create : savedMsg.saveName}
              </button>
            </div>
          </form>}
        </div>
        {!saved && <>
        <div className="chat-context-top">
          <label htmlFor="chat-chart">{t.context}</label>
          <select id="chat-chart" value={activeId ?? ""} onChange={(event) => changeContext(event.target.value)}>
            <option value="">{t.general}</option>
            {chart && <option value={chart.id}>{conversational ? chart.label : t.activeChart}</option>}
          </select>
        </div>
        <MotionDiv {...enter} key={activeId ?? "general"} className="chat-context-note"><>
          {context && <>
            <p className="chat-profile-name">{context.label} · D1</p>
            <div className="flex flex-wrap gap-x-3">
              <span>D9 <AskAssistant locale={locale} label={context.label}
                selection={{ kind: "division", id: context.id, division: "d9" }} /></span>
              <span>{locale === "ne" ? "योग" : "Yogas"} <AskAssistant locale={locale}
                label={context.label} selection={{ kind: "formation", id: context.id }} /></span>
            </div>
            <span className="chat-certainty" data-certainty={context.certainty}>{t.certainty[context.certainty]}</span>
          </>}
          <p>{context?.certainty === "unknown" ? t.tipsUnknown : context?.certainty === "approximate" ? t.approximate : context ? t.tipsChart : t.tipsGeneral}</p>
        </></MotionDiv>
        </>}
        <Link href={locale === "ne" ? "/user?lang=ne" : "/user"} onClick={backToChart} className="chat-chart-link">
          {chart ? t.viewChart : t.addChart} <span aria-hidden="true">↗</span>
        </Link>
      </aside>
      <section className="chat-reading" aria-label={t.conversation}>
        {!conversational && <p className="sr-only" role="status">{notice}</p>}
        {process.env.NEXT_PUBLIC_HOSTED_ASSISTANT_DEMO_ENABLED === "true" &&
          <HostedAssistantDemo key={owner} owner={owner} locale={locale} />}
        {conversational ? <>
          {heading}
          <Transcript pending={isPending} label={t.conversation} jump={t.latestReply} identity={saved?.id ?? activeId ?? "general"}>
            {welcome}{thread}
          </Transcript>
          {composer}
        </> : <>{welcome}{composer}{heading}{thread}</>}

      </section>
    </div>
  );
}

function Disclosure({ children, label, styleName }: {
  children: ReactNode; label: string; styleName: string;
}) {
  if (!conversational) return children;
  return <details className={styleName}><summary>{label}</summary>{children}</details>;
}

function Passage({ response, label, locale }: { response: ChatResponse; label: string; locale: Locale }) {
  if (!response.approved_passage || !response.citations[0]) return null;
  return <div className="chat-passage">
    <p lang={locale}>{label}</p>
    <p lang={response.citations[0].language}><AnswerText>{response.approved_passage}</AnswerText></p>
  </div>;
}

function ReplyContent({ response, t, locale, nested, overviewGap, inOverview }: {
  inOverview: boolean;
  overviewGap: boolean;
  response: ChatResponse;
  t: ChatMessages;
  locale: Locale;
  nested: boolean;
}) {
  const claim = response.claims[0];
  const reviewable = response.reviewable_claim;
  const basis = reviewable && "basis" in reviewable ? reviewable.basis : reviewable;
  const heading = response.calculation ? t.calculatedFact
    : response.outcome === "answered" ? t.claimKinds[claim.kind] : t.outcomes[response.outcome];
  const nextStep = response.outcome === "snapshot_required" || response.outcome === "insufficient_knowledge" ||
    response.outcome === "unsupported_request" ? t.nextSteps[response.outcome] : null;
  const Heading = nested ? "h4" : "h3";
  const CitationHeading = nested ? "h5" : "h4";
  // Keep exact boundaries, including fractional seconds, in the evidence.
  const timeline = conversational && response.calculation === "get_dasha_timeline";
  let answer = timeline ? response.answer.replace(
    /\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?\+00:00/g,
    stamp => formatReviewTimestamp(stamp, response.language, stamp, true, "UTC") + " UTC",
  ) : response.answer;
  if (conversational && response.language === "ne" && claim?.kind === "chart_fact") {
    const target = claim.target;
    if (target.topic === "planet_in_house" || target.topic === "planet_in_sign") {
      answer = answer.replace(target.planet, PLANET_LABELS[target.planet].ne);
      if (target.topic === "planet_in_house") {
        answer = answer.replace(target.house + " औँ", formatReviewNumber(target.house, "ne") + "औँ");
      } else {
        const sign = ZODIAC_SIGNS.find(item => item.en === target.sign);
        if (sign) answer = answer.replace(target.sign, sign.ne);
      }
    }
  }
  const subject = nested ? generalSubject(claim, locale, t) : undefined;
  return <>
    <div className="chat-reply-header" lang={locale}>
      {!nested && <span>{t.assistant}</span>}
      <Heading>{overviewGap ? t.partialAnswer : heading}</Heading>
    </div>
    {response.generation === "fallback" && <p className="chat-answer-note">{t.generationFallback}</p>}
    {conversational && !inOverview && <Passage response={response} label={t.approvedText} locale={locale} />}
    {response.explanation && response.snapshot && <strong>{t.calculatedFact}</strong>}
    <p className="chat-answer"><AnswerText>{overviewGap ? t.dialogue.gap : subject ?? (response.approved_passage ? claim.text : answer)}</AnswerText></p>
    {nextStep && (!conversational || response.outcome !== "insufficient_knowledge") && <p className="chat-answer-note" lang={locale}>{nextStep}</p>}
    {(claim?.conditional || (response.calculation && response.snapshot?.time_certainty === "approximate")) &&
      <p className="chat-conditional" lang={locale}>{t.conditional}</p>}
    {response.snapshot && !response.snapshot.is_current_profile_revision && (
      <p className="chat-answer-note" lang={locale}>{t.historical}</p>
    )}
    {(response.evaluated_at || (basis && "fact_id" in basis)) && <Disclosure styleName="chat-basis" label={t.dialogue.facts}><dl className="chat-fact-meta" lang={locale}>
      {timeline && <div><dt>{t.calculatedFact}</dt><dd>{response.answer}</dd></div>}
      {basis && "fact_id" in basis && <div><dt>{t.factReference}</dt><dd><code>{basis.fact_id}</code></dd></div>}
      {basis && "period_id" in basis && <div><dt>{t.periodReference}</dt><dd><code>{basis.period_id}</code></dd></div>}
      {response.evaluated_at && <div><dt>{t.evaluatedAt}</dt><dd>
        <time dateTime={response.evaluated_at}>{formatReviewTimestamp(response.evaluated_at, locale, "—", false, "UTC")} UTC</time>
      </dd></div>}
    </dl></Disclosure>}
    {response.generation === "generated" && <div lang={locale}>
      <strong>{t.generatedExplanation}</strong>
      <p className="chat-answer">{response.explanation}</p>
      {response.caveat && <p className="chat-conditional">{response.caveat}</p>}
    </div>}
    {!conversational && <Passage response={response} label={t.approvedText} locale={locale} />}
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
        </li>)}
      </ul>
    </details>}
  </>;
}

"use client";

import { usePlusAccess } from "../Membership";

import { useEffectEvent, useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useOptionalAuthSession } from "@/components/auth/AuthSessionProvider";
import { apiRequest } from "@/lib/api/client";
import { createScopedAuthConfig } from "@/lib/api/reviews";
import { CHAT_QUESTION_LIMIT, replyLanguage } from "@/lib/api/chat";
import type { Locale } from "@/lib/kundali/types";
import { resolveQuestion, type Selection } from "@/lib/context-question";
import { answer, type Answer } from "./context-answer";
import { AnswerText, VerifiedReply } from "./VerifiedReply";
import yogaEn from "@/i18n/natal-yogas.en.json";
import yogaNe from "@/i18n/natal-yogas.ne.json";
import "./context-assistant.css";

type Props = { selection: Selection; locale: Locale; label: string };
type Turn = Answer & { question: string; locale: Locale };
type Session = NonNullable<ReturnType<typeof useOptionalAuthSession>>;

function suggestions(s: Selection, np: boolean) {
  if (s.kind === "division") return np ? ["चन्द्रमा कुन भावमा छ?", "सबै ग्रहहरू", "गणना विधि"] :
    ["Where is the Moon?", "All placements", "How is it calculated?"];
  if (s.kind === "formation") return [s.rule ? (np ? yogaNe : yogaEn)[s.rule].name : np ? "गजकेसरी योग" : "Gajakesari Yoga",
    np ? "सबै योग" : "Which Yogas are present?", np ? "माङ्गलिक जाँच" : "Manglik check"];
  if (s.kind === "milan") return np ? ["कुल अङ्क कति?", "नाडीको अङ्क", "बढी र कम अनुपात", "सबै अङ्क"] :
    ["What is the total?", "Explain Nadi", "Highest and lowest scores", "All scores"];
  if (s.kind === "day") return np ? ["पञ्चाङ्ग", "सूर्योदय र सूर्यास्त", "अङ्ग परिवर्तन"] :
    ["Panchang overview", "Sunrise and sunset", "Transitions"];
  return np ? ["गोचर कहिले हुन्छ?", "कुन राशिमा?", "जन्मकुण्डलीको भाव"] :
    ["When is this event?", "Which sign?", "Natal house overlay"];
}

export function AskAssistant(props: Props) {
  const session = useOptionalAuthSession();
  const owner = session?.user?.id;
  const plus = usePlusAccess();
  if (!plus || !session || !owner || process.env.NEXT_PUBLIC_ASSISTANT_PROTOTYPE_ENABLED !== "true") return null;
  return <Launcher key={JSON.stringify([owner, props])} {...props} owner={owner} session={session} />;
}

type Bound = Props & { owner: string; session: Session };

function contextLabel(label: string, s: Selection, locale: Locale) {
  if (s.kind === "division") return label + " · " + s.division.toUpperCase();
  if (s.kind === "formation") return [label, "D1", s.rule && (locale === "ne" ? yogaNe : yogaEn)[s.rule].name].filter(Boolean).join(" · ");
  return label;
}

function Launcher(props: Bound) {
  const [open, setOpen] = useState(false);
  const ask = props.locale === "ne" ? "सहायकलाई सोध्नुहोस्" : "Ask Assistant";
  return <>
    <button className="context-launch" type="button" aria-haspopup="dialog"
      aria-label={ask + " · " + contextLabel(props.label, props.selection, props.locale)} onClick={() => setOpen(true)}>{ask} ↗</button>
    {open && createPortal(<Conversation {...props} close={() => setOpen(false)} />, document.body)}
  </>;
}

export function ChartQuestion(props: Props & { question: string; close: () => void }) {
  const session = useOptionalAuthSession();
  if (!session?.user) return null;
  return createPortal(<Conversation {...props} session={session} owner={session.user.id} />, document.body);
}

function Conversation({ selection, owner, session, label, locale, close, question }: Bound & { close: () => void; question?: string }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const log = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const pending = useRef<AbortController | null>(null);
  const id = useId();
  const [current, setCurrent] = useState(selection);
  const [topics, setTopics] = useState<string[]>([]);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [draft, setDraft] = useState("");
  const [language, setLanguage] = useState(locale);
  const np = locale === "ne";
  const context = contextLabel(label, current, locale);
  const [choices, setChoices] = useState<string[]>([]);
  useLayoutEffect(() => {
    const node = dialog.current!;
    node.showModal();
    input.current?.focus();
    return () => {
      pending.current?.abort();
      node.close();
    };
  }, []);
  useEffect(() => {
    const expiry = window.setTimeout(() => dialog.current?.close(), 15 * 60 * 1000);
    return () => window.clearTimeout(expiry);
  }, [turns]);
  useLayoutEffect(() => {
    if (log.current) log.current.scrollTop = log.current.scrollHeight;
  }, [turns, busy]);

  const start = useEffectEvent((value: string) => void ask(value));
  useEffect(() => {
    if (!question) return;
    const timer = window.setTimeout(() => start(question), 0);
    return () => window.clearTimeout(timer);
  }, [question]);

  async function ask(question: string) {
    if (pending.current || failed || !question.trim()) return;
    const controller = new AbortController();
    pending.current = controller;
    setBusy(true);
    setDraft("");
    const { signal } = controller;
    const request = resolveQuestion(current, question, topics);
    const lang = replyLanguage(question, language);
    try {
      const config = createScopedAuthConfig(session, owner, signal);
      const capability = current.kind;
      const check = await apiRequest<{ capability: string; message: string | null }>("/chat/context", {
        config, signal, method: "POST", body: { question, language: lang, capability },
      });
      if (check.capability !== capability || (check.message !== null && !check.message?.trim()))
        throw new Error("Invalid context check");
      const result = check.message === null ? await answer(config, signal, request, lang)
        : { text: check.message, evidence: [] };
      if (signal.aborted || session.getSnapshot().user?.id !== owner) return;
      setTopics(check.message ? [] : request.topics);
      setChoices(check.message ? [] : request.choices ?? []);
      if (!check.message) setCurrent(request.selection);
      setLanguage(lang);
      setTurns(history => [...history, { ...result, question, locale: lang }]);
    } catch {
      if (!signal.aborted) {
        setTurns([]);
        setFailed(true);
      }
    } finally {
      pending.current = null;
      setBusy(false);
    }
  }

  return <dialog ref={dialog} aria-labelledby={id} className="context-dialog" lang={locale}
    onClose={e => { if (!e.currentTarget.open) close(); }}>
    <header>
      <div><strong id={id}>{np ? "गणनामा आधारित सहायक" : "Calculation Assistant"}</strong>
        <p>{context}</p></div>
      <button type="button" onClick={() => dialog.current?.close()}>{np ? "बन्द" : "Close"}</button>
    </header>
    <div ref={log} role="log" className="context-log" aria-label={np ? "संवाद" : "Conversation"}>
      <p>{np ? "यो संवाद सुरक्षित हुँदैन। परम्परागत नियम वैज्ञानिक भविष्यवाणी होइनन्।" :
        "This conversation isn’t saved. Traditional rules have no established predictive validity."}</p>
      {turns.map((turn, i) => <article key={i}>
        <p>{turn.question}</p>
        <div lang={turn.locale}>
          <VerifiedReply fresh={i === turns.length - 1} showAll={np ? "पूरै देखाउनुहोस्" : "Show full answer"}>
            <p><AnswerText>{turn.text}</AnswerText></p>
          </VerifiedReply>
          {!!turn.evidence.length && <details><summary>{np ? "प्रमाण र विधि" : "Evidence and method"}</summary>
            {turn.evidence.map((line, index) => <p key={index}>{line}</p>)}</details>}
        </div>
      </article>)}
      {busy && <p role="status">{np ? "गणना जाँच्दै…" : "Checking the calculation…"}</p>}
      {failed && <p role="alert">{np ? "नतिजा पुष्टि भएन। फेरि नतिजा खोलेर प्रयास गर्नुहोस्।" :
        "I couldn’t verify this selection. Reopen the result and try again."}</p>}
    </div>
    {!failed && <footer>
      <div>{[...new Set(choices.length ? choices : suggestions(current, np))].map(q =>
        <button key={q} type="button" disabled={busy} onClick={() => void ask(q)}>{q}</button>)}</div>
      <form onSubmit={event => { event.preventDefault(); void ask(draft.trim()); }}>
        <input id={id + "-question"} name="question" ref={input} autoComplete="off" value={draft} readOnly={busy}
          placeholder={np ? "प्रश्न लेख्नुहोस्" : "Ask about this result"} maxLength={CHAT_QUESTION_LIMIT}
          aria-label={np ? "प्रश्न" : "Question"} onChange={e => setDraft(e.target.value)} />
        <button disabled={!draft.trim() || busy}>{np ? "पठाउनुहोस्" : "Send"}</button>
      </form>
    </footer>}
  </dialog>;
}

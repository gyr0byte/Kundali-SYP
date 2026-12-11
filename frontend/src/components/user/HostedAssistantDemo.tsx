"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { useAuthSession } from "@/components/auth/AuthSessionProvider";
import { apiRequest } from "@/lib/api/client";
import { createScopedAuthConfig } from "@/lib/api/reviews";
import type { Locale } from "@/lib/kundali/types";

interface DemoCase { id: string; question: string; locale: Locale; style: string }
interface Answer {
  passage: string | null;
  citation_id: string | null;
  abstention: string | null;
  disclaimer: string | null;
}
interface Result {
  mode: "model_assisted" | "deterministic" | "fallback" | "abstained";
  baseline: Answer;
  answer: Answer;
}

const copy = {
  en: {
    title: "Hosted model academic demo",
    scope: "Uses fixed synthetic questions and passages. Demo runs stay out of conversation history.",
    question: "Sample question", run: "Run sample", loading: "Running sample…", cases: "Loading samples…",
    baseline: "Deterministic baseline", citation: "Synthetic citation",
    error: "Unable to run the sample. Close and reopen the demo to reload.",
    mode: {
      model_assisted: "Model-assisted answer", deterministic: "Deterministic answer",
      fallback: "Deterministic fallback", abstained: "No grounded answer",
    },
  },
  ne: {
    title: "होस्टेड मोडेलको शैक्षिक प्रदर्शन",
    scope: "यहाँ निश्चित कृत्रिम प्रश्न र अंश प्रयोग हुन्छन्। प्रदर्शनका उत्तर कुराकानी इतिहासमा सुरक्षित हुँदैनन्।",
    question: "नमुना प्रश्न", run: "नमुना चलाउनुहोस्", loading: "नमुना चल्दै छ…", cases: "नमुना लोड हुँदै छन्…",
    baseline: "नियममा आधारित आधाररेखा", citation: "कृत्रिम स्रोत सन्दर्भ",
    error: "नमुना चलाउन सकिएन। पुनः लोड गर्न प्रदर्शन बन्द गरेर खोल्नुहोस्।",
    mode: {
      model_assisted: "मोडेलको सहायताले तयार उत्तर", deterministic: "नियममा आधारित उत्तर",
      fallback: "नियममा आधारित वैकल्पिक नतिजा", abstained: "स्रोतमा आधारित उत्तर उपलब्ध छैन",
    },
  },
};

export function HostedAssistantDemo({ owner, locale }: { owner: string; locale: Locale }) {
  const [open, setOpen] = useState(false);
  return <details className="chat-saved max-w-full" onToggle={(event) => setOpen(event.currentTarget.open)}>
    <summary className="min-h-11 cursor-pointer py-2 text-sm font-semibold">{copy[locale].title}</summary>
    {open && <DemoCaseForm owner={owner} locale={locale} />}
  </details>;
}

function DemoCaseForm({ owner, locale }: { owner: string; locale: Locale }) {
  const auth = useAuthSession();
  const t = copy[locale];
  const [cases, setCases] = useState<DemoCase[] | null>(null);
  const [selection, setSelection] = useState("");
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState(false);
  const [pending, setPending] = useState(false);
  const activeRun = useRef<AbortController | null>(null);
  const chosen = cases?.find((item) => item.id === selection) ?? cases?.[0];

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    const config = createScopedAuthConfig(auth, owner, signal);
    void apiRequest<DemoCase[]>("/assistant-academic/cases", { config, signal }).then(
      (data) => { if (!signal.aborted) setCases(data); },
      () => { if (!signal.aborted) setError(true); },
    );
    return () => {
      controller.abort();
      activeRun.current?.abort();
    };
  }, [auth, owner]);

  async function run(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!chosen || activeRun.current) return;
    const controller = new AbortController();
    const { signal } = controller;
    activeRun.current = controller;
    setPending(true);
    setError(false);
    setResult(null);
    try {
      const config = createScopedAuthConfig(auth, owner, signal);
      const data = await apiRequest<Result>("/assistant-academic/run", {
        method: "POST", body: { case_id: chosen.id }, config, signal,
      });
      if (!signal.aborted && auth.getSnapshot().user?.id === owner) setResult(data);
    } catch {
      if (!signal.aborted) setError(true);
    } finally {
      activeRun.current = null;
      if (!signal.aborted) setPending(false);
    }
  }

  return <div className="chat-saved-form min-w-0 max-w-full">
    <p className="chat-answer-note">{t.scope}</p>
    {!cases && !error && <p role="status">{t.cases}</p>}
    {cases?.length ? <form className="chat-saved-form min-w-0 max-w-full" onSubmit={run}>
      <label htmlFor="hosted-assistant-case">{t.question}</label>
      <select id="hosted-assistant-case" className="w-full min-w-0 max-w-full" value={chosen?.id} disabled={pending}
        onChange={(event) => { setSelection(event.target.value); setResult(null); }}>
        {cases.map((item) => <option key={item.id} value={item.id}
          lang={item.style === "roman-ne" ? "ne-Latn" : item.locale}>{item.question}</option>)}
      </select>
      <div className="chat-saved-actions">
        <button type="submit" className="chat-primary" disabled={pending}>{t.run}</button>
      </div>
    </form> : null}
    {pending && <p role="status">{t.loading}</p>}
    {error && <p className="chat-error" role="alert">{t.error}</p>}
    {result && <div className="grid gap-3" aria-live="polite">
      <div>
        <h3 className="font-semibold">{t.mode[result.mode]}</h3>
        <p lang={chosen?.locale}>{result.answer.passage ?? result.answer.abstention}</p>
        {result.answer.citation_id && <p className="chat-answer-note">
          {t.citation} <code className="wrap-anywhere">{result.answer.citation_id}</code>
        </p>}
        {result.answer.disclaimer && <p className="chat-answer-note" lang={chosen?.locale}>
          {result.answer.disclaimer}
        </p>}
      </div>
      {result.mode === "model_assisted" && <div>
        <h3 className="font-semibold">{t.baseline}</h3>
        <p lang={chosen?.locale}>{result.baseline.passage ?? result.baseline.abstention}</p>
      </div>}
    </div>}
  </div>;
}

"use client";

import { useState, type CSSProperties } from "react";
import { HeritageMotionProvider } from "@/components/design/HeritageMotionProvider";
import { formatDegreeInSign } from "@/lib/kundali/chart-helpers";
import type { Locale } from "@/lib/kundali/types";
import { landingMessages, moon, signName } from "@/lib/landing/content";
import citations from "@/lib/landing/sample-citations.json";
import { MotionPanel } from "./LandingMotion";

export function CalculationPipeline({ locale }: { locale: Locale }) {
  const t = landingMessages[locale];
  const [step, setStep] = useState(0);
  const [title, detail] = t.steps[step];
  return <section id="method" className="pipeline" aria-labelledby="method-title">
    <div className="width">
      <div className="section-lead"><h2 id="method-title">{t.processTitle}</h2><p>{t.processLead}</p></div>
      <div className="pipeline-sequence" role="group" aria-label={t.processTitle}
        style={{ "--progress": step / (t.steps.length - 1) * 100 + "%" } as CSSProperties}>
        {t.steps.map(([label], index) => <button key={label} type="button" aria-pressed={index === step}
          onClick={() => setStep(index)}>
          <span aria-hidden="true">{String(index + 1).padStart(2, "0")}</span><strong>{label}</strong>
        </button>)}
      </div>
      <HeritageMotionProvider>
        <MotionPanel key={step} pattern="timeline" className="pipeline-explanation">
          <h3>{title}</h3><p role="status">{detail}</p>
        </MotionPanel>
      </HeritageMotionProvider>
    </div>
  </section>;
}

function Citation({ locale }: { locale: Locale }) {
  const t = landingMessages[locale];
  const citation = citations[locale];
  return <details className="citation">
    <summary>{t.citation}</summary>
    <MotionPanel pattern="evidenceDisclosure">
      <p className="micro">{t.approval}</p>
      <blockquote lang={citation.language}>{citation.text}</blockquote>
      <dl className="citation-metadata">
        <div><dt>{t.fixtureTitle}</dt><dd><code>{citation.version}</code></dd></div>
        <div><dt>{t.sourceId}</dt><dd><code>{citation.id}</code></dd></div>
      </dl>
    </MotionPanel>
  </details>;
}

export function AssistantDemo({ locale, onMoon }: { locale: Locale; onMoon: () => void }) {
  const t = landingMessages[locale];
  const [question, setQuestion] = useState(0);
  return <section id="assistant" className="assistant-feature" data-heritage-surface="dark" aria-labelledby="assistant-title">
    <div className="width assistant-layout">
      <div className="assistant-copy"><p className="micro">{t.assistant}</p><h2 id="assistant-title">{t.assTitle}</h2><p>{t.assIntro}</p></div>
      <div className="conversation">
        <header>
          <span className="assistant-star" aria-hidden="true">✧</span>
          <div><h3>{t.assistant}</h3><p>{t.assContext}</p></div>
        </header>
        <div className="prompt-choices" role="group" aria-label={t.assistant}>
          {t.prompts.map((prompt, index) => <button key={prompt} type="button"
            aria-pressed={index === question} onClick={() => setQuestion(index)}>{prompt}</button>)}
        </div>
        <HeritageMotionProvider>
          <MotionPanel key={question} pattern="evidenceDisclosure" className="reply">
            <p className="micro" role="status">{t.exampleType[question]}</p>
            {question === 0 ? <>
              <p>{t.moonPlacement.replace("{sign}", signName(moon.sign_index, locale)).replace("{house}", String(moon.house))}{" "}
                <strong>{formatDegreeInSign(moon.degree)}</strong></p>
              <a href="#chart-moon" onClick={onMoon}>{t.lookUp} <code>{moon.id}</code> <span aria-hidden="true">↗</span></a>
            </> : question === 1 ? <><p>{t.citationIntro}</p><Citation locale={locale} /></>
              : <><p>{t.noEvidence}</p><p className="reply-note">{t.abstain}</p></>}
          </MotionPanel>
        </HeritageMotionProvider>
        <p className="assistant-framing">{t.framing}</p>
      </div>
    </div>
  </section>;
}

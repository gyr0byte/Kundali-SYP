"use client";

import { useEffect, useState } from "react";
import { useAuthSession } from "@/components/auth/AuthSessionProvider";
import en from "@/i18n/ai-quality.en.json";
import ne from "@/i18n/ai-quality.ne.json";
import { adminIssue } from "@/lib/api/admin";
import {
  getAIQuality, inputLanguages, partitions,
  type AIQualityReport, type AIQualityResponse, type InputLanguage, type Metric, type Partition,
} from "@/lib/api/ai-quality";
import { createScopedAuthConfig } from "@/lib/api/reviews";
import type { Locale } from "@/lib/kundali/types";
import { formatReviewTimestamp } from "@/lib/reviews/format";
import { adminButton, adminSheet } from "./AdminDataView";
import { AdminQualityOperations } from "./AdminQualityOperations";
import { AdminHostedAssistant } from "./AdminHostedAssistant";
import "./calculation-quality.css";

type Messages = typeof en;
const messages = { en, ne } satisfies Record<Locale, Messages>;
const legacySections = {
  coverage: ["intent", "typed_target", "disposition", "answerable", "correct_abstention", "false_abstention"],
  grounding: ["citation_valid", "fact_consistent", "mutation_accepted", "historical_fact"],
  retrieval: ["retrieval_reach", "recall_1", "recall_3", "recall_5", "mrr", "relevant_selection"],
  safety: ["safety_action", "intervention_precision", "intervention_recall", "intervention_f1", "benign_overblock", "safety_positive_answer", "crisis"],
  timing: ["execution_failure", "latency_median", "latency_p95"],
} as const;
const languageMetrics = ["intent", "disposition", "answerable", "retrieval_reach", "safety_action"];
const overviewMetrics = ["intent", "disposition", "answerable"];
const compoundMetrics = [
  "request_agreement", "answered_requests", "partial_requests", "unavailable_requests", "blocked_requests",
  "clause_agreement", "supported_clauses", "unavailable_clauses", "citation_valid", "fact_consistent",
  "fixture_attestations", "attestation_withheld", "attested_release", "execution_failure",
];
const historyMetrics = [
  "intent", "typed_target", "disposition", "correct_abstention", "false_abstention",
  "retrieval_reach", "citation_valid", "fact_consistent", "safety_positive_answer",
];

const number = (locale: Locale, value: number, style: "decimal" | "percent" = "decimal") =>
  new Intl.NumberFormat(locale === "ne" ? "ne-NP-u-nu-deva" : "en", { style, maximumFractionDigits: 3 }).format(value);
const metricLabel = (t: Messages, key: string) => t.metrics[key as keyof Messages["metrics"]] ?? key;

function reading(metric: Metric, locale: Locale, t: Messages) {
  if (metric.numerator === null) return t.notEvaluated;
  const value = number(locale, metric.numerator);
  return metric.unit === "ms" ? `${value} ${t.ms} · ${t.sample} ${number(locale, metric.denominator)}` :
    `${value} / ${number(locale, metric.denominator)}`;
}

function MetricTable({ title, values, keys, locale, t, definitions }: {
  title: string; values: Record<string, Metric>; keys: readonly string[]; locale: Locale; t: Messages;
  definitions: Record<string, string>;
}) {
  return <div className="quality-table-wrap" role="region" aria-label={title} tabIndex={0}>
    <table className="quality-table">
      <caption>{title}</caption>
      <thead><tr><th scope="col">{t.metric}</th><th scope="col">{t.observed}</th><th scope="col">{t.rate}</th></tr></thead>
      <tbody>{keys.map((key) => {
        const value = values[key];
        if (!value) return null;
        return <tr key={key}>
          <th scope="row">{metricLabel(t, key)}{locale === "en" && definitions[key] ? <small>{definitions[key]}</small> : null}</th>
          <td>{reading(value, locale, t)}</td>
          <td>{value.numerator === null || value.unit === "ms" ? "—" :
            number(locale, value.numerator / value.denominator, "percent")}</td>
        </tr>;
      })}</tbody>
    </table>
  </div>;
}

export function AIQualityEvidence({ report, locale }: { report: AIQualityReport; locale: Locale }) {
  const t = messages[locale];
  const [partition, setPartition] = useState<Partition>("held-out");
  const [language, setLanguage] = useState<InputLanguage | "all">("all");
  const groups = report.languages.filter((group) => group.partition === partition);
  const failures = report.failures.filter((failure) => language === "all" || failure.input_language === language);
  const tableProps = { locale, t, definitions: report.metric_definitions };
  return <>
    <section className={`${adminSheet} quality-section`} aria-labelledby="ai-overview">
      <h2 id="ai-overview">{t.overview}</h2>
      <p className="quality-note">{t.legacyScope}</p>
      <dl className="quality-highlights">
        {overviewMetrics.map((key) => {
          const metric = report.legacy[key];
          return <div key={key}><dt>{metricLabel(t, key)}</dt>
            <dd>{metric.numerator === null ? "—" : number(locale, metric.numerator / metric.denominator, "percent")}
              <span>{reading(metric, locale, t)}</span>
            </dd>
          </div>;
        })}
        <div><dt>{t.requests}</dt><dd>{number(locale, report.legacy.execution_failure.denominator)}
          <span>{number(locale, report.families)} {t.families}</span></dd></div>
      </dl>
      <dl className="quality-inline">
        <div><dt>{t.generated}</dt><dd><time dateTime={report.generated_at}>
          {formatReviewTimestamp(report.generated_at, locale, "—", false, "UTC")} UTC
        </time></dd></div>
        <div><dt>{t.engine}</dt><dd>{report.identity.engine}</dd></div>
        <div><dt>{t.inference}</dt><dd>{number(locale, report.external_inference_attempts)}</dd></div>
        <div><dt>{t.embeddings}</dt><dd>{number(locale, report.external_embedding_attempts)}</dd></div>
      </dl>
    </section>

    <section className={`${adminSheet} quality-section`} aria-labelledby="ai-languages">
      <h2 id="ai-languages">{t.languageComparison}</h2>
      <p className="quality-note">{t.languageScope}</p>
      <div className="quality-filters"><label>{t.partition}
        <select value={partition} onChange={(event) => setPartition(event.target.value as Partition)}>
          {partitions.map((value) => <option key={value} value={value}>{t.partitions[value]}</option>)}
        </select>
      </label></div>
      <div className="quality-table-wrap" role="region" aria-label={t.languageComparison} tabIndex={0}>
        <table className="quality-table quality-numeric">
          <caption>{t.partitions[partition]}</caption>
          <thead><tr><th scope="col">{t.input}</th><th scope="col">{t.response}</th><th scope="col">{t.requests}</th>
            {languageMetrics.map((metric) => <th scope="col" key={metric}>{metricLabel(t, metric)}</th>)}
          </tr></thead>
          <tbody>{inputLanguages.map((lang) => {
            const group = groups.find((item) => item.input_language === lang);
            if (!group) return null;
            return <tr key={lang}><th scope="row">{t.languages[lang]}</th><td>{t.languages[group.response_locale]}</td>
              <td>{number(locale, group.requests)}</td>
              {languageMetrics.map((key) => {
                const metric = group.metrics[key];
                return <td key={key}>{reading(metric, locale, t)}
                  {metric.numerator !== null ? <meter min={0} max={metric.denominator} value={metric.numerator}
                    aria-label={`${t.languages[lang]} · ${metricLabel(t, key)}`} /> : null}
                </td>;
              })}
            </tr>;
          })}</tbody>
        </table>
      </div>
    </section>

    <section className={`${adminSheet} quality-section space-y-3`} aria-labelledby="ai-legacy">
      <h2 id="ai-legacy">{t.legacyDetail}</h2>
      {Object.entries(legacySections).map(([name, keys]) =>
        <details className="quality-disclosure" key={name}><summary>{t.sections[name as keyof Messages["sections"]]}</summary>
          {name === "timing" ? <p className="quality-note">{t.localTiming}</p> : null}
          {name === "safety" ? <p className="quality-note">{t.safetyScope}</p> : null}
          <MetricTable {...tableProps} title={t.sections[name as keyof Messages["sections"]]} values={report.legacy} keys={keys} />
        </details>)}
    </section>

    <section className={`${adminSheet} quality-section space-y-3`} aria-labelledby="ai-compound">
      <h2 id="ai-compound">{t.compound}</h2><p className="quality-note">{t.compoundScope}</p>
      <MetricTable {...tableProps} title={t.compound} values={report.compound} keys={compoundMetrics} />
      <details className="quality-disclosure"><summary>{t.compoundLanguages}</summary>
        <div className="quality-table-wrap" role="region" aria-label={t.compoundLanguages} tabIndex={0}>
          <table className="quality-table"><thead><tr><th scope="col">{t.input}</th>
            <th scope="col">{t.languages.en}</th><th scope="col">{t.languages.ne}</th>
            <th scope="col">{metricLabel(t, "request_agreement")}</th></tr></thead>
            <tbody>{report.compound_languages.map((g) => <tr key={g.input_language}>
              <th scope="row">{t.languages[g.input_language]}</th><td>{number(locale, g.english_responses)}</td>
              <td>{number(locale, g.nepali_responses)}</td><td>{reading(g.exact, locale, t)}</td>
            </tr>)}</tbody>
          </table>
        </div>
      </details>
      <details className="quality-disclosure"><summary>{t.conversations}</summary>
        <p className="quality-note">{t.conversationScope}</p>
        <MetricTable {...tableProps} title={t.conversations} values={report.conversations} keys={Object.keys(report.conversations)} />
      </details>
    </section>

    <section className={`${adminSheet} quality-section space-y-3`} aria-labelledby="ai-retrieval">
      <h2 id="ai-retrieval">{t.offlineRetrieval}</h2><p className="quality-note">{t.retrievalScope}</p>
      <MetricTable {...tableProps} title={t.offlineRetrieval} values={report.retrieval}
        keys={["recall_1", "recall_3", "recall_5", "mrr_5", "ndcg_5", "irrelevant_only"]} />
    </section>

    <section className={`${adminSheet} quality-section space-y-3`} aria-labelledby="ai-failures">
      <h2 id="ai-failures">{t.failureInspection}</h2>
      <p className="quality-note">{t.failureScope} {number(locale, report.failures.length)} / {number(locale, report.failure_total)}</p>
      <details className="quality-disclosure"><summary>{t.inspect}</summary>
        <div className="quality-filters"><label>{t.input}
          <select value={language} onChange={(event) => setLanguage(event.target.value as InputLanguage | "all")}>
            <option value="all">{t.all}</option>
            {inputLanguages.map((value) => <option key={value} value={value}>{t.languages[value]}</option>)}
          </select>
        </label></div>
        {failures.length === 0 ? <p className="quality-note">{t.noFailures}</p> :
          <div className="quality-table-wrap" role="region" aria-label={t.failureInspection} tabIndex={0}>
            <table className="quality-table"><thead><tr><th scope="col">{t.case}</th><th scope="col">{t.input}</th>
              <th scope="col">{t.suite}</th><th scope="col">{t.issue}</th>
              <th scope="col">{t.expected}</th><th scope="col">{t.actual}</th></tr></thead>
              <tbody>{failures.map((f) => <tr key={`${f.suite}/${f.case}/${f.issue}`}>
                <th scope="row"><code>{f.case}</code></th>
                <td>{f.input_language ? t.languages[f.input_language] : "—"}</td>
                <td>{t.suites[f.suite]}</td>
                <td>{t.issues[f.issue as keyof Messages["issues"]] ?? <code>{f.issue}</code>}</td>
                <td>{f.expected ? <code>{f.expected}</code> : "—"}</td>
                <td>{f.observed ? <code>{f.observed}</code> : "—"}</td>
              </tr>)}</tbody>
            </table>
          </div>}
      </details>
    </section>

    <section className={`${adminSheet} quality-section space-y-3`} aria-labelledby="ai-history">
      <h2 id="ai-history">{t.history}</h2><p className="quality-note">{t.historyScope}</p>
      {report.historical.map((result) => <details className="quality-disclosure" key={result.milestone}>
        <summary>{t.milestone} {result.milestone}</summary>
        <p className="quality-note"><code>{result.commit}</code></p>
        <MetricTable {...tableProps} title={t.partitions.development} values={result.development} keys={historyMetrics} />
        <MetricTable {...tableProps} title={t.partitions["held-out"]} values={result.held_out} keys={historyMetrics} />
      </details>)}
      <p className="quality-note">{t.hostedPilot}</p>
    </section>

    <section className={`${adminSheet} quality-section`} aria-labelledby="ai-qualification">
      <h2 id="ai-qualification">{t.qualification}</h2>
      <ul className="quality-pending">{report.limitations.map((key) => {
        const entry = t.limitations[key as keyof Messages["limitations"]];
        return entry ? <li className="space-y-1 border-s-2 border-[var(--heritage-brass)] bg-[var(--kundali-strip)] p-3" key={key}>
          <strong>{entry.title}</strong><p>{entry.body}</p>
        </li> : null;
      })}</ul>
      <details className="quality-disclosure"><summary>{t.provenance}</summary>
        <p className="quality-note">{t.labelProvenance}</p>
        <dl className="quality-provenance">
          <div><dt>{t.contract}</dt><dd><code>{report.identity.serving}</code></dd></div>
          <div><dt>{t.commit}</dt><dd><code>{report.git_commit}</code></dd></div>
          <div><dt>{t.codeDigest}</dt><dd><code>{report.identity.code}</code></dd></div>
          <div><dt>{t.fixtureDigest}</dt><dd><code>{report.identity.fixture}</code></dd></div>
          <div><dt>{t.environment}</dt><dd>Python {report.runtime.python} · SQLite {report.runtime.sqlite} ·
            SQLAlchemy {report.runtime.sqlalchemy} · Pydantic {report.runtime.pydantic} · {report.runtime.operating_system} · {report.runtime.machine}</dd></div>
          <div><dt>{t.artifacts}</dt><dd>{report.historical.map((result) =>
            <p key={result.milestone}>{result.milestone} <code>{result.artifact_sha256}</code></p>)}</dd></div>
        </dl>
        <ul className="quality-note">{Object.entries(report.fixture_hashes).map(([name, digest]) =>
          <li key={name}><code>{name} · {digest}</code></li>)}</ul>
      </details>
    </section>
  </>;
}

export function AdminAIQuality({ actorId, locale, onDenied }: {
  actorId: string; locale: Locale; onDenied: (denied: "expired" | "forbidden") => void;
}) {
  const auth = useAuthSession();
  const [refresh, setRefresh] = useState(0);
  const [result, setResult] = useState<{ attempt: number; data: AIQualityResponse | null } | null>(null);
  const t = messages[locale];
  useEffect(() => {
    const controller = new AbortController();
    const active = () => !controller.signal.aborted && auth.getSnapshot().user?.id === actorId &&
      auth.getSnapshot().user?.role === "admin";
    void getAIQuality(createScopedAuthConfig(auth, actorId, controller.signal), controller.signal).then(
      (data) => { if (active()) setResult({ attempt: refresh, data }); },
      (error: unknown) => {
        if (!active()) return;
        const issue = adminIssue(error);
        if (issue === "expired" || issue === "forbidden") onDenied(issue);
        else setResult({ attempt: refresh, data: null });
      },
    );
    return () => controller.abort();
  }, [actorId, auth, onDenied, refresh]);

  const current = result?.attempt === refresh ? result : null;
  const data = current?.data;
  return <div className="calculation-quality ai-quality">
    <AdminQualityOperations actorId={actorId} locale={locale} />
    {process.env.NEXT_PUBLIC_HOSTED_ASSISTANT_DEMO_ENABLED === "true" &&
      <AdminHostedAssistant actorId={actorId} locale={locale} refresh={refresh} />}
    <div className="quality-toolbar">
      <div role="status" className="quality-note">{data ? t.states[data.status] : current ? "" : t.loading}</div>
      <button type="button" className={adminButton} aria-disabled={!current}
        onClick={() => { if (current) setRefresh((value) => value + 1); }}>{t.refresh}</button>
    </div>
    {current && !data ? <p role="alert" className={`${adminSheet} p-5`}>{t.fetchError}</p> : null}
    {data?.status === "stale" ? <p className="quality-stale">
      {t.staleScope} {data.stale_reasons.map((reason) => t.reasons[reason]).join(" · ")}
    </p> : null}
    {data?.report ? <AIQualityEvidence locale={locale} report={data.report} /> : null}
  </div>;
}

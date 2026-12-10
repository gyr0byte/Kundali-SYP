"use client";

import { useEffect, useMemo, useState } from "react";
import { useAuthSession } from "@/components/auth/AuthSessionProvider";
import { adminButton, adminSheet } from "./AdminDataView";
import { adminIssue } from "@/lib/api/admin";
import { createScopedAuthConfig } from "@/lib/api/reviews";
import {
  evidenceClasses, getCalculationQuality, outcomeStates, qualityModules,
  type Counts, type EvidenceClass, type Outcome, type QualityModule, type QualityReport, type QualityResponse,
} from "@/lib/api/calculation-quality";
import { formatReviewTimestamp, toDevanagariDigits } from "@/lib/reviews/format";
import type { Locale } from "@/lib/kundali/types";
import en from "@/i18n/calculation-quality.en.json";
import ne from "@/i18n/calculation-quality.ne.json";
import "./calculation-quality.css";

const labels = { en, ne } satisfies Record<Locale, typeof en>;
type Messages = typeof en;
type Denied = "expired" | "forbidden";

function countStates(states: readonly Outcome[]): Counts {
  const counts: Counts = { passed: 0, failed: 0, inconclusive: 0, not_comparable: 0,
    missing_reference: 0, not_run: 0, unqualified: 0 };
  for (const state of states) counts[state]++;
  return counts;
}

function formatted(value: number | string | null, locale: Locale): string {
  if (value === null) return "—";
  if (typeof value === "string") return value;
  const display = new Intl.NumberFormat("en", { maximumSignificantDigits: 9 }).format(value);
  return locale === "ne" ? toDevanagariDigits(display) : display;
}

export function AdminCalculationQuality({ actorId, locale, onDenied }: {
  actorId: string; locale: Locale; onDenied: (denied: Denied) => void;
}) {
  const auth = useAuthSession();
  const [refresh, setRefresh] = useState(0);
  const [state, setState] = useState<{ version: number; data: QualityResponse | null } | null>(null);
  const t = labels[locale];
  useEffect(() => {
    const controller = new AbortController();
    const active = () => !controller.signal.aborted && auth.getSnapshot().user?.id === actorId &&
      auth.getSnapshot().user?.role === "admin";
    void getCalculationQuality(createScopedAuthConfig(auth, actorId, controller.signal), controller.signal).then(
      (data) => { if (active()) setState({ version: refresh, data }); },
      (error: unknown) => {
        if (!active()) return;
        const issue = adminIssue(error);
        if (issue === "expired" || issue === "forbidden") onDenied(issue);
        else setState({ version: refresh, data: null });
      },
    );
    return () => controller.abort();
  }, [actorId, auth, onDenied, refresh]);

  const current = state?.version === refresh ? state : null;
  const data = current?.data;
  return <div className="calculation-quality">
    <div className="quality-toolbar">
      <p className="quality-note">{t.scope}</p>
      <button type="button" className={adminButton} disabled={!current} onClick={() => setRefresh((value) => value + 1)}>{t.refresh}</button>
    </div>
    {!current ? <p role="status" className={`${adminSheet} p-5`}>{t.loading}</p> :
      !data ? <p role="alert" className={`${adminSheet} p-5`}>{t.fetchError}</p> :
      data.report === null ? <section className={`${adminSheet} quality-section`} aria-labelledby="quality-state">
        <h2 id="quality-state">{t.conditions[data.status]}</h2>
        <p role="status" className="quality-note">{t.empty[data.status]}</p>
      </section> : <>
        {data.status === "stale" && <div role="status" className="quality-stale">
          <strong>{t.conditions.stale}</strong>
          <p>{t.stale}</p>
          <p>{data.stale_reasons.map((reason) => t.freshness[reason]).join(" · ")}</p>
        </div>}
        <QualityEvidence key={data.report.evidence_sha256} report={data.report} locale={locale} t={t} fresh={data.status === "current"} />
      </>}
  </div>;
}

export function QualityEvidence({ report, locale, t, fresh }: { report: QualityReport; locale: Locale; t: Messages; fresh: boolean }) {
  const { cases, references, observations, summaries, environment } = report.evidence;
  const [module, setModule] = useState<QualityModule>("ephemeris");
  const [classFilter, setClassFilter] = useState<EvidenceClass | "all">("all");
  const [caseId, setCaseId] = useState("");
  const n = (value: number | string | null) => formatted(value, locale);
  const overview = useMemo(() => countStates(observations.map((row) => row.status)), [observations]);
  const moduleCounts = useMemo(() => new Map(qualityModules.map((item) =>
    [item, countStates(observations.filter((row) => row.module === item).map((row) => row.status))])), [observations]);
  const selectedRows = observations.filter((row) => row.module === module && (classFilter === "all" || row.evidence === classFilter));
  const caseIds = new Set(selectedRows.map((row) => row.case_id));
  const eligibleCases = cases.filter((item) => caseIds.has(item.id));
  const selectedCase = eligibleCases.find((item) => item.id === caseId) ?? eligibleCases[0];
  const caseRows = selectedRows.filter((row) => row.case_id === selectedCase?.id);
  const numerical = summaries.filter((row) => row.module === module && row.tolerance !== null &&
    (classFilter === "all" || row.evidence === classFilter));
  const referenceById = new Map(references.map((item) => [item.id, item]));
  const classification = Object.fromEntries(Object.entries(t.metrics)) as Record<string, string>;

  function metricLabel(metric: string): string {
    if (classification[metric]) return classification[metric];
    const body = metric.split("_")[0];
    const planet = (t.planets as Record<string, string>)[body];
    const measure = (t.measures as Record<string, string>)[metric.slice(body.length + 1)];
    return planet && measure ? `${planet} · ${measure}` : metric.replaceAll("_", " ");
  }

  return <>
    <section className={`${adminSheet} quality-section`} aria-labelledby="quality-overview">
      <div className="quality-section-head">
        <h2 id="quality-overview">{t.overview}</h2>
        {fresh && <span className="quality-status" data-status="passed">{t.conditions.current}</span>}
      </div>
      <dl className="quality-highlights">
        <div><dt>{t.fixtures}</dt><dd>{n(cases.length)}<span>{t.chartCount.replace("{count}", n(cases.filter((item) => item.input).length))}</span></dd></div>
        <div><dt>{t.comparable}</dt><dd>{n(overview.passed + overview.failed)}<span>{t.passCount.replace("{count}", n(overview.passed))}</span></dd></div>
        <div><dt>{t.outcomes.failed}</dt><dd>{n(overview.failed)}<span>{t.inconclusiveCount.replace("{count}", n(overview.inconclusive))}</span></dd></div>
        <div><dt>{t.references}</dt><dd>{n(references.length)}<span>{t.independentCount.replace("{count}", n(observations.filter((row) => row.evidence === "independent" && (row.status === "passed" || row.status === "failed")).length))}</span></dd></div>
      </dl>
      <dl className="quality-inline">
        <div><dt>{t.engine}</dt><dd>{environment.engine}</dd></div>
        <div><dt>{t.generated}</dt><dd><time dateTime={report.generated_at}>{formatReviewTimestamp(report.generated_at, locale, "—", false, "UTC")} UTC</time></dd></div>
      </dl>
      <div className="quality-table-wrap" tabIndex={0} role="region" aria-label={t.evidenceCoverage}>
        <table className="quality-table">
          <caption>{t.evidenceCoverage}</caption>
          <thead><tr><th scope="col">{t.evidenceClass}</th><th scope="col">{t.comparable}</th><th scope="col">{t.passRate}</th><th scope="col">{t.excluded}</th></tr></thead>
          <tbody>{evidenceClasses.map((kind) => {
            const rows = observations.filter((row) => row.evidence === kind);
            const counts = countStates(rows.map((row) => row.status));
            const comparable = counts.passed + counts.failed;
            return <tr key={kind}><th scope="row">{t.classes[kind]}</th><td>{n(comparable)}</td>
              <td>{comparable ? `${n(counts.passed)}/${n(comparable)} · ${n(Math.round(1000 * counts.passed / comparable) / 10)}%` : "—"}</td>
              <td>{n(rows.length - comparable)}</td></tr>;
          })}</tbody>
        </table>
      </div>
    </section>

    <section className={`${adminSheet} quality-section`} aria-labelledby="quality-modules">
      <h2 id="quality-modules">{t.modulesHeading}</h2>
      <ul className="quality-module-grid">
        {qualityModules.slice(0, 8).map((item) => {
          const counts = moduleCounts.get(item)!;
          return <li key={item}><button type="button" aria-pressed={module === item} onClick={() => {
            setModule(item); setClassFilter("all"); setCaseId("");
          }}>
            <strong>{t.modules[item]}</strong>
            <span>{t.passCount.replace("{count}", n(counts.passed))} · {t.failureCount.replace("{count}", n(counts.failed))}</span>
          </button></li>;
        })}
      </ul>
      <div className="quality-pending">
        {(["milan", "panchang"] as const).map((item) => {
          const row = observations.find((entry) => entry.module === item);
          return row && <div key={item}>
            <h3>{t.modules[item]}</h3>
            <span className="quality-status" data-status={row.status}>{t.outcomes[row.status]}</span>
            <p>{t.details[row.detail]}</p>
          </div>;
        })}
      </div>
    </section>

    <section className={`${adminSheet} quality-section`} aria-labelledby="quality-inspection">
      <h2 id="quality-inspection">{t.modules[module]}</h2>
      <div className="quality-filters">
        <label>{t.evidenceClass}<select value={classFilter} onChange={(event) => { setClassFilter(event.target.value as EvidenceClass | "all"); setCaseId(""); }}>
          <option value="all">{t.all}</option>{evidenceClasses.map((item) => <option value={item} key={item}>{t.classes[item]}</option>)}
        </select></label>
        <label>{t.referenceCase}<select value={selectedCase?.id ?? ""} disabled={!eligibleCases.length} onChange={(event) => setCaseId(event.target.value)}>
          {!eligibleCases.length && <option value="">{t.noCases}</option>}
          {eligibleCases.map((item) => <option key={item.id} value={item.id}>{item.id}</option>)}
        </select></label>
      </div>
      {selectedRows.length === 0 ? <p role="status" className="quality-note">{t.noCases}</p> : <>
        <ul className="quality-outcomes" aria-label={t.outcomeCounts}>
          {outcomeStates.map((status) => [status, selectedRows.filter((point) => point.status === status).length] as const)
            .filter(([, count]) => count > 0).map(([status, count]) => <li key={status} className="quality-status" data-status={status}>{t.outcomes[status]} · {n(count)}</li>)}
        </ul>
        {numerical.length > 0 && <details className="quality-disclosure" open>
          <summary>{t.numeric}</summary>
          <p className="quality-note">{t.meterHelp}</p>
          <div className="quality-table-wrap" tabIndex={0} role="region" aria-label={t.numeric}>
            <table className="quality-table quality-numeric">
              <caption className="sr-only">{t.numeric}</caption>
              <thead><tr><th scope="col">{t.metric}</th><th scope="col">{t.comparable}</th><th scope="col">{t.mean}</th><th scope="col">{t.median}</th><th scope="col">{t.maximum}</th><th scope="col">{t.tolerance}</th><th scope="col">{t.exceeded}</th></tr></thead>
              <tbody>{numerical.map((row) => <tr key={`${row.metric}-${row.evidence}-${row.tolerance}`}>
                <th scope="row">{metricLabel(row.metric)}<small>{t.classes[row.evidence]} · {t.units[row.unit]}</small></th>
                <td>{n(row.comparable)}</td><td>{n(row.mean_error)}</td><td>{n(row.median_error)}</td>
                <td>{n(row.max_error)}{row.tolerance !== null && row.tolerance > 0 && row.max_error !== null &&
                  <meter aria-label={`${metricLabel(row.metric)} · ${t.maximum}`} min={0} max={Math.max(row.max_error, row.tolerance)} value={row.max_error} />}</td>
                <td>{n(row.tolerance)}</td><td>{n(row.exceeded)}</td>
              </tr>)}</tbody>
            </table>
          </div>
        </details>}
        {selectedCase && <section className="quality-case" aria-labelledby="quality-case-heading">
          <h3 id="quality-case-heading">{t.referenceCase}</h3>
          <p className="quality-case-id"><code>{selectedCase.id}</code><span>{t.classifications[selectedCase.classification]}</span></p>
          {selectedCase.input && <p className="quality-note">{selectedCase.input.date} · {selectedCase.input.time} · {selectedCase.input.timezone} · {n(selectedCase.input.latitude)}°, {n(selectedCase.input.longitude)}°</p>}
          <div className="quality-table-wrap" tabIndex={0} role="region" aria-label={t.caseMeasurements}>
            <table className="quality-table">
              <caption className="sr-only">{t.caseMeasurements}</caption>
              <thead><tr><th scope="col">{t.metric}</th><th scope="col">{t.expected}</th><th scope="col">{t.actual}</th><th scope="col">{t.error}</th><th scope="col">{t.tolerance}</th><th scope="col">{t.outcome}</th></tr></thead>
              <tbody>{caseRows.map((row) => <tr key={`${row.metric}-${row.reference}`}>
                <th scope="row">{metricLabel(row.metric)}<small>{row.convention}</small>
                  <small>{referenceById.get(row.reference)?.title} · {t.units[row.unit]}{row.source ? ` · ${t.sources[row.source]}` : ""}</small></th>
                <td>{n(row.expected)}</td><td>{n(row.actual)}</td><td>{n(row.error)}</td><td>{n(row.tolerance)}</td>
                <td><span className="quality-status" data-status={row.status}>{t.outcomes[row.status]}</span><small>{t.details[row.detail]}</small></td>
              </tr>)}</tbody>
            </table>
          </div>
          <small className="quality-note">{t.fixtureDigest} <code>{selectedCase.digest}</code></small>
        </section>}
      </>}
    </section>

    <details className={`${adminSheet} quality-section quality-disclosure`}>
      <summary>{t.provenance}</summary>
      <dl className="quality-provenance">
        <div><dt>{t.native}</dt><dd>{environment.native}</dd></div><div><dt>{t.binding}</dt><dd>{environment.binding}</dd></div>
        <div><dt>{t.timezone}</dt><dd>{environment.tzdata}</dd></div><div><dt>{t.calendar}</dt><dd>{environment.calendar}</dd></div>
        <div><dt>{t.flags}</dt><dd>{environment.requested_flags}</dd></div>
        <div><dt>{t.schema}</dt><dd>{n(report.schema_version)} · {t.fixtureVersion} {n(report.evidence.fixture_version)}</dd></div>
        <div><dt>{t.commit}</dt><dd><code>{report.git_commit ?? "—"}</code></dd></div>
        {([[t.fixtureDigest, environment.fixture_sha256], [t.resultDigest, report.evidence_sha256], [t.codeDigest, environment.code_sha256],
          [t.nativeDigest, environment.native_sha256], [t.calendarDigest, environment.calendar_sha256]]).map(([title, hash]) =>
          <div key={title}><dt>{title}</dt><dd><code>{hash}</code></dd></div>)}
      </dl>
      <h3>{t.ephemerisFiles}</h3>
      <ul className="quality-source-list">{environment.ephemeris_files.length ? environment.ephemeris_files.map((file) =>
        <li key={file.name}><strong>{file.name}</strong><code>{file.sha256}</code></li>) : <li>{t.noEphemerisFiles}</li>}</ul>
      <h3>{t.references}</h3>
      <ul className="quality-source-list">{references.map((ref) => <li key={ref.id}>
        <strong>{ref.url ? <a href={ref.url} rel="noreferrer">{ref.title}</a> : ref.title}</strong>
        <p>{t.classes[ref.category]} · {ref.version}{ref.retrieved_on ? ` · ${ref.retrieved_on}` : ""}</p>
        <p lang="en">{ref.method} {ref.limitations}</p>
        {ref.artifact_sha256 && <code>{ref.artifact_sha256}</code>}
      </li>)}</ul>
    </details>
  </>;
}

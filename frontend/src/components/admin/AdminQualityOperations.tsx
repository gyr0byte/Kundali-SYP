"use client";

import { useEffect, useState } from "react";
import { useAuthSession } from "@/components/auth/AuthSessionProvider";
import { apiRequest } from "@/lib/api/client";
import { createScopedAuthConfig } from "@/lib/api/reviews";
import type { Locale } from "@/lib/kundali/types";
import { adminButton, adminSheet } from "./AdminDataView";

const enabled = process.env.NEXT_PUBLIC_QUALITY_TELEMETRY_ENABLED === "true";
const endpoint = "/admin/quality-operations";
const copy = {
  en: {
    title: "Operational quality", signalTitle: "Automated moderation signals", trend: "Daily trend (UTC)",
    synthetic: "Synthetic demonstration data", empty: "No observations in this period.", missing: "Not evaluated",
    loading: "Loading quality observations…", error: "Quality observations could not be loaded.",
    prescope: "This panel shows serving observations and retained review decisions. The offline benchmark appears below.",
    limits: "Language is the selected response language. Structural citation checks measure binding. Review findings describe only the reviewed sample.",
    recent: "7 days", month: "30 days", date: "UTC day", metric: "Measure", sample: "Observed / eligible",
    unrecorded: "User reports · language not recorded", scope: "Automated signals are aggregate observations. They contain no private evidence and establish no harmful-content finding.",
    safety: "Input safety intervention", validator_signal: "Request with a validator rejection",
    dismiss: "Dismiss signals", escalate: "Escalate for investigation", pending: "Pending", refreshed: "Signal disposition recorded.",
    stale: "Could not record the disposition. The queue was refreshed.", dismissed: "Dismissed", escalated: "Escalated",
    measures: {
      requests: "Completed Assistant requests", supported: "Fully supported responses", partial: "Partially supported responses",
      unavailable: "Unavailable responses, including fallbacks", citations_valid: "Structurally valid / emitted citations checked",
      validator_rejections: "Validator rejections / validator calls", safety: "Input safety interventions / completed requests",
      latency_ms: "Mean server response time (ms) / requests", p50: "Server time p50 upper bound (ms) / samples",
      p95: "Server time p95 upper bound (ms) / samples", sampling_eligible: "Eligible responses / completed requests",
      sampling_invited: "Invitations issued / eligible responses", sampling_submitted: "Consented submissions / invitations issued",
      primary_reviews: "Retained primary decisions", verified: "Verified / primary decisions", corrections: "Corrections / primary decisions",
      rejected: "Rejected / primary decisions", reviewer_unsupported: "Unsupported-claim findings / primary decisions",
      paired: "Independent pairs", agreements: "Exact category agreements / pairs", disagreements: "Disagreements / pairs",
      unresolved: "Unresolved disagreements / disagreements", resolution_first: "Resolutions retaining first assessment",
      resolution_second: "Resolutions retaining second assessment", resolution_inconclusive: "Inconclusive resolutions",
      reports_submitted: "User reports submitted", reports_confirmed: "User reports confirmed", reports_dismissed: "User reports dismissed",
      reports_resolved: "User reports resolved", reports_withdrawn: "User reports withdrawn",
      report_unsupported: "Unsupported-claim reports / confirmed reports",
    },
  },
  ne: {
    title: "सञ्चालनको गुणस्तर", signalTitle: "स्वचालित मोडरेसन सङ्केत", trend: "दैनिक प्रवृत्ति (UTC)",
    synthetic: "कृत्रिम प्रदर्शन तथ्याङ्क", empty: "यस अवधिमा कुनै अवलोकन छैन।", missing: "मूल्याङ्कन भएको छैन",
    loading: "गुणस्तरका अवलोकन लोड हुँदैछन्…", error: "गुणस्तरका अवलोकन लोड हुन सकेनन्।",
    prescope: "यहाँ सेवाका अवलोकन र सुरक्षित समीक्षा निर्णय देखिन्छन्। अफलाइन मापदण्ड परीक्षण तल छ।",
    limits: "भाषा उत्तरका लागि छानिएको भाषा हो। उद्धरणको संरचनात्मक जाँचले प्रमाणसँगको सम्बन्ध हेर्छ। समीक्षा निष्कर्ष समीक्षा गरिएको नमुनामा मात्र लागू हुन्छ।",
    recent: "७ दिन", month: "३० दिन", date: "UTC दिन", metric: "मापन", sample: "अवलोकित / योग्य",
    unrecorded: "प्रयोगकर्ताका उजुरी · भाषा अभिलेख गरिएको छैन", scope: "स्वचालित सङ्केत समष्टिगत अवलोकन हुन्। यसमा निजी प्रमाण हुँदैन र यसबाट हानिकारक सामग्री पुष्टि हुँदैन।",
    safety: "इनपुटमा सुरक्षा हस्तक्षेप", validator_signal: "प्रमाणीकरणले अस्वीकार गरेको अनुरोध",
    dismiss: "सङ्केत खारेज गर्नुहोस्", escalate: "थप जाँचमा पठाउनुहोस्", pending: "बाँकी", refreshed: "सङ्केतको निर्णय अभिलेख भयो।",
    stale: "निर्णय अभिलेख भएन। सूची फेरि लोड भयो।", dismissed: "खारेज", escalated: "थप जाँचमा पठाइयो",
    measures: {
      requests: "पूरा भएका सहायक अनुरोध", supported: "पूर्ण आधार भएका उत्तर", partial: "आंशिक आधार भएका उत्तर",
      unavailable: "वैकल्पिक सन्देशसहित अनुपलब्ध उत्तर", citations_valid: "संरचनात्मक रूपमा वैध / जाँचिएका उद्धरण",
      validator_rejections: "अस्वीकृति / प्रमाणीकरण प्रयास", safety: "सुरक्षा हस्तक्षेप भएका / पूरा अनुरोध",
      latency_ms: "औसत सर्भर उत्तर समय (मिलिसेकेन्ड) / अनुरोध", p50: "सर्भर समय p50 माथिल्लो सीमा (मिलिसेकेन्ड) / नमुना",
      p95: "सर्भर समय p95 माथिल्लो सीमा (मिलिसेकेन्ड) / नमुना", sampling_eligible: "योग्य उत्तर / पूरा अनुरोध",
      sampling_invited: "दिइएका निमन्त्रणा / योग्य उत्तर", sampling_submitted: "सहमतिसहितका निवेदन / निमन्त्रणा",
      primary_reviews: "सुरक्षित प्रारम्भिक निर्णय", verified: "प्रमाणित / प्रारम्भिक निर्णय", corrections: "सुधार / प्रारम्भिक निर्णय",
      rejected: "अस्वीकृत / प्रारम्भिक निर्णय", reviewer_unsupported: "आधारहीन दाबीका निष्कर्ष / प्रारम्भिक निर्णय",
      paired: "स्वतन्त्र समीक्षा जोडी", agreements: "एउटै निर्णय वर्ग / जोडी", disagreements: "असहमति / जोडी",
      unresolved: "समाधान बाँकी / असहमति", resolution_first: "पहिलो मूल्याङ्कन कायम भएका समाधान",
      resolution_second: "दोस्रो मूल्याङ्कन कायम भएका समाधान", resolution_inconclusive: "अनिर्णीत समाधान",
      reports_submitted: "दर्ता भएका प्रयोगकर्ता उजुरी", reports_confirmed: "पुष्टि भएका प्रयोगकर्ता उजुरी", reports_dismissed: "खारेज भएका उजुरी",
      reports_resolved: "समाधान भएका उजुरी", reports_withdrawn: "फिर्ता लिइएका उजुरी",
      report_unsupported: "आधारहीन दाबीका उजुरी / पुष्टि भएका उजुरी",
    },
  },
};

type Count = Record<string, number>;
type Metric = keyof typeof copy.en.measures;
type Daily = { day: string; language: Locale | "unknown"; counts: Count };
type History = { synthetic: boolean; start: string; end: string; days: Daily[] };
type Signal = { day: string; language: Locale; metric: "safety" | "validator_signal"; value: number;
  triaged: number; disposition: "dismissed" | "escalated" | null };
const rates: Partial<Record<Metric, string>> = {
  supported: "requests", partial: "requests", unavailable: "requests", citations_valid: "citations_checked",
  validator_rejections: "validator_checks", safety: "requests", latency_ms: "requests", sampling_eligible: "requests",
  sampling_invited: "sampling_eligible", sampling_submitted: "sampling_invited", verified: "primary_reviews",
  corrections: "primary_reviews", rejected: "primary_reviews", reviewer_unsupported: "primary_reviews",
  agreements: "paired", disagreements: "paired", unresolved: "disagreements", report_unsupported: "reports_confirmed",
};
const keys = Object.keys(copy.en.measures) as Metric[];
const trends = ["requests", "supported", "partial", "unavailable", "citations_valid", "validator_rejections", "p95",
  "verified", "reviewer_unsupported", "agreements", "resolution_inconclusive", "reports_confirmed"] as const;
const latencyBounds = [25, 50, 100, 200, 400, 800, 1600, 3200, 6400, 12800, 30000, 120000];
const languageName = (locale: Locale) => locale === "en" ? "English" : "नेपाली";
const num = (locale: Locale, value: number) => new Intl.NumberFormat(locale, { maximumFractionDigits: 1 }).format(value);

function reading(locale: Locale, counts: Count, metric: Metric) {
  if (metric === "p50" || metric === "p95") {
    const samples = latencyBounds.reduce((sum, bound) => sum + (counts[`latency_le_${bound}`] ?? 0), 0);
    if (!samples) return copy[locale].missing;
    const rank = Math.ceil(samples * (metric === "p50" ? 0.50 : 0.95));
    let cumulative = 0;
    const bound = latencyBounds.find((limit) => (cumulative += counts[`latency_le_${limit}`] ?? 0) >= rank);
    return bound === undefined ? copy[locale].missing : `≤ ${num(locale, bound)} / ${num(locale, samples)}`;
  }
  const denominator = rates[metric];
  if (denominator && !counts[denominator]) return copy[locale].missing;
  if (!denominator && !(metric in counts)) {
    return metric.startsWith("report") && Object.keys(counts).length ? num(locale, 0) : copy[locale].missing;
  }
  const value = counts[metric] ?? 0;
  if (!denominator) return num(locale, value);
  const shown = metric === "latency_ms" ? value / counts[denominator] : value;
  return `${num(locale, shown)} / ${num(locale, counts[denominator])}`;
}

function useObservation<T>(actorId: string, path: string, revision = 0) {
  const auth = useAuthSession();
  const [result, setResult] = useState<{ path: string; data?: T; failed?: boolean }>();
  useEffect(() => {
    if (!enabled) return;
    const ctrl = new AbortController();
    const active = () => !ctrl.signal.aborted && auth.getSnapshot().user?.id === actorId;
    const config = createScopedAuthConfig(auth, actorId, ctrl.signal);
    void apiRequest<T>(path, { config, signal: ctrl.signal }).then(
      (data) => { if (active()) setResult({ path, data }); },
      () => { if (active()) setResult({ path, failed: true }); },
    );
    return () => ctrl.abort();
  }, [actorId, auth, path, revision]);
  return result?.path === path ? result : undefined;
}

export function AdminQualityOperations({ actorId, locale }: { actorId: string; locale: Locale }) {
  const t = copy[locale];
  const [window, setWindow] = useState<7 | 30>(7);
  const [trend, setTrend] = useState<Metric>("requests");
  const result = useObservation<History>(actorId, `${endpoint}?days=${window}`);
  if (!enabled) return null;
  const report = result?.data;
  const summary = (language: Daily["language"]) => {
    const counts: Count = {};
    for (const day of report?.days ?? []) {
      if (day.language === language) for (const [key, value] of Object.entries(day.counts)) {
        counts[key] = (counts[key] ?? 0) + value;
      }
    }
    return counts;
  };
  const en = summary("en"), ne = summary("ne"), unknown = summary("unknown");
  const reportTrend = trend.startsWith("report");
  const dates = new Map<string, Partial<Record<Daily["language"], Count>>>();
  if (report) {
    const end = Date.parse(report.end);
    for (let stamp = Date.parse(report.start); stamp <= end; stamp += 86_400_000) {
      dates.set(new Date(stamp).toISOString().slice(0, 10), {});
    }
    for (const row of report.days) {
      const day = dates.get(row.day);
      if (day) day[row.language] = row.counts;
    }
  }
  return <section className="quality-section space-y-3" aria-label={t.title}>
    <h2>{t.title}</h2><p>{t.prescope}</p>
    {report?.synthetic ? <p className="quality-note">{t.synthetic}</p> : null}
    <div className="flex flex-wrap gap-2">
      {([7, 30] as const).map((days) => <button type="button" key={days} className={adminButton}
        aria-pressed={window === days} onClick={() => setWindow(days)}>{days === 7 ? t.recent : t.month}</button>)}
    </div>
    {!result ? <p role="status">{t.loading}</p> : result.failed ? <p role="alert">{t.error}</p> : null}
    {report?.days.length === 0 ? <p role="status">{t.empty}</p> : null}
    {report && report.days.length > 0 ? <>
      <p className="quality-note">{t.limits}</p>
      <div className="quality-table-wrap" role="region" aria-label={t.title} tabIndex={0}>
        <table className="quality-table"><thead><tr><th scope="col">{t.metric}</th><th scope="col">English</th><th scope="col">नेपाली</th></tr></thead>
          <tbody>{keys.filter((key) => !key.startsWith("report")).map((key) => <tr key={key}>
            <th scope="row">{t.measures[key]}</th><td>{reading(locale, en, key)}</td><td>{reading(locale, ne, key)}</td>
          </tr>)}</tbody>
        </table>
      </div>
      <div className="quality-table-wrap" role="region" aria-label={t.trend} tabIndex={0}>
        <label className="block"><span>{t.trend} </span><select value={trend} onChange={(event) => setTrend(event.target.value as Metric)}>
          {trends.map((metric) => <option key={metric} value={metric}>{t.measures[metric]}</option>)}
        </select></label>
        <table className="quality-table"><thead><tr><th scope="col">{t.date}</th>{reportTrend ?
          <th scope="col">{t.unrecorded}</th> : <><th scope="col">English</th><th scope="col">नेपाली</th></>}</tr></thead>
          <tbody>{[...dates].reverse().map(([date, values]) => <tr key={date}>
            <th scope="row">{date}</th>{reportTrend ? <td>{reading(locale, values.unknown ?? {}, trend)}</td> :
              <><td>{reading(locale, values.en ?? {}, trend)}</td><td>{reading(locale, values.ne ?? {}, trend)}</td></>}
          </tr>)}</tbody>
        </table>
      </div>
      <div className="quality-table-wrap" role="region" aria-label={t.unrecorded} tabIndex={0}>
        <table className="quality-table"><caption>{t.unrecorded}</caption><thead><tr><th scope="col">{t.metric}</th><th scope="col">{t.sample}</th></tr></thead>
          <tbody>{keys.filter((key) => key.startsWith("report")).map((key) => <tr key={key}>
            <th scope="row">{t.measures[key]}</th><td>{reading(locale, unknown, key)}</td>
          </tr>)}</tbody>
        </table>
      </div>
    </> : null}
  </section>;
}

export function AutomatedSignals({ actorId, locale }: { actorId: string; locale: Locale }) {
  const t = copy[locale];
  const auth = useAuthSession();
  const [revision, refresh] = useState(0);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<"refreshed" | "stale" | null>(null);
  const result = useObservation<{ synthetic: boolean; items: Signal[] }>(actorId, `${endpoint}/signals`, revision);
  if (!enabled) return null;

  async function decide(row: Signal, disposition: "dismissed" | "escalated") {
    const ctrl = new AbortController();
    setBusy(true);
    try {
      await apiRequest(`${endpoint}/signals`, { method: "POST", signal: ctrl.signal,
        config: createScopedAuthConfig(auth, actorId, ctrl.signal),
        body: { day: row.day, language: row.language, metric: row.metric, expected_count: row.value, disposition },
      });
      if (auth.getSnapshot().user?.id === actorId) setNotice("refreshed");
    } catch { if (auth.getSnapshot().user?.id === actorId) setNotice("stale"); }
    finally { setBusy(false); refresh((value) => value + 1); }
  }

  return <section className={`${adminSheet} space-y-3 p-4`} aria-label={t.signalTitle}>
    <h2 className="font-semibold">{t.signalTitle}</h2><p>{t.scope}</p>
    {result?.data?.synthetic ? <p>{t.synthetic}</p> : null}
    {notice ? <p role={notice === "stale" ? "alert" : "status"}>{t[notice]}</p> : null}
    {!result ? <p role="status">{t.loading}</p> : result.failed ? <p role="alert">{t.error}</p> : null}
    {result?.data?.items.length === 0 ? <p role="status">{t.empty}</p> : null}
    {result?.data?.items.map((row) => <div key={`${row.day}-${row.language}-${row.metric}`} className="flex flex-wrap items-center gap-2 border-t border-[var(--kundali-border)] py-2">
      <p>{row.day} · {languageName(row.language)} · {t[row.metric]} · {t.pending} {num(locale, row.value - row.triaged)} / {num(locale, row.value)}
        {row.disposition ? ` · ${t[row.disposition]}` : ""}</p>
      {row.triaged < row.value ? <>
        <button type="button" className={adminButton} disabled={busy} onClick={() => void decide(row, "dismissed")}>{t.dismiss}</button>
        <button type="button" className={adminButton} disabled={busy} onClick={() => void decide(row, "escalated")}>{t.escalate}</button>
      </> : null}
    </div>)}
  </section>;
}

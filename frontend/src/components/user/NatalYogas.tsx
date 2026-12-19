"use client";

import React, { useEffect, useState } from "react";
import { apiRequest, type ApiClientConfig } from "@/lib/api/client";
import { PLANET_LABELS, ZODIAC_SIGNS } from "@/lib/kundali/constants";
import type { ChartCalculationResponse, Locale } from "@/lib/kundali/types";
import en from "@/i18n/natal-yogas.en.json";
import ne from "@/i18n/natal-yogas.ne.json";

type Result = {
  rule: { id: "gajakesari" | "budhaditya"; source: string; methodology: string };
  status: "detected" | "not_detected" | "ambiguous" | "unavailable";
  evidence: { planet: string; fact_id: string; candidate_signs: number[] }[];
  reason: "approximate_time" | "unknown_time" | "sign_boundary" | "missing_placement" | "invalid_placement" | null;
};

type Report = {
  snapshot_id: string;
  chart_id: string;
  time_certainty: ChartCalculationResponse["time_certainty"];
  results: Result[];
};

type Props = {
  snapshotId: string;
  source: ChartCalculationResponse;
  locale: Locale;
  config: ApiClientConfig;
};

function Findings({ snapshotId, source, locale, config }: Props) {
  const t = locale === "ne" ? ne : en;
  const [state, setState] = useState<{ config: ApiClientConfig; report: Report | null }>();
  const certainty = source.time_certainty;
  const chartId = source.time_certainty === "unknown" ? source.moon.chart_id : source.chart.chart_id;
  useEffect(() => {
    const request = new AbortController();
    void apiRequest<Report>(`/charts/${encodeURIComponent(snapshotId)}/yogas`, {
      config, signal: request.signal,
    }).then(report => {
      if (report.snapshot_id !== snapshotId || report.chart_id !== chartId ||
          report.time_certainty !== certainty || report.results.length !== 2 ||
          report.results.some((r, i) => r.rule.methodology !== "natal-d1-v1" ||
            r.rule.id !== (i === 0 ? "gajakesari" : "budhaditya") ||
            !Array.isArray(r.evidence))) throw new Error("Unexpected natal Yoga report");
      if (!request.signal.aborted) setState({ config, report });
    }).catch(() => {
      if (!request.signal.aborted) setState({ config, report: null });
    });
    return () => request.abort();
  }, [snapshotId, chartId, certainty, config]);

  if (state?.config !== config) return <p role="status">{t.loading}</p>;
  if (!state.report) return <p role="alert">{t.error}</p>;
  return <>
    <p>{t.scope}</p>
    {certainty !== "exact" && <p className="mt-2 font-semibold">{t[certainty]}</p>}
    {state.report.results.map(({ rule, status, evidence, reason }) => (
      <section key={rule.id} className="mt-4 border-t border-[var(--kundali-border)] pt-4">
        <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 font-semibold">
          <h3 className="text-base">{t[rule.id].name}</h3>
          <span className="text-[var(--kundali-crimson)]">{t[status]}</span>
        </div>
        <p className="mt-1">{t[rule.id].condition}</p>
        {reason && reason !== "approximate_time" && reason !== "unknown_time" && <p>{t[reason]}</p>}
        {evidence.length > 0 && <ul className="my-2">
          {evidence.map(fact => <li key={fact.fact_id}>
            {PLANET_LABELS[fact.planet][locale]} · {fact.candidate_signs.map(i => ZODIAC_SIGNS[i][locale]).join(t.or)}
            {" "}<code className="text-xs">{fact.fact_id}</code>
          </li>)}
        </ul>}
        <p className="mt-2 text-[var(--kundali-ink)]">{t.source} · <cite lang="en">{rule.source}</cite></p>
      </section>
    ))}
    <p className="mt-4">{t.method} · <code>{state.report.results[0].rule.methodology}</code></p>
  </>;
}

export function NatalYogas(props: Props) {
  const [open, setOpen] = useState(false);
  return <details className="rounded border border-[var(--kundali-border)] bg-white px-4"
    onToggle={event => setOpen(event.currentTarget.open)}>
    <summary className="cursor-pointer py-3 font-semibold">{props.locale === "ne" ? ne.title : en.title}</summary>
    {open && <div className="pb-4 text-sm leading-relaxed [overflow-wrap:anywhere]"><Findings {...props} /></div>}
  </details>;
}

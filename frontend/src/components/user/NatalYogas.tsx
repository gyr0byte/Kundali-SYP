"use client";

import React, { useEffect, useState } from "react";
import { AskAssistant } from "./ContextAssistant";
import { readYogas, type Report } from "@/lib/api/yogas";
import type { ApiClientConfig } from "@/lib/api/client";
import { formationCopy } from "@/lib/formation-copy";
import type { Supplement } from "@/lib/api/milan";
import type { ChartCalculationResponse, Locale } from "@/lib/kundali/types";
import en from "@/i18n/natal-yogas.en.json";
import ne from "@/i18n/natal-yogas.ne.json";

type Props = {
  label: string;
  snapshotId: string;
  source: ChartCalculationResponse;
  locale: Locale;
  config: ApiClientConfig;
};

function Findings({ label, snapshotId, source, locale, config }: Props) {
  const t = locale === "ne" ? ne : en;
  const [state, setState] = useState<{ config: ApiClientConfig; report: Report | null }>();
  const certainty = source.time_certainty;
  useEffect(() => {
    const request = new AbortController();
    void readYogas(config, snapshotId, source, request.signal).then(report => {
      if (!request.signal.aborted) setState({ config, report });
    }).catch(() => {
      if (!request.signal.aborted) setState({ config, report: null });
    });
    return () => request.abort();
  }, [snapshotId, source, config]);

  if (state?.config !== config) return <p role="status">{t.loading}</p>;
  if (!state.report) return <p role="alert">{t.error}</p>;
  return <>
    <p>{t.scope}</p>
    {certainty !== "exact" && <p className="mt-2 font-semibold">{t[certainty]}</p>}
    {state.report.results.map(row => {
      const { heading, status, facts, house, warning } = formationCopy(row, locale);
      return <section key={row.rule.id} className="mt-4 border-t border-[var(--kundali-border)] pt-4">
        <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 font-semibold">
          <h3 className="text-base">{heading}</h3>
          <span className="text-[var(--kundali-crimson)]">{status}</span>
        </div>
        <AskAssistant selection={{ kind: "formation", id: snapshotId, rule: row.rule.id }}
          label={label} locale={locale} />
        <p>{t[row.rule.id].condition}</p>
        {warning && <p>{warning}</p>}
        <ul className="my-2">{row.evidence.map((fact, i) => <li key={fact.fact_id}>
          {facts[i]} <code className="text-xs">{fact.fact_id}</code>
        </li>)}</ul>
        {house && <p>{house}</p>}
        <p>{t.source} · <cite lang="en">{row.rule.source}</cite> · <code>{row.rule.methodology}</code></p>
      </section>;
    })}
    <AskAssistant selection={{ kind: "formation", id: snapshotId, rule: "manglik" }}
      label={label} locale={locale} />
    <MarsCheck locale={locale} items={[["", state.report]]} />
  </>;
}

export function NatalYogas(props: Props) {
  const [open, setOpen] = useState(false);
  return <details className="rounded border border-[var(--kundali-border)] bg-white px-4"
    onToggle={event => setOpen(event.currentTarget.open)}>
    <summary className="cursor-pointer py-3 font-semibold">{props.locale === "ne" ? ne.title : en.title}</summary>
    {open && <div className="pb-4 text-sm leading-relaxed [overflow-wrap:anywhere]"><Findings key={props.snapshotId} {...props} /></div>}
  </details>;
}

export function MarsCheck({ locale, items }: { locale: Locale; items: [string, Supplement][] }) {
  const t = locale === "ne" ? ne : en;
  const rule = items[0][1].manglik.rule;
  return <section data-manglik="" className="my-5 rounded border border-[var(--kundali-border)] bg-white p-4 text-sm leading-relaxed [overflow-wrap:anywhere]">
    <h3 className="text-base font-semibold text-[var(--kundali-crimson)]">{t.manglik.name}</h3>
    <p>{t.manglik.condition}</p>
    {items.map(([label, item]) => {
      const { status, warning, facts, house } = formationCopy(item.manglik, locale);
      return <div key={label} className="my-3">
        <strong>{[label, status, house].filter(Boolean).join(" · ")}</strong>
        <p>{facts.join(" · ")}</p>
        {item.time_certainty !== "exact" && <p>{t[item.time_certainty]}</p>}
        {warning && <p>{warning}</p>}
      </div>;
    })}
    <p>{t.note}</p>
    <p className="mt-2">{t.source} · <cite lang="en">{rule.source}</cite> · <code>{rule.methodology}</code></p>
  </section>;
}

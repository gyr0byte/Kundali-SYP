"use client";

import { useEffect, useRef, useState } from "react";
import { apiRequest, type ApiClientConfig } from "@/lib/api/client";
import {
  REVIEW_DECISIONS, REVIEW_REASON_CODES, type ReviewDecisionType,
  type ReviewEvidenceV1, type ReviewReasonCode,
} from "@/lib/api/reviews";
import type { Locale } from "@/lib/kundali/types";
import { ReviewEvidenceView, type ReviewCommonMessages } from "./ReviewEvidenceView";

const enabled = process.env.NEXT_PUBLIC_REVIEW_AGREEMENT_ENABLED === "true";
const button = "min-h-11 rounded border border-[var(--kundali-border)] px-3 py-2 text-sm font-semibold disabled:opacity-60";
const label = {
  en: {
    consent: "Allow a second approved astrologer to independently assess the same review evidence.",
    allow: "Allow second assessment", saved: "Recorded", failed: "This action is unavailable. Refresh and try again.",
    blind: "Independent assessments", oversight: "Agreement and disagreements", load: "Load", empty: "No items available.",
    claim: "Open blinded evidence", submit: "Record assessment", resolve: "Record resolution", choice: "Select an outcome",
    reviewed: "Reviewed", paired: "Paired", agreements: "Agreements", disagreements: "Disagreements",
    unresolved: "Unresolved", first: "First assessment", second: "Second assessment", inconclusive: "Inconclusive",
    rate: "Exact agreement", unavailable: "Unavailable (no pairs)", outcome: "Assessment", reason: "Reason",
    inspect: "Inspect review evidence", previous: "Previous", next: "Next",
  },
  ne: {
    consent: "अर्को स्वीकृत ज्योतिषीलाई यही समीक्षा प्रमाण स्वतन्त्र रूपमा मूल्याङ्कन गर्न अनुमति दिनुहोस्।",
    allow: "दोस्रो मूल्याङ्कन अनुमति दिनुहोस्", saved: "अभिलेख भयो", failed: "यो कार्य उपलब्ध छैन। पुनः लोड गरेर प्रयास गर्नुहोस्।",
    blind: "स्वतन्त्र मूल्याङ्कन", oversight: "सहमति र असहमति", load: "लोड गर्नुहोस्", empty: "कुनै समीक्षा उपलब्ध छैन।",
    claim: "स्वतन्त्र समीक्षाको प्रमाण खोल्नुहोस्", submit: "मूल्याङ्कन अभिलेख गर्नुहोस्", resolve: "समाधान अभिलेख गर्नुहोस्", choice: "नतिजा छान्नुहोस्",
    reviewed: "समीक्षा भएका", paired: "दुई समीक्षा भएका", agreements: "सहमति", disagreements: "असहमति",
    unresolved: "समाधान बाँकी", first: "पहिलो मूल्याङ्कन", second: "दोस्रो मूल्याङ्कन", inconclusive: "अनिर्णीत",
    rate: "ठ्याक्कै मिलेको नतिजा", unavailable: "उपलब्ध छैन (जोडी छैन)", outcome: "मूल्याङ्कन", reason: "कारण",
    inspect: "समीक्षा प्रमाण हेर्नुहोस्", previous: "अघिल्लो", next: "अर्को",
  },
};

type Config = (signal: AbortSignal) => ApiClientConfig;
type Detail = { evidence: ReviewEvidenceV1; evidence_sha256: string };
type QueueEntry = { id: string; language: Locale; assigned: boolean };
type Disagreement = QueueEntry & {
  review_id: string; first: ReviewDecisionType; second: ReviewDecisionType;
  first_reason: ReviewReasonCode | null; second_reason: ReviewReasonCode | null;
};
const fields = ["reviewed", "paired", "agreements", "disagreements", "unresolved", "first", "second", "inconclusive"] as const;
const resolutions = ["first", "second", "inconclusive"] as const;
type Counts = { language: Locale; agreement_rate: number | null } & Record<typeof fields[number], number>;
const languageName = (language: Locale) => language === "en" ? "English" : "नेपाली";

export function IndependentReviewConsent({ id, locale, config }: { id: string; locale: Locale; config: Config }) {
  const [state, setState] = useState<"idle" | "busy" | "saved" | "failed">("idle");
  const pending = useRef<AbortController | null>(null);
  useEffect(() => () => pending.current?.abort(), []);
  const t = label[locale];
  if (!enabled) return null;
  async function allow() {
    const ctrl = new AbortController();
    pending.current = ctrl;
    setState("busy");
    try {
      await apiRequest(`/reviews/${id}/independent-consent`, { method: "POST", body: { confirm: true }, config: config(ctrl.signal), signal: ctrl.signal });
      setState("saved");
    } catch { if (!ctrl.signal.aborted) setState("failed"); }
  }
  return <div className="space-y-2 border-t border-[var(--kundali-border)] py-3 text-sm">
    <p>{t.consent}</p>
    <button type="button" className={button} onClick={() => void allow()} disabled={state === "busy" || state === "saved"}>{t.allow}</button>
    {state === "saved" ? <p role="status">{t.saved}</p> : null}
    {state === "failed" ? <p role="alert">{t.failed}</p> : null}
  </div>;
}

export function ReviewAgreementPanel({ locale, common, config, inspect }: {
  locale: Locale; common: ReviewCommonMessages; config: Config; inspect?: (id: string) => void;
}) {
  const [offset, setOffset] = useState(0);
  const [rows, setRows] = useState<(QueueEntry | Disagreement)[] | null>(null);
  const [counts, setCounts] = useState<Counts[]>([]);
  const [detail, setDetail] = useState<{ id: string; packet: Detail } | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<"saved" | "failed" | null>(null);
  const pending = useRef<AbortController | null>(null);
  useEffect(() => () => pending.current?.abort(), []);
  const t = label[locale];
  const admin = inspect !== undefined;
  const base = admin ? "/admin/reviews/independent" : "/review/independent";
  if (!enabled) return null;

  async function load(next: number, signal: AbortSignal) {
    const [items, stats] = await Promise.all([
      apiRequest<(QueueEntry | Disagreement)[]>(`${base}/${admin ? "disagreements" : "queue"}?offset=${next}`, { config: config(signal), signal }),
      admin ? apiRequest<Counts[]>(`${base}/metrics`, { config: config(signal), signal }) : Promise.resolve([]),
    ]);
    setRows(items);
    setCounts(stats);
    setOffset(next);
  }

  async function run(action: (signal: AbortSignal) => Promise<void>) {
    const ctrl = new AbortController();
    pending.current?.abort();
    pending.current = ctrl;
    setBusy(true);
    setNotice(null);
    try { await action(ctrl.signal); } catch { if (!ctrl.signal.aborted) { setNotice("failed"); setDetail(null); } }
    finally { if (!ctrl.signal.aborted) setBusy(false); }
  }

  async function record(path: string, body: object, signal: AbortSignal) {
    await apiRequest(path, { method: "POST", body, config: config(signal), signal });
    setDetail(null);
    await load(0, signal);
    setNotice("saved");
  }

  return <section className="space-y-3 rounded border border-[var(--kundali-border)] p-4" aria-label={admin ? t.oversight : t.blind}>
    <h2 className="font-semibold">{admin ? t.oversight : t.blind}</h2>
    <button type="button" className={button} disabled={busy} onClick={() => void run((signal) => load(0, signal))}>{t.load}</button>
    {notice ? <p role={notice === "failed" ? "alert" : "status"}>{t[notice]}</p> : null}
    {counts.map((row) => <div key={row.language} className="space-y-1">
      <h3 className="font-semibold">{languageName(row.language)}</h3>
      <dl className="grid grid-cols-2 gap-x-4 text-sm">
        {fields.map((name) => <div key={name}><dt>{t[name]}</dt><dd>{row[name].toLocaleString(locale)}</dd></div>)}
        <div><dt>{t.rate}</dt><dd>{row.agreement_rate === null ? t.unavailable : `${row.agreements}/${row.paired} (${row.agreement_rate.toLocaleString(locale, { style: "percent", maximumFractionDigits: 1 })})`}</dd></div>
      </dl>
    </div>)}
    {rows?.length === 0 ? <p>{t.empty}</p> : null}
    {rows?.map((row) => <div key={row.id} className="space-y-2 border-t border-[var(--kundali-border)] py-2">
      <p>{languageName(row.language)}</p>
      {"review_id" in row ? <>
        <p>{t.first} · {common.decisions[row.first]} {row.first_reason ? `· ${common.reasonCodes[row.first_reason]}` : ""}</p>
        <p>{t.second} · {common.decisions[row.second]} {row.second_reason ? `· ${common.reasonCodes[row.second_reason]}` : ""}</p>
        <button className={button} type="button" onClick={() => inspect?.(row.review_id)}>{t.inspect}</button>
        <form className="flex flex-wrap items-center gap-2" onSubmit={(event) => {
          event.preventDefault();
          const outcome = new FormData(event.currentTarget).get("outcome");
          void run((signal) => record(`${base}/${row.id}/resolve`, { outcome }, signal));
        }}>
          <select name="outcome" aria-label={t.resolve} required defaultValue="" disabled={busy}>
            <option value="" disabled>{t.choice}</option>
            {resolutions.map((option) => <option key={option} value={option}>{t[option]}</option>)}
          </select>
          <button className={button} type="submit" disabled={busy}>{t.resolve}</button>
        </form>
      </> : <button className={button} type="button" disabled={busy} onClick={() => void run(async (signal) => {
        setDetail(null);
        const packet = await apiRequest<Detail>(`${base}/${row.id}/claim`, { method: "POST", config: config(signal), signal });
        setDetail({ id: row.id, packet });
      })}>{t.claim}</button>}
    </div>)}
    {rows && (offset > 0 || rows.length === 20) ? <div className="flex gap-2">
      <button className={button} type="button" disabled={busy || !offset} onClick={() => void run((signal) => load(offset - 20, signal))}>{t.previous}</button>
      <button className={button} type="button" disabled={busy || rows.length < 20} onClick={() => void run((signal) => load(offset + 20, signal))}>{t.next}</button>
    </div> : null}
    {detail ? <>
      <ReviewEvidenceView detail={detail.packet} locale={locale} t={common} />
      <form key={detail.id} className="flex flex-wrap items-center gap-2" onSubmit={(event) => {
        event.preventDefault();
        const data = new FormData(event.currentTarget);
        void run((signal) => record(`${base}/${detail.id}/decide`, {
          decision: data.get("decision"), reason_code: data.get("reason") || null,
          expected_evidence_sha256: detail.packet.evidence_sha256,
        }, signal));
      }}>
        <select name="decision" required defaultValue="" aria-label={t.outcome} disabled={busy}>
          <option value="" disabled>{t.choice}</option>
          {REVIEW_DECISIONS.map((option) => <option key={option} value={option}>{common.decisions[option]}</option>)}
        </select>
        <select name="reason" defaultValue="" aria-label={t.reason} disabled={busy}>
          <option value="">{t.reason}</option>
          {REVIEW_REASON_CODES.map((option) => <option key={option} value={option}>{common.reasonCodes[option]}</option>)}
        </select>
        <button className={button} type="submit" disabled={busy}>{t.submit}</button>
      </form>
    </> : null}
  </section>;
}

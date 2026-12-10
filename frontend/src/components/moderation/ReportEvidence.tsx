import en from "@/i18n/moderation.en.json";
import ne from "@/i18n/moderation.ne.json";
import type { Evidence, EvidenceState } from "@/lib/api/moderation";
import type { Locale } from "@/lib/kundali/types";

export const moderationMessages = { en, ne } satisfies Record<Locale, typeof en>;
export const reportButton = "inline-flex min-h-11 items-center rounded border border-[var(--kundali-border)] bg-white px-3 py-2 text-sm font-semibold text-[var(--kundali-navy)] hover:bg-[var(--kundali-strip)] disabled:opacity-60";
export const reportPrimary = "min-h-11 rounded bg-[var(--kundali-navy)] px-4 py-2 text-sm font-semibold text-white hover:bg-[var(--kundali-navy-hover)] disabled:opacity-60";
export const reportSelect = "min-h-11 w-full min-w-0 rounded border border-[var(--kundali-border)] bg-white px-2 text-sm";

export function ReportEvidence({ evidence, state, locale }: {
  evidence: Evidence | null; state: EvidenceState; locale: Locale;
}) {
  const t = moderationMessages[locale];
  return <div className="min-w-0 space-y-2 rounded border border-[var(--kundali-border)] bg-[var(--kundali-strip)] p-3 text-sm">
    <strong>{t.evidenceStates[state]}</strong>
    {evidence ? <>
      {evidence.answer ? <p className="break-words" lang={evidence.language}>{evidence.answer}</p> : null}
      {evidence.conditional ? <p>{t.conditional}</p> : null}
      {evidence.engine_version ? <p>{t.engine} <code>{evidence.engine_version}</code></p> : null}
      {evidence.citation ? <figure className="min-w-0 space-y-2 border-s-2 border-[var(--heritage-brass)] ps-3">
        <blockquote className="break-words" lang={evidence.citation.language}>{evidence.citation.passage}</blockquote>
        <figcaption className="break-words text-[var(--kundali-muted)]">
          {evidence.citation.title} · {t.sourceVersion} {evidence.citation.source_version}
          <code className="block break-all text-xs">{evidence.citation.citation_id}</code>
        </figcaption>
      </figure> : null}
    </> : null}
  </div>;
}

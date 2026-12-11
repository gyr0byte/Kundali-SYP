"use client";

import { OperationalReveal } from "@/components/design/OperationalReveal";
import type en from "@/i18n/en.json";
import type { ReviewerReviewDetailView } from "@/lib/api/reviews";
import {
  AYANAMSHA_OPTIONS,
  NAKSHATRA_NE,
  NODE_TYPE_OPTIONS,
  PLANET_LABELS,
  YEAR_DAYS_OPTIONS,
  ZODIAC_SIGNS,
} from "@/lib/kundali/constants";
import type { Locale } from "@/lib/kundali/types";
import { formatReviewNumber, formatReviewTimestamp } from "@/lib/reviews/format";

export type ReviewCommonMessages = typeof en.reviewCommon;

const sheet = "role-sheet min-w-0 rounded border border-[var(--kundali-border)] bg-white p-4 sm:p-5";
const heading =
  "border-b border-[var(--kundali-border-subtle)] pb-2 text-sm font-semibold text-[var(--kundali-navy)] sm:text-base";
const dlRow = "grid gap-0.5 py-2 sm:grid-cols-[11rem_minmax(0,1fr)] sm:gap-4";
const dtClass = "text-xs font-semibold text-[var(--kundali-muted)]";
const ddClass = "min-w-0 text-sm text-[var(--kundali-ink)] [overflow-wrap:anywhere]";
const compactGrid = "mt-3 grid grid-cols-2 gap-x-4 gap-y-2.5 sm:grid-cols-3";

function planetLabel(planet: string, locale: Locale): string {
  const entry = PLANET_LABELS[planet];
  if (!entry) return planet;
  return locale === "ne" ? entry.ne : entry.en;
}

function signLabel(sign: string, locale: Locale): string {
  const entry = ZODIAC_SIGNS.find((s) => s.en === sign);
  if (!entry) return sign;
  return locale === "ne" ? entry.ne : `${entry.en} (${entry.rashiEn})`;
}

export function ReviewEvidenceView({
  detail,
  locale,
  t,
}: {
  detail: Pick<ReviewerReviewDetailView, "evidence" | "evidence_sha256"> & Partial<ReviewerReviewDetailView>;
  locale: Locale;
  t: ReviewCommonMessages;
}) {
  const ev = t.evidence;
  const evidence = detail.evidence;
  const langKey = locale === "ne" ? "labelNe" : "labelEn";

  const factIds = evidence ? evidence.facts.map((f) => f.fact_id) : [];
  const citationIds = evidence ? evidence.sources.map((s) => s.citation_id) : [];

  return (
    <OperationalReveal className="role-evidence">
      <div
        role="note"
        className="role-privacy-note rounded border border-[var(--kundali-border)] bg-[var(--kundali-strip)] px-3.5 py-2.5 text-xs leading-relaxed text-[var(--kundali-ink)]"
      >
        {ev.privacyNotice}
      </div>

      {detail.evidence_purged_at ? (
        <div
          role="status"
          className="rounded border border-[var(--kundali-amber-border)] bg-[var(--kundali-amber-bg)] px-3.5 py-2.5 text-xs leading-relaxed text-[var(--kundali-ink)]"
        >
          <p className="font-semibold">{ev.purgedBanner}</p>
          {detail.decision?.notes_redacted_at ? (
            <p className="mt-1">{ev.redactedBanner}</p>
          ) : null}
        </div>
      ) : null}

      {evidence ? (
        <>
          <section className={`${sheet} role-evidence-claim`}>
            <h3 className={heading}>{ev.claimHeading}</h3>
            <div lang={evidence.language} className="mt-3 space-y-2.5">
              <p className="text-sm font-semibold leading-relaxed text-[var(--kundali-ink)] [overflow-wrap:anywhere] sm:text-base">
                {evidence.claim.claim_text}
              </p>
              {evidence.claim.rendered_answer !== evidence.claim.claim_text ? (
                <div>
                  <p className={dtClass}>{ev.renderedAnswerLabel}</p>
                  <p className="mt-1 whitespace-pre-wrap text-sm leading-relaxed [overflow-wrap:anywhere]">
                    {evidence.claim.rendered_answer}
                  </p>
                </div>
              ) : null}
              {evidence.claim.conditional ? (
                <p className="rounded border border-[var(--kundali-amber-border)] bg-[var(--kundali-amber-bg)] px-3 py-2 text-xs text-[var(--kundali-ink)]">
                  {ev.conditionalNote}
                </p>
              ) : null}
              <div className="border-t border-[var(--kundali-border-subtle)] pt-2">
                <p className={dtClass}>{ev.disclaimerLabel}</p>
                <p className="mt-0.5 text-xs leading-relaxed text-[var(--kundali-muted)] [overflow-wrap:anywhere]">
                  {evidence.claim.disclaimer}
                </p>
              </div>
            </div>
          </section>

          {evidence.facts.length > 0 ? (
            <section className={sheet}>
              <h3 className={heading}>{ev.factHeading}</h3>
              {evidence.facts.map((fact) =>
                fact.kind === "placement" ? (
                  <dl key={fact.fact_id} className={compactGrid}>
                    <div className="min-w-0">
                      <dt className={dtClass}>{ev.planet}</dt>
                      <dd className={`${ddClass} mt-0.5 font-medium`}>
                        {planetLabel(fact.planet, locale)}
                      </dd>
                    </div>
                    <div className="min-w-0">
                      <dt className={dtClass}>{ev.sign}</dt>
                      <dd className={`${ddClass} mt-0.5`}>{signLabel(fact.sign, locale)}</dd>
                    </div>
                    <div className="min-w-0">
                      <dt className={dtClass}>{ev.house}</dt>
                      <dd className={`${ddClass} mt-0.5 tabular-data`}>
                        {formatReviewNumber(fact.house, locale)}
                      </dd>
                    </div>
                    <div className="min-w-0">
                      <dt className={dtClass}>{ev.nakshatra}</dt>
                      <dd className={`${ddClass} mt-0.5`}>
                        {locale === "ne"
                          ? `${NAKSHATRA_NE[fact.nakshatra] ?? fact.nakshatra} (${fact.nakshatra})`
                          : fact.nakshatra}
                      </dd>
                    </div>
                    <div className="min-w-0">
                      <dt className={dtClass}>{ev.pada}</dt>
                      <dd className={`${ddClass} mt-0.5 tabular-data`}>
                        {formatReviewNumber(fact.pada, locale)}
                      </dd>
                    </div>
                    <div className="min-w-0">
                      <dt className={dtClass}>{ev.retrograde}</dt>
                      <dd className={`${ddClass} mt-0.5`}>{fact.retrograde ? ev.yes : ev.no}</dd>
                    </div>
                  </dl>
                ) : (
                  <dl key={fact.fact_id} className={compactGrid}>
                    <div className="min-w-0">
                      <dt className={dtClass}>{ev.dashaLord}</dt>
                      <dd className={`${ddClass} mt-0.5 font-medium`}>
                        {planetLabel(fact.lord, locale)}
                      </dd>
                    </div>
                    <div className="min-w-0">
                      <dt className={dtClass}>{ev.dashaParentLord}</dt>
                      <dd className={`${ddClass} mt-0.5`}>
                        {fact.parent_lord ? planetLabel(fact.parent_lord, locale) : ev.none}
                      </dd>
                    </div>
                    <div className="min-w-0">
                      <dt className={dtClass}>{ev.dashaLevel}</dt>
                      <dd className={`${ddClass} mt-0.5 font-mono text-xs`}>{fact.level}</dd>
                    </div>
                    <div className="min-w-0">
                      <dt className={dtClass}>{ev.dashaMethod}</dt>
                      <dd className={`${ddClass} mt-0.5 font-mono text-xs`}>{fact.method}</dd>
                    </div>
                    <div className="min-w-0">
                      <dt className={dtClass}>{ev.timeCertainty}</dt>
                      <dd className={`${ddClass} mt-0.5`}>{ev.certainty[fact.certainty]}</dd>
                    </div>
                  </dl>
                ),
              )}
            </section>
          ) : null}

          {evidence.sources.length > 0 ? (
            <section className={`${sheet} role-evidence-sources`}>
              <h3 className={heading}>{ev.sourceHeading}</h3>
              {evidence.sources.map((src) => (
                <div key={src.citation_id} className="mt-3 space-y-2.5">
                  <div
                    className="role-approved-text rounded border border-[var(--kundali-border-subtle)] bg-[var(--kundali-cream)] px-3.5 py-2.5"
                  >
                    <p className={dtClass}>{ev.passageLabel}</p>
                    <blockquote lang={src.language} className="mt-1 whitespace-pre-wrap text-sm leading-relaxed text-[var(--kundali-ink)] [overflow-wrap:anywhere]">
                      {src.passage_text}
                    </blockquote>
                  </div>
                  <div className="flex flex-wrap items-baseline justify-between gap-2 text-xs leading-relaxed">
                    <div className="min-w-0">
                      <span lang={src.language} className="font-semibold text-[var(--kundali-ink)]">
                        {src.title}
                      </span>
                      {[
                        src.author,
                        src.edition,
                        src.chapter ? `${ev.chapter} ${src.chapter}` : null,
                        src.page ? `${ev.page} ${src.page}` : null,
                        src.verse ? `${ev.verse} ${src.verse}` : null,
                      ]
                        .filter(Boolean)
                        .map((part) => ` · ${part}`)
                        .join("")}
                      <p className="mt-0.5 text-[var(--kundali-muted)]">{src.attribution}</p>
                    </div>
                    <div className="flex shrink-0 flex-wrap gap-1.5 text-[var(--kundali-muted)] tabular-data">
                      <span className="rounded border border-[var(--kundali-border-subtle)] bg-[var(--kundali-strip)] px-2 py-0.5">
                        {ev.tierValue.replace("{tier}", formatReviewNumber(src.tier, locale))}
                      </span>
                      <span className="rounded border border-[var(--kundali-border-subtle)] bg-[var(--kundali-strip)] px-2 py-0.5">
                        {ev.versionValue.replace(
                          "{version}",
                          formatReviewNumber(src.source_version, locale),
                        )}
                      </span>
                    </div>
                  </div>
                </div>
              ))}
            </section>
          ) : null}

          {evidence.conventions ? (
            <section className={sheet}>
              <h3 className={heading}>{ev.conventionsHeading}</h3>
              <dl className={compactGrid}>
                <div className="min-w-0">
                  <dt className={dtClass}>{ev.ayanamsha}</dt>
                  <dd className={`${ddClass} mt-0.5`}>
                    {AYANAMSHA_OPTIONS.find((a) => a.value === evidence.conventions?.ayanamsha)?.[
                      langKey
                    ] ?? evidence.conventions.ayanamsha}
                  </dd>
                </div>
                <div className="min-w-0">
                  <dt className={dtClass}>{ev.houseSystem}</dt>
                  <dd className={`${ddClass} mt-0.5`}>{ev.wholeSignValue}</dd>
                </div>
                <div className="min-w-0">
                  <dt className={dtClass}>{ev.nodeType}</dt>
                  <dd className={`${ddClass} mt-0.5`}>
                    {NODE_TYPE_OPTIONS.find((n) => n.value === evidence.conventions?.node_type)?.[
                      langKey
                    ] ?? evidence.conventions.node_type}
                  </dd>
                </div>
                <div className="min-w-0">
                  <dt className={dtClass}>{ev.yearDays}</dt>
                  <dd className={`${ddClass} mt-0.5 tabular-data`}>
                    {YEAR_DAYS_OPTIONS.find((y) => y.value === evidence.conventions?.year_days)?.[
                      langKey
                    ] ?? String(evidence.conventions.year_days)}
                  </dd>
                </div>
                <div className="min-w-0">
                  <dt className={dtClass}>{ev.timeCertainty}</dt>
                  <dd className={`${ddClass} mt-0.5`}>
                    {ev.certainty[evidence.conventions.time_certainty]}
                  </dd>
                </div>
                <div className="min-w-0">
                  <dt className={dtClass}>{ev.lagnaSensitivity}</dt>
                  <dd className={`${ddClass} mt-0.5`}>
                    {evidence.conventions.lagna_boundary_sensitive
                      ? ev.lagnaSensitiveYes
                      : ev.lagnaSensitiveNo}
                  </dd>
                </div>
              </dl>
            </section>
          ) : null}
        </>
      ) : !detail.evidence_purged_at ? (
        <p className={sheet} role="status">
          {ev.unavailableBanner}
        </p>
      ) : null}

      {detail.decision ? (
        <section className={`${sheet} role-decision`}>
          <h3 className={heading}>{ev.decisionHeading}</h3>
          <dl className="mt-2 divide-y divide-[var(--kundali-border-subtle)]">
            <div className={dlRow}>
              <dt className={dtClass}>{ev.decisionType}</dt>
              <dd className={`${ddClass} font-semibold`}>
                {t.decisions[detail.decision.decision]}
              </dd>
            </div>
            <div className={dlRow}>
              <dt className={dtClass}>{ev.reasonCode}</dt>
              <dd className={ddClass}>
                {detail.decision.reason_code ? t.reasonCodes[detail.decision.reason_code] : ev.none}
              </dd>
            </div>
            <div className={dlRow}>
              <dt className={dtClass}>{ev.decidedAt}</dt>
              <dd className={`${ddClass} tabular-data`}>
                {formatReviewTimestamp(detail.decision.decided_at, locale, ev.none)}
              </dd>
            </div>
            {detail.decision.notes_redacted_at ? (
              <div className={dlRow}>
                <dt className={dtClass}>{ev.notesRedactedAt}</dt>
                <dd className={`${ddClass} tabular-data`}>
                  {formatReviewTimestamp(detail.decision.notes_redacted_at, locale, ev.none)}
                </dd>
              </div>
            ) : (
              <>
                {detail.decision.reviewer_note ? (
                  <div className={dlRow}>
                    <dt className={dtClass}>{ev.reviewerNote}</dt>
                    <dd className={`${ddClass} whitespace-pre-wrap`}>
                      {detail.decision.reviewer_note}
                    </dd>
                  </div>
                ) : null}
                {detail.decision.proposed_text ? (
                  <div className={dlRow}>
                    <dt className={dtClass}>{ev.proposedText}</dt>
                    <dd className={`${ddClass} whitespace-pre-wrap`}>
                      {detail.decision.proposed_text}
                    </dd>
                  </div>
                ) : null}
              </>
            )}
          </dl>
        </section>
      ) : null}

      <details className="role-disclosure group/meta min-w-0 rounded border border-[var(--kundali-border)] bg-white px-4 py-1 sm:px-5">
        <summary className="flex min-h-11 cursor-pointer list-none items-center justify-between gap-2 text-sm font-semibold text-[var(--kundali-navy)] [&::-webkit-details-marker]:hidden">
          <span>{ev.technicalDetailsHeading}</span>
          <svg
            aria-hidden="true"
            width="15"
            height="15"
            viewBox="0 0 16 16"
            fill="none"
            stroke="currentColor"
            className="shrink-0 transition-transform group-open/meta:rotate-90 motion-reduce:transition-none"
          >
            <path d="M6 3l5 5-5 5" />
          </svg>
        </summary>
        <dl className="divide-y divide-[var(--kundali-border-subtle)] border-t border-[var(--kundali-border-subtle)] pb-2 pt-1">
          {detail.created_at ? <div className={dlRow}>
            <dt className={dtClass}>{ev.createdAt}</dt>
            <dd className={`${ddClass} tabular-data`}>
              {formatReviewTimestamp(detail.created_at, locale, ev.none)}
            </dd>
          </div> : null}
          {detail.assigned_at ? (
            <div className={dlRow}>
              <dt className={dtClass}>{ev.assignedAt}</dt>
              <dd className={`${ddClass} tabular-data`}>
                {formatReviewTimestamp(detail.assigned_at, locale, ev.none)}
              </dd>
            </div>
          ) : null}
          {detail.completed_at ? (
            <div className={dlRow}>
              <dt className={dtClass}>{ev.completedAt}</dt>
              <dd className={`${ddClass} tabular-data`}>
                {formatReviewTimestamp(detail.completed_at, locale, ev.none)}
              </dd>
            </div>
          ) : null}
          {detail.consent_withdrawn_at ? (
            <div className={dlRow}>
              <dt className={dtClass}>{ev.withdrawnAt}</dt>
              <dd className={`${ddClass} tabular-data`}>
                {formatReviewTimestamp(detail.consent_withdrawn_at, locale, ev.none)}
              </dd>
            </div>
          ) : null}
          {detail.evidence_purged_at ? (
            <div className={dlRow}>
              <dt className={dtClass}>{ev.purgedAt}</dt>
              <dd className={`${ddClass} tabular-data`}>
                {formatReviewTimestamp(detail.evidence_purged_at, locale, ev.none)}
              </dd>
            </div>
          ) : null}
          {evidence?.conventions ? (
            <>
              <div className={dlRow}>
                <dt className={dtClass}>{ev.ephemerisSource}</dt>
                <dd className={`${ddClass} font-mono text-xs`}>
                  {evidence.conventions.ephemeris_source}
                </dd>
              </div>
              <div className={dlRow}>
                <dt className={dtClass}>{ev.engineVersion}</dt>
                <dd className={`${ddClass} font-mono text-xs`}>
                  {evidence.conventions.engine_version}
                </dd>
              </div>
            </>
          ) : null}
          {factIds.length > 0 ? (
            <div className={dlRow}>
              <dt className={dtClass}>{ev.factId}</dt>
              <dd className={`${ddClass} break-all font-mono text-xs`}>{factIds.join(", ")}</dd>
            </div>
          ) : null}
          {citationIds.length > 0 ? (
            <div className={dlRow}>
              <dt className={dtClass}>{ev.citationId}</dt>
              <dd className={`${ddClass} break-all font-mono text-xs`}>
                {citationIds.join(", ")}
              </dd>
            </div>
          ) : null}
          <div className={dlRow}>
            <dt className={dtClass}>{ev.digestLabel}</dt>
            <dd className={`${ddClass} break-all font-mono text-xs`}>{detail.evidence_sha256}</dd>
          </div>
        </dl>
      </details>
    </OperationalReveal>
  );
}

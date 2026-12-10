"use client";

import Link from "next/link";
import { useEffect, useEffectEvent, useState } from "react";
import { useAuthSession } from "@/components/auth/AuthSessionProvider";
import type copy from "@/i18n/astrologer.en.json";
import { astrologerIssue } from "@/lib/api/astrologer";
import { createScopedAuthConfig, readPractitionerStats, type PractitionerStats } from "@/lib/api/reviews";
import type { Locale } from "@/lib/kundali/types";
import { formatReviewNumber, toDevanagariDigits } from "@/lib/reviews/format";

type State = { type: "loading" | "auth" | "forbidden" | "unavailable" } |
  { type: "ready"; stats: PractitionerStats };
const outcomes = ["reviewed", "verified", "corrections", "rejected"] as const;
const percent = new Intl.NumberFormat("en", { style: "percent", maximumFractionDigits: 2 });

export function PractitionerStatsPanel({ userId, locale, t, signInLabel }: {
  userId: string;
  locale: Locale;
  t: typeof copy;
  signInLabel: string;
}) {
  const auth = useAuthSession();
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<State>({ type: "loading" });
  const read = useEffectEvent((signal: AbortSignal) =>
    readPractitionerStats(createScopedAuthConfig(auth, userId, signal), signal)
  );
  const ownsResult = useEffectEvent(() => {
    const snapshot = auth.getSnapshot();
    return snapshot.isAuthenticated && snapshot.user?.id === userId && snapshot.user.role === "astrologer";
  });
  useEffect(() => {
    const request = new AbortController();
    void read(request.signal).then((stats) => {
      if (!request.signal.aborted && ownsResult()) setState({ type: "ready", stats });
    }).catch((error: unknown) => {
      if (request.signal.aborted || !ownsResult()) return;
      const issue = astrologerIssue(error);
      setState({ type: issue === "auth" || issue === "forbidden" ? issue : "unavailable" });
    });
    return () => request.abort();
  }, [attempt]);

  const rate = state.type === "ready" ? state.stats.approval_rate_basis_points : null;
  const rateText = rate === null ? t.stats.rateUnavailable : percent.format(rate / 10_000);

  return (
    <section aria-label={t.activity} className="role-sheet min-w-0 rounded border border-[var(--kundali-border)] bg-white p-4 sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-[var(--kundali-muted)]">{t.stats.description}</p>
        <button
          type="button"
          className="min-h-11 rounded border border-[var(--kundali-border)] px-3 text-sm font-semibold text-[var(--kundali-navy)] aria-disabled:opacity-60"
          aria-disabled={state.type === "loading"}
          onClick={() => {
            if (state.type === "loading") return;
            setState({ type: "loading" });
            setAttempt((value) => value + 1);
          }}
        >
          {t.stats.refresh}
        </button>
      </div>
      <div className="mt-4" role="status">
        {state.type === "loading" ? <p>{t.stats.loading}</p> : null}
        {state.type === "ready" ? (
          <>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-3 border-y border-[var(--kundali-border-subtle)] py-3 sm:grid-cols-4">
              {outcomes.map((key) => (
                <div key={key} className="min-w-0">
                  <dt className="text-sm text-[var(--kundali-muted)]">{t.stats[key]}</dt>
                  <dd className="break-words text-xl font-semibold tabular-nums">{formatReviewNumber(state.stats[key], locale)}</dd>
                </div>
              ))}
            </dl>
            <dl className="mt-3">
              <div>
                <dt className="text-sm font-semibold">{t.stats.rate}</dt>
                <dd className="mt-1 tabular-nums">{locale === "ne" ? toDevanagariDigits(rateText) : rateText}</dd>
              </div>
            </dl>
            <p className="mt-1 text-sm text-[var(--kundali-muted)]">{t.stats.rateDescription}</p>
            {state.stats.reviewed === 0 ? <p className="mt-3 text-sm">{t.stats.empty}</p> : null}
          </>
        ) : null}
      </div>
      {state.type === "unavailable" || state.type === "forbidden" || state.type === "auth" ? (
        <p role="alert" className="text-sm text-[var(--kundali-crimson)]">
          {state.type === "auth" ? t.expired : state.type === "forbidden" ? t.stats.forbidden : t.stats.error}
        </p>
      ) : null}
      {state.type === "auth" ? (
        <Link href="/login?redirect=%2Fastrologer" className="mt-2 inline-flex min-h-11 items-center underline">
          {signInLabel}
        </Link>
      ) : null}
    </section>
  );
}

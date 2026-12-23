"use client";

import { Analytics, analyticsEnabled } from "../Analytics";
import { Marketplace, marketEnabled } from "../Marketplace";

import Link from "next/link";
import { useEffect, useEffectEvent, useRef, useState, type FormEvent } from "react";
import { useDocumentLanguage } from "@/lib/i18n/useDocumentLanguage";
import { useAuthSession } from "@/components/auth/AuthSessionProvider";
import en from "@/i18n/astrologer.en.json";
import ne from "@/i18n/astrologer.ne.json";
import commonEn from "@/i18n/en.json";
import commonNe from "@/i18n/ne.json";
import {
  astrologerIssue, getApplicationStanding, submitAstrologerApplication, validateApplication, verifyReviewAccess,
  type ApplicationStanding, type AstrologerApplication,
} from "@/lib/api/astrologer";
import { WorkspaceAccountDisclosure } from "@/components/auth/WorkspaceAccountDisclosure";
import { OperationalHeader } from "@/components/design/OperationalHeader";
import { ContributionWorkspace } from "@/components/contributions/ContributionWorkspace";
import contributionEn from "@/i18n/contribution.en.json";
import contributionNe from "@/i18n/contribution.ne.json";
import { AstrologerReviewPanel, initialReviewQueueQuery } from "./AstrologerReviewPanel";
import { PractitionerStatsPanel } from "./PractitionerStatsPanel";
import { createScopedAuthConfig, listReviewQueue, type ReviewerQueueListResponse } from "@/lib/api/reviews";
import type { LogoutOutcomeBanner } from "@/lib/auth/ui-helpers";
import type { AuthSessionUser } from "@/lib/auth/session-client";
import type { Locale } from "@/lib/kundali/types";

const dictionaries = { en, ne } satisfies Record<Locale, typeof en>;
const common = { en: commonEn.userWorkspace, ne: commonNe.userWorkspace };
const reviewCommon = { en: commonEn.reviewCommon, ne: commonNe.reviewCommon };
const button = "inline-flex min-h-11 items-center rounded border border-[var(--kundali-border)] bg-white px-3 py-2 text-sm font-semibold text-[var(--kundali-navy)] hover:bg-[var(--kundali-strip)] disabled:opacity-60";
const primary = "inline-flex min-h-11 items-center justify-center rounded bg-[var(--kundali-navy)] px-4 py-2 text-sm font-semibold text-white hover:bg-[var(--kundali-navy-hover)] disabled:opacity-60";
const sheet = "role-sheet min-w-0 rounded border border-[var(--kundali-border)] bg-white p-4 sm:p-6";
const note = "text-sm leading-relaxed text-[var(--kundali-muted)]";
const sectionTitle = "role-panel-title text-lg font-semibold text-[var(--kundali-navy)]";
const signIn = "/login?redirect=%2Fastrologer";
const fields = ["display_name", "tradition", "credentials"] as const;
const blankApplication = { display_name: "", tradition: "", credentials: "" };

type Section = "review" | "profile" | "stats" | "knowledge" | "planned" | "analytics" | "market";
type QueueState = "loading" | "verified" | "auth" | "forbidden" | "unavailable";
type ApplicationState =
  | { status: "idle" | "sending" | "duplicate" }
  | { status: "auth" | "forbidden" | "validation" | "unavailable" }
  | { status: "pending"; profile: AstrologerApplication };

function PlannedReview({ t }: { t: typeof en }) {
  return (
    <section className={sheet}>
      <h2 className={sectionTitle}>{t.reviewProcess}</h2>
      <ol className="mt-3 grid divide-y divide-[var(--kundali-border-subtle)] md:grid-cols-3 md:divide-x md:divide-y-0">
        {[[t.facts, t.factsBody], [t.sources, t.sourcesBody], [t.interpretation, t.interpretationBody]].map(([name, copy], index) => (
          <li key={name} className="flex gap-3 py-3 md:px-4 md:first:pl-0 md:last:pr-0">
            <span aria-hidden="true" className="font-mono text-xs leading-6 text-[var(--kundali-muted)]">0{index + 1}</span>
            <div><h3 className="font-semibold">{name}</h3><p className={note}>{copy}</p></div>
          </li>
        ))}
      </ol>
      <p className="mt-3 border-t border-[var(--kundali-border-subtle)] pt-3 text-sm text-[var(--kundali-muted)]">{t.privacy}</p>
    </section>
  );
}

function AuthenticatedWorkspace({ user, section, visit, locale, openSection, onStartContribution }: {
  user: AuthSessionUser;
  section: Exclude<Section, "stats" | "knowledge">;
  visit: number;
  locale: Locale;
  openSection: (section: Section) => void;
  onStartContribution: (reviewId: string) => void;
}) {
  const auth = useAuthSession();
  const t = dictionaries[locale];
  const labels = common[locale];
  const [attempt, setAttempt] = useState(0);
  const [queue, setQueue] = useState<QueueState>("loading");
  const [initialPage, setInitialPage] = useState<{ visit: number; page: ReviewerQueueListResponse } | null>(null);
  const [application, setApplication] = useState<ApplicationState>({ status: "idle" });
  const [standing, setStanding] = useState<ApplicationStanding>();
  const [draft, setDraft] = useState<AstrologerApplication>(blankApplication);
  const [errors, setErrors] = useState({ display_name: false, credentials: false, tradition: false });
  const submission = useRef<AbortController | null>(null);
  const checkAccess = useEffectEvent(async (signal: AbortSignal) => {
    const config = createScopedAuthConfig(auth, user.id, signal);
    let standing: ApplicationStanding | undefined;
    if (section === "profile" && user.role !== "admin") {
      standing = await getApplicationStanding(config, signal);
      if (standing !== "approved" || user.role !== "astrologer") {
        return { standing, queue: "forbidden" as const, page: null };
      }
    }
    let page = null;
    if (section === "review" && user.role !== "user") {
      page = { visit, page: await listReviewQueue(config, initialReviewQueueQuery, signal) };
    } else {
      await verifyReviewAccess(config, signal);
    }
    return { standing, queue: "verified" as const, page };
  });

  useEffect(() => {
    if (section === "planned") return;
    const request = new AbortController();
    void checkAccess(request.signal).then(({ standing, queue, page }) => {
      if (request.signal.aborted) return;
      setStanding(standing);
      setInitialPage(page);
      setQueue(queue);
    }).catch((error: unknown) => {
      if (request.signal.aborted) return;
      const issue = astrologerIssue(error);
      setQueue(issue === "auth" || issue === "forbidden" ? issue : "unavailable");
    });
    return () => request.abort();
  }, [attempt, section]);

  useEffect(() => () => submission.current?.abort(), []);

  function retry() {
    setInitialPage(null);
    setQueue("loading");
    setStanding(undefined);
    setApplication({ status: "idle" });
    setAttempt((count) => count + 1);
  }

  const applicationAllowed = user.role === "user" && standing === null && queue === "forbidden";

  async function apply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submission.current || !applicationAllowed) return;
    const { errors: invalid } = validateApplication(draft);
    setErrors(invalid);
    if (fields.some((field) => invalid[field])) {
      event.currentTarget.querySelector<HTMLElement>(`#astrologer-${fields.find((field) => invalid[field])}`)?.focus();
      return;
    }
    const request = new AbortController();
    submission.current = request;
    setApplication({ status: "sending" });
    try {
      const profile = await submitAstrologerApplication(auth, user.id, draft, request.signal);
      if (!request.signal.aborted) {
        setApplication({ status: "pending", profile });
        setDraft(blankApplication);
      }
    } catch (error) {
      if (!request.signal.aborted) {
        setApplication({ status: astrologerIssue(error) });
      }
    } finally {
      if (submission.current === request) submission.current = null;
    }
  }

  if (section === "planned") return <PlannedReview t={t} />;

  const retryButton = <button type="button" className={button} onClick={retry} disabled={queue === "loading"}>{t.checkAgain}</button>;
  const accessStatus = queue === "loading" ? (
    <p role="status" className={note}>{t.checkingAccess}</p>
  ) : queue === "verified" ? (
    <p role="status" className="role-standing inline-flex w-fit rounded border border-[var(--kundali-emerald-border)] bg-[var(--kundali-emerald-bg)] px-2.5 py-1 text-xs font-semibold text-[var(--kundali-emerald)]">{t.accessVerified}</p>
  ) : queue === "forbidden" ? (
    <p role="status" className={note}>{section === "profile" ? t.approvalRequired
      : user.role === "user" ? t.accessDeniedBody : t.standingUnknown}</p>
  ) : (
    <p role="alert" className="text-sm text-[var(--kundali-crimson)]">{queue === "auth" ? t.expired : t.accessError}</p>
  );
  const accessActions = queue !== "loading" && (
    <div className="mt-4 flex flex-wrap gap-2">
      {queue === "auth" ? <Link href={signIn} className={primary}>{labels.signInNavButton}</Link> : retryButton}
      {section === "review" && queue === "forbidden" && user.role === "user" ? (
        <button type="button" className={primary} onClick={() => openSection("profile")}>{t.goToApplication}</button>
      ) : null}
    </div>
  );

  if (section === "review") {
    return (
      <div className="space-y-4">
        <section className={sheet}>
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-[var(--kundali-border)] pb-3">
            <h2 className={sectionTitle}>{t.reviewQueue}</h2>
            {queue === "verified" ? accessStatus : null}
          </div>
          {queue === "verified" ? (
            <AstrologerReviewPanel
              userId={user.id}
              userRole={user.role === "admin" ? "admin" : "astrologer"}
              locale={locale}
              t={t}
              common={reviewCommon[locale]}
              initialPage={initialPage?.visit === visit ? initialPage.page : null}
              onAccessLost={(kind) => { setInitialPage(null); setQueue(kind); }}
              onStartContribution={onStartContribution}
            />
          ) : (
            <div>
              {queue === "forbidden" ? <h3 className="mb-1 font-semibold">{t.accessDenied}</h3> : null}
              {accessStatus}
            </div>
          )}
          {queue !== "verified" ? accessActions : null}
        </section>
      </div>
    );
  }

  const fieldText = {
    display_name: [t.displayName, t.nameError],
    tradition: [t.tradition, t.traditionError],
    credentials: [t.credentials, t.credentialsError],
  };
  const submitErrors = {
    auth: t.expired, forbidden: t.applicationForbidden, validation: t.validation, unavailable: t.applicationError,
  };
  const submitError = application.status === "idle" || application.status === "sending" ||
    application.status === "pending" || application.status === "duplicate"
    ? null : submitErrors[application.status];
  return (
    <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1.6fr)_minmax(17rem,1fr)]">
      <section className={sheet}>
        {application.status === "pending" || standing === "pending" ? (
          <>
            <h2 className={sectionTitle}>{t.pending}</h2>
            <p role="status" className={`mt-2 ${note}`}>{t.pendingBody}</p>
            {application.status === "pending" ? <dl className="mt-4 divide-y divide-[var(--kundali-border-subtle)] border-y border-[var(--kundali-border-subtle)] text-sm">
              {fields.map((field) => <div className="py-2.5" key={field}>
                <dt className="font-semibold">{fieldText[field][0]}</dt>
                <dd className="whitespace-pre-wrap [overflow-wrap:anywhere]">{application.profile[field]}</dd>
              </div>)}
            </dl> : null}
          </>
        ) : standing === "suspended" ? (
          <p role="status" className={note}>{t.applicationSuspended}</p>
        ) : standing === "approved" && user.role === "astrologer" ? (
          <p role="status" className={note}>{t.applicationApproved}</p>
        ) : application.status === "duplicate" ? (
          <p role="status" className={note}>{t.duplicate}</p>
        ) : applicationAllowed ? (
          <>
            <h2 className={sectionTitle}>{t.application}</h2>
            <p className={`mt-1 ${note}`}>{t.applicationBody}</p>
            <form className="mt-5 space-y-4" noValidate onSubmit={(event) => void apply(event)}>
              {fields.map((field) => {
                const id = `astrologer-${field}`;
                const props = {
                  id, name: field, value: draft[field], required: true,
                  disabled: application.status === "sending",
                  "aria-invalid": errors[field],
                  "aria-describedby": [field === "credentials" ? "credential-hint" : "", errors[field] ? `${id}-error` : ""].filter(Boolean).join(" ") || undefined,
                  className: "mt-1 block min-h-11 w-full rounded border border-[var(--kundali-border)] px-3 py-2 text-base aria-invalid:border-[var(--kundali-crimson)]",
                };
                return (
                  <div key={field}>
                    <label htmlFor={id} className="text-sm font-semibold">{fieldText[field][0]}</label>
                    {field === "credentials" ? (
                      <><p id="credential-hint" className={note}>{t.credentialHint}</p>
                        <textarea {...props} rows={4} onChange={(event) => setDraft({ ...draft, credentials: event.target.value })} />
                      </>
                    ) : <input {...props} type="text" onChange={(event) => setDraft({ ...draft, [field]: event.target.value })} />}
                    {errors[field] ? <p id={`${id}-error`} role="alert" className="mt-1 text-sm text-[var(--kundali-crimson)]">{fieldText[field][1]}</p> : null}
                  </div>
                );
              })}
              {submitError ? (
                <p role="alert" className="text-sm text-[var(--kundali-crimson)]">{submitError}</p>
              ) : null}
              {application.status === "auth" ? (
                <Link href={signIn} className={primary}>{labels.signInNavButton}</Link>
              ) : (
                <button type="submit" className={primary} disabled={application.status === "sending"}>
                  {application.status === "sending" ? t.submitting : t.apply}
                </button>
              )}
              <p role="status" className="sr-only">{application.status === "sending" ? t.submitting : ""}</p>
            </form>
          </>
        ) : <p className={note}>{standing === undefined && queue !== "unavailable"
          ? t.checkingApplication : t.professionalUnavailable}</p>}
      </section>
      <section className={sheet}>
        <h2 className={sectionTitle}>{t.reviewQueue}</h2>
        <div className="mt-2">{accessStatus}</div>
        {accessActions}
      </section>
    </div>
  );
}

export function AstrologerWorkspace({ initialLocale = "en", showApplication = false }: {
  initialLocale?: Locale;
  showApplication?: boolean;
} = {}) {
  const auth = useAuthSession();
  const [locale, setLocale] = useState<Locale>(initialLocale);
  useDocumentLanguage(locale);
  const [navigation, setNavigation] = useState<{ section: Section; visit: number; origin?: { owner: string; id: string } }>({
    section: showApplication ? "profile" : "review", visit: 0,
  });
  const canViewStats = auth.status === "authenticated" && auth.user?.role === "astrologer";
  const section = navigation.section === "stats" && !canViewStats ? "review" : navigation.section;
  const [menuOpen, setMenuOpen] = useState(false);
  const [feedback, setFeedback] = useState<LogoutOutcomeBanner | null>(null);
  const main = useRef<HTMLElement>(null);
  const t = dictionaries[locale];
  const labels = common[locale];
  const titles = { analytics: locale === "ne" ? "परामर्शको तथ्याङ्क" : "Appointment insights", market: locale === "ne" ? "परामर्श" : "Consultations", review: t.review, profile: t.profile, stats: t.activity, planned: t.planned,
    knowledge: (locale === "ne" ? contributionNe : contributionEn).authoring };

  function openSection(next: Section) {
    setNavigation((current) => current.section === next ? current : { section: next, visit: current.visit + 1 });
    setMenuOpen(false);
    main.current?.focus();
  }

  function startContribution(id: string) {
    if (auth.status !== "authenticated" || auth.user?.role !== "astrologer") return;
    const owner = auth.user.id;
    setNavigation((current) => ({ section: "knowledge", visit: current.visit + 1, origin: { owner, id } }));
    setMenuOpen(false);
    main.current?.focus();
  }

  return (
    <div lang={locale} data-heritage-surface="light" data-role="astrologer" className="role-workspace flex min-h-screen flex-col">
      <a href="#astrologer-main" className="sr-only focus:not-sr-only focus:absolute focus:z-40 focus:bg-white focus:px-4 focus:py-2">{t.skip}</a>
      <OperationalHeader
        locale={locale}
        setLocale={setLocale}
        languageLabel={t.language}
        roleLabel={t.title}
        account={auth.user ? <WorkspaceAccountDisclosure key={auth.user.id} label={t.account}
          locale={locale} current="professional" onFeedback={setFeedback} /> : null}
      />
      <div className="mx-auto grid w-full role-frame max-w-[1600px] flex-1 grid-cols-[minmax(0,1fr)] grid-rows-[auto_1fr] lg:grid-cols-[13rem_minmax(0,1fr)] lg:grid-rows-1">
        <aside className="role-navigation border-b border-[var(--kundali-border)] bg-[var(--kundali-strip)] px-4 py-2.5 lg:border-r lg:border-b-0 lg:px-5 lg:py-8">
          <button type="button" aria-expanded={menuOpen} aria-controls="astrologer-navigation" onClick={() => setMenuOpen((open) => !open)} className={`${button} w-full justify-between gap-2 lg:hidden`}>
            {t.menu}<span aria-hidden="true">{menuOpen ? "−" : "+"}</span>
          </button>
          <nav id="astrologer-navigation" aria-label={t.navigation} className={menuOpen ? "mt-3" : "hidden lg:block"}>
            <p className="role-rail-title mb-2 px-3">{t.navigation}</p>
            {(["review", "profile", "stats", "knowledge", "market", "analytics", "planned"] as const).filter(item => item !== "analytics" || (analyticsEnabled && canViewStats)).filter(item => item !== "market" || (marketEnabled && canViewStats)).filter((item) => item !== "stats" || canViewStats).map((item) => (
              <button type="button" key={item} aria-current={section === item ? "page" : undefined}
                onClick={() => openSection(item)}
                className="role-nav-item">
                {titles[item]}
              </button>
            ))}
          </nav>
        </aside>
        <main id="astrologer-main" ref={main} tabIndex={-1} className="role-main min-w-0 px-4 pt-6 pb-10 sm:px-6 sm:pt-8 xl:px-8">
          <div className="role-page-heading">
            <h1>{titles[section]}</h1>
            {section === "review" || section === "profile" ? <p className={`mt-2 ${note}`}>{section === "review" ? t.reviewIntro : t.profileIntro}</p> : null}
          </div>
          {feedback ? <p role="status" className={`${sheet} mb-4 text-sm ${feedback.tone === "crimson" ? "text-[var(--kundali-crimson)]" : ""}`}>{feedback.message}</p> : null}
          {auth.status === "authenticated" && auth.user ? (
            section === "analytics" ? <Analytics key={auth.user.id} owner={auth.user.id} locale={locale} /> :
            section === "market" ? <Marketplace key={auth.user.id} owner={auth.user.id} role="astrologer" locale={locale} /> :
            section === "stats" ? (
              <PractitionerStatsPanel key={auth.user.id} userId={auth.user.id} locale={locale} t={t} signInLabel={labels.signInNavButton} />
            ) : section === "knowledge" ? (
              <ContributionWorkspace key={auth.user.id} actorId={auth.user.id} locale={locale} reviewId={navigation.origin?.owner === auth.user.id ? navigation.origin.id : undefined} />
            ) : (
              <AuthenticatedWorkspace key={`${auth.user.id}:${auth.user.role}`} user={auth.user} section={section} visit={navigation.visit} locale={locale} openSection={openSection} onStartContribution={startContribution} />
            )
          ) : auth.status === "checking" ? (
            <p className={sheet} role="status">{t.checking}</p>
          ) : auth.status === "unavailable" ? (
            <div className={sheet}><p role="alert" className={note}>{t.sessionUnavailable}</p><button type="button" onClick={() => void auth.retrySession()} className={`${button} mt-3`}>{labels.retrySessionButton}</button></div>
          ) : (
            <section className={sheet}>
              <h2 className={sectionTitle}>{t.signedOut}</h2>
              <p className={`mt-2 ${note}`}>{t.signedOutBody}</p>
              <div className="mt-4 flex flex-wrap gap-2"><Link href={signIn} className={primary}>{labels.signInNavButton}</Link><Link href="/register" className={button}>{labels.createAccountNavButton}</Link></div>
            </section>
          )}
        </main>
      </div>
      <footer className="border-t border-[var(--kundali-border)] bg-[var(--kundali-strip)] px-4 py-3 text-xs leading-relaxed text-[var(--kundali-muted)] sm:px-6">
        <p className="mx-auto max-w-[1552px]">{t.disclaimer}</p>
      </footer>
    </div>
  );
}

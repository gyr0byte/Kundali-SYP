"use client";

import { Analytics, analyticsEnabled } from "../Analytics";
import { Growth, growthEnabled } from "../Growth";
import { Marketplace, marketEnabled } from "../Marketplace";

import { Billing } from "../Billing";
import { AdminMembership } from "../Membership";
import Link from "next/link";
import { useRef, useState } from "react";
import { useDocumentLanguage } from "@/lib/i18n/useDocumentLanguage";
import { useAuthSession } from "@/components/auth/AuthSessionProvider";
import { WorkspaceAccountDisclosure } from "@/components/auth/WorkspaceAccountDisclosure";
import { OperationalHeader } from "@/components/design/OperationalHeader";
import { AdminDataView, adminButton, adminSheet, type AdminMessages, type AdminSection } from "./AdminDataView";
import { AdminKnowledgePanel } from "./AdminKnowledgePanel";
import { AdminReviewsPanel } from "./AdminReviewsPanel";
import { AdminCalculationQuality } from "./AdminCalculationQuality";
import { AdminAIQuality } from "./AdminAIQuality";
import { ReportCollection } from "../moderation/ReportCollection";
import { AutomatedSignals } from "./AdminQualityOperations";
import { ContributionWorkspace } from "@/components/contributions/ContributionWorkspace";
import contributionEn from "@/i18n/contribution.en.json";
import contributionNe from "@/i18n/contribution.ne.json";
import en from "@/i18n/admin.en.json";
import ne from "@/i18n/admin.ne.json";
import commonEn from "@/i18n/en.json";
import commonNe from "@/i18n/ne.json";
import type { LogoutOutcomeBanner } from "@/lib/auth/ui-helpers";
import type { Locale } from "@/lib/kundali/types";

const messages = { en, ne } satisfies Record<Locale, AdminMessages>;
const common = { en: commonEn.userWorkspace, ne: commonNe.userWorkspace };
const reviewCommon = { en: commonEn.reviewCommon, ne: commonNe.reviewCommon };
const sections = ["overview", "analytics", "growth", "users", "subscriptions", "billing", "market", "astrologers", "reviews", "knowledgeLibrary", "calculationQuality", "aiQuality", "moderation", "audit"] as const;
const signIn = "/login?redirect=%2Fadmin";

export function AdminWorkspace({ initialLocale = "en" }: { initialLocale?: Locale } = {}) {
  const auth = useAuthSession();
  const [locale, setLocale] = useState<Locale>(initialLocale);
  useDocumentLanguage(locale);
  const [feedback, setFeedback] = useState<LogoutOutcomeBanner | null>(null);
  return <AdminConsole key={`${auth.status}:${auth.user?.id}:${auth.user?.role}`}
    locale={locale} setLocale={setLocale} feedback={feedback} setFeedback={setFeedback} />;
}

function AdminConsole({ locale, setLocale, feedback, setFeedback }: {
  locale: Locale;
  setLocale: (locale: Locale) => void;
  feedback: LogoutOutcomeBanner | null;
  setFeedback: (feedback: LogoutOutcomeBanner) => void;
}) {
  const auth = useAuthSession();
  const [section, setSection] = useState<AdminSection | "subscriptions" | "billing" | "analytics" | "growth" | "market">("overview");
  const [knowledgeView, setKnowledgeView] = useState<"corpus" | "queue" | "accepted">("corpus");
  const [menuOpen, setMenuOpen] = useState(false);
  const [denied, setDenied] = useState<"expired" | "forbidden" | null>(null);
  const main = useRef<HTMLElement>(null);
  const t = messages[locale];
  const labels = common[locale];
  const admin = auth.status === "authenticated" && auth.user?.role === "admin" ? auth.user : null;
  const allowed = Boolean(admin && !denied);
  const title = allowed ? t[section] : t.title;
  const intro = t[`${section}Intro`];
  const contributionCopy = locale === "ne" ? contributionNe : contributionEn;

  function navigate(next: AdminSection | "subscriptions" | "billing" | "analytics" | "growth" | "market") {
    setSection(next);
    setMenuOpen(false);
    main.current?.focus();
  }

  return (
    <div lang={locale} data-heritage-surface="light" data-role="admin" className="role-workspace flex min-h-screen flex-col">
      <a href="#admin-main" className="sr-only focus:not-sr-only focus:absolute focus:z-40 focus:bg-white focus:px-4 focus:py-2">{t.skip}</a>
      <OperationalHeader
        locale={locale}
        setLocale={setLocale}
        languageLabel={t.language}
        roleLabel={t.title}
        account={auth.user ? <WorkspaceAccountDisclosure locale={locale} label={t.account} current="admin" onFeedback={setFeedback} /> : null}
      />
      <div className={`mx-auto grid w-full role-frame max-w-[1600px] flex-1 ${allowed ? "grid-rows-[auto_1fr] lg:grid-cols-[13rem_minmax(0,1fr)] lg:grid-rows-1" : ""}`}>
        {allowed ? (
          <aside className="role-navigation border-b border-[var(--kundali-border)] bg-[var(--kundali-strip)] px-4 py-2.5 lg:border-r lg:border-b-0 lg:px-5 lg:py-8">
            <button type="button" aria-expanded={menuOpen} aria-controls="admin-navigation" onClick={() => setMenuOpen((open) => !open)} className={`${adminButton} w-full justify-between gap-2 lg:hidden`}>
              {t.menu}<span aria-hidden="true">{menuOpen ? "−" : "+"}</span>
            </button>
            <nav id="admin-navigation" aria-label={t.navigation} className={menuOpen ? "mt-3" : "hidden lg:block"}>
              <p className="role-rail-title mb-2 px-3">{t.navigation}</p>
              {sections.filter(item=>item!=="growth" || growthEnabled).filter(item => item !== "analytics" || analyticsEnabled).filter(item => item !== "market" || marketEnabled).map((item) => (
                <button type="button" key={item} aria-current={section === item ? "page" : undefined}
                  onClick={() => navigate(item)}
                  className="role-nav-item">
                  {t[item]}
                </button>
              ))}
            </nav>
          </aside>
        ) : null}
        <main id="admin-main" ref={main} tabIndex={-1} className={`role-main w-full min-w-0 px-4 pt-6 pb-10 sm:px-6 sm:pt-8 xl:px-8 ${allowed ? "" : "mx-auto max-w-4xl"}`}>
          <div className="role-page-heading">
            <h1>{title}</h1>
            {allowed && intro ? <p className="mt-2 text-sm leading-relaxed text-[var(--kundali-muted)]">{intro}</p> : null}
          </div>
          {feedback ? <p role="status" className={`${adminSheet} mb-4 p-4 text-sm`}>{feedback.message}</p> : null}
          {allowed && admin ? (
            section === "growth" ? <Growth key={admin.id} owner={admin.id} locale={locale} admin /> : section === "analytics" ? <Analytics key={admin.id} owner={admin.id} locale={locale} navigate={navigate} /> :
            section === "market" ? <Marketplace key={admin.id} owner={admin.id} role="admin" locale={locale} /> :
            section === "billing" ? <Billing owner={admin.id} locale={locale} admin /> :
            section === "subscriptions" ? <AdminMembership owner={admin.id} locale={locale} /> :
            section === "moderation" ? (
              <section className={`${adminSheet} space-y-4 p-4 sm:p-6`}>
                <AutomatedSignals key={`${admin.id}:signals`} actorId={admin.id} locale={locale} />
                <ReportCollection key={admin.id} admin owner={admin.id} locale={locale} onDenied={setDenied} />
              </section>
            ) : section === "reviews" ? (
              <AdminReviewsPanel actorId={admin.id} locale={locale} t={t} common={reviewCommon[locale]} onDenied={setDenied} />
            ) : section === "knowledgeLibrary" ? (
              <div className="grid min-w-0 gap-4">
                <div className="flex flex-wrap gap-2">
                  {(["corpus", "queue", "accepted"] as const).map((view) => <button key={view} type="button" className={`${adminButton} aria-pressed:bg-[var(--kundali-strip)]`} aria-pressed={knowledgeView === view} onClick={() => setKnowledgeView(view)}>{view === "accepted" ? contributionCopy.candidates : contributionCopy[view]}</button>)}
                </div>
                {knowledgeView === "corpus" ? <AdminKnowledgePanel actorId={admin.id} locale={locale} onDenied={setDenied} /> :
                  <ContributionWorkspace key={`${admin.id}:${knowledgeView}`} actorId={admin.id} locale={locale} view={knowledgeView} />}
              </div>
            ) : section === "calculationQuality" ? (
              <AdminCalculationQuality actorId={admin.id} locale={locale} onDenied={setDenied} />
            ) : section === "aiQuality" ? (
              <AdminAIQuality key={admin.id} actorId={admin.id} locale={locale} onDenied={setDenied} />
            ) : <AdminDataView key={section} section={section} actorId={admin.id} locale={locale} t={t} onDenied={setDenied} />
          ) : (
            <section className={`${adminSheet} space-y-3 p-4 sm:p-6`}>
              {auth.status === "checking" ? <p role="status">{t.checking}</p> : null}
              {auth.status === "unavailable" ? (
                <><p role="alert">{t.sessionError}</p><button type="button" className={adminButton} onClick={() => void auth.retrySession()}>{t.retry}</button></>
              ) : null}
              {auth.status === "unauthenticated" || denied === "expired" ? (
                <><h2 className="text-lg font-semibold">{t.signedOut}</h2><p>{denied === "expired" ? t.expired : t.signedOutBody}</p><Link href={signIn} className={adminButton}>{labels.signInNavButton}</Link></>
              ) : null}
              {auth.status === "authenticated" && (denied === "forbidden" || !admin) ? (
                <><p role="alert">{t.forbidden}</p>{admin ? <button type="button" className={adminButton} onClick={() => { setDenied(null); navigate("overview"); }}>{t.retry}</button> : null}</>
              ) : null}
            </section>
          )}
        </main>
      </div>
    </div>
  );
}

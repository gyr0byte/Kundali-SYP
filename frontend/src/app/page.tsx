import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import { Suspense } from "react";
import { LandingHero } from "@/components/landing/LandingHero";
import { ChartExperience } from "@/components/landing/ChartExperience";
import { CalculationPipeline } from "@/components/landing/LandingDemos";
import { ChartTour, WorkspaceTour } from "@/components/landing/WorkspaceTour";
import { LandingTiming } from "@/components/landing/LandingTiming";
import { SectionEntrance } from "@/components/landing/LandingMotion";
import { DocumentLanguage } from "@/lib/i18n/useDocumentLanguage";
import { artwork, lagna, landingMessages, localizedRoute, signName } from "@/lib/landing/content";
import { SAMPLE_NORTH_LONDON_PROFILE } from "@/lib/kundali/sample-north-london";
import type { Locale } from "@/lib/kundali/types";
import "./landing.css";

type LocaleParams = Pick<PageProps<"/">, "searchParams">;

async function resolveLocale(searchParams: LocaleParams["searchParams"]): Promise<Locale> {
  return (await searchParams).lang === "ne" ? "ne" : "en";
}

function siteOrigin() {
  const deployment = process.env.VERCEL_PROJECT_PRODUCTION_URL;
  const configured = process.env.KUNDALI_SITE_URL || (deployment ? `https://${deployment}` : undefined);
  if (!configured) return undefined;
  try {
    const url = new URL(configured);
    if ((url.protocol === "https:" || url.protocol === "http:") && !url.username && !url.password) {
      return new URL(url.origin);
    }
  } catch {
    return undefined;
  }
}

export async function generateMetadata({ searchParams }: LocaleParams): Promise<Metadata> {
  const locale = await resolveLocale(searchParams);
  const { metaTitle: title, metaDescription: description, socialAlt } = landingMessages[locale];
  const metadataBase = siteOrigin();
  const canonical = localizedRoute("/", locale);
  return {
    metadataBase,
    title,
    description,
    alternates: { canonical, languages: { en: "/", ne: "/?lang=ne", "x-default": "/" } },
    openGraph: {
      type: "website",
      siteName: "Kundali",
      locale: locale === "ne" ? "ne_NP" : "en_GB",
      alternateLocale: locale === "ne" ? "en_GB" : "ne_NP",
      title,
      description,
      ...(metadataBase && {
        url: canonical,
        images: [{ url: "/brand/social.jpg", width: 1200, height: 630, alt: socialAlt }],
      }),
    },
  };
}

const sections = ["chart", "grahas", "method", "assistant"];

function Brand({ locale, compact = false }: { locale: Locale; compact?: boolean }) {
  return <a className="brand" href="#top" aria-label={landingMessages[locale].brand}>
    <Image className="brand-wordmark" src={`/brand/logo-${locale}-light.svg`} alt=""
      width={locale === "ne" ? 145 : 197} height={64} unoptimized loading={compact ? "eager" : "lazy"} />
    {compact && <Image className="brand-icon" src="/brand/symbol.svg" alt="" width={48} height={48} unoptimized loading="lazy" />}
  </a>;
}

function Header({ locale }: { locale: Locale }) {
  const t = landingMessages[locale];
  return <header className="site-header">
    <div className="width header-width">
      <Brand locale={locale} compact />
      <nav className="section-nav" aria-label={t.sections}>
        {sections.map((section, index) => <a key={section} href={`#${section}`}>{t.nav[index]}</a>)}
        <Link className="sample-nav" href={localizedRoute("/user", locale)} prefetch={false}>{t.sampleWorkspace}</Link>
      </nav>
      <div className="header-actions">
        <nav className="languages" aria-label={t.language}>
          <Link href="/" lang="en" hrefLang="en" aria-current={locale === "en" ? "page" : undefined} prefetch={false}>EN</Link>
          <Link href="/?lang=ne" lang="ne" hrefLang="ne" aria-current={locale === "ne" ? "page" : undefined} prefetch={false}>नेपाली</Link>
        </nav>
        <Link className="sign-in" href={localizedRoute("/login", locale)} prefetch={false}>{t.signIn}</Link>
        <Link className="nav-action register-nav" href={localizedRoute("/register", locale)} prefetch={false}>{t.create}</Link>
      </div>
    </div>
  </header>;
}

function Actions({ locale, hero = false }: { locale: Locale; hero?: boolean }) {
  const t = landingMessages[locale];
  return <>
    <Link className="gold-action" href={localizedRoute("/register", locale)} prefetch={false}>{t.create} <span aria-hidden="true">↗</span></Link>
    <Link className="hero-secondary" href={localizedRoute("/user", locale)} prefetch={false}>
      {hero ? t.heroSampleAction : t.sampleAction} <span aria-hidden="true">↗</span>
    </Link>
  </>;
}

function Introduction({ locale }: { locale: Locale }) {
  const t = landingMessages[locale];
  return <section className="introduction" id="birth-sky" aria-labelledby="birth-sky-title">
    <SectionEntrance className="width intro-grid">
      <div className="intro-plate" aria-hidden="true">
        <svg viewBox="0 0 230 230" fill="none" stroke="currentColor">
          <circle cx="115" cy="115" r="92" /><circle cx="115" cy="115" r="83" strokeDasharray="1 4" /><circle cx="115" cy="115" r="62" />
          <path d="M115 10v210M10 115h210M115 44 186 115 115 186 44 115ZM52 52l126 126m0-126L52 178" />
          <ellipse cx="115" cy="115" rx="103" ry="36" transform="rotate(-27 115 115)" />
          <circle cx="115" cy="115" r="12" /><circle cx="115" cy="115" r="5" fill="currentColor" /><circle cx="177" cy="115" r="4" fill="currentColor" />
        </svg>
      </div>
      <div><h2 id="birth-sky-title">{t.introTitle}</h2><p>{t.intro}</p><p>{t.intro2}</p>
        <a className="ink-link" href="#chart">{t.chart} <span aria-hidden="true">↓</span></a>
      </div>
      <dl className="intro-facts">
        <div><dt>{t.sampleDateLabel}</dt><dd><time dateTime={SAMPLE_NORTH_LONDON_PROFILE.date_ad ?? undefined}>{t.sampleDate}</time></dd></div>
        <div><dt>{t.inputLabels[0]}</dt><dd>{t.sampleLocation}</dd></div>
        <div><dt>{t.inputLabels[1]}</dt><dd>{signName(lagna.sign_index, locale)}</dd></div>
      </dl>
    </SectionEntrance>
  </section>;
}

function Editorial({ locale }: { locale: Locale }) {
  const t = landingMessages[locale];
  return <>
    <section className="tradition" id="tradition" aria-labelledby="tradition-title">
      <SectionEntrance className="width tradition-layout">
        <figure>
          <Image src={artwork + "/observatory-instrument.webp"} alt="" width={950} height={1187} unoptimized loading="lazy" />
          <figcaption>{t.traditionCaption}</figcaption>
        </figure>
        <div><p className="micro">{t.traditionContext}</p><h2 id="tradition-title">{t.traditionTitle}</h2>
          <p>{t.traditionIntro}</p><p>{t.traditionExtra}</p>
          <a className="ink-link" href="#method">{t.processTitle} <span aria-hidden="true">↗</span></a>
        </div>
      </SectionEntrance>
    </section>
    <section className="review" id="review" aria-labelledby="review-title">
      <div className="width review-layout">
        <div><h2 id="review-title">{t.reviewTitle}</h2><p>{t.reviewIntro}</p></div>
        <div><ol>{t.reviewSteps.map(label => <li key={label}>{label}</li>)}</ol><p>{t.reviewDetail}</p></div>
      </div>
    </section>
    <section className="privacy-faq" id="privacy" aria-labelledby="privacy-title">
      <div className="width safety-layout">
        <div><h2 id="privacy-title">{t.privacyTitle}</h2><p>{t.privacyIntro}</p><p>{t.framing}</p>
          <Link className="ink-link" href={localizedRoute("/privacy", locale)} prefetch={false}>
            {t.privacyLink} <span aria-hidden="true">↗</span>
          </Link>
        </div>
        <div><h2>{t.faq}</h2>{t.questions.map(([question, answer]) => <details key={question}><summary>{question}</summary><p>{answer}</p></details>)}</div>
      </div>
    </section>
  </>;
}

function Closing({ locale }: { locale: Locale }) {
  const t = landingMessages[locale];
  return <section className="closing" data-heritage-surface="dark" aria-labelledby="closing-title">
    <div className="width">
      <div className="closing-orbit" aria-hidden="true"><i /><i /><i /></div>
      <div className="closing-copy"><h2 id="closing-title">{t.closeTitle}</h2><p>{t.closeIntro}</p>
        <div className="hero-actions"><Actions locale={locale} /></div>
      </div>
    </div>
  </section>;
}

async function LocalizedLanding({ searchParams }: LocaleParams) {
  const locale = await resolveLocale(searchParams);
  const t = landingMessages[locale];
  return <div id="top" lang={locale} className="heritage-landing" data-heritage-surface="light">
    <link rel="preload" href="/fonts/noto-sans-devanagari-devanagari.woff2" as="font" type="font/woff2" crossOrigin="anonymous" />
    <DocumentLanguage locale={locale} />
    <a href="#main" className="skip">{t.skip}</a>
    <Header locale={locale} />
    <main id="main" tabIndex={-1}>
      <LandingHero locale={locale}><Actions locale={locale} hero /></LandingHero>
      <Introduction locale={locale} />
      <ChartExperience locale={locale}>
        <CalculationPipeline locale={locale} />
        <ChartTour locale={locale} />
        <LandingTiming locale={locale} />
      </ChartExperience>
      <WorkspaceTour locale={locale} />
      <Editorial locale={locale} />
      <Closing locale={locale} />
    </main>
    <footer className="site-footer">
      <div className="width"><Brand locale={locale} /><p>{t.sampleAccess}</p>
        <Link href={localizedRoute("/privacy", locale)} prefetch={false}>{t.privacyLink}</Link>
        <a href="#top">{t.top} <span aria-hidden="true">↑</span></a>
      </div>
    </footer>
  </div>;
}

export default function Home({ searchParams }: PageProps<"/">) {
  return <Suspense><LocalizedLanding searchParams={searchParams} /></Suspense>;
}

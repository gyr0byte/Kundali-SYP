import milanEn from "@/i18n/milan.en.json";
import milanNe from "@/i18n/milan.ne.json";
import { toDevanagariDigits } from "@/lib/reviews/format";
import Image from "next/image";
import type { Locale } from "@/lib/kundali/types";
import { landingMessages } from "@/lib/landing/content";

type Props = { locale: Locale };
const sizes = {
  chart: [1166, 682],
  milan: [1374, 328],
  calendar: [1166, 759],
  marketplace: [1440, 492],
  nepali: [358, 773],
};

function Preview({ name, locale }: Props & { name: keyof typeof sizes }) {
  const t = landingMessages[locale].tour;
  const [width, height] = sizes[name];
  const src = "/previews/" + name + ".webp";
  return <figure>
    <a href={src} target="_blank" rel="noopener">
      <Image src={src} alt={t.alt[name]} width={width} height={height} unoptimized loading="lazy" />
      <span>{t.enlarge} <span aria-hidden="true">↗</span></span>
    </a>
  </figure>;
}

// Transcribed from the approved approximate-time example in previews/milan.webp.
const contributions = [
  ["varna", "1/1"], ["vashya", "2/2"], ["tara", "1.5/3"], ["yoni", "1/4"],
  ["graha_maitri", "2/5"], ["gana", "5/6"], ["bhakoot", "0/7"], ["nadi", "8/8"],
] as const;

function MilanBreakdown({ locale }: Props) {
  const copy = locale === "ne" ? milanNe : milanEn;
  return <details className="kootas">
    <summary>{landingMessages[locale].tour.milan.breakdown}</summary>
    <ul>{contributions.map(([key, score]) =>
      <li key={key}>
        <strong>{copy.kootas[key]} · {locale === "ne" ? toDevanagariDigits(score) : score}</strong>
        <p>{copy.summary.explains[key]}</p>
      </li>
    )}</ul>
  </details>;
}

export function ChartTour({ locale }: Props) {
  const t = landingMessages[locale].tour;
  return <>
    <section className="tour night" id="analysis" data-heritage-surface="dark" aria-labelledby="analysis-title">
      <div className="width spread">
        <div>
          <p className="micro">{t.analysis.label}</p>
          <h2 id="analysis-title">{t.analysis.title}</h2>
          <p>{t.analysis.body}</p>
          <ul className="divisions">{t.analysis.views.map(view => <li key={view}>{view}</li>)}</ul>
        </div>
        <Preview name="chart" locale={locale} />
      </div>
    </section>
    <section className="tour" id="milan" aria-labelledby="milan-title">
      <div className="width">
        <div className="spread">
          <div><p className="micro">{t.milan.label}</p><h2 id="milan-title">{t.milan.title}</h2></div>
          <div><p>{t.milan.body}</p><p>{t.milan.time}</p></div>
        </div>
        <Preview name="milan" locale={locale} />
        <MilanBreakdown locale={locale} />
        <p className="qualification">{landingMessages[locale].framing}</p>
      </div>
    </section>
    <section className="tour almanac" id="calendar" aria-labelledby="calendar-title">
      <div className="width spread">
        <div>
          <p className="micro">{t.calendar.label}</p>
          <h2 id="calendar-title">{t.calendar.title}</h2>
          <p>{t.calendar.body}</p><p>{t.calendar.events}</p>
        </div>
        <Preview name="calendar" locale={locale} />
      </div>
    </section>
  </>;
}

export function WorkspaceTour({ locale }: Props) {
  const t = landingMessages[locale].tour;
  return <>
    <section className="tour" id="marketplace" aria-labelledby="marketplace-title">
      <div className="width">
        <div className="spread">
          <div><p className="micro">{t.market.label}</p><h2 id="marketplace-title">{t.market.title}</h2></div>
          <div><p>{t.market.body}</p><p>{t.market.consent}</p></div>
        </div>
        <Preview name="marketplace" locale={locale} />
      </div>
    </section>
    <section className="tour night" id="membership" data-heritage-surface="dark" aria-labelledby="membership-title">
      <div className="width">
        <p className="micro">{t.plans.label}</p>
        <h2 id="membership-title">{t.plans.title}</h2>
        <p>{t.plans.note}</p>
        <dl>{t.plans.rows.map(([name, price, details]) =>
          <div key={name}><dt>{name}</dt><dd>{price}</dd><dd>{details}</dd></div>
        )}</dl>
      </div>
    </section>
    <section className="tour portable" id="reports" aria-labelledby="reports-title">
      <div className="width spread">
        <div>
          <p className="micro">{t.reports.label}</p>
          <h2 id="reports-title">{t.reports.title}</h2>
          <p>{t.reports.body}</p><p>{t.reports.install}</p>
        </div>
        <Preview name="nepali" locale={locale} />
      </div>
    </section>
  </>;
}

import Image from "next/image";
import type { ReactNode } from "react";
import { PLANET_LABELS } from "@/lib/kundali/constants";
import type { Locale } from "@/lib/kundali/types";
import { artwork, ephemerisName, grahaName, landingMessages, moon, placements, sample, signName } from "@/lib/landing/content";
import { HeroEntrance } from "./LandingMotion";

// Compact diagram for the editorial plate. Placements and the highlighted house
// come from the same synthetic snapshot used by the interactive workspace chart.
const houses = [
  ["160,8 236,84 160,160 84,84", 160, 88], ["8,8 160,8 84,84", 84, 32], ["8,8 84,84 8,160", 43, 79],
  ["8,160 84,84 160,160 84,236", 85, 149], ["8,160 84,236 8,312", 43, 234], ["8,312 84,236 160,312", 86, 280],
  ["160,160 236,236 160,312 84,236", 160, 230], ["160,312 236,236 312,312", 235, 280], ["236,236 312,160 312,312", 279, 234],
  ["160,160 236,84 312,160 236,236", 235, 149], ["236,84 312,8 312,160", 279, 79], ["160,8 312,8 236,84", 236, 32],
] as const;
const ticks = Array.from({ length: 72 }, (_, index) => ({ angle: index * 5, length: index % 6 === 0 ? 9 : 3 }));

function ChartPlate({ locale }: { locale: Locale }) {
  const t = landingMessages[locale];
  const glyph = locale === "ne" ? "glyphNe" : "glyphEn";
  return <div className="hero-plate" aria-hidden="true">
    <Image src={artwork + "/meridian.svg"} alt="" width={540} height={490} unoptimized loading="eager" />
    <svg viewBox="0 0 540 490">
      <g className="hero-plate-ticks">
        {ticks.map(({ angle, length }) => <line key={angle} x1="270" y1="38" x2="270" y2={38 + length}
          transform={`rotate(${angle} 270 247)`} />)}
      </g>
      <g className="hero-orbit-marker"><circle cx="270" cy="38" r="3" /><circle cx="270" cy="38" r="7" /></g>
      <svg className="hero-chart-map" x="132" y="109" width="276" height="276" viewBox="0 0 320 320">
        {houses.map(([points], index) =>
          <polygon key={points} points={points} data-highlight={index + 1 === moon.house} />)}
        {houses.map(([points, x, y], index) => {
          const house = index + 1;
          const labels = placements.filter(fact => fact.house === house).map(fact => PLANET_LABELS[fact.planet][glyph]);
          return <g key={points}>
            <text x={x} y={y} className="hero-chart-house">{house}</text>
            <text x={x} y={y + 15}>{house === 1 ? t.lagna : labels.join(" · ")}</text>
          </g>;
        })}
      </svg>
    </svg>
  </div>;
}

export function LandingHero({ locale, children }: { locale: Locale; children: ReactNode }) {
  const t = landingMessages[locale];
  return <section className="hero" data-heritage-surface="dark" aria-labelledby="hero-title">
    <div className="hero-scenery" aria-hidden="true">
      <picture>
        <source media="(max-width: 680px)" srcSet={artwork + "/ringed-world-850.webp"} width={850} height={478} />
        {/* The art is already optimized and picture selects a single file before fetch. */}
        <img src={artwork + "/ringed-world-1672.webp"} fetchPriority="high" alt="" width={1672} height={941} />
      </picture>
      <div className="hero-atmosphere" />
      <div className="hero-shadow" />
    </div>
    <div className="width hero-inside">
      <div className="hero-main">
        <HeroEntrance category={t.category} title={t.h1a} accent={t.h1b} intro={t.hero}>{children}</HeroEntrance>
      </div>
      <figure className="hero-instrument">
        <ChartPlate locale={locale} />
        <figcaption className="hero-proof">
          <span className="hero-proof-label">{t.heroSample} · {t.formats[0]}</span>
          <div className="hero-proof-line">
            <span className="hero-proof-placement"><span aria-hidden="true">☽</span>{" "}
              {grahaName(moon.planet, locale)} <strong>{signName(moon.sign_index, locale)} {moon.degree.toFixed(2)}°</strong>
            </span>
            <span className="hero-proof-source">{ephemerisName(sample.metadata.ephemeris_source, locale)}</span>
          </div>
        </figcaption>
      </figure>
      <div className="hero-baseline"><span>{t.heroBaseline}</span><span>{t.visual}</span></div>
    </div>
  </section>;
}

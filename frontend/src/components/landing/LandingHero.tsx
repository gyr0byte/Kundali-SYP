import type { ReactNode } from "react";
import type { Locale } from "@/lib/kundali/types";
import { artwork, landingMessages } from "@/lib/landing/content";
import { HeroEntrance } from "./LandingMotion";
import { HeroSaturn } from "./HeroSaturn";

export function LandingHero({ locale, children }: { locale: Locale; children: ReactNode }) {
  const t = landingMessages[locale];
  return <section className="hero" aria-labelledby="hero-title">
    <div className="width hero-inside">
      <div className="hero-main">
        <HeroEntrance category={t.category} title={t.h1a} accent={t.h1b} intro={t.hero}>{children}</HeroEntrance>
      </div>
    </div>
    <figure className="hero-illustration">
      <div className="hero-scene">
        <HeroSaturn source={`${artwork}/saturn-transparent.webm`} labels={t.saturnMotion}
          poster={<picture className="hero-planet-image">
            <source media="(max-width: 680px)" srcSet={`${artwork}/saturn-static-648.webp`} width={648} height={286} />
            <img src={`${artwork}/saturn-static.webp`} alt="" width={1328} height={586} />
          </picture>}
        />
        <picture className="hero-sage hero-sage-image">
          <source media="(max-width: 680px)" srcSet={`${artwork}/sage-600.webp`} width={600} height={471} />
          <img src={`${artwork}/sage-1056.webp`} alt="" width={1056} height={829} fetchPriority="high" />
        </picture>
      </div>
      <figcaption className="hero-art-credit">{t.visual}</figcaption>
    </figure>
  </section>;
}

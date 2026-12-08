"use client";

import Image from "next/image";
import { useState, type CSSProperties, type ReactNode } from "react";
import { button as MotionButton } from "motion/react-m";
import { HeritageMotionProvider, useHeritageMotion } from "@/components/design/HeritageMotionProvider";
import { KundaliSvgChart } from "@/components/user/KundaliSvgChart";
import { formatDegreeInSign } from "@/lib/kundali/chart-helpers";
import { NAKSHATRA_NE } from "@/lib/kundali/constants";
import type { ChartStyle, Locale } from "@/lib/kundali/types";
import { artwork, ephemerisName, grahaGlyphs, grahaName, grahas, lagna, landingMessages, moon, placements, sample, signName } from "@/lib/landing/content";
import { AssistantDemo } from "./LandingDemos";
import { MotionPanel } from "./LandingMotion";

function PlanetArt({ planet }: { planet: string }) {
  const index = grahas.findIndex(name => name === planet);
  const node = planet === "Rahu" || planet === "Ketu";
  const style = node ? undefined : {
    "--tile-x": `-${index % 4 * 100}%`,
    "--tile-y": index >= 4 ? "-100%" : "0%",
  } as CSSProperties;
  return <span className="atlas-image" data-node={node || undefined} style={style} aria-hidden="true">
    <Image src={artwork + "/" + (node ? planet.toLowerCase() + "-node.svg" : "navagraha-atlas.webp")} alt=""
      width={node ? 240 : 1500} height={node ? 240 : 750} unoptimized loading="lazy" fetchPriority="low" />
  </span>;
}

function Atlas({ locale, onChart }: { locale: Locale; onChart: (planet: string) => void }) {
  const t = landingMessages[locale];
  const [index, setIndex] = useState(1);
  const current = grahas[index];
  const press = useHeritageMotion("buttonFeedback");
  return <section id="grahas" className="atlas" data-heritage-surface="dark" aria-labelledby="grahas-title">
    <div className="width">
      <div className="atlas-head"><h2 id="grahas-title">{t.atlasTitle}</h2><p>{t.atlasIntro}</p></div>
      <div className="atlas-stage">
        <div className="planet-plate">
          <span className="plate-orbit" aria-hidden="true" /><span className="plate-orbit inner" aria-hidden="true" />
          <MotionPanel key={current} pattern="planetarySelection" className="planet-image-layer">
            <PlanetArt planet={current} />
          </MotionPanel>
          <span className="art-credit">{t.surface}</span>
        </div>
        <div className="atlas-story">
          <span className="graha-glyph" aria-hidden="true">{grahaGlyphs[index]}</span>
          <h3 aria-live="polite">{grahaName(current, locale)}</h3>
          <dl>
            <div><dt>{t.astro}</dt><dd>{t.bodies[index][0]}</dd></div>
            <div><dt>{t.tradition}</dt><dd>{t.bodies[index][1]}</dd></div>
          </dl>
          <a href="#chart" className="atlas-link" onClick={() => onChart(current)}>{t.atlasLink} <span aria-hidden="true">↗</span></a>
        </div>
      </div>
      <div className="atlas-strip" role="group" aria-label={t.atlasLabel}>
        {grahas.map((planet, row) => <MotionButton type="button" key={planet} {...press} aria-pressed={row === index}
          onClick={() => setIndex(row)}><PlanetArt planet={planet} /><span>{grahaName(planet, locale)}</span></MotionButton>)}
      </div>
    </div>
  </section>;
}

const rows = [lagna, ...placements];

function ChartLab({ locale, selected, onSelect }: {
  locale: Locale;
  selected: string | null;
  onSelect: (id: string | null) => void;
}) {
  const t = landingMessages[locale];
  const [style, setStyle] = useState<ChartStyle>("north");
  const fact = rows.find(({ id }) => id === selected);
  const placement = fact?.type === "placement" ? fact : null;
  const house = placement?.house ?? 1;
  const body = placement ? grahaName(placement.planet, locale) : t.lagna;
  const positions = placements.filter(item => item.house === house);
  return <section className="chart-zone" data-heritage-surface="dark" id="chart" tabIndex={-1} aria-labelledby="chart-title">
    <div className="width">
      <div className="section-lead" id="chart-moon" tabIndex={-1}><h2 id="chart-title">{t.chartHeading}</h2><p>{t.chartIntro}</p></div>
      <div className="chart-instrument">
        <div className="drawing-column">
          <div className="chart-controls" role="group" aria-label={t.chartFormat}>
            {(["north", "south"] as const).map((format, index) =>
              <button key={format} type="button" aria-pressed={style === format} onClick={() => setStyle(format)}>{t.formats[index]}</button>)}
          </div>
          <div className="chart-field">
            <div className="chart-ruler" aria-hidden="true" />
            <KundaliSvgChart chart={sample} chartStyle={style} locale={locale} unknownTimeMode={false} unavailableReason={null}
              highlightedFactId={selected} onSelectFact={onSelect} labels={{
                chartTitle: t.chart, northLabel: t.formats[0], southLabel: t.formats[1], houseWord: t.house,
                lagnaShort: t.lagna, unknownTimeNoticeTitle: t.exact, unknownTimeNoticeBody: "", unavailableTitle: t.houseEmpty,
              }}
            />
          </div>
          <div className="chart-names" role="group" aria-label={t.atlasLabel}>
            {grahas.map((name, index) => {
              const match = placements.find(item => item.planet === name);
              if (!match) return null;
              return <button type="button" key={name} aria-pressed={match.id === selected} onClick={() => onSelect(match.id)}>
                <span aria-hidden="true">{grahaGlyphs[index]}</span>{grahaName(name, locale)}
              </button>;
            })}
          </div>
        </div>
        <aside className="fact-inspector" aria-label={t.fact}>
          <p className="micro">{t.synthetic}{fact && <> <span> / </span> {t.house} {house}</>}</p>
          {fact ? <MotionPanel key={fact.id} pattern="chartHighlight" className="selected-body">
            {placement && <div className="selected-planet"><PlanetArt planet={placement.planet} /></div>}
            <h3>{body}</h3>
            <p className="fact-degrees"><span>{signName(fact.sign_index, locale)}</span> {formatDegreeInSign(fact.degree)}</p>
            <dl className="fact-grid">
              <div><dt>{t.longitude}</dt><dd>{fact.longitude.toFixed(2)}°</dd></div>
              {placement && <div><dt>{t.motion}</dt><dd>{placement.retrograde ? t.retrograde : t.direct}</dd></div>}
              <div><dt>{t.nakshatra}</dt><dd>{locale === "ne" ? NAKSHATRA_NE[fact.nakshatra] ?? fact.nakshatra : fact.nakshatra} · {t.pada} {fact.pada}</dd></div>
              <div><dt>{t.fact}</dt><dd><code>{fact.id}</code></dd></div>
            </dl>
            {positions.length > 1 && <div className="house-peers">
              {positions.map(item => <button type="button" key={item.id} aria-pressed={item.id === selected}
                onClick={() => onSelect(item.id)}>{grahaName(item.planet, locale)}</button>)}
            </div>}
          </MotionPanel> : <p className="empty-fact">{t.noPlacementSelected}</p>}
          <p className="offscreen" role="status">
            {fact ? `${t.house} ${house} · ${body} · ${formatDegreeInSign(fact.degree)}` : t.noPlacementSelected}
          </p>
        </aside>
      </div>
      <details className="chart-details">
        <summary>{t.table}</summary>
        <table>
          <caption className="offscreen">{t.placements}</caption>
          <thead><tr>{[t.graha, t.sign, t.degree, t.house].map(label => <th key={label} scope="col">{label}</th>)}</tr></thead>
          <tbody>{rows.map(item =>
            <tr key={item.id} data-current={item.id === selected}>
              <th scope="row"><button type="button" aria-pressed={item.id === selected} onClick={() => onSelect(item.id)}>
                {item.type === "placement" ? grahaName(item.planet, locale) : t.lagna}
              </button></th>
              <td>{signName(item.sign_index, locale)}</td><td>{formatDegreeInSign(item.degree)}</td>
              <td>{item.type === "placement" ? item.house : 1}</td>
            </tr>
          )}</tbody>
        </table>
      </details>
      <details className="chart-details"><summary>{t.details}</summary><p>{t.convention} · {ephemerisName(sample.metadata.ephemeris_source, locale)} · {t.exact}</p></details>
      <p className="honest">{t.framing}</p>
    </div>
  </section>;
}

export function ChartExperience({ locale, children }: { locale: Locale; children: ReactNode }) {
  const [selected, setSelected] = useState<string | null>(moon.id);

  function inspectPlanet(planet: string) {
    const fact = placements.find(item => item.planet === planet);
    if (fact) setSelected(fact.id);
  }

  return <>
    <HeritageMotionProvider>
      <Atlas locale={locale} onChart={inspectPlanet} />
      <ChartLab locale={locale} selected={selected} onSelect={setSelected} />
    </HeritageMotionProvider>
    {children}
    <AssistantDemo locale={locale} onMoon={() => setSelected(moon.id)} />
  </>;
}

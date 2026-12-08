"use client";

import Image from "next/image";
import type { CSSProperties } from "react";
import { div as MotionDiv } from "motion/react-m";
import { HeritageMotionProvider, useHeritageMotion } from "@/components/design/HeritageMotionProvider";
import { formatDegreeInSign } from "@/lib/kundali/chart-helpers";
import { NAKSHATRA_NE, PLANET_LABELS, ZODIAC_SIGNS } from "@/lib/kundali/constants";
import type { ChartFactLagna, ChartFactPlacement, Locale } from "@/lib/kundali/types";

const atlasOrder = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"];
const artwork = "/art/celestial-heritage/";

function GrahaArtwork({ planet }: { planet: string }) {
  const motion = useHeritageMotion("planetarySelection");
  const tile = atlasOrder.indexOf(planet);
  const node = planet === "Rahu" || planet === "Ketu";
  if (tile < 0 && !node) return null;
  const position = {
    "--tile-x": tile % 4 === 0 ? "0%" : `-${(tile % 4) * 100}%`,
    "--tile-y": tile < 4 ? "0%" : "-100%",
  } as CSSProperties;
  return <MotionDiv {...motion} className="workspace-graha-art" style={position} data-node={node || undefined} aria-hidden="true">
    <Image src={artwork + (node ? `${planet.toLowerCase()}-node.svg` : "navagraha-atlas.webp")}
      width={node ? 240 : 1500} height={node ? 240 : 750} loading="lazy" fetchPriority="low" unoptimized alt="" />
  </MotionDiv>;
}

type PlacementLabels = {
  selectedFactLabel: string;
  placementPrompt: string;
  placementArtwork: string;
  lagnaName: string;
  houseWord: string;
  placementLongitude: string;
  colMotion: string;
  directLabel: string;
  retrogradeLabel: string;
  colNakshatra: string;
  padaWord: string;
  colFactId: string;
  clearSelection: string;
};

export function WorkspacePlacement({ fact, locale, labels, provenance, onClear }: {
  fact: ChartFactLagna | ChartFactPlacement | null;
  locale: Locale;
  labels: PlacementLabels;
  provenance: string;
  onClear: () => void;
}) {
  const placement = fact?.type === "placement" ? fact : null;
  const body = placement
    ? (locale === "ne" ? PLANET_LABELS[placement.planet]?.ne ?? placement.planet : placement.planet)
    : labels.lagnaName;
  const sign = fact ? (locale === "ne" ? ZODIAC_SIGNS[fact.sign_index]?.ne : fact.sign) : null;
  const mansion = fact ? (locale === "ne" ? NAKSHATRA_NE[fact.nakshatra] ?? fact.nakshatra : fact.nakshatra) : null;
  return <div className="workspace-placement">
    <p className="workspace-instrument-label">{labels.selectedFactLabel}
      {placement && <> <span aria-hidden="true">/</span> {labels.houseWord} {placement.house}</>}
    </p>
    <p className="sr-only" role="status">{fact ? `${body} · ${sign} ${formatDegreeInSign(fact.degree)}` : labels.placementPrompt}</p>
    {fact ? <>
      {placement && <figure className="workspace-planet">
        <HeritageMotionProvider><GrahaArtwork key={placement.planet} planet={placement.planet} /></HeritageMotionProvider>
        <figcaption>{labels.placementArtwork}</figcaption>
      </figure>}
      <h3 className="workspace-planet-name">{body}</h3>
      <p className="workspace-placement-coordinate tabular-data">{sign} <strong>{formatDegreeInSign(fact.degree)}</strong></p>
      <dl className="workspace-placement-values">
        <div><dt>{labels.placementLongitude}</dt><dd className="tabular-data">{fact.longitude.toFixed(4)}°</dd></div>
        {placement && <div><dt>{labels.colMotion}</dt><dd>{placement.retrograde ? labels.retrogradeLabel : labels.directLabel}</dd></div>}
        <div><dt>{labels.colNakshatra}</dt><dd>{mansion} · {labels.padaWord} {fact.pada}</dd></div>
        <div><dt>{labels.colFactId}</dt><dd><code>{fact.id}</code></dd></div>
      </dl>
      <p className="workspace-placement-source">{provenance}</p>
      <button type="button" onClick={onClear} className="workspace-clear-placement">{labels.clearSelection}</button>
    </> : <>
      <div className="workspace-placement-empty" aria-hidden="true"><span /></div>
      <p className="workspace-placement-source">{labels.placementPrompt}</p>
    </>}
  </div>;
}

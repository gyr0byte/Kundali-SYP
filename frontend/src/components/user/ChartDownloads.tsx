"use client";

import { useEffect, useRef, useState, type RefObject } from "react";
import { encodeCanvas, renderChartImage, renderChartPdf } from "@/lib/kundali/chart-download";
import { getLagnaFact, getPlacementFacts } from "@/lib/kundali/chart-helpers";
import { NAKSHATRA_NE, PLANET_LABELS, ZODIAC_SIGNS } from "@/lib/kundali/constants";
import type { ChartFacts, ChartStyle, Locale } from "@/lib/kundali/types";
import en from "@/i18n/chart-export.en.json";
import ne from "@/i18n/chart-export.ne.json";
import workspaceEn from "@/i18n/en.json";
import workspaceNe from "@/i18n/ne.json";
import { dignityMessages } from "./PlanetaryTable";
import type { DignityView } from "./useSnapshotDignity";

const copy = { en, ne };
const workspace = { en: workspaceEn.userWorkspace, ne: workspaceNe.userWorkspace };
const button = "min-h-11 rounded border border-[var(--kundali-border)] px-3 py-1.5 text-sm font-semibold disabled:opacity-50";

export function ChartDownloads({ chart, chartRoot, style, locale, certainty, historical, dignity }: {
  chart: ChartFacts;
  chartRoot: RefObject<HTMLDivElement | null>;
  style: ChartStyle;
  locale: Locale;
  certainty: "exact" | "approximate";
  historical: boolean;
  dignity?: DignityView;
}) {
  const t = copy[locale];
  const labels = workspace[locale];
  const request = useRef<AbortController | null>(null);
  const [status, setStatus] = useState<"idle" | "preparing" | "cancelled" | "done" | "retry">("idle");
  useEffect(() => () => request.current?.abort(), []);

  async function download(format: "png" | "pdf") {
    if (request.current) return;
    const source = chartRoot.current?.querySelector<SVGSVGElement>("svg.chart-selection");
    if (!source) {
      setStatus("retry");
      return;
    }
    const active = new AbortController();
    request.current = active;
    setStatus("preparing");
    try {
      const image = await renderChartImage(source, active.signal);
      let blob: Blob;
      if (format === "png") {
        blob = await encodeCanvas(image, "image/png");
      } else {
        const d = dignityMessages[locale];
        const placements = getPlacementFacts(chart);
        const lagna = getLagnaFact(chart);
        const rows = [...(lagna ? [lagna] : []), ...placements].map(fact => {
          const isLagna = fact.type === "lagna";
          const dignityItem = !isLagna && dignity?.phase === "ready"
            ? dignity.value.placements.find(row => row.planet === fact.planet) : null;
          return [
            isLagna ? labels.lagnaName : PLANET_LABELS[fact.planet]?.[locale] ?? fact.planet,
            ZODIAC_SIGNS[fact.sign_index]?.[locale] ?? fact.sign,
            `${fact.degree}°`,
            String(isLagna ? 1 : fact.house),
            `${locale === "ne" ? NAKSHATRA_NE[fact.nakshatra] ?? fact.nakshatra : fact.nakshatra} · ${fact.pada}`,
            dignityItem?.classification ? d.labels[dignityItem.classification] : t.unavailable,
          ];
        });
        blob = await renderChartPdf(image, {
          brand: t.brand,
          title: `${labels.chartSectionTitle} · ${style === "north" ? labels.northLabel : labels.southLabel}`,
          metadata: [
            `${historical ? t.historical : t.current} · ${certainty === "exact" ? labels.timeExact : labels.timeApproximate}`,
            `${chart.settings.ayanamsha} · ${chart.settings.node_type} · ${chart.settings.house_system} · ${t.dashaYear} ${chart.settings.year_days}`,
            `${t.provenance} · ${chart.engine_version} · ${chart.metadata.ephemeris_source}`,
            ...(dignity?.phase === "ready" ? [d.rule] : []),
          ],
          columns: [labels.colBody, labels.colSign, labels.colDegree, labels.colHouse, labels.colNakshatra, d.title],
          rows,
          font: getComputedStyle(source).fontFamily,
        }, active.signal);
      }
      active.signal.throwIfAborted();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      try {
        link.href = url;
        link.download = `kundali-chart-${style}.${format}`;
        document.body.append(link);
        link.click();
        setStatus("done");
      } finally {
        link.remove();
        setTimeout(() => URL.revokeObjectURL(url), 2000);
      }
    } catch {
      if (!active.signal.aborted) setStatus("retry");
    } finally {
      if (request.current === active) request.current = null;
    }
  }

  return <section className="space-y-2 rounded border border-[var(--kundali-border)] p-3" aria-label={t.title}>
    <p className="text-sm text-[var(--kundali-muted)]">{t.scope}</p>
    <div className="flex flex-wrap gap-2">
      <button type="button" className={button} disabled={status === "preparing"} onClick={() => void download("png")}>{t.png}</button>
      <button type="button" className={button} disabled={status === "preparing"} onClick={() => void download("pdf")}>{t.pdf}</button>
      {status === "preparing" && <button type="button" className={button} onClick={() => {
        request.current?.abort(); request.current = null; setStatus("cancelled");
      }}>{t.cancel}</button>}
    </div>
    {status !== "idle" && <p role={status === "retry" ? "alert" : "status"} className="text-sm">{t[status]}</p>}
  </section>;
}

import { apiRequest, type ApiClientConfig } from "./client.ts";
import type { ChartCalculationResponse } from "../kundali/types.ts";

const ids = ["gajakesari", "budhaditya", "ruchaka", "bhadra", "hamsa", "malavya", "shasha", "chandra_mangala"] as const;

export type Result = {
  positions: number[];
  rule: { id: typeof ids[number] | "manglik"; source: string; methodology: string };
  status: "detected" | "not_detected" | "ambiguous" | "unavailable";
  evidence: { planet: string; fact_id: string; candidate_signs: number[] }[];
  reason: "approximate_time" | "unknown_time" | "sign_boundary" | "missing_placement" | "invalid_placement" | null;
};

export type Report = {
  snapshot_id: string;
  chart_id: string;
  time_certainty: ChartCalculationResponse["time_certainty"];
  results: Result[];
  manglik: Result;
};

export async function readYogas(config: ApiClientConfig, snapshotId: string, source: ChartCalculationResponse, signal: AbortSignal) {
  const certainty = source.time_certainty;
  const chartId = source.time_certainty === "unknown" ? source.moon.chart_id : source.chart.chart_id;
  const report = await readFormations(config, snapshotId, signal);
  if (report.chart_id !== chartId || report.time_certainty !== certainty) throw new Error("Unexpected chart");
  return report;
}

export async function readFormations(config: ApiClientConfig, snapshotId: string, signal: AbortSignal) {
  const report = await apiRequest<Report>(`/charts/${encodeURIComponent(snapshotId)}/yogas`, { config, signal });
  const mars = report.manglik;
  if (report.snapshot_id !== snapshotId || report.results.length !== ids.length ||
      !["unknown", "approximate", "exact"].includes(report.time_certainty) ||
      (report.time_certainty === "unknown" && mars.reason !== "unknown_time") ||
      (mars.status === "unavailable" ? !mars.reason || mars.evidence.length !== 0 :
        mars.evidence.length !== 2 || mars.evidence[0].fact_id !== "f_lagna" ||
        mars.evidence[1].fact_id !== "f_mars" || !mars.positions.length) ||
      report.manglik.rule.id !== "manglik" || report.manglik.rule.methodology !== "manglik-lagna-v1" ||
      report.results.some((r, i) => r.rule.methodology !== (i < 2 ? "natal-d1-v1" : "natal-d1-v2") ||
        r.rule.id !== ids[i] ||
        !Array.isArray(r.evidence))) throw new Error("Unexpected natal Yoga report");
  return report;
}

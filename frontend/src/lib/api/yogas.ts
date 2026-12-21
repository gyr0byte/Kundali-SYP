import { apiRequest, type ApiClientConfig } from "./client.ts";
import type { ChartCalculationResponse } from "../kundali/types.ts";

type Result = {
  rule: { id: "gajakesari" | "budhaditya"; source: string; methodology: string };
  status: "detected" | "not_detected" | "ambiguous" | "unavailable";
  evidence: { planet: string; fact_id: string; candidate_signs: number[] }[];
  reason: "approximate_time" | "unknown_time" | "sign_boundary" | "missing_placement" | "invalid_placement" | null;
};

export type Report = {
  snapshot_id: string;
  chart_id: string;
  time_certainty: ChartCalculationResponse["time_certainty"];
  results: Result[];
};

export async function readYogas(config: ApiClientConfig, snapshotId: string, source: ChartCalculationResponse, signal: AbortSignal) {
  const certainty = source.time_certainty;
  const chartId = source.time_certainty === "unknown" ? source.moon.chart_id : source.chart.chart_id;
  const report = await apiRequest<Report>(`/charts/${encodeURIComponent(snapshotId)}/yogas`, { config, signal });
  if (report.snapshot_id !== snapshotId || report.chart_id !== chartId ||
      report.time_certainty !== certainty || report.results.length !== 2 ||
      report.results.some((r, i) => r.rule.methodology !== "natal-d1-v1" ||
        r.rule.id !== (i === 0 ? "gajakesari" : "budhaditya") ||
        !Array.isArray(r.evidence))) throw new Error("Unexpected natal Yoga report");
  return report;
}

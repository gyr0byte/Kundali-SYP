import { divisionBodies, divisionMethods, type Division, type DivisionalChart } from "../kundali/divisional.ts";
import type { ChartCalculationResponse } from "../kundali/types.ts";
import { ApiClientError, apiRequest, type ApiClientConfig } from "./client.ts";

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);
const isSign = (value: unknown): value is number =>
  typeof value === "number" && Number.isInteger(value) && value >= 0 && value < 12;
const maxBoundaryDistance: Record<Division, number> = { d2: 7.5, d3: 5, d7: 15 / 7, d9: 5 / 3, d10: 3 / 2, d12: 1.25 };

function validPosition(
  value: unknown, certainty: ChartCalculationResponse["time_certainty"], division: Division,
): boolean {
  if (!isRecord(value) || !Array.isArray(value.possible_signs) ||
      !value.possible_signs.every(isSign) ||
      new Set(value.possible_signs).size !== value.possible_signs.length) return false;

  const { possible_signs: signs, sign_index: index, status, reason, natal_boundary_distance_degrees: distance } = value;
  const expectedStatus = certainty === "exact" ? "established" : "conditional";
  if (status === "unavailable") {
    return index === null && signs.length === 0 && distance === null && (certainty === "unknown"
      ? reason === "moon_window_unavailable"
      : reason === "missing_geometry" || reason === "unsupported_precision");
  }
  if (certainty === "unknown") {
    if (distance !== null) return false;
  } else if (!Array.isArray(distance) || distance.length !== 2 ||
      !distance.every(n => typeof n === "number" && Number.isFinite(n) && n >= 0 && n <= maxBoundaryDistance[division]) ||
      distance[0] > distance[1]) {
    return false;
  }
  if (status === "uncertain") {
    return index === null && signs.length > 1 &&
      reason === (certainty === "unknown" ? "moon_window_uncertain" : "rounded_boundary");
  }
  if (certainty === "unknown" && (division === "d10" || division === "d12")) return false;
  return status === expectedStatus && isSign(index) && signs.length === 1 && signs[0] === index && reason === null;
}

export function isSavedDivision(
  value: unknown, id: string, division: Division, source: ChartCalculationResponse,
): value is DivisionalChart {
  if (!isRecord(value) || value.snapshot_id !== id || value.division !== division ||
      value.method !== divisionMethods[division] || value.house_system !== "whole_sign" ||
      value.time_certainty !== source.time_certainty || typeof value.is_current_profile_revision !== "boolean" ||
      typeof value.profile_revision !== "number" || !Number.isSafeInteger(value.profile_revision) ||
      value.profile_revision < 1 || !Array.isArray(value.placements)) return false;

  const moonOnly = source.time_certainty === "unknown";
  if (moonOnly) {
    if (value.mode !== "moon_only" || value.lagna !== null || value.chart_id !== source.moon.chart_id ||
        value.ayanamsha !== source.moon.ayanamsha || value.source_version !== source.moon.method ||
        value.node_type !== null || value.ephemeris_source !== source.moon.ephemeris_source) return false;
  } else if (value.mode !== "timed" || !isRecord(value.lagna) || !validPosition(value.lagna, source.time_certainty, division) ||
      value.chart_id !== source.chart.chart_id || value.source_version !== source.chart.engine_version ||
      value.ayanamsha !== source.chart.settings.ayanamsha || value.node_type !== source.chart.settings.node_type ||
      value.ephemeris_source !== source.chart.metadata.ephemeris_source) return false;

  const expected = new Set<string>(moonOnly ? ["moon"] : Object.keys(divisionBodies));
  const asc = isRecord(value.lagna) ? value.lagna.sign_index : null;
  for (const position of value.placements) {
    if (!isRecord(position) || typeof position.body !== "string" || !expected.delete(position.body) ||
        !validPosition(position, source.time_certainty, division)) return false;
    const sign = position.sign_index;
    const house = isSign(asc) && isSign(sign) ? ((sign - asc + 12) % 12) + 1 : null;
    if (position.house !== house) return false;
  }
  return expected.size === 0;
}

export async function readChartDivision(
  config: ApiClientConfig, id: string, division: Division, source: ChartCalculationResponse, signal: AbortSignal,
): Promise<DivisionalChart> {
  const value = await apiRequest<unknown>(`/charts/${encodeURIComponent(id)}/divisions/${division}`, { config, signal });
  if (!isSavedDivision(value, id, division, source)) {
    throw new ApiClientError({ code: "HTTP_ERROR", status: 502, message: "Unexpected divisional chart." });
  }
  return value;
}

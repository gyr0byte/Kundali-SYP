import type { AyanamshaMode, EphemerisSource, NodeType, TimeCertainty } from "./types.ts";

export const divisionMethods = {
  d2: "parashara-d2-v1", d3: "parashara-d3-v1", d7: "parashara-d7-v1",
  d9: "parashara-d9-v1", d10: "parashara-d10-v1", d12: "parashara-d12-v1",
} as const;
export type Division = keyof typeof divisionMethods;
export type ChartView = "d1" | Division;

export const divisionBodies = {
  sun: "Sun", moon: "Moon", mars: "Mars", mercury: "Mercury", jupiter: "Jupiter",
  venus: "Venus", saturn: "Saturn", rahu: "Rahu", ketu: "Ketu",
} as const;
type DivisionBody = keyof typeof divisionBodies;

export type DivisionReason =
  | "rounded_boundary" | "unsupported_precision" | "missing_geometry"
  | "moon_window_uncertain" | "moon_window_unavailable";

export interface DivisionalPosition {
  sign_index: number | null;
  possible_signs: number[];
  status: "established" | "conditional" | "uncertain" | "unavailable";
  reason: DivisionReason | null;
  natal_boundary_distance_degrees: [number, number] | null;
}

export interface DivisionalPlacement extends DivisionalPosition {
  body: DivisionBody;
  house: number | null;
}

export interface DivisionalChart {
  snapshot_id: string;
  chart_id: string;
  profile_revision: number;
  is_current_profile_revision: boolean;
  division: Division;
  method: (typeof divisionMethods)[Division];
  mode: "timed" | "moon_only";
  time_certainty: TimeCertainty;
  ayanamsha: AyanamshaMode;
  node_type: NodeType | null;
  ephemeris_source: EphemerisSource | null;
  source_version: string;
  house_system: "whole_sign";
  lagna: DivisionalPosition | null;
  placements: DivisionalPlacement[];
}

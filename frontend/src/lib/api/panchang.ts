import { apiRequest, type ApiClientConfig } from "./client";

export type PanchangInput = {
  calendar: "AD" | "BS";
  date: string;
  latitude: number;
  longitude: number;
  timezone: string;
};

export type PanchangStamp = { utc: string; local: string; utc_offset_seconds: number };
export type PanchangLimb = "tithi" | "nakshatra" | "yoga" | "karana";
export type PanchangValue = { id: string; index: number; paksha?: "shukla" | "krishna"; ordinal?: number };
type Values = Record<PanchangLimb, PanchangValue | null>;
export type PanchangPoint = Values & { time: PanchangStamp; vara: number };
export type PanchangDay = { ad: string; bs: string | null };
export type PanchangHorizon = {
  events: PanchangStamp[];
  status: "candidate" | "unavailable";
  reason: "no_event_in_span" | "native_no_crossing" | "engine_error" | "budget_exhausted" | "civil_boundary_uncertain" | null;
};

export type DailyPanchang = {
  day: PanchangDay;
  previous: PanchangDay | null;
  next: PanchangDay | null;
  timezone: string;
  vara: number;
  reference: PanchangPoint;
  sunrise: PanchangHorizon;
  sunset: PanchangHorizon;
  at_sunrise: PanchangPoint | null;
  transitions: { bracket: [PanchangStamp, PanchangStamp]; changes: { limb: PanchangLimb; incoming: PanchangValue }[]; status: "provisional" }[];
  transition_status: "sampled" | "unavailable";
  transition_unavailable: "invalid_window" | "evaluation_budget" | "sampled_motion_unavailable" | null;
  boundary_uncertain: boolean;
  ordering_uncertain: boolean;
  methodology: string;
  coverage: "uncertified";
  provenance: {
    ayanamsha: "lahiri";
    sun: "swieph";
    moon: "swieph";
    native_version: string;
    binding_version: string;
    ephemeris_release: string;
    file_sha256: [string, string][];
    tzdata_version: string;
    horizon_method: string;
    horizon_source: string;
    transition_method: string;
    time_basis: string;
    bs_calendar: string;
    grid_seconds: number;
    root_bracket_seconds: number;
    point_guard_seconds: number;
  };
};

export function readPanchangAvailability(config: ApiClientConfig, signal: AbortSignal) {
  return apiRequest("/panchang", { config, signal, readSuccess: async response => response.status === 204 });
}

export function readDailyPanchang(config: ApiClientConfig, body: PanchangInput, signal: AbortSignal) {
  return apiRequest<DailyPanchang>("/panchang", {
    config, method: "POST", body, signal, readSuccess: response => response.json(),
  });
}

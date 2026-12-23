import { readFormations } from "./yogas.ts";
import { apiRequest, type ApiClientConfig } from "./client";

export type MilanSelection = { profile_id: string; snapshot_id: string };
export type MilanRoles = { bride: MilanSelection; groom: MilanSelection };

export type Supplement = Pick<import("./yogas").Report, "time_certainty" | "manglik">;

export type MilanResult = {
  placements?: Record<keyof MilanRoles, Supplement>;
  methodology: string;
  methodology_revision: string;
  certainty: "established" | "conditional" | "unavailable";
  total_half_points: number | null;
  components: {
    id: "varna" | "vashya" | "tara" | "yoni" | "graha_maitri" | "gana" | "bhakoot" | "nadi";
    rule: keyof (typeof import("@/i18n/milan.en.json"))["rules"];
    max_half_points: number;
    half_points: number | null;
    status: "established" | "unavailable";
    reason: "ruleset_unavailable" | "ambiguous" | "invalid_classification" | "invalid_score" | null;
  }[];
};

export function readMilanAvailability(config: ApiClientConfig, signal: AbortSignal) {
  return apiRequest("/milan", { config, signal, readSuccess: async (response) => response.status === 204 });
}

export function compareMilan(config: ApiClientConfig, roles: MilanRoles, signal: AbortSignal) {
  return apiRequest<MilanResult>("/milan", {
    config, signal, method: "POST", body: roles, readSuccess: (response) => response.json(),
  });
}

export function compareWithPlacements(client: ApiClientConfig, roles: MilanRoles, signal: AbortSignal) {
  const placement = async (id: string) => {
    const { manglik, time_certainty } = await readFormations(client, id, signal);
    return { manglik, time_certainty };
  };
  // Keep the ordered pair authorization and current revision check last.
  return Promise.all([placement(roles.bride.snapshot_id), placement(roles.groom.snapshot_id)])
    .then(async ([bride, groom]) => ({
      ...await compareMilan(client, roles, signal), placements: { bride, groom },
    }));
}

import type { MilanResult } from "./api/milan";

export const milanRules = {
  varna: "groom_rank", vashya: "ordered_vashya", tara: "two_way_tara", yoni: "ordered_yoni_28",
  graha_maitri: "natural_friendship", gana: "ordered_gana", bhakoot: "sign_distance", nadi: "different_nadi",
} as const;

type Part = MilanResult["components"][number];
type Scored = Part & { half_points: number };
const order = Object.keys(milanRules);

function verified(part: Part, index: number): part is Scored {
  return part.id === order[index] && part.rule === milanRules[part.id] &&
    part.max_half_points === 2 * (index + 1) && part.status === "established" && part.reason === null &&
    part.half_points !== null && Number.isInteger(part.half_points) &&
    part.half_points >= 0 && part.half_points <= part.max_half_points;
}

// Compare exact shares without rounding, weights or interpretive thresholds.
function compare(a: Scored, b: Scored) {
  return a.half_points * b.max_half_points - b.half_points * a.max_half_points;
}

export function summarizeMilan(result: MilanResult) {
  const parts = result.components.filter(verified);
  const unavailable = new Map<NonNullable<Part["reason"]>, Part["id"][]>();
  for (const part of result.components) {
    if (part.status !== "unavailable" || part.half_points !== null || !part.reason ||
        !Object.hasOwn(milanRules, part.id) || milanRules[part.id] !== part.rule) continue;
    const names = unavailable.get(part.reason) ?? [];
    names.push(part.id);
    unavailable.set(part.reason, names);
  }
  const total = result.total_half_points;
  const complete = (result.certainty === "established" || result.certainty === "conditional") &&
    parts.length === 8 && result.components.length === 8 &&
    total !== null && Number.isInteger(total) &&
    parts.reduce((sum, part) => sum + part.half_points, 0) === total;
  const sorted = [...parts].sort(compare);
  const low = sorted[0];
  const high = sorted[sorted.length - 1];
  type Group = { label: "highest" | "lowest" | "between" | "single" | "equal"; items: Scored[] };
  const groups: Group[] = low && high && compare(low, high) !== 0 ? [
    { label: "highest", items: parts.filter(p => compare(p, high) === 0) },
    { label: "lowest", items: parts.filter(p => compare(p, low) === 0) },
    { label: "between", items: parts.filter(p => compare(p, high) && compare(p, low)) },
  ] : [{ label: parts.length === 1 ? "single" : "equal", items: parts }];
  return { total: complete ? total / 2 : null, groups: groups.filter(group => group.items.length), parts, unavailable };
}

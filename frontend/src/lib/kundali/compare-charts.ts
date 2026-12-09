import { getPlacementFacts } from "./chart-helpers.ts";
import type { ChartSnapshot } from "./types.ts";

export function signedLongitudeDifference(from: number, to: number) {
  return ((to - from + 540) % 360) - 180;
}

export function compareChartPlacements(a: ChartSnapshot, b: ChartSnapshot) {
  const aFacts = a.time_certainty === "unknown" ? [] : getPlacementFacts(a.chart);
  const bFacts = b.time_certainty === "unknown" ? [] : getPlacementFacts(b.chart);
  return [...new Set([...aFacts, ...bFacts].map(fact => fact.planet))].map(planet => {
    const left = aFacts.find(fact => fact.planet === planet);
    const right = bFacts.find(fact => fact.planet === planet);
    return {
      planet, left, right,
      difference: left && right ? signedLongitudeDifference(left.longitude, right.longitude) : null,
      // The rendered values remain inspectable at the entered approximate instant.
      houseChanged: a.time_certainty === "exact" && b.time_certainty === "exact" && left && right
        ? left.house !== right.house : null,
    };
  });
}

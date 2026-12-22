import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { isSavedDivision, readChartDivision } from "./divisional.ts";
import { divisionBodies, divisionMethods } from "../kundali/divisional.ts";

const id = "112e20d1-fb30-4907-a286-e06c68fcb26a";
const source = {
  time_certainty: "approximate",
  chart: {
    chart_id: "saved-fixture", engine_version: "0.2.0",
    settings: { ayanamsha: "lahiri", node_type: "true" }, metadata: { ephemeris_source: "swieph" },
  },
};
const position = sign_index => ({
  sign_index, possible_signs: [sign_index], status: "conditional", reason: null,
  natal_boundary_distance_degrees: [0.12, 0.120001],
});
const makeTimed = division => ({
  snapshot_id: id, chart_id: "saved-fixture", source_version: "0.2.0", profile_revision: 3,
  is_current_profile_revision: false, division, method: divisionMethods[division],
  time_certainty: "approximate", house_system: "whole_sign", mode: "timed",
  ayanamsha: "lahiri", node_type: "true", ephemeris_source: "swieph",
  lagna: position(4),
  placements: Object.keys(divisionBodies).map((body, index) => ({
    ...position(index), body, house: (index - 4 + 12) % 12 + 1,
  })),
});

for (const division of Object.keys(divisionMethods)) {
  test(`${division} validates identity, provenance, body set, certainty and houses`, async () => {
    const output = makeTimed(division);
    const signal = new AbortController().signal;
    const actual = await readChartDivision({
      baseUrl: "https://kundali.invalid/api/v1",
      getAccessToken: () => "mock-bearer",
      fetchImpl: async (url, init) => {
        assert.equal(new URL(url).pathname, `/api/v1/charts/${id}/divisions/${division}`);
        assert.equal(init.credentials, "omit");
        assert.equal(init.cache, "no-store");
        assert.equal(init.signal, signal);
        return Response.json(output);
      },
    }, id, division, source, signal);
    assert.deepEqual(actual, output);
    for (const mutant of [
      { ...output, snapshot_id: "other" },
      { ...output, chart_id: "other" },
      { ...output, time_certainty: "exact" },
      { ...output, ayanamsha: "raman" },
      { ...output, method: "different-v1" },
      { ...output, lagna: { ...output.lagna, possible_signs: [4, 5] } },
      { ...output, placements: [...output.placements, output.placements[0]] },
      { ...output, placements: [{ ...output.placements[0], house: 1 }, ...output.placements.slice(1)] },
    ]) assert.equal(isSavedDivision(mutant, id, division, source), false);
  });

  test(`${division} Moon-only responses cannot provide Lagna, houses or other bodies`, () => {
    const lunar = { time_certainty: "unknown", moon: {
      chart_id: "lunar-fixture", ayanamsha: "raman", method: "moon-civil-window-v1", ephemeris_source: "moshier",
    } };
    const moon = {
      ...position(2), body: "moon", house: null, natal_boundary_distance_degrees: null,
    };
    const output = {
      ...makeTimed(division),
      chart_id: lunar.moon.chart_id, ayanamsha: "raman", node_type: null, time_certainty: "unknown",
      source_version: lunar.moon.method, ephemeris_source: "moshier", mode: "moon_only", lagna: null,
      placements: [division === "d9" ? moon : {
        ...moon, status: "uncertain", sign_index: null, possible_signs: [2, 3], reason: "moon_window_uncertain",
      }],
    };
    assert.equal(isSavedDivision(output, id, division, lunar), true);
    assert.equal(isSavedDivision({ ...output, lagna: position(2) }, id, division, lunar), false);
    assert.equal(isSavedDivision({ ...output, placements: [{ ...moon, house: 1 }] }, id, division, lunar), false);
    assert.equal(isSavedDivision({ ...output, placements: [{ ...moon, body: "venus" }] }, id, division, lunar), false);
    if (division === "d10" || division === "d12") assert.equal(isSavedDivision({ ...output, placements: [moon] }, id, division, lunar), false);
  });
}

test("divisional English and Nepali dictionaries have the same keys", () => {
  const read = locale => JSON.parse(readFileSync(new URL(`../../i18n/divisional.${locale}.json`, import.meta.url), "utf8"));
  assert.deepEqual(Object.keys(read("en")).sort(), Object.keys(read("ne")).sort());
});

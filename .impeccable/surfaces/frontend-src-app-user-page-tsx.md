---
version: 1
slug: "frontend-src-app-user-page-tsx"
primary_target: "frontend/src/app/user/page.tsx"
related_targets: []
---

# Surface brief for the user chart workspace

- **Primary target.** `frontend/src/app/user/page.tsx`
- **Visitor mode.** Operate. Follow the [Celestial Heritage design specification](../../frontend/DESIGN.md).
- **Audience and job.** Nepali and South Asian users create AD/BS birth profiles, verify sidereal placements, and explore Dasha, transits and cited interpretation.

## Direction

Keep the chart first in the default workspace, preceded by compact profile context, time certainty and calculation provenance. Use a grounded dark chart field with brass instrument accents, warm paper for reading and timing, and predictable controls. On desktop give the chart and the selected placement separate reading space. On mobile keep the chart above full placement details, and preserve a control to expose the complete synchronized table. Show the selected house, planet and fact ID across views. Let the timeline express actual proportional periods with a readable selection fallback. Keep evidence surfaces stable during review and data entry. Make the non-predictive framing visible.

## Proof and boundaries

Use the exact `ChartFacts`, `ChartSettings`, `ChartMetadata`, and stable fact IDs from the existing contract. Show verified Swiss Ephemeris, Moshier, mixed or unknown states. Present exact, approximate and unknown birth times distinctly and preserve the Moon-boundary input over the entire local civil day in its IANA time zone. Keep the original `input_calendar` and entered date separate from `display_calendar`. Keep staged Apply & Recompute and the fixed Whole Sign convention. Dasha year length remains scoped to periods. Enforce the allowlist for interpretation payloads excluding original times, Julian Day and coordinates. Preserve citation bindings, consent and ownership. Use the existing isolated North London synthetic ChartFacts fixture for a demo. Keep unsupported and unimplemented capabilities explicitly pending.

## Verification

Check English and Nepali, 320 px reflow and desktop chart priority, the North/South geometry, keyboard entry and focus, synchronized facts, time uncertainty, reduced motion, and accessible table alternatives when the production surface is migrated. Record provenance for every shipped raster.

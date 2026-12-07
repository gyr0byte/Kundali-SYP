# User workspace refinement 19.2

The comparison starts at the 19.1 production build (`8c4fa60bb58592c26ef43b947018ccfabd0fb19c`). The browser used synthetic profiles and intercepted API traffic. The Observatory Timetable palette, type, native controls and navigation remain the design baseline.

| Reproduced issue | Correction |
| --- | --- |
| At 320px, similarly named profiles share the same visible prefix in the closed native selector. Keyboard users could change the selected option but could not read its full name after the selector closed. | Show the selected profile's complete name beside the existing context details. The text wraps in English and Nepali. The native selector still handles naming, focus and selection. |
| The review page repeated its H1 in the first panel and offered the same assistant action twice in the empty state. | Give the request list a distinct heading, keep the empty-state heading underneath it, and retain one assistant action with the refresh action. |
| Native transit dates appeared in Chromium's own order under both English and Nepali browser locale configurations. Input UTC and result display in the user's zone were easy to conflate. | Put localized Gregorian (AD) and UTC guidance beside the evaluation, ingress start and overlay controls. Entering an evaluation clock time still means UTC. A date-only ingress starts at 00:00 UTC on the entered date. Existing result timestamps still use their display timezone. |
| In Chromium a partially entered native ingress date produced an empty value and `validity.badInput`. The search previously treated an empty value as a blank optional date. | Reject the partial value with the existing local validation message before dispatch. An intentionally blank field still uses the current time. |
| At 320px the English transit table split headings, body names and motion labels mid-word. | Stack each position into two short lines with a source line below on narrow screens. Keep the table semantics and the desktop columns. |
| At 200% zoom the workspace footer entered the initial viewport and then moved below it when the empty chart panel mounted. | Render the same panel shell and chart placeholder through session and profile loading. Place the loading announcement inside that panel and leave the footer in normal document flow. |

The Grounded Assistant now shows a localized next step when the service requests a chart, reports an unsupported question, or lacks approved source coverage. Guidance reflects the Milestone 18 abstention and coverage findings. The response and approved citation text still render from the existing payload. The change does not touch inference, retrieval, validation or review consent. [Milestone 18 evaluation](milestone-18-final-evaluation.md)

## Browser evidence

At true 200% Chromium page zoom the native window width was 660 physical pixels and the usable viewport was 321 × 402 CSS pixels at device pixel ratio 2. The same held-refresh fixture started with a loading session and resolved to an authenticated user with zero profiles.

| Footer measurement | 19.1 build | 19.2 build |
| --- | ---: | ---: |
| Top during held session, CSS px | 371 | 663.75 |
| Top after authenticated empty profiles, CSS px | 742.5 | 742.5 |
| Distance moved, CSS px | 371.5 | 78.75 |

The footer stayed below the viewport throughout the updated transition. Remaining movement was below the viewport. The layout-shift observer attributed zero entries to the footer in both settled-sampling runs, so the table uses measured geometry. The earlier 19.1 trace sampled different points during loading.

The focused fixture checks native profile selection with the keyboard, full labels for near-matching English names and a long Nepali name, review headings, browser Back and Forward with the selected profile retained, active workspace links, and navigation to privacy. It exercises 1440, 768, 375 and 320px and repeats profile and date inspection at actual 200% zoom. Axe checked the populated transit surface in both languages. Chromium showed `mm/dd/yyyy` and English-style time segments even with the browser context set to `ne-NP`. Native segment order, digit presentation and picker affordances depend on browser and OS settings.

Existing browser journeys cover saved-profile creation, editing, deletion, recoverable validation, birthplace lookup and manual entry, Dasha drill-down, Moon windows, both natal chart styles, chart-to-table synchronization, assistant submissions and cancellation, consent withdrawal, historical transit overlays, and notification read state. Testing used local fixtures. Additional coverage across browser engines, physical devices and screen readers remains open.

- Evidence and test logs: `D:\DevCache\Kundali\19-2\`
- Representative before and after screenshots: `D:\DevCache\kundali-screenshots\19-2\`

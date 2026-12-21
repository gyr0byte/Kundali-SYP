# V2-A · Kundali and Milan PDF reports

21 December 2026 · [Expansion roadmap](v2-roadmap.md) · [Academic release](academic-release.md)

## Scope and use

The starting point was SSH-verified `439c0bc` on `main`, matching GitHub. The owner authorized the existing loopback Prototype for supervised synthetic checks, normal synthetic profile actions, read-only knowledge checks and restart. The [session requirements](academic-demonstration.md) still apply.

1. Sign in to the Prototype as the synthetic User. Select **Synthetic Ashwini** in My Kundali, calculate with Lahiri and a 365.25-day year and use **Download report (PDF)** below the chart area. The existing single-chart PNG and PDF controls remain separate. A changed Dasha year requires recalculation. The built-in unsaved preview has no report action.
2. Select **नेपाली** to download a Nepali copy. The report uses the workspace language. Public source names and attributions retain their original text.
3. In Milan choose the bride and groom and one current saved chart for each. Compare, then download above the breakdown. Use **Synthetic Companion** as groom for a complete score or **Synthetic Window** for the incomplete case.

The generated examples and control screenshots remain outside Git under `D:\DevCache\Kundali\v2a\output`. Keep all copies private to the supervised Nepal academic demonstration. An exported file contains the selected birth details or comparison labels. Deleting an account or withdrawing a passage cannot recall copies already downloaded.

## Evidence and access

- The [Kundali report](../../frontend/src/lib/reports/kundali.ts) reads an owned immutable snapshot and matches the profile revision, certainty, selected chart and settings. Existing dignity, division, natal Yoga and Dasha services supply the data. The browser checks response associations, divisional geometry and Mahadasha continuity. It rereads the current snapshot before offering the file. Unknown time uses the whole local civil date, with no assumed clock time, Lagna, houses or periods. Approximate-time results remain conditional.
- The [report readings route](../../backend/app/api/v1/chat.py) accepts a snapshot and language. It applies the local Prototype gate, chart permission and a separate rate limit of ten requests per owner per minute. The existing deterministic multipart service handles the Moon sign, Moon Nakshatra and Sun sign, checking ownership, session, snapshot evidence, active approval and source applicability. No hosted inference, conversation storage or review capture. The browser verifies each passage digest, language and fact binding. The printed source, locator, tier, version and attribution identify each selection without exposing internal keys. Gaps remain visible.
- The [Milan report](../../frontend/src/lib/reports/milan.ts) shares the workspace summary and localized rules. The client checks eight ordered components, half-point ranges, method, revision and total. Before download it replays the ordered comparison through the existing local, owner-scoped endpoint and requires an identical result. [Scoring and rights restrictions](milan-qualification.md) remain in force.
- [ReportDownload](../../frontend/src/components/user/ReportDownload.tsx) separates the two report actions from account roles and basic exports. A future entitlement decision belongs at the report service boundary, with the UI reflecting that decision. Client visibility alone cannot enforce paid access. V2-A adds no plans, billing, paywalls or changes to calculation code.
- The browser composes one A4 canvas at a time with local fonts and the existing PDF writer. It releases the canvas and temporary object URL. Generic file names omit profile names and IDs. No server-side PDF, public link, raw coordinates, account identifiers, session credentials or internal citation IDs are included. The files are image-based at 288 pixels per inch. They lack selectable text, PDF tags and screen-reader navigation. Physical print fidelity and independent Nepali language assessment remain unverified.

## Synthetic results

| Artifact in `output/pdf` | Pages | Checks |
| --- | ---: | --- |
| `kundali-en.pdf`, `kundali-ne.pdf` | 5 each | Sagittarius Lagna, Moon in Aries in house 5, Ashwini Pada 1. North and South D1, nine planets, D9 and D10, nine Mahadashas, active MD/AD/PD at the printed UTC time. Gajakesari present and Budhaditya absent. |
| `milan-en.pdf` | 2 | Ashwini as bride and Companion as groom. Scores 0, 0, 1.5, 3, 1, 6, 7 and 0 give 18.5/36. |
| `milan-ne.pdf` | 2 | Ashwini as bride and Window as groom. Yoni and Gana vary across the Moon window. Six scores survive, including two zeros. The total is withheld. |
| `window-en.pdf` | 2 | Additional unknown-time check. Libra stays stable across 24 hours. Possible quarters run from Swati 2 through Vishakha 1. Moon-only divisions and unavailable Yogas are explicit. |

The two approved Ashwini selections cite the project adaptations of Iyer’s Bṛhat Jātaka XVII.1, p. 161 and Bṛhat Saṃhitā Part II, LIV (101), verse 1, p. 235 with its p. 238 note. The Sun sign lacked an approved passage. A read-only inventory showed 26 serving sources, 332 active approvals and 332 retrieval-eligible revisions. This count does not repeat the earlier full corpus hash audit.

## Verification

- Connected Chromium downloads used the real Prototype. The new synthetic Window profile and its saved chart were retained. No migration, publication, personal records or production database access. Both languages fit 1440, 1280, 820, 768, 390 and 320 CSS pixels. Desktop English and mobile Nepali screenshots are `kundali-en.png`, `kundali-ne.png`, `milan-en.png` and `milan-ne.png` under `output`.
- Poppler confirmed A4 and rendered all 16 delivered pages. Visual inspection covered Devanagari, diagram positions, tables, page breaks, numbering, citations and incomplete data. Corrected the Nepali logo proportions and reduced the unknown-time report to two pages. The checks also examined drawn text for raw coordinates, identifiers, credentials and missing values.
- Basic PNG and PDF downloads passed. Missing authentication and a foreign Origin were denied. Private responses carried no-store. Browser tests withheld output for an altered passage, a selection change during rendering and a simulated stale Milan response. The isolated Chromium and WebKit Milan suite covered downloads in both languages, keyboard use, narrow reflow, automated accessibility checks, delayed changes and contradictory totals.
- 169 focused backend tests passed across report access, Milan, Ashtakoota, Dasha, divisional charts, dignity and Yogas. Ruff, focused mypy and all five import contracts passed. 44 frontend tests passed for reports, exports, chart helpers, chart and division APIs, citation parsing and Milan summaries.
- ESLint, separate TypeScript checking and the production build passed with all 30 pages generated. After a supervised restart, a second synthetic account received no-store 404 responses for the first account’s snapshot, report readings and Milan comparison. Both controls fit at 200% CSS zoom in English and Nepali. Login and API health returned 200 on loopback. The Prototype was left running for owner testing.

[Outstanding human approvals](academic-owner-checklist.md) include knowledge review, Milan practitioner assessment and table rights, Panchang conventions and independent bilingual evaluation. These results confer no public release, redistribution or commercial rights. V2-B and later work remain pending.

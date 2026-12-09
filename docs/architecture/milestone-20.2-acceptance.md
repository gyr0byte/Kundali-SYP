# Milestone 20.2 user functionality acceptance

Local academic acceptance for the account, chart and notification workflows. Public production operations remain deferred.

| Package | Implemented scope | Verification |
| --- | --- | --- |
| 20.2A | Browser password recovery, reset and authenticated password change | Retained browser and recovery lifecycle evidence. |
| 20.2B.1–B.3 | Encrypted transactional outbox, one-shot delivery, Resend noncredential probe, and independent transit email consent | Retained disposable PostgreSQL and mock worker evidence. The operator confirmed live probe acceptance, dashboard delivery and inbox arrival. Link rewriting failed the recovery tracking gate. [Email policy](transactional-email.md) · [Probe record](controlled-resend-verification-20.2b.2.md) |
| 20.2C | Owner-scoped history, read-only reopening and same-profile comparison | 27 chart API cases and 10 frontend unit cases passed. Chromium covered filtering, pagination, comparison, EN and NE screens and inaccessible snapshots. [History policy](privacy.md#saved-chart-history) |
| 20.2D | Classical dignity from immutable sidereal placements | 45 backend cases passed, including the selected sign table, degree boundaries and saved snapshot access. Chromium checked both languages. [Rule convention](planetary-dignity.md) |
| 20.2E | Local North and South chart PNG, plus one-page downloadable PDF | Chromium downloaded synthetic files and verified filenames, dimensions, historical export, cancellation and unavailable Moon-only output. The Windows PDF engine opened and rendered the English and Nepali pages for visual inspection. [Chart downloads](privacy.md#chart-downloads) |

## Interfaces and database

- `/user/history` opens a separate workspace for inspection and comparison. `GET /api/v1/charts` lists owner-scoped metadata with an optional `profile_id` filter, `limit` of 1–24, `offset` of 0–10,000 and a nullable `next_offset`. `GET /api/v1/charts/{snapshot_id}` reopens the immutable result and rechecks access. Comparison keeps the active workspace chart and Assistant context unchanged.
- `GET /api/v1/charts/{snapshot_id}/dignity` provides the separately versioned `parashara-ch3-v1` view and the stored time certainty. It does not rewrite facts or change Assistant inputs.
- `0013_transactional_email` introduced the encrypted outbox. `0014_transit_email` added independent email consent and a durable delivery event record. The connected fixture applied the full migration chain on loopback PostgreSQL with verified TLS and separate migration, application and worker roles. The fixture rejected a mismatched DB hostname and exercised the documented outbox grants. Scheduling stayed disabled during connected verification. The 20.2B.3 records cover queue cancellation, deduplication and downgrade behavior. No new schema changes or migration steps are required for 20.2C–F. [Transactional email](transactional-email.md) · [Database setup](DATABASE_SETUP.md)
- PDF and PNG generation are browser-local. No export provider, external delivery, hosted database, DNS or deployment activity is part of this acceptance.

## Final evidence

- Combined backend regression passed 69 cases with one skipped optional native test. The native transit test is covered by the retained disposable 20.2B.3 evidence. Ruff, mypy and both import contracts passed.
- Frontend regression passed 13 unit cases. Scoped ESLint, dictionary parity, production TypeScript and the production build passed. Both full and production-only npm audits reported zero vulnerabilities.
- A connected Chromium production-build journey passed against the disposable FastAPI and PostgreSQL services. It exercised registration, sign-in and password change, two chart settings across profile revisions, historical reopening, dignity, both downloads, and comparison. The journey verified historical Dasha and transit positions through the API, saved transit email consent in the browser, and opened the Grounded Assistant without sending a prompt. A browser account download included both snapshots and the transit preference. Confirmed browser erasure rejected a subsequent chart read from the old session.
- The connected comparison passed a targeted axe scan of its main content for WCAG 2.0 and 2.1 A/AA with zero reported violations. A separate Chromium test held a history request open while a second tab signed in as another account, verified the old request was aborted, and confirmed the first tab loaded the new account's empty history.
- Firefox and WebKit passed one production-build journey each with an intercepted synthetic API. Both engines covered history filtering, reopening, comparison, bilingual downloads, cancellation and the unavailable Moon-only state.
- Synthetic screenshots are under `D:\DevCache\Kundali\20-2-autonomous\screenshots\` as `history-compare-en.png`, `history-compare-ne.png` and `connected-history.png`. The sibling `exports\` directory holds `north-en.png`, `south-en.png`, `north-ne.png`, `historical-north-en.pdf`, `north-ne.pdf`, previews of both PDFs and the connected export pair. Account archive downloads and generated credentials are excluded from retained evidence.
- The disposable database directory was removed, the fixture PostgreSQL, API, TLS proxies and browser preview were stopped, and their ports were confirmed released. The hosted database and operator secret files were outside the verification environment.

## Reconciliation and remaining work

The 20.1 acceptance criteria remain the baseline. The evidence directory contains an updated copy named `requirements-matrix-20.2.csv`.

| Requirement | Status after 20.2 | Outstanding verification |
| --- | --- | --- |
| U03 · Browser recovery | Implemented and verified locally against the mocked delivery lifecycle. | Actual credential delivery under the deployment gate. |
| U04 · Browser password change | Implemented and verified locally with current-password validation and session revocation. | Independent accessibility and usability. |
| U05 · Recovery email | Encrypted outbox and provider adapter implemented. Resend accepted and delivered the operator's noncredential probe. Tracking rewrote its URL and included the encoded destination and fragment. | External recovery delivery remains gated by a verified sender domain, disabled tracking, a canonical HTTPS origin and a fresh controlled delivery test. |
| U12 · Saved-chart history | Implemented and locally verified with access checks, pagination and historical and Moon-only reopening. | Independent accessibility and usability. |
| U15 · Planetary dignity | Implemented and tested under the documented rule convention. | Independent practitioner review against agreed examples. |
| U19 · Chart export | Implemented and verified locally across both layouts and languages. | Safari, physical-device and independent output usability checks. |

Independent screen-reader, Safari, physical-device and human usability checks remain outstanding. Automated Chromium, Firefox and WebKit checks are browser-engine evidence. Independently sourced astronomical references and expert approval of the dignity convention remain separate from implementation conformance. The PDF has one rasterised A4 page and preserves visual Nepali text. Already downloaded files remain under the recipient's control after account erasure.

20.3 starts with scope and convention confirmation for its approved requirements. D9, D10, Kundali Milan and Panchang remain outside this sprint. Live recovery activation requires the verified sender, disabled tracking, a suitable canonical origin and a fresh controlled test. Production hosting and role-specific evaluation work remain deferred.

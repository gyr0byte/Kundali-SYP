# Celestial Heritage frontend revamp acceptance

Celestial Heritage uses warm ivory, burgundy and antique brass, bilingual wordmarks, editorial typography and the bundled Devanagari subset. The public landing, personal chart workspace, practitioner console and administrator console use layouts suited to their tasks. Authentication and account privacy share a light paper surface and bilingual masthead.

## Production routes and design stages

| Stage | Implemented work | Production surface |
| --- | --- | --- |
| R.1 and R.2 | Creative exploration, bilingual composition and refinement of the selected visual direction | Direction for the subsequent route migrations |
| R.3 | Wordmarks, semantic tokens, typography, motion presets and provenance | [Design authority](../../frontend/DESIGN.md) and [brand assets](../../frontend/BRAND-ASSETS.md) |
| R.4 | Server-rendered editorial landing with synthetic chart, timing and Assistant examples | [Landing](celestial-heritage-landing.md) at `/` |
| R.5 | Chart and saved profiles, proportional Dasha, transits and inbox, review history | [User workspace](celestial-heritage-workspace.md) at `/user`, `/user/transits`, `/user/notifications` and `/user/reviews` |
| R.5.1 | Supplied sage and transparent native Saturn playback over ivory | Landing hero at `/` |
| R.6 | Context, composer, conversation, exact approved citations and consented review | [Grounded Assistant](celestial-heritage-assistant.md) at `/user/assistant` |
| R.7 | Shared operational shell, review queue and decisions, account management, knowledge library and audit | [Operational workspaces](celestial-heritage-operational-workspaces.md) at `/astrologer` and `/admin` |
| R.8 | Registration, sign-in, account privacy, deletion receipt and accessible Dasha labels | `/login`, `/register`, `/privacy` and `/account-deleted` |

## Assets and motion

The [full brand inventory and provenance](../../frontend/BRAND-ASSETS.md) covers the four locale and background wordmark variants, monogram, icons, social card, OFL notices, bundled typefaces and artwork. Production imagery includes the responsive sage, transparent Saturn and its two static derivatives, Navagraha atlas, Rahu and Ketu symbols, and the observatory instrument. Wide login and registration use the existing 535-byte meridian SVG. Compact account forms retain their inline layout without loading that illustration. Account and operations screens use project-owned vector branding. The original generated-art and Google Flow files remain in their existing D-drive archives.

The seven-second native Saturn loop keeps the original speed and has a minor first-to-last frame difference. It pauses offscreen or in a hidden tab, and exposes a manual pause control. The compact and reduced-motion hero uses the static poster. The tested Windows WebKit port uses the static poster when transparent video decoding is unavailable. The rest of the frontend uses the existing reduced-motion-aware CSS and Motion presets for short, local feedback and disclosure.

## Accessible names and safety boundaries

The original Firefox and WebKit acceptance runs reported `label-content-name-mismatch` after selecting either North or South Indian chart. The shared Dasha timeline sat within the scanned main region. Its HTML buttons displayed `Ve`, `Su`, `Mo`, `Ma`, `Ra`, `Ju`, `Sa`, `Me` and `Ke` while the accessible names started with Venus, Sun, Moon, Mars, Rahu, Jupiter, Saturn, Mercury and Ketu and continued with exact UTC dates. The visible abbreviations were outside those names. R.8 places each visible abbreviation first, then retains the full planet name and exact dates. The test checks the accessible tree and scans the full main region with both chart styles and languages. [W3C Label in Name](https://www.w3.org/WAI/WCAG22/Understanding/label-in-name.html)

Auth continues to use the same-origin BFF, HttpOnly refresh cookies, in-memory access tokens, Origin and CSRF validation, rotation and account-switch isolation. The email inputs identify the account to password managers through `autocomplete="username"` and stay typed as email. The password fields expose current- and new-password hints as appropriate. Browser password-manager saving and autofill need independent verification.

The [privacy contract](privacy.md) still governs exact owner export bytes, cooldowns, password confirmation, last-admin protection, the confirmed deletion receipt and handling of an uncertain response without replay. Verification uses local synthetic fixtures, including a loopback TLS fixture for the production deletion BFF. Account data, consent, calculation, retrieval, publication and audit contracts remain covered by the existing service boundaries.

## Production-build measurements

Each of the twelve routes returned HTTP 200 in a fresh desktop Chromium context. These figures are local Resource Timing samples taken at initial view readiness. Transfer includes reported response overhead. Session refresh was intercepted for the route sweep, and the landing was sampled with reduced motion. Separate protected-workflow runs used synthetic signed-in states.

| Surface | Script resources | Encoded JavaScript | Transfer |
| --- | ---: | ---: | ---: |
| Landing | 12 | 224,345 B | 227,945 B |
| Login and registration, each | 9 | 160,321 B | 163,021 B |
| User workspace and each companion route | 13 | 269,780 B | 273,680 B |
| Practitioner | 13 | 241,619 B | 245,519 B |
| Administrator | 13 | 264,857 B | 268,757 B |
| Privacy | 11 | 179,317 B | 182,617 B |
| Deletion receipt | 9 | 161,011 B | 163,711 B |

Only the landing requested the sage or Saturn artwork. The landing’s separate playback run confirmed three Chromium loop boundaries from 6.958 s to 0 s, Firefox alpha playback and the Windows WebKit poster. The account and operational console sweep fetched the meridian only on the wide forms and observed no large celestial media. The first authorized practitioner queue page used one GET.

The older lightweight landing and workspace baselines remain useful context for the larger interactive Celestial Heritage surfaces. The current route measurements use a fresh browser context and are local samples. In the held mobile guest transition at actual 200% zoom, the footer moved from 654.9 to 733.6 CSS pixels while the sampled viewport and document widths both remained 321 CSS pixels. The observer recorded no layout-shift entries in that specific run. Other transitions can still move content. Native date/time widgets depend on the host browser locale while the workspace keeps its explicit Gregorian and UTC input guidance.

## Verification and remaining work

| Verification level | Result |
| --- | --- |
| Implemented | Twelve mounted page routes follow the design system. The Dasha buttons expose their visible label, full planet and exact time range. Sign-in and registration use semantic credentials fields. |
| Locally verified | Production build and direct route inspection, visual inspection of representative captures, TypeScript, scoped ESLint, 102 frontend unit tests and both npm audits with zero reported vulnerabilities. EN and NE reflow covered 1440, 1280, 820, 768, 390 and 320 CSS pixels, with representative actual 200% Chromium zoom. |
| Synthetic-fixture verified | Nine integrated smoke, chart accessibility and role-console cases passed across Chromium, Firefox and WebKit. Connected fixtures covered public language, sample and entry routes, sign-in, profile and Dasha, Assistant and consented reviews, transits and notification state, practitioner eligibility, assignment and decisions, and administrator controls, applications, oversight, knowledge lifecycle and audit. Privacy cases covered byte-identical export, cancellation, cooldown, last-administrator protection, the confirmed receipt and no replay after an interrupted deletion response. |
| Independently verified | The R.8 record consists of project-run automated checks and visual review. Independent operator and practitioner usability, screen-reader sessions, physical devices, Safari and password-manager save and autofill remain pending. |
| Hosted deployment verified | The R.8 record covers the local production build and synthetic endpoints. Hosted rollout verification is pending. |

Targeted axe checks, keyboard use, native confirmation, reduced motion and accessible-name snapshots are evidence for the tested cases. A separate human accessibility assessment remains open. The [Milestone 19 acceptance report](frontend-acceptance-19.4.md) tracks deferred product features. The current [data privacy architecture](privacy.md) tracks retention, backup and erasure limits.

Load `scripts/env.ps1` before verification. The acceptance suite can run its production smoke, chart and Dasha accessibility, and operational workspace cases in Chromium, Firefox and WebKit. For the privacy suite on a production build, use a trusted local TLS frontend origin and point the BFF to the disposable HTTPS fixture on loopback. Supply the fixture paths through `KUNDALI_PRIVACY_TEST_TLS_CERT` and `KUNDALI_PRIVACY_TEST_TLS_KEY`. The production source keeps its existing HTTPS and Origin checks. Test logs, captures and the local certificates reside in the R.8 evidence directories on D:.

<p align="center">
  <img src="docs/media/readme/hero.webp" width="960" alt="Kundali · कुण्डली — The moment you were born. A sage stands before Saturn on the landing page.">
</p>

<h1 align="center">Kundali · कुण्डली</h1>

<p align="center">
  A bilingual Vedic astrology platform for Nepal<br>
  <strong>Compute First, Interpret Second.</strong>
</p>

<p align="center">
  <img src="docs/media/readme/stack.svg" width="390" alt="Next.js 16 · FastAPI · PostgreSQL · Swiss Ephemeris">
</p>

<p align="center">
  <a href="#demonstration">Demo</a> ·
  <a href="#three-workspaces">Workspaces</a> ·
  <a href="#astrology">Astrology</a> ·
  <a href="#grounded-assistant">Assistant</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#release-status">Status</a> ·
  <a href="#getting-started">Setup</a> ·
  <a href="#documentation">Docs</a>
</p>

## Demonstration

**[Walk through unified V2](docs/architecture/unified-v2-demonstration.md)** · [Start and stop the demo](#getting-started)

Generate a chart, switch between North and South Indian layouts, then ask the Assistant where a planet sits. Follow a consultation request from the User panel to the Astrologer calendar and inspect the resulting activity in Admin.

[![My Kundali navigation and dashboard heading](docs/media/readme/dashboard.webp)](docs/media/readme/dashboard.webp)
[![D12 Dwadashamsa in the North Indian layout, with sign numbers, planets and Lagna](docs/media/readme/chart.webp)](docs/media/readme/chart.webp)

*Screenshots are cropped from synthetic verification runs across milestones. Open an image for full detail. The supervised demo runs privately on loopback with mock payments.*

## Three workspaces

Kundali is a Software Year Project that combines an academic chart workbench with a prototype for running an astrology service. Each role sees a different part of the same workflow.

| Panel | What you can do |
| --- | --- |
| **User** | Save profiles, compare charts, explore timing, request a review and manage chart sharing. |
| **Astrologer** | Check a submitted claim against its evidence, manage availability and respond to booking requests. |
| **Admin** | Approve practitioners and listings separately, oversee knowledge and calculation quality, and audit activity. |

<details>
<summary><strong>See the Astrologer and Admin panels</strong></summary>

**Astrologer** · Appointment trends for the signed-in practitioner

![Astrologer workspace with a reporting period and daily request counts](docs/media/readme/astrologer.webp)

**Admin** · Registrations and mock payment activity across the demonstration

![Admin business analytics with synthetic counts, a trend chart and CSV export](docs/media/readme/admin.webp)

</details>

## Astrology

**Seven charts.** Start with D1, then inspect [D2, D3, D7, D9, D10 and D12](docs/architecture/v2-d-divisions.md). Follow Vimshottari Dasha periods and transits. The [eight natal Yoga rules](docs/architecture/v2-c-natal.md) and a separate Lagna-based Manglik check show which placements triggered each finding.

**Kundali Milan.** Compare two profiles across [eight Ashtakoota components](docs/architecture/milan-qualification.md) worth up to 36 points. When birth time is unknown, the comparison retains only scores that stay constant across the relevant day. The Manglik check does not change the score.

![Milan summary showing an approximate-time total and the contribution of each Koota](docs/media/readme/milan.webp)

**Panchang.** Switch between Gregorian and Bikram Sambat dates. Select a day to inspect sunrise, Tithi, Nakshatra, Nitya Yoga and Karana. Filter [transits](docs/architecture/v2-b-calendar.md) by planet or event and open a station or sign change.

![December calendar with a selected day, Panchang details and a Jupiter retrograde station](docs/media/readme/calendar.webp)

## Grounded Assistant

“Where is my Moon?” calls for a computed placement. “What does it mean?” needs a traditional source. Kundali keeps those two answers traceable.

1. The [calculation engine](docs/architecture/calc-engine.md) turns time, location and calculation conventions into structured chart facts.
2. The [Assistant](docs/architecture/v2-e-assistant.md) uses deterministic rules and the selected chart, comparison or event. For interpretation it checks applicable approved evidence. It can ask for clarification or withhold an unsupported answer.
3. With consent, a practitioner can compare a submitted claim with its facts and references, then approve, edit or reject it. Admin oversees quality and publication permissions separately.

![Grounded Assistant welcome screen with suggested questions about placements and timing](docs/media/readme/assistant.webp)

The disposable demo has no historical approvals, so it can show facts while withholding interpretation. Traditional interpretations have no established scientific predictive validity. Hosted generative inference remains disabled. [Model experiments](docs/architecture/grounded-composition-results.md) and vector ranking are outside the ordinary serving path.

## Membership and consultations

[Free and Plus](docs/architecture/v2-f-subscriptions.md) control access to features independently of account roles. The [mock checkout](docs/architecture/v2-g-billing.md) supports renewal, payment history and non-fiscal receipts. Professional is planned and unavailable. Prices are illustrative.

![Plan comparison showing Free, Plus and an unavailable Professional tier](docs/media/readme/membership.webp)

<details>
<summary><strong>Explore the marketplace, referrals and support</strong></summary>

![Astrologer directory with time zone, appointments and history tabs](docs/media/readme/marketplace.webp)

Users can [find an approved listing](docs/architecture/v2-h-marketplace.md), request a time and revoke chart access. A booking does not start a live consultation. [Referrals and support](docs/architecture/v2-j-growth-support.md) include offers, bilingual help and private tickets. [Analytics](docs/architecture/v2-i-analytics.md) use synthetic activity throughout the demo.

</details>

## Mobile and Nepali

<p align="center">
  <a href="docs/media/readme/landing.webp"><img src="docs/media/readme/landing.webp" width="40%" alt="Nepali landing page with a birth chart action and illustrated sage"></a>
  <a href="docs/media/readme/nepali.webp"><img src="docs/media/readme/nepali.webp" width="40%" alt="Mobile Panchang in Nepali with Bikram Sambat dates and transit filters"></a>
</p>

Switch between English and नेपाली in the browser. Kundali and Milan PDFs include searchable text in both languages. The progressive web app (PWA) caches only the offline page and three public brand icons. Charts, reports, API responses and account pages stay out of the service worker cache.

## Architecture

~~~mermaid
flowchart TD
  UI["Next.js · User / Astrologer / Admin"] --> API["FastAPI"]
  API --> Auth["Authentication and authorization"]
  Auth --> Calc["Deterministic calculations"]
  Calc --> Facts["Structured chart facts"]
  Facts --> A["Evidence and Assistant"]
  A --> R["Practitioner review"]
  R --> Q["Admin quality oversight"]
  Auth --> B["Subscriptions and mock billing"]
  Auth --> M["Marketplace and support"]
  A --> DB[("PostgreSQL + pgvector")]
  B --> DB
  M --> DB
  Q --> DB
~~~

The diagram follows selected requests and data dependencies. The calculator never imports the AI layer. The [system design](SYSTEM_DESIGN.md) covers session handling, review and retrieval. Hosted inference is disabled.

| Layer | Technology |
| --- | --- |
| [Web](frontend/package.json) | Next.js 16 App Router, React 19, TypeScript, next-intl |
| [API and astronomy](backend/pyproject.toml) | Python 3.11–3.12, FastAPI, Pydantic, Swiss Ephemeris via swisseph-ffi |
| [Storage](backend/migrations/versions) | PostgreSQL, pgvector, SQLAlchemy, Alembic · 24 migrations through 0024 |
| Verification | pytest, Ruff, mypy, import-linter, ESLint, Playwright |

## Release status

**24 December 2026** · All [11 planned V2 milestones](docs/architecture/v2-roadmap.md) and V2-K.1 security maintenance are complete within the authorized scope. The supervised synthetic academic demonstration is conditionally ready. **Private pilot on hold · Commercial deployment blocked.**

| Evidence | Recorded result |
| --- | --- |
| [V2-K · 23 Dec](docs/architecture/v2-k-release-qualification.md) | Broad backend run passed 3,124 tests with 66 opt-in skips. The three-panel journey, offline cache checks and isolated restore passed. |
| [V2-K.1 · 24 Dec](docs/architecture/v2-k1-security.md) | Next.js 16.5.3. All 159 frontend tests passed without skips. Lint, types, build and targeted connected checks passed. The broad backend suite was not repeated. |
| [Academic Prototype](progress.md) | 332 historically approved knowledge revisions remain separate from the disposable V2 demo. V2-K.1 did not revalidate them. |

The [external release checklist](docs/architecture/v2-k-release-checklist.md) tracks independent security, language, practitioner and accessibility reviews, content rights and operations. Real payment gateways require separate merchant and provider qualification.

## Getting started

### Unified V2 demonstration

Use the authorized private Windows workstation only. Obtain explicit permission before database access. Start with a disposable browser profile on D:, synthetic records and no password sync. Never forward either loopback port.

<details>
<summary><strong>PowerShell · prerequisites, startup, protected sign-in and shutdown</strong></summary>

Follow the [workstation prerequisites and lockfile refresh steps](docs/architecture/unified-v2-demonstration.md#prerequisites) first. The launcher needs the prepared backend and frontend dependencies, local PostgreSQL 18.4, vector 0.8.7 and btree_gist. It provisions a new disposable cluster. Run one supervisor at a time.

~~~powershell
Set-Location D:\SYP\Kundali
. .\scripts\env.ps1
.\scripts\unified-v2.ps1 Start -Synthetic
.\scripts\unified-v2.ps1 Status
~~~

Wait for **Ready**, then open `http://127.0.0.1:3271/login`. Retrieve the current Windows user's protected credential object in a private, unrecorded console.

~~~powershell
$login = .\scripts\unified-v2.ps1 Credential -Account admin
$login.UserName
~~~

Use a trusted local sign-in tool and clear the variable with `$login = $null` afterward. See the [private sign-in instructions](docs/architecture/unified-v2-demonstration.md#start-and-sign-in) for manual entry. Use separate browser profiles for `admin`, `astrologer` and `user`. Keep credentials out of recordings, transcripts and clipboard history.

Stop the session before leaving the workstation and confirm the status.

~~~powershell
.\scripts\unified-v2.ps1 Stop
.\scripts\unified-v2.ps1 Status
~~~

</details>

<details>
<summary><strong>Developer installation and local checks</strong></summary>

From the repository root in PowerShell, use the project virtual environment and D-drive caches.

~~~powershell
. .\scripts\env.ps1
.\scripts\verify_env.ps1
Push-Location backend
uv sync --group dev
uv run ruff check .
uv run mypy --strict app/calc
uv run lint-imports
uv run pytest tests/unit/test_ayanamsha.py
Pop-Location
Push-Location frontend
npm ci
npm run lint
npm run build
Pop-Location
~~~

For a synthetic calculation, run the CLI from the root. See the [engine guide](docs/architecture/calc-engine.md) and [optional ephemeris downloader](scripts/download_ephemeris.py) for data files and fallback provenance.

~~~powershell
uv run --directory backend python ..\scripts\chart_cli.py --date 2000-01-01 --time 12:00:00 --lat 27.7172 --lon 85.3240 --tz Asia/Kathmandu
~~~

Review the [database guide](docs/architecture/DATABASE_SETUP.md) before any separately authorized infrastructure or connected tests.

</details>

**Historical academic Prototype** · The [original walkthrough](docs/architecture/academic-demonstration.md) uses separate data and approvals. Keep it stopped during unified V2 sessions.

## Repository guide

[backend/app](backend/app) contains calculations, APIs, evidence and jobs. [frontend/src](frontend/src) contains routes, components and translations. [fixtures](fixtures) holds test inputs, [scripts](scripts) provides operator tools and [docs](docs) records design and qualification.

## Documentation

- **Scope** · [Project plan](docs/Kundali_Project_Plan.md) · [Product](PRODUCT.md) · [Design](frontend/DESIGN.md)
- **Engineering** · [Architecture index](docs/architecture/README.md) · [Decision records](docs/adr/0001-record-decisions.md) · [Assistant contract](docs/architecture/grounded-chat-api.md)
- **History** · [Development log](docs/log.md) · [Progress and remaining work](progress.md) · [Changelog](CHANGELOG.md)

## License and authorship

**[gyr0byte](https://github.com/gyr0byte)** · Software Year Project · Nepal

Kundali uses the [GNU Affero General Public License v3.0](LICENSE). Astronomical calculations use Swiss Ephemeris by Astrodienst AG. The [Celestial Heritage inventory](frontend/BRAND-ASSETS.md) credits the artwork, bilingual lettering and typefaces.

[Back to the demonstration ↑](#demonstration)

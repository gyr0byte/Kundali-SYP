# Kundali

**Supervised local academic demonstration** · [Start the unified viva session](docs/architecture/academic-demonstration.md) · [Connected verification and 13-feature matrix](docs/architecture/product-qualification.md) · [Licensing and release prerequisites](docs/architecture/academic-release.md)

Kundali is a full-stack Vedic astrology web application designed to generate astronomically accurate birth charts and provide transparent, verifiable interpretations. The system is architected around human-in-the-loop review, source provenance, and strict layer isolation between astronomical calculation and AI-assisted interpretation.

Kundali computes chart facts first. The ordinary Assistant uses deterministic rules and approved evidence. It can ask for clarification or withhold an unsupported explanation. Experimental language models and vector ranking remain outside ordinary serving.

---

## Project Status

| Area | Current capabilities |
| --- | --- |
| Calculation | Deterministic sidereal charts, Whole Sign houses, nakshatra/pada, AD and bounded BS conversion, three-level Vimshottari Dasha, and transit positions, ingresses and natal overlays. Exact, approximate and unknown birth times have distinct result modes. |
| User workspace | Bilingual landing, registration and sign-in, encrypted birth profiles, North and South Indian SVG charts, a synchronized placement table, grounded assistant and citations, consent-based review, transit preferences, notifications, and account JSON export and erasure. |
| Practitioner and administration | Application and approval, review assignment and decisions, account and audit management, review oversight, and separate administrator knowledge inspection and publication controls. |
| Interpretation | Local structured selection and approved citations, with abstention on unsupported questions. Hosted inference experiments are separate from the application serving path. |

The browser also supports chart history and downloads, password recovery and password change. Practitioner contributions and Admin quality views have local workflows. Real practitioner promotion, [live email](docs/architecture/transactional-email.md), push delivery, independent evaluation and public deployment remain outside the qualified demonstration.

See the [Milestone 19 frontend acceptance report](docs/architecture/frontend-acceptance-19.4.md), [system design](SYSTEM_DESIGN.md), and [project plan](docs/Kundali_Project_Plan.md).

## Quick Start

### 1. Environment Isolation (PowerShell on Windows)
All tool installations and package caches must be redirected to `D:\DevCache`.
```powershell
. .\scripts\env.ps1
powershell -File .\scripts\verify_env.ps1
```

### 2. Backend Setup & Tests
```powershell
# Sync dependencies
cd backend
uv sync --group dev

# Run automated tests
uv run pytest

# Run code style check
uv run ruff check .

# Run the strict calculation-module type check
uv run mypy --strict app/calc

# Run architecture boundary check
uv run lint-imports
```

### 3. Ephemeris Data Files (Optional but Recommended)
To run with sub-arcsecond precision, download the Swiss Ephemeris .se1 data files from the official repository into `backend/ephe/`:
```powershell
# From project root
. .\scripts\env.ps1
uv run python scripts/download_ephemeris.py
```
*(Without these files, the engine falls back to Moshier analytical mode and reports `"moshier"` provenance).*

### 4. Run the Calculation CLI
```powershell
# From project root
. .\scripts\env.ps1
uv run --directory backend python ..\scripts\chart_cli.py --date 2000-01-01 --time 12:00:00 --lat 27.7172 --lon 85.3240 --tz Asia/Kathmandu
```

### 5. Frontend Setup
```powershell
cd frontend
npm install
npm run dev
```
Run `npm run lint` and `npm run build` from `frontend` to check the frontend.

---

## Repository Layout

```
kundali/
├── backend/                  Python API, calculation engine, services, and tests
│   ├── app/                  Source packages (calc, ai, db, api, core, jobs, knowledge)
│   ├── tests/                Unit and regression test suites
│   ├── pyproject.toml        Python project configuration and dependencies
│   └── uv.lock               Locked dependency tree
├── frontend/                 Next.js App Router web application
│   ├── src/                  App routes, UI components, and i18n dictionaries
│   ├── package.json          Node.js dependencies and scripts
│   └── tsconfig.json         TypeScript compiler configuration
├── docs/                     Architecture specifications, ADRs, and guides
│   ├── adr/                  Architecture Decision Records
│   ├── architecture/         Calculation engine, database setup, and pipeline docs
│   └── proposal/             SYP proposal notice
├── fixtures/                 Test fixtures for regression testing
│   ├── charts/               Public synthetic golden-master engine snapshots
│   ├── charts_private/       Private benchmark reference charts (git-ignored)
│   └── knowledge_samples/    Knowledge base test samples
└── scripts/                  Developer utilities and operational scripts
    ├── chart_cli.py          Birth chart calculation CLI
    ├── download_ephemeris.py Swiss Ephemeris data download utility
    ├── env.ps1               PowerShell cache redirection script
    ├── verify_env.ps1        Environment diagnostic check
    └── check_db.py           Database readiness checker
```

---

## Documentation

* [Architecture Index](docs/architecture/README.md)
* [Calculation Engine Specification](docs/architecture/calc-engine.md)
* [Database Setup Guide](docs/architecture/DATABASE_SETUP.md)
* [Architecture Decision Records](docs/adr/0001-record-decisions.md)
* [Original Project Plan](docs/Kundali_Project_Plan.md)
* [Changelog](CHANGELOG.md)

---

## Licence

This project is licensed under the **GNU Affero General Public License v3.0** (GNU AGPL-3.0). See [LICENSE](LICENSE) for the full license text.

**Why AGPL-3.0?**
The calculation engine uses `swisseph-ffi`, which incorporates the Swiss Ephemeris C library developed by Astrodienst AG. The Swiss Ephemeris is published under the GNU AGPL-3.0 (with dual-licensing options), requiring derivative applications and network services utilizing it under the open-source license to also be licensed under GNU AGPL-3.0.

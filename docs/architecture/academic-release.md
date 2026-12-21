# Supervised academic release

## 21 December 2026 decision

**Preparation is complete for supervised academic demonstrations in Nepal** using synthetic accounts on the existing loopback Prototype. The release uses application revision `6eed69a7d76b05bb20849c427b86dfc57c28a295` with deterministic responses, including the [Milan summaries](milan-summary.md), and the existing 332 approved knowledge revisions. Each session still requires owner authorization under the [owner checklist](academic-owner-checklist.md). Follow the [walkthrough](academic-demonstration.md) and stop if startup checks fail.

The owner confirmed completing personal application testing and reported that a friend informally reviewed and approved the outstanding materials. No written individual decisions are available. The review date, exact versions reviewed, qualifications, independence and scope of that approval remain unconfirmed. The [reviewer confirmation form](academic-review-confirmation.md) leaves those details open. This report establishes no independent practitioner acceptance.

The [candidate assessment](academic-candidate.md) and [qualification record](product-qualification.md) describe earlier checks on their recorded versions. This documentation update did not requalify the application, repeat hosted studies, access databases or change approvals.

**Public release remains on hold.** Keep real records, redistribution, new knowledge publication, hosted serving and wider deployment outside this release. Milan and Panchang remain academic only. Practitioner findings, table rights, almanac agreement and independent bilingual assessment remain open. The [distribution review](#distribution-review) and [operator actions](#operator-actions-still-outstanding) still apply.

## Historical academic release record · Phase 8.1

14 December 2026 · [Operator guide and feature matrix](academic-demonstration.md)

Use signed code **d2ef38d2167e45e8ca83abc6fb6bf1c9a51f36a0** based on [Phase 7 closure](assistant-phase7-closure.md) at `751bd00da0dde1d1d12cbc18e2ad823dcda94385`. The accompanying documentation commit changes no runtime code. Verify both signatures against the operator's trusted SSH signing key. No deployment, clean installation or connected requalification is claimed.

## Repeat the offline checks

Use this existing D: checkout, Windows x64, Python 3.12.10 (project allows 3.11 and 3.12), uv 0.13.0, Node 24.12.0 and npm 11.6.2. Use a clean shell without provider, API, database or demonstration overrides. Check no dotenv files are present. Stop any dev servers before building.

```powershell
Set-Location D:\SYP\Kundali
. .\scripts\env.ps1
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:npm_config_offline = 'true'
Set-Location backend
uv lock --check --offline
uv sync --check --locked --offline --extra embeddings
.\.venv\Scripts\python.exe -B -m pytest --noconftest -p no:cacheprovider -q tests/unit/test_phase2_packet.py
Set-Location ..
.\backend\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -q scripts/test_academic_demo.py
Set-Location frontend
npm.cmd ls --depth=0
npm.cmd run build
.\node_modules\.bin\tsc.cmd --noEmit --incremental false
.\node_modules\.bin\eslint.cmd src
Set-Location ..
```

Stop on failure. The Python check matched 111 installed packages with the existing optional dependencies included. Checking the base profile alone proposed removing 25 extras. Do not sync or load models. FastAPI 0.143.0, Uvicorn 0.54.0, SQLAlchemy 2.1.4, Alembic 1.20.0, psycopg 3.3.6, Python pgvector 0.5.1, tzdata 2026.5 and swisseph-ffi 1.0.0 were installed. Next 16.4.6, React and React DOM 19.3.0, TypeScript 5.9.3 and ESLint 9.39.5 were present. npm also reported extraneous @img/sharp-wasm32 0.35.5, @napi-rs/wasm-runtime 1.2.5 and @tybys/wasm-util 0.10.4.

**Result.** Production compilation, TypeScript and all 30 pages passed with existing node_modules. Frontend source lint, separate type check, ten mocked Windows launcher tests, two offline corpus controls, targeted Ruff lint and formatting, mypy with untyped bodies checked, PowerShell parsing and synthetic credential projection passed. No empty-environment install, cache completeness test or production artifact login was performed. A fresh machine also needs independently provisioned secrets, data, native libraries and the external editorial supervisor. Production auth requires HTTPS. Both supervised launchers use loopback Next dev and FastAPI with proxy headers disabled. Never relax production cookies for a rehearsal.

### SHA-256 inventory

Compare local files with `Get-FileHash -Algorithm SHA256`. The Git lock hash uses LF bytes. The Windows copy is listed separately. Cache paths below are relative to `D:\DevCache\Kundali`. Do not package private directories.

| File | SHA-256 |
| --- | --- |
| backend/uv.lock | `770c54700fbc9d75e8931651a51a68c6c879aa4379de6ae65f055b175346a704` |
| frontend/package-lock.json (Git) | `03ef0353039d2a8a7ecd25b71f57ef0d203e3a7b293ee186dbfe71854d0a75e2` |
| frontend/package-lock.json (CRLF) | `e2853303e6216918918f96a268db5c0ba232d44015c757d356bde101de26b6c8` |
| swisseph_ffi/libs/windows-x64/swe.dll in the venv | `17f2bc4249f850aabd801e9fb586f5913818576dabceab883611074f173bdd1a` |
| backend/ephe/seas_18.se1 | `a2cd8fc33807c78ca9a700c91c2e042258b12fc4796519e00781440b5ad8b2e2` |
| backend/ephe/semo_18.se1 | `1ca07bd67c24374d77226180c20a4f9996cba013697894810518e7eb582ca4f7` |
| backend/ephe/sepl_18.se1 | `ca1393ceab3a44fbc895887cf789c68819ae6a1cbc9b22225872dbe4ccd99a66` |
| pg-qualification-0017/overlay/vector.dll | `a0eb188cf86f150f9a229715168bd89a35c284ba10720457a6c42b87b35ec2f6` |
| editorial-nepal/local.ps1 | `2415e5b42b1203ef3f65fbc4ab9d4974eb6b59892ec9a8a32049d843338421ca` |
| editorial-nepal/serve.py | `3ad3a017e3347461ec99297e91f9cac351fc13c3cbd6f6b997c61d85eef6d91f` |
| readiness-c8d8ede/calculation/calculation-quality-v1.json | `5e2e47d074ce05d21a0ebcd67665832c47e2b11f31ac6965759758660044576c` |
| hosted-assistant/coverage-readiness-regression/ai-quality-v1.json | `2b5796881116380e472b5def3c53b117555fc862ef41c4c4ee65cb8a847c9659` |

The [engine](../../backend/app/calc/ayanamsha.py) resolves backend/ephe directly. File presence does not establish the returned calculation mode. The selected integrated quality reports are historical. Check hashes before presenting metrics because the supervisor can fall back to older directories.

### Configuration and panel review

- The [supervisor](../../scripts/academic_demo.py) passes a restricted child environment. Start now projects port, runtime and editorial secrets, JWT, Fernet and OID only from the protected configuration. The account map stays out of the Python launch payload. Stop retains executable, command line, data directory, host, PID and port checks. A bind probe is momentary. Wait for actual readiness.
- Both configurations specify PostgreSQL 18.4 binaries under D:\PostgreSQL\bin, loopback TLS and a shared pgvector 0.8.7 extension overlay. The checker requires installed vector and the supervisors require `0020_quality_observations`. Confirm restricted grants on a separately approved connection. The API receives `ENVIRONMENT=dev`, `DATABASE_URL`, `KUNDALI_EDITORIAL_DATABASE_URL`, `KUNDALI_DB_CA_FILE`, `JWT_SECRET`, `ENCRYPTION_KEY`, `CORS_ALLOWED_ORIGINS` and `KUNDALI_FRONTEND_ORIGIN`. Web receives the matching origin and `KUNDALI_API_BASE_URL` and `NEXT_PUBLIC_API_BASE_URL` ending in /api/v1.
- Only 3196 sets the Milan and Panchang academic flags, database-bound Tier 1 identifier, review agreement, synthetic quality telemetry, report directories and hosted demo status flags. Its matching public flags and `KUNDALI_INTEGRATED_NEXT` select the integrated UI and .next-academic. Editorial uses .next. Mail, transit email and scheduler are off in both. Leave all launch values under supervisor control.
- Reviewed [User navigation](../../frontend/src/components/user/UserChartWorkspace.tsx), [chat and consent](../../frontend/src/components/user/GroundedChat.tsx), [Astrologer](../../frontend/src/components/astrologer/AstrologerWorkspace.tsx) and [Admin](../../frontend/src/components/admin/AdminWorkspace.tsx) against the built routes. Advanced readings use Assistant prompts. Review, contributions and source management use panel sections. Optional calculations depend on capability checks. No confirmed broken destination or misleading active LLM label surfaced. Legacy LLM placeholder strings belong to unused SecondaryContractTabs. Generation labels describe conditional results. No UI change or current browser test. Prior browser evidence is limited to the [integrated exercise](integrated-acceptance-traceability.md) and [isolated Assistant checks](assistant-connected-qualification.md).

## Distribution review

This inventory records project decisions. It grants no new rights.

| Use | Existing record and remaining gate |
| --- | --- |
| Local study and controlled Nepal demonstration | Use approved revisions in place with synthetic identities. [Academic publication](academic-assistant-acceptance.md) records Iyer’s 1885 Bṛhat Jātaka and 1884–85 Bṛhat Saṃhitā editions, project adaptations, bilingual translations and Tier 3 lessons. Preserve edition, locator, purpose, attribution and withdrawal. Modern Parāśara and Phaladīpikā translations remain outside clearance. |
| Public source code | Keep [AGPLv3](../../LICENSE), applicable notices and corresponding source. [Maitreya8](ashtakoota-maitreya-methodology.md) incorporation was authorized on the elected GPLv3 terms. Preserve [GPL text](../../licenses/GPL-3.0.txt) and [sambat Apache notice](../../backend/app/calc/calendar_data/NOTICE). Review locked direct and transitive licenses, native binaries, fonts and [asset provenance](../../frontend/BRAND-ASSETS.md) before packaging. No blanket dependency clearance. |
| Public application hosting | Resolve AGPL network source access and Swiss Ephemeris licensing for the intended build. Installed swisseph-ffi declares AGPL-3.0-or-later. The README records a commercial alternative for Swiss Ephemeris. No commercial grant assumed. Confirm audience, territory, content rights and independent Milan and [Panchang](panchang-convention-validation.md) qualification. |
| Redistribution of data and knowledge | Separately establish .se1 redistribution, edition and scan terms, translation and adaptation rights for each destination. Keep local files, private evidence and database dumps out of bundles. Operator-reported practitioner acceptance supplies neither authorship nor contributor release rights. Real promotion needs contributor permission, attribution, independent authorization and tested withdrawal, erasure and restore. |
| External processing | No provider or off-site processing approval follows from academic display. Require separate rights, consent, location, retention and processor decisions. Keep inference ledgers closed. |

## Phase 8.2 prerequisites only

1. Decide the audience, geography, budget, provider, domain, service topology, availability and loss targets. Resolve the [plan](../Kundali_Project_Plan.md) scope with the supervisor, including deterministic serving, missing independent practitioner, native Nepali and reader evaluation, and [generation limits](assistant-release-assessment.md).
2. Follow [database setup](DATABASE_SETUP.md) and [release checks](operational-release.md). Restrict network access, verify target, CA and hostname, TLS and SCRAM, test denials, separate migration owner from runtime, editorial and worker identities. Confirm exact schema, extension, grants, erasure and withdrawal triggers. Leave academic flags and unauthorized workers off.
3. Assign custody, independent recovery and rotation for JWT, Fernet, backup and mail keys. Redact requests and secrets. Test HTTPS redirects, trusted proxy hops, exact Origin and CORS allowlists, X-Kundali-CSRF, Secure HttpOnly SameSite=Lax refresh cookies scoped to /api/auth, rotation, logout, private caching and cross-account denial.
4. Qualify [offline recovery](durable-recovery.md) off host. Address Windows CurrentUser DPAPI dependence. Encrypt and isolate backups, seal the journal, independently pin the latest trusted cutoff, restore into quarantine and replay restrictions. Check erasure, consent, withdrawal, stale sessions and unaffected records before reopening. Ordinary post-backup edits can be lost. Agree retention, destruction and timed restore targets.
5. Deploy compatible storage, export, restore and UI readers before new writers. Historical readers reject some calculation and overview records. Monitor /health separately from database readiness, error and abuse rates, lockouts, worker lag, overdue purges, mail retries and backup age. Approve [retention](privacy.md), purge grants and schedules even with transit disabled.
6. Name incident and rollback owners. Rehearse closing ingress, stopping workers, preserving sanitized evidence, rotating compromised secrets and restoring a compatible signed reader or repairing forward. Avoid destructive downgrades. Require data, authorization and health checks before explicit reopening approval.

## Operator actions still outstanding

- **Phase 7.5B** remains at `D:\DevCache\Kundali\pg-qualification-0017\run-75qtnu0j`. Read-only pg_controldata returned system identifier `7719154966626273244` and shut down. No postmaster.pid or matching PostgreSQL command was found. Automatic approval review previously blocked cleanup. An authorized operator must obtain explicit removal clearance for this exact run, recheck the resolved path, no redirection, identifier, stopped state and absent listeners/processes (original database port 49407), then use the approved cleanup process and record completion. Never target the parent or shared overlay. No deletion attempted.
- **Historical review ends 19 December 2026 at 23:59 Nepal time.** Stop access then. Keep its [authorization](generative-foundation.md) and disposal accounting separate. Do not apply the newer script to historical materials.
- **Phase 7.4B ends 21 December 2026 at 20:00 Nepal time.** Follow the [operator expiry procedure](assistant-release-assessment.md#protected-assessment-and-operator-expiry), including after reboot. Verify clock, owner, root, script digest, closed receipt and allowlist before checking. The timer cannot survive reboot. Never open expired content. At cutoff reconcile only outstanding allowlisted items, verify zero remaining and retain the receipt. No extension, early deletion or independent judgment occurred.

# PostgreSQL setup on Windows

Run FastAPI and Next.js natively on Windows. From the repository root, dot-source `. .\scripts\env.ps1` before invoking the existing virtual environment. Keep the environment, dependencies, certificates, caches, temporary files and generated artifacts on D:. Managed PostgreSQL is preferred. Use the direct Neon development endpoint. Native PostgreSQL is an alternative when it meets the same verification requirements.

## Verified development database

Manual verification covered Neon Singapore PostgreSQL 16.16 over a direct connection with certificate and hostname verification and required channel binding. Migrations `0001` through `0003` were applied, pgvector is installed, and effective grants were verified for the dedicated migration and restricted runtime roles. All 38 focused offline tests and all four live PostgreSQL integration tests passed.

The restricted runtime role passed the application settings and SQLAlchemy engine smoke test. The developer verified DPAPI credential storage and loading in a fresh PowerShell session, plus validation of the stable JWT and Fernet keys. FastAPI startup, health, registration, login, authenticated profile listing, creation, retrieval and deletion passed. Reading the deleted profile returned HTTP 404. PostgreSQL persisted `auth:register`, `profile:create` and `profile:delete` audit events.

Transaction hardening passed 103 focused offline tests and all nine cases in a separate disposable PostgreSQL concurrency suite (66.50 seconds, exit code 0). Live checks covered duplicate refresh consumption and family revocation, refresh racing with logout and password reset, last-active-admin protection, overlapping approval and activation changes, and rollback when an audit write fails. Alembic compatibility, pgvector and encrypted profile CRUD passed again. No new migration was required. Ruff, formatting, mypy and whitespace checks passed. The known Starlette/httpx deprecation warning remains.

At this historical checkpoint access JWTs could remain valid until expiry. The current [session checks](auth-design.md) enforce family revocation. Strict reuse detection can revoke a token family after a legitimate duplicate refresh request. Direct SQL writers can bypass application locks. Full browser-to-database verification and a portable, secure Fernet recovery backup remain pending. The migration role retains elevated development-only privileges. The disposable concurrency database retains its migrated schema and synthetic test data. The earlier integration database and synthetic development account also remain in place.

| Role | Purpose and grants |
|---|---|
| `neondb_owner` | Original Neon administrator. Use for role and database administration only. |
| `kundali_dev_migrator` | Owns the application tables and `alembic_version` on development. Use for Alembic DDL and explicit post-migration grants only. |
| `kundali_dev_app` | Runtime application role: CRUD on `users`, `refresh_tokens`, `password_reset_tokens`, `astrologer_profiles`, and `birth_profiles`; `SELECT`/`INSERT` on `chart_snapshots` and `audit_logs`; `SELECT`/`INSERT`/`UPDATE` on `review_items`; `SELECT`/`INSERT` + column-scoped redaction `UPDATE` on `review_decisions`; `SELECT`-only on `alembic_version`, knowledge, display-approval (after `0009`), and vector tables. No database `CREATE`, schema `CREATE`, or `neon_superuser` membership. |
| `kundali_dev_editorial` | Separate out-of-band editorial/publication role (provisioned for `0009`): `SELECT`/`INSERT`/`UPDATE` on `knowledge_sources`, `knowledge_chunks`, and `knowledge_display_approvals`; `SELECT`/`INSERT` on `audit_logs`; `SELECT`-only on `users`; `SELECT`/`UPDATE` on `review_items` and `SELECT` + column-scoped redaction `UPDATE` on `review_decisions` (for rights-withdrawal cleanup). No `UPDATE` on `users`, no `DELETE`/`TRUNCATE`/DDL, and zero access to private profile/auth tables. |

## Private PowerShell configuration

Load these values into the current PowerShell process from an approved secret store. Start tooling from that same shell. Keep values out of shell history, transcripts, command-line arguments, IDE logs, machine-wide environment variables and real `.env` files.

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | Direct approved development endpoint. Use `postgresql://` or `postgresql+psycopg://`. Omit TLS parameters or set `sslmode=verify-full&channel_binding=require`. The shared policy enforces both. A provider URI with `sslmode=require` needs to be corrected privately. |
| `KUNDALI_DB_CA_FILE` | Absolute path on D: to a trusted PEM CA bundle. Use an approved source and verify provenance. Use the server's DNS hostname for hostname verification. |
| `KUNDALI_DB_MIGRATION_TARGET` | Independently confirm the approved target in the provider console, in `hostname:port/database` form. Do not derive this confirmation from the connection string. |
| `JWT_SECRET` | Stable development-only signing secret from at least 32 cryptographically random bytes. Use a separate production secret. Rotation invalidates existing access tokens. |
| `ENCRYPTION_KEY` | Development-only Fernet key generated once with `Fernet.generate_key()`. Keep it stable and back it up securely. Rotation requires planned re-encryption of existing ciphertext. |

The client requires certificate and hostname verification, SCRAM channel binding and a five-second connection timeout. The explicit PEM bundle avoids relying on Windows system trust discovery. Client TLS is inspected through Psycopg.

### Load runtime credentials with DPAPI

In a dedicated Windows PowerShell backend shell, run from the repository root:

```powershell
. .\scripts\load-dev-secrets.ps1
Set-Location .\backend
.\.venv\Scripts\python.exe -B -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

Use Uvicorn factory mode (`app.main:create_app --factory`) as the sole supported backend startup command. `app.main` does not export a module-level ASGI instance, so offline imports remain credential-independent while startup or configuration failures fail fast with sanitised diagnostics. The loader uses the current Windows account's DPAPI context to open `runtime-db.dpapi`, `jwt-secret.dpapi`, and `encryption-key.dpapi` in `D:\DevSecrets\Kundali`. It uses `D:\DevCache\Certificates\cacert.pem`, selects `ENVIRONMENT=dev`, configures `CORS_ALLOWED_ORIGINS=["http://localhost:3000"]` for local Next.js browser development (leaving the production default `[]` unchanged), and rejects DSNs that do not identify the restricted runtime role on a direct Neon hostname. Confirm separately that the stored DSN targets the development branch. On success it replaces the process credentials and clears the known administrator, migration, test, and libpq routing overrides. On validation failure it leaves the existing environment intact. Stop if the loader reports an error. Close the dedicated shell after use because the backend and its children inherit plaintext environment values.

The DPAPI files are account-bound local copies. Keep a separate secure, recoverable backup of the original stable Fernet key. Replacing it without re-encrypting existing rows makes birth profiles unreadable. Do not use the runtime loader for migration or test credentials.

### Initialize a passwordless Neon role

Neon documents plaintext input for SQL password changes over a verified connection and rejects precomputed SCRAM verifiers, including clients that submit a verifier through `\password`. Console reset may fail when the SQL-created role has never had a password. For an authorized initialization, use the administrative role on the development branch to set a disposable password on the existing role, require commit acknowledgement, then promptly rotate the disposable password through the Console. Keep the final runtime credential out of SQL. A password literal may appear in provider-side logs. If initialization or commit fails, report only the operation stage and SQLSTATE and reconcile the result before retrying. [Neon role management](https://neon.com/docs/manage/roles#manage-roles-with-sql)

## Migrations and readiness

Offline SQL preview works without secrets. Run from `backend`:

```powershell
.\.venv\Scripts\python.exe -B -m alembic upgrade head --sql
```

Only run live commands when explicitly authorized. Verify branch and database in the provider console. Use a development-only migration role with DDL and extension privileges and no production access. Use a narrower role for application runtime. From the repository root, run the read-only checker:

```powershell
.\backend\.venv\Scripts\python.exe -B .\scripts\check_db.py
```

Exit codes are `0` for ready, `1` for reachable with incomplete schema or extension, `2` for invalid configuration, and `3` for connectivity or inspection failure. The checker needs no JWT or Fernet key.

Readiness requires revision `0015_assistant_conversations`, installed pgvector, the review, knowledge display approval, transit alert and scheduler checkpoint tables, the encrypted outbox and current-reset index, transit email markers and provider cooldowns, the two saved-conversation tables, and the enabled account-erasure trigger. Apply the designated account, transit email and conversation grants on the confirmed target. [Transactional email migration](transactional-email.md#durable-delivery) · [Saved-conversation migration and grants](saved-conversations.md#deployment-boundary)

For transit email verification, use a fresh disposable loopback PostgreSQL database with verified TLS. Confirm the target and upgrade through `0014_transit_email` as the migration owner. Apply the existing alert, scheduler and account-email grants, then apply the transit-email grant script with distinct `app_role` and `mail_role` variables. The runtime and scheduler share the application role. The mail role gets only the added notification and consent columns and cooldown access. Keep `TRANSIT_EMAIL_ENABLED=false` except for approved local console simulations. On downgrade, pending transit jobs and their delivery markers are dropped. Account email jobs remain. Apply migrations and grants to hosted environments only under separate authorization. [Transit email grants](../../scripts/grant-transit-email.sql)
The checker reports recognized earlier revisions by name. For example,
`0010_transit_alerts`, `0009_knowledge_publication`, `0008_astrologer_reviews`, `0007_knowledge_embeddings`, `0006_knowledge_corpus`, and
`0005_resolved_bs_profiles` are recognized and return exit code `1`.

To apply migrations, run the Alembic command above from `backend` without `--sql`, then rerun the checker. Revision `0003_enable_pgvector` creates the PostgreSQL extension `vector` if absent. Availability and permission to install are separate. Downgrade retains the extension because it may predate the migration or be shared.

The migrator needs `USAGE` and `CREATE` on the target schema and ownership, directly or through an approved owner role, of objects that it alters or drops. Database-wide CREATE and broader role memberships are unnecessary for ordinary table migrations. Check extension-specific grants separately when a future migration installs or updates an extension. Explicitly grant the runtime role the intended access to newly created objects from the owning role and verify the effective grants. Keep DDL with the migrator and preserve audit append-only and migration-history read-only access. Alembic currently emits a generic sanitized error on live failure. A future improvement is to report the operation stage and allowlisted SQLSTATE without exception text, query parameters, or connection details.

### BS profile migration

Revision `0005_resolved_bs_profiles` replaces the check constraint on
`birth_profiles` so a BS profile can store its encrypted Gregorian date. AD
profiles still require an encrypted Gregorian date. The migrator needs
ownership of `birth_profiles`. Existing runtime grants cover the change.
Legacy pending BS rows stay pending until their owner successfully saves them.
The migration does not backfill rows or rewrite snapshots. Downgrade refuses
to restore the old constraint while resolved BS rows exist.

The populated PostgreSQL migration regression passed in 10.51 seconds. It
verified that upgrading from `0004` preserves encrypted AD and unresolved BS
profiles, their revisions, and the existing AD snapshot. The new constraint
accepted a resolved BS profile and rejected invalid calendar states.
Development migration `0005` and the readiness checker both exited 0.
The checker confirmed verified TLS, revision `0005`, and installed pgvector.

Live Playwright verification used the restricted development runtime role
with English at 1440 × 900 and Nepali at 375 × 812. Registration, login,
profile creation, Nepali digit input, server conversion, date validation,
editing, recalculation, and deletion passed. Equivalent AD and BS inputs
produced identical chart facts and fingerprints with distinct snapshot UUIDs.
Editing invalidated the active result and retained its historical snapshot.
Both profiles were deleted and all three snapshot URLs returned HTTP 404.
The browser reported zero uncaught JavaScript errors, network failures, or
horizontal overflow.

Two synthetic development accounts remain. The browser smoke test did not
independently query the resulting audit entries. Mobile planetary labels
still need more spacing in crowded chart cells. Live verification covers
the workflows and viewport sizes above.

### Chart snapshot migration and grants

Revision `0004_chart_snapshots` adds a profile revision counter and the `chart_snapshots` table. Existing profiles start at revision `1`. The migrator needs ownership of `public.birth_profiles` and `CREATE` on the target schema. After the migration, the table owner grants the development runtime role the following privileges:

```sql
GRANT SELECT, INSERT ON TABLE public.chart_snapshots TO kundali_dev_app;
```

The existing `birth_profiles` grants cover revision reads, row locks and edits. The development runtime role was verified to have `SELECT` and `INSERT` on `chart_snapshots`, with `UPDATE`, `DELETE` and `TRUNCATE` denied. The foreign key cascades from profile deletion without a separate runtime grant on snapshots. Downgrading `0004` drops all stored snapshots and their facts.

### Review tables migration and grants

Revision `0008_astrologer_reviews` adds `public.review_items` and `public.review_decisions`. The migrator needs `CREATE` on `public` (no new PostgreSQL extensions or sequences are created). After applying the migration from the owning/migrator role, grant the minimum runtime privileges to `kundali_dev_app`:

```sql
GRANT SELECT, INSERT, UPDATE ON TABLE public.review_items TO kundali_dev_app;
GRANT SELECT, INSERT ON TABLE public.review_decisions TO kundali_dev_app;
GRANT UPDATE (reviewer_note, proposed_text, notes_redacted_at) ON TABLE public.review_decisions TO kundali_dev_app;
```

`DELETE`, `TRUNCATE`, `REFERENCES`, and `TRIGGER` remain denied on both review tables, and `knowledge_sources`, `knowledge_chunks`, `embedding_builds`, and `knowledge_chunk_vectors` remain `SELECT`-only. Native verification passed 6 focused tests against disposable `kundali_test_reviews_retry` (109.08s). Development migration `0008_astrologer_reviews` applied cleanly, `scripts/check_db.py` returned exit code `0` with verified TLS, runtime permission verification for `kundali_dev_app` passed, and backend `GET /health` returned `status: ok`. See [astrologer-review.md](astrologer-review.md#7-native-postgresql-verification--development-grants).

Development migration `0004` applied successfully, the database checker returned exit code 0, and backend startup passed using the existing DPAPI loader. All 48 focused offline tests and all 12 disposable PostgreSQL integration tests passed. The live suite took 88.41 seconds and exited 0, covering concurrent duplicate saves, profile edits and deletions. Ruff lint and formatting, mypy, offline Alembic SQL generation and whitespace checks passed.

The live HTTP smoke test authenticated a synthetic account with the restricted runtime role and verified profile creation (`201`), chart calculation (`200`), the snapshot `Location` header, and snapshot retrieval (`200`). The stored result matched the calculated chart, including verified metadata and fact units. Recalculation reused the same snapshot. Cross-user access returned `404`, and parent deletion (`204`) made the snapshot return `404`. Full browser-to-database verification and portable Fernet recovery backup remain pending. Disposable test databases and synthetic development accounts remain in place.

### Knowledge publication migration and editorial role separation (`0009_knowledge_publication`)

Revision `0009_knowledge_publication` extends `public.knowledge_sources` and `public.knowledge_chunks` with accountable rights-clearance, editorial-review, publication, and withdrawal columns, adds `uq_knowledge_chunk_approval_binding`, and creates `public.knowledge_display_approvals`.

- **Legacy migration preservation (`0008 -> 0009`):** Existing immutable source/chunk content, digests, bibliography, rights JSON, and citations are preserved. Any legacy `enabled = TRUE` source release is fail-closed disabled (`enabled = FALSE`, `rights_clearance_status = 'pending'`), any legacy `editorial_status = 'approved'` chunk (lacking accountable `editorial_reviewed_at`) is reset to `'pending'`, legacy `'rejected'` chunks remain `'rejected'`, and zero rows are auto-inserted into `knowledge_display_approvals`.
- **Downgrade limitations (`0009 -> 0008`):** Downgrading drops `knowledge_display_approvals` and all accountable lifecycle columns, permanently losing approval, clearance, and revocation history stored there. Previously disabled legacy releases are **not** automatically re-enabled on downgrade; withdrawn sources retain `enabled = FALSE` and `rights_status = 'excluded'`.

Keep the web runtime role `kundali_dev_app` **`SELECT`-only** on all knowledge, approval, and vector tables (PostgreSQL 16 requires `UPDATE` privilege for `FOR SHARE`/`FOR KEY SHARE` row locks, so runtime review submission and practitioner claim/decision use transaction-level shared advisory locks `pg_advisory_xact_lock_shared(1263881796, 2)` instead of row locks on knowledge tables):

```sql
GRANT SELECT ON TABLE public.knowledge_display_approvals TO kundali_dev_app;
```

Controlled publication operations (`app.services.knowledge_publication_service`) run out-of-band under a separate least-privilege editorial role (`kundali_dev_editorial`). Administrator verification acquires the transaction-level administration advisory lock `pg_advisory_xact_lock(1263881796, 1)` followed by a fresh plain `SELECT` on `users` (no row lock or `UPDATE` privilege on `users`), and publication/withdrawal operations acquire the exclusive knowledge lifecycle advisory lock `pg_advisory_xact_lock(1263881796, 2)` before modifying knowledge or review tables. `kundali_dev_editorial` receives no `UPDATE` on `users`, no unrestricted `UPDATE` on `review_decisions`, no `DELETE`/`TRUNCATE`, no DDL, and zero access to private `birth_profiles`, `chart_snapshots`, `refresh_tokens`, `password_reset_tokens`, or `astrologer_profiles`:

```sql
GRANT SELECT, INSERT, UPDATE ON TABLE public.knowledge_sources TO kundali_dev_editorial;
GRANT SELECT, INSERT, UPDATE ON TABLE public.knowledge_chunks TO kundali_dev_editorial;
GRANT SELECT, INSERT, UPDATE ON TABLE public.knowledge_display_approvals TO kundali_dev_editorial;
GRANT SELECT, INSERT ON TABLE public.audit_logs TO kundali_dev_editorial;
GRANT SELECT ON TABLE public.users TO kundali_dev_editorial;
-- Required for mandatory active-record review evidence removal/redaction during rights withdrawal:
GRANT SELECT, UPDATE ON TABLE public.review_items TO kundali_dev_editorial;
GRANT SELECT ON TABLE public.review_decisions TO kundali_dev_editorial;
GRANT UPDATE (reviewer_note, proposed_text, notes_redacted_at) ON TABLE public.review_decisions TO kundali_dev_editorial;
```

- **Active-record removal vs. physical erasure:** Setting `review_items.evidence_payload = NULL` and redacting `review_decisions.reviewer_note` / `proposed_text` removes copied passage text and notes from active database rows so no application query can read them (reported as `review_evidence_erased=True` by the service). This is **logical deletion / active-record redaction**, not physical erasure of underlying PostgreSQL storage pages, MVCC dead tuples prior to `VACUUM`, Write-Ahead Log (WAL) segments, Neon branch history / point-in-time recovery snapshots, or offsite backups.
- **Completed native PostgreSQL verification (6/6 passed across two disposable databases):**
  - *Initial disposable run:* Passed `test_migrations_match_models_and_install_vector`, `test_postgres_migration_0008_to_0009_preserves_populated_legacy_corpus`, and `test_postgres_concurrent_rights_withdrawal_vs_review_submit_and_decide`.
  - *Corrected retry run (test harness fixes only; zero production code changes between runs):* Passed `test_postgres_knowledge_publication_constraints_and_display_approvals`, `test_postgres_knowledge_publication_concurrency_and_rollback`, and `test_postgres_restricted_roles_publication_and_runtime_boundaries` (**3 passed, 31 deselected, 1 known Starlette/httpx deprecation warning in 125.00s, exit code 0**).
  - Verified checks include `0009` schema/model parity, populated `0008 -> 0009` fail-closed preservation, PostgreSQL constraint enforcement (`ck_knowledge_source_publication`, `uq_knowledge_active_display_approval`, `fk_knowledge_display_approvals_chunk`), advisory-lock publication concurrency and audit-failure rollback, concurrent rights withdrawal vs. review submission/decision (`pg_blocking_pids`), and real 3-role separation (including `FOR KEY SHARE` / `FOR SHARE` privilege denials and cross-role shared/exclusive advisory lock contention).
  - **Completed development migration (`0009_knowledge_publication`) & readiness verification:**
    - Development migration `0009_knowledge_publication` was applied cleanly with verified TLS; `scripts/check_db.py` confirmed readiness at revision `0009_knowledge_publication` with `pgvector` installed.
    - Effective runtime (`kundali_dev_app`) and editorial (`kundali_dev_editorial`) privileges were verified (runtime remains `SELECT`-only on knowledge, display-approval, and vector tables; editorial holds scoped knowledge/approval/audit and withdrawal-redaction grants without `UPDATE` on `users` or access to private profile/auth tables).
    - Preserved development database counts: `users = 31`, `review_items = 19`, `review_decisions = 6`, `audit_logs = 178`, `birth_profiles = 0`, `chart_snapshots = 0`, `knowledge_sources = 0`, `knowledge_chunks = 0`, `embedding_builds = 0`, `knowledge_chunk_vectors = 0`, and `knowledge_display_approvals = 0`.
    - Backend factory startup (`uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000`) and `GET /health` passed with HTTP `200`.
  - **Editorial credential configuration & remaining security limitations:**
    - `scripts/load-dev-secrets.ps1` only loads `kundali_dev_app` (`runtime-db.dpapi`), explicitly clears any stale `KUNDALI_EDITORIAL_DATABASE_URL` when unloading or switching back to runtime mode, and rejects non-runtime DSNs.
    - Commit 15.4B adds an optional server-only `KUNDALI_EDITORIAL_DATABASE_URL` setting (`repr=False`, `exclude=True`) used exclusively by `/api/v1/admin/knowledge/*` endpoints via `get_editorial_db()`. `editorial_postgres_url(...)` enforces verified TLS (`verify-full`, `channel_binding=require`, CA on `D:`), identical `(host, port, database)` target parity with `DATABASE_URL`, a distinct username from the runtime user, and rejection of owner/migrator roles (`neondb_owner`, `postgres`, `*_migrator`, `*_owner`). Control-character validation runs lazily in `get_editorial_engine()` so malformed editorial config cannot block ordinary runtime startup; when `KUNDALI_EDITORIAL_DATABASE_URL` is absent or misconfigured, editorial endpoints fail closed with sanitised HTTP `503` (`code: "editorial_unavailable"`) without ever falling back to `DATABASE_URL` or owner credentials, while ordinary runtime routes keep working normally.
    - `D:\DevSecrets\Kundali\editorial-db.dpapi` has been provisioned for `kundali_dev_editorial` and verified live against `neondb`:
      - Runtime-only mode (`. .\scripts\load-dev-secrets.ps1` only): `GET /health` and ordinary runtime routes returned `200`, while admin `/api/v1/admin/knowledge/sources` returned `503` (`editorial_unavailable`, `Cache-Control: no-store`).
      - Editorial-enabled mode (`. .\scripts\load-dev-secrets.ps1` followed by `. .\scripts\load-dev-editorial-secrets.ps1`): `kundali_dev_app` and `kundali_dev_editorial` both connected with verified TLS (`ssl_in_use = True`), admin `GET /api/v1/admin/knowledge/sources` returned `200` (`total: 0`, `Cache-Control: no-store`), and all five knowledge tables (`knowledge_sources`, `knowledge_chunks`, `knowledge_display_approvals`, `embedding_builds`, `knowledge_chunk_vectors`) remained at count `0`.
    - Focused native PostgreSQL Commit 15.4B verification on isolated integration-test database `kundali_test_pub_guard` passed (`test_postgres_restricted_roles_publication_and_runtime_boundaries` and `test_postgres_knowledge_guarded_publication_and_concurrency`: **2 passed, 33 deselected, 1 known deprecation warning in 176.58s**, exit code `0`).
    - Row-level security remains disabled for table-level `SELECT`, direct SQL writers can bypass application advisory locks, active-record evidence removal (`evidence_payload = NULL` / decision-note redaction) is logical deletion rather than physical storage/WAL/backup erasure, and stateless `/api/v1/chat` cannot retract an HTTP response already delivered to a client.
    - Disposable test databases (`kundali_test_publication`, `kundali_test_publication_retry`, `kundali_test_pub_guard`) remain pending authorized operator cleanup.

#### Development Migration Runbook (`0008_astrologer_reviews -> 0009_knowledge_publication`)

Execute only when explicitly authorized. Keep all credentials in the current private PowerShell session (never in shell history, transcripts, `.env` files, or SQL literals for final passwords).

1. **Pre-migration checks (read-only, before any DDL or role changes):**
   - Independently confirm the development endpoint, database name, and migration-owner role (`kundali_dev_migrator`) in the Neon Console; record `KUNDALI_DB_MIGRATION_TARGET` as `<dev-host>:5432/<dev-db>`.
   - Run `.\backend\.venv\Scripts\python.exe -B .\scripts\check_db.py` with `kundali_dev_migrator` (expected pre-migration output: verified TLS, `Alembic revision: 0008_astrologer_reviews`, `pgvector: installed`, exit code `1`).
   - Run read-only SQL checks (under `kundali_dev_migrator` or `neondb_owner`) and record baseline values:
     ```sql
     -- 1a. Target identity and revision
     SELECT current_database(), current_user, current_schema();
     SELECT version_num FROM public.alembic_version; -- expect single row: 0008_astrologer_reviews

     -- 1b. Table ownership required by 0009 ALTER/FK operations
     SELECT tablename, tableowner FROM pg_tables
     WHERE schemaname = 'public'
       AND tablename IN ('alembic_version', 'users', 'knowledge_sources', 'knowledge_chunks', 'review_items', 'review_decisions')
     ORDER BY tablename;

     -- 1c. Baseline counts for knowledge and application preservation
     SELECT 'users' AS tbl, count(*) FROM public.users
     UNION ALL SELECT 'birth_profiles', count(*) FROM public.birth_profiles
     UNION ALL SELECT 'chart_snapshots', count(*) FROM public.chart_snapshots
     UNION ALL SELECT 'review_items', count(*) FROM public.review_items
     UNION ALL SELECT 'review_decisions', count(*) FROM public.review_decisions
     UNION ALL SELECT 'audit_logs', count(*) FROM public.audit_logs
     UNION ALL SELECT 'knowledge_sources', count(*) FROM public.knowledge_sources
     UNION ALL SELECT 'knowledge_chunks', count(*) FROM public.knowledge_chunks;

     -- 1d. Existing runtime grants on knowledge and review tables
     SELECT table_name, privilege_type
     FROM information_schema.role_table_grants
     WHERE grantee = 'kundali_dev_app' AND table_schema = 'public'
       AND table_name IN ('knowledge_sources', 'knowledge_chunks', 'embedding_builds', 'knowledge_chunk_vectors', 'review_items', 'review_decisions', 'audit_logs', 'alembic_version')
     ORDER BY table_name, privilege_type;
     ```
2. **Provision separate `kundali_dev_editorial` role (as `neondb_owner`, no table privileges yet):**
   ```sql
   CREATE ROLE kundali_dev_editorial WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS;
   GRANT CONNECT ON DATABASE <dev_db_name> TO kundali_dev_editorial;
   GRANT USAGE ON SCHEMA public TO kundali_dev_editorial;
   ```
   Initialize/rotate the `kundali_dev_editorial` password via the Neon Console (or the documented passwordless-role initialization procedure followed by immediate Console rotation). Do not grant `neon_superuser`, `kundali_dev_migrator` membership, schema `CREATE`, or `ALTER DEFAULT PRIVILEGES`.
3. **Apply migration `0009_knowledge_publication` (as `kundali_dev_migrator`):**
   - From `backend` in the dedicated migration PowerShell shell (with `DATABASE_URL` for `kundali_dev_migrator`, `KUNDALI_DB_CA_FILE`, and independently confirmed `KUNDALI_DB_MIGRATION_TARGET`):
     ```powershell
     .\.venv\Scripts\python.exe -B -m alembic upgrade 0009_knowledge_publication
     ```
4. **Apply exact post-migration grants (as `kundali_dev_migrator`, table owner):**
   - Preserve all existing `kundali_dev_app` privileges unchanged and grant **only** `SELECT` on the new table:
     ```sql
     GRANT SELECT ON TABLE public.knowledge_display_approvals TO kundali_dev_app;
     ```
   - Grant the exact least-privilege editorial permissions to `kundali_dev_editorial`:
     ```sql
     GRANT SELECT, INSERT, UPDATE ON TABLE public.knowledge_sources TO kundali_dev_editorial;
     GRANT SELECT, INSERT, UPDATE ON TABLE public.knowledge_chunks TO kundali_dev_editorial;
     GRANT SELECT, INSERT, UPDATE ON TABLE public.knowledge_display_approvals TO kundali_dev_editorial;
     GRANT SELECT, INSERT ON TABLE public.audit_logs TO kundali_dev_editorial;
     GRANT SELECT ON TABLE public.users TO kundali_dev_editorial;
     GRANT SELECT, UPDATE ON TABLE public.review_items TO kundali_dev_editorial;
     GRANT SELECT ON TABLE public.review_decisions TO kundali_dev_editorial;
     GRANT UPDATE (reviewer_note, proposed_text, notes_redacted_at) ON TABLE public.review_decisions TO kundali_dev_editorial;
     ```
5. **Post-migration checks (read-only):**
   - Run `.\backend\.venv\Scripts\python.exe -B .\scripts\check_db.py` with `kundali_dev_migrator`, and again in a clean runtime shell via `. .\scripts\load-dev-secrets.ps1` (`kundali_dev_app`). Confirm verified TLS, `Alembic revision: 0009_knowledge_publication`, and `pgvector: installed`. The checker at revision `0010_transit_alerts` reports `0009_knowledge_publication` as an earlier revision and exits `1`.
   - Verify schema, zero automatic publications/approvals, preserved application counts, and effective role boundaries:
     ```sql
     -- 5a. Revision and zero auto-published / auto-approved state
     SELECT version_num FROM public.alembic_version; -- expect 0009_knowledge_publication
     SELECT count(*) AS enabled_sources FROM public.knowledge_sources WHERE enabled IS TRUE; -- expect 0
     SELECT count(*) AS cleared_sources FROM public.knowledge_sources WHERE rights_clearance_status <> 'pending'; -- expect 0
     SELECT count(*) AS approved_chunks FROM public.knowledge_chunks WHERE editorial_status = 'approved'; -- expect 0
     SELECT count(*) AS display_approvals FROM public.knowledge_display_approvals; -- expect 0

     -- 5b. Preserved application counts (must match step 1c)
     SELECT 'users' AS tbl, count(*) FROM public.users
     UNION ALL SELECT 'birth_profiles', count(*) FROM public.birth_profiles
     UNION ALL SELECT 'chart_snapshots', count(*) FROM public.chart_snapshots
     UNION ALL SELECT 'review_items', count(*) FROM public.review_items
     UNION ALL SELECT 'review_decisions', count(*) FROM public.review_decisions
     UNION ALL SELECT 'audit_logs', count(*) FROM public.audit_logs
     UNION ALL SELECT 'knowledge_sources', count(*) FROM public.knowledge_sources
     UNION ALL SELECT 'knowledge_chunks', count(*) FROM public.knowledge_chunks;

     -- 5c. Runtime role boundary (kundali_dev_app: SELECT-only on knowledge_display_approvals)
     SELECT has_table_privilege('kundali_dev_app', 'public.knowledge_display_approvals', 'SELECT') AS app_sel,
            has_table_privilege('kundali_dev_app', 'public.knowledge_display_approvals', 'INSERT') AS app_ins,
            has_table_privilege('kundali_dev_app', 'public.knowledge_display_approvals', 'UPDATE') AS app_upd,
            has_table_privilege('kundali_dev_app', 'public.knowledge_display_approvals', 'DELETE') AS app_del;
     -- Expect: true, false, false, false

     -- 5d. Editorial role attributes and boundaries (kundali_dev_editorial)
     SELECT r.rolsuper, r.rolbypassrls,
            pg_has_role('kundali_dev_editorial', 'kundali_dev_migrator', 'MEMBER') AS inherits_migrator,
            has_table_privilege('kundali_dev_editorial', 'public.knowledge_display_approvals', 'SELECT') AS ed_sel,
            has_table_privilege('kundali_dev_editorial', 'public.knowledge_display_approvals', 'INSERT') AS ed_ins,
            has_table_privilege('kundali_dev_editorial', 'public.knowledge_display_approvals', 'UPDATE') AS ed_upd,
            has_table_privilege('kundali_dev_editorial', 'public.knowledge_display_approvals', 'DELETE') AS ed_del,
            has_table_privilege('kundali_dev_editorial', 'public.users', 'SELECT') AS ed_users_sel,
            has_table_privilege('kundali_dev_editorial', 'public.users', 'UPDATE') AS ed_users_upd,
            has_table_privilege('kundali_dev_editorial', 'public.birth_profiles', 'SELECT') AS ed_profiles_sel,
            has_table_privilege('kundali_dev_editorial', 'public.chart_snapshots', 'SELECT') AS ed_snapshots_sel,
            has_column_privilege('kundali_dev_editorial', 'public.review_decisions', 'reviewer_note', 'UPDATE') AS ed_note_upd,
            has_column_privilege('kundali_dev_editorial', 'public.review_decisions', 'decision', 'UPDATE') AS ed_decision_upd
     FROM pg_roles r WHERE r.rolname = 'kundali_dev_editorial';
     -- Expect: false, false, false, true, true, true, false, true, false, false, false, true, false
     ```
   - Start FastAPI in factory mode (`uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000`) under `. .\scripts\load-dev-secrets.ps1` and verify `GET /health` returns HTTP `200` (`status: ok`), then stop the server.
6. **Failure handling and narrowly scoped rollback (no automatic downgrade):**
   - **Never automatically downgrade** on error. Capture only the failing step and SQLSTATE/sanitised error (no credentials).
   - **If the Alembic upgrade fails mid-migration:** PostgreSQL DDL in Alembic runs transactionally. Verify `alembic_version` remains `0008_astrologer_reviews` and `public.knowledge_display_approvals` does not exist before diagnosing ownership or constraint errors.
   - **If post-migration grants fail:** Do not downgrade `0009`; re-verify object ownership (`kundali_dev_migrator`) and re-apply the failed `GRANT` statement.
   - **If an authorized rollback from `0009` to `0008` is explicitly required** (only before any live editorial clearances or display approvals exist, or after accepting permanent loss of `knowledge_display_approvals` and `0009` lifecycle columns):
     1. Stop any running backend/editorial processes.
     2. Revoke `kundali_dev_app` and `kundali_dev_editorial` grants on `public.knowledge_display_approvals` (and any `kundali_dev_editorial` table grants if decommissioning the role).
     3. Run `.\.venv\Scripts\python.exe -B -m alembic downgrade 0008_astrologer_reviews` as `kundali_dev_migrator`.
     4. Confirm `alembic_version` is `0008_astrologer_reviews`, `to_regclass('public.knowledge_display_approvals') IS NULL`, and application record counts match step 1c. Remember that downgrade does **not** re-enable any previously enabled legacy knowledge releases.

## Transit alert migration and grants

Revision `0010_transit_alerts` adds `alert_subscriptions`, `transit_events`, and `alert_notifications`. The migration round trip and exact privileges passed on disposable PostgreSQL 18 with pgvector and verified TLS. The native suite also checked lifecycle races and database-enforced duplicate detection.

The operator verified hosted development migration `0010_transit_alerts`, including verified TLS, restricted grants and editorial isolation, preserved application counts and the published corpus of two sources, nine chunks and nine active display approvals, three empty alert tables, runtime readiness, and HTTP 200 health.

For an operator-authorised hosted development rollout, confirm the direct migration target and revision `0009_knowledge_publication` before running `alembic upgrade 0010_transit_alerts` as `kundali_dev_migrator`. Apply the SQL file in one transaction as the table owner. It grants only the runtime role access to the new tables, including column-scoped updates for subscription preferences and notification read state. Run `scripts/check_db.py` with the restricted runtime role after applying the grants and before deploying the updated backend. [Transit alert grants](../../scripts/grant-transit-alerts.sql)

An authorised downgrade to `0009_knowledge_publication` drops all subscriptions, event records and notifications. The earlier schema and its records survive the downgrade.

## Transit scheduler rollout

Disposable PostgreSQL 18 verification covered `0011_transit_scheduler` migration parity, its supported downgrade and station constraints, restricted checkpoint grants, cross-worker coordination, and withdrawal, deactivation and profile deletion during generation.

The operator verified hosted development migration `0011_transit_scheduler`, the exact runtime grants, editorial isolation, and the singleton checkpoint with `id = 1` and all progress fields `NULL`. Application records and the published corpus counts of two sources, nine passages and nine active display approvals were preserved. The three alert tables were empty, the restricted runtime readiness checker exited `0`, and the backend health check passed. The worker remains disabled until 16.6.

1. For an authorised hosted rollout, stop the development backend and any transit worker. Confirm the existing direct development target and `0010_transit_alerts` with the approved migration role and TLS settings. Set the independently confirmed `KUNDALI_DB_MIGRATION_TARGET` and run `python -B -m alembic upgrade 0011_transit_scheduler` from the backend virtual environment.
2. As the table owner, apply the committed grant file in one transaction. Verify a singleton checkpoint with `id = 1` and three `NULL` progress columns. Confirm runtime `SELECT` and column-scoped `UPDATE`, editorial isolation, and preservation of the alert records and publication counts. Run `scripts/check_db.py` using normal restricted runtime credentials before starting the updated backend. [Scheduler grants](../../scripts/grant-transit-scheduler.sql)

## Account erasure migration `0012_account_erasure`

The operator confirmed that hosted development was upgraded to `0012_account_erasure`. Verification covered the migrator identity and TLS, reopening and validating the original baseline at `D:\DevCache\Kundali\17-2\0011-original.json`, the secure erasure trigger and effective privileges, unchanged application counts, the exact corpus digest and active approval binding, the unchanged scheduler checkpoint and backend health `ok`. The scheduler remains disabled. The baseline is an operator artifact outside Git. Commit 17.4 subsequently verified export and account erasure using three fresh synthetic accounts through the development application, independent runtime-role observations, and a separate original baseline. [Hosted privacy verification](privacy-live-verification-17.4.md)

Use the following steps for a separately authorised future rollout to another target at `0011_transit_scheduler`.

1. Stop the backend and confirm the scheduler is disabled. Independently confirm the direct development target, migration identity, verified TLS and exact existing revision `0011_transit_scheduler` using the existing migration preflight. Persist a private, readable, schema-validated pre-mutation baseline on D: with application counts, exact corpus digests and scheduler checkpoint state. Record the baseline location and verifier.
2. Using `kundali_dev_migrator` and the existing migration-target restrictions, run `python -B -m alembic upgrade 0012_account_erasure` from the backend virtual environment. The revision adds a trigger and a table-owner function without modifying data. It grants no runtime or editorial table privileges.
3. Apply [erasure grants and assertions](../../scripts/grant-account-erasure.sql) as the table and function owner with `psql -X --single-transaction -v ON_ERROR_STOP=1 -f scripts/grant-account-erasure.sql` from the repository root. Load the connection privately through the existing verified TLS mechanism. The file revokes direct execution and checks owner, search path, trigger enablement and effective role isolation. Stop on failure and report the sanitized phase. Do not automatically downgrade.
4. With the same verifier, confirm unchanged application counts, corpus digests and checkpoint. Run `scripts/check_db.py` with the normal restricted runtime connection and verify head `0012_account_erasure`, the trigger and pgvector. Restart only the backend using runtime credentials.

Downgrading to `0011_transit_scheduler` removes the erasure trigger and disables `DELETE /me`. Previously erased live rows, redacted notes and anonymized audit fields cannot be recovered by migration downgrade. See the [privacy architecture](privacy.md) for restore and residual attribution limitations.
3. With separate authorisation to activate the worker, use a dedicated PowerShell process and the usual runtime loader. Confirm the direct development endpoint, then run the commands below from the repository root. API startup leaves worker scheduling disabled. Stop the worker with Ctrl+C.

   ```powershell
   . .\scripts\load-dev-secrets.ps1
   $env:TRANSIT_SCHEDULER_ENABLED = 'true'
   Set-Location .\backend
   .\.venv\Scripts\python.exe -B -m app.jobs.scheduler
   ```

`TRANSIT_SCHEDULER_INTERVAL_SECONDS` defaults to 300 and accepts 30 to 3600 seconds. `TRANSIT_SCHEDULER_CATCH_UP_HOURS` defaults to 48 and accepts 1 to 168 hours. The worker needs a direct PostgreSQL session for its advisory lock. A bounded catch-up can exclude older intervals after downtime. An already opened window stays pending until its pages complete. Report only the failing phase and sanitised diagnostics after a failed operation. An approved downgrade to `0010_transit_alerts` discards checkpoint progress and refuses to proceed while any station subscription or station event exists.

## Disposable integration tests

In a separate private PowerShell process, supply `KUNDALI_TEST_DATABASE_URL`, `KUNDALI_DB_CA_FILE`, and an independently confirmed `KUNDALI_TEST_DATABASE_TARGET` in `hostname:port/database` form. Use an empty database named `kundali_test_*` on a development-only endpoint, with credentials restricted to that test target. Leave normal development and production credentials out of the test shell. Set `KUNDALI_RUN_POSTGRES_TESTS=1` only after confirming that the target is disposable.

From `backend`:

```powershell
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider tests/integration/test_postgresql.py
```

The harness rejects URL/target mismatches and non-test names before connecting. It checks database identity, role, default schema and catalog emptiness before applying migrations. It leaves the migrated database with synthetic test data in place for authorized disposal. Use a fresh database per run. Standard offline suites retain their SQLite fixtures.

## Manual runtime API smoke test

Start the backend as shown above. Use a second PowerShell shell for HTTP requests so it needs no database credentials. Run only on the development branch with synthetic data. The commands retain the bearer token in memory and print status codes only.

```powershell
$base = 'http://127.0.0.1:8000'
$health = Invoke-WebRequest -UseBasicParsing "$base/health"
$health.StatusCode                             # 200
($health.Content | ConvertFrom-Json).status    # ok

$account = @{
    email = "smoke-$([guid]::NewGuid().ToString('N'))@example.com"
    password = "Fixture-$([guid]::NewGuid().ToString('N'))!"
} | ConvertTo-Json
$registered = Invoke-WebRequest -UseBasicParsing "$base/api/v1/auth/register" `
    -Method Post -ContentType 'application/json' -Body $account
$registered.StatusCode                        # 201
$login = Invoke-WebRequest -UseBasicParsing "$base/api/v1/auth/login" `
    -Method Post -ContentType 'application/json' -Body $account
$login.StatusCode                             # 200
$session = $login.Content | ConvertFrom-Json
$headers = @{ Authorization = "Bearer $($session.access_token)" }

(Invoke-WebRequest -UseBasicParsing "$base/api/v1/profiles" -Headers $headers).StatusCode # 200
$payload = @{
    label = 'Synthetic smoke profile'; input_calendar = 'AD'; entered_date = '2000-01-01'
    time_certainty = 'exact'; time_local = '12:00'; place_name = 'Synthetic place'
    latitude = 27.7; longitude = 85.3; timezone = 'Asia/Kathmandu'
} | ConvertTo-Json
$created = Invoke-WebRequest -UseBasicParsing "$base/api/v1/profiles" -Method Post `
    -Headers $headers -ContentType 'application/json' -Body $payload
$created.StatusCode                           # 201
$profileId = ($created.Content | ConvertFrom-Json).id
$profileUrl = "$base/api/v1/profiles/$profileId"
$fetched = Invoke-WebRequest -UseBasicParsing $profileUrl -Headers $headers
$fetched.StatusCode                           # 200
if (($fetched.Content | ConvertFrom-Json).label -ne 'Synthetic smoke profile') {
    throw 'Unexpected profile returned'
}
(Invoke-WebRequest -UseBasicParsing $profileUrl -Method Delete -Headers $headers).StatusCode # 204
try {
    $null = Invoke-WebRequest -UseBasicParsing $profileUrl -Headers $headers
    throw 'Deleted profile is still accessible'
} catch [System.Net.WebException] {
    if ($null -eq $_.Exception.Response -or [int]$_.Exception.Response.StatusCode -ne 404) { throw }
    404
}
```

For the audit check, use a separate authorized read-only audit session. Filter by the synthetic user ID from the registration response and inspect only `action` and `target_type`. Expect `auth:register` for `user` and `profile:create` and `profile:delete` for `birth_profile`. Successful login and profile reads do not emit a dedicated audit event. Deleting the profile leaves the synthetic user and audit history on the development branch. Close the HTTP shell when finished.

## Commit 15.5 integration and operational follow-up

The operator's read-only storage verifier exited successfully using `kundali_dev_app` and verified TLS from the psycopg client connection. It confirmed persisted evidence removal and expected decision-note redaction, absence of the synthetic birth profile and chart snapshot, and preservation of two enabled rights-cleared source releases, nine exact knowledge chunks, and nine active display approvals. The admin API confirmed the same corpus before and after synthetic account cleanup.

The Windows DNS incident resolved at the environment level. Production hardening should cover database connectivity failures with sanitised service-unavailable responses and actionable diagnostics.

The disposable databases `kundali_test_publication`, `kundali_test_publication_retry`, and `kundali_test_pub_guard` remain pending operational maintenance. Confirm each exact Neon project and branch ID in the Neon Console before separately authorising database removal.

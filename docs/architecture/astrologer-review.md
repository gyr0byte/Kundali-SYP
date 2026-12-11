# Astrologer Review Architecture and Data Model

**Milestone:** Commits 15.1–15.2 (persistence layer, lifecycle services, and FastAPI HTTP API).
**Status:** Implemented and verified for SQLAlchemy models, Alembic revision `0008_astrologer_reviews`, privacy-minimised contracts, lifecycle services, suspension/deletion hooks, FastAPI review endpoints (`backend/app/api/v1/reviews.py`), offline unit/API tests, disposable native PostgreSQL concurrency tests (`kundali_test_reviews_retry`, 6 passed), and development database migration with restricted-role grants. Frontend review workspaces remain planned for subsequent milestones.

---

## 1. Domain Boundaries — Review vs. Publication

Kundali enforces strict separation across five distinct operations. None of these automatically triggers or grants another:

| Operation | Governing mechanism | Scope & effect |
| :--- | :--- | :--- |
| **1. Astrologer credential approval** | Admin calls `approve_astrologer` (`astrologer_profiles.status = 'approved'`, `users.role = 'astrologer'`) | Grants eligibility to inspect the review queue and decide assigned reviews. Revocable at any time via `suspend_astrologer`. |
| **2. User-authorised review submission** | Active user calls `submit_review` with `consent_granted = True` | Submits one bounded, server-validated claim (`user_flagged` or `user_requested`). No automatic or silent background submission of user chats or charts occurs. |
| **3. Individual interpretation verification** | Assigned active, approved astrologer calls `record_review_decision` | Records a single immutable `ReviewDecision` (`verified`, `correction_requested`, or `rejected`) for one review submission. **Never mutates** `knowledge_sources`, `knowledge_chunks`, `embedding_builds`, or `PassageApproval`. |
| **4. Editorial knowledge approval** | Separate offline/future editorial workflow on `knowledge_chunks` | Sets `editorial_status = 'approved'` with explicit `editorial_review`. |
| **5. Production publication & display approval** | Separate release enablement (`knowledge_sources.enabled = True`, cleared rights, `publication_review`) + server-controlled `PassageApproval` registry | Authorises exact passages for live assistant display. The production display-approval registry (`get_chat_passage_approvals()`) remains empty (`frozenset()`). |

---

## 2. Entity Relationships

Revision [`0008_astrologer_reviews`](../../backend/migrations/versions/0008_astrologer_reviews.py) adds two application tables (`review_items` and `review_decisions`), bringing Kundali to **13** application tables.

```mermaid
erDiagram
    users o|--o{ review_items : submits
    users o|--o{ review_items : assigned_to
    chart_snapshots o|--o{ review_items : scopes
    review_items ||--o| review_decisions : resolved_by
    users o|--o{ review_decisions : decides

    review_items {
        uuid id PK
        uuid submitter_id FK
        uuid snapshot_id FK
        string submission_reason
        string status
        string language
        string evidence_scope
        int evidence_schema_version
        string evidence_sha256
        jsonb evidence_payload
        timestamptz consent_granted_at
        timestamptz consent_withdrawn_at
        timestamptz evidence_purged_at
        uuid assigned_astrologer_id FK
        timestamptz assigned_at
        timestamptz completed_at
        timestamptz cancelled_at
    }

    review_decisions {
        uuid id PK
        uuid review_item_id FK, UK
        uuid reviewer_id FK
        string decision
        string reason_code
        text reviewer_note
        text proposed_text
        int evidence_schema_version
        string evidence_sha256
        timestamptz decided_at
        timestamptz notes_redacted_at
    }
```

### Database Constraints vs. Service-Transaction Guarantees

| Layer | Enforced invariants |
| :--- | :--- |
| **Database constraints (`0008_astrologer_reviews`)** | Single active assignee per item (`assigned_astrologer_id` scalar column + `ck_review_items_state_invariants`); at most one decision per item (`uq_review_decisions_item`); no self-assignment (`ck_review_items_no_self_assignment`); valid enum/language/scope/schema-version/digest checks; `general` scope requires `snapshot_id IS NULL`; `evidence_payload IS NULL` paired with `evidence_purged_at IS NOT NULL`; `consent_withdrawn_at IS NOT NULL` requires `evidence_payload IS NULL`, `evidence_purged_at IS NOT NULL`, and `snapshot_id IS NULL`; `cancelled` requires cleared assignee and purged evidence; unredacted `correction_requested`/`rejected` decisions require `reason_code` and `reviewer_note`; `proposed_text` allowed only on unredacted `correction_requested`; redacted decisions require `reviewer_note IS NULL` and `proposed_text IS NULL`. |
| **Service transactions (`review_service.py`, `review_cleanup.py`)** | Active submitter account and live snapshot ownership; live approved astrologer status (`User.is_active`, `User.role == 'astrologer'`, `AstrologerProfile.status == 'approved'`) rechecked under lock; permitted state transitions; assignment ownership (`assigned_astrologer_id == astrologer_id`); cross-table consistency (`ReviewItem.status == ReviewDecision.decision` and matching `evidence_sha256`); server-side grounding/rendering/safety validation of submitted claims and reviewer text; live `ChartSnapshot` existence check before claim/decision; automatic assignment release during `suspend_astrologer` / `deactivate_user`; cascading evidence purge during `delete_profile`; co-committed allowlisted `AuditLog` entries. |

---

## 3. Minimal State Transition Diagram

A single active working state (`assigned`) is used rather than separate `assigned` and `in_review` states. Separating claiming from reading would introduce an extra mutable transition without adding concurrency, privacy, or domain value.

```mermaid
stateDiagram-v2
    [*] --> submitted : submit_review (user consent)
    submitted --> assigned : claim_review (approved astrologer)
    assigned --> submitted : unclaim_review / admin_release_review / suspend_astrologer / deactivate_user
    assigned --> verified : record_review_decision (assigned astrologer)
    assigned --> correction_requested : record_review_decision (assigned astrologer)
    assigned --> rejected : record_review_decision (assigned astrologer)
    submitted --> cancelled : cancel_review / withdraw_review_consent / delete_profile
    assigned --> cancelled : cancel_review / withdraw_review_consent / delete_profile
```

- **Terminal decision states (`verified`, `correction_requested`, `rejected`)** cannot be re-claimed, cancelled, or overwritten with a second decision.
- **Post-decision consent withdrawal or profile/snapshot deletion** preserves the terminal status and non-personal `ReviewDecision` record (`decision`, `reason_code`, `evidence_sha256`, `decided_at`) for historical traceability while purging `ReviewItem.evidence_payload`, clearing `snapshot_id`, and redacting `ReviewDecision.reviewer_note` and `ReviewDecision.proposed_text` (`notes_redacted_at`).

---

## 4. Actor Permission Matrix

All operations require an active, non-deleted account (`is_active = True`, `deleted_at IS NULL`).

| Action | Submitter (own item) | Other user | Pending / suspended astrologer | Approved astrologer (non-submitter) | Administrator |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `submit_review` (explicit consent) | Yes (own snapshot / general) | No (foreign snapshot -> 404) | Own submissions only | Own submissions only | Own submissions only |
| `list_submitter_reviews` / `get_submitter_review` | Yes | No (404) | Own only | Own only | Own only |
| `cancel_review` (open item) | Yes | No (404) | Own only | Own only | Own only |
| `withdraw_review_consent` (open or decided) | Yes | No (404) | Own only | Own only | Own only |
| `list_review_queue` (summaries only) | No (unless astro/admin) | No | No | Yes (excludes own submissions & others' assigned items) | Yes |
| `get_review_for_reviewer` (side-by-side detail) | No | No | No | Only if currently assigned or historical decider | Yes (oversight) |
| `claim_review` | No (self-review forbidden) | No | No | Yes (from `submitted`) | No (lacks astrologer credential) |
| `unclaim_review` | No | No | No | Assigned astrologer only | No (uses `admin_release_review`) |
| `admin_release_review` | No | No | No | No | Yes (from `assigned`) |
| `record_review_decision` | No (self-review forbidden) | No | No | Assigned astrologer only | No (lacks astrologer credential) |

---

## 5. Consent, Privacy Boundaries & Evidence Lifecycle

### Privacy-Minimised Evidence Packet (`ReviewEvidenceV1`)
- Built exclusively on the server from owned `ChartSnapshot` data, optional derived Dasha, live approved `KnowledgeChunk` matches, `validate_reading`, and `render_claim`. Client-supplied free-form evidence JSON is never accepted.
- **Included (minimum necessary for side-by-side verification):** calculation conventions (`engine_version`, `ayanamsha`, `house_system`, `node_type`, `year_days`, `ephemeris_source`, `time_certainty`, `lagna_boundary_sensitive`), at most one categorical astrological fact (`ReviewPlacementFactV1` or `ReviewDashaFactV1`), at most one cited source passage with public provenance and checksum, and the validated server-rendered claim/disclaimer.
- **Strictly excluded from `ReviewEvidenceV1` and all reviewer-facing DTOs:** user names, emails, profile labels, raw birth dates/times (`entered_date`, `date_ad`, `time_local`, `datetime_utc_iso`, `julian_day`, `birth_utc`, Dasha `start_utc`/`end_utc_exclusive`), birthplaces, coordinates, timezones, exact planetary longitudes/degrees/speeds, unrestricted chart snapshots, conversation histories, encrypted profile blobs, and raw account/profile/snapshot UUIDs (`submitter_id`, `assigned_astrologer_id`, `reviewer_id`, `profile_id`, `snapshot_id`, `chart_id`).
- Queue listings (`ReviewerQueueItemView`) omit `evidence` altogether; an astrologer must claim a review item before inspecting its derived evidence.
- Reviewer free-text (`reviewer_note`, `proposed_text`) is screened for control characters, links/markup, emails, ISO dates, and coordinates; `proposed_text` must additionally pass `passage_is_safe`.

### Retention, Erasure & Audit Privacy
- **Cancellation (`cancel_review`):** Transitions `submitted`/`assigned` -> `cancelled`, clears assignment and `snapshot_id`, sets `evidence_payload = NULL` (SQL `NULL` via `none_as_null=True`) and `evidence_purged_at`.
- **Consent withdrawal (`withdraw_review_consent`):** Cancels if open; preserves decision status if decided; always clears `snapshot_id`, purges `evidence_payload = NULL`, sets `consent_withdrawn_at` and `evidence_purged_at`, and redacts `ReviewDecision.reviewer_note` and `proposed_text`.
- **Profile / snapshot deletion (`delete_profile`, `purge_profile_review_evidence`, `purge_snapshot_review_evidence`):** Atomically cancels open reviews and purges evidence + redacts decision free-text across affected snapshots before deleting the profile/snapshot. Even if a `ChartSnapshot` is deleted directly in SQL (`ON DELETE SET NULL`), `claim_review`, `record_review_decision`, and `get_review_for_reviewer` treat missing snapshots on `chart`-scoped items as withdrawn and refuse to expose evidence or accept decisions.
  - **Remaining risk (raw SQL snapshot deletion):** Inaccessible review evidence is **not** equivalent to deleted evidence. If a `chart_snapshots` row is deleted directly via SQL outside `delete_profile` or `purge_snapshot_review_evidence`, `ON DELETE SET NULL` clears `review_items.snapshot_id` while `review_items.evidence_payload` (and any `ReviewDecision` notes) remain persisted in the database until `purge_snapshot_review_evidence` or `withdraw_review_consent` is executed (or a future retention/cleanup sweep purges `chart`-scoped rows with `snapshot_id IS NULL` and `evidence_payload IS NOT NULL`).
- **Audit isolation (`audit_service.py`):** All `review:*` and `review_item`/`review_decision` audit entries pass through the strict `sanitize_review_metadata` allowlist (enum status/reason/scope/language/boolean flags only). No `snapshot_id`, `profile_id`, astrological facts, claim text, or reviewer prose is ever written to `audit_logs`.

---

## 6. Transaction & Locking Strategy

All mutations follow one strict global lock hierarchy compatible with `account_locks.py` and `chart_service.py` to prevent deadlocks:

1. **Level 1:** `lock_administration(db)` (`pg_advisory_xact_lock(1263881796, 1)` on PostgreSQL) — admin role/credential/override writes only.
2. **Level 2:** `lock_user(db, user_id)` (`FOR NO KEY UPDATE` on `users`).
3. **Level 3:** `AstrologerProfile` (`FOR NO KEY UPDATE` / `populate_existing=True`).
4. **Level 4:** `BirthProfile` -> `ChartSnapshot` (`FOR NO KEY UPDATE` / `FOR UPDATE`).
5. **Level 5:** `ReviewItem` (`FOR UPDATE`, ordered by `ReviewItem.id.asc()` when locking multiple rows) -> `ReviewDecision`.

### Race Resolution Matrix

| Race scenario | Serialisation mechanism | Outcome |
| :--- | :--- | :--- |
| **Two astrologers claiming the same review** | Both lock their own `User` (L2) and `AstrologerProfile` (L3), then contend on `ReviewItem` `FOR UPDATE` (L5). | First commits `assigned`; second re-reads `status = 'assigned'` and fails with `ReviewStateConflictError`. |
| **Simultaneous review decisions** | Contend on `User` (L2) and `ReviewItem` `FOR UPDATE` (L5), backed by `uq_review_decisions_item`. | First commits decision; second sees decided status (or `IntegrityError`) -> `ReviewStateConflictError`. |
| **User cancellation during review** | User locks `User` (L2) -> `ReviewItem` `FOR UPDATE` (L5); astrologer locks `User` (L2) -> `AstrologerProfile` (L3) -> `ReviewItem` `FOR UPDATE` (L5). | Strictly serialised on `ReviewItem`: if user wins, astrologer sees `cancelled` (`ReviewStateConflictError`); if astrologer wins, `cancel_review` rejects and `withdraw_review_consent` still purges evidence. |
| **Snapshot / profile deletion during review** | `delete_profile` locks `BirthProfile` (L4) -> `ReviewItem`s `FOR UPDATE` (L5) in ID order -> purges & deletes; `submit_review` locks `User` (L2) -> `BirthProfile`/`ChartSnapshot` (L4) -> inserts `ReviewItem` (L5). | Serialised on `BirthProfile` (vs `submit_review`) and `ReviewItem` (vs `claim_review`/`record_review_decision`); direct SQL snapshot deletion is also caught via `ON DELETE SET NULL` + live snapshot check. |
| **Astrologer suspension during claim or decision** | `suspend_astrologer` / `deactivate_user` lock `admin` (L1) -> `User(astrologer)` (L2) -> `AstrologerProfile` (L3) -> assigned `ReviewItem`s (L5); `claim_review` / `record_review_decision` lock `User(astrologer)` (L2) -> `AstrologerProfile` (L3) -> `ReviewItem` (L5). | Strictly serialised on `User(astrologer)` (L2): if suspension wins, claim/decision re-reads `SUSPENDED` and fails; if claim wins first, suspension immediately releases the newly claimed item back to `submitted`; if decision wins first, historical decision is preserved while future access is revoked. |

---

## 7. Native PostgreSQL Verification & Development Grants

### Completed Disposable PostgreSQL Verification
- **Target & scope:** Executed against disposable Neon PostgreSQL database `kundali_test_reviews_retry` via `pytest tests/integration/test_postgresql.py -k "review or test_migrations_match_models_and_install_vector" -v`.
- **Result:** **6 passed**, 19 deselected (109.08s; 1 known Starlette/httpx deprecation warning).
- **Verified checks:**
  1. `test_migrations_match_models_and_install_vector` (`alembic_version == '0008_astrologer_reviews'`, `compare_metadata == []`, `vector` extension installed).
  2. `test_postgres_review_migration_roundtrip_and_schema` (`jsonb` `evidence_payload`, partial index `ix_review_items_active_assignee`, `0008 -> 0007 -> 0008` round-trip preserving seeded legacy profiles, snapshots, and corpus).
  3. `test_postgres_review_constraints` (PostgreSQL `CheckViolation` and `UniqueViolation` constraint names across `review_items` and `review_decisions`).
  4. `test_postgres_concurrent_review_claims_and_decisions` (real `pg_blocking_pids` contention across competing claims and competing decisions; `ReviewStateConflictError`, single `ReviewDecision`, empty `get_chat_passage_approvals()`).
  5. `test_postgres_suspension_and_deactivation_race_with_review_operations` (`suspend_astrologer` vs. `claim_review` and `deactivate_user` vs. `record_review_decision` on `FOR NO KEY UPDATE` user locks; automatic release back to `submitted`).
  6. `test_postgres_review_cancellation_profile_deletion_and_consent_redaction` (competing `cancel_review` and `delete_profile` races, SQL `evidence_payload IS NULL`, `withdraw_review_consent` note redaction, `KnowledgeSource` publication isolation, and raw SQL snapshot deletion behaviour).

### Minimum Development Runtime Grants (`kundali_dev_app`)
Based on actual operations in `review_service.py` and `review_cleanup.py` (which run `SELECT`, `SELECT ... FOR UPDATE`, `INSERT`, and `UPDATE`, never `DELETE` on review tables, and only update redaction columns on `review_decisions`):

```sql
GRANT SELECT, INSERT, UPDATE ON TABLE public.review_items TO kundali_dev_app;
GRANT SELECT, INSERT ON TABLE public.review_decisions TO kundali_dev_app;
GRANT UPDATE (reviewer_note, proposed_text, notes_redacted_at) ON TABLE public.review_decisions TO kundali_dev_app;
```

- `DELETE`, `TRUNCATE`, `REFERENCES`, `TRIGGER`, and DDL privileges remain denied on both tables.
- `knowledge_sources`, `knowledge_chunks`, `embedding_builds`, and `knowledge_chunk_vectors` remain `SELECT`-only for `kundali_dev_app`.
- **Completed development verification:** Development migration `0008_astrologer_reviews` applied cleanly; `scripts/check_db.py` exited `0` with verified TLS, revision `0008_astrologer_reviews`, and installed `pgvector`; runtime permission verification for `kundali_dev_app` passed; and backend `GET /health` returned `status: ok`. See [DATABASE_SETUP.md](DATABASE_SETUP.md#review-tables-migration-and-grants).

---

## 8. HTTP API Inventory (Commit 15.2)

All review routes live in [`backend/app/api/v1/reviews.py`](../../backend/app/api/v1/reviews.py), enforce `Cache-Control: no-store`, bound request bodies to 8,192 bytes (`413` on overflow), bound pagination (`limit` 1..100, `offset` 0..10,000), sanitise `422` validation errors, and return consistent `404` (`Item not found`) for missing or foreign resources:

| Method & path | Caller | Behaviour |
| :--- | :--- | :--- |
| `POST /api/v1/reviews` | Active user (`CHAT_USE`) | Submit single server-validated claim with explicit consent (`201` + `Location`). |
| `GET /api/v1/reviews` | Active user (`CHAT_USE`) | Paginated list of own submissions (`SubmitterReviewListResponse`). |
| `GET /api/v1/reviews/{review_id}` | Active user (`CHAT_USE`) | Own review detail (`404` if missing/foreign). |
| `POST /api/v1/reviews/{review_id}/cancel` | Active user (`CHAT_USE`) | Cancel open review and purge evidence (`409` if already decided/cancelled). |
| `POST /api/v1/reviews/{review_id}/withdraw-consent` | Active user (`CHAT_USE`) | Purge evidence and redact decision notes (`409` if already withdrawn). |
| `GET /api/v1/review/queue` | Approved astrologer or admin | Paginated privacy-minimised queue summaries (replaces empty stub). |
| `GET /api/v1/review/{review_id}` | Assigned/historical astrologer or admin | Privacy-minimised side-by-side detail (uniform `404` if missing/unassigned/cancelled/self/foreign-assigned; `403` for role/approval failures). |
| `POST /api/v1/review/{review_id}/claim` | Approved astrologer only | Claim `submitted` item (`403` for caller role/approval failures, `404` for missing/self/foreign-decided, `409` for active queue conflicts). |
| `POST /api/v1/review/{review_id}/release` | Assigned approved astrologer | Release active assignment back to `submitted` (`403` for caller role/approval failures, `404` for missing/self/foreign-assigned/foreign-decided). |
| `POST /api/v1/review/{review_id}/decide` | Assigned approved astrologer | Record single decision (`verified`, `correction_requested`, `rejected`) without publishing knowledge (`403` for caller role/approval failures, `404` for missing/self/foreign-assigned/foreign-decided, `409` for legitimate conflicts). |
| `GET /api/v1/admin/reviews` | Active admin | Paginated administrative review oversight list. |
| `GET /api/v1/admin/reviews/{review_id}` | Active admin | Administrative privacy-minimised review detail. |
| `POST /api/v1/admin/reviews/{review_id}/release` | Active admin | Administratively release an `assigned` item back to `submitted`. |

### Completed Live API & Browser Verification (Commit 15.2)
- **Restricted-role live API (`kundali_dev_app` at `0008_astrologer_reviews`):** Verified user review submission (without `UPDATE` privileges on `chart_snapshots`), owner listing/retrieval, foreign-user `404` denial, cancellation and pre-/post-decision consent withdrawal, approved-astrologer queue listing, claim/release lifecycle, privacy-minimised evidence access, `verified`/`rejected`/`correction_requested` decisions, conflicting-decision `409` prevention, uniform `404` on inaccessible/missing resources, physical PostgreSQL `evidence_payload IS NULL` purge and decision-note redaction, `Cache-Control: no-store` headers, and unchanged knowledge publication tables (`0` sources, `0` chunks).
- **Operator admin browser verification:** Confirmed populated audit records load in the admin dashboard after the `AuditLogResponse` alias fix and development CORS loader update, running the backend in factory-only Uvicorn mode (`python -B -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000`). Review-specific audit event labels in the admin UI are deferred to Commit 15.3.
- **Synthetic profile cleanup (`kundali_dev_app`):** Removed all temporary synthetic birth profiles via `delete_profile`, including the previously orphaned profile `558cb177-f0c6-4e3e-aa99-e8e73cf4868c` and its single snapshot (`0` synthetic birth profiles remaining; `knowledge_sources = 0`, `knowledge_chunks = 0`; standing admin and audit history preserved).

---

## 9. Frontend Integration & Contract Refinements (Commit 15.3)

### Chat-to-Review Contract Bridge
- `backend/app/ai/schemas.py` exports `ReviewableClaim = Annotated[PlacementClaim | ActiveDashaClaim | GeneralExplanation | Interpretation, Field(discriminator="kind")]`, shared directly with `backend/app/services/review_contracts.py` (`SubmitReviewRequest.claim`).
- `backend/app/ai/generation.py` exposes `GenerationResult.validated_claims` from `final.reading.claims`, allowing `backend/app/services/chat_service.py` to attach optional `reviewable_claim` on `ChatResponse` (`backend/app/api/schemas/chat.py`) when a turn succeeds with a single non-abstention validated claim, while preserving fallback abstentions as `reviewable_claim = None` and leaving existing `ChatClaim` summaries unchanged.

### Historical Queue & Uniform-404 Privacy Corrections
- `list_review_queue` in `backend/app/services/review_service.py` enforces practitioner-scoped visibility for `UserRole.ASTROLOGER`: submitted items remain open, assigned items are visible only to the assigned reviewer (`assigned_astrologer_id == viewer_id`), and decided historical items (`verified`, `rejected`, `correction_requested`) are visible only when `ReviewDecision.reviewer_id == viewer_id` via an `EXISTS` subquery. Cancelled items are excluded from astrologer queues regardless of status filter, while administrators retain full status visibility.
- `claim_review`, `unclaim_review`, and `record_review_decision` return uniform `404` (`ReviewResourceNotFoundError`) for `ReviewStatus.CANCELLED` items (matching `get_review_for_reviewer`) so cancelled review IDs never disclose existence or cancellation state via `409`, while preserving legitimate `409` conflicts for authorised resources (competing queue claims on `assigned` items, duplicate decisions on own decided items, `submitted` release/decide attempts, and administrative release conflicts).
- `GET /api/v1/review/stats` returns personal verified, correction, rejected and total decision counts for the active approved practitioner. The query binds the authenticated reviewer and verifies approval in the same statement. It excludes withdrawn, purged and redacted reviews. The approval rate is verified decisions divided by reviewed decisions, rounded to integer basis points, or null when there are no eligible decisions. The response is private and contains aggregates only.
- **Personal review activity** in `/astrologer` loads these counts on demand in English and Nepali. The client validates the counts and basis-point rate together before formatting the returned proportion. Empty results show zero counts and an unavailable rate. Request failures clear the prior result. Navigation and account changes abort outstanding reads, and the panel checks identity and role again before applying a response. Verification uses synthetic HTTP and browser fixtures. Live PostgreSQL aggregation and deployed behavior remain to be verified.

### Bilingual Review Workspaces (`EN` / `नेपाली`)
- **Typed review API client (`frontend/src/lib/api/reviews.ts`), localized formatting (`frontend/src/lib/reviews/format.ts`), & error parsing (`client.ts`, `chat.ts`, `astrologer.ts`, `admin.ts`, `navigation.ts`):** Covers all 13 user, astrologer, and admin review operations with strict runtime response validation, nested FastAPI `422` code/message extraction, `evidence_sha256` verification, deterministic `EN`/`नेपाली` timestamp and numeral formatting, cancellation/account-switch token scoping, and no browser storage persistence of review evidence or notes.
- **User flows (`GroundedChat.tsx`, `/user/reviews` / `UserReviewsPanel.tsx`, `UserChartWorkspace.tsx`):** Eligible assistant turns provide a compact consent-gated `Request review` form attached beneath the visible answer (unchecked consent required, explicit shared-data scope disclosure, submission reason selection, and honest framing note). `/user/reviews` displays bounded paginated review status history, decision outcomes, distinct cancellation vs. post-decision consent withdrawal confirmations, and purged/redacted state notices.
- **Astrologer & Admin workspaces (`AstrologerReviewPanel.tsx`, `AdminReviewsPanel.tsx`, `ReviewEvidenceView.tsx`, `AdminDataView.tsx`):** Replaces the `/astrologer` queue stub with `Available queue`, `Assigned to me`, and `My completed reviews` tabs, claim/inspect/release confirmation, hierarchy-first `ReviewEvidenceView` (prioritising submitted claim, compact categorical fact, cited passage, compact conventions with localized certainty labels, and collapsible `<details>` technical/digest metadata), deliberate-selection decision form (`verified`/`correction_requested`/`rejected` with live validation and sticky desktop panel), digest mismatch (`422`), conflict (`409`), assignment loss (`404`), and immediate memory clearance on `401`/`403`/`404`. `/admin` constrains detail width (`max-w-4xl`), adds read-only review inspection, assignment release, and full `EN`/`नेपाली` audit labels for all 7 `review:*` actions and `review_item`/`review_decision` targets.

### Offline & Live Verification Summary
- **Offline verification (unit, integration, & mocked browser suites):** Verified with targeted backend unit/integration tests, Ruff, mypy, TypeScript (`tsc --noEmit`), Node unit/dictionary/formatting tests, ESLint (`src` and `e2e`), production Next.js build, and mocked Playwright browser E2E suites (`reviews-browser.test.mjs`, `astrologer-browser.test.mjs`, `admin-browser.test.mjs`, `chat-browser.test.mjs`, using clearly fictional synthetic source fixtures) across `EN`/`नेपाली` and `1440`/`768`/`375`/`320` viewports.
- **Live development verification (`kundali_dev_app` at `0008_astrologer_reviews`):** Exercised real browser workflows across `/user`, `/user/assistant`, `/user/reviews`, and `/astrologer` against factory-started FastAPI (`127.0.0.1:8000`) and Next.js (`localhost:3000`) with Neon: natal placement & active Dasha chat-to-review submissions, approximate/unsupported/unknown-time framing, two-practitioner claim/release/reassignment, all three decision types (`verified`, `correction_requested`, `rejected`), cross-practitioner historical queue and `404` detail isolation, user decision visibility, post-decision consent withdrawal with verified physical PostgreSQL `evidence_payload IS NULL` purge and decision-note redaction, all 7 `review:*` audit event types persisted in `audit_logs`, refined Grounded Assistant consent & Nepali date formatting, and synthetic profile/snapshot cleanup (`0` remaining `live-rev-%` birth profiles or chart snapshots; `knowledge_sources = 0`, `knowledge_chunks = 0`). Temporary synthetic `live-rev-%` accounts remain pending operator deactivation.


---

## 10. Knowledge Publication & Rights-Withdrawal Integration (Commit 15.4A)

- **Shared DB-backed approval path (`review_service.py`, `api/v1/reviews.py`):** `submit_review` (when `approvals is None`, the production route default) validates cited `GeneralExplanation` and `Interpretation` claims via `approved_current_matches` in `app/knowledge/retrieval.py` — the exact same persistent `knowledge_display_approvals` + clearance + publication mechanism used by Grounded Assistant.
- **Practitioner decision isolation preserved:** Recording a `ReviewDecision` (`verified`, `correction_requested`, `rejected`) never mutates `knowledge_sources`, `knowledge_chunks`, or `knowledge_display_approvals`, and never auto-converts `reviewer_note` or `proposed_text` into shared corpus rows.
- **Source-rights withdrawal handling & concurrency (`account_locks.py`, `review_cleanup.py`, `review_service.py`):**
  - Monotonic lock hierarchy without inversion (and without requiring `UPDATE` on `users` for editorial or `UPDATE` on knowledge tables for runtime, since PostgreSQL 16 requires `UPDATE` for all `FOR UPDATE`/`FOR SHARE`/`FOR KEY SHARE` row locks):
    - `L1`: `lock_administration` (`pg_advisory_xact_lock(1263881796, 1)`) — serialises admin role/activity changes and publication/withdrawal authority checks (followed by plain `SELECT` on `users`).
    - `L2`: `lock_knowledge_shared` / `lock_knowledge_exclusive` (`pg_advisory_xact_lock_shared` / `pg_advisory_xact_lock` on `(1263881796, 2)`) — shared on cited `submit_review`, `claim_review`, and `record_review_decision`; exclusive on all publication, revocation, supersession, withdrawal, and reconciliation writes.
    - `L3`: `User` (`FOR NO KEY UPDATE` via `lock_user` for runtime account/review writes) -> `L4`: `AstrologerProfile` -> `L5`: `BirthProfile` -> `L6`: editorial-only knowledge row locks (`KnowledgeSource` -> `KnowledgeChunk` -> `KnowledgeDisplayApproval` `FOR UPDATE`) -> `L7`: `ReviewItem` (`FOR UPDATE`, ordered by `id.asc()`) -> `ReviewDecision`.
  - Because cited `submit_review`, `claim_review`, and `record_review_decision` acquire `L2` shared before reading eligibility/evidence and hold it until commit, a concurrent `withdraw_source_release(..., rights_withdrawn=True)` (`L1 -> L2 exclusive`) either commits first (causing blocked submissions/claims/decisions to fail closed) or unblocks after commit and immediately purges the persisted `ReviewItem` and redacts `ReviewDecision` notes in the same transaction.
  - Normal rights withdrawal (`withdraw_source_release(..., rights_withdrawn=True)`) always executes mandatory active-record removal/redaction (`purge_withdrawn_source_review_evidence`) and reports `review_evidence_erased=True`; no bypass flag exists. For out-of-band/direct-SQL recovery, `_evidence_has_withdrawn_source` immediately blocks reviewer/admin exposure (read-time access block only), and `reconcile_withdrawn_source_review_evidence` provides a privileged recovery path to complete active-record removal/redaction.
  - **Active-record deletion vs. physical storage erasure & chat delivery boundary:** These transactional locks guarantee zero withdrawn passage text remains accessible or retained in active `review_items` / `review_decisions` rows once `withdraw_source_release` completes (verified in native PostgreSQL concurrency and restricted-role tests across two disposable databases). However, nulling/redacting columns in PostgreSQL is logical deletion from active database records—not physical erasure of underlying storage pages, MVCC dead tuples prior to `VACUUM`, WAL segments, Neon branch history/PITR snapshots, or backups. Similarly, stateless `/api/v1/chat` rechecks live approval and publication state immediately prior to returning a response, but cannot retract an HTTP response already serialised and delivered to a client over the wire.

## Commit 15.5 live integration verification

- The cited assistant-to-astrologer flow used explicit user consent and a privacy-minimised evidence projection. An administrator released the assignment, another practitioner claimed it and submitted a correction, and the user saw the decision. Practitioner decisions left published knowledge unchanged.
- After backend restart, practitioner detail, claim, release, and decide returned HTTP `404` for cancelled and nonexistent reviews with matching JSON and `Cache-Control: no-store`.
- Read-only PostgreSQL verification confirmed persistent review evidence removal and expected decision-note redaction after consent withdrawal, cancellation, and profile deletion. The synthetic birth profile and chart snapshot were absent.
- Administrator audit timestamps reuse the Nepali review timestamp formatter and preserve the machine-readable timestamp. Interface switching synchronises the document language and retains `lang="en"` and exact text on approved English passages. The affected admin Playwright suite, two bilingual Grounded Assistant checks, TypeScript, ESLint, and Git whitespace checks passed.
- All 29 inventoried synthetic accounts were inactive after cleanup. The two astrologers were suspended before deactivation, and 21 accounts were newly deactivated. All 23 operations succeeded. An existing practitioner session received HTTP `403` on the queue after suspension and HTTP `401` on the user endpoint after deactivation. Two historical review records and 25 sampled audit entries remained accessible to the administrator. All 23 cleanup audit entries were confirmed.

## Claim selection from compound chat

Each supported part has its own review action, consent state and receipt
within the conversation. The action submits the selected part's
`reviewable_claim`, answer language, reason, consent and snapshot binding to
the existing singular `POST /api/v1/reviews`. General claims submit a null
snapshot. A chart action is available while its original snapshot is selected.
Changing chart or account cancels in-flight UI work. The browser checks the
selected part's target, certainty, evaluation and citation relationships
before enabling review.

The review service independently authorizes the account and snapshot, rebuilds
publication and fact evidence and validates the selected claim. A citation for
a different target cannot carry the review. Unavailable parts offer no review
action. Existing consent withdrawal, rights withdrawal redaction and reviewer
authorization apply. The workspace prevents repeat dispatch while a submission
is pending and replaces that part's action with a receipt after success. The
existing server accepts distinct submission requests for equivalent evidence
from other turns or clients. This change adds no review table or conversation
identity.

## Independent second assessment

The owner can explicitly allow a second approved astrologer from User Review History. The original consent still covers one practitioner. Historical submissions enter the second queue only after new consent and while the evidence is eligible. The second queue opens once the first decision exists and exposes a separate ID, language and assignment state. Claiming it shows only the original minimized evidence and digest. The second practitioner sees neither the first decision nor its author. The submitter and first practitioner cannot claim or decide the second assessment.

Both decisions bind the same evidence version and digest. The second assessment stores a categorical decision and reason under the original review, with no evidence copy or free text. The original rating and review status stay intact. A different category creates a disagreement in Admin Reviews. An Admin can record that the first or second assessment stands, or record an inconclusive resolution. Resolution preserves both decisions and confers no knowledge publication rights.

Second evidence access and resolution close 30 days after the original review was submitted. Every claim and decision checks current approval, consent, chart presence, exact source approval and the evidence digest. A pending assignment with an invalid credential epoch can be claimed by another eligible practitioner. Purging evidence detaches the second reviewer from the record. Erasure clears the reviewer reference. Completed categorical decisions may remain in the redacted trail, following the existing minimization model. Follow the existing backup reconciliation gate before restoring access.

Admin counts are current, consented English and Nepali populations. Reviewed items count one initial decision per eligible item. Paired items count one completed independent second assessment, with agreements measured by equal decision category. The agreement rate divides exact agreements by paired items and is unavailable with zero pairs. Unresolved disagreements include cases whose evidence window has closed. Resolution outcomes remain separate from the original ratings. These descriptive counts do not estimate inter-rater reliability or make a synthetic run a human study. [Independent study protocol](../evaluation/assistant-human-review-coordinator.md)

### Isolated startup and compatibility

Keep the existing 0017 launcher on its provisioned database. Both agreement flags default off. On a separately authorized synthetic database, apply `0019_review_agreement` after `0018`, then run [the agreement grants](../../scripts/grant-review-agreement.sql) as owner with `psql -X -v ON_ERROR_STOP=1 -v app_role=<restricted_runtime>`. Use an explicit loopback target and verified TLS. Run the readiness probe as runtime before setting `REVIEW_AGREEMENT_ENABLED=true` for FastAPI and `NEXT_PUBLIC_REVIEW_AGREEMENT_ENABLED=true` for Next. Leave the Tier 1 activation setting separate. Existing operator data stays on 0017 until an explicit upgrade is authorized. Downgrade refuses to discard agreement records.

The synthetic HTTP scenario and connected browser probe live in the repository. The workstation runner at `D:\DevCache\Kundali\review-agreement\qualify.py` supplies the isolated database and generated synthetic credentials in memory. It uses the existing 0017 PostgreSQL provisioning tools on D:, creates a separate run directory, and stops its services. Run the following commands from the repository root.

```powershell
$env:TEMP = 'D:\DevCache\tmp'
$env:TMP = $env:TEMP
& .\backend\.venv\Scripts\python.exe -B D:\DevCache\Kundali\review-agreement\qualify.py
```

Run the existing 0017 demo with `& .\scripts\academic-demo.ps1 -Action Start`. It uses the newer Tier 1 AI artifact and retained calculation artifact where available, while leaving the independent review feature off. A live launcher smoke confirmed 0017 readiness, Admin sign-in, both dashboards reporting `current`, and clean shutdown without migration.

### Observed synthetic qualification

PostgreSQL 18.4 with pgvector 0.8.7 passed the isolated 0017-to-0019 upgrade, verified TLS, readiness and restricted grant checks. The harness denied self-review, unconsented access, a stale digest and duplicate decisions. It exercised evidence expiry, withdrawal, suspension and reassignment, and reviewer erasure. Direct restricted SQL could not overwrite either a completed second decision or a recorded resolution. Connected Chromium exercised the blinded queues in both languages and resolved the Nepali disagreement in Admin Reviews. All qualification accounts and ratings were synthetic.

| Review language | Reviewed | Paired | Agreements | Disagreements | Unresolved after resolution | Inconclusive |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| English | 2 | 1 | 1 | 0 | 0 | 0 |
| Nepali | 1 | 1 | 0 | 1 | 0 | 1 |

Before any pairs existed the API returned an unavailable agreement rate. The Nepali disagreement appeared as unresolved until the Admin recorded its outcome. The Tier 1 qualification launcher remains pinned to 0018, and the independent review API confers no serving rights.

# Astrologer Review Architecture and Data Model

**Milestone:** Commit 15.1 (persistence layer and lifecycle services).  
**Status:** Implemented and verified for SQLAlchemy models, Alembic revision `0008_astrologer_reviews`, privacy-minimised contracts, lifecycle services, suspension/deletion hooks, offline SQLite/DDL tests (55 focused offline tests + 16 DB readiness tests), disposable native PostgreSQL concurrency tests (`kundali_test_reviews_retry`, 6 passed), and development database migration with restricted-role grants and backend `/health` check. HTTP review endpoints and frontend review workspaces remain planned for subsequent milestones.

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

# Knowledge ingestion and baseline retrieval

Commit 12.2 implements the offline foundation in the
[corpus research and design](knowledge-corpus-design.md). There is no
public knowledge API, and no retrieval or embedding is invoked by chart
calculation.

## Candidate releases

The two [draft manifests](knowledge-candidates/) contain 35 original
English paraphrases. They contain neither complete translations nor
scan copies. Their edition-specific provenance is:

| Candidate | Pages checked and included |
| --- | --- |
| 19 from the English Iyer *Bṛhat Jātaka* (1885) | Printed pages 10, 12, 14 and 15. Ch. I's exaltation table distinguishes the sign from the principal degree. House descriptions are tied to the ascendant. Ch. II supplies planetary symbolism and Iyer's lunar-node terminology. [Wellcome item](https://wellcomecollection.org/works/afmgm695) |
| 16 from the English Iyer *Bṛhat Saṃhitā* (1884–1885) | Part II printed pp. 235–239. Ch. LIV (101) supplies four screened historical Moon–Nakshatra motifs, with the strength qualification at the end of that chapter on p. 238. Ch. LV (102) supplies sign subdivisions, with no Pada interpretations. The running headers on the latter leaves start naming the next chapter. The body headings and numbered entries identify the actual passages. [Wellcome item](https://wellcomecollection.org/works/hzaaf9ak) |

The entries were checked against Wellcome IIIF JPEG page images. The
source artifact checksum identifies the raw IIIF Presentation 2 manifest
and each locator pins the exact JPEG bytes and URL used. If Wellcome
regenerates an artifact, review the differences and issue a new version as
appropriate. No bulk OCR was ingested. The manifests carry Wellcome credit
and the edition-specific Public Domain Mark. Intended-redistribution
jurisdiction review and human editorial review remain open. Historical
motifs are descriptions of selected source imagery, without a claim that
the person has the traits or that a strength threshold has been measured.
Pada and Vimshottari interpretation remain out of the corpus.

## Knowledge Base Expansion

The [project plan §§9–10](../Kundali_Project_Plan.md#9-the-interpretation-engine-grounded-rag)
defines the source tiers, typed retrieval, grounding and review requirements.
No dedicated expansion milestone number is recorded. Commits 12.2 and 15.4A–C
established ingestion and the first publication. The [15.4C record](knowledge-shortlist-review-15.4c.md)
documents two releases and nine approved English paraphrases for controlled
academic demonstration in Nepal with Singapore-hosted storage. The other 26
candidate passages remain outside that approved release set. This audit
checked the local manifests against the recorded fingerprints. Live corpus
state was outside its verification scope.

| Implemented calculation or product concept | Coverage in the documented releases |
| --- | --- |
| Grahas, Rashis and Bhavas | General entries for Rahu and Ketu, Aries and Taurus, and houses 4, 5 and 10. Seven further Graha candidates and ten further Rashi candidates await review. The other nine houses have no candidates in these manifests. |
| Lagna, Nakshatra and Pada | No Lagna passage or typed Lagna topic. Aries and Taurus entries describe sign divisions. The four pending Moon–Nakshatra motifs have a Moon-strength prerequisite the current facts do not establish. Pada has typed applicability with no approved interpretation. |
| Planetary dignity | Two sign-specific references cover Sun–Aries and Moon–Taurus exaltation. The engine classifies dignity independently. Existing passage applicability matches planet and sign, so even a matching citation cannot assert degree-specific dignity or broader strength. |
| Vimshottari Dasha and transits | Active Dasha facts can answer supported factual questions. Typed Dasha applicability has no approved passages. Transits and ingresses have no approved passages or typed transit applicability. Iyer’s Jātaka period chapter is not a Vimshottari source. |
| Natal Yoga, D9 and D10 | Natal Yoga detection remains a stub. D9 and D10 calculations and their workspace are available. The accepted divisional scope excludes assistant interpretation. |
| General principles and uncertainty | The assistant’s English and Nepali templates supply traditional framing and uncertainty. The release contains no Nepali passages and no broad interpretive framework. Milan and Panchang remain future knowledge categories with incomplete calculation support. |

Current manifests and rows already track stable edition and release identity,
source language and tradition, typed applicability, locators down to
page/canvas/verse, and a separate checksum for exact passage text. Publication,
supersession, withdrawal and distinct display approvals cover serving state.
The bilingual administrator manages this workflow. Practitioner review of
individual readings is implemented. Credential-bound Tier 1 authorship and
consented promotion are pending. The vector build interfaces and pgvector
storage exist. The documented release had no vectors or third-party processing
grant, and the current assistant uses local approved keyword retrieval.

Prioritize a forward release from the existing Wellcome witnesses, beginning
with Gemini and Leo sign divisions and the Mars–Capricorn source note. These
are pending candidates that fit existing typed applicability. Retain the
edition, translator, exact page, Wellcome credit and Kundali paraphrase credit.
Record scoped reuse permission and secure human editorial and exact-text
display approvals for the forward release before serving it. The existing
clearance does not cover worldwide publication, additional passages or hosted
embedding. The ancient Sanskrit original, Iyer’s English translation and the
digital surrogate have separate rights evidence. Keep the GRETIL transcription
and unresolved modern translations outside the active corpus. Consider
rights-cleared original Nepali explanations for Lagna, uncertainty and
Vimshottari first when contributor terms and review are available.
[Edition and rights decisions](knowledge-corpus-design.md#source-decisions) ·
[Candidate applicability and passage review](knowledge-candidate-review-15.4c.md)

## Schema and import

Revision `0006_knowledge_corpus` follows `0005_resolved_bs_profiles`. It
adds `knowledge_sources` keyed by source ID and version and
`knowledge_chunks` keyed by `source@version/key@revision`. PostgreSQL
uses JSONB for provenance, rights, locators and validated applicability.
The corpus tables contain no embedding column. The separate build and
vector tables are described in [Embedding builds](knowledge-embeddings.md).
The partial unique index permits a single
enabled release per source lineage. The foreign keys require existing
source versions, and revision supersession links to the prior release.
Downgrade drops the two corpus tables and their contents.

With the project environment loaded, run from `backend`:

```powershell
.\.venv\Scripts\python.exe -B -m app.knowledge.ingestion ..\docs\architecture\knowledge-candidates\brihat-jataka-iyer-1885.json
```

Use `--artifact <local IIIF manifest>` to verify the optional pin against
locally acquired bytes. Page-image pins support manual reproduction of
editorial verification. The dry run prints the canonical manifest SHA-256
used by admin preview and draft import. Pass `--expected-manifest-sha256` with
the [recorded release fingerprint](knowledge-shortlist-review-15.4c.md#published-v1-manifest-digests)
to distinguish the approved shortlist from the research drafts that share its
source IDs and versions. A mismatch exits with code 2. The digest identifies
the manifest after canonicalization. Human clearance and live serving
status require the publication records. Admin preview and transactional import
share the same stored-lineage checks. An authorized
operator workflow can call `parse_manifest(bytes)` followed by
`import_manifest(session, manifest)` with a fresh session and the approved
database target. The import owns one transaction and validates digests,
revision conflicts and test isolation. An identical re-import leaves
existing review and publication state intact. Source and chunk content
are immutable at the importer boundary. Corrections use new versions
and changing a conceptual chunk requires a new logical revision.

For a forward release, repeat `--prior-release <manifest> <canonical-sha256>`
once per earlier version, in order. The dry run can then verify the complete
local lineage against recorded fingerprints and enforce revisions even when a
chunk reappears after being omitted. This check reads the supplied files.
Stored lineage, rights and approvals are verified separately by the
authorized publication workflow.

All imports create disabled releases and pending chunks. A separate
editorial workflow must record approval before enabling production results.
The database enforces required review references and publication checks.
No application route grants publishing privileges. Tier 1 is reserved
until real contributor and approval records can be enforced. Test sources
are isolated by collection and namespace.

## Retrieval contract

`retrieve(session, Search(...))` takes selected topics, languages and
keywords plus trusted, typed evidence projections from the caller.
Chart facts stay outside the shared database. Applicability is a tagged
union whose topic distinguishes general descriptions from placement rules.
Specific rules require one fact to satisfy all fields. Missing and
uncertain fields cannot make a definite claim. Approximate-time matches
carry a conditional flag. Dasha matching also checks the requested
snapshot and evaluation instant against each candidate fact. No chart API
or interpretation caller is wired to this function yet.

SQL filters publication, rights, collection, topic and language first.
The service checks rights and applicability before scoring overlap of
normalized Unicode tokens in the text and typed entity labels. Positive
matches sort by score, then tier, then immutable citation ID. Results are
bounded, and unsupported queries return an empty tuple. Historical
`resolve_citation` can resolve an approved citation from a disabled release
while the stored rights allow it. A withdrawal must mark every affected
release excluded and disabled. The resolver then returns no text.

Offline fixtures exercise English lexical and applicability cases.
They do not establish meaningful Nepali or cross-language quality.

## PostgreSQL verification

Development migration `0006_knowledge_corpus` completed with exit code
0. The focused disposable PostgreSQL suite passed all four tests in
39.97 seconds. It covered migration/ORM consistency, ingestion rollback,
idempotency, conflicting revisions, competing enablement attempts,
retrieval gates, and historical citations. The corrected readiness
checker passed five focused offline tests.

On 28 November 2026, the read-only runtime check confirmed that
`kundali_dev_app` connected with TLS `verify-full` and required channel
binding. The readiness checker returned 0 at `0006_knowledge_corpus`
with pgvector installed. Both `public.knowledge_sources` and
`public.knowledge_chunks` were readable and contained zero rows.
Effective `SELECT` was true on both tables. Effective `INSERT`,
`UPDATE`, `DELETE`, `TRUNCATE`, `REFERENCES`, and `TRIGGER` were false,
as measured by privilege inspection. The production retrieval function
returned zero matches. The local backend started, returned HTTP 200
from `GET /health`, and was stopped after verification.

## Controlled publication lifecycle and display approvals (Commit 15.4A)

Revision `0009_knowledge_publication` and `app/services/knowledge_publication_service.py` add explicit transactional boundaries between draft ingestion, human rights clearance, chunk editorial approval/rejection, persistent exact-text display approval (`knowledge_display_approvals`), source release publication/supersession, and withdrawal:

| Stage / control | Service and database invariants |
| --- | --- |
| **1. Draft ingestion** | `import_manifest` and `ingest_draft_manifest` create disabled releases (`enabled=false`), `rights_clearance_status='pending'`, and `editorial_status='pending'` chunks. A manifest's asserted `rights.status` never acts as human rights clearance. |
| **2. Source rights clearance** | `clear_source_rights` / `reject_source_rights` require an active administrator (`Permission.KNOWLEDGE_PUBLISH` + `lock_administration`), `collection='production'`, `tier IN (2, 3)`, and valid serving rights (`public_domain_mark`, `licensed`, or `project_owned` with reproduce/redistribute), recording `rights_cleared_by`, `rights_cleared_at`, and `rights_clearance_reference`. |
| **3. Chunk editorial review** | `approve_chunk_editorial` / `reject_chunk_editorial` verify applicability and live UTF-8 SHA-256 integrity and record `editorial_reviewed_by`, `editorial_reviewed_at`, and `editorial_review`. Rejecting a chunk atomically revokes any active display approval for that citation. |
| **4. Exact-text display approval** | `approve_passage_display` / `revoke_passage_display` persist rows in `knowledge_display_approvals` bound via composite foreign keys and check constraints to `(citation_id, source_id, source_version, content_sha256, language)` with `approved_by`, `approved_at`, `review_reference`, and revocation history (`uq_knowledge_active_display_approval` permits at most one `active` row per citation). Automated safety checks (`passage_is_safe`) act only as defense-in-depth and never suffice alone. |
| **5. Release publication & supersession** | `publish_source_release` requires human rights clearance, at least one editorially approved chunk, and forward-only version ordering; it atomically disables any active predecessor release and marks prior active display approvals `superseded` (`resolve_citation` remains available for historical citations while source rights permit). |
| **6. Withdrawal** | `withdraw_source_release` acquires `L1` admin + `L2` exclusive knowledge advisory locks, sets `enabled=false`, records `withdrawn_by`/`withdrawn_at`/`withdrawal_reason`, and revokes active display approvals. With `rights_withdrawn=true`, it sets `rights_clearance_status='withdrawn'`, `rights_status='excluded'`, clears `permitted_uses`, and mandatorily runs `purge_withdrawn_source_review_evidence` (reporting `review_evidence_erased=true`) so copied source passages in active `review_items` rows are nulled and linked `review_decisions` free-text notes are redacted (logical active-record removal/redaction, distinct from physical erasure of storage pages, MVCC dead tuples, WAL, Neon branch history, and backups). Cited `submit_review`, `claim_review`, and `record_review_decision` hold `L2` shared advisory locks (`SELECT`-only on knowledge tables), guaranteeing no concurrent review commits unpurged withdrawn passage text; stateless chat rechecks live approval before returning but cannot recall already-delivered HTTP responses. |

- **Bounded fail-closed retrieval:** `approved_search_statement`, `approved_current_matches`, `active_display_approval_tuples`, and `get_chat_passage_approvals(db)` replace the empty in-memory registry and `_MAX_APPROVALS = 64` cap. Both Grounded Assistant (`chat_service.py`) and Astrologer Review submission (`review_service.py`) query active approvals filtered by topic/language and recheck live source publication, rights clearance, editorial status, and display approval right before returning cited content. Deterministic chart-fact and active-Dasha answers remain unaffected when no knowledge is approved.
- **Tier 1 status:** Tier 1 remains disabled (`ck_knowledge_source_tier: tier IN (2, 3)`). Enabling Tier 1 in a future milestone requires verified practitioner credentials (`AstrologerProfile.status = 'approved'`), signed contribution-rights agreements (`reproduce`, `redistribute`, `adapt`), and separate human editorial/display approval without ever auto-promoting practitioner `ReviewDecision` notes or `proposed_text`.
- **Verification & pending work:** Offline unit/integration suites (using original fictional synthetic passages, including `> 64` approved passages, mid-request revocation, corrupted approval records, rollback, and review purge), Alembic PostgreSQL `--sql` emission, Ruff, mypy, `lint-imports`, and all **6/6 native PostgreSQL verification requirements** across two disposable databases passed (initial run: migration/model consistency, populated `0008 -> 0009` legacy corpus migration, and concurrent rights withdrawal vs. review submission/decisions; corrected retry with test-harness-only fixes: publication constraints/display approvals, concurrent publication/rollback, and restricted-role publication/runtime boundaries — 3 passed, 31 deselected in 125.00s, exit code 0). Development migration `0009_knowledge_publication` was subsequently applied with verified TLS; effective `kundali_dev_app` and `kundali_dev_editorial` privileges, preserved development counts (`31` users, `19` review items, `6` review decisions, `178` audit logs, `0` birth profiles/chart snapshots, `0` knowledge sources/chunks/embedding builds/vectors/display approvals), and backend factory `GET /health` (`200`) all passed. Dropping the disposable test databases and conducting human editorial + launch-jurisdiction clearance on the 35 pending candidate passages remain pending (no candidate corpus was imported or published in Commit 15.4A).

## Bilingual Editorial Administration API & Workspace (Commit 15.4B)

Commit 15.4B exposes controlled draft ingestion, human rights clearance, passage editorial review, exact-text display approval/revocation, release publication/supersession, and withdrawal through authenticated HTTP routes (`backend/app/api/v1/admin_knowledge.py`) and a bilingual `EN` / `नेपाली` **Knowledge library** workspace inside `/admin`.

- **Separate server-only editorial DB boundary:**
  - `KUNDALI_EDITORIAL_DATABASE_URL` (`repr=False`, `exclude=True`) is optional on the runtime server and loaded only by `scripts/load-dev-editorial-secrets.ps1` (`D:\DevSecrets\Kundali\editorial-db.dpapi`), whereas `scripts/load-dev-secrets.ps1` explicitly clears any stale `KUNDALI_EDITORIAL_DATABASE_URL`. Control-character and configuration checks run lazily inside `get_editorial_engine()` so malformed editorial config cannot break ordinary runtime startup.
  - `editorial_postgres_url(...)` enforces verified TLS, matching `(host, port, database)` target with `DATABASE_URL`, a username distinct from the runtime role, and rejection of owner/migrator roles (`neondb_owner`, `postgres`, `*_migrator`, `*_owner`).
  - `get_editorial_db()` enforces runtime `Permission.KNOWLEDGE_PUBLISH` bearer + active-admin authentication (`401`/`403`) *before* opening an editorial session, maps missing/invalid configuration or DB/driver errors to sanitised HTTP `503` (`code: "editorial_unavailable"`), never falls back to runtime/owner credentials, guards rollback on exception, and always closes in `finally`. Ordinary Kundali routes remain fully operational when editorial configuration is absent.
- **Authenticated `/api/v1/admin/knowledge/*` endpoints (`Cache-Control: no-store`, bounded payloads):**
  - *Reads (`GET`):* `/sources`, `/sources/{source_id}/{version}`, `/sources/{source_id}/{version}/chunks`, `/sources/{source_id}/{version}/chunks/{chunk_key}`, `/sources/{source_id}/{version}/approvals`.
  - *Dry-run validation & draft ingestion (`POST`):* `/manifests/validate` (read-only duplicate JSON key rejection, `2 MB` manifest JSON / `2.5 MB` HTTP / `200`-chunk limits enforced before full Pydantic parsing, test-collection exclusion, SHA-256 verification, and lineage check) and `/manifests/import` (`201` + `Location` when inserted, `200` on identical re-import, `409` on revision/digest conflict; always lands disabled + `pending`).
  - *Lifecycle & approval actions (`POST`, `16 KB` body bound, no DB grant widening):* `/sources/{source_id}/{version}/rights/clear`, `/sources/{source_id}/{version}/rights/reject`, `/sources/{source_id}/{version}/chunks/{chunk_key}/editorial/approve`, `/sources/{source_id}/{version}/chunks/{chunk_key}/editorial/reject`, `/sources/{source_id}/{version}/chunks/{chunk_key}/display/approve` (`201`), `/sources/{source_id}/{version}/chunks/{chunk_key}/display/revoke`, `/sources/{source_id}/{version}/publish`, and `/sources/{source_id}/{version}/withdraw`.
  - *API safeguards:* Mutations require `expected_manifest_sha256` or `expected_content_sha256` digest binding (`422` on mismatch); `/publish` unconditionally calls `publish_source_release(..., require_display_approval=True)` atomically under `L1`/`L2` advisory locks and `FOR UPDATE` row locks (`409` `no_usable_passages` when zero genuinely eligible active display approvals exist, with `allow_empty_display_approvals` removed from `SourcePublishRequest` so HTTP `extra="forbid"` rejects bypass attempts with `422` while preserving `publish_source_release`'s default `require_display_approval=False` for direct service callers); any withdrawn version (`withdrawn_at IS NOT NULL`, whether ordinary editorial withdrawal or rights withdrawal) cannot be re-cleared, re-approved, or republished (requiring a new forward version to restore serving, while editorial withdrawal preserves escalation to permanent rights withdrawal); `/withdraw` delegates directly to `withdraw_source_release` with zero bypass of mandatory `rights_withdrawn` evidence purging; and `reconcile_withdrawn_source_review_evidence` intentionally remains CLI/service-only rather than a routine browser route.
- **Bilingual `/admin` Knowledge library & audit labels:**
  - `AdminKnowledgePanel`, `KnowledgeImportDialog`, `KnowledgeSourceDetail`, and `KnowledgePassageInspector` follow `frontend/DESIGN.md` (`Observatory Timetable`) with full `EN` / `नेपाली` parity (`knowledge.en.json`, `knowledge.ne.json`) and localized `/admin` audit descriptions for all 10 `knowledge:*` actions and 3 target types (`knowledge_source`, `knowledge_chunk`, `knowledge_display_approval`).
  - The workspace visually separates manifest-asserted rights from human rights clearance, editorial approval from exact-text display approval, and enabled releases from usable passages (`Enabled · 0 usable passages` amber warning), renders distinct terminal rights-withdrawn, editorial-withdrawn (with forward-version guidance and rights-withdrawal escalation), published, superseded, and draft states, uses a `32:68` desktop split with collapsed technical digests and localised astrological metadata, and omits bulk-approve shortcuts or prefilled review references.
- **Completed verification & remaining limitations:**
  - *Offline & static checks:* Affected backend regression suites (`20 passed`), `ruff`, `mypy`, `lint-imports` (`2 kept, 0 broken`), frontend unit tests (`knowledge.test.mjs`, `format.test.mjs`, `admin.test.mjs`), `tsc --noEmit`, `eslint`, Next.js production build (`16/16` static routes), and mocked Playwright checks across `EN` / `नेपाली` at `1440`, `768`, `375`, and `320` passed (`0` horizontal overflow, `0` console/page errors, `0` browser storage writes).
  - *Live Neon development verification (`neondb`):* Runtime-only mode (`kundali_dev_app`, no editorial secret) returned `200` on `/health`, `/api/v1/me`, `/api/v1/admin/users`, and `/api/v1/profiles`, `401`/`403` on unauthenticated/non-admin knowledge calls, and `503` (`editorial_unavailable`, `Cache-Control: no-store`) for admin knowledge calls. Editorial-enabled mode loaded `D:\DevSecrets\Kundali\editorial-db.dpapi` cleanly via `load-dev-editorial-secrets.ps1`, connected runtime as `kundali_dev_app` and editorial as `kundali_dev_editorial` with verified TLS on `neondb`, returned `200` (`total: 0`, `Cache-Control: no-store`) on `GET /api/v1/admin/knowledge/sources`, passed unmocked live Chrome verification across `EN`/`नेपाली` at `1440px` and `375px` plus unrelated `/admin` tabs with zero console/page errors or credential leakage, and left all five knowledge tables (`knowledge_sources`, `knowledge_chunks`, `knowledge_display_approvals`, `embedding_builds`, `knowledge_chunk_vectors`) at count `0`.
  - *Final native PostgreSQL gate (`kundali_test_pub_guard`):* `test_postgres_restricted_roles_publication_and_runtime_boundaries` and `test_postgres_knowledge_guarded_publication_and_concurrency` both **PASSED** (`2 passed, 33 deselected, 1 known deprecation warning in 176.58s`, exit code `0`), confirming atomic `require_display_approval=True` enforcement, `409` `no_usable_passages` and `422` bypass rejection, revoked/corrupted approval rejection, `pg_blocking_pids` serialization between revocation and guarded publication in both orders, and real `kundali_dev_editorial` privilege compatibility.
  - *Remaining limitations:* Row-level security remains disabled for table-level `SELECT`, direct SQL writers can bypass application advisory locks, active-record withdrawal cleanup (`evidence_payload = NULL` and decision-note redaction) is logical deletion rather than physical WAL/storage/backup erasure, stateless chat cannot recall already-delivered HTTP responses, Tier 1 remains disabled, disposable test databases (`kundali_test_publication`, `kundali_test_publication_retry`, `kundali_test_pub_guard`) remain pending authorized cleanup, and human editorial + launch-jurisdiction clearance of the 35 candidate classical passages remains pending.

## Explanation-purpose review of display-approved passages

An active administrator with `KNOWLEDGE_PUBLISH` can review an existing approval in **Knowledge library → Passages**. The console displays the exact passage, provenance, applicability and active display approval before asking for confirmation and a review reference. Passage list and detail responses report `explanation_status` as `pending`, `reviewed` or `ineligible`. The existing display and retrieval fields still describe display eligibility. A rights-cleared draft with a staged display approval becomes eligible for this review after publication.

`POST /api/v1/admin/knowledge/sources/{source_id}/{version}/chunks/{chunk_key}/explanation/review` accepts `attest` or `remove`, explicit confirmation and a review reference. The request binds the inspected approval ID, citation, version, digest, language and typed applicability. The service takes the administration and exclusive knowledge lifecycle locks, then locks the source lineage, passage and active approval. It checks the live evidence and rejects stale bindings with `409`. Recognizable reference-only text and unsafe content fail the explanation checks.

Within one transaction, the service supersedes the inspected approval, inserts a replacement for the same exact text and writes an audit event linking the old and new approval IDs. The replacement records the authorized actor and server timestamp. For an attestation, the server binds the review reference to the canonical typed-rule fingerprint. Removal creates an ordinary display approval. The original review remains in approval history. The existing one-active-row constraint and history contract support the transition without a migration or backfill. Chat release revalidates the active approval identity under its shared lifecycle lock. [Chat release contract](grounded-chat-api.md#opt-in-compound-response)

Reviewers must assess the passage against the scope of the actual typed concept. Rights clearance, editorial approval and exact-text display approval remain separate decisions. The structural checks and the attestation record establish eligibility to serve the passage. Assessing whether it answers the particular question or entails a claim requires separate semantic judgment. [Evidence adequacy](evidence-adequacy-18.3.1.md#reviewed-explanation-purpose)

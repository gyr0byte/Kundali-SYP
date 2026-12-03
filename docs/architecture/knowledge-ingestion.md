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
editorial verification. The CLI always runs a dry validation. An authorized
operator workflow can call `parse_manifest(bytes)` followed by
`import_manifest(session, manifest)` with a fresh session and the approved
database target. The import owns one transaction and validates digests,
revision conflicts and test isolation. An identical re-import leaves
existing review and publication state intact. Source and chunk content
are immutable at the importer boundary. Corrections use new versions
and changing a conceptual chunk requires a new logical revision.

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
- **Verification & pending work:** Offline unit/integration suites (using original fictional synthetic passages, including `> 64` approved passages, mid-request revocation, corrupted approval records, rollback, and review purge), Alembic PostgreSQL `--sql` emission, Ruff, mypy, `lint-imports`, and all **6/6 native PostgreSQL verification requirements** across two disposable databases passed (initial run: migration/model consistency, populated `0008 -> 0009` legacy corpus migration, and concurrent rights withdrawal vs. review submission/decisions; corrected retry with test-harness-only fixes: publication constraints/display approvals, concurrent publication/rollback, and restricted-role publication/runtime boundaries — 3 passed, 31 deselected in 125.00s, exit code 0). Development migration `0009_knowledge_publication` was subsequently applied with verified TLS; effective `kundali_dev_app` and `kundali_dev_editorial` privileges, preserved development counts (`31` users, `19` review items, `6` review decisions, `178` audit logs, `0` birth profiles/chart snapshots, `0` knowledge sources/chunks/embedding builds/vectors/display approvals), and backend factory `GET /health` (`200`) all passed. Out-of-band editorial tooling requires separate private credential configuration for `kundali_dev_editorial` (not `load-dev-secrets.ps1`); dropping the disposable test databases and conducting human editorial + launch-jurisdiction clearance on the 35 pending candidate passages remain pending (no candidate corpus was imported or published in Commit 15.4A).

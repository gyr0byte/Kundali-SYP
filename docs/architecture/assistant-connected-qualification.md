# Phase 7.2 · Connected Assistant qualification

13 December 2026, Windows, starting at `8ac1ef819f52c092e3375ab5146685fa59c8a982`.
The [Phase 7.1 matrix](assistant-integrated-qualification.md) was exercised
locally with deterministic answers. No inference, external semantic review,
vector retrieval, hosted database, delivery worker or deployment was involved.

## Isolation and preservation

All endpoints used 127.0.0.1. PostgreSQL 18.4, pgvector 0.8.7 and Alembic
`0020_quality_observations` were verified. Disposable clusters required TLS,
SCRAM and a verified local CA. Plaintext and hostname mismatch failed.
The bootstrap role handled provisioning and synthetic fixtures. The app used
`kundali_dev_app` and editorial changes used `kundali_dev_editorial`.

| Purpose | Port | Evidence |
| --- | ---: | --- |
| Genuine `kundali_editorial_nepal` | 54924 | Database only, without launching the demo application |
| Synthetic `kundali_test_0017`, OID 16388 | 52466 | FastAPI 8722, Next.js 16.4.6 dev 3722 |
| Synthetic `kundali_tier1_feedback` | 51243 | Separate name and OID gated promotion rehearsal |
| Final recovery source `kundali_test_0017` | 56667 | Fresh cluster, separate random `kundali_restore_*` targets for restore and interruption |

The genuine cluster used its restricted runtime login with read-only defaults
at startup and connection, plus explicit repeatable-read read-only transactions.
The role itself retains its usual application grants. Before and after, 20
enabled cleared sources, 326 approved revisions, 326 unique active approvals
and 163 English/Nepali applicability pairs matched the protected Phase 2
publication inventory. Checks covered manifest and text SHA-256, exact approval
and citation IDs, locators, rights, publication reviews and explanation markers
bound to typed rules. Ordered full-row hashes matched across all three knowledge
tables, 44 encrypted profiles and 44 snapshots. No genuine data was imported
into the synthetic runs. This was an inventory check, without replaying the corpus.

## Connected results

- Login issued tokens, refresh rotated within the family, replay and logout
  invalidated access. Five invalid credentials returned 401 and the sixth 429.
  Missing CSRF and foreign Origin each returned 403. A reader could not use
  Admin knowledge routes. Foreign chart, chat snapshot and history returned 404.
- Chromium used real login, calculated a selected profile and opened Assistant
  from the chart at 1440 px English and 390 px Nepali. No API responses were
  intercepted. Both passed Enter submission, citation expansion and exact ID,
  passage hashing, two-part Venus, Moon then its star, displayed birth overview,
  language reversal, partial education, unsupported lottery, chart deselection
  and reselection, clearing, explicit storage consent, overview save, reopening
  via the locale URL, logout and second-reader isolation. Keyboard title focus,
  consent gating and width checks passed. Axe reported no WCAG 2 A/AA or 2.1 AA
  violations in the reopened chat region. This excludes full manual accessibility.
  Empty Milan and Panchang reads returned 404. Dev logged a logo sizing warning.
  The production build requires HTTPS for auth and rejected loopback HTTP.
- Synthetic 18 January 2024, 05:45 Kathmandu yielded Sagittarius rising and
  Moon in Aries, house 5, Ashwini Pada 1. API probes covered house occupants,
  Venus house 12 and neutral Scorpio dignity, MD Ketu, AD Rahu, PD Mercury,
  period boundaries, Jupiter D9/D10, transit and birth, career, education and
  relationship sections. Missing explanatory coverage produced partial readings.
  These checks establish application agreement with stored calculations, without
  an independent ephemeris or classical interpretation assessment.
- English, Nepali, Romanized and mixed turns preserved star lookup across
  subject changes, selected the second placement for explanation, followed
  house 10 to its ruler and dignity, switched topics and clarified ambiguous
  Venus operations. Temporary context survived valid reuse. Another login,
  another owner or chart, reset, token tampering and re-encrypting the same
  snapshot prevented inheritance. Controlled authenticated token fixtures
  changed owner, revision, digest and issue time by 15 minutes. All failed
  closed. A copied valid token can still be reused inside its original scope
  until expiry or family revocation.
- Seven saved turns survived pagination, fresh login and export with matching
  answers. A transit follow-up had a fresh instant while history retained both
  originals. Nepali, overview, supported placement and calculation variants
  round-tripped. An unsupported turn left revision 7 unchanged and could not
  replace the last saved subject. An empty second conversation had no antecedent.
  Client-supplied answer injection returned 422. Deletion and controlled expiry
  returned 404 on subsequent read. Ordinary free-form serving stayed disabled.

## Ordering, revocation and review

Two simultaneous HTTP submissions with one identical request ID returned the
same committed receipt. Conflicting content under that ID and distinct IDs
against one revision each produced one 200 and one 409. Each race left one
turn and revision 2. No database deadlocks were observed.

Holding the knowledge advisory lock until logout completed reproduced a 200
and a committed turn after the session was already rejected by /me. A role
change to Admin also bypassed the fresh-login requirement during a pending
turn. The release check previously read only the account and permissions.
It now checks the authenticated family and Admin token under the owner lock.
Both HTTP races returned 401 on repeat. The existing order remains shared
knowledge lock, then owner row. A release already authorized under those locks
can finish before a waiting writer. This provides no global response-time fence.

Additional FastAPI TestClient probes used real login tokens and PostgreSQL.
A controlled hook between planning and final acquisition committed deletion
(404), rename (409), profile revision change (409), disablement (401) or logout
(401). Removing CHAT_USE in process simulated permission loss (403). None
stored a turn. Separate editorial transactions revoked Mars display, withdrew
Jupiter rights and replaced Venus explanation approval. In-flight submissions
returned 200 with no saved turn or stale excerpt. History withheld all three.
Renewed Venus eligibility allowed fresh answers while the original approval
stayed unavailable. Sun remained accessible. Display-only Mercury and absent
Ketu abstained. Temporary and saved references could not revive Mars.

Missing consent returned 422. Reader and Admin could not claim a review.
An approved synthetic practitioner claimed and verified it. Foreign withdrawal
returned 404. Owner withdrawal cleared evidence. Submit, claim, decision and
withdrawal each had one audit event. The isolated promotion harness exercised
separate synthetic author, accepting Admin and authorizing Admin, exact revision
and digest, rights and explanation attestations, self-authorization denial,
publication, shared-reader blocking, withdrawal, suspension and erasure.
Bilingual eligible answers went from 0/2 to 2/2 and back to 0/2. The connected
promotion used standalone drafts. Starting a blank contribution directly
from a decided review was covered by offline contribution tests only. No
real practitioner judgment or independent assessment is implied.

## Recovery and compatibility

Repeat the [disposable recovery procedure](durable-recovery.md) using
`tests/integration/test_recovery_postgres.py`. The final test took 32.98 s,
including 4.248 s for fresh-process restore and reconciliation. It checked
archive and key custody failures, journal failure rollback, missing journal,
wrong pin, sealed cutoff, interrupted reconciliation, replay, old token rejection,
account erasure, password and role restrictions, review consent, source and
approval withdrawals, and unaffected Sun. Owner export and reopened transit
and overview answers matched the snapshot. Withdrawn Moon prose stayed hidden.
Ordinary edits after backup are outside restriction replay. Same-machine DPAPI
custody and a small synthetic archive give no off-host or zero-loss guarantee.

Controlled readers loaded from Git against connected encrypted records gave
`union_tag_invalid` for calculation and overview at `b0fa90d` and overview at
`bfdee50`. Supported claims round-tripped through both historical serializers
and calculations through the latter. This isolates envelope compatibility
using current dependencies. Deploy compatible storage, export and restore
readers and UI discriminant handling before enabling writers. Once a newer
variant exists, retain capable readers during rollback. Never drop those rows.
Mixed-version running frontends were outside the check.

## Local timing

Eight sequential warm loopback HTTP samples per row, including response
transfer, zero failures in 56. Cold is one separate fresh FastAPI process per
row using TestClient against the same live PostgreSQL, excluding process startup.
SQL is summed cursor execution time for that cold request and one repeat.
Units are milliseconds. Eight observations are insufficient for a useful tail
estimate. Browser render latency was not isolated. No production capacity
inference follows.

| Request | Cold | SQL cold / repeat | HTTP median | HTTP max |
| --- | ---: | ---: | ---: | ---: |
| Moon sign | 224.8 | 19.4 / 2.9 | 17.35 | 18.6 |
| Active MD | 302.0 | 18.9 / 3.3 | 113.7 | 205.4 |
| Jupiter transit | 215.0 | 18.7 / 2.6 | 17.4 | 17.9 |
| Venus placement and dignity | 284.8 | 30.1 / 4.4 | 18.3 | 19.8 |
| Birth overview | 329.1 | 34.2 / 8.5 | 98.1 | 101.7 |
| Save current transits | 409.5 | 33.1 / 8.0 | 41.05 | 57.1 |
| Reconstruct four turns | 376.9 | 27.1 / 3.3 | 19.85 | 33.8 |

The API worker reached a sampled peak working set of 285 MiB. A deliberately
held advisory lock showed 258.91 ms of waiting in pg_locks. Normal request
lock waits were not separately sampled. Setup retries included slow disk
initialization and shutdown, dev compilation and the real chat rate limit.

## Delivery boundary

161 Assistant and 54 contribution pytest cases and the separate connected restore passed, along
with Ruff, production build, TypeScript and frontend source lint. Targeted
mypy passed both application files and recovery test. The conversation suite
had identical 74 diagnostics against its starting Git version and current file.
Protected local logs and browser evidence remain under D-drive access controls.
All disposable data directories were removed after checking system identifiers,
catalog names, endpoints and clean shutdown. All service ports closed.

Connected engineering supports proceeding to a separately authorized Phase 7.3.
Retrieval qualification has not started. Independent practitioner, native Nepali
and reader assessments remain open. The existing authorization ends 19 December
2026 at 23:59 Nepal time. Historical studies and closed ledgers remain untouched.

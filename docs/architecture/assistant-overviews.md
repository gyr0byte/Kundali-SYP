# Phase 6 · Bounded chart readings

The existing GroundedChat parts-v1 route accepts a closed [topic](../../backend/app/ai/overview_scope.py).
It screens the complete request, checks the owner and current snapshot, and
builds a [reading plan](../../backend/app/ai/overview.py) from nine distinct placements
and one Lagna. Sign indices and whole-sign houses must agree with the stored geometry.
Approximate birth time stays conditional. Unknown time cannot supply this overview.

| Request | Calculated section | Independent explanation targets |
| --- | --- | --- |
| Birth chart | Ascendant, nine placements, classical dignities, Moon star and Pada, active MD and AD | Moon sign and birth star |
| Planetary placements | Ascendant, signs, houses and available dignities | Moon sign and star |
| Career | House 10, occupants, ruler, Saturn, Sun and current MD and AD | Ruler's occupied house, then another selected body's house |
| Education and relationships | Houses 4 and 7 respectively, occupants and sign ruler | Ruler's occupied house and a distinct occupant if present |
| Vimshottari | Nested MD, AD and PD, UTC intervals with exclusive ends, nominal years, remaining days, opening balance and fixed year | Active MD mechanics when applicable |
| Dignity | Seven classical bodies with verified degree data | Up to two exalted, debilitated, Moolatrikona or own-sign classifications |
| D9 or D10 | One sign projection, with ambiguous positions marked uncertain | None |
| Current transit | One sidereal position set at the server instant | None |

The house choices for education and relationships are exploration defaults.
Career follows [plan §9.3](../Kundali_Project_Plan.md). The existing classical
sign table excludes node rulership. Occupancy and rulership are separate.
No combined profession, academic, marriage or timing outcome follows.
Sharing a whole-sign house shows co-location only. No angular separation,
aspect, conjunction or natal Yoga is certified here. The Yoga module is a stub.
Calendar Yoga is unrelated. Formation rules, sources, exceptions, cancellation
checks and a separate interpretation would all be needed.

## Release and replay

The calculated section uses one bounded snapshot projection, up to 16 lines,
and at most one division or transit batch. Timed readings reuse verified Dasha
evidence. No new tool registry or model is involved. Up to two explanation
targets enter the existing [nine-tool graph](assistant-chart-tools.md) in one
round. The ordinary three-call ceiling, candidate bounds and 12 KiB response
limit remain. The response planner checks typed applicability and the release
transaction rechecks the account, chart revision, ciphertext stamp and cited
matches. Missing passages permit partial answers. Contradictions fail closed.
The summary is calculated context. Only the independent supported claims have
reviewable fact IDs and passage citations.

[Phase 5 context](assistant-context.md) carries the current topic and up to
two released claim references. Numbered references address interpretation
parts. A broad overview does not resolve a lone ambiguous planet pronoun.
A new turn recalculates at the new instant. Encrypted history stores the topic,
original instant and summary digest alongside the existing claim records.
Replay recomputes and checks the digest and original approval identities.
Changes in rendering or calculation can therefore withhold earlier answers.

## Coverage and gaps

The [publication record](academic-assistant-acceptance.md#phase-2-publication-and-connected-acceptance--12-december-2026)
reports 36 earlier pairs plus 62 placements, 33 dignity descriptions, 24 birth
Moon motifs and eight MD lessons. No live recount or knowledge changes.
The [packet](phase2/README.md) distinguishes supported textual motifs from
unknown strength, combustion and conflicting weighting conventions.

Prioritize review of missing placement combinations around houses 4, 7 and 10,
including Venus in 7 and Mercury in 10, subject to source suitability.
Ruler location needs its own educational scope before interpreting it.
Keep divisional and transit readings factual until scoped sources exist.
An active Ketu period alone cannot select the opening-Ketu lesson.
The calculated schedule already gives the nominal seven years and actual
balance separately. No new passage was necessary. Any later active-only
lesson needs a distinct key, pinned edition and locator, bilingual text,
rights, typed conditions, hashes and the normal editorial and display approvals.

## Offline evaluation · 13 December 2026

[Developer cases](../../backend/tests/unit/test_overview.py) use synthetic
charts and mocked approval reads. The dimensions overlap.

393 focused backend tests passed, including 26 overview cases. Ruff and
targeted mypy passed. The frontend passed 20 tests with two optional report
fixtures skipped, 11 Chromium tests, focused ESLint, TypeScript and a
production build.

| Dimension | Observed |
| --- | --- |
| Scope and facts | 10/10 category examples matched a selected fact or body, including both divisions. All three period intervals and remaining durations matched the engine. |
| Coverage | The bilingual birth fixture returned two distinct explanations per language. D9, D10 and transit returned zero natal explanations. |
| Applicability | Approximate time retained conditional Ketu evidence. The Phase 2 matrix checks 254 language routes and excludes the opening lesson for later Ketu. |
| Citation integrity | Both Moon sign IDs matched the fixture. Both numbered follow-ups retained the second citation. Saved withdrawal prevented reuse. |
| Partial answers | With all fixture approvals removed, the birth summary remained and neither interpretation was released. |
| Abstention | 9/9 unsupported prompts yielded no reading. Changed chart, digest, revision and inconsistent house controls withheld the summary. |

In the synthetic chart, “What about my tenth house?” shows Capricorn with Saturn
and Ketu. “Where is its ruler?” locates Saturn in house 10.
“त्यो ग्रह उच्च छ?” returns शनि · मकर · भाव 10 · स्वराशि.
The browser checks used intercepted responses, including desktop English
at 1440 px and mobile Nepali at 390 px. These checks measure neither
independent usefulness nor live model accuracy.

## Phase 7 handover

- Core grounded chat remains partial. Test actual model selection, live compatibility
  with the corrected structured contract, semantic grounding of free-form responses,
  bilingual reliability, abstention and independent practitioner and reader assessment.
  Historical review authorization expires **19 December 2026 at 23:59 Nepal time**.
  No extension or new inference authority is implied.
- Exercise saved and temporary turns in connected browsers with PostgreSQL
  authentication, ownership changes, locking, concurrent edits and withdrawal,
  expiry, deletion, export and recovery. Verify original approval IDs and rights
  before and after authorized changes. Recheck the review handoff and promotion
  workflow independently of ordinary chat.
- Measure retrieval recall and precision on held-out questions before deciding
  whether vectors help. Measure latency, memory and contention, including
  historical transit and Dasha reconstruction under locks.
- Check mixed-version clients and encrypted history. Older readers cannot decode
  newer calculation or overview records. Deploy compatible readers before writers.
  Retain a compatible reader for rollback and test recovery of both variants.
  No database migration, deployment or Phase 7 execution occurred here.

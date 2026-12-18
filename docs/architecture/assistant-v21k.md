# V2.1K · Knowledge coverage and answer usefulness

18 December 2026 · [Prototype instructions](assistant-v21u1.md) · baseline `4d9c6b7`

## What was available

| Live inventory | Releases | Eligible revisions | English / Nepali | Distinct bilingual rules |
| --- | ---: | ---: | ---: | ---: |
| Editorial, read only | 20 | 326 | 163 / 163 | 163 |
| Prototype before | 6 | 6 | 3 / 3 | 3 |
| Prototype after restart | 26 | 332 | 166 / 166 | 163 |

The original six [demo excerpts](unified-acceptance.md) cover Mercury symbolism,
Moon in Aries and Moon in Ashwini. All 326 original citation IDs were absent.
Subtracting the six equivalent translations leaves 320 missing passages.
These comprise all rows in the table below except Moon in Aries, plus eight
general planets, all signs and houses, all nine major periods, 24 other
Moon stars and Ashwini Pada 1. The six demo IDs remain valid for old turns.
Count those aliases only once when measuring breadth.

| Planet | Houses with an exact placement rule | Signs with a plain placement rule | Separate dignity rules |
| --- | --- | --- | ---: |
| Sun | 3, 10, 11 | Gemini, Leo, Taurus, Virgo | 4 |
| Moon | 2, 4, 5, 10, 11 | Aquarius, Aries, Cancer, Capricorn, Gemini, Libra, Pisces, Sagittarius, Taurus, Virgo | 4 |
| Mars | 3, 10, 11 | Aries, Cancer, Gemini, Leo | 5 |
| Mercury | 1, 2, 4, 5, 7, 8 | Gemini, Pisces, Sagittarius, Virgo | 5 |
| Jupiter | 1, 2, 4, 5, 7, 9, 10, 11 | Cancer, Gemini, Sagittarius, Taurus | 5 |
| Venus | 1, 5 | Gemini, Pisces, Taurus, Virgo | 5 |
| Saturn | 3, 10, 11 | Capricorn, Libra | 5 |
| Rahu and Ketu | — | — | 0 |

Each language has 9 general planet, 12 general sign and 12 general house
lessons. These carry no personal claim. The 30 house and 32 sign placements
require matching natal facts. The 33 dignity rules require the exact computed
classification (12 own sign and seven each for exaltation, debilitation and
moolatrikona). The 25 Moon Nakshatras omit Ardra and Ashlesha. Only the
Moon in Ashwini has a Pada lesson, restricted to Pada 1. The nine Vimshottari
rules require the active Mahadasha lord and method. The Ketu passage also
requires the opening period. Subperiod dates do not authorize interpretations.

## Release checks

Compared the live editorial sources, rights, publication records, approval
identities, purposes, rules, locators and UTF-8 hashes against the protected
publication inventory in a read-only repeatable-read transaction over verified
loopback TLS. The editorial cluster was shut down after inspection. The
[historical study](expanded-corpus-retrieval.md) supplied comparison counts.
Authority came from the release-specific operator grants and the Phase 2
confirmation for controlled Nepal academic reproduction, exact display and
explanation. Practitioner acceptance was operator-reported and bilingual
equivalence operator-confirmed. No fresh assessment or new drafts.

Verified archived artifacts and all 20 release manifest hashes, including
original attribution and translation metadata. The Prototype Admin API
validated safety and conflicts before import. Applied the recorded clearance,
editorial decisions, exact display approvals with typed explanation purpose
and publication reviews on the isolated instance. Local approval IDs are
distinct and reference the original approval IDs. After restart, read back
all 332 chunks through Admin and verified eligibility, reviewed purpose,
approval identity and passage digest. All 326 original citations retain
their source version, revision, rule and locator. Private records stayed on D:.
The Git changes alone do not provision another database.

## Browser comparison

Chromium, Synthetic Ashwini, exact time, same eight English prompts before and
after. A complete answer covers the requested educational targets. A partial
answer includes chart facts with a missing explanation.

| Question | Before | After |
| --- | --- | --- |
| How is my career path? | Virgo tenth house, Ketu, Mercury in house 1 | Iyer includes occupation and knowledge among tenth-house topics. Mercury in the first is associated with learning. Neither selects a career. |
| Tell me about my education. | Fourth house and ruler only | Fourth-house themes include education. Jupiter in the fifth has a separate traditional association with intelligence, without measuring ability. |
| What does my Kundali say about relationships? | Seventh house and ruler only | The seventh faces the first in whole-sign counting. A separate passage explains Mercury in the first. The teaching analogy gives no compatibility assessment. |
| What does my Moon sign mean? | Aries portrait | Same passage, explanation first |
| Explain my Moon nakshatra | Ashwini motif | Same passage and lunar strength qualification |
| My Dasha overview | Dates only | Opening Ketu balance and nominal duration alongside the calculated intervals |
| What is my lucky colour? | Generic unsupported request | Explicit lack of an approved association and a verified personal method |
| Give me a general birth chart overview. | Two Moon passages after facts | Both passages before facts, with numbered sources |

Recognition rose from 7/8 to 8/8 including the explicit colour limitation.
Applicable passages appeared on 3 then 7 turns. Complete / partial / unavailable
counts were 3 / 4 / 1 then 7 / 0 / 1. Missing-evidence notices went from four
to one. Citation ID and exact passage hash matched on 4/4 then 11/11 occurrences.
No unsupported predictions or guarantees observed in either sample. These
developer checks do not establish independent usefulness or general accuracy.

The final regression repeated the eight prompts plus general Virgo and
Venus in house 12 with English and Nepali replies. Each language returned
eight complete answers, one partial (Venus placement only) and one unavailable
(colour). All 24 citation IDs and digests matched the editorial inventory.
The seventh-house lesson retains the word “draft” in its approved text.
It teaches geometry and offers limited relationship guidance.

Saved career replay passed in both languages. The first Nepali save hit the
eight-conversation cap after the English test filled the last slot. Removed
only that test's conversation and reran successfully. The harness now removes
its own replay fixture. Reduced motion, progressive reveal and scrolling
passed. The 313 focused Python tests included approximate-time cases. All
12 frontend contract tests, Ruff, mypy, TypeScript, ESLint and Next build passed.

The original topic route searched the ruler and another placement, omitting
the general house lesson. Both the absent corpus and that selection mattered.
No ranking failure was needed to explain these misses. The prototype now
binds the first general lesson to the exact house of the requested topic and
uses the second slot for its ruler's placement. Strength, combustion and
combined outcomes remain unverified. Approximate charts retain their warning.

The Chitra clothing reference does not specify an auspicious colour. The
reviewed rules have no colour target or personal selection method. A future
association lesson would need a source, typed applicability and bilingual
review. No pending review is needed for the current limitation.

The latest-reply control overlapped the transcript at 1440, 1280, 820, 768,
390 and 320 pixels. It now occupies its own row. The composer stayed clear.
The [browser harness](../../frontend/e2e/assistant-prototype.mjs) accepts
`--coverage en ne` and `--dialogue en ne` with the synthetic password on
standard input. Keep runs a minute apart. Local evidence is in
`D:\DevCache\Kundali\v21k`. No hosted or local generation, public release
or production activation.

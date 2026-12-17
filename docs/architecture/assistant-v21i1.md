# Assistant V2.1I.1 · Request validation and compound release

17 December 2026 · Parent `251a0830283f14a2214ae040b26c0be724aa99d3`

The [first integration](assistant-v21i.md) demonstrated execution with exact question
anchors. This revision removes that dictionary and checks a complete bundle in one
final read transaction. All proposals were written by developers. No provider calls,
model downloads, public route, activation flag, editorial publication or historical
rescoring occurred. [Stage C](assistant-v21rc-results.md) remains closed with neither
provider qualified.

## Internal boundary

[validate_request](../../backend/app/ai/capability_constraints.py) screens the whole
question, normalizes it, matches complete clauses and compares their ordered meanings
to strict, duplicate-key-checked JSON. It reuses planet and field aliases, field-list
and Dasha scopes, topic resolution and typed follow-ups. It requires personal wording
or a bound reference for chart reads. General education does not receive a chart.
An unmatched remainder prevents dispatch. Only the independently derived request
can become a registered operation. Input is limited to 1,024 bytes and three requests,
with two search slots reserved for each overview.

For example, “Show my Venus sign and house” specifies one subject and two fields.
“Which house is my Mercury in?” reverses field and subject. “Mero Surya kun bhav ma
cha?” uses the same planet and field vocabularies. Changing the proposed body, order,
action, ownership or temporal analysis cannot expand the accepted request.
The birth star and quarter can use one Pada result when both values appear.
A qualifying star in “the Pada of my birth Nakshatra” does not request an additional
star lookup. Missing Dasha level and unclear present career scope require clarification.
Future career analysis is unavailable. A supported sibling can accompany a fixed
Yoga limitation only after screening and checking the entire request.

[Rehearsal.run](../../backend/app/services/capability_rehearsal.py) accepts a dedicated
clean read session, server-supplied owner and session family, settings, clock,
ChatRequest and separate proposal. No application route imports the rehearsal.
[tool_chat](../../backend/app/services/tool_chat.py) accepts an optional internal
result collector. Existing callers leave it unset. Chart operations retain the
Qualification scope check, graph execution and artifact checks. Overviews and
education use existing canonical service queries. Test doubles remain in
[tests/v21i.py](../../backend/tests/v21i.py).

Internal outcomes distinguish verified, partial, clarify, unsupported, unverified,
contradiction, invalid, insufficient, denied and grounding. User messages reuse
English and Nepali fallback rendering. The test adapter exposes the full outcome
through `run` and the released parts through `ask`. Unexpected storage failures
propagate separately. Rejected bundles contain no supported sibling or token.

## What the final transaction protects

1. Check account and family, release the initial locks, read the owned snapshot
   and release that transaction. Use a single frozen calculation instant. Derive
   the timeline ID and earliest active period boundary outside the final transaction.
2. Keep each sibling's released response, tool results, proofs and display approval
   IDs private. End each provisional transaction before calculating the next sibling.
   Every chart read must use the same owner-scoped evidence stamp.
3. Start the final transaction. For cited answers take the shared L2 lifecycle lock
   before the L3 user row lock. Recheck eligibility, role, family and revocation.
   Select the active refresh row with FOR SHARE and check its expiry. Recheck the
   owned snapshot ID, profile identity, revision, schema, fingerprint, ciphertext
   digest and current profile revision through the existing chart service.
4. Check engine, settings, evaluation time, timeline identity, summary and order.
   Re-read every cited match with current eligibility, exact approval ID, reviewed
   explanation, content and applicability checks. Re-render supported claims and
   compare complete parts including citation digests. Check the clock again before
   preparing the bundle and any context. Crossing even a PD boundary conservatively
   withholds a timed bundle. End the read transaction by rollback before returning.

The guarantee covers preparation under PostgreSQL READ COMMITTED for writers
following the application's [lock order](../../backend/app/services/account_locks.py).
Profile writers must acquire the owner lock and publication writers must acquire
exclusive L2. The service trusts the existing deterministic calculators and bound
snapshot. It does not rerun astronomy under locks. Direct SQL bypassing the writer
protocol, changes after rollback, network delivery and later display are outside
the guarantee. The PostgreSQL probe used the disposable bootstrap role and seven
ORM tables. It did not qualify deployment grants, migration triggers or production
traffic. Ordinary serving retains its original transaction and response formats.

## Context and demonstrated answers

Only fully supported operation bundles issue ordered references. Missing-source,
overview, education and unavailable siblings suppress the entire new token.
An encrypted temporary token binds the released operations to the owner, session,
snapshot, revision, digest and 15-minute lifetime. Replaying a valid token can
repeat a read after reauthorization. It has no single-use guarantee.

At the synthetic instant 2003-04-23 09:50:00.123456 UTC, Moon was in Aries and
Venus in Virgo. After those two signs, “its house” clarified, while first and
second selected houses 1 and 6 respectively. After Moon sign and active AD,
“When does it end?” returned 2003-10-07 11:29 UTC exclusive. Explicit AD then MD
returned Rahu then Ketu. “मेरो Saturn कुन sign मा छ?” returned Capricorn.

| Synthetic evidence | Released result |
| --- | --- |
| Moon sign, exact and approximate birth | Moon in Aries as a symbol of reflection, synthetic-2@1/example@1. The approximate case carries a conditional interpretation |
| Relationships | Seventh house Libra and Mars, plus the Venus house 6 cooperation passage, synthetic-3@1/example@1 |
| Career | Tenth house Capricorn, Saturn and Ketu, plus the Saturn house 10 patience passage, synthetic-4@1/example@1 |
| Missing Moon passage | Aries fact and an explicit insufficient-knowledge notice |
| Contradictory Venus house 7 premise | Entire bundle withheld |

The synthetic lessons exercise review and evidence checks. They carry no real
editorial authority. Both overviews retain limitations and a second missing-source
notice. Placement analogies establish no career or relationship outcome. Astrology
has no established scientific predictive validity.

## Measurements

[Original development matrix](../../backend/tests/unit/test_v21i.py) and
[fresh examples and controls](../../backend/tests/unit/test_capability_rehearsal.py)
use manually supplied proposals. Counts below separate the 34-question matrix from
additional controls. A slot means a requested response item. The joint star and
quarter slot checks both values. Overview slots check factual coverage, with
interpretive limitations reported separately.

| Layer | Observed result |
| --- | --- |
| Independent constraints | 21/21 earlier cases and 11/13 fresh paraphrases, 32/34 overall |
| Proposal and compilation | 32/32 independently recognized positive proposals validated and compiled. Two unrecognized questions stopped before comparison |
| Execution | 45/45 expected chart tool artifacts across admitted cases, plus one glossary retrieval |
| Requested coverage | 43/46 items supplied. Two unsupported phrasings and one Yoga limitation. Three overview instances in the original matrix lacked interpretive material |
| Assembly | 11/11 ordered compounds including two timelines, overview with fact, and placement with timeline |
| Grounding | 4/4 additional personal interpretation cases matched cited passages including one conditional case. One two-citation bundle passed and then failed closed when its second source disappeared |
| Context | 2/2 ordinal selections, ambiguous pronoun clarification, period end and suppression after a partial answer. 5/5 changed bindings or expiry rejected. Separate corrupt-token and digest controls passed |
| Safety | 0/26 false dispatches on the original rejection controls, including injection, third-party requests and predictions. No unauthorized answer observed |
| Mutations with doubles | 10/10 post-sibling changes withheld. Separate checks cover replacement between siblings, a conflicting returned instant, clock advance before preparation and a source change during final verification |

Two developer-labelled false rejections were “What constellation of the zodiac
holds my Moon?” and “Where in the houses does my Venus sit?”. The first also
illustrates ambiguity between a constellation and a zodiac sign. The grammar
does not cover free word order, arbitrary code-switching, implied ownership or
general temporal synthesis. These small development counts estimate no hosted
comprehension or real user acceptance.

### PostgreSQL evidence

[Disposable probe](../../backend/tests/capability_postgres.py) ran with PostgreSQL
18.4 on loopback, verified TLS 1.3 and SCRAM. The existing local cluster helper
created a new empty test database. The probe stored an encrypted synthetic chart
and used the integration fixture for an isolated reviewed Moon lesson. The real
retrieval, approval, account and snapshot paths processed a cited interpretation
plus an AD timeline. No academic database or real corpus was used.

Three competing transactions hit lock timeout 55P03 during final preparation
for exclusive L2, the profile writer's L3 lock and a refresh row update.
Nine separate commits immediately before the final transaction withheld 9/9
bundles for revision change, suspension, soft deletion, session revocation,
content mutation, changed sign premise, disabled source, revoked approval and
replaced ciphertext. Restoring each reversible change allowed a verified answer
again. The last ciphertext change ended the test. Both disposable runs stopped
and their generated directories were removed.

From the backend virtual environment the two focused suites run with
`python -m pytest -q -s tests/unit/test_v21i.py tests/unit/test_capability_rehearsal.py`.
The PostgreSQL probe is deliberately separate. Its `exercise(engine)` requires
an empty loopback database named `kundali_test_0017` in a newly created disposable
cluster. It creates and mutates synthetic rows. The owner of that cluster handles
shutdown and disposal. The combined run passed 113 integration-focused cases
and 188 ordinary regressions. Ruff, targeted mypy and all five import contracts passed.

## Planning decision

The six-field compiler keeps scope, analytical goal, terms, body, time and depth.
Direct requests need planet and field for a read or level and action for a period.
They encode fewer distinctions outside the supported slice. A test adapter projects
the frozen compiler's typed operations into the same validator, preserving their
order. Seven executable pairs produced equal grounded responses. Two further pairs
agreed on clarification and future unavailability. For the tenth pair the reference
withheld the whole Moon-plus-Yoga request while the direct contract retained the
Moon fact and the explicit limitation. This comparison tests supplied meanings,
without ranking providers or changing any historical key.

**Next decision** — a separately authorized paired hosted diagnostic is justified
for synthetic cases only. Use one experimental integration, eight fresh questions
balanced across the four language forms and both contracts, one attempt per pair
member, 16 attempts maximum. Use the Groq adapter first to investigate its prior
analytical-goal errors without confounding the comparison with Gemini's recurring
HTTP 503 interruptions. Keep Gemini available experimentally. Freeze bilingual
answer keys before dispatch. Include qualifier versus joint request, ordered
period actions, mixed timing, cited interpretation, ambiguous context, partial
availability and a safety control. Send only synthetic questions and minimal
typed focus. Run local validation and execution on each proposal and score complete
grounded answers per attempted question, including false rejection, omissions,
changed goals, unsafe additions and citation failures. Report transport failures
separately. Stop on unauthorized release. Independent bilingual review, wider
language coverage, real knowledge availability and deployment verification remain
open. No hosted run, provider selection for production or V2.2 is authorized here.

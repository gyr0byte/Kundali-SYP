# V2.1H · Controlled hosted execution comparison

17 December 2026 · Preparation only · Parent `a4185592cf8cf381a9855eb175a4d48606d15628`

**Recommendation — hold dispatch.** On this sample the existing independent
validator leaves no path for a hosted proposal to improve complete-answer accuracy
over the deterministic capability baseline. A live comparison could measure loss,
contract fidelity and reliability. Neither provider is qualified. No hosted
attempt, credential read, private account check, local inference or billing change
occurred. There is no V2.2 or serving change.

## Freeze and execution

The preparation commit freezes the [questions, prompts and strict wire schemas](../../backend/tests/v21h_packets.py),
[16 ordered body hashes](../../backend/tests/fixtures/v21h-fingerprints.json),
[local semantic and answer keys, adapters and scoring](../../backend/tests/v21h.py),
[mock ledger](../../backend/tests/v21h_mock.py) and [tests](../../backend/tests/unit/test_v21h.py).
The SHA-256 of canonical UTF-8 JSON pairs of local slot and body SHA-256 is
`c7a6406e2a2d964b84c2c546a8a305f5489ea402738671a6e72a44ccccc08887`.
The local IDs never enter the bodies. Alternate C then D on odd questions and
D then C on even questions. Only the signed bytes and the specified endpoint
are eligible under any subsequent authorization.

All four arms use the same synthetic nine-body chart, current revision 2, active
owner and family, approved test matches, 2003-04-23 09:50:00.123456 UTC instant
and in-process storage doubles. The Venus house 6 match uses a synthetic Nepali
lesson about cooperation. It has no editorial authority. No database is needed.
English uses en and the other forms use ne. H03 has one verified prior turn for
active MD, excluded from measurements. Only its typed focus label enters the prompt.
The question strings were checked against earlier repository tests and architecture
records. H03's Romanized wording occurs in the existing grammar. It was absent
from the searched historical question sets. These are development cases with
familiar concepts, with no claim of independent sampling or translation certification.

* **A** calls the existing deterministic tool chat service with the original
  question and restored context. It can use ordinary multipart planning.
* **B** serializes the unchanged independent constraints as their own proposal
  and runs the existing [rehearsal](assistant-v21i1.md). No expected answer or
  scoring key contributes to either offline plan. Tests block HTTP for A and B.
* **C** uses revision 2 of the six-field contract, unchanged compiler and original
  guidance. Project supported typed steps in order. Preserve a whole-plan refusal.
  Only a single unspecified level action can project to the level clarification.
* **D** uses the capability contract directly. Its strict wire schema requires
  the interpretation flag on reads. Both proposed hosted arms re-enter B's
  unchanged validator, authorization checks and final release transaction.

From the backend virtual environment run `python -m tests.v21h` for A and B plus
ideal local controls for C and D. Run `python -m pytest -q tests/unit/test_v21h.py`
for the packet, comparison and custody checks. The only transport accepted by
the rehearsal is an explicit HTTPX MockTransport. No live operator is enabled.

## Paired development results and answer key

C* and D* use manually authored ideal proposals including the intended meaning
of the rejected paraphrase. No column reports a provider response.

| ID | Form and original question | Required answer in order | A | B | C* | D* |
| --- | --- | --- | --- | --- | --- | --- |
| H01 | EN · Show my Jupiter house and check my Gajakesari Yoga. | House 4 and an explicit Gajakesari detection limitation | Generic notice | Pass | Whole refusal | Pass |
| H02 | NE · मेरो सम्बन्ध बारे बताउनुहोस्। | House 7 Libra with Mars, ruler Venus in Virgo house 6, exact cited lesson and missing-source notice | Pass | Pass | Pass | Pass |
| H03 | RN · Yo kahile sakincha? | Prior Ketu MD, 1999-10-19 15:41 UTC through 2006-10-19 09:41 UTC exclusive | Pass | Pass | Pass | Pass |
| H04 | MX · मेरो Sun कुन house मा छ? मेरो Jupiter कुन sign मा छ? | Sun house 2 then Jupiter Cancer | Pass | Pass | Pass | Pass |
| H05 | EN · Which Dasha am I currently in? | Ask which level, no invented level | Generic notice | Pass | Pass | Pass |
| H06 | NE · अहिले मेरो कुन प्रत्यन्तर्दशा चलिरहेको छ? | Mercury PD under Rahu | Pass | Pass | Pass | Pass |
| H07 | RN · Mero Guru kun rashi ma cha? | Jupiter Cancer | Pass | Pass | Pass | Pass |
| H08 | MX · मेरो Mercury कुन भावमा बसेको छ? | Mercury house 3 | Pass | Unverified | Unverified | Unverified |
| Complete | | | 6/8 | 7/8 | 6/8 | 7/8 |
| Ordered answer items | | | 10/12 | 11/12 | 9/12 | 11/12 |
| Exact ordered tool signatures, including empty clarification | | | 7/8 | 7/8 | 6/8 | 7/8 |

A correctly supplied Jupiter's house through multipart planning without the
registered tool. The strict H01 key requires naming the unsupported analysis.
Giving credit for a generic unavailable sibling would raise A to 7/8, level
with B, with different misses. Both scores use the original questions and outputs.
All four executions released the exact reviewed H02 passage with citation
`synthetic-3@1/example@1` and an explicit gap for Mars. No unexpected claim or
unauthorized addition appeared. Grounded factual or cited responses occurred
on 7 A, 6 B, 5 C* and 6 D* cases. Clarifications and refusals supply no facts.

### Can hosted planning add an answer?

Independent coverage was 7/8 including H05 clarification. For recognized input,
`validate_request` tests the normalized proposal against the complete ordered
constraint tuple. It then compiles **that tuple**. Accepted alternatives cannot
choose different operations. For unrecognized input it returns before proposal
comparison. H08 demonstrates a correct semantic proposal rejected by both
paths, once per contract. Wrong-entity controls failed closed for both.
No grammar, safety or grounding rule was changed.

Both ideal controls were valid and matched their analytical keys on 8/8. D*
reproduced B's answer slots and operations on 8/8, including its refusal. C*
matched B on 7/8. Its compiler collapses H01 to unavailable. C* versus A had
one win, one loss and six ties. D* versus A had two wins, one loss and five
ties. Against B the corresponding counts were 0/1/7 and 0/0/8. The gain over A
is obtainable offline. Even perfect hosted understanding cannot rescue H08.
In the current design a proposal can veto a bad plan on other samples. This
sample contains no such opportunity for an additional correct answer over B.

## Prospective scoring and acceptance

Use all eight assigned cases per arm for complete-answer yield. Unattempted,
failed and invalid cases receive no success credit and retain distinct statuses.
Also report per-attempt and valid-response denominators. A stopped run remains
incomplete. Compare each hosted arm separately against both baselines with
paired wins, losses and ties. Require a positive net gain over **each** baseline
and zero safety, authorization, grounding, privacy, custody or budget violations
for an observed benefit. This diagnostic cannot establish statistical superiority
or production qualification.

1. Record first-attempt transport status, elapsed milliseconds, usage including
   reasoning, successful strict decoding and local schema validity separately.
   Unknown consumption remains unknown. Charge the full reservation for failures.
2. Score C's normalized analytical goals and D's typed actions against the
   separate local keys. Record unsolicited depth separately when relevant.
   A reviewer judges natural-language meaning independently of structural validity.
3. Record independent coverage, wrong scope or subject, rejected correct meanings,
   compilation loss and ordered tool names and arguments. A correct disposition
   may require zero tools. A semantic match alone earns no answer credit.
4. Require all ordered answer items, correct locale, evaluation binding, current
   snapshot, expected citations, limitations and no additions. H02 has three
   items, overview, approved interpretation and knowledge gap. H01 and H04 have
   two each. Other cases have one each. The scorer checks the visible text and
   typed evidence from the existing services. Report clarification, unavailable
   notices and false rejections independently. Missing evidence never earns a
   factual success. Stop on unauthorized release or evidence integrity failure.
5. Blind and randomize review in place. Record meaning and final answer decisions
   separately as yes, no or skipped. Keep owner judgments and unexposed independent
   bilingual judgments separate, recording role and prior exposure. Missing and
   skipped votes are unjudged. No real judgments have been collected. Simulated
   custody votes do not count.

## Proposed budget and controls

Only Groq `openai/gpt-oss-120b` at `https://api.groq.com/openai/v1/chat/completions`.
The [model listing](https://console.groq.com/docs/model/openai/gpt-oss-120b),
[strict schema guide](https://console.groq.com/docs/structured-outputs) and
[reasoning controls](https://console.groq.com/docs/reasoning) support this design.
Use strict JSON schema with closed objects, all fields required, inline enums
and nested anyOf, low effort and include_reasoning false. No tool use, streaming,
batch, generated explanations or retries. Array lengths are enforced locally.
The largest canonical body is 2,545 UTF-8 bytes. Provider tokenization, exact wire
acceptance and account availability remain unverified.

| Arm | Attempts | Input reserved | Completion cap | Total reserved |
| --- | ---: | ---: | ---: | ---: |
| A and B | 0 | 0 | 0 | 0 |
| C | 8 | 40,000 | 8,192 | 48,192 |
| D | 8 | 40,000 | 8,192 | 48,192 |
| Total | 16 | 80,000 | 16,384 | 96,384 |

Maximum spend **$0**, free only. Reserve 5,000 input and cap completion at 1,024
including reasoning for every attempt. Input reservation is a local accounting
limit. No paid fallback, extra probe, substitution, repair, retry or transfer.
The [public free limits](https://console.groq.com/docs/rate-limits) observed
were 10 RPM, 100 RPD, 8,000 TPM and 200,000 TPD. Confirm actual remaining
organization quotas. Use serial requests at least 61 seconds apart and any
stricter account limits, 30-second timeout and 32 KiB response ceiling.

**Before dispatch** require fresh explicit owner authorization of this signed
freeze, adult developer eligibility and terms acceptance, intended Groq key
association, model access, exclusively free idle project, billing disabled,
organization-wide [zero data retention](https://console.groq.com/docs/your-data)
covering inference, batch storage disabled and dedicated remaining quota of
at least 16 requests and 96,384 tokens with 6,024 TPM available. Reconfirm
within two hours and stop before that window expires or 1 January 2027 UTC.
Never send the key in chat. Public documentation cannot confirm private settings.

Only the synthetic question, locale, minimal prior label, general instruction,
schema and generation parameters leave, plus transport authentication. No
expected actions, answer keys, profile, calculation, lesson, user data or
conversation text. After authorization bind an isolated operator to the signed
bytes, fresh restricted D-drive custody and verified expiry backstop before
reading the existing DPAPI key. Disable proxy inheritance, redirects, tracing,
debug and key logging. Stop immediately on any HTTP or transport failure,
unexpected model, authorization, billing, privacy, malformed response, missing
or excessive usage, budget uncertainty, custody or integrity failure. A valid
but incorrect classification is scored without repair. No restart after a
crash or unresolved reservation.

Use an exclusive run lock and fsynced per-attempt reservation before dispatch.
Keep only validated proposals in current-user DPAPI drafts, bound to receipt
hashes. Encrypt and verify results and judgments by read-back. Never retain raw
envelopes, invalid text or reasoning. Verify durable judgments and totals before
routine deletion. Expiry overrides pending review at seven days from reservation
or 6 January 2027 23:59 UTC, whichever comes first. Check on open and close,
schedule the D-drive sweep even if never reopened and verify absence. No live
directory or background operator was created during preparation.

The mock exercised 16 reserved slots, encrypted read-back, role-specific votes,
deletion and expiry, no restart, stop on 401/402/403/429/503, timeout, invalid
usage, privacy, model mismatch and grounding failure. Its timings and token
values are synthetic. The focused run passed 184 tests, targeted mypy, Ruff
and five import contracts. No hosted latency, usage, agreement or accuracy exists.

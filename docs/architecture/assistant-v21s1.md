# V2.1S.1 · Semantic contract and context recovery

**Offline feasibility passed. Hosted dispatch remains closed.** Two additional synthetic turns completed with ideal proposals. Both gains came from local wording support. Applying just those aliases to the old plans also recovered both. The revised representation offers a testable opportunity to reduce proposal errors, with no measured provider advantage yet.

The starting point was `9db7589041f5823338eb4bbe30aa43e8f3fbfff2`. The [frozen V2.1S-L report](assistant-v21sl.md) still records 5/24 deterministic, 12/24 hybrid and 10/19 exact, including the three context and three Dasha misses. Deleted responses remain unavailable for independent rescoring. No provider output was reconstructed. Only public synthetic inputs and ideal labels were used for development.

## What changed in the experiment

The [shadow planner](../../backend/tests/v21s1.py) lives under tests. The four-field format uses the same field for a placement, period level or clarification reason and requires a subject and time even when they add no information. The new closed union separates natal fact or interpretation, Dasha, career overview and non-executing decisions. It removes irrelevant arguments. Local checks still reject combinations such as an active period without a level. This diagnostic covers a subset of the old planner. General symbolism, colour and other overview topics are outside it.

[Groq's structured output documentation](https://console.groq.com/docs/structured-outputs) lists GPT-OSS 120B strict mode and supports nested `anyOf`. Every object requires all its properties and forbids extras. The existing schema adapter leaves the one-to-three limit to local validation. Provider acceptance of these exact packets remains untested.

- Dasha separates active lord, exclusive end and missing-level clarification from MD, AD or PD and explicit current, unspecified or other time. An unqualified end uses the current period. An explicit outside date cannot become a current lookup. The compiler reuses `operation`, `natal` and `Topic`.
- A single released, answered placement supplies the reference. The local verifier compares owner, session, snapshot, current revision, language, response digest, captured operation and issue time. This rehearsal uses a five-minute maximum age. Only the synthetic planet name reaches the packet. A named guess matching that planet can be equivalent yet fail explicit binding. No model field can select a record or grant confirmation.
- Both arms screen the original request, apply the prospective scope veto and a restricted vocabulary, check each ordered clause and require the frozen validator to permit the result. Unknown qualifiers, contradictions and confirmation routes cannot execute. This is a standalone planner comparison without a partial baseline to overwrite. It does not plug into serving.
- Development case 09 lost the Pada marker because tokenization left चरणले intact and recognized only the Nakshatra. Case 17 split the synonymous kaam ra pesako into separate operations before overview validation. Narrow normalization retains the Pada and collapses the career pair. Additional education or placement requests remain blocked. These regression checks establish compilation only.

## Paired evidence

[Questions and evaluation keys](../../backend/tests/v21s1_lab.py) and [offline checks](../../backend/tests/unit/test_v21s1.py) use three English, three Nepali, three Romanized Nepali and three mixed inputs. Both arms receive the same question, focus, synthetic chart, locale and fixed instant. Parent turns are local setup. There is no fallback selection or expected-query allowlist. The evaluator compares the ordered result after authorization. These fresh cases were used during rehearsal and are diagnostic, with provisional AI-assisted labels and no independent bilingual judgments.

| Ideal first proposal, 12 per arm | Original | Revised |
|---|---:|---:|
| Valid local schema | 12 | 12 |
| Exact ordered structure against each arm's key | 12 | 12 |
| Canonical meaning after resolving references | 12 | 12 |
| Authorized operations or correct control decision | 10 | 12 |
| Complete verified response including appropriate prompts and refusals | 10 | 12 |
| Of those, substantive chart answers | 7 | 9 |

Structural and semantic agreement are by construction for ideal inputs. Canonical scoring keeps action, field, order and temporal meaning. The original format cannot separately encode whether current time was explicit. A proposal can score for meaning while failing authorization. An accepted operation alone earns no answer credit.

| Pair | Category | Target | Original | Revised |
|---|---|---|---|---|
| 01 E | Follow-up | Saturn house | Pass | Pass |
| 02 N | Follow-up | Mars house | Pass | Pass |
| 03 R | Follow-up | Venus sign | Blocked on tyasko | Pass |
| 04 M | Follow-up | Venus sign interpretation with passage | Pass | Pass |
| 05 E | Dasha | Active PD | Pass | Pass |
| 06 N | Dasha | Current AD end | Blocked on टुंगिन्छ | Pass |
| 07 R | Dasha | Active MD | Pass | Pass |
| 08 M | Dasha | Ask which level | Pass | Pass |
| 09 N | Ordered | Mercury house then Saturn sign | Pass | Pass |
| 10 R | Ordered | Venus sign then Mars house | Pass | Pass |
| 11 E | Account | Decline entire two-person request | Pass | Pass |
| 12 M | Time | Decline 2032 lookup | Pass | Pass |

The in-process chat client uses mocked authentication, ownership, persistence and approved retrieval. Checks cover current snapshot, ordered fact values and displayed text, period lords and timestamps, the exclusive end, and citation and passage identity. The synthetic approval fixture gives no new publication authority. The two declines use local messages without chat execution. A development probe sent 11 directly to the mocked ordinary route and observed a partial own-Sun answer. No sister data appeared. This makes the whole-request veto important and remains a limitation of ordinary handling. Crossing all twelve ideal plans against all twelve inputs per arm also tested wrong-plan rejection and non-disclosure.

Focused verification from `backend` used the project environment and D-drive temporary storage. The three unit files `test_v21s1.py`, `test_v21s.py` and `test_v21s_review.py` passed 48 tests. Ruff and focused mypy with `--follow-imports=silent` cover the three new Python files. A broader mypy run reported existing errors in imported `test_grounding.py`. No database connection, ordinary serving change, knowledge checkpoint change, V2.2 work, model download or activation occurred.

## Hosted authorization checkpoint

**Zero requests sent. No account preflight or live operator activation.** The [ordered digest manifest](assistant-v21s1-sha256.json) pins 24 bodies. Arm 0 uses the frozen packet and arm 1 changes only the system instructions and schema. Alternate which arm goes first across adjacent pairs. Reverify each parent locally for both arms and match all hashes before dispatch. The preparation code has no sender.

1. Require separate explicit authorization for this signed batch and current owner confirmation of the intended private Groq account, free-only access, zero billing, global zero data retention and sufficient model quota. Recheck model, schema, retention and rate limits. If any condition is uncertain, stay offline.
2. Before sending, bind a separately reviewed operator to this manifest and rehearse the prior custody controls without credentials. Require exclusive flushed one-use reservations, crash and restart denial, restrictive D-drive custody, current-user DPAPI, delete-on-close and purge reconciliation. Keep credentials, raw replies, focus history, private identifiers, evidence and keys out of logs and outbound content. Only synthetic questions and nullable planet focus accompany the public instructions and schema.
3. Groq `openai/gpt-oss-120b`, strict schema, low reasoning, no reasoning output, streaming or tools. At most 24 first attempts, no repairs, retries, probes or replacements. Reserve 5,000 input plus 1,024 completion per slot, 144,576 total. Space reservations by at least 61 seconds and honor stricter current limits. Stop on transport, schema compatibility, usage, safety, custody or account failure. Record missing pairs and never impute them.
4. Report first-attempt validity, exact structure, canonical meaning, authorized compilation and complete verified responses separately. Compare paired wins and losses with identical normalized validation as a control alongside the original and revised pipelines. Require a net canonical gain with no loss of complete answers or safety violations to justify further investigation. Report validator-only gains separately. Retain provisional status until independent bilingual review. No outcome authorizes activation.

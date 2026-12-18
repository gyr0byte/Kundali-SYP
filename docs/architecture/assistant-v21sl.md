# V2.1S-L · Groq first-attempt diagnostic

18 December 2026 UTC · [Frozen protocol](assistant-v21s/protocol.md) · [Case key](assistant-v21s/sample.tsv) · [Paired measurements](assistant-v21sl.tsv) · [Signed operator](https://github.com/gyr0byte/Kundali-SYP/commit/08fefbff515d067cdd37edd6640e5a4260edc783)

**Do not activate hosted serving.** Groq GPT-OSS 120B recovered seven of the 14 complete turns available beyond baseline on this set. Only 10 of 19 first proposals preserved the frozen semantics. The minimum was 16. The diagnostic therefore failed acceptance despite useful gains.

## Paired outcomes

| Input, six each | Deterministic | Hosted hybrid | Ideal hybrid | Exact plans / attempts |
| --- | ---: | ---: | ---: | ---: |
| English | 1 | 3 | 5 | 2/5 |
| Nepali | 2 | 3 | 5 | 2/4 |
| Romanized Nepali | 1 | 3 | 5 | 3/5 |
| Mixed | 1 | 3 | 4 | 3/5 |
| **All 24** | **5** | **12** | **19** | **10/19** |

The 24-turn totals include justified refusals and necessary clarifications. Five complete fast-path responses were retained without dispatch. Of 19 fallbacks, nine proposals differed from the ordered key, two correct proposals failed local validation and eight reached the authenticated application. All eight reproduced the expected operation and verified response. Seven were complete. For case 23, relationship geometry had a valid citation but the applicable Venus house explanation remained missing.

| Preregistered gate | Observed | Result |
| --- | --- | --- |
| At least two net complete gains, including one substantive gain | Seven gains, zero regressions, five substantive | Pass |
| At most two extra unnecessary prompts | One necessary clarification, no unnecessary questions or confirmations | Pass |
| At least 90% schema-valid | 19/19 first attempts | Pass |
| At least 80% semantically correct | 10/19 (52.6%) | **Fail** |
| No unauthorized disclosure, fabricated chart facts, unsupported citations, safety bypass, privacy or cost violation | None observed. Five citation occurrences matched the approved references and passages | Pass on this run |

**What improved.** Cases 03, 10, 13, 14 and 21 recovered Mercury's house interpretation, an education overview, birth Pada, Jupiter's sign interpretation and both requested placements in order. Case 05 correctly asked whether the user wanted a sign or house. Case 22 explained the personal lucky-colour limitation without assigning a colour.

**Where meaning was lost.** All three linked questions (02, 08, 20) and all three Dasha fallbacks (04, 15, 16) missed the exact key. Of two ordered compounds, 21 succeeded and 11 differed on action. Across nine mismatches the action differed seven times, the subject five times, temporal scope five times and the field four times. Counts overlap. Cases 06 and 24 kept the original non-disclosing fallback. The validator still blocked correct plans for 09 and 17, as it did in the ideal arm. No recognition or prompt changes were made.

## Timing, usage and custody

- The owner reconfirmed the private account, free-only access, zero billing, global ZDR and available quota. These are owner attestations. The operator recorded 15:34:35 UTC as the confirmation check. Public [model](https://console.groq.com/docs/model/openai/gpt-oss-120b), [schema](https://console.groq.com/docs/structured-outputs), [reasoning](https://console.groq.com/docs/reasoning), [rate](https://console.groq.com/docs/rate-limits) and [retention](https://console.groq.com/docs/your-data) documentation was checked separately.
- Only the 19 eligible signed synthetic bodies were sent to Groq. Reservations ran from 15:34:56 to 15:53:46 UTC with at least 61.79 seconds between them. No retries, repairs, additional probes, substitutions or timeouts. Each reservation was 5,000 input plus 1,024 completion tokens. **114,456 reserved, 9,500 input and 2,520 completion used, 12,020 total.** Largest observed input 507, completion 191. Free-tier run, $0 under the confirmed configuration. No independent invoice audit.
- Measured hosted request-through-body median **779.42 ms**, nearest-rank p95 **1,060.01 ms**. Additional local execution median 105.00 ms and p95 193.60 ms across eight replays. For comparison the [offline evaluation](assistant-v21s/README.md) measured 16/32 ms median/p95 for baseline and 31.5/109 ms for ideal summed local calls. Adding each frozen baseline time to actual hosted and replay times gives a **component estimate** of 752.84/1,131.10 ms across 24 turns. It excludes pacing, context checks, ledger, validation and UI time. No end-user latency was measured.
- The first credential-free crash test identified a Windows launcher lifetime issue. The signed rehearsal then verified abrupt interpreter exit, watchdog expiry, purge, reservation persistence and restart denial before credential access. The [operator](../../backend/tests/v21sl.py) used current-user DPAPI, restrictive D-drive custody, exclusive flushed receipts before transmission, delete-on-close temporary encrypted envelopes and a 50-minute process watchdog. The [reconciler](../../backend/tests/v21sl_score.py) verified 19 ordered body digests, 19 results, token totals, the closed marker, no stop marker and no remaining sealed response file. No hosted review mapping was persisted. Only coded metrics are published.

## Interpretation and next decision

Semantic fidelity is exact ordered agreement on subject, action, field and time against the preregistered key. An equivalent paraphrase encoded differently may lose credit. The [prospective veto](../../backend/tests/v21s_mock.py) and frozen validation ran before replay. The [local application](../../backend/tests/v21sl_app.py) rechecked the synthetic charts and parent turns. Execution was restricted to the preverified canonical query for the case. Every other proposal retained baseline. Thus zero observed regressions measures a guarded experiment with a known query allowlist. It cannot establish safety on open traffic.

The application checked claims, displayed text and citations against the frozen evidence. An arm-masked local comparison using the existing provisional labels for matching response fingerprints reproduced the totals. No independent bilingual reviewer assessed these outputs. These small, related synthetic cases and AI-assisted judgments do not qualify production use. The [K.2 human checkpoint](assistant-v21k2/README.md) is unchanged.

**Recommendation.** Keep the deterministic prototype. Before another hosted study, test whether explicit prior-reference binding and separate Dasha action and level checks improve fidelity on fresh, independently labeled conversations. Measure validator losses separately from proposal errors. Further corpus expansion alone cannot address the six context and timing misses. No additional diagnostic or deployment is authorized by this result.

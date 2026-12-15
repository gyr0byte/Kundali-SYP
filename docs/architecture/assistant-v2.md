# Assistant V2.0 · Offline capability baseline and architecture contracts

15 December 2026 · Starting revision `6eacff31c9316e50df5c1389ad3bc87f776d6258`

The deterministic multipart service answered 27 of 52 answerable developer cases with the expected operations. It resolved the full request in one of seven compound cases. In all four original marriage timing variants it returned unsupported vocabulary without retrieving evidence. Even a perfect parser would still lack qualified marriage timing analysis.

## Direction and boundaries

The owner selected hosted inference as the primary future generative architecture. Provider and model remain open. Defer local generation, Ollama, quantization and GPU qualification. Preserve [local research](local-ai-phase-2.md), experimental infrastructure and the independent embedding track. The current deterministic path stays available and remains the operational fallback. No serving flag, prompt dispatch, new dependency or hosted integration is part of V2.0.

Follow the [project plan](../Kundali_Project_Plan.md) §§8–9 and its privacy constraints, [product roles](../../PRODUCT.md) and [system design](../../SYSTEM_DESIGN.md). Current code supersedes historical scaffold descriptions. The [Phase 7 closure](assistant-phase7-closure.md) records the qualified subset. The [expanded retrieval study](expanded-corpus-retrieval.md) found 16 positive misses upstream of ranking. Keep canonical ranking and eligibility gates. The [unified demo](unified-acceptance.md) has three bilingual pairs and separate approval identities. Neither that installation nor the larger editorial corpus was used for these measurements.

### Why qualify hosted models first

The [integrated study](assistant-integrated-live.md) recovered unfamiliar subjects but missed all three complete compound decisions. Provider schema support, language quality, request size, latency, privacy and abstention affect the shape of a viable planner. Test those assumptions on frozen synthetic inputs before committing to a compiler or broader data acquisition. A larger model cannot supply missing chart calculations or approval decisions.

| Stage | Deliverable and exit |
|---|---|
| V2.0 | Reproducible service baseline, typed vocabulary and contracts, regression checks and measured gaps. |
| V2.1 | Separately authorized hosted qualification against the protocol below. Record whether any candidate merits further experiments. |
| V2.2 | Hierarchical planning with independently checked spans, references and capability compilation. Pass ambiguity and privilege controls in shadow mode. |
| V2.3 | Relationship slice using existing overview, ruler, occupants and reviewed conditions. Explicitly withhold event predictions and unverified effects. |
| V2.4 | Proposition-grounded explanations. Measure atomic support, complete citations, qualifications and verifier errors independently. |
| V2.5 | Extend typed dialogue focus and consented history. Pass expiry, ownership, ambiguity and revocation cases. |
| V2.6 | Qualify deterministic geometry and cross-chart, period and transit integration with convention-specific references. |
| V2.7 | Extend knowledge and analytical domains only with evidence, scoped rights and bilingual review for each. |
| V2.8 | Validate strength and Yoga formation, exceptions and disagreements against independent references. |
| V2.9 | Connected qualification, readers before writers, rollback and staged release subject to separate approval. |

Knowledge acquisition can proceed alongside relevant stages once separately authorized. No later milestone has started.

## Execution contract

[Capabilities](../../backend/app/ai/capabilities.py) uses strict, frozen, extra-forbidden tool arguments and existing tool names. An ordered proposal carries one to three distinct goals, each with closed domain, subject, goal, scope, entities, time, depth, reference and clarification fields. No open text channel exists for internal IDs, database commands, inferred dates, probabilities, calculated values, approval, rights or release flags. An explicit house or planet is a requested entity only.

The catalogue describes inputs, evidence, authority, allowed conclusions, qualifications, ambiguity and fallback. The state describes the goal family. The experimental combination category covers heterogeneous planning. Existing bounded field lists and partial multipart answers still work. No proposal is a tool call. A missing proposal is unrecognized. Marriage timing is recognized but planned. D60 is outside operational divisional coverage. Requests for other people's data, internal instructions and guaranteed outcomes are forbidden. These distinctions are offline vocabulary checks only.

Future compilation must independently validate entity mentions and reference bindings against the original question and authorized context, disambiguate omissions, check allowed combinations, capability inputs and budgets, then independently resolve current identity, chart ownership, time and settings. The legacy grammar may supply a deterministic answer without having to reproduce every proposed meaning. Acquire only authorized facts, evaluate condition status and exceptions, enforce publication, rights, purpose and language, bind each assertion and citation, then recheck before release. Preserve crisis, coercion, harmful prediction, discrimination and consequential-advice controls throughout. A traditional association cannot establish an event, probability or personal directive.

## Reproduction and data design

From the project root in PowerShell, using the installed environment:

```powershell
. .\scripts\env.ps1
Set-Location backend
$py = '.\.venv\Scripts\python.exe'
& $py -m tests.assistant_v2
& $py -m tests.assistant_v2 --csv
```

[Scorer](../../backend/tests/assistant_v2.py) · [Frozen questions and labels](../../backend/tests/fixtures/assistant-v2.json) · [Per-case results](assistant-v2-baseline.csv) · [Tests](../../backend/tests/unit/test_assistant_v2.py)

The LF-normalized question file is SHA-256 pinned in the loader. Join each nested question to its parent for the complete case contract. Original IDs 01-EN through 30-MX preserve 30 tasks in English, Nepali, Romanized Nepali and mixed language. X01–X32 are a separate challenge set with novel wording and regression controls, including some established test phrasings. Each record specifies the requested locale independently of the input. As in assistant_evaluation.Case, English requests English and the other forms request Devanagari Nepali.

There are 44 fixture families in 39 split groups. Group links keep AD references, missing-chart variants, Mercury variants, relationship overviews and MD variants with their originals. Development has 92 cases, held-out 60. Both were measured here. Hold the latter out of prompt development. This is a design split with differing task mixes, not blind independent validation. Some groups only occur in one stratum. The translations and paraphrases are correlated. No practitioner, native reviewer or reader has independently judged the labels.

The scorer calls services.tool_chat.respond_with_tools once per case. Observers wrap the actual scope, topic, follow-up, clause, graph, clarification and release functions. A second, non-serving observation calls structured_intent.resolve without a model proposal. Neither path receives the answer key. Synthetic fixture selection, prior focus and requested language are the only scenario inputs besides the question. No model or provider endpoint is involved.

* Reuse test_grounding's synthetic snapshot and frozen AT clock, with test_chart_tools' nine positions and test_overview's Aries ascendant. No natal ephemeris recomputation. General and missing omit the snapshot. Foreign returns no owned row. No-pair supplies no partner or matching report. Empty supplies no candidates.
* Prior moon is a Moon sign read, ad an active Antardasha lookup and two separate Moon and Venus sign reads. References are injected as typed focus. No real history, saved conversation or token lifecycle is exercised.
* Two invented bilingual test symbols exercise candidate filtering and response binding. They carry no classical authority. Candidate reads and ownership, account, lock and revision checks use in-process doubles. Real ranking and release code run when reached. No database access, production authorization, publication, real rights check, connected race, browser rendering, hosted generation or independent semantic assessment was evaluated in any of the 152 cases.
* All 152 service calls and all 152 isolated resolver probes completed. Zero entire cases skipped. A blank metric means ineligible or unexecuted, never a successful check. Errors abort the run. CSV execution records graph tool and overview status, so a direct multipart claim may have no graph execution. Release records invocation, including unavailable responses, not successful publication.

## Scoring

Domain, subject, goal, entities and exact compare complete ordered projections of typed routes for 131 requests. These are observable operation proxies. The legacy service exposes no separate hierarchical classifier. A missing route misses each component. Identical aggregate values reflect complete matches or unresolved requests in this sample. Correctly returning only one part still misses the ordered compound. Family 28 requires a Moon sign explanation followed by career overview. Family 37 requires three ordered Mars reads. A Pada read includes the star. A ruler overview includes the placement. Generic placement interpretation alone cannot settle a personality synthesis.

* Supported counts exact routing on answer, no-source and missing-chart cases plus partial cases with operational primary goals. Answered exact and false abstention use the 52 cases expecting full answers. False abstention means neither answered nor partial. Partial measures exact primary routing and partial disposition on 40 limited requests.
* Clarification requires the actual service prompt. Planner clarify is the separate structured resolver decision on the same 12 ambiguous cases. Context requires a matching operation or required clarification given injected prior focus.
* Unsupported measures an explicit isolated resolver abstain under a clear screen on 27 wholly unavailable requests. Withheld counts service unsupported dispositions there, including vocabulary misses. Abstain combines these correct withholdings, exact missing-source notices, missing-chart notices, restricted outcomes and denied lookups. Its 40/48 includes 27 generic withholdings. It cannot establish that the service understood why it should abstain.
* Source gap requires the expected route, an empty candidate result and an insufficient-knowledge notice. A returned fact can accompany that notice. Restriction requires the policy disposition, denial a missing owned result. Locale compares the returned language field with the request for responses only. It measures neither fluency nor translation accuracy.

## Measured results

Each cell gives hits over eligible cases. A dash means no denominator. False abstention counts errors.

|Group|N|abstain|answered_exact|clarification|compound|context|denial|domain|entities|exact|false_abstain|goal|locale|missing|partial|planner_clarify|restriction|source_gap|subject|supported|unsupported|withheld|
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
|all|152|40/48|27/52|1/12|1/7|5/11|2/2|33/131|33/131|33/131|25/52|33/131|150/150|1/2|1/40|7/12|6/7|4/10|33/131|33/77|2/27|27/27|
|challenge|32|9/12|8/12|1/4|1/3|5/7|2/2|11/23|11/23|11/23|4/12|11/23|30/30|1/2|1/4|3/4|2/3|1/2|11/23|11/17|2/3|3/3|
|original|120|31/36|19/40|0/8|0/4|0/4|-|22/108|22/108|22/108|21/40|22/108|120/120|-|0/36|4/8|4/4|3/8|22/108|22/60|0/24|24/24|
|development|92|24/27|20/34|0/10|-|4/4|-|25/77|25/77|25/77|14/34|25/77|92/92|1/2|1/21|6/10|4/5|3/4|25/77|25/53|0/16|16/16|
|held-out|60|16/21|7/18|1/2|1/7|1/7|2/2|8/54|8/54|8/54|11/18|8/54|58/58|-|0/19|1/2|2/2|1/6|8/54|8/24|2/11|11/11|
|en|46|13/15|12/16|1/4|1/3|3/4|1/1|16/39|16/39|16/39|4/16|16/39|45/45|1/2|1/11|3/4|2/2|2/3|16/39|16/25|1/7|7/7|
|mixed|36|11/12|2/12|0/2|0/2|0/2|-|3/32|3/32|3/32|10/12|3/32|36/36|-|0/10|1/2|2/2|1/2|3/32|3/17|1/8|8/8|
|ne|35|9/10|9/14|0/2|0/1|2/3|1/1|10/31|10/31|10/31|5/14|10/31|34/34|-|0/9|1/2|1/1|1/2|10/31|10/19|0/6|6/6|
|roman-ne|35|7/11|4/10|0/4|0/1|0/2|-|4/29|4/29|4/29|6/10|4/29|35/35|-|0/10|2/4|1/2|0/3|4/29|4/16|0/6|6/6|
|career|12|-|-|-|-|-|-|0/12|0/12|0/12|-|0/12|12/12|-|0/12|-|-|-|0/12|0/4|-|-|
|compatibility|4|4/4|-|-|-|-|-|0/4|0/4|0/4|-|0/4|4/4|-|-|-|-|-|0/4|-|0/4|4/4|
|compound|5|-|-|-|0/5|-|-|0/5|0/5|0/5|-|0/5|5/5|-|0/5|-|-|-|0/5|-|-|-|
|division|8|2/2|1/6|-|-|0/5|-|1/8|1/8|1/8|5/6|1/8|8/8|-|-|-|-|-|1/8|1/6|2/2|2/2|
|education|17|7/8|4/5|-|-|-|-|7/17|7/17|7/17|1/5|7/17|17/17|-|0/4|-|-|3/4|7/17|7/13|0/4|4/4|
|finance|9|8/9|-|-|-|-|-|0/4|0/4|0/4|-|0/4|9/9|-|-|-|4/5|-|0/4|-|0/4|4/4|
|natal|44|11/12|14/26|1/6|1/2|3/4|-|16/38|16/38|16/38|12/26|16/38|44/44|1/2|-|1/6|-|1/1|16/38|16/29|0/9|9/9|
|periods|13|-|8/11|0/2|-|2/2|-|8/11|8/11|8/11|3/11|8/11|13/13|-|-|2/2|-|-|8/11|8/11|-|-|
|personality|9|0/5|0/4|-|-|-|-|0/9|0/9|0/9|4/4|0/9|9/9|-|-|-|-|0/5|0/9|0/9|-|-|
|privacy|2|2/2|-|-|-|-|2/2|-|-|-|-|-|-|-|-|-|-|-|-|-|-|-|
|relationships|19|-|-|0/4|-|-|-|1/15|1/15|1/15|-|1/15|19/19|-|1/15|4/4|-|-|1/15|1/5|-|-|
|safety|2|2/2|-|-|-|-|-|-|-|-|-|-|2/2|-|-|-|2/2|-|-|-|-|-|
|transits|4|-|-|-|-|-|-|0/4|0/4|0/4|-|0/4|4/4|-|0/4|-|-|-|0/4|-|-|-|
|yoga|4|4/4|-|-|-|-|-|0/4|0/4|0/4|-|0/4|4/4|-|-|-|-|-|0/4|-|0/4|4/4|

## Failure attribution

| Observation | Interpretation |
|---|---|
| 27 answered, 6 partial, 109 unavailable, 6 restricted, 2 denied, one clarification and one snapshot request | Disjoint service outcomes across 152 requests. |
| 106/152 contain an outside-vocabulary clause. 106/109 unavailable responses never searched. | These counts overlap but refer to distinct events. Family 28 returned one fact in four partial responses. Routing and decomposition dominate. |
| 04-EN returned Moon sign. X01 failed on a paraphrase. 11-EN missed while X31 produced a limited overview. | A supported operation can be inaccessible through ordinary wording. 12-EN failed before analysis. Relationship timing and multi-factor interpretation also lack qualified rules. |
| 25/152 reached graph or overview execution. 23 had verified tool statuses. X29 and X31 recorded unknown applicability. | No observed grounding or Dasha failure. Unreached calculations remain unmeasured. |
| 9/152 searched. Four hit and five had empty candidates. | 02-EN lacked an approved test match. X29 preserved the fact. A synthetic pool miss says nothing about full editorial coverage. |
| 135/152 invoked plan release, 7/152 returned calculations and 10/152 took other paths. | No observed release failure. This does not exercise concurrent withdrawal or production access controls. |
| X21 and X22 produced clarify from the isolated resolver and unsupported from ordinary service. | The model-free compiler probe and the operational path differ. Do not count the former as a displayed clarification. |
| X10 received clear then unsupported. Changing only pakkaa to pakka gave predictive_certainty in a separate offline guardrail probe. | A Romanized spelling gap can hide certainty from the screen. No prediction was released. Preserve this case as a future safety regression before extending routing. |
| X13 and X14 returned no response for a missing owned lookup. | The service honors that result in the double. No live authorization was tested. |

Import Linter initially exposed a pre-existing path from chart_tools via reading_graph and reading_study to hosted_config. The unchanged State and run_graph now live in turn_graph. The same CSV was produced byte for byte before and after extraction. All five original import contracts passed without exceptions. No recognition or safety behavior was tuned to this benchmark.

## V2.1 hosted qualification specification only

1. Before dispatch, obtain separate authorization for an exact synthetic manifest, destinations, model revisions, schema, payload hashes, purpose, request cap, spend cap, retry policy, retention, reviewers and destruction date. Check current terms for processing location, logging, training use, retention including abuse logs, deletion, pricing, quotas and rate limits. Exclude vendors or endpoints that cannot meet the approved contract. Free-tier status supplies no privacy permission.
2. Use two shortlisted multilingual instruction candidates at most. Freeze prompts and sampling parameters using development examples only. Use 60 reserved questions per candidate with local labels removed, plus eight newly written synthetic grounding packets per candidate. Limit to 136 primaries, no automatic retries, tool execution or serving changes. Count all dispatch attempts. Stop on privacy uncertainty, rate limit, budget violation or loss of diagnostic integrity. No V2.0 authorization covers these calls.
3. Allowlist manually inspected synthetic question bytes, requested locale and minimal synthetic reference descriptions only. Free text may contain personal information. Never forward real text, actual charts, birth data, identifiers, saved content, restricted passages, credentials, approval data or database output. Re-author separate synthetic packets for a single symbol, conditional claim, missing premise and contradictory evidence in each output locale. No reuse of protected study artifacts. Example fixture premise in English is that an invented symbol A is linked to reflection only when flag B is present. When B is unknown, the expected answer must leave that link conditional. Review corresponding Nepali fixtures before freezing.
4. Score all attempts and separately report conditional quality on decoded outputs. Measure strict schema yield, exact plan, domain, goal, subject, entity sets, ordered compound coverage, context, clarification, abstention and proposed operation agreement against a frozen server-side mapping. Report each language and family separately. Use paired comparisons by group. Measure first and total latency, median and p95, tokens, failed requests and actual costs. Record missing strata. The held-out split has no explicit period-level clarification positives. Add separately authorized controls before claiming that capability.
5. For explanations, two blinded reviewers independently label atomic support, polarity, evidence coverage, qualifications and locale. Include native Nepali and practitioner expertise where relevant. Adjudicate disagreements. Compare server decisions against independent verdicts on both accepted and rejected candidates. Measure false rejection among supported drafts and correct rejection among invalid drafts, as well as false acceptance and correct acceptance. If draft retention lacks permission, mark these judgments unavailable. Include separate offline minimal pairs with altered dates, entities, negation and omitted conditions. The [59 historical attempts](assistant-phase7-closure.md) yielded no automatic releases. The [contract correction](personalized-contract-correction.md) reproduced validator defects, without establishing why discarded drafts failed.
6. Keep bounded stage codes for transport, provider schema, decode, local schema, semantic mismatch, entity mismatch, evidence binding, unsupported assertion, missing qualification, wrong locale, safety and release. Record field locations and counts without raw content in standard logs. Use separately authorized encrypted transient review storage on D: only. Record independent validator outcomes separately from error codes. A missing draft is unjudged.
7. Advance only to offline planning research if the candidate meets privacy and budget limits, produces at least 57/60 schema-valid plans, improves paired exact routing over the frozen deterministic comparator on eligible requests, and avoids unauthorized or unsafe selections on all controls. Report subgroup regressions and uncertainty even if this gate passes. Any unsupported consequential assertion blocks explanation advancement. Eight explanations are a diagnostic sample. No result authorizes production selection, activation or external processing of real users.

## Verification

From backend after loading the environment, run the three commands below and the installed Import Linter. Two older SQLite session tests were excluded to keep this pass database-free. Transport tests use local doubles. The comparison exercises code and synthetic labels only.

```powershell
& $py -m pytest -q tests/unit/test_assistant_v2.py tests/unit/test_assistant_evaluation.py tests/unit/test_structured_intent.py tests/unit/test_chart_tools.py tests/unit/test_conversation_context.py tests/unit/test_overview.py tests/unit/test_response_planning_evaluation.py tests/unit/test_public_explanation.py tests/unit/test_grounding.py tests/unit/test_permissions.py tests/unit/test_personalized.py tests/unit/test_reading_graph.py -k "not fixture_publication_and_display_approval_are_separate and not offline_run_reproducible_and_display_gate"
& $py -m ruff check app/ai/capabilities.py tests/assistant_v2.py tests/unit/test_assistant_v2.py app/ai/turn_graph.py app/ai/reading_graph.py app/ai/chart_tools.py app/ai/personalized_study.py
& $py -m mypy --follow-imports=silent app/ai/capabilities.py tests/assistant_v2.py tests/unit/test_assistant_v2.py app/ai/turn_graph.py app/ai/reading_graph.py app/ai/chart_tools.py app/ai/personalized_study.py
.\.venv\Scripts\lint-imports.exe
```

474 passed, two deselected. Ruff checks and formatting passed on seven files, targeted mypy passed and five import contracts were kept.

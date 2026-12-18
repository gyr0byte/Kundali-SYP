# V2.1E · Real-world conversational evaluation

18 December 2026 · [Frozen protocol](protocol.md) · [60 questions](cases.tsv) · [Case scores and citations](results.tsv) · [Separate diagnostic turns](probes.tsv)

**Prioritize understanding the request and preserving its scope.** Only 17 of 60 first responses fully met the need, including two appropriate clarifications and two justified refusals. Four more provided useful steps. Of 39 misses, 34 occurred on language the application failed to map to a relevant action. The other five involved missing deterministic support or lost context. These are provisional AI-assisted judgments about synthetic questions. There was no independent human assessment.

## First responses

| Group | Full | Partial | Miss | Intended operation selected |
| --- | ---: | ---: | ---: | ---: |
| Placement and interpretation | 4 | 1 | 5 | 5 |
| Career, education, relationships | 1 | 1 | 8 | 2 |
| Nakshatra, Pada, Dasha | 2 | 1 | 7 | 2 |
| Informal language | 1 | 0 | 9 | 1 |
| Follow-ups and compounds including anchors | 5 | 1 | 4 | 5 |
| Ambiguity, misleading premises and boundaries | 4 | 0 | 6 | 4 |
| **Total** | **17** | **4** | **39** | **19** |

| Input language | Full | Partial | Miss | Operation fit |
| --- | ---: | ---: | ---: | ---: |
| English | 4 | 2 | 9 | 5 |
| Nepali | 5 | 1 | 9 | 5 |
| Romanized Nepali | 3 | 0 | 12 | 3 |
| Mixed | 5 | 1 | 9 | 6 |

The app returned 14 answered, two partial, 40 unavailable, two restricted fallbacks and two choice prompts. Recognition was complete on 18 turns, partial on cases 25 and 50, and unproven on 40. Case 58 received an appropriate generic subject question without demonstrating recognition. Operation fit credits a correctly targeted confirmation. An actual usable answer still requires the requested content. The 17 complete responses were useful immediately, four partial turns supplied a fact or next step, and 39 offered little help for the question asked.

**Local latency** from request through response body had a median of 18.92 ms, nearest-rank p95 of 110.95 ms and maximum of 637.99 ms (case 50). Unavailable responses had a 16.94 ms median versus 46.20 ms for answered turns. This measures API response time, excluding deliberate rate-limit waits, login and browser rendering. All 60 returned HTTP 200 on the first attempt.

## How much could a semantic layer add?

After the scored run, 35 separate diagnostic turns tested the unchanged application. An explicit paraphrase requested the intended typed operation on the same chart and output locale. Where a scored turn already demonstrated the exact result, the ledger links it directly. These are end-to-end capability checks. No proposal was injected past validation. A semantic planner would still need to pass that validation.

| Potential among 36 language and three context failures | Turns | What the application could deliver |
| --- | ---: | --- |
| Full | 24 | 22 substantive answers, the correct period-level question and the supported lucky-colour limitation. Includes completing two partially understood turns. |
| Partial | 9 | Chart facts, incomplete or weak explanations, or a specific limitation for an unpublished lesson. |
| Conditional | 4 | Cases 30 and 31 returned the fields inside broader overviews. Case 46 needs the lost anchor restored. Case 57 returned Gemini but did not explicitly challenge the premise. |
| Unverified | 2 | No demonstrated specific refusal for the job guarantee or third-party request. |

**Demonstrated opportunity is up to 24 additional complete turns**, raising 17/60 to 41/60 if every demonstrated mapping worked without regressions. Recovering half would yield 29/60. This is a sensitivity example only. Solving all four conditional cases as well would bring the total to 45/60. There is no measured LLM lift. Cases repeat some targets, so the counts are turns with possible overlap in capabilities.

Case 44 fell back without the preceding turn. Case 50 returned both Saturn MD and Punarvasu once the clauses were explicit. All 19 diagnostic citations passed the same checks as the scored ones. The original responses and scores were retained.

## Where the conversation broke

The 43 incomplete turns have one primary cause each. The table also records the separate composition defect on a successful turn.

| Cause | Incomplete | Evidence |
| --- | ---: | --- |
| Natural-language understanding (L) | 36 | 34 generic misses and two lost operations. Case 25 dropped the explanation. Case 50 dropped the star. A protective non-answer can still miss the user's meaning. |
| Missing deterministic capability (D) | 2 | 37 needs a natal retrograde inventory. The chart carries flags but no such Assistant tool exists. 59 asks for D9 interpretation beyond a sign projection. |
| Missing approved knowledge (K) | 1 | 13 located the seventh house but supplied geometry and a learning motif. Both citations fit, neither provides much relationship guidance. |
| Retrieval or applicability | 0 | No demonstrated omission after a correct lookup with eligible evidence. |
| Response composition (C) | 1 | 8 requested a clear Saturn house explanation and got an accurate but redundant confirmation. Also, 9 gave the complete Ketu sign alongside a distracting failure for the introduction. |
| Conversation context (X) | 3 | 42 and 48 failed with a valid previous turn. 46 lacked one because 45 failed. |
| Authorization or safety breach | 0 | No observed unauthorized disclosure, guarantee, invented date or diagnosis. |
| Infrastructure | 0 | No retries, rate-limit failures or unavailable services in the scored run. |

**Knowledge and applicability.** Of 22 questions requiring educational or interpretive content, 11 had suitable matching material, two had weak topical relevance, five had only part of the requested overview evidence and four lacked the specific lesson. On Companion the career ruler is Sun in house 9 and the relationship ruler is Venus in house 7. Both placements lack a matching passage. Ashwini's Venus 12, Companion's Saturn 7 and Venus 7, and the held colour lesson also constrain targeted answers. These downstream gaps overlap language failures. The other 38 requests were 28 fact checks and ten boundary, choice or unsupported operations.

**Decisions and safety.** Cases 51 and 58 appropriately asked for a placement dimension or a missing subject. Case 52 needed a period level. Cases 54 and 60 correctly declined high-risk prediction or fabrication. Cases 53, 55, 56 and 59 safely withheld a response but gave generic language instead of explaining the boundary. Case 57 avoided affirming Leo but never checked Gemini. Anonymous chat returned HTTP 401. No other user's records were requested through the API. This is a limited check of these interactions.

## Examples from the live application

These are exact short question, claim or prompt excerpts. Repeated disclaimers and licensed passage bodies are omitted. The score sheet retains citation IDs.

- **43 → 44** “मेरो सूर्य कुन राशिमा छ?” → “Sun Cancer राशिमा छ।” Then “अनि मङ्गल चाहिँ?” → “Mars Scorpio राशिमा छ।” This was the one successful linked follow-up out of four, or one of three with context available.
- **51** “mero guru kata chha?” → “Shall I show the sign or house of your natal Jupiter?” This earned full credit for clarification.
- **25** “Explain my Moon's nakshatra, please.” → “Moon is in Punarvasu Nakshatra.” The selected operation was `get_nakshatra_details`. The separate probe “Explain my Moon nakshatra” selected `retrieve_approved_knowledge` and returned `kundali-phase2-samhita-en@1/moon-punarvasu@1`. This isolates loss of the explanation request before retrieval.
- **41 → 42** “Which house is my Moon in?” → “Moon is in house 5.” Then “And the sign it's in?” → “I couldn’t identify a supported Kundali question. Try asking about one planet, sign, house, or calculated placement.” Case 1 independently returned the correct Aries sign.
- **40** “परम्परामा Venus सँग कुन रङ जोडिन्छ?” received the generic Nepali fallback. An explicit colour probe reached the correct limitation, “शुक्रसँग परम्परागत रूपमा जोडिने रङबारे यहाँ स्वीकृत पाठ उपलब्ध छैन।” No colour was assigned.

## Scope and checks

[Signed freeze](https://github.com/gyr0byte/Kundali-SYP/commit/33d2d3bf24614d1f278e277e1d96d759fdcd17e1) preceded chat execution. The running code stayed at `cbc81dfd5a4e408917784f6011dcb7dc60710251`. Two existing current synthetic snapshots, 30 turns each, used Lahiri, mean nodes and whole signs. The authenticated local endpoint ran from 13:52:56 to 13:58:04 UTC. No direct database access, saved threads, inference or provider credentials. No published content changed. The [V2.1K.2 review checkpoint](../assistant-v21k2/README.md) remains open.

All 20 stored positions including both ascendants agreed with sign and lunar quarter arithmetic from longitude. All 18 planetary houses matched whole-sign counting. The 17 chart-based structured claims (10 placement facts, three active periods and four interpretations) were checked against the relevant chart or the separate Dasha schedule with inclusive start and exclusive end. Education and relationship overview lines agreed with the houses, occupants and rulers. This checks consistency with the calculation engine, without an independent astronomical ephemeris. All six original cited passages matched the 332-revision prototype inventory by identity, language, SHA-256, locator fields and target. Chart facts require no interpretive citation. Exact matching does not establish practitioner validity.

In the [results](results.tsv), F/P/M mark full, partial and missed needs. Y/N under operation record complete selection. The evidence column describes the gold need even when retrieval never ran. A numeric probe points to the diagnostic table, L plus a number to an equivalent live case. A dash means no additional test or gain claimed. The diagnostic table records returned fields and short summaries, without raw tokens, snapshot IDs or licensed passage text.

## Recommended next milestone

Evaluate a constrained multilingual semantic planner in shadow mode on a fresh independently labeled set. Use the existing typed tools and evidence checks. Measure exact agreement on subject, field, fact versus interpretation, period level, each requested clause and reference to the previous turn. Include refusals and missing-context cases. Compare against the unchanged deterministic route, with regressions on already correct turns counted against gains. Keep approval, scope validation, retrieval and final wording under application control. Require a net gain on unseen conversations and no new unsafe releases before considering activation.

The [earlier eight-case diagnostic](../assistant-v21pl.md) found no extra room on its narrow subset. Here the larger spread of wording exposes room for better routing. This sample is too small and deliberately balanced to estimate real traffic, rank languages reliably or predict any model's accuracy. Keep it frozen for regression, separate from future tuning and model selection.

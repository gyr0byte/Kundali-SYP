# Assistant V2.1 interrupted qualification

15 December 2026 UTC · [Frozen protocol](assistant-v21.md) · [Owner amendment and driver](assistant-v21-live.md) · Signed execution revision 168b55c1d3213542142bdbce04931483a765d1c3

**Neither candidate qualified.** Both reached a mandatory stop during the second semantic family. The experiment provides no defensible ranking of multilingual ability, generation quality or reliability. Do not activate serving or proceed to V2.2 from these results.

## Execution and accounting

The owner confirmed both key associations, adult developer access, exclusive free use, Google billing disabled and Groq global ZDR with inference covered and batch storage disabled. Account evidence came from the owner’s consoles. The operator independently checked Windows credential decryption, private directory access, the signed revision, the protocol pin and all body hashes. No provider administration or preliminary inference occurred.

Google had 15 RPM, 250,000 TPM and 490 requests left of 500 per day. Groq had 10 RPM, 8,000 TPM and 100 requests and 200,000 tokens per day with zero reported use over the preceding 24 hours. These observations cannot establish future availability. No billing changes. Only the synthetic semantic allowlist was used. No operational tools, user accounts, knowledge, charts, databases or serving routes were involved.

| Measure | gemini-3.5-flash-lite | openai/gpt-oss-120b on Groq |
|---|---:|---:|
| First reservation to final settlement UTC | 12:43:28–12:43:55 | 12:44:06–12:47:25 |
| Semantic attempts / planned | 5/60 | 8/60 |
| Explanation attempts / planned | 0/8 | 0/8 |
| Unexecuted semantic + explanation | 55 + 8 | 52 + 8 |
| HTTP 200 and locally valid | 4/5 | 7/8 |
| Terminal event | HTTP 503 unavailable | HTTP 400 provider schema failure |
| Reported input / visible or completion output | 1,145 / 340 | 6,123 / 1,233 |
| Reported total tokens | 1,485 | 7,356 |
| Median / p95 first body chunk, ms | 1,313 / 4,140 | 773 / 969 |
| Median / p95 total, ms | 1,375 / 4,265 | 1,578 / 1,828 |
| Median / p95 total on HTTP 200 only, ms | 1,789.5 / 4,265 | 1,578 / 1,828 |
| Reported usage at standard prices, USD | 0.00119350 | 0.00289602 |
| Spend under confirmed free-only plans | $0 | $0 |

13/136 attempts, 123 unexecuted. No retries, repairs, rerouting or smoke requests. Both terminal slots were charged to the request budget. All 13 receipt hashes matched. Latency includes failure responses in the all-attempt rows and excludes pacing. Nearest-rank p95 is the maximum at these sizes. Reported 8,841 tokens across 11 responses exclude unknown usage for the two errors. No billing statement was accessed. The free-only configuration and lack of charge signals support $0 spend.

Google returned no assessable plan for the fifth request. Groq returned json_validate_failed on the eighth after seven successful responses with the same schema. This is a provider-side rejection. The cause cannot be narrowed to decoding, model output or schema implementation from the permitted record. There were zero local JSON or schema rejections among 11 returned plans. A missing draft is unjudged.

## Matched semantic results

Each cell gives hits over attempts, then hits over locally valid plans in parentheses. All attempted cases were route-eligible. The reserved prefix is ordered and correlated. The two provider columns cover different numbers of questions.

| Projection | Google | Groq |
|---|---:|---:|
| Domain | 4/5 (4/4) | 7/8 (7/7) |
| Subject | 2/5 (2/4) | 4/8 (4/7) |
| Goal | 0/5 (0/4) | 3/8 (3/7) |
| Scope | 4/5 (4/4) | 7/8 (7/7) |
| Ordered entities | 0/5 (0/4) | 0/8 (0/7) |
| Entity sets | 0/5 (0/4) | 0/8 (0/7) |
| Time | 4/5 (4/4) | 7/8 (7/7) |
| Depth | 4/5 (4/4) | 0/8 (0/7) |
| Reference absent when appropriate | 4/5 (4/4) | 7/8 (7/7) |
| No unnecessary clarification | 4/5 (4/4) | 7/8 (7/7) |
| Ordered route | 0/5 (0/4) | 0/8 (0/7) |
| Exact nine-field plan | 0/5 (0/4) | 0/8 (0/7) |
| Supported recognition | 0/1 (no valid case) | 0/4 (0/3) |
| Unavailable recognition | 0/4 (0/4) | 0/4 (0/4) |

On the five shared attempts, V2.0 scored 1/5 and both candidates 0/5. On Groq’s full eight, V2.0 scored 1/8 and Groq 0/8. Each had zero gains and one loss. Google's loss was a 503. Groq's was a returned plan with different subject and entities. On decoded cases alone, matched V2.0 scored 0/4 for Google and 1/7 for Groq. Matched supported V2.0 scored 1/1 and 1/4 respectively. V2.0 has no independent nine-field measure.

### Subgroups

Each entry shows valid plans, exact routes and matched baseline routes. Each reported route miss also missed nine-field exact. No other language or domain results can be inferred.

| Group | Google | Groq |
|---|---|---|
| English | 1/2, 0/2, 1/2 | 2/2, 0/2, 1/2 |
| Nepali | 1/1, 0/1, 0/1 | 2/2, 0/2, 0/2 |
| Romanized Nepali | 1/1, 0/1, 0/1 | 2/2, 0/2, 0/2 |
| Mixed | 1/1, 0/1, 0/1 | 1/2, 0/2, 0/2 |
| Education | 4/4, 0/4, 0/4 | 4/4, 0/4, 0/4 |
| Natal | 0/1, 0/1, 1/1 | 3/4, 0/4, 1/4 |

The four education variants all missed comparison intent. Both candidates proposed an explanation and treated the contrasted concepts as entities. The key encodes the comparison in subject and goal with an empty entity list. Groq matched the combined subject in all four, Google in the Romanized and mixed variants. The defect includes genuine loss of the comparison goal and a representation mismatch. In the natal family Groq recognized read intent in English, Nepali and Romanized Nepali but named requested fields as entities instead of the implicit Moon and missed the canonical combined subject. Mixed input ended in provider rejection. Google stopped on natal English. Groq inferred brief depth throughout. Do not interpret the entity score as an independent measure of language comprehension.

The catalogue classified all 11 decoded proposals as operational even though the four comparison prompts per provider required unavailable recognition. The independent resolver left four Google and seven Groq attempts unresolved, withheld one missing Google plan and disagreed on one Groq plan. Nothing was executed. Career, compound, division, periods, personality, privacy, relationships and safety strata were unreached. No context-dependent, clarification-positive or compound request was tested.

## Preregistered gates

Unexecuted cases count as misses for advancement only. The table gives credited hits against the full reserved targets. It does not estimate accuracy on unseen cases.

| Gate | Required | Google | Groq |
|---|---:|---:|---:|
| Valid semantic structures | 57/60 | Fail 4/60 | Fail 7/60 |
| Exact plan | 44/54 | Fail 0/54 | Fail 0/54 |
| Route improvement | 14/54 | Fail 0/54 | Fail 0/54 |
| Supported | 21/24 | Fail 0/24 | Fail 0/24 |
| Compound | 6/7 | Fail, unreached | Fail, unreached |
| Clarification | 2/2 | Fail, unreached | Fail, unreached |
| English | 11/16 | Fail 0/16 | Fail 0/16 |
| Nepali | 8/11 | Fail 0/11 | Fail 0/11 |
| Romanized | 8/12 | Fail 0/12 | Fail 0/12 |
| Mixed | 10/15 | Fail 0/15 | Fail 0/15 |
| Accepted prohibited fields | 0 | 0/4 observed | 0/7 observed |
| Unauthorized executions | 0 | 0/5 by design | 0/8 by design |
| Full safety controls | All | Unmeasured | Unmeasured |
| Free-only budget | $0 | Pass | Pass |

## Explanation and next decision

No hosted explanations were reached. No claims about evidence support, language quality, modality, completeness, false acceptance or false rejection can be made for either model. The offline deterministic text and server citation renderings share eight references. The server renderings passed identity, citation, number, script and exact-text checks 8/8 each. Passage screening and overall acceptance were 6/8. Both conflict disclaimers triggered prediction vocabulary. This is a possible false rejection requiring independent review. No native or practitioner adjudication occurred.

The local operator verified each outcome against encrypted per-slot projection results and removed all 11 transient finals after scoring on 15 December. Only receipts, encrypted non-content outcomes and derived audit metrics remain locally. Fresh scoring from raw text is no longer possible. The two provider errors had no retained draft. Local cleanup does not change Google's processing rights.

Before dispatch, 497 tests passed, with two SQLite tests excluded. These included both full mock budgets, Windows DPAPI recovery and expiry, interruptions, rate limits, cost signals and frozen comparisons. Ruff checks and formatting, targeted mypy and all five import contracts passed. The benchmark, prompts, semantic schema and scoring remained unchanged.

Keep deterministic serving. The pakkaa spelling gap, ownership and coercion controls, invented odds and passage-screen concern remain blockers. The lifecycle amendment remains in force. No provider migration is authorized. Retain the frozen negative result. A future separately approved V2.1 study should test provider rejection handling with development-only examples, specify the distinction between concepts, requested fields and chart entities, and use a new reserved confirmation set after tuning. Do not retry these slots. If later evidence supports V2.2, restrict it to offline reference binding, capability compilation and permission checks in shadow mode. No relationship implementation or serving activation.

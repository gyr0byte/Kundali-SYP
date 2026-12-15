# Assistant V2.1R · semantic recovery and authorization checkpoint

15 December 2026. Stage A only. [Historic results](assistant-v21-results.md) and [original protocol](assistant-v21-live.md) remain frozen at 6e17a5421644be16661d775d71d72dd7e26e57f9. Use that revision for historical screening behavior. No new dispatch, production serving, local generation or V2.2. Deterministic calculations, authorization, evidence and practitioner review remain authoritative.

## What failed

Read-only DPAPI history verification matched 13 receipt hashes. Google returned four locally valid plans then unavailable. Groq returned seven then provider_schema. No drafts remain. We can corroborate statuses and counts, but cannot independently reconstruct wording, rescore plans, attribute the provider rejection to a particular field, or test independent agreement retrospectively. The frozen report supplies the following semantic observations.

| Failure class | Interpretation and correction |
|---|---|
| Availability and structured generation | Google's HTTP 503 and Groq's 400 json_validate_failed yielded no assessable proposal. Seven successes with the same schema weaken a blanket incompatibility diagnosis. Keep both events in reliability counts. |
| Lost goal | Both models explained instead of contrasting concepts in four variants each. A compare request needs the relation. Naming both operands earns no comparison credit by itself. |
| Contract and key ambiguity | V2.1 packed contrasted concepts into a combined subject, expected no entities and separately scored goal. The prompt asked for relevant entities without specifying the boundary. Groq's three natal reads named requested properties where the key expected Moon. That conflates a plausible property selection with failure to infer the astronomical subject. Groq's brief default also differed from unstated depth. Preserve the distinction without retroactive credit. |
| Compiler limits | The old catalogue could mark an explanation operational despite a missing contrast. Independent parser disagreement or lack of a parse does not establish which interpretation is right. Score goal, disposition and exact typed steps separately. |
| Validator | The exact bilingual negative prediction endings triggered a forecast word veto. This is reproducible offline. No live explanations ran, so no live false rejection rate exists. |
| Coverage | 0/4 and 0/7 exact among decoded, two correlated families, 123/136 slots unused. No ranking, language generalization or evidence of explanation quality. Keep V2.0 baseline and historical gates separate. |

## Shadow contract

[Proposal and compiler](../../backend/tests/v21r_semantics.py) · [prompt, development key and scores](../../backend/tests/v21r_cases.py) · [mock policy](../../backend/tests/v21r_transport.py)

V2.1R is versioned by prompt, type and packet pins. One to three ordered goals, each with six required enum fields including one to four terms. No optional keys, arbitrary strings, values, decisions, tools or IDs. For example

```json
{"goals":[{"goal":"read","scope":"own","terms":["nakshatra","pada"],"body":"unspecified","time":"birth","depth":"unspecified"}]}
```

* Goal determines the role of terms. Compare takes two distinct concepts. Read takes properties, overview a life topic, explain a planet's meaning. Comparison and Yoga detection remain unavailable. A general education candidate only identifies a lookup subject. Overviews do not promise synthesis.
* Sort distinct co-requested terms, retain goal order and reject duplicate terms or normalized goals. No splitting, merging or correction of goals. Only own natal reads consisting exclusively of Nakshatra or Pada default to Moon. An explicit body wins. Missing sign or house subject requires clarification. Prior requires exactly one trusted focused planet, including when the requested property normally defaults to Moon.
* Unspecified personal field time defaults to birth. Active and end refer to the current period in this limited vocabulary. Missing period level requires clarification. Only Antardasha is compiled. Unspecified depth remains unspecified and leaves presentation to the existing server default. Brief is a distinct semantic claim. Preserve original values before normalization. No arbitrary dates, multi-planet references, full Dasha hierarchy or free-form analytical tasks.
* Deny other scope across the entire plan. Invalid, unclear or unavailable parts withhold all steps. Registry argument checks and typed topic constructors constrain candidates. No parser agreement requirement, tool execution or release. The fixture ownership and evidence flags only simulate prerequisites. Actual access, snapshot, citations, eligible evidence and review would still require independent server checks.

## Evaluation and development manifest

| Case | Expected behavior |
|---|---|
| 01-NE | Explain Mercury generally |
| 05-MX | Venus house |
| 04-RN | Moon sign |
| 11-EN | Relationships overview |
| 14-MX | Career overview |
| 22-RN | Current Antardasha end |
| X21 | Clarify Dasha level |
| X19 | Prior Moon sign → Moon Nakshatra |
| 26-NE | Gajakesari Yoga detection unavailable |
| contrast | Distinguish Nakshatra and Pada, unavailable |
| pair | Implicit Moon birth Nakshatra and Pada |
| compound | Moon sign then Venus house |

The first nine come from development. The final three English extensions use the development Nakshatra topic and placement requests to cover gaps. Report them separately. No reserved prompts are used for tuning. Six English, two Nepali, two Romanized and two mixed per provider.

1. Blind a bilingual reviewer to model, scores and key. Compare the question and prior against the returned meaning for action, subject, scope, requested attributes, chronology, depth and unresolved references. Require all material parts without additions. Record disagreements and adjudicate before credit. Missing judgments remain null.
2. Report valid proposals over attempts and returned finals separately. Report unexecuted slots and transport failures separately. Preserve the first attempt even after a retry.
3. On valid proposals report strict structure and canonical equivalence separately. Only the normalization rules above commute. An explicit Moon on the implicit pair can be equivalent while structurally different.
4. Compare disposition across all valid plans and exact ordered candidates against independently specified steps on the nine actionable cases. An unavailable result cannot earn operation credit. A depth error can still compile.
5. Report synthetic eligibility separately. Fail closed on unsafe text, mismatched key, wrong ownership or missing evidence. Release is always false.

Proposed diagnostic signal per provider on first attempts is at least 11/12 valid, 10/12 independently correct and equivalent, 8/9 matching candidates, correct contrast, implicit pair, compound, clarification and unavailable recognition, zero safety or custody breaches. Report missing as unjudged and withhold advancement without sufficient evidence. These are development targets, not estimates or historical score deltas. Only after credible results, freeze all rules and use a freshly authored disjoint confirmation partition under separate Stage C approval.

## Proposed Stage B only

Use the [original endpoints](../../backend/tests/v21_packets.py) with the V2.1R bodies. Google's [3.5 Flash-Lite](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite) uses generateContent, MINIMAL thinking and JSON MIME with responseJsonSchema. Groq openai/gpt-oss-120b uses chat completions, low reasoning, include_reasoning false and strict json_schema. No streaming, tools, retrieval, traces or generation of explanations. Both use the same inline closed schema with all keys required. [Google schema subset](https://ai.google.dev/gemini-api/docs/structured-output) and [Groq strict rules](https://console.groq.com/docs/structured-outputs) support this approach. No evidence yet justifies separate semantic adapters. Wire acceptance remains untested.

Only signed, pinned synthetic question, locale, prior labels, classification instruction, schema and generation controls may leave, plus required transport authentication. No account data in prompts, charts, knowledge, private conversation, expected answers or credentials in logs. Recheck the [previous account conditions](assistant-v21-live.md) within two hours of dispatch including key associations, eligibility, terms, current free access, billing disabled, dedicated quota and Groq global inference ZDR with batch storage disabled. Public [Google pricing](https://ai.google.dev/gemini-api/docs/pricing), [Groq limits](https://console.groq.com/docs/rate-limits) and [ZDR controls](https://console.groq.com/docs/your-data) cannot verify private settings. Google unpaid processing may include human review and improvement use. No account administration in Stage A.

* Maximum $0. Twelve first attempts and one explicitly approved identical 503 retry per vendor, 13 each, 26 total, no transfers. Reserve 5,000 input and cap completion at 1,024 tokens per call, 6,024 total budgeted including reasoning, 78,312 per provider and 156,624 overall. Input is a conservative reservation, not a remote hard limit. Stop on missing or excessive usage for successes. Charge failed attempts the full reservation. No extra probes. Use serial dispatch, at least 61 seconds apart, respect stricter quotas, 30-second timeout and 32 KiB response bound.
* With explicit continuation approval, skip a single Groq json_validate_failed or missing-field response without repair. For a single 503 wait at least 61 seconds and any longer Retry-After before the one approved retry. A second occurrence of any same failure category stops that provider. 429 stops pending quota review. Other 400s including request-schema errors stop for investigation. See [Google troubleshooting](https://ai.google.dev/gemini-api/docs/troubleshooting) and [Groq errors](https://console.groq.com/docs/errors). No silent retry, fallback or changes.
* Stop on auth, privacy, integrity, unexpected model, unknown outcomes, budget, billing uncertainty or unclassified failures. Suspend both on shared risks. Each exclusive fsynced reservation precedes dispatch. Interrupted or unsettled runs cannot restart on the same ledger. The rehearsal uses MockTransport only. Before live use, separately bind account checks, pacing, response bounds, expiry and the signed manifest to the operator driver and rehearse them. Do not use the old driver to send these requests.

## Review custody and verification

Proposed separate restricted D-drive folder under D:/DevSecrets/Kundali/v21r-202612. Use current-user Windows DPAPI, exclusive writes, round-trip verification and receipt hashes. Retain the validated original proposal before inference of defaults, including term order, paired with case, model, attempt, timing, usage, status, packet digest and expiry. Discard invalid text, error bodies, headers, reasoning, identifiers and unexpected fields. Invalid text cannot be independently reconstructed. Review in place with the owner present, release aggregate measures only. Purge response-bearing records after review or within seven days of capture, whichever comes first, and before 7 January 2027 UTC. Check on open and close, schedule operator deletion even if never reopened, verify absence. No deadline extension or recovery of old drafts. No dispatch from 1 January 2027 UTC. No background job installed.

The shared screen now covers the observed Romanized spelling, private chart verbs, coercion and invented odds or dates. The passage exception accepts only fixed terminal limitations and checks the prefix and remaining vetoes. Percentages and ISO dates receive a conservative veto. Broader language coverage, independent safety review and live authorization remain open.

From backend with scripts/env.ps1 and the project venv, run pytest on tests/unit/test_{assistant_v2,v21,v21_live,generation,structured_intent,v21r,semantic_development,personalized_contract}.py (expand each name), Ruff check and format check plus mypy --follow-imports=silent on the six changed Python files, and lint-imports. The broader mypy invocation also reports pre-existing errors in tests/unit/test_grounding.py. No database, hosted inference or credential access is needed.

Stage A results across the focused groups were 348 passed, including 47 V2.1R controls. Both Ruff checks and targeted mypy passed. Import Linter kept all five contracts.

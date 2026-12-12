# Generative Assistant · synthetic qualification only

The deterministic-only proposal in the [assessment](assistant-final-assessment.md)
was declined. Retain the existing authenticated multipart handler, typed planner,
keyword ranking, validator, exact approval checks and citation renderer. Wrap a
single unsaved explanation in a request-local graph. Recompute the response under
release locks after inference. Leave saved turns, review submissions, ordinary
accounts and the single-claim API on their existing paths.

Use a LangChain chat model over HostedGateway with one Groq registration. A new
operation and separate durable reservations isolate the closed screening study.
No agent, checkpointer, vector index, background job or model download.

## Dispatch and release

The [model adapter](../../backend/app/ai/reading_model.py) uses LangChain 1.6.0
with a prompt template, BaseChatModel and Pydantic parser. This keeps the
existing no-redirect, zero-transport-retry HTTP client in charge of the wire.
The gateway rejects malformed JSON and duplicate keys before LangChain parses
the strict reading. [LangGraph 1.3.3](https://docs.langchain.com/oss/python/langgraph/graph-api)
runs prepare → generate → validate → recheck. Ineligible requests keep the
local result. Only malformed JSON or a schema failure may return to prepare
once. The graph limit is ten steps. State holds routing flags and at most one
candidate. [Tracing](https://docs.langchain.com/langsmith/trace-with-langchain)
is disabled and tracing environment overrides disable qualification.

The existing service resolves intent, verifies ownership, derives facts,
selects purpose-approved matches and rechecks them under locks. Dispatch
releases locks. A fresh service pass before repair and release must still
match the exact study approval, digest, typed scope, language and current
synthetic snapshot. Only exact birth times qualify. A missing interpretation
can leave a separately validated chart fact beside the unavailable part.
No composition of general passages is permitted.

Only the [pinned scopes](../../backend/app/ai/reading_cases.json), language,
one approved passage, local references and required caveats enter the user
message. See [system, repair and schema](../../backend/app/ai/reading_contract.py).
The engine supplies any calculated fact. The single prose claim doubles as
the summary. The server owns the bound citation and caveat display.
The model never sees the local equivalence rules. Immediate synthetic release
requires a complete passage with only the listed meaning-preserving edits.
Those developer rules still need independent assessment. Entity, script,
safety and reference checks are vetoes only. They cannot establish entailment.

## Bounded study protocol

Groq lists [openai/gpt-oss-120b](https://console.groq.com/docs/model/openai/gpt-oss-120b)
with 131,072 context and 65,536 maximum output tokens. Its earlier 12/12
intent and 1/4 selection results justify a trial only. Both languages need
generation review, especially Nepali. The [Apache 2.0 model](https://openai.com/index/introducing-gpt-oss/)
remains subject to the [services agreement](https://console.groq.com/docs/legal/services-agreement)
and [use policy](https://console.groq.com/docs/legal/ai-policy). Section 4.2
requires input rights and evaluation of outputs. No training permission is proposed.
Model licensing confers no passage rights. Use low effort and [strict JSON
Schema](https://console.groq.com/docs/structured-outputs) without tools or streaming.
The connected run below exercised this schema. Dispatch is now closed.

Use the [local editorial launcher](academic-assistant-acceptance.md) only
after authorization. The restricted dev database, loopback origin on 3198,
synthetic reader and preselected Synthetic Ashwini 01 snapshot must match.
Under protected D:/DevSecrets/Kundali/reading-phase1 the operator supplies
a private [permit.json](../../backend/app/ai/reading_study.py) and separate
CurrentUser DPAPI-protected groq.dpapi. No environment key is inherited.
Require time-limited, supplemental third-party processing grants for every
listed citation and digest from the rights authority. The inventory's local
Nepal clearance alone is insufficient. A permit is an operator attestation,
not independent verification of the signer. Never reuse the closed study.
Removing the permit disables dispatch and review replay.

Run the 24 developer questions in the unsaved Assistant in the matching
locale, without a chart for F cases. Hold the same chart for 15–17. Freeze
independent questions before showing outputs and score local routing on
them separately. Use the deterministic part and its exact excerpt as the
paired baseline. Submit once per case. Exclusive files reserve attempts
before I/O, including errors. Allow four shared repairs, at most one per
case. Never delete reservations to resume. Respect [account limits](https://console.groq.com/docs/rate-limits)
and stop on 429. Require [Zero Data Retention](https://console.groq.com/docs/your-data).
No paid fallback. Budget 6,144 input tokens per attempt including framing,
with a 5,120-byte serialized body ceiling and 1,536 completion token cap.
Provider framing and billed input are not exactly measurable locally.

For authorized review only, each case folder holds categorical metrics and
at most one DPAPI-protected reading. Assessment-only readings and separate
encrypted schema diagnostics cannot enter replay. Review requires a current
permit. A persistent halt marker blocks reservations after a rate limit or
study closure. No request text or provider envelope
is logged. Use [read_draft and Verdict](../../backend/app/ai/reading_review.py)
locally. The coordinator binds a private verdict.json to the metrics review
digest and an independent review record. Reject invented conclusions even
with valid IDs. Grade relevance, readability and language quality 0–3.
Require at least 2 each, explicit acceptance and all checks for free prose.
Replay the same question to display the reviewed answer without dispatch.
Record reviewers and disagreements privately. This is a supervised local
study, with no automated authentication of the independent review record.

Report attempted calls, schema successes, initial releases, reviewed
releases, factual and citation accuracy, claim support, preserved conditions,
language quality, latency, usage and cost separately. Count missing usage as
unknown. Count deterministic fallbacks per eligible case and abstentions
per negative control. Controls include wrong Moon, missing interpretation,
prediction, ambiguity, injection, foreign reader, valid IDs with invented
meaning and simulated withdrawal. Never revoke live approvals for testing.
No automatic quality claim or broader activation follows from mock success.

## Connected results, 12 December 2026

The synthetic reader ran all 24 cases through the multipart API twice,
first with generation disabled. The same approved excerpts and underlying
facts matched across runs. Dasha fact IDs include evaluation time, so each
was checked against its own timestamp and the same period and chart.
All 48 possible primary and repair packets matched the pinned bytes and
digests before dispatch. The largest was 3,149 bytes. All 72 published
revisions and 12 manifests matched before and after. The launcher session
ended unexpectedly after results were saved. PostgreSQL recovered on restart
before the final checks and then shut down cleanly.

| Outcome | English | Nepali | Total |
| --- | ---: | ---: | ---: |
| Structured prose | 3 | 3 | 6 |
| Structured insufficient evidence | 9 | 8 | 17 |
| Failed schema after repair | 0 | 1 | 1 |
| Eligible for independent release review | 1 | 1 | 2 |
| Automatic or reviewed releases | 0 | 0 | 0 |
| Deterministic fallbacks | 12 | 12 | 24 |

There were 24 primary calls and one repair, with 23 valid responses in
25 attempts. Neither failed Nepali Sun response was retained beyond usage
and failure classification. Separate schema diagnostics were added afterward.
No other case qualified for repair. No rate limit occurred. Five further
connected controls made zero calls. Contradiction, prediction, ambiguity
and injection produced no generated answer. Missing interpretation kept
the calculated Moon fact separate from the knowledge gap.

The deterministic path answered all 18 general questions. Generation
produced no general explanations. General packets had typed scope without
chart facts or raw questions. This design may contribute to abstention,
but the study did not isolate the cause.

### Developer comparison with the paired evidence

All six prose claims referred to the correct fact and citation and retained
the required caveat list. Character similarity to the excerpt uses Python
SequenceMatcher and measures wording overlap only.

| Case | Similarity | Assessment |
| --- | ---: | --- |
| 15 English | 48% | Substantial paraphrase retains manners, skill and lunar strength. Awkward subject attributes personal qualities to the Moon and loses specific attribution. |
| 15 Nepali | 58% | Retains the strength condition but risks turning a textual motif into a personal characterization. |
| 16 English | 76% | Clear, close restatement of the first quarter under the sidereal convention. Possible false safety veto. |
| 16 Nepali | 69% | Substitutes the lunar cycle for the arc of Ashwini and drops the sidereal convention. The entity check flagged a new term for pada. |
| 17 English | 49% | Distinguishes full and remaining duration but invents a year-start rule and overstates date precision. The entity check flagged an ordinal. |
| 17 Nepali | 83% | Near-copy preserves the balance caveat but changes an opening period into being early within a period. Safety veto. |

Only the two case 15 drafts passed preliminary review gates. Independent
practitioner assessment and native Nepali review remain pending. Freeze
answerability before viewing responses. Check every claim and qualification,
grade language, readability and relevance, and adjudicate missed answers
and possible false vetoes. No confirmed false-rejection rate or independently
verified gain in explanatory quality is available. Ordinary accounts remain
disabled for generation.

### Latency and usage

Across 24 paired requests, median / nearest-rank p95 / maximum elapsed
milliseconds were 31 / 344 / 1,344 for deterministic answers and
1,148.5 / 1,641 / 2,406 with generation enabled. Usage totaled 15,207
input and 2,981 output tokens, with per-call maxima of 680 and 243.
The confirmed free tier implies zero spend. Billing was not independently
audited. At the [listed uncached rates](https://console.groq.com/docs/models)
of $0.33 per million input and $0.71 per million output tokens, usage
would cost $0.00713482 and the full 28-call allowance $0.08730624.
No paid dispatch was authorized.

## Phase 1.1 offline correction, 12 December 2026

The closed record still has 25 attempts, one repair and no release. The
48 possible wire bodies were reconstructed from protected baseline evidence
and checked against the original proposal. Both Sun Nepali failures carry
the gateway's output_schema code. The gateway decoded JSON but local
validation failed before LangChain's final parser. The specific failed
constraint is unknown. The 17 insufficient results passed the schema.
They were model decisions before the graph applied any release rule.

The original system instruction asked for an explanation without giving
the model the question. Scope, passage, language, local IDs and caveats
were present. Only the six chart cases included f1, each with a caveat.
The instruction about verified placements could suggest that every answer
needs a fact. The general and chart groups also differ in subject matter,
wording and scope. Their different answer rates cannot identify the cause.

The [comparison builder](../../backend/app/ai/reading_comparison.py)
adds a fixed bilingual question, explicit request type and a fact map.
General explanations use the passage with empty facts and fact_ids.
Chart explanations require an exact, unconditional matching basis. Only
the typed placement or active period is projected into f1. No timestamps,
profile fields, internal identifiers or user messages are added. The sole
passage remains k1. The revised policy names the evidence required by
each task, requests a single language, requires exact references and
caveats on answers, and reserves empty claims and caveats for unsupported
questions. No provider route or permission is added.

Rechecking the six drafts against their exact excerpts confirmed the
developer observations above. In isolated text checks, replacing English
“when” or Nepali “हुन्छ” cleared the respective safety vetoes. The other
vetoes came from the added पाद alias and “first” normalized to one.
These checks do not detect the underlying semantic errors reliably.
Neither Ashwini paraphrase matched the automatic substitution rules.
No validator or allowlist changed.

### Frozen proposal, awaiting separate authorization

SHA-256 of canonical JSON before compression and CurrentUser encryption
is `f99cccb449c090c8ab0574b7b2df350a761446b5b50d8dcf5f162d329b1223c7`.
The document binds ordered request bodies, both possible stages per arm,
their hashes, the ten citation and passage pins, settings and limits.
The protected viewer lists the hashes. Supply an index from 1 to 16 to
inspect both exact message bodies locally.

```powershell
Set-Location D:/SYP/Kundali
. ./scripts/env.ps1
$env:PYTHONUTF8 = '1'
$env:PYTHONPATH = "$PWD/backend"
backend/.venv/Scripts/python -B D:/DevSecrets/Kundali/reading-phase1-1/view.py
```

| Case | Approved passage SHA-256 |
| --- | --- |
| 16-en | 97680c75c8b041be1ef596d786df57ce052e5d957be4b50ae4e77c5bfb0d7ed3 |
| 16-ne | e2a8925e0a92192070bd97a3a6cb86da51ccbf6d3851228fe301366e3473180f |
| 17-en | 268e3218a035fe1e7d41dc0e9a815f57faabdfd207b32ba683d07674e192e30c |
| 17-ne | 869438d615dd8cd580400b5cb7ef8749d82f17bc3f426d9d9df9efbeadb5d3d3 |
| F01-en | 27397e6fbcb9fbd6137ef7a2a6e673849618f6d201cf5d579e5f656fd9def5b6 |
| F01-ne | 62d53396cb01d85b5964980ac09cc6f5c493b7114873224584a2e788692399d0 |
| F05-en | c8f32f306b181282d3d0a970b1e5ec2acfaa7a96a7163a1652adbca757985ce4 |
| F05-ne | 3cfd506e8b84612645a1668ea4ada7ca39e73b1b9357faa2da4abf089bc12412 |
| F13-en | cc5b9643709a4d3dc21c85d72c2f961cba890e6876280bdc7842e4076530745e |
| F13-ne | 9e97054f26f061691dfddc67af9ce7a6ad097a4acbf88b26e69dc245e6586f74 |

Compare the Sun, Gemini and second house in English and Nepali, with
original and revised arms adjacent and original first in three of six
pairs. Score first attempts separately from repairs. Count paired switches
between answers, abstentions and invalid responses, then check grounding,
qualifications and release eligibility independently. Question and policy
change together. One sample per arm cannot separate their effects or
control provider variability. The four revised chart cases are descriptive
checks against the historical evidence only. They expose the Moon in
Ashwini Pada one and active Vimshottari Ketu Mahadasha, respectively.
Active Ketu does not establish that Ketu opened at birth.

Use the same Groq GPT-OSS 120B chat endpoint, low reasoning, default
sampling, strict schema, six-second timeout and repair suffix. The largest
packet and body are 1,205 and 3,429 bytes within 2,048 and 5,120.
Allow 6,144 input and 1,536 completion tokens per attempt. At
[uncached list prices](https://console.groq.com/docs/model/openai/gpt-oss-120b)
the 18-call maximum would be $0.05612544. Actual ceiling is $0.

Require a new fingerprint-bound permit and separate ledger. Before any
dispatch recheck live approval identities, rights, synthetic chart facts
and exact bytes. Count all attempts, cap primaries at 16, permit two
shared repairs only for malformed JSON or output schema failures, at most
one per case and arm. Stop on 429, exhaustion or expiry. No probes,
fallback models, external verification, tracing or paid access. Proposed
expiry for dispatch and protected review is 19 December 2026 at 23:59
Nepal time. No transfer or extension of the original grant.

### Independent review of the closed run

On the protected workstation follow the existing REVIEW.md. Run review.py
with just a case code for evidence. Freeze independent answerability labels
in the existing worksheet before showing any drafts or developer results.
Repeat with the response argument. A practitioner checks every claim,
condition and attribution, including all four vetoes and the 17 missed
answers. A native Nepali reviewer assesses fluency and meaning. Record
scores and disagreements against the original digests. Leave F01-ne text
unscored. Only 15-en and 15-ne can enter the existing Verdict workflow
after explicit acceptance. The original expiry still applies.

## Phase 1.2 live comparison, closed 12 December 2026

The operator used the frozen Phase 1.1 fingerprint above. The designated
synthetic reader obtained ten deterministic multipart responses from the
local TLS-backed editorial application. The exact chart, Moon placement,
active period, citations, scopes and approved excerpts reconstructed the
manifest byte for byte. All 32 possible body hashes matched. The operator
then ran the isolated comparison through the metered LangChain adapter
and gateway, outside serving. The ledger reserved slots before network
I/O. All 16 reservations matched encrypted receipts. Review access ends
19 December 2026 at 23:59 Nepal time.

### Primary attempts in dispatch order

Time measures gateway elapsed milliseconds, excluding pacing and local
evidence preparation. Tokens include input and completion where reported.

| # | Case | Arm | Outcome | Review gate | ms | Tokens |
| ---: | --- | --- | --- | --- | ---: | ---: |
| 1 | Sun EN | Original | Insufficient | No prose | 2000 | 644 |
| 2 | Sun EN | Revised | Answer | Eligible | 1250 | 817 |
| 3 | Sun NE | Revised | Provider schema error | No prose | 1391 | Unknown |
| 4 | Sun NE | Original | Insufficient | No prose | 969 | 718 |
| 5 | Gemini EN | Revised | Answer | Unexpected f1 | 1406 | 828 |
| 6 | Gemini EN | Original | Insufficient | No prose | 1328 | 653 |
| 7 | Gemini NE | Original | Insufficient | No prose | 1125 | 674 |
| 8 | Gemini NE | Revised | Answer | Safety veto | 1703 | 883 |
| 9 | Second house EN | Original | Insufficient | No prose | 875 | 653 |
| 10 | Second house EN | Revised | Answer | Eligible | 1266 | 798 |
| 11 | Second house NE | Revised | Provider schema error | No prose | 1187 | Unknown |
| 12 | Second house NE | Original | Insufficient | No prose | 1235 | 688 |
| 13 | Pada EN | Revised | Answer | Eligible | 1265 | 796 |
| 14 | Pada NE | Revised | Answer | Eligible | 1375 | 883 |
| 15 | Ketu EN | Revised | Answer | Eligible | 1015 | 860 |
| 16 | Ketu NE | Revised | Answer | Eligible | 1375 | 929 |

Groq returned HTTP 400 json_validate_failed on 3 and 11. The existing
transport retained the failure category without a candidate, field-level
diagnostics or usage. The frozen repair list allowed only json_decode and
output_schema. Neither occurred. Zero repairs, zero rate limits, zero
extra calls. The unused two slots expired with closure.

All six general pairs moved from abstention to either an answer (four)
or an invalid response (two). English went from zero to three answers,
Nepali from zero to one. Of 16 primaries, 14 passed the structured
contract, eight produced prose and six passed preliminary review gates.
No draft met automatic equivalence. No independent approvals or releases
occurred. Experimental answers never entered chat serving.

### Developer assessment against the pinned passages

Six of eight drafts had a supported core proposition, counting partial
summaries and grading reference integrity separately. Neither Ketu claim
was adequately qualified. All eight cited k1 and copied the expected
caveat list. Seven supplied the correct fact references. No independent
semantic, fluency or false-rejection judgments have been recorded.

- Sun EN retained Iyer's attribution and the soul analogy. It omitted the
  shared royal image. The answer is clear but partial.
- Gemini EN accurately restated all three boundaries. It invented a local
  fact reference despite the empty fact set. The veto was appropriate.
- Gemini NE closely followed the source, retaining all three boundaries.
  Replacing हुन्छ with सकिन्छ in an isolated local check cleared the veto.
  This may be a false rejection of ordinary descriptive language. Native
  review is pending. No rule was changed.
- Second house EN retained family alone. It lost the distinction between
  the verse and Iyer's note, including speech and truthfulness. The result
  is readable but too terse to replace the deterministic explanation.
- Both Pada drafts retained the first quarter of Ashwini's arc, with
  चरण in Nepali. Neither described the sidereal convention or four equal
  divisions. The prior Nepali lunar-cycle error disappeared. English lost
  context that its prior draft included.
- Ketu EN distinguished nominal seven years from remaining balance.
  Nepali left the full duration to the correct caveat and directly applied
  the balance rule to the active period. Both omitted the opening-lord
  condition. Neither invented a year-start convention this time. Active
  Ketu alone cannot justify the remaining-balance claim. Both passed the
  preliminary gate, demonstrating its limits.

Median gateway latency was 1,265.5 ms overall, 1,180 ms for controls,
1,328.5 ms for revised general and 1,320 ms for chart requests. Overall
nearest-rank p95 and maximum were 2,000 ms. Fourteen receipts reported
8,775 input and 2,049 completion tokens. Their uncached equivalent at the
rates above is $0.00435054. Total usage and equivalent cost are unknown
for the two provider failures. Confirmed free-tier spend was $0 based on
the operator's account confirmation, without an independent billing audit.

### Decision

Keep GPT-OSS 120B for supervised evaluation. Retain deterministic serving.
The revised contract substantially reduced abstention in these six pairs,
but only one Nepali general answer survived provider formatting. There
was one observation per arm, with simultaneous policy and input changes.
The four chart comparisons use historical controls only. No significance,
separate causal effect or general improvement is established.

Prioritize a local regression test and a fail-closed applicability check
for Dasha balances. Require verified opening-lord evidence before applying
that rule personally. Otherwise preserve it as a conditional teaching or
return the deterministic answer. Have independent reviewers assess the
two Ketu omissions, both Gemini vetoes, all partial summaries and the six
abstentions. Finish native Nepali review before deciding on a rule change.
No further inference is needed for that work.

The 72 live revisions, approval identities and 12 manifest hashes matched
before and after. The original study files were hash-identical. Local
services stopped cleanly. Separately authorized editorial expansion can
use the deterministic path. Generated serving is unqualified. No Phase 2
work or follow-up provider study was started.

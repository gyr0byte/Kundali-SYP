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

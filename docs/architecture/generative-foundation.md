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

## One proposed study

Groq lists [openai/gpt-oss-120b](https://console.groq.com/docs/model/openai/gpt-oss-120b)
with 131,072 context and 65,536 maximum output tokens. Its earlier 12/12
intent and 1/4 selection results justify a trial only. Both languages need
generation review, especially Nepali. The [Apache 2.0 model](https://openai.com/index/introducing-gpt-oss/)
remains subject to the [services agreement](https://console.groq.com/docs/legal/services-agreement)
and [use policy](https://console.groq.com/docs/legal/ai-policy). Section 4.2
requires input rights and evaluation of outputs. No training permission is proposed.
Model licensing confers no passage rights. Use low effort and [strict JSON
Schema](https://console.groq.com/docs/structured-outputs) without tools or streaming.
Account access and live schema acceptance remain unverified.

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
at most one DPAPI-protected candidate. No request text or provider envelope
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

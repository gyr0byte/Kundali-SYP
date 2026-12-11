# Multi-provider selection gateway

## Serving and evaluation boundaries

Both public chat formats use server-local safety checks, canonical keyword
retrieval, `LocalSelector`, numeric validation, grounding, trusted rendering and
live authorization and publication checks. Public chat has no provider
parameter or gateway dependency. The import contract isolates it from the
gateway, hosted adapters and hybrid vector ranking.

The gateway qualifies one operation offline: numeric selection from
prevalidated general explanations. A synthetic harness can pass one
`GatewaySelection` into the existing `plan_response` or `generate_reading`
execution port. Exact display approval, reviewed explanation purpose,
applicable evidence, passage safety and general-only scope are checked
before gateway invocation. The planner uses one selection session across
the whole request. The orchestrator still owns output decoding, one
malformed-selection correction, grounding and deterministic fallback.
The direct in-process fake remains available for tests of that orchestrator.

| Implementation | Execution boundary |
| --- | --- |
| Deterministic local selector | Legacy and `parts-v1` public chat, including direct chart and Dasha facts |
| Injected synthetic providers such as `synthetic-one` and `synthetic-two` | Offline gateway tests using interchangeable HTTPX mock handlers. No network or credential path is registered. |
| Gemini Developer generation | Separate, existing checksum-pinned synthetic hosted pilot. It retains fixture permission checks, its scoped provider object and HTTP counter. |
| Gemini Developer and Vertex embeddings | Existing evaluation adapters with their own input and transport boundaries. They are outside selection and public chat. |
| Production hosted selection | Denied at admission. There is no qualified production capability. |

## Offline registration, permission and payload

Registration takes a unique canonical synthetic provider ID, model ID,
operation, execution scope, input class, versioned selection contract and an
optional exact HTTPX `MockTransport`. Registration can represent an
unavailable transport. It grants no permission. A synthetic permit must
match the provider, model and capability. The registry starts dormant and
requires explicit offline enablement. Unsupported operations and any local,
hosted pilot, production-hosted or private-chart gateway invocation are
rejected before dispatch. The established hosted pilot uses its own gate.

The gateway constructs a bounded `general-selection-v1` packet from explicit
primitives. It sends the locale, one to twelve sequentially numbered general
choices for one planet, sign, or house, and an optional fixed correction
code. It validates exact DTO types, nested field sets, and typed values. The
deadline stays in the control path. The transport sees a fixed
`selection.invalid` URL and JSON with no user or provider credentials.
Request data is capped at 2 KiB. The response must have an identity-encoded
JSON body within the existing selection decoder's byte bound.

Questions, passages, private placements and Dasha times, history, account
and snapshot IDs, editorial notes, credentials and database records are
outside the packet. A general typed concept can still reveal private
context when inferred from a chart or correlated with an account. The
gateway admits only the offline synthetic class. It has no production
outbound serializer or HTTP client. A historical hosted authorization cannot
be reused as a gateway permit.

## Offline dispatch, fallback and shutdown

One request receives two dispatch reservations total under an absolute
monotonic deadline of eight seconds by default. A reservation precedes entry
into the transport and is never refunded. Each entry makes one call to the
mock transport. A failover or correction spends a remaining reservation
under that same deadline. There is no transport retry, redirect, parallel
dispatch or retry of the same provider on operational failure. The numeric
decoder can request one correction bound to the same packet and the provider
that returned it. A failed correction withholds the plan.

| Outcome | Alternate provider | Deterministic fallback |
| --- | --- | --- |
| Known pre-connection failure, explicit unavailability, or rate or quota limit on an initial attempt | Next enabled and separately permitted provider with the same capability, if budget remains | Allowed after the operational paths are exhausted, over independently vetted evidence |
| Attempt budget exhausted | None | Allowed if a new clause has enough independently vetted local evidence |
| Timeout | None. Further provider dispatch is closed. | Allowed after an initial timeout, subject to local grounding |
| Caller cancellation or disable during an attempt | None for the affected attempt | Cancellation propagates. A disabled in-flight response is discarded. |
| Authentication or configuration failure, unsafe or unclassified outcome, or uncertain transport failure after possible dispatch | None | Withhold with the existing localized outcome |
| Safety refusal, unauthorized choice, bad envelope, output size or grounding failure | None. Only malformed numeric selection can receive the fixed correction. | Withhold |

For the offline transport contract, HTTP 429 maps to rate or quota
exhaustion, 500/502/503 to unavailability, 408/504 to timeout, 401/403/404 to
configuration or authentication, and 422 to safety refusal. Unknown status
codes and unexpected envelopes fail closed. These are the synthetic
transport conventions. A real adapter would need to map its own explicit
protocol and independently enforce phase and total deadlines and wire
attempt limits.

The caller stops waiting and requests task cancellation at deadline expiry.
A cancellation-resistant transport may finish later. That result is ignored
and the already spent reservation remains charged. Disabling a provider
prevents new attempts to it, including corrections or failovers. Gateway
shutdown prevents all new dispatches and is terminal for that instance.
Previously dispatched work may still run until its deadline or finish.
Controls are process-local and do not acknowledge remote shutdown or
recall already-sent data.

Diagnostics contain provider and model IDs, scope, operation, invocation
and reservation counts, actual transport entries, observed response headers,
dispatch phase, sanitized failure and elapsed duration. Numeric or grounding
failure and whether local fallback was used remain on the existing generation
result. A received HTTP response is separate from an accepted selection.
Mock transports supply no usage telemetry, so token and cost usage are
unknown and omitted. The historical pilot separately records reported usage
and labels its cost estimate. The gateway makes no monetary-cap guarantee
and stores no telemetry.

## Qualification and next stage

The historical Gemini pilot and local baseline both selected acceptable
options in 4/4 eligible cases and matched 7/7 expected dispositions. Median
accepted-response latency was 4.34 ms locally and 1,105.72 ms hosted. The
numbered options in a single general selection can expose identical
descriptors for different passages. The offline gateway qualifies execution
and isolation. The currently permitted inputs establish no useful model
advantage. A future evidence selector would need a precise approved question
scope and distinguishable candidate meaning, such as reviewed descriptions
or excerpts explicitly cleared for the proposed processing. Evaluate that
operation against canonical selection with independent English and Nepali
judgments of relevance, abstention, safety and entailment.

## Hosted academic dispatch

The local academic Assistant separately registers fixed Groq and Gemini REST
adapters against the exact synthetic manifest and a per-model operation
order. It reuses the two-reservation budget, typed failure handling and
bounded response decoder. Each operation gets six seconds covering both
attempts. The dispatch ledger counts reservations across restarts and across
the CLI and demo.

HTTP 429 applies provider-wide cooldown using Retry-After with a 60-second
floor, so another model from the throttled provider cannot take the remaining
attempt. Known 5xx availability failures cool down the affected model for
15 seconds. A 404 retires that model for the process. Pre-connection errors,
retirement and unusable structured syntax may advance to the next eligible
model. A 401 or 403 disables the provider for the process and ends the
operation. Safety refusals, grounding violations, redirects, uncertain
transport failures and expired deadlines are terminal. The Assistant may
render its independently grounded baseline or abstain.

The private Admin view shows model readiness, categorized counters and
remaining dispatch allowance. The synthetic report contains model IDs,
operation, elapsed time, categorized outcomes and reported token counts.
Prompts, provider response bodies and credentials are excluded from both.
See the [exact approval scope and operator commands](ai-evaluation-methodology.md#hosted-assistant-academic-demonstration).

Production activation also requires approved provider and model identity,
purpose, source-processing rights, an exact input allowlist and output
contract, region and retention and deletion terms, independent quality and
latency evidence, resource limits, live authorization and evidence checks,
and explicit operator approval. Human explanation review of the nine
published passages remains pending. Real-vector ranking qualification is
a separate decision. [Safety and selection](safety-and-generation.md#controlled-hybrid-execution) ·
[Pinned hosted pilot](gemini-generation-pilot.md) ·
[Vector qualification](knowledge-retrieval-evaluation.md#hybrid-qualification-protocol)

For persistent access-scoped conversations, define owner-only storage and
recheck account, profile, snapshot and evidence access on each turn and
before release. Preserve per-claim provenance and handle withdrawn sources,
chart changes and consent changes explicitly. Set retention, export and
erasure rules before storing transcripts. Start with bounded server-local
context, idempotent writes and concurrency tests for cross-account access,
deletion and revocation. Keep stored histories outside provider payloads.
[Account privacy](privacy.md) · [Chat release](grounded-chat-api.md#opt-in-compound-response)

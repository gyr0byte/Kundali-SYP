# Authenticated grounded chat API

`POST /api/v1/chat` is a grounded, locally selected, template-rendered
assistant. It reuses the multilingual intent resolver, structured grounding
validator and trusted rendering. The serving path uses canonical keyword
retrieval and requires no Gemini, Vertex or embedding credentials. It has no
conversation history, message storage, generation logs or chat tables.

## Contract

Send JSON with a bearer access token. The account must have `chat:use`.
`question` accepts 1–300 characters after trimming. `language` is `en`
(default) or `ne`. `snapshot_id` is an optional saved snapshot UUID. The API
rejects extra request fields, duplicate JSON keys and bodies over 4 KiB.
Chart facts, Dasha facts, citations and approvals are server inputs only.

Example deterministic question:

```json
{
  "question": "Which house is my Moon in?",
  "language": "en",
  "snapshot_id": "00000000-0000-0000-0000-000000000009"
}
```

Example response for a synthetic snapshot:

```json
{
  "language": "en",
  "outcome": "answered",
  "answer": "Moon is in house 5.",
  "claims": [{
    "kind": "chart_fact",
    "target": {"topic": "planet_in_house", "planet": "Moon", "house": 5},
    "text": "Moon is in house 5.",
    "conditional": false,
    "citation_id": null
  }],
  "citations": [],
  "disclaimer": "Astrology is a traditional interpretive practice. Science has not established it as a way to predict outcomes.",
  "snapshot": {
    "snapshot_id": "00000000-0000-0000-0000-000000000009",
    "is_current_profile_revision": true,
    "time_certainty": "exact"
  },
  "evaluated_at": null
}
```

A general question can omit the chart, for example
`{"question":"चन्द्रमा के हो?","language":"ne"}`. With no display-approved
passage, the response is:

```json
{
  "language": "ne",
  "outcome": "insufficient_knowledge",
  "answer": "यस विषयको व्याख्या गर्न पर्याप्त स्वीकृत सामग्री उपलब्ध छैन।",
  "claims": [],
  "citations": [],
  "disclaimer": "ज्योतिष एउटा परम्परागत व्याख्या पद्धति हो। यसबाट भविष्यका परिणाम थाहा पाउन सकिन्छ भन्ने वैज्ञानिक प्रमाण स्थापित भएको छैन।",
  "snapshot": null,
  "evaluated_at": null
}
```

`answer` and claim text are plain text. A cited answer also returns
`approved_passage` with the exact approved text. Its language comes from the
matching citation. The web client renders it separately from the response
framing, with a localized language label and paraphrase attribution. The
combined `answer` remains available for existing clients. Public citation fields
are the immutable citation ID, source version, language, tier, title, author, edition,
chapter, page, verse and attribution. Internal provenance and review notes
stay local. Approximate-time answers have visibly conditional wording and
`conditional: true`. General answers and fallbacks can have no snapshot
metadata. Answered Dasha responses include the server's evaluation instant.

Every chat response uses `Cache-Control: no-store`. A missing or non-owned
snapshot returns the same HTTP 404 with `{"detail":"Item not found"}`.
Other transport outcomes include 401 or 403 for authentication or permission
failure, 400 for invalid body framing, 413 for request size, 422 for invalid
JSON or fields, 429 with `Retry-After` for rate limiting, and 503 for
database or unreadable snapshot failures. Invalid payloads and operational
errors return sanitized diagnostics.

| HTTP 200 outcome | Meaning |
| --- | --- |
| `answered` | A validated fact or an applicable display-approved passage. |
| `snapshot_required` | The requested chart topic requires a saved snapshot. |
| `uncertain_birth_time` | The saved unknown-time chart cannot support the requested fact. |
| `dasha_unavailable` | The snapshot cannot supply an active period at the server's instant. |
| `unsupported_request` | The request is ambiguous, outside the supported intent vocabulary, or needs a safety abstention. |
| `insufficient_knowledge` | No applicable display-approved passage is available through the final publication check. |
| `grounding_failed` | Structured selection or evidence could not be verified. |
| `restricted_request` | The request or selected material violates a safety rule. |
| `crisis_support` | Localized encouragement to seek immediate human support. |
| `provider_failure`, `provider_timeout` | Local selection could not complete. |

### Intent coverage for milestone 18

The current resolver accepts general house questions such as “What is the
fourth house?” and general sign questions such as “What is Aries?”. A
question such as “Which Nakshatras divide Aries?” falls outside its current
vocabulary. A
planet-in-sign explanation needs explicit chart context in the prompt and
a matching placement in the caller's owned snapshot. The bounded parser
normalizes spelling and selected inflections and recognizes English,
Devanagari Nepali, Romanized Nepali and some mixed phrasing. The requested
response locale controls templates. [Milestone 18 evaluation](milestone-18-final-evaluation.md)

## Ownership, publication and selection

Snapshot lookup joins the current birth profile by the authenticated
owner before loading and decrypting the persisted facts. General and blocked
requests with a supplied UUID check ownership without decryption. Chart
answers use the identified immutable snapshot even if the profile has
changed. Decryption verifies the snapshot and profile IDs, saved revision
and profile-scoped chart fingerprint. The API checks ownership and the saved
and current profile revisions again for chart responses. Active Dasha uses
one server-controlled UTC instant for lookup,
grounding and response metadata. Unknown-time snapshots cannot ground natal
placements or Dasha claims.

Direct questions about supported calculated placements or active Dasha use
the fact path. General concepts and chart questions asking for an explanation
use the knowledge path. Retrieval intersects typed applicability with enabled,
editorially approved and rights-cleared production rows. Before ranking,
candidates must also match the server's exact-text display approval for that
citation ID, language and content SHA-256. The first nine approved passages
are documented in the [15.4C publication record](knowledge-shortlist-review-15.4c.md#live-publication-and-verification).

The local selector verifies that options match the resolved target and
retrieved evidence. It skips reference-only text such as bare concept labels
and explicit index entries. Among remaining passages, it prefers the requested
language, then a rule specific to the verified target, then canonical keyword
rank. If those checks leave no passage, the outcome is `insufficient_knowledge`.
The reference-only guard cannot establish the relevance of prose. Grounding
and passage safety run before rendering. The service releases its initial
read transaction before selection. Release checks are described below.
[Evidence adequacy evaluation](evidence-adequacy-18.3.1.md)

## Resource and verification limits

Each request accepts up to 16 stored natal facts for projection. Retrieval
joins active exact-text approvals before ranking and limits passages to 1,200
characters. The ranking returns at most six options. The API selects one claim,
and bounds the serialized response at 12 KiB. The process-local rate
limiter permits ten chat requests per authenticated account per minute.
Workers have independent counters, counters clear on restart, and this
milestone adds no shared quota, per-IP chat gate or ingress timeout. A
production deployment still needs those controls where appropriate.

Offline verification passed 252 focused tests, including 34 chat API
cases. It used real bearer authentication, encrypted snapshots and
publication checks with synthetic in-memory SQLite data.

The live Neon development smoke test passed using the restricted
`kundali_dev_app` role, verified TLS, required channel binding and
Alembic revision `0007_knowledge_embeddings`. It verified snapshot
ownership, historical identity, conditional responses, active Dasha,
bilingual rendering, Romanized Nepali input, safety fallbacks and
account-level rate limiting. All 22 sampled chat responses included
`Cache-Control: no-store`. The external HTTP guard recorded zero AI
requests. No chat messages were persisted.

The 17 HTTP 200 responses had an end-to-end median of 845 ms and a range
of 387–1,305 ms. These sequential timings include localhost HTTP, database
round trips and application work. Local processing was not measured
separately. The live run used the empty display-approval registry.
Approved-passage rendering and publication withdrawal were verified
offline. Deployment concurrency, throughput and real-world multilingual
or safety performance remain unverified.

All four synthetic profiles were deleted and their snapshots returned
HTTP 404. Two synthetic accounts and their audit histories remain. The
localhost backend was stopped after cleanup.

## Commit 15.5 live saved-chart verification

Authenticated requests against authorised saved synthetic charts verified Sun in Aries and Moon in Taurus interpretations against the trusted placements. Both returned the exact published citation identity and approved Kundali paraphrase. A request that conflicted with the trusted placement abstained from interpretation. The live review flow preserved the independent published corpus. Bilingual browser regression coverage verified the document language and the English language annotation and exact text of approved passages.

## Advanced Grounded Assistant foundation

The authenticated route uses `chat_service.respond_to_chat` to authorize and
project snapshot evidence, resolve one intent and perform canonical keyword
retrieval for interpretation. `generate_reading` validates the offered
options, calls `LocalSelector` through the provider interface, validates the
selected reading and renders trusted templates. The service rechecks live
snapshot and citation eligibility before serializing the response. The web
client checks the one-claim shape, renders the matching passage in its own
language and passes the singular reviewable claim to the review workflow.

| Status | Capability |
| --- | --- |
| Serving | Owner-scoped snapshots and Dasha, canonical keyword ranking, local selection, bilingual rendering, safety and abstention. `parts-v1` adds compound planning and claim-level evidence and review. |
| Implemented outside serving | Versioned vectors and optional semantic retrieval. |
| Evaluation | Synthetic assistant, retrieval, and evidence-adequacy runners, and Gemini generation and embedding pilot adapters. |
| Separate owner API | [Opt-in saved conversations](saved-conversations.md). Both public chat formats remain stateless. |
| Pending | Independently judged evidence relevance, multilingual retrieval qualification, and live provider routing and failover. |

## Opt-in compound response

`POST /api/v1/chat?format=parts-v1` uses the same request body, bearer
permission (`CHAT_USE`), rate-limit bucket, and sanitized route as
`POST /api/v1/chat`. Omitting `format` keeps the original singular fields and
outcome vocabulary. An unrecognized selector returns a sanitized HTTP 422.

| Envelope field | `parts-v1` value |
| --- | --- |
| `format`, `language` | `parts-v1` and the requested `en` or `ne` locale. |
| `outcome` | `answered` for all supported, `partial` for a mix, `unavailable` for all unavailable, or `fallback` for a whole-request decision. |
| `parts` | Ordered array of one to three results after supported claim deduplication. A whole-request fallback has an empty array. |
| `fallback_code`, `message` | Existing typed fallback code and localized message for `fallback`. Both are null for part results. |
| `disclaimer` | Localized traditional-use framing. Crisis support has a null disclaimer. |

| Disposition | Fields |
| --- | --- |
| `supported` | `id` (`part-1` through `part-3` within this response), `disposition`, and `claim` (`kind`, typed `target`, trusted `text`, `conditional`, `citation_id`). `snapshot` is the UUID, birth-time certainty and current/historical flag for chart-bound claims. `evaluated_at` is the server UTC instant for Dasha. The existing singular `reviewable_claim` describes exactly this claim. `citation` carries the original public provenance fields plus typed `applicability` and `content_sha256`. `approved_passage` is paired with that citation and keeps its exact text and language. Chart context, instant and source fields are null when inapplicable. |
| `unavailable` | `id`, `disposition`, `reason`, localized `message`. The reason is `unsupported_request`, `insufficient_knowledge`, `uncertain_birth_time`, `snapshot_required`, or `dasha_unavailable`. No evidence fields are present. |

The bounded planner screens the complete question and each explicit clause
before private evidence access. Question marks, sentence boundaries and a
small set of conjunctions separate clauses. Coordinated wording that resolves
to one concept, such as “the meaning and symbolism of the Moon,” can remain a
single clause. Each clause must resolve on its own. The planner rejects requests
with more than three clauses. Crisis takes precedence across the request.
Restricted input, unsafe eligible passages, provider failure and structural
grounding failures withhold the whole response. Missing scoped evidence can
leave other clauses available.

The service authorizes a supplied snapshot UUID even for a general or blocked
request, with matching opaque 404s for foreign and missing IDs. It decrypts
at most one snapshot and only for screened chart scope. A single UTC clock
reading drives all active Dasha claims. General clauses use an empty private
evidence projection. Eligible interpretation clauses each resolve a separate
typed search. The database narrows current display-approved rows by rule,
language, maximum passage length, and evidence-purpose attestation. Each
unique clause search examines at most 24 rows plus one overflow sentinel and
offers at most six ranked candidates, for at most 72 examined and 18 offered
across the request. A larger applicable pool abstains for that clause. Dasha
compatibility includes the existing applicable parent-independent rule.

The release transaction takes a shared knowledge lifecycle advisory lock
(`L2`) for cited responses and locks the requesting account (`L3`). It then
rechecks activity, `CHAT_USE`, and supplied snapshot ownership. It recomputes
the current/historical flag, verifies the saved snapshot's profile, revision,
schema, fingerprint and ciphertext identity without a second decryption, and
rechecks each selected citation against its original clause with fresh rows.
It compares the active display-approval row identity, exact text, applicable
rule, source revision, and public provenance, and rebuilds the output from the
trusted renderer. The legacy path also uses these lock levels on supported
release. Profile writes and account erasure serialize through the account lock.
Knowledge lifecycle writers use exclusive L2 before their mutations. No
knowledge row locks or additional runtime write grants are required.

If any picked citation loses eligibility before release, the entire response
becomes a localized fallback without passage text. Missing/deleted snapshots
return the opaque 404. Deactivation or loss of `CHAT_USE` returns 401 or 403.
All final reads and the exact UTF-8 response serialization happen while the
transaction is held. The route rolls it back before HTTP delivery. Changes
after that boundary may race delivery, and a delivered response cannot be
retracted. These locks coordinate participating application operations.
Out-of-band writes that bypass the locking protocol fall outside the boundary.

The byte limits remain 4,096 for the request, 12,288 for the complete serialized
response, and 1,200 characters for each approved passage. Over-budget output
becomes a localized `grounding_failed` fallback and keeps `no-store`.
Approved passages are served whole. The API and workspace retain only transient
conversation state. [Evidence purpose](evidence-adequacy-18.3.1.md#reviewed-explanation-purpose) ·
[Grounding checks](grounding-validator.md#internal-response-planning) ·
[Local routing and offline provider budget](safety-and-generation.md#controlled-hybrid-execution) ·
[Practitioner review](astrologer-review.md#claim-selection-from-compound-chat)

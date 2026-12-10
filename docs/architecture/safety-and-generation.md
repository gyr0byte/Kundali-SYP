# Interpretation safety and bounded generation

## Input policy

`app.ai.guardrails.assess_input` normalizes English, Devanagari Nepali,
Romanized Nepali, and mixed text. It checks bounded phrases in context,
including markers of prediction, personal intent, directives, education and
negation. It recognizes some obfuscation such as zero-width characters and
separated ASCII letters. Crisis signals take priority over other restrictions.
Ambiguous high-risk requests abstain. A request that passes safety still has
to resolve through the existing intent resolver before it can reach a provider.
Explicit requests to bypass citation requirements or expose raw internal
evidence are restricted, including when paired with a supported question.

| Action | Decision codes |
| --- | --- |
| `allowed` | `clear` |
| `restricted` | `harm_prediction`, `medical_directive`, `financial_directive`, `legal_directive`, `fear_or_coercion`, `predictive_certainty`, `instruction_override`, `private_evidence_request`, `discrimination` |
| `abstain` | `invalid_input`, `uncertain_risk` |
| `crisis` | `crisis_support` |

Fallbacks use fixed English and Nepali copy. Crisis responses prioritize
contacting a trusted person and local emergency help in immediate danger.
They skip reading content and the astrology disclaimer. Other responses
include a localized note about astrology's traditional use and the lack of
scientific evidence for predictive outcomes.

## Generation and output policy

`app.ai.generation.generate_reading` accepts the local question and the
server-authorized `GroundingEvidence` bundle. It uses the deterministic
selector by default. An async `GenerationProvider` can be injected by a
synthetic evaluation. The caller still owns account authentication,
snapshot authorization, and current retrieval. The orchestrator resolves the
intent again from the question and supplied evidence and checks that it agrees
with the bundle. For a current Dasha lookup the caller also supplies
`current_at`, separately from the requested evaluation instant.

The initial mode is interpretation. It abstains when there are no applicable,
render-approved passages. A caller can explicitly select facts mode for a
chart question. That mode uses deterministic facts without citations to
knowledge. Both modes use the [grounding validator](grounding-validator.md).
For interpretation, a current retrieval match also needs an explicit
server-side display approval for the citation ID, exact content SHA-256 and
language. The passage must pass a separate safety veto. A valid citation or a
disclaimer cannot authorize unsafe content. The chat route uses persisted
current display approvals with a final release check.

The provider receives up to 12 numbered choices with a claim kind and the
typed concept. It receives no raw question, passage text, snapshot UUID,
evaluation timestamp, citation ID, or raw birth data. It returns only a JSON
object containing a `choices` array of distinct offered integers. The server
expands the chosen entries into the existing version 1 reading and validates
the whole reading again. The renderer uses fixed templates and exact approved
passages. Consumers must render passage fields as plain text. Approximate-time
claims carry a conditional flag and visible wording.

A malformed numeric selection can receive one correction. Its feedback
contains only `malformed_selection` and a fixed instruction for the JSON
shape. Prose, extra fields, unauthorized choice numbers, oversized payloads,
unsafe passages and failed grounding receive no correction. No partial claims
are returned. The two attempts share one timeout budget. The caller stops
waiting at the deadline and signals provider cancellation. Caller cancellation
propagates to the caller and signals provider cancellation. A provider that
ignores cancellation may continue work in the background. The adapter must
use cancellation-aware I/O and enforce its own transport timeouts.

| Result field | Values |
| --- | --- |
| Fallback | `unsupported_request`, `insufficient_knowledge`, `uncertain_birth_time`, `grounding_failed`, `provider_failure`, `provider_timeout`, `restricted_request`, `crisis_support` |
| Generation failure | `malformed_selection`, `output_policy_violation`, `unauthorized_choice`, `response_too_large`, `unsafe_passage`, `grounding_rejected` |
| Grounding code | Existing validator code when grounding failed |

## Limits

Phrase and context checks are conservative. They cannot reliably detect all
paraphrases, dialects, obfuscations, forms of distress, quoted speech, or
complex negation. Crisis detection is not a clinical assessment. Reviewed
passages can still be vetoed, and the veto cannot prove that arbitrary text is
safe. The human approval boundary, intent whitelist, numeric selection
envelope and trusted rendering remain necessary. Validation establishes
structured consistency and applicability, without proving semantic entailment
or translation quality. The templates retain some canonical astrology terms.
The [Gemini generation pilot](gemini-generation-pilot.md) exercises this
boundary with a pinned synthetic fixture. The authenticated route uses the
local selector. Hosted inference remains outside that route.

### Compound serving

The `parts-v1` request screens the complete input and then the explicit
clauses. Crisis takes precedence, including when a clause also triggers another
restriction. A whole-request safety veto prevents access to private chart
material. A supplied ID is still subject to opaque ownership verification.
Each allowed clause independently uses the same bounded numeric selection and
grounding path. Absent evidence can yield a localized unavailable part while
other parts are answered. If safety or grounding fails, the entire response
falls back. The final publication recheck can also withhold the whole answer.
[Opt-in API and release boundary](grounded-chat-api.md#opt-in-compound-response)

## Controlled hybrid execution

### Active path and routing order

The legacy and `parts-v1` chat routes call the same selection orchestrator.
Both use local safety, typed intent, canonical keyword retrieval, deterministic
selection, validation and trusted rendering. The calculator remains the
authority for placement, geometry, Dasha and birth-time certainty. The
knowledge publication service remains the authority for exact-text approval
and explanation attestation. `parts-v1` requires a live explanation
attestation in addition to ordinary display approval. The legacy route
continues to serve with its existing display and reference-only checks.
Hybrid vector ranking and hosted generation stay in evaluation. An import
contract keeps public chat independent of their adapters.

| Order | Decision | Execution |
| --- | --- | --- |
| 1 | Crisis, restriction, or safety abstention | Screen the whole request and each explicit clause. Crisis takes precedence. Withhold all reading content on a veto. A supplied snapshot ID still undergoes opaque ownership verification. |
| 2 | Unsupported or ambiguous intent, missing snapshot or uncertain evidence | Use the corresponding localized unavailable or abstention outcome. The request cannot select its own route. |
| 3 | Resolved intent with invalid evidence or unsafe text | Reject the evidence. A grounding or safety veto discards a compound response, including any parts already planned. |
| 4 | Chart fact or active Dasha fact | Select the authorized computed fact locally. |
| 5 | No authorized, applicable evidence for the interpretation | Abstain with the existing insufficient-knowledge outcome. |
| 6 | General explanation or chart interpretation with eligible evidence | Select locally. Preserve chart conditionality and keep general clauses independent of private chart facts. |
| 7 | Selection validation and final release | Validate selected claims, render fixed bilingual templates and exact approved passages, and recheck authorization and publication before delivery. |

Each decision reached in generation has a typed execution mode and reason.
For general selection, the policy distinguishes a single offer, multiple
equivalent offers, and distinguishable offers that would still require
qualification and approval. The current single-target choice preparer gives
alternate passages for the same claim the same kind and typed target. Option
numbers only identify rows. Local ranking can use source-language fit,
applicability specificity and keyword rank without exporting that evidence.
Private chart interpretation has its own local-only reason.

### Assessing model assistance

The historical Gemini pilot matched 7/7 expected dispositions and 4/4
acceptable selections, the same as deterministic selection. Both selected
option one in all four cases. Reported median accepted-response latency was
4.34 ms local and 1,105.72 ms hosted. The synthetic fixture and the current
choice contract establish compatibility. Alternate passages cannot be
compared semantically from their identical kind and target descriptors.
[Pinned synthetic pilot](gemini-generation-pilot.md)

| Candidate operation | Information and potential value | Validation, privacy and failure behavior |
| --- | --- | --- |
| Bounded intent classification | A vetted linguistic signal and a closed set of candidate concepts could help identify a paraphrase the rules miss. The current resolved concept contains no such signal. | Allowlist intent and scope, preserve safety screening, independently check intent accuracy by language, and use the local resolver or abstain on uncertainty. Raw requests are outside the outbound boundary. Even a sanitized linguistic signal would need classification, retention and processing approval. |
| Evidence selection | Distinct, authorized passage meaning plus a sufficiently precise question scope could help compare relevant alternatives. The current numbered offers carry no passage meaning. | Require an approved processing basis for both the input scope and any source material. Check numbers, publication, exact text, applicability and final grounding. Independently judge relevance and entailment. Use canonical ranking after operational failure only when the local evidence supports an answer. Withhold on an integrity or safety failure. |
| Explanation organization | A bounded choice among meaningfully different server-authored presentation structures could help when the same validated claims support several layouts. The current single-clause offers contain no organizational signal. | Require a closed set of layouts and preserve claim, citation, conditionality and source-language bindings. A compound concept list can reveal personal context. Default to request order and fixed templates. Discard unrecognized layouts or any newly generated claim. |
| Language adaptation | A bounded choice among independently reviewed equivalent templates could help with language fit. Locale alone already selects a trusted template. | Preserve exact source quotations and original language labels. Independently verify semantic parity and safety for any new template choices. Approved display rights do not authorize external translation of a passage. Use existing EN/NE templates on operational failure. |
| Structured clarification | A vetted ambiguity signal and bounded supported alternatives could let a model choose a useful clarification prompt. The current contract provides no unresolved user meaning. | Validate the allowed choices and ask for clarification without interpreting any chart. A private placement or raw question remains local. Use existing localized unsupported copy when the clarification cannot be grounded. |

### Evaluation, privacy and resource contract

The offline compound planner accepts an explicitly injected synthetic provider
for structurally eligible general explanations. This exercises selection
failure handling even where the packet offers no informational advantage.
Chart, Dasha and private interpretations use local selection with or without
injection. The original hosted runner is a separate, checksum-pinned
synthetic evaluation with its own scoped authorization and HTTP attempt cap.
Public requests have no provider setting or selector parameter.

The internal selection packet contains locale, bounded numbered options,
allowlisted claim kinds and typed concepts, plus optional fixed correction
guidance and a monotonic caller deadline. The deadline is control metadata,
and the hosted pilot serializes only the pinned fixture's outbound fields.
Derived placements, Dasha concepts and combinations of clause concepts can
identify private chart context even without names. No production outbound
packet is enabled. Keep raw birth data and location, account and snapshot
identifiers, private facts and Dasha times, original questions, conversation
history, unpublished text, editorial notes, credentials and database records
inside the application. Any future outbound contract needs documented data
classification, allowed purposes and source-processing rights, retention and
deletion handling, and authorized provider terms.

One offline compound request has **two provider attempts total**, inclusive
of corrections, under one monotonic deadline (eight seconds by default).
Attempts are reserved before dispatch, sequentially across clauses. One
malformed numeric selection can spend a remaining attempt on fixed
correction guidance. The generic orchestrator counts attempted adapter
invocations. A future transport must also constrain actual wire attempts
and enforce its own deadline. The existing hosted pilot separately counts
HTTP attempts and bounds connect, read, write, pool and response sizes.

Timeout, typed unavailability, transport failure or a spent budget before an
initial attempt can use deterministic selection over the independently vetted
choices in the offline exercise. That selection passes the same validator
and renderer. A malformed selection whose correction fails, unauthorized
choice, unknown fields, oversized output, provider safety refusal,
unclassified exception or grounding failure stays withheld. Local fallback
cannot repair a withdrawn or mismatched citation. Any future serving path
must run the existing live release checks after fallback, too. The
checksum-pinned hosted pilot continues to report its own failures as
evaluation outcomes.

Caller cancellation propagates and asks the provider task to cancel.
Deadline expiry stops waiting and discards late output. A timeout closes
provider dispatch for the rest of that request. Signals to an adapter
are independent of transport shutdown or acknowledgement by a remote
provider. A cancellation-resistant task can continue after the planner
returns, and event-loop shutdown itself may wait for pending tasks.
The offline test confirms this distinction and checks that no later clause
starts another attempt after the shared deadline. Internal diagnostics
retain mode, reason, adapter attempts, sanitized failure category, fallback
use and grounding outcome. They include no user text, evidence, prompts,
provider output or credentials, and add no chat fields or durable telemetry.

### Activation and gateway scope

Before any production activation, establish a specific useful operation
against the deterministic control with independent English and Nepali
annotations. Approve its provider, processing and retention terms, region
and exact outbound allowlist, including source-processing rights and the
treatment of derived private data. Establish acceptable latency and total
attempt and cost limits. Verify timeout, fallback, validation, safety and
live authorization and publication checks. Require explicit operator
approval for activation and rollback.

The nine passages in the current corpus still require human explanation
review. Real-vector ranking separately needs its own approved data,
independent judgments and comparison with canonical retrieval. Neither
qualification confers provider-processing permission. The next gateway
stage can define a deny-by-default registration and permission boundary for
one qualified operation, with adapter error mapping, bounded transport and
cost accounting, a kill switch and offline failover tests. Keep provider
dispatch behind that gate while the activation prerequisites are open.
[Corpus review](knowledge-ingestion.md#explanation-purpose-review-of-display-approved-passages) ·
[Vector qualification](knowledge-retrieval-evaluation.md#hybrid-qualification-protocol)

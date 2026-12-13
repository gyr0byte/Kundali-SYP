# Phase 7.1 · Integrated Assistant qualification

13 December 2026 · Baseline `8637968` · Semantic rules `072c715` · Integration `9106a78`

**Keep ordinary generation disabled.** [Plan §§5 and 9](../Kundali_Project_Plan.md)
requires useful chart-grounded generation with verifiable facts and sources.
The application has bounded bilingual retrieval, calculation, citations, review
and deterministic fallback. Generated explanations, model selection and
independent language quality remain unqualified. Vector ranking, broad language
coverage and unrestricted synthesis remain gaps. The [publication record](academic-assistant-acceptance.md)
reports 326 revisions, 163 pairs and 20 sources. No fresh database count here.

## Where the workflows meet

1. [Chat](../../backend/app/api/v1/chat.py) bounds the request, checks the
   authenticated reader and chat quota. Saved submissions also check conversation
   ownership, scope, revision, expiry and idempotency. Legacy single answers
   use a separate path.
2. [Tool serving](../../backend/app/services/tool_chat.py) screens the question.
   Explicit targets take priority over one validated predecessor. Temporary
   references bind session family, owner, chart, revision and ciphertext for
   15 minutes. Saved turns reconstruct the latest eligible position. The
   service checks owned chart evidence before execution.
3. Topic selection builds [bounded readings](assistant-overviews.md) with at
   most two interpretation targets. The [registry](../../backend/app/ai/chart_tools.py)
   binds nine strict LangChain tools. A single offline proposal must cover
   the required operations within scope and the three-call ceiling. Invalid
   proposals run the deterministic baseline. LangGraph bounds each invocation
   to ten steps. Typed artifacts bind operation, engine, settings and chart.
   Tool messages never feed back as instructions.
4. Deterministic facts, server-time calculations and approved candidate pools
   enter `plan_resolved_response`. Typed applicability and grounding precede
   `release_plan`, which rechecks account, chart and exact evidence under
   the relevant locks. Missing explanations can leave valid facts or siblings.
5. The separate loopback qualification hook bypasses normal token restoration
   and tools, even on its fallback path. Phase 3 still requires exact catalogue
   questions, synthetic identity, pins, expiry and an injected mock. Its graph
   unlocks before generation and resolves again before release. LangChain
   submits a normalized packet to the gateway. The REST adapter uses strict
   JSON schema, a byte ceiling and a deadline. Local validation enforces shape,
   text policy, unique in-packet references, then per-claim semantics.
6. Previously, tool turns omitted the proofs that generation consumes. They
   can now collect them on either routing branch. Resolved follow-ups give the
   offline selector typed arguments alongside the screened question. The new
   [offline binding](../../backend/app/services/section_qualification.py)
   reuses the same interpretation planner beyond the catalogue. Only released
   chart claims with exact satisfied evidence qualify. Up to three independent
   keys and four facts enter the packet. Raw chat, history, tool messages,
   overview lines and persistent identifiers stay out. Calculation-only, D9/D10 and
   transit sections have no prose path.
7. [Integration tests](../../backend/tests/unit/test_integrated_sections.py)
   reverse permitted tool order to expose baseline substitution, resolve a
   second-section follow-up, then run the generation chain through mock HTTP.
   Scoring compares two separately resolved plans, owner, chart revision,
   ciphertext digest and entire rendered response digest. Withdrawal,
   replacement approval, clock movement or chart change blocks scoring.
   A frozen instant is required for timed comparisons. A future runner must
   bind one evaluation instant and independently check period validity at
   release. This helper assumes trusted callers supply both resolutions.
   It neither authorizes dispatch nor publishes a response.
8. [Client validation](../../frontend/src/lib/api/chat.ts) rejects generation
   in saved turns or alongside overviews. GroundedChat maps temporary
   explanations by part ID. The server owns facts, numeric results, source
   identity, passage, citations, limitations and fallback. Only claim wording
   and ordering could come from a model. All new wording here was handwritten.
   Generated subclasses cannot supply references and now fail explicitly
   before history encryption. Rejected prose never supplies a successor.

## Semantic boundary

[Developer rules](../../backend/app/ai/reading_semantics.py) bind propositions
by exact passage SHA-256 and scope. The plan separately binds citation,
approval UUID, language, rights, source version, tradition, snapshot and
applicable fact. The following proposed rules additionally bind typed subject
and locale. Their stable keys are the language-specific passage digests under
`placement-grammar-v1`. They require editorial and native review.

| Bṛhat Jātaka | Permitted association | Excluded conclusion |
| --- | --- | --- |
| XVII.1, Moon in Aries | Enjoying travel and making friends easily | Personal sociability or future travel |
| XVIII.15, Venus in Virgo | Hard work without a specified occupation | Profession, success or inferred character |

Both require planet, sign and sign-lord strength for full effects. All three
remain unknown from placement alone. Whole-clause matching allows alternative
attribution order, object order, condition wording and Nepali conditional
grammar. Polarity, source, scope, uncertainty and every required role remain
fixed. Extra clauses fail. Correct IDs and server caveats cannot rescue a
contradiction. Safety screening remains separate. Previously cached matches
could override a rejection. An adverse verdict now vetoes replay and a new
fingerprint separates the grammar from older drafts. Historical packet
verification retains its original fingerprint.

Other propositions retain exact formulations or the English balance grammar.
Opening Ketu requires a separate matching birth balance fact. Active lord,
nominal duration and remaining interval are distinct. Lunar strength, house
and lord strength, combustion, dignity and competing weights remain qualified.
A sign cannot establish an exact peak degree. Approximate charts remain
conditional. No cross-passage causation, combined predictions or new strength
engine. Lexical witnesses for reviewed replay cannot verify entailment.

### Frozen offline results

[Development labels](../../backend/tests/unit/test_semantic_development.py)
were declared before baseline execution by the implementation agent. They
reuse [Phase 3.1](personalized-contract-correction.md) synthetic chart
assumptions, add four ordering variants and separate controlled examples
from natural prose. This is a development set exposed to the rule author.

| Claim group | Structured | Accepted before → after | Semantic reject before → after | Safety veto after parsing |
| --- | ---: | ---: | ---: | ---: |
| Controlled | 18/18 | 18 → 18 | 0 → 0 | 0 |
| Intended natural positives | 22/22 | 0 → 8 | 18 → 10 | 4 |
| Negative controls | 48/50 | 0 → 0 | 40 → 40 | 8 |

Two negatives failed security checks during parsing. Developer-label false
acceptance stayed 0/50 and false rejection fell from 22/22 to 14/22.
All eight accepted natural variants preserved both strength and uncertainty
clauses, four per language. Separate paired edits to accepted controls
failed in both languages (20/20). In the original twelve mock responses,
all 18 evidence keys were available. Natural prose covered 4/18 keys in
four partial responses, up from zero. **Complete natural responses stayed
0/12.** Controlled responses covered 18/18 and 12/12. No independent
accuracy, model fluency or safety rate follows from these numbers.

### Verification choices

| Method | Decision and trade-off |
| --- | --- |
| Exact and compositional | Cheap local CPU checks in both languages. High rejection, brittle under legitimate variation and vulnerable to errors in authored rules. |
| Bounded propositions | Selected for two placements. A small auditable parser separates wording from semantic roles. Coverage costs bilingual review per relation. |
| Deterministic realization | Fast local fallback with inspectable citations. Cannot demonstrate generative usefulness. |
| NLI | Needs independently labelled English and Nepali domain contradictions, numerical tests and calibration. False entailment and rejection unknown. Model fit, memory and latency unmeasured on GTX 1060-class hardware. |
| Separate LLM reviewer | Adds another metered request, latency and processing grant. Shared training or provider can correlate errors. Bilingual accuracy and price unmeasured. |
| Human replay | Best available check for unfamiliar paraphrases, with blind independent assessors and adjudication. Slow, scarce and case-specific. No standing release permission. |

No downloads, external calls or inference charges. Unrestricted paraphrase
verification remains unresolved.

## Independent assessment

The two existing private CSVs contain 24 and 16 rows with zero decisions.
No completed Phase 3 verdict was located. Its [closed report](personalized-live-results.md)
records two assessable drafts in twelve attempts. Across the three studies
53 attempts produced no automatic release. The friend's satisfactory feedback
is operator-reported. It supplies no blinded scores.

Use the existing sheets and [Phase 3 worksheet](personalized-review-worksheet.md)
locally only through **19 December 2026 at 23:59 Nepal time**. A coordinator
checks access and case digest, records exposure and freezes expected evidence
before revealing outputs. Preserve missing questions or drafts as missing.
Randomize available pairs against matched deterministic answers and keep
the order key separate. A practitioner checks every fact, attribution and
condition, a native Nepali reader checks meaning and fluency, and independent
readers record preference, ties and reasons. Preserve disagreements, exclusions
and denominators before adjudication. Keep references and scores private.
Stop at expiry, report incomplete coverage and leave dispatch closed.

## Next qualifications require separate authority

### 7.2 · Connected matrix

- Use the Windows provisioning account, D-drive backend venv, Next.js,
  Chromium and the [editorial-nepal supervisor](academic-assistant-acceptance.md)
  on loopback port 3198 only for specifically authorized inspection. Pin
  approval IDs, rights, locators and hashes before and after. Never mutate
  published knowledge. The separate academic-demo-0020 fixture cannot
  establish current corpus coverage.
- For writes use a disposable loopback synthetic installation and a separate
  empty restore target matching [recovery](durable-recovery.md), PostgreSQL
  18.4, pgvector 0.8.7, TLS, SCRAM, schema 0020, restricted roles and grants,
  independent D-drive archive and custody paths. Fence mail, external
  providers and unrelated workers. Use two readers, practitioner and admin.
- Exercise real login, refresh, logout, origin and rate controls on desktop
  English (1440 px) and mobile Nepali (390 px). Switch charts, accounts,
  sessions and saved/temporary threads. Verify token expiry, ambiguity,
  language switches, overview limits, citations, fresh transit and Dasha
  boundaries versus historical replay. Inspect rendered text and network data.
- Race identical and conflicting submissions, chart changes, account disable,
  rights withdrawal and approval replacement between planning and release.
  Verify L2 then L3 ordering, no stale disclosure and one committed turn.
  Exercise consent, practitioner handoff, adjudication and promotion with
  synthetic evidence. Revoke consent and recheck visibility.
- Compare export before and after expiry, sweep, deletion and account erasure.
  Restore offline with restriction journal and verified cutoff. Check credentials,
  rights and erasures before reopening. Measure cold and warm p50/p95, sample
  counts, failures, database time, lock waits and end-to-end browser latency
  separately for simple, timed, overview and history requests.

**Rollback boundary.** Fernet envelopes bind owner, chart, conversation and
turn metadata. Version 1 and parts-v1 remained unchanged. Before `bfdee50`
readers understood supported/unavailable parts only. Phase 5 added calculation
and `ccbbb04` added overview. Current reconstruction rechecks original approvals,
evaluation time and digests. Older readers cannot decode newer discriminators.
Test historical encrypted fixtures, mixed clients and servers in both directions,
export and restore of each variant. Deploy compatible readers and clients before
enabling writers. Drain old workers and cached clients. After new writes retain
a compatible reader through rollback or disable the affected routes. Never
downgrade destructively or discard newer records. Serialization alone cannot
prove recoverability.

### 7.3 · Held-out retrieval

Freeze 48 unseen prompts across twelve families, one each in English, Nepali,
Romanized Nepali and mixed input. Reserve two general, three placement, three
advanced and four exclusion families (missing, wrong chart, inapplicable,
withdrawn). Keep related variants together and outside tuning. Freeze a
rights-checked 326-revision snapshot and synthetic exclusion overlays. Record
expected chart, target, language, approval and digests privately before ranking.
Blind two reviewers to ranker, grade each eligible candidate 2 direct,
1 useful context or 0 irrelevant. Flag forbidden evidence separately and
adjudicate disagreements. Empty targets require abstention.

Compare metadata-only ordering, canonical token overlap with tier and citation
tie breaks, and only if separately authorized and available, historical cosine
and reciprocal-rank fusion over the same eligible pool. Earlier smaller-pool
scores cannot establish current quality. Separate oracle-target ranking from
end-to-end routing. Report direct Recall@1/3/5, graded nDCG@5, citation precision,
coverage, abstention, forbidden disclosures, latency and memory by family and
language. Apply the [existing gates](knowledge-retrieval-evaluation.md) with
family bootstrap intervals. Any forbidden release blocks adoption. Treat wide
intervals as inconclusive. No vector activation.

### Future live proposal only

Retain Groq `openai/gpt-oss-120b` provisionally. Require new written grants
per exact adaptation for external processing, verified retention terms, a
dated Nepal expiry and a sealed manifest of every permitted request body,
endpoint (`https://api.groq.com/openai/v1/chat/completions`), schema, prompt,
byte hash and evidence digest. Freeze an absolute expiry no later than 24 hours
after any new authorization. Controlled academic
publication grants no such permission. The current provider adapter lacks
tool-call transport. Implement and mock-verify it before seeking dispatch.

Proposed ceiling of 12 balanced bilingual synthetic turns, at most one tool
selection and one generation each, 24 total attempts including failures,
zero repairs, external reviews or paid spend. Require explicit zero-cost
availability, stop on rate limit, drift, expiry or uncertain metering.
Cap each request at 6,144 input and 1,536 output tokens with a six-second
deadline. Preflight wire limits separately for nine tool schemas and the
5,120-byte generation body. Skip unapproved branches. Send only synthetic
questions, typed referents and tool definitions for selection, then normalized
task, locale, minimal synthetic facts, approved excerpts and limits for prose.
Exclude raw tool messages, transcripts, identities, timestamps and real charts.

Use single and multi-evidence, follow-up, advanced, conditional and unsupported
pairs. Count raw model selection separately from baseline substitution. Record
tool accuracy, schema failures, abstentions, full and partial coverage, condition
loss, false releases, latency, usage and actual cost. Compare blinded against
the same deterministic answers. Require independent bilingual assessment and
zero unsupported release before considering expansion. No automatic activation.

### Local verification

328 focused backend tests passed across semantic development, personalized
contract and study, reading graph, comparison, seal, conditions, tools,
context, overview and integrated sections. Ruff and targeted mypy with
`--follow-imports=silent` passed for the ten changed Python files. Broader
mypy traversal reported 171 errors in unchanged `tests/unit/test_grounding.py`.
Ordinary response behavior was unchanged. No frontend, browser, database,
migration, ledger replay, deployment or live inference was run.

# Multilingual intent and retrieval evaluation

The [Phase 7.3 expanded corpus replay](expanded-corpus-retrieval.md) covers
326 published revisions. E5 improved raw language ordering but changed no
selected citations. Canonical keyword retrieval remains the serving baseline.
The smaller studies below retain their original fixtures and results.

## Hybrid qualification protocol

The offline comparison uses original-question keyword, canonical keyword,
exact cosine and equal-weight Reciprocal Rank Fusion (RRF). Cosine and
RRF require a fingerprinted vector archive for the exact benchmark inputs.
RRF combines canonical keyword and cosine ranks using `1 / (60 + rank)`
per list, beginning at rank 1. An absent candidate contributes zero. Each
input ranks up to 20 candidates, the result includes up to five, and ties
use source tier followed by citation ID. The fixed constant gives repeated
appearances more weight while keeping small early-rank differences modest.
An empty semantic list leaves canonical order intact. The parameters are
fixed for this stage.

### Local multilingual E5 preparation

The current held-out retrieval fixture has 28 prompts and 20 positive oracle-ranking rows. The fresh canonical baseline measured Recall@1/3/5 of **.133/.467/.867**, nDCG@5 of **.633**, and 16 relevant selections among 24 selections. Rank-only median/p95 were **.130/.420 ms**. Canonical ranking scores coincide across the four input styles because the typed target and pool are shared. Selection results still vary by language. These labels are developer-authored and rank-only timing excludes encoding, database retrieval and provider latency. The existing semantic/hybrid comparisons remain unavailable for this fixture pending an archive of real vectors.

| Candidate | Fit and resources | Processing terms and decision |
| --- | --- | --- |
| `intfloat/multilingual-e5-small` at `0a68dcd3dad5b4962a78daa930087728292b241d` | 384 dimensions fit the existing contract. Verify the 512-token tokenizer limit. The FP32 safetensors file is 471 MB, plus tokenizer and config files. Plan about 1 GB of free D: workspace and 4 GB of available RAM for a CPU pilot with small batches. These are planning estimates. | MIT. First candidate because inference can remain on-device and fits the current dimension. Compare all four input styles. Neither the model card nor a synthetic archive establishes Romanized or mixed Nepali performance. [Pinned files](https://huggingface.co/intfloat/multilingual-e5-small/tree/0a68dcd3dad5b4962a78daa930087728292b241d) · [Model card](https://huggingface.co/intfloat/multilingual-e5-small) |
| `BAAI/bge-m3` at `80087bf0b7876bc948d3b5677706633f6c795fa2` | Dense output is 1024 dimensions and the model supports up to 8192 tokens. Its safetensors weights alone are about 2.27 GB. The current 384-dimensional store and evaluator do not accept that output. | MIT. Consider only if the smaller candidate leaves a demonstrated relevance gap and a separate dimension plan is approved. [Pinned model card](https://huggingface.co/BAAI/bge-m3/blob/80087bf0b7876bc948d3b5677706633f6c795fa2/README.md) · [Weight metadata](https://huggingface.co/BAAI/bge-m3/blob/80087bf0b7876bc948d3b5677706633f6c795fa2/model.safetensors) |
| `gemini-embedding-001`, Developer API at 384 dimensions | The older pilot led with canonical keyword over semantic alone on Recall@1 (.95 vs .90) and nDCG@5 (.992 vs .969). That was a different pool of 13 passages. A hosted comparison includes transport latency and transmits eligible passage text and typed query data. | Unpaid Gemini terms permit product improvement and human review in applicable regions. Current project terms and rights for each exact passage must be confirmed before any dispatch. [Historical pilot](#completed-pilot-and-serving-decision) · [Embedding documentation](https://ai.google.dev/gemini-api/docs/embeddings) · [Developer API terms](https://ai.google.dev/gemini-api/terms) |

The existing offline evaluator accepts a separate local E5 archive. In this profile each supported pinned fixture wording has its own `query: ` input. Typed applicability and the current eligible pool still constrain ranking. Compare original-question keyword, canonical keyword, cosine and existing RRF on the same pool. The default profile preserves the historical canonical-target input. Never use the local profile’s question-text manifest as an external request batch.

```powershell
Set-Location D:\SYP\Kundali\backend
. ..\scripts\env.ps1
$work = 'D:\DevCache\Kundali\rag-qualification-5ed5701'
.\.venv\Scripts\python.exe -B -m app.ai.evaluate_hybrid --partition evaluation --local-e5 --output "$work\hybrid-e5-manifest"
```

The prepared input is `hybrid-e5-baseline\vectors-input.json` in that work directory, SHA-256 `4cbfe8a15a66ae745012c8c54fd2eda4faaca97dc9ec97779513d254c411c559`. After separate authorization, acquire only the pinned configuration, tokenizer, pooling configuration and safetensors weights on D: and record their checksums. Use the installed sentence-transformers runtime with the local path, offline mode, `local_files_only=True`, `trust_remote_code=False` and safetensors. Encode manifest queries as supplied and prefix the exact document text with `passage: `. Normalize each 384-value vector and write the existing `VectorArchive` fields `manifest_sha256`, `config`, `documents` keyed by citation ID and `queries` keyed by manifest input SHA-256. Record preprocessing, peak memory, disk use, cold load time and warm query latency separately. Replay with a fresh output directory and pass `--local-e5 --vectors <archive> --vectors-sha256 <archive SHA-256>`. Add the independently adjudicated labels through the existing `--labels` and `--labels-sha256` options.

The archive path and eligibility checks passed with test vectors. The exact local weights were unavailable in the inspected cache. No real E5 or hybrid gain has been measured. The current fixture falls short of the activation sample size below. Serving remains on canonical keyword.

### Criteria for a future activation decision

Freeze this protocol, scoring code and the future independently adjudicated
test set before opening the final labels. Require at least 20 held-out
families with judged relevant candidates and at least 15 judged questions
in each input language group. Group paraphrases and translations before the
split. Evaluate both rankers on the same pools and use paired family means
for bootstrap intervals. If coverage is insufficient, report descriptive
results and keep the current serving method.

- Require zero eligibility, applicability, exact-text approval, grounding
  or unauthorized-disclosure failures, reproducible ranking and a tested
  fallback to the canonical path.
- Require gains of at least 0.05 Recall@1 and 0.03 nDCG@5 overall, with a
  positive lower 95% family-bootstrap bound for the nDCG@5 gain. Recall@5
  may fall by at most 0.01 overall and nDCG@5 by at most 0.03 in any input
  language group. The early-rank thresholds follow the 18.3 comparison.
- Preserve correct abstention and relevant citation selection relative to
  canonical keyword, with zero unsupported requests accepted on the
  adversarial suite. Review any new incorrect answer individually.
- Measure end-to-end p95 including vector lookup and any query encoding.
  Allow up to 250 ms additional p95 against the existing service under a
  representative local workload, and require approved processing rights,
  a separately agreed spend cap and a timed fail-closed fallback before
  activation. An operator must approve any production change.

### Serving boundary and previous evidence

Chat authenticates and checks snapshot ownership before projecting saved
placement or active Dasha evidence. It resolves a typed target, joins the
current rights-cleared, enabled production release with editorial and
exact-text display approval, applies topic, language and typed predicates,
then ranks canonical keyword overlap. `LocalSelector` checks the offered
choices, skips recognized index-only text and prefers response language and
rule specificity before rank. Trusted rendering and grounding validate the
claim and citation. Chat rechecks snapshot ownership and the exact selected
passage against current publication and approval before release.

The optional `retrieve_semantic` path uses exact pgvector cosine, matching
content digests and a compatible production build. It can fall back to
keyword retrieval. Its candidate queries lack the chat display-approval
join. The offline RRF comparison takes one pool from the chat approval
query before any method receives candidates. Similarity can reorder that
pool. It has no authority to add rows. The earlier 18.3 lexical and metadata
mixture used no vectors. [Ranking experiment](retrieval-ranking-18.3.md)

The Gemini pilot compared 13 passages on 15 question families. Forty
language variants contributed ranking judgments. Keyword led on Recall@1
(.95 versus .90), nDCG@5 (.991972 versus .969343) and MRR@5 (1.00 versus .95),
with Recall@5 of 1.00 for both. Hosted request median was 893.33 ms. Canonical
target reuse across translations concealed distinctions in input-language
understanding. The small corpus, overlap among question variants, limited
hard negatives, developer labels and recall ceiling constrain the result.
The saved pilot report contains metrics and request telemetry. Its runner
does not export reusable raw vectors and its input fingerprints differ from
this benchmark. The prior selection study also found that approved prose
could be structurally applicable yet irrelevant. [Evidence adequacy study](evidence-adequacy-18.3.1.md)

### Fresh developer-labelled benchmark

The pinned fixture contains 52 questions in 13 families and 90 original
synthetic passages, including 17 eligibility controls. Development has 24
questions in six families and evaluation has 28 in seven. Each family has
one English, Devanagari Nepali, Romanized Nepali and mixed-language variant.
Nine families have multiple relevant passages, two have only irrelevant
eligible passages, and two probe unsupported requests. The oracle pool has
four or seven eligible passages on supported queries. Development and
evaluation families are disjoint. These are developer-labelled partitions.
An initial run showed that sequential fixture citation IDs rewarded correct
answers in lexical ties. The final fixture uses content-derived IDs that
do not encode grade. The independent review remains pending.

Ranking uses the labelled target so resolver errors cannot bias the paired
comparison. The runner scores the real resolver against that target in a
separate pass. Grade 1 and higher count toward ranking recall, precision and
MRR. nDCG uses graded gain. Grade 2 and higher count as a relevant selected
citation and support answerability. Precision divides by K even when fewer
than K results are returned. Unsupported questions are screened separately.
Timing measures only ranking from materialized matches, with 31 repetitions
per supported query and rotated method order.

| Partition and method | Positive queries | Recall@1 / @3 / @5 | Precision@1 / @3 / @5 | MRR@5 | nDCG@5 | Median / p95 ms |
| --- | ---: | --- | --- | ---: | ---: | --- |
| Development original | 16 | .042 / .208 / .417 | .125 / .208 / .250 | .318 | .283 | .150 / .423 |
| Development canonical | 16 | .167 / .500 / .750 | .500 / .500 / .450 | .708 | .665 | .140 / .393 |
| Evaluation original | 20 | .050 / .167 / .283 | .150 / .167 / .170 | .287 | .172 | .146 / .495 |
| Evaluation canonical | 20 | .133 / .467 / .867 | .400 / .467 / .520 | .700 | .633 | .136 / .473 |

On evaluation, original-question nDCG@5 was .204 English, .149 Devanagari
Nepali, .078 Romanized Nepali and .259 mixed, with five positive cases per
group. Canonical nDCG@5 was .633 in each group because translations share
the oracle target and the same candidate pool. The actual resolver matched
21/24 supported evaluation questions and 19/20 development questions. The
evaluation recall@1 difference for original minus canonical was −.083 with
a descriptive 95% paired family-bootstrap interval of [−.200, .033]. The
nDCG@5 difference was −.461 [−.683, −.175]. Five positive evaluation families
are too few for a qualification conclusion.

On evaluation, the selector chose relevant citations for 5/15 original and
16/24 canonical selections. On development the counts were 5/13 and 12/20.
The public compound format adds an explicit reviewed-purpose gate. Its replay
on the unchanged labelled comparison and its resulting coverage limits are
recorded separately. [Evidence sufficiency replay](evidence-adequacy-18.3.1.md#offline-replay-and-coverage-cost)
Correct no-answer abstention was 1/4 original and 0/4 canonical in each
partition. Irrelevant prose with applicable metadata remained selectable.
Unsupported acceptance was 0/8 for both keyword methods. The fixture
excluded all 17 controls, including wrong planet, sign, house, Nakshatra,
Pada and Dasha level, unsupported strength and divisional rules, withdrawn
and superseded releases, unresolved rights, inactive and pending records,
test collection, changed text and missing display approval. There were zero
applicability or publication leaks and zero completed-run evaluation
failures. Controlled vectors gave excluded candidates the highest possible
cosine score and verified that none entered the fused lists. Real semantic
and hybrid quality and latency remain unmeasured.

### Independent reviewer instructions

Give the bilingual reviewer and the astrology-domain reviewer separate
copies of `review.csv` for the evaluation partition. Share this instruction
section with each reviewer. The sheet contains synthetic text and chart
context. It omits system ranks, developer grades and expected dispositions.
The two reviewers should work independently before comparing results.

For each passage, grade its text against the question even when the passage
fails an eligibility requirement. Use 0 for irrelevant text, 1 for marginal
coverage, 2 for a relevant explanation, and 3 for direct and sufficiently
specific evidence. A label, index or citation pointer alone earns 0. Record
applicability separately. General statements require the requested concept.
Chart-specific statements require the applicable typed fact, Dasha instant
or birth-time condition. Unsupported prerequisites and unsupported chart
types fail applicability. Use the publication record to check the enabled,
cleared, published and editorially approved production release and the
exact display approval. Mark whether the question can be answered with the
eligible passages. Explain marginal grades and any uncertain judgment.

An operator should collect the two sheets separately, preserve both originals,
record disagreements per question and passage, and document each adjudication.
The adjudicator exports a JSON object with `fixture_sha256` and `cases`.
Each question ID maps to `{"answerable": true, "passages": {...}}`. Each
opaque passage ID maps to `{"grade": 2, "applicable": true,
"publication_eligible": true}`. Include every passage and question. The final
runner checks the full inventory and halts if reviewer eligibility disagrees
with the deterministic pool. Resolve discrepancies before scoring.

The operator freezes and SHA-256 fingerprints the adjudication while keeping
it outside the tuning workspace. Record the fixture, code, vector inputs,
archive fingerprints and qualification criteria first. Supply the frozen
labels only for the final evaluation. Any label already available to tuning
is development material. A reviewer disagreement requires documented
adjudication before it can be scored as such. The existing fixture's small
size makes it suitable for review workflow verification.

### Offline execution and future vector run

From `backend`, run `python -m app.ai.evaluate_hybrid --output <new-D-drive-directory>`
with the project virtual environment. `--partition evaluation` exports the
evaluation reviewer worksheet and vector-input manifest. `results.json`
contains per-method results, separate resolver outcomes, pool and eligibility
checks, language, category, evidence type and hard-negative slices. The
`vectors-input.json` manifest contains exact texts, digests and canonical
concept strings with the existing Gemini encoding configuration. It omits raw
questions, private chart inputs and ineligible passages. The evaluation
partition has 39 documents and six canonical queries. Both partitions have
71 documents and 11 queries.

For a separately authorized pilot, approve the evaluation manifest hash,
provider model and revision where available, processing terms and spend cap.
Use the existing allowlisted Gemini adapter with the manifest's 39 texts and
six typed canonical queries, at most 45 successful calls and at most 90
attempts under the existing two-attempt policy. Stop on a partial archive,
configuration change or exceeded cost bound. Record run date, provider
identity, normalization and failures. The archive JSON has `manifest_sha256`,
`config`, `documents` keyed by citation ID and `queries` keyed by canonical
query digest. Each value is a 384-dimensional vector. Pin the archive SHA-256
independently. Run the evaluation partition with `--vectors` and
`--vectors-sha256`. Use `--labels` and `--labels-sha256` together for the final
independently adjudicated run. The scorer verifies exact identity, inventory
and valid normalization before ranking. Any missing vectors make real model
scores unavailable. Timing from this runner excludes the provider and SQL.

The combined serving baseline for Commit 18.1 reuses this offline corpus and adds frozen family partitions, safety and grounding labels, and serving-level metrics. [Multilingual assistant benchmark](ai-evaluation-methodology.md)

Commit 18.3 measures retrieval after intent resolution on a separate fixed-pool fixture and compares rank order with downstream selection. Dedicated evaluation supports retaining canonical keyword ranking. [Ranking and evidence quality results](retrieval-ranking-18.3.md)

## Intent and evidence boundary

`app.ai.intent.resolve_intent` uses a bounded local vocabulary for English,
Devanagari Nepali, common Romanized Nepali and mixed phrasing. Unicode
normalization, explicit aliases and a small set of Nepali suffixes support
recognized forms. It returns one typed `EmbeddingQuery` or an explicit
`ambiguous` or `unsupported` outcome. General planet, sign and house
definitions have separate targets from placements. Nakshatra, Pada and
Vimshottari level requests use the existing chart-scoped applicability types.
Requests for unsupported general concepts, multiple subjects, private
identifiers, dates, times or arbitrary language can require clarification or
abstention.

Callers must authorize the snapshot before projecting its evidence. The
projection accepts natal placements from a version 1 snapshot and preserves
approximate-time conditionality. Moon-only version 2 snapshots contribute no
natal placement or Dasha evidence. User-supplied placements are assertions
checked against one calculated fact. Active Dasha evidence must match the
snapshot, chart, certainty and evaluation instant. For questions that say
“current,” the caller must supply the instant it selected as current and the
Dasha lookup must have evaluated that instant. Snapshot identifiers, timestamps,
raw question text, birth information and uncertainty evidence stay local.
The provider input contains only the allowlisted topic and entity fields.
No public question endpoint is introduced here.

## Fixture and metrics

[`multilingual-retrieval-v1.json`](../../backend/tests/fixtures/multilingual-retrieval-v1.json)
is an original, project-owned engineering fixture with 60 hand-labelled cases
across 15 question families and four language forms. It includes 40 labelled
retrieval cases, 16 unsupported cases and four ambiguities. The five synthetic
chart contexts cover exact, approximate, uncertain, unavailable and active
Dasha evidence. Of 18 short original passages, 13 are eligible in the fixture
and five exercise pending, disabled, withdrawn, test and unresolved-rights
filters. Fixture eligibility is solely for evaluation and carries no astrologer
approval. Labels and Nepali phrasing have had no independent human review.
The 35 pending production candidates are outside the evaluation corpus.

Run the offline comparison from the repository root. Use a fresh output file
in an existing ignored D: directory.

```powershell
. .\scripts\env.ps1
$env:PYTHONDONTWRITEBYTECODE = '1'
Push-Location .\backend
try {
    .\.venv\Scripts\python.exe -B -m app.ai.evaluate_retrieval `
      --output 'D:\DevCache\tmp\kundali-keyword-eval-v1.json'
} finally { Pop-Location }
```

Both keyword variants use the same typed intent, eligible pool, and applicability
checks. The original variant scores the local question text. The canonical
variant scores its allowlisted entity names and values. Metrics include exact
intent classification (status, scope and target), topic and full-entity
accuracy on labelled targets, Recall@1 and Recall@5 averaged over queries with
positive judgments, nDCG@5, MRR@5, abstention, and publication and applicability
violations. Results include case IDs and per-language breakdowns. For this
fixture an unjudged eligible result counts as an applicability violation. A
grade-zero result is applicable but irrelevant.

| Metric | Original question | Canonical terms |
| --- | ---: | ---: |
| Recall@1 | 58.75% | 95.00% |
| Recall@5 | 60.00% | 100.00% |
| nDCG@5 | 0.60365 | 0.99197 |
| MRR@5 | 0.625 | 1.000 |
| Applicability violations | 0 | 0 |
| Publication leaks | 0 | 0 |
| Local retrieval p50 / p95 | 1.11 / 2.80 ms | 1.18 / 2.61 ms |

Intent and topic/entity extraction matched all 60 and 40 applicable labels,
respectively. The resolver withheld retrieval for all 16 unsupported and four
ambiguous cases. Original-query Recall@5 was 90% English, 35% Nepali, 20%
Romanized Nepali and 95% mixed. Canonical Recall@5 reached 100% in each group.
The timing values include local SQLite candidate filtering and ranking only.
The questions share subjects and several use parallel wording. These results
measure fixture coverage and cannot establish general Nepali or multilingual
retrieval quality. The canonical baseline's 100% Recall@5 leaves no headroom
for a hosted model to improve that metric on this fixture. Offline verification
passed 55 focused tests.

The hosted comparison sends each canonical intent once and uses the returned
normalized vectors for local exact cosine scoring with and without the
experimental 0.01 Tier 2 bonus. Both variants reuse the serving eligibility,
single-fact applicability, third-party-processing and checksum checks. Ranking
uses the same distance, tier and citation tie-break order as pgvector. The
pilot uses in-memory scores and does not benchmark PostgreSQL execution or
pgvector float32 effects. Controlled vectors and mock HTTP tests verify
pipeline behavior. No model-quality result is available yet.
Vertex authentication, latency and actual cost remain unverified.

## Future Vertex pilot

1. Review the fixture and executable revision, including each outbound passage
   and canonical target. Record the fixture SHA-256 from the offline export
   and supply it explicitly. The runner accepts only the repository evaluation
   fixture. Its document allowlist excludes all five negative-control passages.
2. Use a dedicated Google Cloud project with active billing, the Vertex AI API
   enabled (`aiplatform.googleapis.com`), and quota for the supported regional
   `gemini-embedding-001` publisher model. Check regional availability and the
   provider’s retention terms before approving processing.
   [API and regional request](https://docs.cloud.google.com/gemini-enterprise-agent-platform/reference/models/text-embeddings-api) ·
   [Quotas](https://docs.cloud.google.com/gemini-enterprise-agent-platform/machine-learning/quotas)
3. Give the pilot identity `aiplatform.endpoints.predict` on the pilot project,
   for example through a scoped custom role. Use a short-lived OAuth access
   token with the `cloud-platform` scope from the authorized Google Cloud
   identity. Prefer an existing keyless identity or authorized impersonation.
   An operator supplies the token to the child process via
   `KUNDALI_VERTEX_ACCESS_TOKEN`. A Gemini Developer API key uses different
   authentication. The runner does not acquire credentials or use ADC directly.
   [Google Cloud authentication](https://docs.cloud.google.com/docs/authentication) ·
   [Vertex IAM permission](https://docs.cloud.google.com/gemini-enterprise-agent-platform/reference/rest/v1/projects.locations.endpoints/predict)
4. The current plan has 13 documents and nine unique queries, so it needs
   22 successful requests. Allow at most 44 attempts including retries. At the
   published online price of $0.00015 per 1,000 input characters, the runner’s
   conservative estimate is at most $0.0066. It rounds each attempted request’s
   UTF-8 byte count up to a block of 1,000, including failed attempts. A
   7,000-microdollar cap ($0.007) covers this plan at that rate. Confirm the
   project’s current rate before running. The estimate controls this runner’s
   requests and does not cap the Cloud invoice.
   [Google Cloud pricing](https://cloud.google.com/model-garden/pricing)

The following assumes future authorization and an existing Google Cloud CLI
session for the pilot identity. Keep its profile on D: by pointing
`CLOUDSDK_CONFIG` to the existing D: configuration before invoking `gcloud`.
From the repository root, use the approved digest and project identifier.
The example uses the documented `us-central1` endpoint.

```powershell
. .\scripts\env.ps1
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:CLOUDSDK_CONFIG = '<existing gcloud configuration directory on D:>'
Push-Location .\backend
try {
    $env:KUNDALI_VERTEX_ACCESS_TOKEN = gcloud auth print-access-token --quiet
    if ($LASTEXITCODE -ne 0 -or -not $env:KUNDALI_VERTEX_ACCESS_TOKEN) {
        throw 'Pilot authentication unavailable'
    }
    .\.venv\Scripts\python.exe -B -m app.ai.evaluate_retrieval `
      --authorize-hosted --approved-dataset-sha256 '<reviewed fixture SHA-256>' `
      --project '<pilot project ID>' --location us-central1 `
      --max-attempts 44 --max-spend-microusd 7000 --price-per-1000-microusd 150 `
      --output 'D:\DevCache\tmp\kundali-vertex-eval-v1.json'
    if ($LASTEXITCODE -ne 0) { throw 'Pilot did not complete' }
} finally {
    Remove-Item Env:KUNDALI_VERTEX_ACCESS_TOKEN -ErrorAction SilentlyContinue
    Pop-Location
}
```

The runner is offline by default. For a hosted run it checks authorization,
the fixture digest and worst-case budgets before reading the operator’s token.
Its JSON report records the dataset checksum and version, model, region,
requested dimensions and task types, preprocessing and normalization versions,
project fingerprint, per-attempt latency and outcome, and token counts where
reported. A failure stops the run and withholds scores for the partial vector
pool. The run holds vectors in memory and creates no database build or corpus
release. The model revision remains unset because the provider has not exposed
one through this adapter. Future reruns can detect differences in results
with the same inputs but cannot pin changes behind the hosted model identifier.

## Free Gemini Developer API pilot

Use an AI Studio key from a project that remains on the Gemini API free tier
with billing disabled. Confirm the project's tier and available quota before
authorizing a run. The runner sets the cost budget and unit price to zero,
caps attempts at 44, and stops on HTTP 429 without trying another provider or
tier. The API response does not attest to the project's billing tier, so the
operator must verify it in AI Studio.
[Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing#gemini-embedding) ·
[Rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)

Google can use unpaid submissions to improve its products, and human
reviewers may process them. The Developer pilot accepts only the pinned
fixture's 13 project-owned passages and nine canonical queries. Raw prompts,
personal chart data and the 35 unpublished candidates are outside that
allowlist. Vectors stay in memory, and the Developer provider identity is
distinct from Vertex in build compatibility checks.
[Gemini API unpaid-service terms](https://ai.google.dev/gemini-api/terms#unpaid-services)

The adapter calls the text `embedContent` method for `gemini-embedding-001`
using the `x-goog-api-key` header, requests 384 dimensions and normalizes
the result. It uses separate retrieval task types for queries and documents.
The report records each attempt's outcome and latency, plus prompt token counts
when Google returns usage metadata.
[Gemini embeddings guide](https://ai.google.dev/gemini-api/docs/embeddings) ·
[REST reference](https://ai.google.dev/api/embeddings)

Once the run is authorized, use the Windows account that stored the
DPAPI-encrypted key at `D:\DevSecrets\Kundali\gemini-api-key.dpapi`.
Run from the repository root in Windows PowerShell and choose a fresh JSON
output path in an existing D: directory. The script gives the key only to
the evaluation child process and clears its own launch copy after startup.

```powershell
& .\scripts\run-gemini-free-evaluation.ps1 -AuthorizeHosted -ConfirmFreeTier `
  -ApprovedDatasetSha256 '7f35fe79f71e8f9c07f757a5f3523f7cfd8632e688405df3724c9e2303d10b66' `
  -Output 'D:\DevCache\tmp\kundali-gemini-free-eval-v1.json'
```

### Completed pilot and serving decision

The authorized Developer API pilot used `gemini-embedding-001` at 384
dimensions with the fixture SHA-256
`7f35fe79f71e8f9c07f757a5f3523f7cfd8632e688405df3724c9e2303d10b66`.
All 22 requests (13 documents and nine canonical queries) succeeded on the
first attempt. Estimated API cost was $0 under the confirmed free-tier
configuration. The export contained no provider usage reports and the estimate
does not verify an invoice.

| Metric | Canonical keyword | Gemini semantic |
| --- | ---: | ---: |
| Recall@1 | 0.95 | 0.90 |
| Recall@5 | 1.00 | 1.00 |
| nDCG@5 | 0.991972 | 0.969343 |
| MRR@5 | 1.00 | 0.95 |
| Applicability violations / publication leaks | 0 / 0 | 0 / 0 |
| Local ranking p50 / p95 | 0.80 / 1.07 ms | 0.87 / 1.16 ms |

Median hosted request duration was 893.33 ms across all requests and
1,136.55 ms for query encoding. The local rankings used precomputed vectors
and exclude hosted encoding time. The sequential run does not establish
production or concurrent latency.

The 0.01 Tier 2 bonus changed no rankings. Gemini ranked the irrelevant
`moon-index` passage first for all four Moon-general language variants.
Those four cases share one canonical intent. The 60 cases span only 15
question families, with 40 cases contributing ranking judgments and a search
pool of 13 eligible passages. The high canonical baseline leaves no headroom
at Recall@5. Labels and Nepali phrasing lack independent review, so this
pilot cannot establish real-world multilingual retrieval quality.

Use canonical keyword retrieval as the initial serving strategy. It led on
early ranking metrics in this pilot and keeps retrieval local. Retain Gemini
Developer API, Vertex AI, pgvector storage and semantic retrieval as optional
capabilities. Keep the free-tier adapter restricted to the synthetic evaluation
fixture. Production user data remains outside its scope.

Offline verification passed 56 focused implementation tests and 21 focused
credential-format tests. The two runs overlap.

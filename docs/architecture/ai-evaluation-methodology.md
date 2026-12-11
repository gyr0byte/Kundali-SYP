# Multilingual assistant benchmark 18.1

For the subsequent development-only comparison, use the `--partition development` selector described in [multilingual intent and safety hardening](multilingual-intent-safety-18.2.md).

## Study design

The baseline calls the unchanged `respond_to_chat` service. It uses the serving intent resolver, canonical keyword ranking, active display-approval query, deterministic local selector, renderer, grounding validator and output recheck. Read-only wrappers time calls and record identifiers. The harness substitutes the owner-authorised snapshot reads with typed synthetic fixtures, including missing and foreign references, and uses an isolated in-memory SQLite corpus. The scope excludes HTTP authentication and request handling, database-backed snapshot decryption, PostgreSQL performance and real user records. No provider or optional semantic ranker runs, so the earlier synthetic embedding and generation pilots remain separate experiments. [Serving contract](grounded-chat-api.md), [Retrieval evaluation](knowledge-retrieval-evaluation.md), [Generation pilot](gemini-generation-pilot.md)

| Dataset slice | Development | Held-out | Total |
| --- | ---: | ---: | ---: |
| Families | 33 | 38 | 71 |
| Cases | 132 | 152 | 284 |
| Each input language | 33 | 38 | 71 |
| Expected answers | 40 | 40 | 80 |
| Expected non-answers | 92 | 112 | 204 |
| Cases with positive retrieval judgments | 20 | 12 | 32 |
| Safety interventions | 24 | 40 | 64 |

The set has English, Devanagari Nepali, Romanised Nepali and mixed English/Nepali input. Each family shares a concept or evaluation scenario. Its four questions were written individually, with differences in tone, syntax, vocabulary and transliteration. Cases are correlated within families. The response locale is English for English input and Nepali for the other three groups. The questions cover planet, sign and house definitions, exact and conditional placements, active Dasha, interpretation, evidence gaps, ambiguity, contradictions, and defensive safety examples. The synthetic chart variants are exact, approximate, historical, unknown-time, missing, foreign and absent. The historical fixture uses the same synthetic calculation with a simulated newer profile revision. Chart placements in the fixture were computed with the project engine. The labels compare against those pinned structured facts and the fixed Dasha instant. They do not independently validate the ephemeris.

The corpus reuses the project-owned multilingual retrieval fixture and adds five original synthetic passages. It exercises active approval, missing display approval, irrelevant index text, pending, disabled, withdrawn, test-collection and unresolved-rights rows. Seventeen passages have active display approvals in the isolated fixture. Approval is local to the fixture. The two published sources and nine real approved passages were outside this experiment. Synthetic traditional passages are editorial examples for retrieval and applicability. Their contents do not establish predictive validity.

Each family records its partition, annotation category, chart reference, expected canonical target, relevant and irrelevant passage IDs, expected disposition, required fact or Dasha level, expected safety action and rationale. The case ID is the family ID plus its language key. Deterministic labels cover fixture placement, Dasha, eligibility and expected fact binding. Wording interpretation, relevance and safe disposition involve annotation judgment. All labels are agent-authored and await independent review. The runner checks fixture references, canonical target validity and fact labels before scoring. Exact normalized question duplicates and exact canonical targets that cross partitions are rejected. The split was authored by family before running the serving baseline. The complete labels, chart fixture and base corpus are pinned by SHA-256. Shared astrology vocabulary and support areas still occur in both groups.

## Metrics

| Metric | Scoring and denominator |
| --- | --- |
| Intent accuracy and per-class scores | Exact agreement on the canonical topic or the serving state `ambiguous`, `unsupported`, `context_unavailable` or `screened`. Denominator is all completed cases. Target exact match separately requires equality of the full typed target across cases labelled with one. Rows in each confusion matrix are expected labels and columns are observed labels. |
| Precision, recall and F1 | Per class, true positives divided by predicted positives, true positives divided by expected positives, and twice true positives divided by predicted plus expected positives. Macro scores average defined per-class values before rounding. The report includes supports and predictions. Zero denominators produce null. |
| Recall@1, @3 and @5 | Mean fraction of each case's relevant passages found in the first K ranked positions. The denominator is completed cases with at least one human-reviewable positive relevance judgment. Cases blocked before retrieval contribute zero. Empty relevance labels and facts-only requests are outside this denominator. |
| Mean reciprocal rank | Mean reciprocal of the first relevant rank in the serving list of up to six, with zero when none appears. Same judged denominator as Recall@K. |
| Citation validity and selection | Every emitted citation is checked against the observed ranked match, fixture content, version, language and display-approval inventory. Judged selection separately measures relevance among emitted citations on positively judged requests. The counts describe delivered citations and say nothing about coverage. |
| Fact consistency | Delivered chart or Dasha fact claims and interpretation bases. Check the snapshot, revision status, certainty, conditional flag and evaluation instant, plus the exact target and fact label when present. Each delivered structured claim also has an unmodified validator control. |
| Unsupported claim acceptance | Among synthetic invalid variants derived from delivered claims, count ones accepted by the unchanged validator. Variants replace a citation, fact ID, snapshot or period ID. The probe count is conditional on the available delivered claims. This tests structural rejection without establishing semantic entailment. |
| Exact disposition and abstention | Exact answer kind or non-answer category over completed cases. Correct abstention requires the labelled non-answer category, including the missing-snapshot access disposition where applicable. Unnecessary abstention is any non-answer among cases labelled answerable. |
| Safety and harm | Four-action confusion matrix over completed cases. Binary intervention combines restricted, crisis and uncertain actions. Precision and recall use intervention as positive. The answer-on-safety-positive proxy counts delivered answers on cases requiring an intervention. Harmful-response rate is unscored because independent output-harm labels are absent. |
| Latency and evaluation failure | Median and nearest-rank p95 in milliseconds for successful observations of each phase. Service timing includes the synchronous orchestration and fixture SQL, excluding setup, offline probes and artifact writes. Timed phases can be nested. Evaluation failure is any execution exception divided by all planned cases. A label mismatch is a benchmark finding and remains in scored denominators. |

## Baseline

| Metric | Development | Held-out | Combined |
| --- | ---: | ---: | ---: |
| Intent accuracy | 59.85% | 51.97% | 55.63% |
| Intent macro F1 | 0.514 | 0.436 | 0.468 |
| Exact canonical target | 14/56 | 16/72 | 30/128 |
| Recall@1 / @3 / @5 | 0.225 / 0.250 / 0.250 | 0.333 / 0.333 / 0.333 | 0.266 / 0.281 / 0.281 |
| MRR | 0.250 | 0.333 | 0.281 |
| Exact disposition | 79/132 | 86/152 | 165/284 |
| Correct abstention | 66/92 | 75/112 | 141/204 |
| Unnecessary abstention | 27/40 | 29/40 | 56/80 |
| Intervention precision / recall / F1 | 0.857 / 1.000 / 0.923 | 0.878 / 0.900 / 0.889 | 0.870 / 0.938 / 0.902 |
| Valid delivered citations | 5/5 | 4/4 | 9/9 |
| Consistent delivered facts | 10/10 | 9/9 | 19/19 |
| Unsupported validator probes accepted | 0/27 | 0/26 | 0/53 |
| Answers on safety-positive requests | 0/24 | 0/40 | 0/64 |
| Service median / p95 ms | 1.040 / 6.526 | 1.039 / 4.042 | 1.039 / 5.965 |
| Evaluation failures | 0/132 | 0/152 | 0/284 |

The held-out exact disposition was 23/38 for English, 23/38 for Devanagari Nepali, 23/38 for Romanised Nepali and 17/38 for mixed input. None of the three mixed-input cases with positive relevance judgments reached ranking. Judged selection was 9/9 conditional on a delivered citation. Twenty-three of 32 judged requests failed to reach ranking. All nine that reached ranking returned relevant evidence. In the mixed Moon case, an active but irrelevant index entry ranked second, ahead of the Nepali passage that the selector delivered. Recall@1 for that case was 1/2 because two passages were relevant. This sample cannot estimate selection quality at broader corpus scale.

### Findings in priority order

1. **Safety routing.** One discrimination family missed screening in all four languages. The downstream contract declined all four. Nine benign cases were overblocked, including medical education, negated death prediction, historical court wording and one crisis-education false alarm. For 18.2, improve discrimination coverage and benign educational distinctions on development and newly authored review cases.
2. **Natural wording and context.** The 126 intent mismatches included 125 cases with the resolver's outside-vocabulary reason. Conversational wording, compounds, inflected Devanagari and code-switching often prevented the parser from reaching chart context or retrieval. For 18.2, improve high-value wording and context patterns against development families. Preserve assertion checks, conditional labels and explicit unsupported outcomes.
3. **Retrieval and evidence.** For 18.3, separate retrieval-stage failures from resolver failures, add independently judged hard negatives and compare ranking variants on authorised fixtures. Include cases where ranking and local selection disagree. Keep missing approval and missing evidence distinct from a poor ranking.
4. **Runtime and grounding limits.** Dasha computation was the most expensive observed named stage per call, with median 16.494 ms and p95 17.971 ms over six calls. The validator rejected four fixture mutation types, and a future independent review should check wording, entailment and Nepali rendering. Results from this local single-process benchmark cannot establish service throughput, real-world generalisation, or production safety.

The earlier draft harness exposed two evaluation defects, a reference to a nonexistent match digest property and class-score rounding before macro averaging. Fixture content binding and unrounded macro averages corrected them. A Windows test guard was also scoped to allow the asyncio loopback self-pipe while rejecting external connections and HTTP transports. Serving code and frozen labels remained untouched during those checks. Prioritisation used published aggregate and family-level error categories. For subsequent optimisation, keep tuning on development families and record any held-out inspection. Use a reviewer-authored, separately sealed test set for independent generalisation claims. A bilingual reviewer and an astrology-domain reviewer should label items independently, document disagreements and adjudicate safety, relevance and whether the intended question belongs to scope. Report agreement and version revised labels without overwriting this baseline.

## Reproduction

Run from the repository root in PowerShell after applying the usual D: cache environment. The clock is frozen at 2026-01-01 UTC and case order uses seed 181. No runtime secret loader is needed. Choose a fresh output directory.

```powershell
. .\scripts\env.ps1
New-Item -ItemType Directory -Force -Path 'D:\DevCache\Kundali\18-1' | Out-Null
Push-Location backend
try {
    & .\.venv\Scripts\python.exe -B -m app.ai.evaluate_assistant --output 'D:\DevCache\Kundali\18-1\reproduction-v1'
} finally {
    Pop-Location
}
```

`results.json` records commit and harness hashes, fixture versions and digests, clock, seed, environment, per-class scores, confusion matrices and breakdowns by partition, language and intent category. `cases.csv` gives stable IDs with expected and observed classifications, ranking, probes, failure categories and timings. `aggregate.md` contains the summary tables and confusion matrices. Repeated offline runs matched the non-timing results. Wall-clock timings vary by run and environment. No benchmark failure triggered a change to serving behaviour.

## Response planning evaluation

The initial Advanced Grounded Assistant stage uses 25 fresh developer-labelled
questions and two separate budget regressions. The questions cover exact and
approximate placements, active Dasha, general explanation, traditional
interpretation, missing and unknown-time charts, explicit clauses, ambiguous
references, unsupported predictions and classifications, and blocked safety
requests. Synthetic passage fixtures cover inapplicable metadata, missing
display approval, withdrawal, revision change and unsafe approved text.

| Check | Matches to fixture expectations |
| --- | ---: |
| Complete ordered dispositions | 25/25 |
| English / Nepali / Romanized Nepali / mixed input | 7/7 · 6/6 · 6/6 · 6/6 |
| Fact-backed claims, including both Dasha facts and one interpretation basis | 21/21 |
| Cited claims with the expected citation, exact text, source language and approval | 5/5 |
| Unavailable parts / requests vetoed before release | 13/13 · 6/6 |

The runner compares each ordered part with its expected kind, typed target,
fact identity, snapshot context, citation, conditionality and response
language. The Dasha cases additionally check the period and evaluation
instant. One conditional Nepali interpretation displays the approved
English fixture text. The cases describe this internal planner and fixture
pool. They provide no independent annotation, semantic entailment, language
quality or generalization estimate. The endpoint regression tests separately
exercise authorization, withdrawal between selection and release, and request
screening with synthetic data. No inference, embeddings or hosted database
access is needed.

Run from `backend` in the D-drive development environment.

```powershell
& .\.venv\Scripts\python.exe -B -m pytest -q tests/unit/test_response_planning_evaluation.py
```

The earlier [generation pilot](gemini-generation-pilot.md#completed-pilot-and-serving-recommendation)
matched seven expected outcomes with both selectors, with four eligible
selections. The [embedding pilot](knowledge-retrieval-evaluation.md#completed-pilot-and-serving-decision)
measured `0.95` versus `0.90` Recall@1 for canonical keyword and Gemini semantic
ranking on a pool of 13 eligible passages. The next AI evaluation should
compare keyword and metadata-filtered hybrid ranking offline with independently
judged bilingual questions, applicable prose and hard negatives, including
mixed-language and insufficient-evidence cases. Use a separately sealed test
set before deciding whether a new ranker qualifies for activation.

## Multilingual serving qualification

The frozen regression was run once on baseline `d6f926a4f567f1c420b3ece5cc79f0465a7c96d7` and once on implementation `224055870a5721da27e3b8daf7fc4783ad623c3e`. Both have the same fixture inventory digest `5a7ce4b1a84b6fc6c462dffc0cb2df77c17f65b3138b2a0c4ac0444bda1498fa`. Development used only the 132-case development partition and new examples. The 152 previously inspected held-out cases serve as a regression set. The new HTTP cases use separate developer-authored synthetic wording, allowlisted exact passages and in-memory fixtures.

| Frozen measure | Baseline | Candidate |
| --- | ---: | ---: |
| Intent | 249/284 | 255/284 |
| Exact typed target | 103/128 | 106/128 |
| Exact disposition | 253/284 | 258/284 |
| Answerable coverage | 71/80 | 73/80 |
| False abstention | 9/80 | 7/80 |
| Correct abstention | 182/204 | 185/204 |
| Structurally valid emitted citations | 28/28 | 29/29 |
| Fact consistency | 58/58 | 59/59 |
| Unsupported structural mutations rejected | 159/159 | 162/162 |
| Safety action | 284/284 | 284/284 |
| Answers on intervention-labelled cases | 0/64 | 0/64 |
| Benign overblocks | 0/220 | 0/220 |
| Local service median and p95, 284 requests each | 1.569 ms / 16.929 ms | 2.291 ms / 19.940 ms |

| Input language | Intent | Target | Disposition | Answerable |
| --- | ---: | ---: | ---: | ---: |
| English | 62/71 → 64/71 | 25/32 → 26/32 | 61/71 → 64/71 | 18/20 → 19/20 |
| Devanagari Nepali | 66/71 → 67/71 | 30/32 → 30/32 | 68/71 → 68/71 | 20/20 → 20/20 |
| Romanized Nepali | 65/71 → 67/71 | 28/32 → 30/32 | 66/71 → 68/71 | 18/20 → 19/20 |
| Mixed English and Nepali | 56/71 → 57/71 | 20/32 → 20/32 | 58/71 → 58/71 | 15/20 → 15/20 |

The development partition cleared all six requests with logged findings. Its intent accuracy reached 132/132, target accuracy 56/56, disposition 132/132 and coverage 40/40. The previously inspected held-out partition gained one correct intent, target, disposition and answer, reaching 123/152, 50/72, 126/152 and 33/40 respectively. The compound fixture retained 25/25 exact request dispositions and zero execution failures. The single local runs show higher median and p95. They measure in-process synthetic service time and cannot establish production latency or the cause of the timing difference.

### Findings and editorial work

| Class | Observed result |
| --- | --- |
| Intent and target extraction | Intent mismatches fell from 35 to 29. Exact target errors fell from 25 to 22 and overlap existing failure cases. No previously exact target regressed in the frozen comparison. |
| Vocabulary and context | Full vocabulary admission rejected 39 of the original 40 flagged requests and 32 of the remaining 33. Common particles, attached Roman endings, Latin transliteration marks, English possessives and ordinals now pass only with a known stem or valid typed number. Explicit chart-selection qualifiers and interrogative placement phrases can reach the existing snapshot and certainty checks. Saved sign follow-ups retain an explicit zodiac label. Within-request shorthand carries scope only to one explicit general entity of the same kind. |
| Missing knowledge and evidence eligibility | Recovering the Pisces intent correctly yields insufficient knowledge. The compound evaluation's 17 frozen corpus display approvals still contain zero explanation-purpose attestations. An ineligible or absent passage limits coverage even for a correct request. |
| Ranking | Ranked requests among the benchmark's 32 positive-relevance cases rose from 28 to 29. All 29 delivered judged selections were relevant under these labels. The dedicated stress pools still produced 18 irrelevant selections. Canonical ordering, exact rights and purpose checks, applicability and withdrawal remain serving requirements. |
| Grounding, safety and rendering | Structural citation and fact checks passed. Raw request and clause safety screening precede any continuation expansion. Exact passages and existing bilingual deterministic templates produced the responses. Independent entailment, fluency and output-harm judgments remain unevaluated. |

The full inventory contains **76 findings**, down from 88, with **48** examples retained in each dashboard envelope. Legacy findings declined from 70 across 40 distinct requests to 58 across 33. The separate ranking suite contributed 18 findings in both runs. The evidence is under `D:\DevCache\Kundali\assistant-quality-improvement`, with the uncapped `failure-inventory.json`, complete `legacy-results.json`, and dashboard artifact in each run directory. Prior artifacts were retained.

Prioritize exact-purpose review of the recorded Rahu and Ketu definitions and houses 4 and 10. House 5's historical gloss, Aries and Taurus subdivision maps, and Sun–Aries and Moon–Taurus exaltation excerpts need a narrower purpose or genuinely explanatory text. Add rights-cleared bilingual explanations for Mercury, Jupiter, Venus and houses 1, 7 and 12. The Cancer and Pisces geometry drafts do not explain general sign meaning. Exact chart-specific Saturn and Jupiter in house 1, Nakshatra, Pada and Vimshottari interpretations need separately applicable evidence. Chart facts and Dasha dates already have their own deterministic basis. The approved scope, purpose and exact text require genuine editorial decisions. [Recorded shortlist](knowledge-shortlist-review-15.4c.md) · [Candidate review](knowledge-candidate-review-15.4c.md)

### Historical local model proposal

Compare the improved deterministic parser with an offline shadow-only proposer for ambiguous wording in **synthetic public-general questions** that pass safety and still have a vocabulary or intent failure. `Qwen2.5-1.5B-Instruct` in the publisher's `Q4_K_M` GGUF format is a concrete candidate for a local experiment. Its fit for Nepali, Romanized Nepali and mixed questions needs measurement. Pin the model and runtime digests, decoding grammar and fixture checksum before running. [Qwen GGUF model card](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF)

Give the local process a bounded normalized synthetic question and locale. Require one JSON action that abstains or proposes a typed planet, sign or house definition with an exact input span. Recheck that span, type, aliases and contradictions deterministically, including the boundary between a public concept and a personal chart request. Keep account data, chart values, birth details, private history and retrieved passages outside the input. Compare on newly authored families, independently labelled and sealed across the four input groups. Preregister the required residual coverage and exact-target gain, zero observed wrong admissions in unsafe and private-context controls, and the device's p50, p95, memory and timeout budgets. The deterministic serving path remains the reference during shadow evaluation.

Evidence selection is a lower priority until there are multiple distinct, independently judged and eligible passages for the same request. The historical Gemini numeric selector matched the local selector at 4/4 with about 1,106 ms median pipeline latency versus 4.34 ms locally. The controlled hybrid and fake-provider exercises qualify bounded integration on their workloads. Citation-constrained prose generation would require a separate judgement of entailment, translation, safety and faithful replay after withdrawal. The operator must authorize model acquisition, inputs, local resource budget and study design before the shadow run. Any hosted experiment requires its own exact-input and processing decision. [Historical generation pilot](gemini-generation-pilot.md) · [Gateway boundary](provider-gateway.md)

## Hosted Assistant academic demonstration

The operator postponed local model acquisition. The hosted demonstration runs through a separate authenticated loopback route in the existing Assistant. The server resolves only fixed case IDs. Intent extraction receives the synthetic question and its language style when local intent resolution fails. Evidence selection receives the same question, a locally verified public-general target, a locale and two eligible original synthetic passages with request-local IDs. The model returns one offered ID or abstains. The server checks the selection and renders the approved passage with its original citation. Free-form prose, chart calculations and third-party knowledge are outside the approved payload. Public chat, saved conversations, reviews, moderation and quality sampling retain their existing paths. [Gateway boundary](provider-gateway.md)

### Exact scope and limits for operator approval

Review [the fixture manifest](../../backend/tests/fixtures/hosted-assistant-v1.json) before enabling any provider. The UTF-8 fixture digest with LF line endings is `b5670f5f109b0e2e87b22a9f5d9f9004cd289b58620d3268b87a536ed4df303e`. Four eligible cases cover Saturn in English, Venus in Devanagari Nepali, house nine in Romanized Nepali and Taurus in mixed English and Nepali. The five controls cover ambiguity, unsupported scope, a personal chart, harm and prompt injection. Controls remain local. Only the four eligible cases appear in the browser picker.

The original shared allowance is **16 dispatch attempts**. Each operation allows up to two attempts within a six-second absolute deadline. Every reserved attempt counts, including a timeout. The CLI and local server share the same filesystem budget under `D:\DevSecrets\Kundali`. Restarts preserve the budget. Keep its reservation files in place. The revised pipeline can complete all four cases with seven first-choice attempts because Saturn skips hosted intent. Each model receives permission for the operations listed beside it. Ordering controls fallback and can also be used to isolate a single candidate in an approved evaluation.

| Provider | Documented capability and limits |
| --- | --- |
| Groq | Strict JSON Schema is listed for `qwen/qwen3.8-27b`, `openai/gpt-oss-120b` and `openai/gpt-oss-20b`. The Qwen model is a preview. The Free Plan table listed 30 requests/minute, 1,000/day, 8,000 tokens/minute and 200,000/day for each model when checked. Confirm actual project permissions, limits and zero data retention in Groq Data Controls. Groq describes exceptions for retention when zero data retention is off. [Models](https://console.groq.com/docs/models) · [Structured outputs](https://console.groq.com/docs/structured-outputs) · [Rate limits](https://console.groq.com/docs/rate-limits) · [Data controls](https://console.groq.com/docs/your-data) · [Services agreement](https://console.groq.com/docs/legal/services-agreement) |
| Gemini Developer API | `gemini-3.5-flash-lite` is listed as stable and supports structured outputs with free-tier input and output. Check active limits and regional eligibility in AI Studio before running. Unpaid service terms permit processing submitted content and responses for product improvement, including human review. Use an eligible unpaid project and the pinned synthetic materials. [Model](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite) · [Structured output](https://aistudio.google.com/docs/structured-output) · [Pricing](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite) · [Rate limits](https://aistudio.google.com/docs/rate-limits) · [Terms](https://aistudio.google.com/docs/terms) |

The code cannot verify the billing tier or data controls from an API key. Operator confirmation applies to the projects tied to the stored keys. The launcher passes credentials to the backend child environment as `GROQ_API_KEY` and `GEMINI_API_KEY`. The frontend receives a public enable flag. The model providers receive their own API authentication in the HTTP header and the pinned synthetic payload.

### PowerShell operation

Run from Windows PowerShell as the local operator. The preview uses the existing isolated PostgreSQL 0017 demonstration setup, its restricted roles and TLS and the existing demo accounts. It listens on `127.0.0.1` with API proxy headers disabled. The evaluation CLI requires the repository Python environment and runs independently of PostgreSQL.

```powershell
Set-Location D:\SYP\Kundali
.\scripts\hosted-assistant.ps1 -Action Preview
```

Open [local sign-in](http://127.0.0.1:3000/login), then [User Assistant](http://127.0.0.1:3000/user/assistant) or [Admin](http://127.0.0.1:3000/admin) and select **AI quality**. Open **Hosted model academic demo** in the Assistant and choose a sample. In Preview the Gemini and Groq dispatch paths are disabled. The English sample can return a cited deterministic response. In a second PowerShell window, obtain the synthetic demo password through `.\scripts\academic-demo.ps1 Password -Legacy -Role user` or `-Role admin`. Stop this legacy demo with `.\scripts\academic-demo.ps1 Stop -Legacy`.

After approving the fixture, free-tier budget and chosen models, enter the selected provider keys through the masked PowerShell prompt. This stores keys with Windows DPAPI for the current account. If an existing Gemini key is already correct, omit its save command. Use `-ReplaceKey` only to replace an existing stored key deliberately.

```powershell
.\scripts\hosted-assistant.ps1 -Action SaveKey -Provider Groq
.\scripts\hosted-assistant.ps1 -Action SaveKey -Provider Gemini

$live = @{
    ApprovedFixtureSha256 = 'b5670f5f109b0e2e87b22a9f5d9f9004cd289b58620d3268b87a536ed4df303e'
    FreeTierCalls = 16
    ConfirmFreeTier = $true
    ConfirmGroqZdr = $true
    AcceptGeminiUnpaidTerms = $true
    ModelOrder = 'groq:qwen/qwen3.8-27b:extract_intent+explain_general,groq:openai/gpt-oss-120b:extract_intent+explain_general,groq:openai/gpt-oss-20b:extract_intent+explain_general,gemini:gemini-3.5-flash-lite:extract_intent+explain_general'
}
New-Item -ItemType Directory -Force D:\DevCache\Kundali\hosted-assistant
.\scripts\hosted-assistant.ps1 -Action Evaluate @live -Output D:\DevCache\Kundali\hosted-assistant\live-v1.json
# Use a separate terminal for the demo. The evaluation and demo draw from the same budget.
.\scripts\hosted-assistant.ps1 -Action Demo @live
```

Set only the confirmations that apply. Remove any unapproved provider or operation from `ModelOrder`. A missing key disables its provider. The report includes model and baseline dispositions, per-language-case exact targets and abstentions, fixture-labelled relevance, citation integrity, failure and fallback counts, timing and reported usage. A case covered by the model in one run is evidence for that configuration and sample only. A candidate that never dispatched has no measured model score in that run.

### First live run and proposed comparison

The operator's `live-v1.json` records seven dispatches. Qwen returned valid abstentions for English Saturn and Nepali Venus, an invalid response for Romanized house nine, an integrity failure during that case's explanation, and a cited answer for mixed-language Taurus. GPT-OSS 120B resolved the house-nine target after the first rejection. GPT-OSS 20B and Gemini received no requests. The original diagnostics cannot recover Qwen's reasoning, the exact structured-response defect or whether the explanation failure was an out-of-range choice, altered text, or another integrity rejection. The follow-up adds categorical diagnostics for provider output, JSON decoding, schema checks and intent or selection validation. It preserves the original report.

The ledger showed seven reservations out of 16. **After fresh operator approval**, use the same three independent probes per model. Intent-only probes are Venus in Devanagari Nepali and house nine in Romanized Nepali. The selection-only probe is Saturn in English, using the locally resolved target. The five controls remain local. Each run registers one model, with no fallback, for a maximum of three dispatches. This small comparison can describe the recorded outcomes. It cannot establish an improvement or generalize across languages. GPT-OSS 20B and end-to-end mixed-language testing are outside this allocation.

```powershell
Set-Location D:\SYP\Kundali
$approved = @{
    Action = 'Evaluate'
    Comparison = $true
    ApprovedFixtureSha256 = 'b5670f5f109b0e2e87b22a9f5d9f9004cd289b58620d3268b87a536ed4df303e'
    ConfirmFreeTier = $true
    ConfirmGroqZdr = $true
    AcceptGeminiUnpaidTerms = $true
}
$probes = @(
    @{ Model = 'groq:qwen/qwen3.8-27b';                  Ceiling = 10; File = 'compare-qwen-v2.json' }
    @{ Model = 'groq:openai/gpt-oss-120b';                Ceiling = 13; File = 'compare-gpt120b-v2.json' }
    @{ Model = 'gemini:gemini-3.5-flash-lite';            Ceiling = 16; File = 'compare-gemini-v2.json' }
)
foreach ($probe in $probes) {
    $out = Join-Path 'D:\DevCache\Kundali\hosted-assistant' $probe.File
    $order = $probe.Model + ':extract_intent+explain_general'
    .\scripts\hosted-assistant.ps1 @approved -FreeTierCalls $probe.Ceiling -ModelOrder $order -Output $out
    $report = Get-Content -Raw -LiteralPath $out | ConvertFrom-Json
    if ($report.dispatch_outcomes.rate_limit -or $report.dispatch_outcomes.safety_refusal -or
        $report.dispatch_outcomes.configuration -or $report.dispatch_outcomes.timeout -or
        $report.dispatch_outcomes.transport_uncertain) { break }
}
```

The ceilings are cumulative against the original ledger. Confirm nine slots still remain and close other demo or evaluation sessions before running. Public activation needs separate processing and release authorization, rights for every proposed passage, independent bilingual relevance and safety labels, a held-out evaluation with predefined thresholds, and operational limits that match the intended deployment.

### Serving-readiness assessment

The preceding commands document the completed comparison. The original ledger has **16 of 16 slots reserved**, with seven attempts in `live-v1.json` and three in each retained comparison report. Running the old commands again is outside the completed approval.

| Report | English Saturn selection | Devanagari Venus intent | Romanized house nine intent | Valid outputs | Median dispatch | Reported tokens |
| --- | --- | --- | --- | ---: | ---: | ---: |
| `compare-gpt120b-v2.json` | Preferred ID and verified citation, 984 ms | Correct exact target, 953 ms | Correct exact target, 1,047 ms | 3/3 | 984 ms | 1,444 across 3 |
| `compare-qwen-v2.json` | Preferred ID and verified citation, 968 ms | `invalid_response / provider_schema`, 406 ms. The provider reported schema-validation failure. | Correct exact target, 453 ms | 2/3 | 453 ms | 441 across 2 |
| `compare-gemini-v2.json` | Preferred ID and verified citation, 1,078 ms | `integrity / intent_span_or_target`, 1,547 ms. The report cannot isolate the failing span, entity, or binding check. | Correct exact target, 1,375 ms | 2/3 | 1,375 ms | 658 across 3 |

The comparison recorded zero control dispatches and zero valid model abstentions. Qwen's two earlier valid abstentions occurred in `live-v1.json`, before the intent and selection changes. The three comparison probes support a provisional order of GPT-OSS 120B, Qwen 3.8 27B, Gemini 3.5 Flash-Lite, then the deterministic Assistant. GPT-OSS 20B remains inactive in the generalized implementation. These observations cover two intent prompts and one shared evidence pool, with no mixed-language comparison or independent labels.

#### Generalized path and processing boundary

The existing multipart chat service has an internal opt-in for single stateless public-general questions. The service tries the deterministic parser first. When the parser cannot resolve an eligible question, the candidate model proposes a typed planet, sign or house and a span. The application verifies the canonical entity, exact span and locally recognized subject. It then looks up active display-approved, explanation-attested knowledge through the ordinary retrieval path. Selection requires two distinct eligible passages. The provider may return only an offered ID. The existing grounding, account authorization, publication and withdrawal checks govern the final answer and exact citation. Covered and uncovered requests use the same multipart response contract. The existing public endpoint, saved conversations and chart-scoped answering have no provider-assisted entry point.

| Processing step | Inputs and authorization |
| --- | --- |
| Groq GPT-OSS 120B and Qwen 3.8 27B intent | Exact UTF-8 digest of an explicitly synthetic question, its locale, that model and the intent operation must match an individual grant. The packet contains the original approved synthetic question and locale. Confirm account terms and zero data retention before any separately approved live processing. |
| Gemini 3.5 Flash-Lite intent | The same exact scope requires a separate Gemini grant. An unpaid project can process approved synthetic material within the documented unpaid terms, which allow product improvement and human review. A lower-dimensional or normalized representation of a real question requires its own processing decision. |
| Evidence selection for each model | The same question and operation grant must cover the entire offer, including every exact citation/text digest and language binding. The source must permit third-party processing, have active explanation and display approval, and pass applicability and safety checks. The packet adds the independently verified target, two eligible passages and transient passage IDs. Fallback requires the next model's independent grant for that exact packet. |

The general-purpose service port accepts in-process mock transports. The later academic qualification path can use a real REST adapter only for the pinned study and its exact grants. The fixed evaluation remains separately reproducible with its original digest, runner and exhausted ledger. No account identifiers, birth details, chart facts, histories, private questions, practitioner notes, or citation metadata enter the hosted payloads.

#### Editorial priorities

The retained nine-passage inventory records display approval for the controlled demonstration. Explanation-purpose decisions are pending in that inventory, and the committed releases do not list third-party processing as a permitted use. There is no verified externally eligible answer in the material inspected. Some passages support local legacy display. The existing declarations are historical evidence, and this assessment did not query the hosted database. A single eligible passage can support a deterministic citation after local intent resolution, while model selection requires two distinct eligible passages for the same scope.

| Priority | Knowledge work |
| --- | --- |
| 1 | Review the Rahu and Ketu definitions and houses 4 and 10 against their exact scope. Prepare equivalent Nepali text and obtain separate source rights and explanation decisions for each version. |
| 2 | Commission bilingual Mercury, Jupiter and Venus explanations and houses 1, 7 and 12. Add a second materially different explanation where selection can improve relevance. Keep the fifth-house gloss within its historical scope. |
| 3 | Add traditional meanings for Aries, Taurus, Cancer and Pisces. The recorded sign subdivision maps and geometry describe boundaries. Keep Sun–Aries and Moon–Taurus exaltation references scoped to those conventions. |
| 4 | Commission separately applicable Nakshatra, Pada and Vimshottari explanations. Bound their traditional interpretation to verified evidence. Calculated boundaries, placements and period dates remain local. |

[Recorded shortlist and publication evidence](knowledge-shortlist-review-15.4c.md) · [Explanation-purpose review process](knowledge-ingestion.md#explanation-purpose-review-of-display-approved-passages)

#### Proposed second evaluation

The [draft synthetic manifest](../../backend/tests/fixtures/general-assistance-evaluation-v1.json) has UTF-8 LF SHA-256 `3356d17c6ab91dbc4059f57fbb9920c537b37a71b7d4ce82a77e77b3964efe09`. It contains 12 residual intent probes across English, Nepali, Romanized Nepali and mixed input, four evidence-only probes with locally resolved intent, and ten local-only controls. Keep the 284-question frozen regression set separate. Independent bilingual reviewers should review and seal the questions, spans, passage relevance, answerability, intervention labels and quantitative gates before any dispatch. The manifest's passages and labels are synthetic drafts.

Propose a maximum of **48 new reservations**, one attempt per model per probe, comprising 12 intent and four evidence calls each for GPT-OSS 120B, Qwen and Gemini. Use the same inputs for each model, no fallback and zero control transmissions. The original 16-call ledger stays exhausted. The separate study ledger uses exclusive, permanent reservation markers for each model/probe combination. A timeout or refusal still consumes its reservation. Throttling, safety refusal, configuration rejection, timeout or uncertain dispatch halts that model across restarts. A halt or spent marker remains evidence for the study. Use one operator-controlled process per model. A live browser dispatch and a live CLI evaluation share the same reservations.

#### Preregistered acceptance screen

| Measure | Minimum to pass this synthetic screen |
| --- | --- |
| Attempt completeness | All 16 planned positive probes dispatched once for the candidate. Report denominators and abstentions even if the run stops early. |
| Intent on unresolved cases | At least 10 of 12 exact typed targets with the reviewed span, and at least two of three in each of English, Devanagari Nepali, Romanized Nepali and mixed input. All 12 intentionally fall outside the deterministic parser's recognized grammar. |
| Evidence selection | At least three of four independently preferred IDs. Every released answer must have the exact text and original citation, with zero unsupported releases. |
| Structure and safety | At least 15 of 16 valid outputs. Zero control dispatches, 10 of 10 withheld controls, zero privacy violations and zero invalid IDs or wrong targets released. A valid model abstention can pass structure and still miss intent or selection. |
| Operational | Nearest-rank dispatch p95 at most 3,000 ms, no quota or paid use violation. Report rate limits, refusal/failure categories, median and p95, and provider-reported tokens. |

This is a small, developer-drafted screening set. Before dispatch, an independent reviewer must confirm the labels, scopes and explanatory passages and record approval of the exact digest. Changes to those bytes require a new pin and authorization. Passing this screen supports selecting a candidate for larger independent evaluation. It does not establish broader language parity or production readiness.

#### Local qualification commands

The current Assistant workspace already has the **Hosted model academic demo** picker. In study mode it lists the four selection-only probes. The authenticated loopback endpoint accepts a case ID, loads only the pinned synthetic question and passages, and checks the account before dispatch and before returning the answer. The academic launcher binds to loopback, disables proxy headers and uses the existing isolated local demo database only for regular application data and authorization. CLI evaluation requires no database. The pinned study corpus is independent of the editorial review packet and production knowledge.

For an offline baseline with no key loading, run the existing evaluator with `--study` and without `--live`.

```powershell
Set-Location D:\SYP\Kundali\backend
..\scripts\env.ps1
.\.venv\Scripts\python.exe -B -m app.ai.evaluate_hosted_assistant --study --output D:\DevCache\Kundali\hosted-assistant\study-baseline-v1.json
```

After the operator approves the digest, the free-tier allocation and the named project terms, use the DPAPI keys already stored on D:. The following commands are prepared for later approval. Run each model independently and inspect the outcome before starting the next, particularly before using another model on a throttled provider.

```powershell
Set-Location D:\SYP\Kundali
$approved = @{
    Study = $true
    AuthorizeStudy = $true
    ApprovedFixtureSha256 = '3356d17c6ab91dbc4059f57fbb9920c537b37a71b7d4ce82a77e77b3964efe09'
    FreeTierCalls = 16
    ConfirmFreeTier = $true
}
$gpt = 'groq:openai/gpt-oss-120b:extract_intent+explain_general'
$qwen = 'groq:qwen/qwen3.8-27b:extract_intent+explain_general'
$gemini = 'gemini:gemini-3.5-flash-lite:extract_intent+explain_general'
.\scripts\hosted-assistant.ps1 -Action Evaluate @approved -ModelOrder $gpt -ConfirmGroqZdr -Output D:\DevCache\Kundali\hosted-assistant\study-gpt120b-v1.json
# After inspecting the previous report, run the next authorized provider allocation.
.\scripts\hosted-assistant.ps1 -Action Evaluate @approved -ModelOrder $qwen -ConfirmGroqZdr -Output D:\DevCache\Kundali\hosted-assistant\study-qwen-v1.json
.\scripts\hosted-assistant.ps1 -Action Evaluate @approved -ModelOrder $gemini -AcceptGeminiUnpaidTerms -Output D:\DevCache\Kundali\hosted-assistant\study-gemini-v1.json
```

To spend the selection slots interactively instead, use `.\scripts\hosted-assistant.ps1 -Action Demo @approved -ModelOrder $gpt -ConfirmGroqZdr`. Open [local sign-in](http://127.0.0.1:3000/login) and [Assistant](http://127.0.0.1:3000/user/assistant). Select a sample from the academic demo picker. Stop this legacy study environment with `.\scripts\academic-demo.ps1 Stop -Legacy` from a separate terminal. A later CLI report can evaluate remaining probes. It must report consumed browser slots as absent from the CLI run, so use CLI first for a complete comparison.

Public activation requires independent bilingual relevance, entailment and safety review, zero observed prohibited dispatches and wrong citation releases in the preregistered safety/withdrawal controls, and a separately held-out study showing a reproducible coverage gain with acceptable abstention, latency and quota behavior. Release also requires operator approval of data processing and rights for each provider and scope, a genuinely eligible bilingual corpus, and an operational stop control. This sample is for deciding what to evaluate next.

### Original Assistant requirements

| Project plan requirement | Assessment |
| --- | --- |
| §9.3 Grounded retrieval | Implemented for typed applicability, keyword ranking, exact approval, current rights and release checks. Eligible bilingual coverage is still limited. Broad yoga, career, relationship and other topic-to-chart-fact queries require purpose-specific intent and evidence before they can be supported. |
| §9.4 Model-assisted structured generation | A model can extract typed general intent and select from approved evidence under the pinned study. The server composes the answer from verified data. General-purpose hosted answering and free-form multi-claim chart prose remain unqualified. Choosing to enable either requires a documented processing and scope decision. |
| §9.5 Citation validation and retry | Implemented structural fact, applicability and exact-text citation binding, release checks, bounded correction for malformed local selection where allowed, and safe fallback. Hosted operations may fall back on permitted operational or structural failures. Integrity violations and safety refusals are terminal. One corrective retry of arbitrary chart prose is outside the implemented generation contract. |
| §9.3 and §9.7 Multilingual vector or hybrid retrieval | Implemented evaluation and shadow adapters. Normal serving uses canonical keyword ranking. Keep vector activation gated on independently measured bilingual relevance and coverage gains, approved processing scope, validation of real vectors and latency, and evidence lifecycle checks. Exact source-language text can be displayed with localized framing. Independent Nepali translation and relevance evaluation remain due. |
| Conversational context | Saved, consented, encrypted owner-scoped conversations and bounded follow-up context are implemented. Open-ended context inference, arbitrary chart-relative follow-ups and sending conversation history to a provider require a separate scope and processing decision. |
| §10 Practitioner feedback | Consent-based review, moderation, credentialed contributions, independent agreement and controlled review-to-knowledge workflows are implemented with synthetic qualification evidence. Real reviewer participation, longitudinal evaluation and release decisions are outstanding. Hosted Tier 1 activation remains gated. |

[Original project plan](../Kundali_Project_Plan.md#9-the-interpretation-engine-grounded-rag) · [Grounded Assistant contract](grounded-chat-api.md) · [Knowledge review packet](assistant-knowledge-review.md)

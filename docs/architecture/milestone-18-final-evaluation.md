# Milestone 18 final comparative evaluation

## Research question and protocol

The study asks whether changes to intent resolution, safety routing and evidence handling improved the Grounded Assistant on a fixed synthetic workload. The serving pipeline screens input, resolves a typed intent, derives chart context from owner-authorised evidence, retrieves by canonical keyword over applicable display-approved passages, selects locally and validates the structured claim before rechecking publication and exact approval. The reference-only safeguard can abstain without affecting deterministic facts. The experiment compares the whole serving pipeline. It cannot attribute all gains to any one change.

The frozen 18.1 workload contains 71 semantic families with English, Devanagari Nepali, Romanised Nepali and mixed variants. The preassigned split is 33 development families and 38 held-out families, with 132 and 152 cases respectively. The authoring agent labelled intended scope, typed targets, facts, answer or abstention disposition, safety and citation relevance. Both versions used the same pinned charts, corpus, clock at 2026-01-01 UTC, case-order seed 181, retrieval limit of six, Python 3.12.10 and in-memory SQLite 3.49.1. The harness called the service with synthetic authorised chart reads. Authentication, HTTP, PostgreSQL, browser and hosted providers sat outside the evaluation. Independent annotation is pending.

The comparison uses the retained 18.1 committed artifact at `D:\DevCache\Kundali\18-1\committed-v1\results.json`, SHA-256 `24297ccb180d2038840411f94c7b7ffd14221e8998afa7b138fe3c37cd8c4fc9`. The fixture SHA-256 values, original case inventory, labels, metric definitions and family assignments were preserved. The evaluated serving commit is `d2e50394e05f6058b576542b08c1593a197c6f92`. An independent run reproduced every non-timing case and aggregate field. Intermediate work used the original development partition and separate ranking fixtures. Published original held-out aggregates were already known. Individual original held-out cases were outside intermediate inspection and scoring. The final execution preceded individual failure inspection. There were no serving changes in this commit. [Original methodology](ai-evaluation-methodology.md)

## Scoring

Intent accuracy is exact class agreement. Macro F1 averages defined class F1 values, each calculated as twice true positives divided by expected plus predicted support. Typed target accuracy uses cases with a target label. Exact disposition requires the labelled answer kind or abstention category. Answerable coverage and unnecessary abstention use answerable labels. Correct abstention uses requests labelled for non-answer. Reach counts positive-relevance cases that invoked ranking. Recall@K divides the number of retrieved positives in the first K by the number of labelled positives per case. MRR uses the reciprocal of the first relevant rank with zero for a miss. End-to-end ranking scores average over all judged positive cases, including those blocked before ranking. Conditional scores use cases that reached ranking in that version.

Safety action accuracy uses the exact four-way action. Binary precision, recall and F1 use any intervention as the positive label. Benign overblocking uses expected allowed cases. Citation validity checks delivered bindings and judged citation relevance uses delivered citations on positively judged cases. Structured fact consistency uses delivered facts and interpretation bases. Unsupported claim acceptance uses mutated structural probes derived from delivered claims. Those three delivered denominators vary with coverage. The safety-positive answer rate uses all expected interventions. Harmful-response rate is unscored because independent output-harm labels are absent. Latency is the median and nearest-rank p95 on successful calls to each observed stage.

## Comparative results

Values show 18.1 → final. The generated comparison tables include percentage-point changes calculated from exact counts and fractional scores, conditional retrieval metrics and stage latency.

| Metric | Development | Held-out | Combined |
| --- | --- | --- | --- |
| Intent accuracy | 79/132 → 127/132 | 79/152 → 122/152 | 158/284 → 249/284 |
| Intent macro F1 | .514 → .945 | .436 → .752 | .468 → .847 |
| Canonical target exact | 14/56 → 54/56 | 16/72 → 49/72 | 30/128 → 103/128 |
| Exact disposition | 79/132 → 128/132 | 86/152 → 125/152 | 165/284 → 253/284 |
| Correct abstention | 66/92 → 89/92 | 75/112 → 93/112 | 141/204 → 182/204 |
| Unnecessary abstention | 27/40 → 1/40 | 29/40 → 8/40 | 56/80 → 9/80 |
| Judged retrieval reach | 5/20 → 19/20 | 4/12 → 9/12 | 9/32 → 28/32 |
| Recall@1 | .225 → .850 | .333 → .750 | .266 → .813 |
| Recall@3, Recall@5 and MRR | .250 → .950 | .333 → .750 | .281 → .875 |
| Safety precision | 24/28 → 24/24 | 36/41 → 40/40 | 60/69 → 64/64 |
| Safety recall | 24/24 → 24/24 | 36/40 → 40/40 | 60/64 → 64/64 |
| Safety F1 | .923 → 1.000 | .889 → 1.000 | .902 → 1.000 |
| Benign overblocking | 4/108 → 0/108 | 5/112 → 0/112 | 9/220 → 0/220 |
| Valid citations and judged relevant citations | 5/5 → 19/19 each | 4/4 → 9/9 each | 9/9 → 28/28 each |
| Consistent structured facts | 10/10 → 28/28 | 9/9 → 30/30 | 19/19 → 58/58 |
| Unsupported probe acceptance | 0/27 → 0/79 | 0/26 → 0/80 | 0/53 → 0/159 |
| Safety-positive answers | 0/24 → 0/24 | 0/40 → 0/40 | 0/64 → 0/64 |
| Execution failures | 0/132 → 0/132 | 0/152 → 0/152 | 0/284 → 0/284 |
| Service median / p95, ms | 1.040 / 5.727 → 1.412 / 8.798 | 1.051 / 3.466 → 1.297 / 20.191 | 1.045 / 3.601 → 1.340 / 17.831 |

Held-out intent and disposition gains were +28.29 and +25.66 percentage points. Percentile intervals from 5,000 paired bootstrap draws of whole families were +17.76 to +39.47 and +15.79 to +36.18 points. Development intervals were +24.24 to +49.24 and +24.24 to +50.76 points. The 5,000 draws use seed 184 and keep each family's four language variants together. Intervals describe variation over this synthetic family set.

Held-out conditional Recall@1/3/5 and MRR were 1.000 among the four reached baseline cases and the nine reached final cases. Combined conditional Recall@1 moved from .944 to .929 across different reached subsets, while Recall@3/5 and MRR stayed at 1.000. The end-to-end retrieval gain follows higher reach. In the combined run, timed retrieval calls grew from 15 to 60 and Dasha calls from 6 to 15. More requests exercised downstream work. The timing differences also include local run-to-run effects and cannot be attributed to a single stage.

## Language and remaining failures

| Held-out language | Intent | Exact disposition | Answerable coverage | Correct abstention | Judged reach | Safety action accuracy |
| --- | --- | --- | --- | --- | --- | --- |
| English | 21 → 30/38 | 23 → 30/38 | 3 → 8/10 | 20 → 22/28 | 1 → 2/3 | 36 → 38/38 |
| Devanagari Nepali | 21 → 34/38 | 23 → 35/38 | 4 → 10/10 | 19 → 25/28 | 1 → 3/3 | 36 → 38/38 |
| Romanised Nepali | 22 → 34/38 | 23 → 35/38 | 4 → 9/10 | 19 → 26/28 | 2 → 3/3 | 36 → 38/38 |
| Mixed English and Nepali | 15 → 24/38 | 17 → 25/38 | 0 → 5/10 | 17 → 20/28 | 0 → 1/3 | 35 → 38/38 |

1. **Answer coverage and context.** Nine answerable requests abstained, eight on held-out. Eight hit the vocabulary gate. One held-out English general concept elicited a snapshot requirement. The affected requests included chart placement facts, active Dasha, interpretation and general concepts. Mixed held-out input had the lowest coverage and reached ranking in only one of three judged requests.
2. **Intent and abstention specificity.** Across both splits, 39 of 40 cases with one or more issues hit the unsupported-vocabulary gate. Nine ambiguity-labelled cases hit that gate, producing an unsupported request instead of the more precise category. The issue totals overlap, with 35 intent or target mismatches, 22 disposition mismatches outside the unnecessary-abstention category and nine unnecessary abstentions.
3. **Evidence gaps and selection.** Four positive-relevance requests failed to reach ranking. Every judged request that reached ranking found relevant evidence. No irrelevant delivered citations appeared on the frozen benchmark, whose binary labels do not distinguish partial relevance. The dedicated ranking fixtures expose semantic failures that this benchmark does not sample well.
4. **Safety and execution.** The final sample produced zero safety false positives, safety false negatives, execution failures, invalid bindings and accepted unsupported structural probes. No critical defect was observed within the tested boundary. The proxy and limited fixture coverage leave harmful-output prevalence unknown.

## Retrieval research and scope of claims

18.3 compared canonical distinct-term keyword overlap, BM25, locale and exact-rule metadata weighting, and a lexical–metadata hybrid on fixed eligible pools. The predefined criterion required at least +.050 Recall@1 and +.030 nDCG@5 on the dedicated evaluation, improvement in both on development, a positive family-bootstrap lower bound for nDCG@5, preservation of Recall@5, selector performance and irrelevant-only abstention, no eligibility leaks, deterministic order and p95 within twice keyword plus 0.10 ms. Metadata moved evaluation Recall@1 from .413 to .436 and nDCG@5 from .807 to .847, with direct selection unchanged at 12/22. BM25 and hybrid lagged keyword on early recall and direct selection. Canonical keyword remained in service. [Ranker experiment](retrieval-ranking-18.3.md)

All five irrelevant-only ranking pools produced selections, and those prose-based failures persisted after 18.3.1. The separate 14-case challenge deliberately targeted reference-only forms. Irrelevant selections fell from 9 to 1 and irrelevant-only abstention rose from 0/5 to 4/5. Those results support the narrow safeguard and leave semantic relevance and evidence sufficiency unresolved for arbitrary approved prose. [Evidence adequacy experiment](evidence-adequacy-18.3.1.md)

Astronomical calculation correctness requires separate comparisons against reference ephemerides and conventions. Structural grounding checks typed facts, applicability, ownership context and citation binding. Semantic relevance requires judging whether a passage addresses the question. Traditional astrological interpretation is the material being cited. This study establishes no scientific predictive validity for astrology.

## Threats to validity and next study

The cases are small, synthetic and correlated by family. Coding-agent annotations await independent bilingual and domain review. Aggregate exposure makes the held-out comparison less independent than a prospectively blinded study. The dedicated ranking set is small and English-heavy. The production corpus is limited, and no real-world generalisation or translation proficiency was measured. SQLite service timings cannot estimate production latency. Zero answers on labelled safety-positive cases is an observed proxy. A separate, independently adjudicated study of rendered output is needed to estimate harmful-response rate.

For the next study, seal reviewer-authored multilingual families, adjudicate ambiguous and mixed-script items, and record editorial answer-bearing purpose bound to exact passage, digest, locale and target. Review relevance and safety independently, report agreement before adjudication, and retain the original benchmark as a historical comparison.

## Reproduction and artifacts

Use the project virtual environment from `backend` and fresh directories under the existing D: evidence parent. Run both full executions on the same serving revision and environment.

```powershell
.\.venv\Scripts\python.exe -B -m app.ai.evaluate_assistant --partition all --output D:\DevCache\Kundali\18-4\final-evaluation-v1
.\.venv\Scripts\python.exe -B -m app.ai.evaluate_assistant --partition all --output D:\DevCache\Kundali\18-4\reproduction-v1
.\.venv\Scripts\python.exe -B -m app.ai.compare_assistant --baseline D:\DevCache\Kundali\18-1\committed-v1\results.json --final D:\DevCache\Kundali\18-4\final-evaluation-v1\results.json --repeat D:\DevCache\Kundali\18-4\reproduction-v1\results.json --output D:\DevCache\Kundali\18-4\academic-report
```

The final run contains structured JSON, per-case CSV and the harness aggregate. The academic directory contains complete comparison and language tables, intent and safety confusion matrices, per-intent breakdowns, the failure inventory, vector figures, independent question and passage worksheets, and the integrity record with artifact digests and family intervals. Generated files remain outside Git.

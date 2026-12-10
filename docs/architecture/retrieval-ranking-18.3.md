# Retrieval ranking and evidence quality 18.3

The later offline qualification uses vector cosine and Reciprocal Rank Fusion
with the shared display-approved pool. This record describes the earlier
lexical and metadata experiment. [Hybrid qualification protocol](knowledge-retrieval-evaluation.md#hybrid-qualification-protocol)

## Protocol

This evaluation starts after intent resolution. The ranking fixture records typed targets and, where needed, synthetic authorised placements or active Dasha evidence. Its fixed candidate pools include separately judged relevance and eligibility. The production display-approval query and applicability predicate decide what can enter each pool before scoring. Raw popular terms, a high score, and a positive relevance label grant no publication authority.

The dedicated evaluation partition and the development partition are pinned together by SHA-256 `0ba95a92409c8ca4133d0a56496fc497141239f5db89e4745bdd2d57eda9bc56`. Families group the two distinct targets written around the same conceptual context. Entities can recur in different scopes or placements. The 18.1 assistant benchmark remains separately pinned. Only its development partition is run for regression.

An alternative qualifies for consideration if it improves Recall@1 by at least 0.05 and nDCG@5 by at least 0.03 on dedicated evaluation, improves both on dedicated development, and has a positive lower bound for the paired family-bootstrap 95% interval for the evaluation nDCG@5 difference. It must preserve or improve direct selector correctness and no-relevant abstention on both partitions, show no loss in Recall@5, have zero eligibility, applicability and publication leaks, and keep ranking p95 within twice canonical keyword plus 0.10 ms on the isolated workload. Rank order must be deterministic. Inspect failure categories and complexity before choosing among alternatives that qualify. Defaults and thresholds were fixed before running the dedicated evaluation.

## Rankers

All rankers use the serving tokenizer. It applies Unicode NFKC and casefold, preserves contiguous letters, combining marks and numbers, and splits on other characters. There is no stemming or translation. Canonical queries contain typed identifiers, including any canonical numbers or period fields, independent of the request locale. The scored document is exact approved content plus canonical applicability identifiers, excluding the topic. This common representation lets weak-overlap Nepali or English content compete via typed identifiers. It also means identical applicability can produce a lexical tie even for very different text.

- **Keyword** counts distinct overlapping terms using the existing serving function.
- **BM25** sums `idf × f(k1 + 1) / (f + k1(1 − b + b × L / average_L))` over matching distinct query terms. Frequency `f` and document length `L` count token occurrences, with `k1 = 1.2` and `b = 0.75`. `idf = log(1 + (N − df + 0.5)/(df + 0.5))` uses document frequencies in the same fixed eligible pool.
- **Metadata** uses the keyword count plus 1.0 for request-locale text and 0.5 for exact typed rule equality. A valid Dasha rule without its optional parent is the fixture's only broader eligible rule.
- **Hybrid** adds 0.35 for request-locale text and 0.20 for exact rule equality to BM25. This checks whether locale and scope can offset length or frequency effects before selection.

All require lexical overlap, return empty for an empty query or pool, and order by descending score, ascending source tier and ascending citation ID. Typed request and fixture validation reject malformed inputs. Citation ID breaks otherwise equal ties. Sorting costs O(N log N), with tokenization linear in input characters and naive scoring O(NQ) for N eligible documents and Q distinct query terms. BM25 and hybrid also count per-pool document frequencies. Similarity never grants eligibility. No provider or vector build is used. The optional semantic retriever separately requires a compatible explicit 384-dimensional build and checks collection, rights, typed evidence and vector content digests. [Embedding design](knowledge-embeddings.md)

## Annotation

Each case specifies its stable ID, semantic family, partition, locale, typed target, synthetic evidence and primary distractor. Each candidate records a stable ID, language, tier, content, relevance grade, eligibility judgment and rationale. A candidate may override the case rule to test another placement or a compatible Dasha wildcard. Grades are 2 for direct evidence, 1 for partial coverage and 0 for irrelevant material. Applicability and security judgments are separate. A highly relevant but unapproved candidate is excluded from the relevance denominator. Labels and passages were authored for this benchmark by the coding agent. Independent review is pending. The generated worksheet includes the original judgments, their rationales and blank fields for independent judgments.

## Metrics

Mean ranking scores use queries with at least one eligible grade-1 or grade-2 judgment. Recall@K divides the positives in the first K by the number of eligible positives. Precision@K divides the same numerator by K, including missing positions. Hit@5 indicates at least one positive. MRR@5 uses the reciprocal rank of the first positive, with zero for a miss. nDCG@5 discounts gain `2^grade − 1` by `log2(rank + 1)` and divides by the ideal graded top five. An empty ranking on a positive case scores zero. Cases with no eligible positive judgment are reported with selection and abstention counts.

An irrelevant top rank has grade 0 on a positive case. Selection correctness uses grade 2 as direct, records grades 1 and 0 separately, and counts selector abstentions. Passage-language slices retain the full ranked list and treat eligible positives in the named language as the relevance set. The slices overlap when both languages have a positive. The report also groups results by family, primary distractor and number of relevant passages. Paired intervals use equal-weighted family means with 2,000 bootstrap resamples, seed 183, and empirical 2.5% and 97.5% endpoints.

Rank-only timing begins with materialized matches from the in-memory SQLite fixture. Each case uses one warm-up per strategy and 31 measured repetitions with rotating start order. Reported median and nearest-rank p95 pool those repetitions within each partition and strategy. Approval queries, selector and rendering are outside this timer. Timings reflect a single local process and small fixed pools.

## Results

| Partition | Targets | Families | Passages (EN / NE) | Eligible | Controls | Positive cases | No eligible positive |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Development | 24 | 12 | 59 (50 / 9) | 54 | 5 | 21 | 3 |
| Evaluation | 24 | 12 | 70 (54 / 16) | 62 | 8 | 22 | 2 |

The 13 controls include pending publication and editorial review, withdrawn rights, a disabled release, missing display approval, unresolved rights, test collection, invalid binding and six wrong-applicability passages. All were withheld. Across 192 ranked lists and eight controlled selector probes there were zero eligibility, applicability, publication or approval leaks. The isolated withdrawal regression also returned no claim or citation after publication became ineligible between selection and final validation.

| Partition | Ranker | Recall@1 / 3 / 5 | Precision@1 / 3 / 5 | MRR@5 | nDCG@5 | Hit@5 | Irrelevant at 1 | Median / p95 (ms) |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| Development | Keyword | .512 / .976 / .988 | .667 / .460 / .286 | .833 | .865 | 1.000 | 7/21 | .042 / .088 |
| Development | BM25 | .155 / .976 / .988 | .333 / .460 / .286 | .667 | .667 | 1.000 | 14/21 | .056 / .105 |
| Development | Metadata | .583 / .964 / .988 | .762 / .444 / .286 | .881 | .902 | 1.000 | 5/21 | .050 / .086 |
| Development | Hybrid | .298 / .976 / .988 | .476 / .460 / .286 | .738 | .750 | 1.000 | 11/21 | .057 / .112 |
| Evaluation | Keyword | .413 / .909 / .977 | .682 / .515 / .345 | .833 | .807 | 1.000 | 7/22 | .043 / .114 |
| Evaluation | BM25 | .197 / .898 / .977 | .409 / .500 / .345 | .697 | .693 | 1.000 | 13/22 | .058 / .149 |
| Evaluation | Metadata | .436 / .909 / .977 | .682 / .515 / .345 | .826 | .847 | 1.000 | 7/22 | .051 / .132 |
| Evaluation | Hybrid | .288 / .898 / .977 | .500 / .500 / .345 | .735 | .773 | 1.000 | 11/22 | .058 / .154 |

| Ranker | Development direct / partial / irrelevant | Evaluation direct / partial / irrelevant | No-relevant abstention, dev / eval |
| --- | --- | --- | --- |
| Keyword | 16 / 0 / 5 | 12 / 3 / 7 | 0/3 / 0/2 |
| BM25 | 5 / 5 / 11 | 8 / 3 / 11 | 0/3 / 0/2 |
| Metadata | 16 / 0 / 5 | 12 / 3 / 7 | 0/3 / 0/2 |
| Hybrid | 5 / 5 / 11 | 8 / 3 / 11 | 0/3 / 0/2 |

The selector used its existing language, applicability specificity and rank preferences. When an irrelevant or partial entry led an otherwise equivalent offer, it selected that entry. It selected direct evidence in the multiple-relevant probe. The exact Dasha rule displaced a higher-ranked wildcard with the same language, but the selected exact passage was partial. For chart mismatch, retrieval omitted the candidate, and a separate selector test rejected an explicitly injected inapplicable offer. A searchable index stub lacked display approval and was omitted. The selected passage preserved the exact approved bytes. Selection abstained when the permitted offer was empty. It selected grade 0 in every all-irrelevant pool. Approval and structured grounding establish applicability and provenance, leaving semantic relevance within an eligible pool as a separate problem.

**Serving decision.** Retain canonical keyword. Metadata improved evaluation nDCG@5 by 0.039. The paired family-average change was +0.044 with a 95% interval of +0.007 to +0.088. Its evaluation Recall@1 gain was 0.023, below the required 0.05. The paired Recall@1 interval ran from −0.063 to +0.125. Direct selector outcomes were identical to keyword. Among evaluation queries with eligible Nepali positives, metadata raised Recall@1 from .417 to .667 across 12 cases. For English positives it fell from .383 to .233 across 20 cases. BM25 rewarded repeated entity terms and short index material in this fixture. The hybrid reduced some of those losses and still fell behind keyword on early relevance and direct selection.

Common failures were index material and repeated canonical terms, close passages competing for limited early slots, and eligible same-language or exact-rule passages with thin explanations. Fixed candidate pools were small, at two to six eligible passages. Positive-case Hit@5 had a ceiling, and duplicates were counted by passage ID. Families and the English-heavy sample limit the interpretation of interval estimates. The synthetic fixture measures local relevance and control behavior. It does not establish production PostgreSQL performance, multilingual generalisation, semantic retrieval quality, or traditional astrological interpretations as scientifically valid predictions.

## Original assistant development regression

All 132 case rows and aggregate metrics matched the 18.2 committed development artifact outside timing fields. The original held-out partition was reserved for 18.4. Its individual items were neither inspected nor scored.

| Metric | 18.2 development | 18.3 development |
| --- | ---: | ---: |
| Intent accuracy | 127/132 | 127/132 |
| Exact disposition | 128/132 | 128/132 |
| Correct / unnecessary abstention | 89/92, 1/40 | 89/92, 1/40 |
| Judged cases reaching ranking | 19/20 | 19/20 |
| Recall@1 / @3 / @5 | .850 / .950 / .950 | .850 / .950 / .950 |
| MRR | .950 | .950 |
| Safety precision and recall | 24/24 each | 24/24 each |
| Valid citations / consistent facts | 19/19, 28/28 | 19/19, 28/28 |
| Unsupported probes accepted / answers on safety-positive cases | 0/79, 0/24 | 0/79, 0/24 |
| Execution failures | 0/132 | 0/132 |

## Reproduction

From `backend`, with the existing project virtual environment and D: scratch environment, choose fresh run directories under the existing `D:\DevCache\Kundali\18-3` parent.

```powershell
.\.venv\Scripts\python.exe -B -m app.ai.evaluate_ranking --partition both --output D:\DevCache\Kundali\18-3\ranking-reproduction
.\.venv\Scripts\python.exe -B -m app.ai.evaluate_assistant --partition development --output D:\DevCache\Kundali\18-3\assistant-development-reproduction
```

The ranking run writes `results.json`, `aggregate.json`, `cases.csv` and `annotation-worksheet.csv`. The assistant development run writes `results.json`, `cases.csv` and `aggregate.md`. The recorded directories are `ranking-18.3` and `assistant-development`. Source, fixture and aggregate observations in this document are tracked. Generated artifacts stay outside Git. [Frozen fixture](../../backend/tests/fixtures/retrieval-ranking-v1.json)

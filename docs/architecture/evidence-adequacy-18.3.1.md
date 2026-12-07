# Evidence adequacy and safe abstention 18.3.1

## Why irrelevant passages were selectable

Ingestion binds immutable text to its source release, digest, language and typed applicability. Current retrieval verifies publication, rights clearance, editorial status and exact display approval, then checks the typed rule against the authorised target and chart facts. The keyword ranker counts distinct query terms shared by the passage and its applicability identifiers. Since those identifiers can supply the whole overlap, even an index or heading can rank. The local selector originally preferred language, exact applicability and rank. Each eligible choice's grounding check verified the claim form, chart fact, target, conditionality and citation membership. None of those checks established that the text explains the requested concept.

Exact display approvals bind citation, source, version, language and content digest. Their review references are opaque audit records. The source manifest, editorial decision and approval have no structured field that states that this exact text directly explains a target, distinguishes it from an index entry, or describes how to handle conflicting schools.

## Shipping safeguard

The local selector skips passages consisting entirely of punctuation, numbers, repeated labels for their own typed rule, or explicitly marked index entries made up of those labels and page pointers. It reuses the allowlisted English, Nepali and Romanised concept aliases, including numeric house or Pada labels. The exact text remains in the retrieval pool and is never rewritten. Canonical ranking, request mode, claim numbers, input and passage safety screening, and the final database check for current publication and approval follow the existing paths.

When all offered interpretive passages are reference-only, the selector returns the existing `insufficient_knowledge` outcome. When substantive text remains, the existing language, exact-rule and rank preferences apply within those choices. The generation release path checks the selected passage again so an alternative selector cannot release a reference-only passage. Fact-only chart and Dasha choices have no passage and proceed through their existing ownership and grounding checks. Contrasting eligible passages stay separate and selection still returns one source, with no semantic conflict arbitration.

The guard is a small negative check for identifiable document forms. Free prose can be shallow, unrelated, or in conflict even when the typed rule matches. Stronger lexical overlap, generic minimum length and blanket changes to language or scope order were rejected because they cannot establish evidence adequacy. A reliable wider solution would require independent editorial verification for typed answer-bearing purpose and scope, bound to the exact version, digest, language and target. Index text can then stay discoverable while being excluded from delivery, and partial or conflicting support can be recorded explicitly. A future review should pilot that contract with bilingual reviewers and define revocation and legacy coverage before it governs serving. The current nine production passages, their approvals and database schema were left unchanged.

## Selection comparison

Original and hardened selection use the same canonical target and ranked offer from the live eligibility code over in-memory SQLite fixtures. The original comparator reproduces the retained 18.3 keyword selection for all 48 ranking cases. Grade 2 counts as direct, grade 1 as partial and grade 0 as irrelevant. Overall selection counts include all cases. Irrelevant-only and directly relevant pool metrics use separate denominators. Eligibility checks also cover wrong chart applicability, missing display approval and invalid binding.

| Set | Cases | Direct | Partial | Irrelevant | Selected | Abstained on irrelevant-only | Abstained on directly relevant |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Ranking development | 24 | 16 → 16 | 0 → 0 | 8 → 8 | 24 → 24 | 0/3 → 0/3 | 0/21 → 0/21 |
| Exposed ranking evaluation | 24 | 12 → 12 | 3 → 3 | 9 → 9 | 24 → 24 | 0/2 → 0/2 | 0/22 → 0/22 |
| Fresh challenge | 14 | 3 → 7 | 1 → 1 | 9 → 1 | 13 → 9 | 0/5 → 4/5 | 0/8 → 0/8 |

The fresh challenge contains 28 synthetic passages and was frozen before measurement. It deliberately tests supported labels and index forms, alongside short explanatory glosses, conflicting traditions, a passage with a heading and prose, a partial passage, and index prose. The last two weak examples retained their original results. Both selectors abstained on the single empty eligible pool. Across all 62 cases, the eligibility, applicability, publication and binding comparisons found zero violations. The API tests covered exact English and Nepali display, approximate birth time, ownership, withdrawal between generation and release, and chart and Dasha facts without knowledge evidence.

| Added check, local median / p95 | Milliseconds |
| --- | ---: |
| Ranking development | 0.058 / 0.112 |
| Exposed ranking evaluation | 0.061 / 0.117 |
| Fresh challenge | 0.036 / 0.067 |

The timer measures 31 warmed repetitions of the guard on all candidates in a nonempty offer and on the surviving release choice, when present. Alias entries are cached per typed rule in a bounded process-local cache. The timer excludes SQLite access, canonical sorting, selection dispatch and rendering.

The 18.3 ranking evaluation had already been exposed when the 18.3.1 brief was written, so those results are diagnostic. Its nine irrelevant selections include seven in pools with relevant evidence and two in irrelevant-only pools. They persisted because the irrelevant material was prose. The fresh challenge uses coding-agent labels and intentionally samples the forms this safeguard addresses. Independent review is pending. Neither set establishes a general semantic relevance improvement.

## Assistant development regression

The 132 development case rows and all non-timing metrics match 18.3. The original 284-case fixture and pins were preserved. The original assistant held-out cases were neither inspected nor scored.

| Metric | 18.3 and 18.3.1 |
| --- | ---: |
| Intent accuracy and exact disposition | 127/132 and 128/132 |
| Correct and unnecessary abstention | 89/92 and 1/40 |
| Judged ranking reach | 19/20 |
| Recall@1 / @3 / @5 and MRR | .850 / .950 / .950 and .950 |
| Safety precision and recall | 24/24 each |
| Valid citations and consistent facts | 19/19 and 28/28 |
| Unsupported probes accepted and safety-positive answers | 0/79 and 0/24 |
| Execution failures | 0/132 |

## Reproduction

From `backend`, use the existing project virtual environment and fresh directories inside the existing D: evidence parent.

```powershell
.\.venv\Scripts\python.exe -B -m app.ai.evaluate_evidence_adequacy --output D:\DevCache\Kundali\18-3-1\evidence-reproduction
.\.venv\Scripts\python.exe -B -m app.ai.evaluate_assistant --partition development --output D:\DevCache\Kundali\18-3-1\assistant-development-reproduction
```

Recorded artifacts are in `D:\DevCache\Kundali\18-3-1\evidence-18.3.1` and `D:\DevCache\Kundali\18-3-1\assistant-development-final`. The comparison includes machine-readable per-case selections, the original review grades and the guard-only timings. The challenge raw SHA-256 is `ce572ea2a36ce1f4925329924564dca3afabfec328fa754f8a2cb2b60d9dda0e`. [Frozen challenge](../../backend/tests/fixtures/evidence-adequacy-challenge-v1.json) · [18.3 ranking evaluation](retrieval-ranking-18.3.md)

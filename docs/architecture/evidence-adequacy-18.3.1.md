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

## Reviewed explanation purpose

The hybrid qualification found two no-answer families with eligible but
irrelevant prose. On development, the Capricorn pool contained labels, an
index, and a sentence about changing the font of a glossary file. On the
previously inspected evaluation split, the Aquarius pool contained labels,
an index, and a sentence about a typo in a filename. Each family had four
input-language variants. The older reference-only guard excluded the labels
and index forms. The remaining complete sentences passed that guard, and
their typed metadata alone supplied canonical keyword overlap.

| Check | Decision it supports |
| --- | --- |
| Publication eligibility | The release and chunk can be displayed under current rights, editorial state and exact-text approval. |
| Typed applicability | The rule matches the requested concept or authorized computed fact. |
| Specificity | The rule concerns the exact placement or Dasha context when the narrower rule is available. |
| Passage sufficiency | A reviewer attests that this exact passage explains this typed concept, and the existing reference-only and safety guards still apply. |
| Semantic relevance | Whether the actual prose addresses the user's question. The attestation is an editorial judgment about the typed concept. |
| Semantic entailment | Whether a conclusion follows from the actual passage. The system serves the exact excerpt and does not attempt to prove entailment. |

For `parts-v1`, the display-approval action accepts an optional typed
`explanation_for` rule. An authorized publisher supplies it after reviewing
the exact text for that purpose. The rule must equal the chunk's immutable
applicability. Bare reference-only text fails the attestation check. The
existing approval binds the citation revision, text digest and language. A
versioned rule fingerprint in that same approval record binds the attestation
to the rule. No migration or default backfill is required. Existing display
approvals without this attestation are withheld from `parts-v1`. The original
single-claim format continues to use the earlier reference-only guard.
Ordinary editorial and display-approval lifecycle operations still govern
eligibility. The gate is independent of the requested interface language.

### Offline replay and coverage cost

The replay used the pinned hybrid fixture, existing SQLite evaluator and
unchanged developer labels. Both methods below retain the evaluator's typed
target comparison protocol. The app only uses canonical ranking. All passages
in the pinned fixture predate purpose attestations, so the strict pool was
empty for both splits. False abstention counts answerable requests with no
selection. Relevance counts relevant selections over all selections.

| Split and method | Correct no-answer abstention | Relevant selection | False abstention |
| --- | ---: | ---: | ---: |
| Development, original baseline | 1/4 | 5/13 | 6/16 |
| Development, canonical baseline | 0/4 | 12/20 | 0/16 |
| Development, with attestation gate | 4/4 | 0/0 | 16/16 |
| Previously inspected evaluation, original baseline | 1/4 | 5/15 | 8/20 |
| Previously inspected evaluation, canonical baseline | 0/4 | 16/24 | 0/20 |
| Previously inspected evaluation, with attestation gate | 4/4 | 0/0 | 20/20 |

Unsupported requests accepted were 0/4 per split and mode. No applicability
or publication violation was observed. Withholding all unattested passages
demonstrates the admission rule and its coverage cost. The data provide no
estimate of ranking quality on a purpose-reviewed corpus. Fresh synthetic API
regressions exercise two separately attested passages with distinct citations,
an unattested same-topic editorial passage, absent evidence, a wrong target,
and withdrawal or mutation before release. Both purpose-reviewed passages in
the mixed chart/general case were selected (2/2, with 0/2 false abstentions).
The distinct chart interpretation case also selected both intended passages
(2/2), each against its own placement. The mixed response served exact English
passages in the Nepali interface. These are
developer-authored engineering checks. Independent review of purpose and
semantic relevance remains open. [Baseline evaluation](knowledge-retrieval-evaluation.md#hybrid-qualification-protocol)

### Existing-approval lifecycle check

Five independently seeded synthetic chat fixtures exercised the transition on existing display approvals. Two were relevant explanations for the requested typed concept. Three called for abstention: irrelevant complete prose with applicable metadata, an index entry, and unsafe complete prose. Before review, `parts-v1` withheld all five. Correct abstention was 3/3 and false abstention was 2/2. The two relevant passages remained answerable in the legacy format.

Both relevant passages produced the intended citations after attestation (2/2, false abstention 0/2). The index entry and unsafe prose failed review validation (2/2 withheld). The test deliberately applied a mistaken synthetic attestation to the irrelevant sentence. Its valid binding let it through, for 2/3 correct abstentions and 2/3 relevant citation selections across the five cases after the attempted transitions. These are developer-labelled checks of the eligibility and release contract. Independent semantic evaluation requires independently reviewed scope, relevance and entailment judgments. [Administrative review workflow](knowledge-ingestion.md#explanation-purpose-review-of-display-approved-passages)

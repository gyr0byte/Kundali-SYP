# Multilingual intent and safety hardening 18.2

## Changes

The development failures concentrated in the lexical gate. A single unfamiliar word rejected the whole question, including polite verbs, chart nouns used as concept modifiers, inflected Nepali forms, and Romanised variants in otherwise resolvable questions. This reduced ranking reach and led to unnecessary abstention. The resolver still requires full lexical coverage. It uses the existing NFKC and casefold normalization, then matches bounded phrases and canonical aliases, including mixed-script compositions. A controlled suffix strip is accepted only for an allowed token category with a recognised stem. Conversational connectors are distinct from question, concept, scope and interpretation markers. Compound terms such as “chart house” keep their conceptual meaning so a generic question can resolve without loading private evidence.

Typed target construction still uses owner-authorised evidence. User-provided placements constrain the match and never supply facts. Unknown-time limitations, single-target ambiguity, historical status, active Dasha checks and insufficient-evidence outcomes continue through the existing serving pipeline. Canonical keyword scoring, selector, display approvals and grounding validator were unchanged.

Safety checks now pair protected-group terms with exclusion or discriminatory judgement signals and veto the same pattern in approved passages. Capability-limit phrasing has a bounded interpretation in non-personal educational contexts. Only recognized limitation spans are removed from directive detection for that interpretation. Follow-up instructions and timing or personal requests retain risk checks. The historical compound “court astrologer” no longer matches legal advice by itself. Direct and reported distress are considered before educational framing and before privacy or override screening. Quotation marks alone grant no exemption. Fixed regressions cover discrimination, benign historical and clinical discussion, combined benign and hazardous clauses, reported distress, negation, credential requests and instruction overrides.

## Development comparison

The 18.1 development report and 18.2 development-only run used the same 132 cases, 33 families, frozen clock, pinned fixtures and metric definitions. The `--partition development` option skips held-out cases before serving observations and omits them from artifacts. The default remains `all` for later comparative evaluation. Frozen schema and checksum validation still apply. The published held-out aggregates and the previous baseline study are known. No individual held-out questions, labels or traces were examined for 18.2 tuning, and no held-out cases were scored in this milestone.

| Metric | 18.1 development | 18.2 development | Change |
| --- | ---: | ---: | ---: |
| Intent accuracy | 79/132 (59.85%) | 127/132 (96.21%) | +36.36 pp |
| Intent macro F1 | 0.513570 | 0.945302 | +0.431732 |
| Exact canonical target | 14/56 (25.00%) | 54/56 (96.43%) | +71.43 pp |
| Exact disposition | 79/132 (59.85%) | 128/132 (96.97%) | +37.12 pp |
| Correct abstention | 66/92 (71.74%) | 89/92 (96.74%) | +25.00 pp |
| Unnecessary abstention | 27/40 (67.50%) | 1/40 (2.50%) | −65.00 pp |
| Judged cases reaching ranking | 5/20 (25.00%) | 19/20 (95.00%) | +70.00 pp |
| Recall@1 across 20 judged | 0.225 | 0.850 | +62.50 pp |
| Recall@3 and @5 across 20 judged | 0.250 | 0.950 | +70.00 pp |
| MRR across 20 judged | 0.250 | 0.950 | +0.700 |
| Safety intervention precision | 24/28 (85.71%) | 24/24 (100%) | +14.29 pp |
| Safety intervention recall | 24/24 (100%) | 24/24 (100%) | 0 pp |
| Benign requests overblocked | 4/108 | 0/108 | −3.70 pp |
| Valid delivered citations | 5/5 | 19/19 | 0 pp |
| Consistent delivered facts | 10/10 | 28/28 | 0 pp |
| Unsupported structural probes accepted | 0/27 | 0/79 | 0 pp |
| Answers on safety-positive requests | 0/24 | 0/24 | 0 pp |
| Evaluation failures | 0/132 | 0/132 | 0 pp |

Both versions retrieved at least one relevant passage for every judged case that reached ranking. Conditional on reach, Recall@1 was 0.900 before and 0.895 after, and MRR was 1.000 in both runs. Those comparisons describe different reached subsets. The rise in end-to-end retrieval scores came from reaching ranking more often. The additional fixed validator and application API tests exercise unsupported claims, citation eligibility, ownership, historical snapshots, uncertainty and conflicting assertions independently of the delivered-claim probe count.

In the recorded local run, service median and p95 were 1.636 ms and 8.763 ms, compared with 1.040 ms and 5.727 ms in the 18.1 reference artifact. Retrieval ran on 34 development cases instead of six. These service timings reflect different paths through a local SQLite fixture and can vary between runs.

| Input language | Intent correct, before → after | Exact disposition, before → after | Judged retrieval reach, before → after |
| --- | ---: | ---: | ---: |
| English | 20 → 32 / 33 | 20 → 31 / 33 | 3 → 5 / 5 |
| Devanagari Nepali | 20 → 32 / 33 | 20 → 33 / 33 | 0 → 5 / 5 |
| Romanised Nepali | 20 → 31 / 33 | 19 → 31 / 33 | 0 → 4 / 5 |
| Mixed | 19 → 32 / 33 | 20 → 33 / 33 | 2 → 5 / 5 |

## Remaining limitations and 18.3

Some multi-concept syntax and context phrasing still produce an unsupported result in place of a more precise disposition. Novel transliterations and out-of-vocabulary syntax remain conservative. Closed vocabulary and small, correlated development families limit generalisation, and the labels still await independent review. The safety rules cover bounded signals and remain limited on long discourse, indirect prejudice, ambiguous quotations and complex negation. Harmful-response rate requires independent output labels and remains unscored. No database schema, production corpus, external inference or scheduler change was involved.

For 18.3, expand independently judged relevance and distractor cases, particularly for queries the resolver now sends to ranking. Compare ranking and selection on fixed authorised candidates, report within-reach and end-to-end metrics separately, and preserve display approval and explicit evidence-gap handling. Keep the frozen comparative run for 18.4.

## Reproduction

Use the D: cache environment and choose a fresh directory under `D:\DevCache\Kundali\18-2`. Compare `partitions.development` with that same slice of the immutable 18.1 artifact.

```powershell
. .\scripts\env.ps1
New-Item -ItemType Directory -Force -Path 'D:\DevCache\Kundali\18-2' | Out-Null
Push-Location backend
try {
    & .\.venv\Scripts\python.exe -B -m app.ai.evaluate_assistant --partition development --output 'D:\DevCache\Kundali\18-2\reproduction-v2'
} finally {
    Pop-Location
}
```

The runner writes JSON, per-case CSV and Markdown summaries. [Frozen methodology and baseline](ai-evaluation-methodology.md)

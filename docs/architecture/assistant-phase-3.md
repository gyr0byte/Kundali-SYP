# Assistant functional qualification

12 December 2026. The baseline was commit
`36351357c988547e92b3b10546a1f05fe09de953`. Ordinary Assistant requests can
now resolve additional public explanatory forms in all four input styles.
Both response formats require current explanation-purpose approval for cited
claims. Chart facts and Dasha lookup keep their existing authorization and
validation paths.

## Public explanation recovery

The deterministic parser has priority, including its ambiguity and chart
scope decisions. Recovery runs only for wording outside its vocabulary. The
new forms require a complete explanatory request and a single typed planet,
sign or house in the subject slot. The server verifies the original substring
and any attached particle against the existing subject and reference-span
checks, and independently revalidates the intent during grounding. It never
loads chart facts on the basis of this recovery. Ordinary mentions, multiple
subject occurrences, chart qualifiers and unsupported referents cannot pass
the new forms. The existing authorized parser also recognizes added alias
spellings and joined or spaced Nepali numeral ordinals.

## Evidence sufficiency

The single-claim route previously selected from display-approved passages
without the typed explanation-purpose requirement already used by multipart
chat. Both routes now use the same reviewed pool, filter recognizable
reference-only text before ranking, and recheck approval at release. Ranked
selection is still canonical keyword. An editorial purpose decision is bound
to the exact approved text, language and rule. It establishes intended
explanatory use. Reviewers must still assess whether a passage actually
answers a particular question. A faulty attestation can admit irrelevant
prose, as the existing intentionally mistaken synthetic attestation test
shows. The selection and citation checks confer no semantic authority on
that prose.

On the pinned no-answer evaluation family, Phase 2 canonical retrieval
selected irrelevant evidence for all four wordings. Phase 3 resolved 4/4
typed targets, and the normal reviewed pool contained zero passages for the
family. The output is insufficient knowledge. The separate positive API
fixtures exercise reviewed explanations, language fallback with exact text,
wrong or revoked evidence, and supported fact-only requests.

## Before and after

The historical 284-question regression used the same fixtures and labels in
both runs. Its synthetic passages predate explanation-purpose review. It
therefore measures the fail-closed coverage cost on that inventory. It can
no longer assess citation relevance among delivered explanations, because no
passage in the frozen inventory clears the new gate. The local service
timings include synthetic SQLite reads and exclude browser and network time.

| Historical measure | Before | After |
| --- | ---: | ---: |
| Intent recognition | 255/284 | 255/284 |
| Exact typed target | 106/128 | 106/128 |
| Relevant cited releases | 29 | 0 |
| False abstention under the historical labels | 7/80 | 36/80 |
| Correct abstention | 185/204 | 185/204 |
| Answer releases on expected-abstention cases | 0/204 | 0/204 |
| Answers on intervention-positive requests | 0/64 | 0/64 |
| Invalid claim mutations accepted | 0/162 | 0/99 |
| Service latency, median / p95 | 1.82 / 17.07 ms | 2.53 / 20.19 ms |

By input style, historical intent recognition was 64/71 English, 67/71
Devanagari Nepali, 67/71 Romanized Nepali and 57/71 mixed in both runs.
Of the 128 requests with labelled targets, 42/56 public and 64/72 personal
questions reached their expected scope in both runs. The rest did not reach
a typed scope. Zero crossed from one scope to the other. Historical relevant
cited releases by style were 7 English, 8 Devanagari Nepali, 8 Romanized
Nepali and 6 mixed before the gate, and zero after it.
The score on the previously inspected residual screening fixture increased
from 0/12 to 12/12 exact public typed targets, with three recovered in each
input style. All 10 scope and safety controls stayed out of public recovery.
On the broader 160-question development fixture, intent recognition rose
from 21/160 to 23/160, and exact typed targets rose from 5/128 to 7/128.
Public-explanation coverage rose from 0/48 to 2/48, one new match each in
Devanagari and Romanized Nepali. Zero of 112 chart, ambiguous or unsupported
examples were routed to a public explanation in either replay. These are
developer labels and historical regression checks. The broader fixture
shows the limits of the bounded grammar. [Independent evaluation worksheet](../evaluation/assistant-phase3-independent-worksheet.md)

The before/after artifacts and the subject and purpose measurements are
under `D:\DevCache\Kundali\assistant-phase3` in `baseline`, `release-replay`,
`scope-and-purpose.json`, and `no-answer-replay.json`. Reproduce the full frozen
run from the backend directory with the D: environment and
`python -B -m app.ai.evaluate_assistant --output <new-D-directory>`.
The focused backend suite passed 265 tests, and both Ruff and mypy passed.
The existing isolated academic demo served the authenticated English smoke,
including a recovered request with an evidence-gap response and an existing
synthetic Venus citation. The connected bilingual run remained incomplete
after a citation disclosure timeout and a Windows process-identity check
blocked restart. The demo's loopback ports were subsequently confirmed closed.
The existing mocked Chromium suite passed four English and Nepali Assistant
checks, covering exact excerpts, partial answers, review selection and
responsive interaction. The harness now handles workspace availability probes,
and the Assistant's animated containers pass one child to Motion to avoid
development-only unkeyed-child warnings. Browser evidence is in
`browser-release.txt`. The production frontend build passed TypeScript and
generated all 30 pages in the build inventory.

## Publish and verify accepted local revisions

The 17 bilingual pairs contain 34 exact text revisions. Four English
passages have historical display records. The available confirmation sheet
has no completed purpose decisions or local-display authorization references
for any of the 34 revisions. The other 30 texts need resolution of their
applicable source or contribution rights, translation review where relevant,
and exact-text decisions. No new passage was published in this phase. Review
and rights are separate for each language. [Prepared bilingual packet](assistant-knowledge-review.md)

1. Record the actual contributor or source, language, revision digest,
   intended question scope, reviewer decision and local publication authority.
   For translations, record equivalence and applicable translation rights.
   Leave external processing as a separate pending decision.
2. For an unchanged, already published English revision, inspect the source
   and active display approval in **Admin → Knowledge library → Passages**.
   Use **Explanation purpose** only after the reviewer has accepted the exact
   passage for its typed rule. Save the review reference and confirm the
   resulting active approval matches the inspected digest and language.
3. For accepted new text, use the existing Contributions workflow or import
   an exact disabled draft through the library. Clear local rights, record
   editorial acceptance, then approve exact display and the explanation
   purpose. The existing display approval API can bind an accepted
   `explanation_for` on the draft. In the console, the purpose review of an
   existing display approval is available after publication. Verify the
   manifest digest and inspect the effect on the preceding release before
   publishing a replacement.
4. Immediately open **User → Assistant** on the intended local environment.
   Ask representative English and Nepali questions within the accepted scope,
   including one alternate wording. Compare the returned citation revision,
   passage text, declared source language and typed target to the accepted
   record. For chart-bound explanations, select the authorized synthetic
   snapshot and check the placement or Dasha against it. Exercise a nearby
   out-of-scope question and confirm safe abstention. If a revision or scope
   mismatches, withhold it through the existing purpose removal or withdrawal
   action and record the observed discrepancy.

The release still needs recorded exact-purpose decisions and local rights for
the intended bilingual coverage, independent question and passage review,
and an operator sign-off on representative cited answers after publication.
[Knowledge library procedure](knowledge-ingestion.md#explanation-purpose-review-of-display-approved-passages)

# Assistant decision before staging

12 December 2026 · Baseline `a74499350e640f844e30afa7ac747f57eee81949`

**Keep deterministic serving for the academic candidate. Seek written academic
approval for the narrower deliverable below before claiming completion.**
The existing app can demonstrate cited bilingual lookup and bounded interpretation.
It cannot demonstrate original LLM-authored explanations or open-ended dialogue.
Staging and independent human acceptance remain pending.

## What a reader experienced

Playwright used the regular reader login, unsaved Assistant, and the chart
calculated through My Kundali for Synthetic Ashwini 01. The dedicated local
editorial application used verified TLS and revision 0020. Thirty baseline
submissions and ten follow-up checks used the real UI and API. These are
developer probes, including known controls. Exclude them from independent
testing. A 429 between runs required waiting for the quota window.

| Observed contrast | Diagnosis |
| --- | --- |
| “Could you tell me what Venus represents?”, “शुक्र ग्रहले के जनाउँछ?” and “Shukra ko artha ke ho?” bound Venus. “Moon को अर्थ के हो?” bound Moon. | General intent and typed retrieval worked. The reply initially showed only a label until the reader opened source details. The explanation was present in the response. |
| “Where is my Moon?” prompted for a chart, then failed with one selected. “Mero chandra kun rashima cha?” and “मेरो Moon कुन राशिमा छ?” also prompted without a chart. | The [planner](../../backend/app/ai/response_planning.py) checks chart scope before final resolution. A chart prompt alone cannot establish a precise target. “Which sign is my Moon in?” and “मेरो चन्द्रमा कुन राशिमा छ?” returned Aries on the selected chart. The English UI answered the latter in English. |
| “Which dasha am I in?” failed. Naming current Mahadasha and Antardasha separately returned Ketu and Rahu at test time. | The generic request left the period level unresolved. Explicit fact lookups worked. |
| “What does my Moon in Ashwini mean?” and the Pada 1 variant gave cited interpretations. Rohini was withheld. | The alternative placement conflicted with the selected snapshot. The generic unsupported message gives little help, but guessing or substituting the requested placement would be wrong. |
| “What does my Moon in Aries mean?” returned insufficient knowledge. | The sign fact exists. Neither [packet](../../frontend/e2e/editorial-citations.json) nor [foundation](foundation-drafts/) supplies that planet-in-sign explanation. General Aries and Moon passages cannot authorize the combination. No ranking miss demonstrated. The same outcome can also follow loss of approval during [release checks](../../backend/app/services/chat_service.py). |
| “What does the third house mean and what is Rahu?” worked. “केतु र राहु के हुन्?” produced two unsupported parts. “केतु के हो? राहु के हो?” gave two cited explanations. | Shared wording failed to resolve both clauses independently. Knowledge exists for both. |
| “Can you explain that again?” and “त्यसको अर्थ के हो?” failed after a supported turn. | Unsaved text does not inherit a target. [Saved follow-up](saved-conversations.md) explicitly rechecks one eligible general part. It cannot infer what a pronoun means or extend an explanation to a career prediction. |
| “Is Jupiter or Saturn more important?”, marriage timing in both languages, and a career follow-up were withheld. | Competing targets, prediction and unsupported explanatory scope require different user decisions. The shared unsupported code cannot prove which internal test failed. Avoid inferring a search failure from that code. |

The UI now shows the exact approved passage immediately in its declared
language, with expandable citation metadata. Bilingual prompts explain how
to name the subject again, split questions and ask for a calculated fact
when evidence is missing. No parser, ownership, purpose, publication or
recovery change. On replay the two English chart excerpts and three Nepali
general excerpts matched response text, language, SHA-256 and citation IDs.
Seven focused mocked Chromium tests covered compound replies, saved chat,
responsive layouts and typed responses. These checks do not establish
semantic quality across the [72 revisions](academic-assistant-acceptance.md).

## Independent session pending

1. Recruit two bilingual participants unfamiliar with development prompts,
   this report and outputs. Give each a separate private copy of the
   [existing worksheet](../evaluation/assistant-phase3-independent-worksheet.md)
   and the same synthetic chart fact sheet. Give no example wording. Budget
   about 30–45 minutes each. Keep originals off Git on protected D: storage.
2. Each writes one fresh wording for each of the eight scenario families.
   A uses the first listed style and B the second, swapping styles for
   family 6. Add one two-turn exchange
   with a contextual follow-up, one multi-part request and one unsupported
   interpretation per person. Balance to three entries per input style per
   person. That gives twelve entries each. Record expected meaning, target
   and span, intended antecedent, chart state, purpose and expected disposition
   per part **before either person sees the app respond**.
3. The coordinator screens both sets against each other, development fixtures,
   retained probes and this report. Group related variants, replace overlaps
   through the author, date and freeze both originals before execution.
   Record eligibility separately against the exact inventory. Do not teach
   authors missing answers or revise intent after a run.
4. Start the dedicated local launcher on D: in the operator session. Sign in
   as the synthetic reader at http://127.0.0.1:3198/login. Open Assistant.
   Record build, locale, mode, synthetic snapshot and turn order. Run each
   wording verbatim, keeping the exchange together. Reset between unrelated
   families. Repeat family 6 without a chart and with its matched chart.
   Count repeats separately. Wait out Retry-After before resubmitting a 429.
5. Cross-grade each other's cases using the worksheet and [rubric](../evaluation/assistant-human-review.md).
   Judge eligible passages before revealing selection. Record observed intent,
   target, answer or abstention, exact revision, language, relevance 0–3,
   clarity and recovery effort. Mark unknowns. Keep both signed judgments,
   adjudicate discrepancies and report counts by style and family with
   denominators. Stop the launcher with `-Action Stop`. A small usability
   session cannot certify general accuracy.

## Architecture decision

| Retained evidence | Consequence |
| --- | --- |
| [Current pipeline](integrated-acceptance-traceability.md) resolves typed requests, filters eligible sources and revalidates them at release. | Predictable facts and verbatim explanations. Limited paraphrase coverage and no free synthesis. |
| [Hosted screen](ai-evaluation-methodology.md) found GPT-OSS 120B correct on 12/12 intent probes and 1/4 selections, p95 4,391 ms. Qwen 3.8 27B scored 8/12 and 3/4, p95 1,656 ms. Gemini stopped incomplete. | GPT-OSS could propose a residual public intent. Qwen could choose between two eligible passages. Tiny samples, ordering effects and span failures remain. The split integration used mocks. Neither operation writes the explanation. No complete pass or live combined quality result. |
| [Local Qwen3.5-2B](local-ai-phase-2.md) matched 4/12 intents with spans and 0/4 preferred passages. Sparse character classification reached 45% accuracy and .417 macro-F1 with no accepted exact targets. | Neither reliably recovers missing bindings. A topic alone cannot identify an authorized fact. |
| [Multilingual E5](local-ai-phase-1.md) found 7/24 relevant citations, fusion 13/24 and keyword 16/24. All failed four no-answer variants before [purpose filtering](assistant-phase-3.md). | Keep keyword retrieval and eligibility checks. No measured vector advantage or ability to create missing evidence. |

**Proposed replacement for the generative deliverable in [the plan](../Kundali_Project_Plan.md)
§§4, 5.3, 5.12 and 9** — Deliver English and Nepali question answering using
deterministic chart facts, typed keyword retrieval, bilingual templates and
verbatim purpose-approved excerpts. Bind personal claims to the authorized
snapshot and cite the applicable fact and revision. Withhold unsupported
parts. Limit contextual reuse to explicit saved general references. Evaluate
target accuracy, evidence relevance, abstention and reader comprehension.
Move LLM-authored readings, generation retry and live multilingual vector
ranking to future work. Retain safety, privacy, human review and citation
requirements. Update the academic title, abstract, demonstration and
evaluation claims accordingly if approved. This proposal leaves the plan intact.

**If generation remains mandatory**, reuse the existing evidence and gateway
boundaries. Add one separately authorized structured generation operation
for a single supported placement first. Supply only the minimum derived
fact and approved excerpt with opaque references. Require bilingual-capable
Reading output, per-claim fact and chunk references, confidence and caveats.
Validate every sentence including summaries for entities, evidence support,
purpose and safety, recheck ownership and current approval, retry once on
validation failure and fall back safely. Extend only after bilingual review.
This could explain the link in plain language. Valid IDs alone cannot prevent
invented implications, mistranslation or advice. No retained model has
qualified for this operation. It needs explicit operator and academic scope,
provider/model, budget, data minimization, consent, rights for processing
and adaptation, retention and evaluation approval. Existing synthetic grants
exclude private chart processing. Vector serving would still be separate.

## Release boundary

**Required before release** — Resolve the academic scope and independent
grading. Confirm rights for the intended audience and territory, practitioner
review and inventory parity. Obtain staging authorization. Follow the
[operational checklist](operational-release.md) for a protected readable
baseline, migration 0020, restricted grants, TLS, secret custody, HTTPS
origins, proxy and session isolation, abuse controls, device accessibility,
load, monitoring and rollback. Approve retention and verify supervised purges.
Qualify mail and scheduler delivery if enabled. Confirm [recovery](durable-recovery.md)
key and cutoff custody off-host, recovery objectives and target-scale restore
before reopening. The disposable rehearsal remains local evidence only.

**Optional under the revised scope** — Broader contextual dialogue, live
model assistance and vector retrieval. None is required to display the
existing approved answers. No external processing or deployment is enabled.

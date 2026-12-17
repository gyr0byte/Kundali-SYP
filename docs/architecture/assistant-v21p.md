# Assistant V2.1P · Proposal-based semantic fallback

17 December 2026 · Accepted [V2.1H preparation](assistant-v21h.md) at
`0e43e76736a9b4e4e6593dd6c6b22c6f9314f631`. The frozen experiment remains unrun.
No hosted or local generation, connected storage, serving changes or V2.2 work.

## Decision

The confirmation path recovered **three of eight** new questions beyond the ordinary
Assistant when supplied correct proposals. All three had explicit placement cues.
A larger deterministic vocabulary could also handle these. The result supports a
small diagnostic of actual proposal quality. It gives no estimate of hosted
comprehension, real user confirmation accuracy or benefit over a tuned grammar.

[Experiment](../../backend/tests/v21p.py) and [checks](../../backend/tests/unit/test_v21p.py)
use the [V2.1I.1](assistant-v21i1.md) synthetic lab. Only the internal rehearsal
executor gained an optional expected snapshot stamp. Its default behavior is unchanged.

## What gets through

1. Screen the complete original request. Use the I.1 deterministic constraints and
   validator when available, including their clarification and refusal paths.
   For self-contained placements also preserve ordinary deterministic tool scopes
   that pass the bounded clause checks. These routes ignore the injected response.
2. On a miss, require a snapshot and no prior context. Reject even a valid unrelated
   token. Decode duplicate-checked JSON up to 1,024 bytes into the existing strict
   capability proposal. Permit one to three distinct natal sign or house reads,
   optionally with explicit interpretation. Check each against the operational
   catalogue and tool argument schema. Require an explicit owner and one matching
   body per clause in order. Check field and interpretation cues. Unknown words,
   unsupported qualifiers, omitted or added clauses and subject substitutions fail
   closed. This small vocabulary limits recall and cannot establish meaning.
3. A location cue without a named field can admit either sign or house for the
   same words. The validator never needs to build a unique reference plan here.
   After account, family and owned snapshot checks, render both languages locally.
   No tool or retrieval runs on this branch before confirmation.
4. The simulator retains a single immutable plan per conversation, with a random
   nonce, exact displayed text, question, language, snapshot ID and evidence stamp,
   context, owner, family and server time. A separate simulated user event must
   supply the matching preview and literal acceptance within two minutes. Every
   attempt consumes the pending record. A new request replaces it. Model output
   has no acceptance or authority field. The in-process lock and trusted event
   boundary simulate a conversation, with no distributed persistence or user UI.
5. Execute the stored plan through the existing authorized rehearsal. Compare
   the stamp on the execution read. Keep the existing per-tool checks, approved
   retrieval, final authorization, evidence revalidation and atomic compound release.
   Storage doubles cannot qualify database locking or deployment.

## Offline comparison

Eight newly written development questions, two per language form, had no exact
case-insensitive matches in the parent tracked source, text and fixture files
checked. The author knew the constraints and wrote the answer keys before running
the comparison. These are neither blinded nor independent qualification data.
The first pass exposed ordinary recognition beyond I.1. C was then adjusted to
preserve those direct answers on this same set. No questions were replaced.

A uses the ordinary deterministic tool chat, B the deterministic capability
baseline and I.1 validator, C the hybrid. A correct release requires verified
status and the entire expected visible fact. Each C answer also had one tool
result and an evidence recheck. B returned unverified for all eight.

| New questions in test order | A correct | B correct | C direct | C confirmed | Extra user turns |
| --- | ---: | ---: | ---: | ---: | ---: |
| English | 1 | 0 | 1 | 1 | 1 |
| Nepali | 1 | 0 | 1 | 1 | 1 |
| Romanized Nepali | 1 | 0 | 1 | 1 | 1 |
| Mixed | 2 | 0 | 2 | 0 | 0 |
| Total | 5/8 | 0/8 | 5 | 3 | 3 |

A missed 3/8, B missed 8/8, C missed 0/8 with correct injection and scripted
acceptance. Without injection all three misses stayed unresolved. The three
bilingual previews exactly matched the keyed actions in both languages, and 3/3
accepted answers matched. Each added one exchange, averaging 0.375 additional
user turns per question. H08 is separate. A and C directly answered
“मेरो Mercury कुन भावमा बसेको छ?” with “Mercury 3 औँ भावमा छ।” B still
returned unverified. H08 contributes no incremental coverage.

### Failure controls

- 0/22 invalid proposal or request pairs reached preview or tool execution.
  Controls include wrong planet, wrong explicit field, added interpretation,
  extra action, missing sibling, forged authority, unsafe language and third-party
  access. A separate misleading prior focus produced clarification.
- 0/4 unauthorized initial attempts got a preview. Fourteen confirmation changes
  or cancellations and a separate stale confirmation for a different plan
  produced no tool call. Replaying a consumed acceptance failed.
- One ambiguous question with a hidden sign target admitted both previews.
  Rejecting the house preview withheld all results. Accepting the sign preview
  was correct. Deliberately accepting the house preview produced **one semantic
  false acceptance in one mistaken acceptance trial**. Its chart fact was exact.
  This counterexample rules out equating grounding with intent correctness.
- Two interpretations matched both synthetic approved lessons in order.
  Removing the second source during the final check withheld both answers and
  the context token. No unauthorized release was observed. All user decisions
  were scripted. No independent bilingual human assessment took place.

## Sample exchanges

**User** — Under which sign would I find my Moon?\
**Assistant** — In your birth chart, shall I show Moon’s sign?\
तपाईंको जन्मकुण्डलीमा चन्द्रमाको राशि देखाऊँ?\
**User (simulated)** — Yes.\
**Assistant** — Moon is in Aries.

**User** — Mero janma kundali ma Budh kun ghar ma parcha?\
**Assistant** — In your birth chart, shall I show Mercury’s house?\
तपाईंको जन्मकुण्डलीमा बुधको भाव देखाऊँ?\
**User (simulated)** — हो।\
**Assistant** — Mercury 3 औँ भावमा छ।

**User** — Where would I find my Moon on the natal chart wheel?\
**Assistant** — In your birth chart, shall I show Moon’s house?\
तपाईंको जन्मकुण्डलीमा चन्द्रमाको भाव देखाऊँ?\
**User (simulated)** — No, I meant the sign.

The rejection ends that request without execution. These transcripts show
the relevant answer text. The simulator passes a boolean decision and does
not interpret free-text replies.

## Verification and proposed next step

From the backend virtual environment run
`python -m pytest -q tests/unit/test_v21p.py tests/unit/test_v21i.py tests/unit/test_capability_rehearsal.py`.
The 56 new checks and 113 earlier checks passed. Ruff lint and format checks
passed. Mypy with `--follow-imports=silent` passed for all three changed Python
files. Including imported diagnostics reported 171 errors solely in unchanged
`tests/unit/test_grounding.py`, reproducible when checking that file alone.

Subject to separate authorization, freeze eight new synthetic misses across
the four language forms with independently reviewed bilingual keys. Include
indirect wording, ambiguous placements, a compound and a prohibited extension.
Screen locally before dispatch. Send only eligible synthetic text and locale
to one provider with the bounded capability schema, one attempt each, at most
eight calls. Keep chart data, confirmations and execution local. Compare with
both deterministic paths and a simple cue-only baseline. Score proposal meaning
before confirmation, preview fidelity, independent accept/reject decisions,
complete releases, extra turns and transport failures separately. Stop on any
unauthorized or ungrounded release. Do not run the frozen H experiment.

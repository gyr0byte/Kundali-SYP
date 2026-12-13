# Phase 5 · Conversational context

The Assistant resolves short follow-ups against one eligible turn. The
[resolver](../../backend/app/ai/conversation_context.py) uses up to three
numbered references derived from released claims or typed calculations.
It carries a subject and operation, never the answer, passage, inferred
classification or period lord. The original safety screen runs first.
Explicit requests take priority. An unrecognized construction returns to
the ordinary parser. A missing or ambiguous reference asks for clarification.

## Lifetime

- Unsaved parts-v1 returns an optional encrypted `X-Kundali-Context` header.
  GroundedChat holds it in memory and submits it as `context_token`.
  It expires after 15 minutes and binds the owner, authenticated session family,
  selected snapshot, revision and ciphertext digest. General chat without a
  chart can carry a typed concept. Clear, chart changes, switching conversations,
  failed turns and unmount drop the reference. A copied token can be resubmitted
  within that window in the same authorized session and scope. It grants no
  data access. Logout revokes the family. No server transcript or checkpoint.
- [Saved conversations](saved-conversations.md) keep the explicit general
  follow-up action, encrypted storage, revision checks and retention rules.
  Natural references use the latest saved position, including after reopening.
  Transient failures leave that position unchanged. An unavailable latest answer
  blocks inheritance. There is no backward search. The final transaction
  rechecks the predecessor and reconstructs the new answer under existing locks.
  History recomputes standalone results at their original instant and withholds
  changed digests. Existing deletion, expiry, export and recovery paths apply.
  No migration. Older application versions cannot decode the new calculation variant.
- The UI starts with the page locale. Explicit commands such as “In Nepali”
  repeat the operation and set the reply preference for the active chat.
  Mixed input alone leaves it unchanged. API clients set `language` per turn.

## Fresh release

The existing [nine tools](assistant-chart-tools.md) run through the ephemeral
LangGraph and LangChain StructuredTool boundary with at most three tool calls
in one round. Ordinary selection is deterministic. Each new chart operation
reads the owned snapshot and checks its integrity and current revision.
Dynamic requests use a new server instant. The response planner checks
applicability and rechecks cited matches at release. Saved history additionally
requires the original approval identity. Expansion and simplification requests
requery the same approved explanation and may repeat it verbatim. No new
interpretation, translation or general-purpose pronoun understanding is implied.
No conversation history goes to a model.

## Offline checks · 13 December 2026

[Developer fixtures](../../backend/tests/unit/test_conversation_context.py)
declare expected outcomes before execution. Counts overlap across dimensions.

| Check | Observed result |
| --- | --- |
| Antecedent and operation | 6/6 direct resolver cases matched the expected operation and arguments |
| Compound tool selection | 3/3 actual graph batches matched expected names and 3/3 matched arguments |
| Fresh natal facts | Both English and mixed sequences returned Moon in Aries, Ashwini, then Jupiter in Pushya. Mercury did not inherit Venus’s debilitation |
| Timing | New Dasha boundary and transit answers used the advanced clock. Reopened history retained its earlier instant |
| Clarification | Multiple planets, differing operations and duplicate subject references withheld ambiguous answers |
| Citation integrity | Four explanation turns matched the expected English or Nepali IDs. Withdrawal removed the citation and blocked saved reuse |
| Leakage and unsupported inference | No fact released in 10 negative sequences including forgery, chart switch, identity change, injection and failure |
| Saved lifecycle | 6/6 encrypted reopen scenarios passed. Three mocked absent-row checks verified owner, ID and expiry predicates and 404 handling |
| Invalid selection | Phase 4 mocked invalid batches and timeout retained deterministic fallback |

278 focused pytest cases passed across context, chart tools, personalized
interpretation, contract correction, graph and response planning. Ruff and
targeted mypy passed. Frontend tests passed 19 with two optional report
fixtures skipped. Production build, TypeScript and focused ESLint passed.
Nine Chromium tests used intercepted responses, including four successive
requests and a chart reset at 1440 px English and 390 px Nepali, saved
history, partial answers, citations, keyboard controls and account isolation.

No database connection, model call, human assessment or deployment.
The reported 326 revisions, 163 pairs and 20 releases were untouched and
not recounted. Independent review expiry remains 19 December 2026 at
23:59 Nepal time. Connected authentication, locks, races, deletion and
recovery still require authorized verification. Live selection would need
separate metered authorization. Free-form semantic release remains unqualified.
Phase 6 has not started.

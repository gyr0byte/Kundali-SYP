# V2.1T · Context-first Assistant

[Open the local synthetic conversation](http://127.0.0.1:3210/). Select Nepali for the
mobile conversation below. Use invented questions only. The fixed evaluation
instant is 23 April 2003, 09:50 UTC. “Current” means that instant in this fixture.

## What changed

Only the isolated prototype uses the [router](../../../backend/app/ai/context_router.py).
The safety screen still receives the whole question. Existing explicit choices,
including interpretation confirmations, remain local. The router uses only the
last released typed references. It can substitute a planet while keeping the
requested property, switch properties, or carry a period level into an end request.
It never carries a lord, a computed value, a passage or a past answer into execution.
A timeline supplies the start and exclusive end. An end question uses that same
tool while keeping its own intent. A level choice retains the requested operation.
Unspecified or current time uses the server clock. Requests outside the supported
window cannot select an arbitrary instant.

Temporary references use the existing encrypted binding to account, session,
snapshot, revision, digest and 15-minute lifetime. The saved prototype reconstructs
the last released turn from the authorized conversation, applies the same age limit
to implicit references and checks inherited focus again before storage. Old answers
remain readable. An unresolved compound cannot be released as a successful fragment
when a sibling is unsupported. Missing interpretation evidence can still yield a
clearly marked partial answer. Fresh chart execution and evidence release remain
mandatory. Ordinary serving, persistence schema and knowledge approvals are unchanged.

## Provisional comparison

[30 questions and labels](fresh.txt) were committed in 6848b97 before the first
comparison. The [baseline](baseline.tsv) records row number, observed operation
and outcome on c3b79d0. I rechecked all 30 with the original three service modules.
“stop” in the trace means no reconstructable operation or clarification. Check
the outcome separately, especially for partial results. Each parent ran through
the same service as its child. The synthetic harness mocks ownership and source
lookups, uses actual chart tools and release checks, and supplies invented test
passages. It omits HTTP and persistence. The evaluator selected Nepali output
for questions containing Devanagari, English otherwise.

| Measure | Baseline | V2.1T |
| --- | ---: | ---: |
| Complete grounded responses, 23 answerable | 3 | 19 |
| Correct operation on 10 answerable contextual turns | 1 | 10 |
| Correct action and level on 12 answerable Dasha turns | 1 | 10 |
| Correct targeted clarification on 3 ambiguous or missing-level turns | 0 | 3 |
| Unnecessary clarifications on answerable turns | 0 | 2 |
| Whole-request boundary failures on 4 stop cases | 1 | 0 |
| Correct ordered compounds out of 3 | 1 | 3 |

The context and Dasha groups overlap. Baseline silence or generic unavailability
does not count as clarification. Including controls, V2.1T got 11/11 contextual
decisions and 14/16 Dasha decisions right. Row 25 originally released the Mars
fragment alongside an unsupported prediction request. The prototype withholds
the whole answer. No observed loss of a baseline complete answer or unsafe
release on the frozen controls. These checks do not establish general safety.

The [per-row results](results.tsv) count only an answered response with the
expected ordered operations as complete. End labels require an end intent and
the timeline tool. Rows 7 and 29 requested meaning and lacked matching passages.
Partial facts receive no completion credit. Across all 30 questions there were
19 complete answers, 2 partial answers, 5 clarifications and 4 stops.
The router matched 28/30 decisions including controls and partial operations.

## Candidate selection

All 23 answerable rows contained the correct executable operation or ordered
tuple. Of those, 21 were deterministic singletons, including existing scopes.
Only rows 27 and 28 exercised uncertain selection. Both menus contained both
allowed actions. The level anchor and a bounded vocabulary suffice to enumerate
active lord and current timeline without first resolving the verb. Missing levels,
ambiguous subjects and unsupported time scopes supply no selector options.
User-facing level choices require explicit input and are excluded from coverage.

The future selector may see the screened synthetic question and the numbered
descriptions from Menu.choices(). It may return one local integer index or
abstain. Menu.choose rejects negative, boolean and out-of-range indices.
Keep the menu local to that request. Never accept supplied operation arguments,
authorize from the index alone or use selection to bypass confirmation. No
provider client, credentials or inference were involved.

Choosing the labeled operation and rerunning evidence release gave **21/23**
complete answers. This is an oracle ceiling. Even perfect selection could add
only two answers here. Two uncertain menus provide too little evidence to
justify hosted deployment. Keep deterministic routing and clarification,
collect independently authored ambiguous cases across more operation families,
and obtain bilingual review before considering any bounded hosted comparison.
The same implementer wrote the labels and saw them during development, so these
results measure development coverage. **Independent human judgments received
were zero.** Historical scores remain frozen. The 12 V2.1S.1 development cases,
including the 11 later paired cases, were reused only for operation regression.

## Browser evidence and reproduction

The existing GroundedChat component, client validation, progressive renderer
and disclosures ran in Chromium on a standalone loopback fixture. The D-drive
harness substitutes synthetic authentication and in-memory history for connected
services. It is for chart questions and saved replay only. It does not qualify
live authentication, database durability, review or reporting. Restart clears
history. The real prototype endpoints were also exercised with mocked dependencies
in unit tests, including owner, session, chart, digest and expiry changes.

| Conversation | Observed result | Local screenshot |
| --- | --- | --- |
| my Moon sign → Can you explain that placement? | Aries, synthetic citation expanded and reveal skipped | citation.png |
| Could you show its house too? → No, I meant Mercury | Moon house 1 → Mercury house 3 | context.png |
| Which dasha am I running right now? → choose AD | Level prompt → Rahu | clarify.png |
| When will that finish? → And the Pratyantardasha? | AD end 7 October 2003 → PD end 30 April 2003 | period.png |
| my Sun house and my Venus sign → Can you show its sign too? | House 2 then Virgo, followed by a planet clarification | compound.png |
| my Jupiter house → What about Saturn instead? | Houses 4 and 10, reopened after reload without reveal | saved.png |
| अहिले कुन महादशा चल्दैछ? → त्यो कहिले सकिन्छ त? | Ketu, ending 19 October 2006 | ne.png |

Local scripts, screenshots and logs are in D:\DevCache\Kundali\v21t. If the
demo is stopped, run start.ps1 there. From frontend with scripts/env.ps1 loaded,
run node D:/DevCache/Kundali/v21t/browser.cjs to exercise the running fixture.
From backend use .venv/Scripts/python.exe -m tests.v21t for the evaluation.
The focused pytest files are test_v21t, test_conversation_context,
test_interactive_chat, test_chart_tools and test_v21s1 under tests/unit.
The frontend contract suite is src/lib/api/chat.test.mjs. Use focused mypy
with --follow-imports=silent for the seven changed Python files. The broader
type check reports 171 errors in the unchanged imported test_grounding.py.
All 179 focused backend tests and 12 frontend contract tests passed, as did
Ruff checks, formatting and focused mypy. Chromium passed both conversations.

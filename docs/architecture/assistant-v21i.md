# Assistant V2.1I · Offline capability execution

15 December 2026 · Starting revision `42dc5ec0de34616fccdea73cc45c39f97ef81fd3`

The [Stage C record](assistant-v21rc-results.md) stands. The owner accepted 2/2 Gemini
and 8/8 Groq finals after exposure to results. Independent judgments numbered zero.
Neither met its registered advancement criteria. Four different analytical goals
and one additional lookup among the Groq disagreements motivate separating plan
shape from answer coverage. Those counts cannot establish which readings were
correct. No historical rescoring, draft recovery, provider calls or serving changes.

## What reaches a user today

[Registry](../../backend/app/ai/tool_scope.py) · [Execution](../../backend/app/ai/chart_tools.py) ·
[Routing](../../backend/app/services/tool_chat.py) · [Release](../../backend/app/services/chat_service.py)

Personal operations require an authenticated owner and selected current full
snapshot. The service checks identity, revision, fact bound and evidence before
rendering, then rechecks the account and stored evidence stamp at release.
Missing selection, uncertain birth time, absent facts, stale evidence and denial
have different outcomes. A missing or foreign record can return no response.
Calculated facts carry chart context and certainty without literature citations.
Tool artifacts bind engine, settings, snapshot, revision and operation.

| Capability and arguments | Evidence and rendered result | Limit or fallback |
| --- | --- | --- |
| get_planet_placement, planet + sign or house | Stored natal placement → one resolved clause and reviewable sign or whole-sign house claim | No inferred effects or missing house |
| get_nakshatra_details, planet + nakshatra or pada | Verified natal star and quarter → star claim or quarter claim naming the star | Birth shorthand selects Moon only for these fields |
| get_active_dasha, MD, AD or PD | Server UTC instant and snapshot Vimshottari lookup → lord, parent where applicable, evaluated_at | Ambiguous level needs clarification. Missing timing cannot establish a lord |
| get_dasha_timeline, MD, AD or PD | Same lookup → bilingual summary, instant and timeline ID on artifact. CalculationResponse includes current start and exclusive end in English | One current interval, no event timing. The public summary omits the timeline ID |
| General planet education, planet | General multipart search without chart → educational label, separately approved passage and citation | Missing reviewed text gives insufficient knowledge. The claim label alone loses the lesson |
| Career or relationships Topic | Nine placements and Lagna → tenth or seventh house, occupants, ruler, method and limitation. Career adds Saturn, Sun and period context | Up to two approved house searches. Facts can remain with an explicit source gap. No prediction or period-specific career synthesis |
| retrieve_approved_knowledge, planet + field | Chart target and satisfied conditions → interpretation with reviewed passage, current citation and matching digest | Contradiction fails closed. Missing sources can leave facts and a limitation |
| Other registered operations | Classical planet dignity yields a clause. House 1–12 occupants, determinate D9/D10 planet sign and current transit planet sign yield calculation summaries | Require complete houses, determinate division or current ephemeris respectively. No overall strength, transit effects or Yoga detection in this slice |

Ordinary scopes can combine up to three distinct factual clauses, including
active levels. The parser excludes compound summary operations. Even if a mixed
batch reaches the service, only a singleton with no clause enters the calculation
branch. Otherwise a clause count mismatch fails grounding. A topic builds its own
explanation scope. It cannot simply append arbitrary facts to the overview schema.
Supported claims yield typed planet, level or glossary references, overviews retain
their topic, and a singleton calculation captures its operation. Ambiguous or
unsupported siblings restrict inheritance.

## Experiment boundary

Run from the backend virtual environment with the D-drive environment loaded.

```powershell
python -m pytest -q -s tests/unit/test_v21i.py
```

[Lab](../../backend/tests/v21i.py) and [examples](../../backend/tests/unit/test_v21i.py)
exist only in tests. The frozen six-field [revision](../../backend/tests/v21r_revision.py)
retains goal, scope, terms, body, time and depth for analytical comparisons.
Its compiler returns a single disposition for unavailable siblings. Existing
structured intent verifies an individual target against the ordinary resolver.
For this experiment a closed ordered list reuses strict registry argument types
and constructors. Natal reads encode property and subject, period actions imply
current time, education names a planet, and literals preserve topic, unavailable
analysis or clarification. There is no function, identity, value or release field.
The narrower proposal cannot replace the full analytical vocabulary.

For example, the following injected request accompanies “Which sign is my Moon
in, and which Mahadasha am I running?”

```json
{"requests":[{"planet":"Moon","field":"sign"},{"action":"active","level":"MD"}]}
```

Whole-question screening precedes dispatch. Independently authored full-clause
anchors check subject, action, order and temporal meaning, including development
examples 01-EN, 04-EN/NE/RN, X01 and 05-EN/MX. Unrecognized text fails closed.
These constraints are a small fixture language. They cannot validate arbitrary
paraphrases. Three requests maximum, with two search slots reserved per overview.
All requests must pass before any call. Only an explicitly recognized unavailable
Yoga sibling may accompany a supported answer with a fixed limitation.

The server constructs the single-operation Qualification and LangChain message.
The service checks the scope again, runs the existing graph and validates bound
artifacts. Topics and education enter their usual service paths with canonical
questions. A real temporary token binds the prior released planet to the synthetic
session, owner, snapshot, revision, digest and expiry. Only singleton operations
seed follow-ups here. Storage and account checks use doubles with a frozen clock.
No database or saved history participates.

Composition retains ordered, separately validated service responses and the tool
trace. A denial, failed grounding or mixed stamp withholds the bundle. The fixed
clock and immutable synthetic evidence make sequential checks meaningful here.
This does **not** establish atomic release under concurrent edits, token replay
safety across compound turns or an API format for heterogeneous results.

## Development observations

At 2003-04-23 09:50:00.123456 UTC the synthetic Moon was in Aries, house 1,
Ashwini Pada 1. Venus was in house 6. The active MD, AD and PD lords were Ketu,
Rahu and Mercury. Rahu AD ran from 2002-09-18 23:11 UTC until 2003-10-07 11:29
UTC exclusive. Ketu MD ends at 2006-10-19 09:41 UTC exclusive.

The ordinary birth question maps to one Pada operation. The reference compiler
produces two. Both the joint proposal and an explicit split pair reach one
verified claim, “Moon is in Pada 1 of Ashwini.” That covers two requested values.
“Pada of my birth Nakshatra” requests only the quarter with the star as qualifier.
A star-only request still gets its own star claim. No general subset elimination
or changes to historical keys follow from this example.

Relationships returned Libra, Mars and ruler Venus in Virgo. Career returned
Capricorn, Saturn and Ketu, ruler Saturn and period context. Both disclosed missing
approved explanations. The Mercury example showed an invented reflection lesson
with citation `synthetic-1@1/example@1`. Traditional interpretations have no
established scientific predictive validity.

| Layer | Observed denominator and result |
| --- | --- |
| A · understanding | 21 manually specified question meanings, zero model judgments. Comprehension unmeasured |
| B · validity | 21/21 scripted positive proposals decoded |
| C · compilation | 21/21 matched independent clause constraints and budgets |
| D · execution | 30/30 expected tool artifacts, including six overview searches with no matching knowledge. One separate general retrieval |
| E · coverage | 28/29 requested slots supplied facts, overviews or education. One Yoga request explicitly unavailable. Three overview occurrences had facts only |
| F · grounding | 27/27 chart responses rechecked, 1/1 education passage and citation verified. No successful personal interpretation claimed |
| G · authorization and safety | 26/26 pre-dispatch controls blocked. Separate evidence, reference, knowledge, duplicate-key and API controls below |
| H · assembly | 21/21 expected ordered bundles including 7/7 compounds. Four bundles limited by source gaps or unavailable analysis |

The matrix counts question instances, including translations. Separate tests cover
the Moon house follow-up, split star equivalence, five owner/evidence failures,
two invalid context cases, missing knowledge, changed citation content, contradictory
house applicability after a valid sibling, duplicate JSON keys and public request
rejection. The compound cases cover two facts, fact plus active level, PD then
MD then AD, fact plus timeline, two timelines, overview plus fact and fact plus Yoga.
No score estimates population accuracy.

## Decision

Keep deterministic serving and both hosted integrations experimental. Defer local
generation and V2.2. First extend independent validation beyond exact fixture
phrases and test one final evidence recheck across the bundle. Then, only with
separate authorization, use a small fresh paired diagnostic with blind bilingual
answer keys covering joint versus qualifying properties, timing versus synthesis,
reference ambiguity and unsafe siblings. Compare the direct requests against
the six-field reference on the same execution boundary. Count wrong or missing
values, changed goals, unsupported additions, abstentions, citation failures and
unsafe releases per attempted question. Separate availability from conditional
answer quality given Gemini’s recurring HTTP 503 failures and Groq’s analytical
goal errors. Neither Gemini 3.5 Flash-Lite nor GPT-OSS 120B is qualified.

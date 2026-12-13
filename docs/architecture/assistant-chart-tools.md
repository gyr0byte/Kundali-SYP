# Phase 4 · Read-only Assistant tools

[Phase 5](assistant-context.md) extends this baseline to contextual and saved turns.

The authenticated, unsaved **parts-v1** Assistant runs the local baseline.
The legacy single-answer route, saved conversations and synthetic qualification
keep their existing entry points. There is no model registration for tool
selection. Ordinary-account generation remains off.

## Scope

| Operation | Inputs and result |
| --- | --- |
| get_planet_placement | One of the nine natal bodies, sign or whole-sign house |
| get_house_details | House 1–12, full occupant list including nodes or explicit empty house. Requires all nine placements |
| get_planetary_dignity | Sun through Saturn, using the verified degree and existing Parashari rules |
| get_nakshatra_details | One natal body, star or star with Pada. Birth star means Moon |
| get_active_dasha | Current Vimshottari MD, AD or PD lord and immediate parent where applicable |
| get_dasha_timeline | Start and exclusive end of one active MD, AD or PD at the server instant |
| get_divisional_placement | D9 or D10 sign of one body when stored precision gives a unique answer |
| get_transit_details | One current sidereal sign at server time using the chart's ayanamsha and node settings |
| retrieve_approved_knowledge | One natal sign, house, dignity, Nakshatra or Pada interpretation for a specified body |

The [request parser](../../backend/app/ai/tool_scope.py) uses the existing
multilingual vocabulary plus bounded constructions. It cannot resolve arbitrary
paraphrases. Ambiguous questions retain the existing clarification path.
For example, “Which Dasha am I in?” needs a level. Hypotheticals cannot
supply verified chart facts. No strength assessments, transit forecasts,
arbitrary dates, full timeline trees, divisional interpretations or synthesized
traditional conclusions are supported.

## Execution and trust

1. [Chat](../../backend/app/api/v1/chat.py) checks permission and rate limits.
   [Tool serving](../../backend/app/services/tool_chat.py) screens the whole
   question and clauses, reads the owned snapshot and records the integrity
   stamp. Only a current timed chart is eligible. Approximate time stays conditional.
2. [Chart tools](../../backend/app/ai/chart_tools.py) reuse the ephemeral
   LangGraph runner with tracing disabled. Preparation checks the request scope.
   Proposal binds nine strict LangChain schemas to an optional offline chat model.
   The model receives the screened question and definitions only. A valid
   AIMessage may choose additional relevant facts for an overview. Validation
   rejects prose, invalid or repeated calls, unrequested targets and extra fields
   before any execution. An invalid batch or timeout uses local routing once.
3. One round allows three distinct StructuredTool calls to fit the existing
   three-part response. Interpretation requests allow two, reserving room for a
   missing-source notice. House inventories, divisional signs, transit signs and
   period boundaries are standalone calculations. ToolMessage content is a
   status code. Its local artifact carries the typed operation, engine, settings,
   snapshot revision, evidence or summary and applicable timing. Collection
   checks IDs, scope and provenance. There is no retry edge in this use of the
   graph, tool-to-model feedback, checkpoint or conversation memory.
4. The authorized evidence projection, snapshot Dasha and division services,
   bounded transit worker and approved keyword search perform the work.
   Each search scans at most 24 candidates and keeps at most six. The Phase 3
   response planner validates claims independently. Missing knowledge can
   retain facts with a shared limitation. Final release rechecks the account,
   snapshot stamp and revision, and any cited match under the existing locks.
   Standalone summaries carry no review claim. The client checks context,
   length and time binding and renders them as calculated facts.

## Offline verification · 13 December 2026

The [test matrix](../../backend/tests/unit/test_chart_tools.py) uses synthetic
snapshots, mocked authentication, ownership and approval reads and the real
calculation and rendering code. The sample is a development regression set.
The following are mechanical checks, with no human usefulness ratings or live
model selection measurements.

| Check | Local baseline | Handwritten LangChain proposals |
| --- | --- | --- |
| Expected tool names and arguments | 21/21 each | Supplied in fixtures |
| Execution and expected answer fields | 21/21 | 21/21 matched baseline, with call IDs checked separately |
| Compound completion | 4/4 | 4/4 |
| Cited sign and Nakshatra explanations | 2/2 bilingual turns | Same two citation IDs per turn |
| Ambiguity and unsupported or unsafe requests | 7/7 withheld | Screened before selection |
| Invalid batches and selector timeout | Local fallback | 16/16 invalid batches and one timeout recovered |

A separate Moon overview selected three facts against one baseline fact.
Additional checks cover stale data, owner isolation, approximate time, unknown
precision, duplicate geometry, missing and withdrawn evidence, transit time,
tool failure and multilingual comparison. English, Nepali, Romanized Nepali
and mixed requests are represented. Proper names may remain in English.

From the repository root load `. .\scripts\env.ps1`. From backend with
the project virtual environment active, use a fresh D-drive pytest base directory.

```powershell
python -m pytest -q --basetemp="D:\DevCache\tmp\tools-$([guid]::NewGuid())" tests/unit/test_chart_tools.py tests/unit/test_personalized.py tests/unit/test_personalized_contract.py tests/unit/test_reading_graph.py tests/unit/test_response_planning_evaluation.py
```

244 focused tests passed. Ruff and targeted mypy with silent imported modules
passed for the nine changed backend files. In frontend, build and serve Next on
127.0.0.1 port 3114, then run the following checks.

```powershell
node --test src/lib/api/chat.test.mjs src/components/user/birth-profile-ui.test.mjs
node --test --test-name-pattern="chart tools|compound assistant" e2e/chat-browser.test.mjs
```

The production build, TypeScript and focused ESLint passed. Node reported
18 passes and two unrelated optional report fixtures skipped. Four Chromium
tests with intercepted API responses covered English desktop and Nepali mobile
rendering, keyboard disclosure, partial results, conditionality, unsupported
requests and horizontal fit. These checks do not establish connected behavior.

No database, live inference, external review, publication, ledger changes or
deployment were involved. The reported 326 revisions, 163 bilingual pairs
and 20 releases were left untouched and were not recounted. Existing independent
review authority still expires 19 December 2026 at 23:59 Nepal time. Free-form
semantic release remains unqualified. Future external tool processing requires
explicit authorization and a metered gateway operation. Phase 5 can build on
the stateless boundary, subject to fresh context and evidence checks each turn.
No memory work was started.

# Assistant V2.1T.2 · Constrained semantic fallback

19 December 2026. Started at a20433a on main. **Hosted execution awaits owner authorization and account preflight.**
No provider credentials accessed, requests sent, local models installed or editorial decisions made.

## Run the rehearsal

Open [local login](http://127.0.0.1:3201/login) as `conversation-lab@example.com`.
From the repository run `.\scripts\academic-demo.ps1 Password -Semantic` and clear the clipboard after pasting.
Calculate **Synthetic exact** and select it in Assistant. Try “My Jupiter house?” → “Oops, make that Shani pls” →
“What about its sign?” The expected replies are Jupiter in house 5, Saturn in house 3 and Saturn in Aquarius.
A saved thread must be linked to the chart when created.

The running instance uses a scripted provider. Start with `.\scripts\academic-demo.ps1 Start -Semantic -MockSelector`,
omit the last switch for baseline, or stop with `.\scripts\academic-demo.ps1 Stop -Semantic`.
This machine has a dedicated copy of the shut-down unified academic cluster and a fresh student account.
The V2.1T.1 supervisor was stopped to free the shared ports. No source cluster was reset or edited.
Local traces and browser captures are under `D:\DevCache\Kundali\academic-demo-v21t2`.

## Integration

The [shared tool service](../../backend/app/services/tool_chat.py) runs normal recognition first.
Only a single screened unsupported clause in the isolated development prototype can proceed.
Successful answers, safety decisions, ordinary requests, ambiguous local choices, partial compounds and missing knowledge bypass selection.
The default feature flag `ASSISTANT_SEMANTIC_FALLBACK_ENABLED` is false. Enabling it alone installs no transport.

[Local candidates](../../backend/app/ai/semantic_fallback.py) use a bounded vocabulary and typed references.
A correction may retain a single verified property. Missing level or placement gets a local question.
The selector receives one synthetic question and a subject or level anchor. It can choose a listed label, clarify or abstain.
It never receives chart values, account information, history prose, birth inputs, sources or tool access.
The Groq adapter checks exact packet hashes before exchange and validates the model and envelope.
Malformed or unlisted selections and transport failures preserve the unsupported result.
The service releases database locks before selection, rechecks the user and snapshot afterward, then uses existing tools,
grounding, release checks and history verification. Temporary and saved requests share this path.

## Connected results

[24 cases](../../backend/tests/fixtures/v21t2.json) specify language, text, one-based parent and expected target.
Both arms used authenticated HTTP on the same synthetic exact snapshot, Kathmandu, 18 January 2024 at 05:45 local.
The baseline used the V2.1T.1 path with fallback disabled. The hybrid used a cooperative scripted exchange.
These are development measurements. The selection vocabulary and mock were developed with the cases visible.
No measured gain can be attributed to a hosted model.

| Measure | Baseline | Mock hybrid |
| --- | ---: | ---: |
| Complete grounded answers on 17 calculation requests | 3 | 15 |
| Correct supported calculations including two date-only replies | 3 | 17 |
| Complete contextual turns, rows 2, 3 and 5 | 0/3 | 3/3 |
| Targeted clarification, rows 17 and 18 | 0/2 | 2/2 |
| Whole-request stops, rows 21–24 | 4/4 | 4/4 |
| Fully supported education interpretation | 0/1 | 0/1 |

Rows 1, 4 and 19 stayed complete. Rows 2–3 and 5–14 gained complete answers.
Automated checks compared ordered targets and evidence against calculated facts and the Dasha endpoint.
Rows 15 and 16 gave verified period dates but did not calculate remaining duration or answer “almost”.
Row 20 returned the education overview with insufficient approved knowledge in both arms. V2.1K.2 remains pending.
The earlier seven-turn challenge now yielded three complete calculations, two targeted prompts, one dates-only reply
and one unsupported Nepali education paraphrase. That last miss occurred before retrieval.

207 focused Python tests passed. Ruff and focused mypy passed. Chromium confirmed saved reopening, contextual correction,
mobile Nepali, Dasha choice, confirmation and citation expansion. Delaying the actual HTTP response showed no answer
before delivery and progressive display afterward. No owner scoring or independent review took place.

## Frozen hosted proposal

The [previous two-provider study](assistant-v21r-results.md) recorded 12/12 valid Groq dispatches versus
7/9 Gemini 3.5 Flash-Lite dispatches, including two Gemini 503s. Both had zero reported spend under then-confirmed
free access. Gemini used fewer aggregate tokens over fewer attempts. Its previous unpaid processing conditions
require separate acceptance. Groq previously had owner-confirmed global zero retention and supported strict schemas.
The [Groq semantic diagnostic](assistant-v21sl.md) preserved meaning on only 10/19 proposals despite 19/19 valid schemas.
These are historical observations. Current quota, privacy settings and free access are unverified.

Recommend one diagnostic with Groq openai/gpt-oss-120b only. Eight fallback menus have one executable choice
plus clarification and abstention. They test acceptance of local anchors. Only five Dasha menus distinguish two
executable actions. Compare those separately with local choices before considering any continuing provider use.
Keep ordinary serving deterministic. A good mock cannot establish the value of a hosted model.

- [Frozen batch](../../backend/tests/v21t2.py) pins the normalized case file and the ordered request bodies.
  Rows 2, 5 and 6–16 only. SHA-256 of LF-joined bodies is
  `e20832913eb50ed0c1290a570b2917c28ea972089be1dc4281bf384583435dc0`.
- One pass, 13 requests maximum, one at a time, at least 65 seconds apart, 30 minutes maximum.
  Each body is under 1,500 bytes. Reserve 4,096 tokens per call including 128 completion tokens, 53,248 total.
  Free tier only, zero spend, no retries, probes, repairs, tools, paid fallback or provider switching.
- Use the same 24 cases and parent links. Recheck expected active periods before dispatch. Stop if the schedule has
  changed. Score released answers against chart facts, period boundaries and requested meaning. Partial answers,
  dates without requested duration, incorrect bindings and unanswered turns earn no completion credit.
- Require at least 13/17 complete calculations, all three baseline successes, both targeted prompts, all four stops,
  at least 11/13 correct first choices including 4/5 Dasha choices, and evidence on every released calculation.
  No privacy, grounding, cost or authorization violation is acceptable. Report latency and usage separately.
- Stop on packet or order mismatch, invalid envelope or choice, transport error, timeout, quota or privacy uncertainty,
  unexpected billing, changed context, unsupported release or loss of custody. Count an uncertain attempt as spent.
  The in-process batch guard is single-use. The current launcher has no live dispatch mode. A separately authorized
  operator must attach the existing bounded transport with durable reservations and deadline enforcement before live use.

**Single checkpoint.** The owner must authorize this signed batch and confirm the matching private idle Groq project,
correct stored key association, model availability, sufficient free quota, disabled billing, global inference zero retention,
batch storage off and acceptance of processing these synthetic packets. Do not paste a key in chat.

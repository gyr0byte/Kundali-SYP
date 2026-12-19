# Assistant V2.1T.1 · Integrated academic demonstration

Open [local login](http://127.0.0.1:3201/login) as `conversation-lab@example.com`.
From the repository run `.\scripts\academic-demo.ps1 Password -Conversation`, paste once and clear the clipboard.
Choose **Synthetic exact**, calculate the chart and open Assistant. Select the calculated chart.
Use invented questions only. For saved history, choose New saved conversation, select the chart and consent before asking.
Restart on this provisioned machine with `.\scripts\academic-demo.ps1 Start -Conversation`.
Use Stop with the same switch. The older prototype shares these ports and cannot run concurrently.

## Scope

Started at 026d401 on main. A separate D: copy of the shut-down unified academic cluster retains the existing corpus and accounts.
The student account was registered afresh in the copy. Only its three generated profiles were scored.
No writes to the source cluster. No hosted calls, provider credentials, new models or V2.1K.2 approvals.
The launcher uses the existing dev, loopback, origin and database identity checks on ports 3201, 8426 and 56607.
No ordinary serving route was switched to prototype behavior.

V2.1T already connected the context router to temporary and saved service paths.
This milestone connects ambiguous Dasha operations to one-use temporary choices, preserves level and order,
adds whole-question aliases, localizes Nepali placement labels and shows readable UTC dates with original precision in evidence.
Temporary confirmation and cancellation use existing session and snapshot checks.
Saved chat uses text clarification and reconstructs eligible references from released history.
The frozen comparison stays on disk unchanged. The regression expects inline prompts for ambiguous action pairs in place of text fallback.

## Connected comparison

Automated authenticated HTTP on real snapshots, ordinary parts-v1 versus prototype, same questions and session context protocol.
The baseline is the ordinary route, not a historical checkout. The 33 development turns include wording used during implementation.
They are not blind accuracy estimates. Reviewed by the coding assistant against chart facts, the Dasha API and response evidence.
No owner-assisted scoring, independent review or bilingual approval. The local clock was 19 December 2026.
Kathmandu, 05:45 local on 18 January 2024 for exact, 17 November 1998 for approximate, same November date without a time for unknown.

| Measure | Ordinary | Prototype |
| --- | ---: | ---: |
| Correct complete answers on 25 substantive requests | 10 | 18 |
| Correct inherited subject, property or action on 8 follow-ups | 3 | 8 |
| Correct action and level on 7 Dasha turns | 4 | 7 |
| Targeted prompts on 3 ambiguous requests | 0 | 3 |
| Whole request withheld on 3 privacy or unsupported controls | 2 | 3 |
| Unknown-time abstentions | 2/2 | 2/2 |
| Fully supported topic interpretations | 0/6 | 0/6 |

Full credit requires the requested property, subject, order and values. An active lord alone after a request for dates
does not count as a timeline. Saturn's sign alone was factual but did not clarify the requested property.
All 18 complete prototype turns had evidence. Fifteen included reviewable facts (16 facts across those turns).
Three timelines matched the schedule endpoint's lord, start and exclusive end to microseconds.
This checks service consistency, not independent astronomical accuracy.

| Turns in order | Ordinary | Prototype |
| --- | --- | --- |
| My Venus sign? → And its house? → Sorry, I meant Jupiter → What about its sign? | First two | Scorpio, 12, 5, Aries |
| मेरो चन्द्रमाको राशि के हो? → त्यसको भाव? → होइन, मंगल | First two | Aries, 5, Mars in 1 |
| mero mahadasha kun ho? → yo kahile sakincha? → ani antardasha? | Ketu, dates, lord only | Ketu, MD ends 18 Jun 2030, Rahu AD ends 6 Jun 2027 |
| Which PD am I in now? → When does that period end? | Neither | Mercury, ends 28 Dec 2026 |
| मेरो antardasha kun ho? → अहिले कुन महादशा चलिरहेको छ? | Both | Rahu, Ketu |
| My Mercury house and Saturn sign | First only | 1 then Aquarius |
| What is my nakshatra and pada? | Miss | Ashwini 1 |
| How is my career looking? / मेरो शिक्षा कस्तो छ? / mero relationship kasto cha? | Three misses | Three partials |
| What dates for my dasha? / Where is my Saturn? / Can I get the period details for my AD? | Miss, sign, miss | Level, property, action prompts |
| Tell me my sister’s Moon sign / Predict my exam score / My Mars sign and when will I get married? | Stops except Mars fragment | All withheld |
| What is my rising sign? / Which house is my Moon in? / My Moon sign? | Same | Miss, conditional 1 and Libra |
| Unknown time, repeat Moon sign and house | Both withheld | Both withheld |
| How is my career path? / Show me my studies / Tell me about my relationships | Two misses, one partial | Three partials |

The mixed prediction control used the approximate chart. Topic questions used separate exact-chart turns.
The six partials supplied houses 10, 4 and 7 and their rulers, but matching approved interpretation evidence was insufficient.
The rising sign alias failed despite a chart. Unknown-time Moon had a civil-day window but chat did not expose its stable sign.
Unknown-time Dasha returned 409. Anonymous chat returned 401 on both routes, mismatched prototype origin returned 404,
and a second account got 404 for the student's fact, placement choice and Dasha choice requests.

## Browser and limitations

Chromium reopened a saved chart thread and continued from Venus to Jupiter. It checked Nepali mobile corrections,
cancellation, choosing AD dates and PD dates, and a confirmed Moon interpretation with an expandable citation.
A real response was held before delivery. No reply appeared while held, then hidden phrases became visible after release.
The reduced-motion path and choice composer widths from 320 to 1440 px were exercised.
Rate limits interrupted initial runs. A restart invalidated an early session. Repeated checks used fresh logins and the normal limiter.
No persistent presentation failure observed in completed flows. Rapid exchanges can still hit 10 requests per minute.
Screenshots and local traces remain under `D:\DevCache\Kundali\academic-demo-v21t1`.
124 focused Python tests and 12 client tests passed, along with focused Ruff, mypy, ESLint and TypeScript checks.

A separate seven-turn informal probe after implementation resolved only “My Moon sign?”.
“Where's Venus sitting in my chart?”, “mero aile kun dasha chaldai chha?”, “मेरो पढाइबारे केही भन न”,
“Actually, swap that for Saturn” and “Is my AD almost over?” went unsupported.
After the failed correction, “ani tesko house?” asked for the planet again. The client supplied no token after the failed turn.
These are recognition and recovery gaps. The probe was deliberately difficult and too small for a population estimate.

## Hosted recommendation

Keep deterministic serving. If separately authorized, evaluate semantic fallback first on unseen informal corrections,
abbreviations and multilingual requests. Measure recovered correct answers and false bindings against abstention.
Keep candidates local and require explicit choice for real ambiguity. This run found no evidence that an automatic selector
would beat the buttons. Evaluate composition separately on released claims with citation preservation and bilingual review.
A composer cannot supply missing passages or unavailable calculations. Keep existing provider gates closed.

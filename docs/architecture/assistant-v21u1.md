# V2.1U.1 · Conversational Assistant

Built on V2.1U at `e54180662f643689980983e2df09bd59a4293b83`. The isolated
[prototype setup](assistant-v21u.md) still applies. Only use synthetic data.

## Sign in on the provisioned machine

Open [local login](http://127.0.0.1:3201/login) in a private browser window.
If the supervisor has stopped, start it from PowerShell in
`D:\SYP\Kundali` with `.\scripts\academic-demo.ps1 Start -Prototype`.
Keep other demo launchers stopped. In another PowerShell window at the same
location run `.\scripts\academic-demo.ps1 Password -Prototype -Role user`.
Use `tier1-viva-user@example.com`, paste the synthetic password and immediately
clear the private clipboard with `Set-Clipboard -Value ''`.

Select **Synthetic Ashwini**, calculate the chart, then open **Assistant**
through the workspace navigation. Select the calculated chart, then try the
career starter. To stop later run `.\scripts\academic-demo.ps1 Stop -Prototype`.

## What changed

The existing overview router recognized a small set of subject phrases.
“How is my career path?” matched neither those phrases nor the placement
grammar. The prototype now tests complete additional questions only after
the normal scope and topic checks, behind the existing local authorization
and database gate. Saved turns use that gate too. The original question
remains intact for screening, display, request binding and history.

| Example | Existing operation |
| --- | --- |
| How is my career path? · What does my chart say about my career? | Career overview, tenth house and ruler |
| Mero career kasto cha? · मेरो करियर कस्तो छ? | Same career overview |
| Tell me about my education. · Mero studies kasto cha? | Education overview, fourth house |
| What does my Kundali say about relationships? | Relationships overview, seventh house |
| Give me a general birth chart overview. | Birth overview |
| मेरो Mars कुन house मा छ? | Natal placement |
| What does my Moon sign mean? | Approved placement interpretation |
| मेरो महादशा कहिले सकिन्छ? | Current period timeline |

On this synthetic chart, the tenth house is Virgo with Ketu. Mercury, its
ruler, is in Sagittarius in house 1. The source search returned insufficient
approved knowledge. The conversation shows those computed facts and the
evidence gap. The expanded method contains the other placements and period
boundaries. The time warning remains visible on approximate charts.

The reading cannot predict career success, promise employment, or infer a
personal outcome from a house. Current transit requests stay separate from
natal readings. Unrecognized qualifiers, new compound forms, Yoga and D60
can still be unavailable. Interpretation depends on approved evidence.

## Reading and controls

The scrollable thread keeps the composer at the bottom. Scroll up to pause
following replies and use the latest-reply control to return. Expand chart
facts, method, sources or review and reporting controls in place. Stop cancels
the browser wait. An already committed saved turn may still appear in history.

The browser receives one complete response after authorization, execution
and evidence release. The existing client validator checks the response and
passages before display. For new replies, the visual copy reveals groups of
up to three whitespace-delimited words in order every 100 ms, batching long
answers. **Show full answer** finishes immediately. The accessible text is
available together and only a status update is announced. Reduced motion and
reopened history skip the effect. No model or streaming endpoint is involved.

## Local evidence

Chromium screenshots are in `D:\DevCache\Kundali\v21u1`. Compare
`before-en.png` with `after-en.png` and `before-ne.png` with `after-ne.png`.
See `method-en.png`, `citation.png` and `saved-en.png` for disclosures and history.
The [Playwright check](../../frontend/e2e/assistant-prototype.mjs) takes a
synthetic password on standard input from the local Windows credential store.
From the frontend directory use arguments `--dialogue en ne` for career,
scrolling, motion and saved replay, or `en ne` for the interaction regression.
Space runs by at least a minute to respect the existing ten-request limit.
The disposable prototype retains synthetic saved test conversations.

On 17 December 2026, 220 focused Python tests and 12 frontend contract tests
passed. Ruff, mypy, TypeScript, ESLint and the Next build passed. Chromium
verified the original failure, both career languages, Romanized and mixed
questions, saved replay, follow-ups, disclosures, cancellation, partial
answers, reduced motion, immediate reveal and scrolling. A held request
exposed a cancelled draft being submitted again when the Stop control became
Send during the same click. Separate button identities and cancellation of
the default event fixed this. The regression checks the next POST body.
Testing covered Chromium only. Screen-reader behavior was not manually audited.

# V2-E · Expanded contextual Assistant

23 December 2026 · [Roadmap](v2-roadmap.md) · [Supervised academic use](academic-demonstration.md)

Start on the isolated Prototype as the synthetic User. Choose **Ask Assistant** next to a result, then use a suggested question or type your own. The heading identifies the active selection. Expand **Evidence and method** for the supporting details. Use **Close** or Escape to return to the workspace. Choose another chart, pair, calendar date or event there to start a fresh conversation.

## What to ask

| Workspace | Available questions and limits |
| --- | --- |
| My Kundali and Grounded Assistant | D1 keeps the existing planetary, Nakshatra, Dasha, compound, correction and approved reading functions. An explicit supported division or named formation in the unsaved chart composer opens the calculation conversation. |
| [Divisions](v2-d-divisions.md) | D2, D3, D7, D9, D10 and D12 signs, divisional Lagna, Whole Sign houses, method and uncertainty. An approximate time conditions the result. An unknown time supplies only a conservative Moon window. The Assistant withholds ambiguous signs and houses without sufficient geometry. |
| [Natal Yogas](v2-c-natal.md) | Gajakesari, Budhaditya, Ruchaka, Bhadra, Hamsa, Malavya, Shasha and Chandra-Mangala. Ask about presence, formation conditions, sign evidence and sources. Manglik uses the Kerala check for Mars in houses 2, 4, 7, 8 or 12 from D1 Lagna. The check stays separate from Milan points. |
| [Milan](milan-qualification.md) | The header shows bride then groom. Ask about Varna, Vashya, Tara, Yoni, Graha Maitri, Gana, Bhakoot or Nadi, their rules, the total or the highest and lowest fractions of available points. Ties remain visible. All eight verified scores are required for a total. |
| [Panchang and transits](v2-b-calendar.md) | Ask about the selected weekday, Tithi, Nakshatra, Nitya Yoga, Karana, sunrise, sunset and provisional transition brackets. The anchor is sunrise or the labeled civil reference. Select a calendar ingress or station for local time, UTC evidence, sign and motion. Select a compatible chart in the calendar for houses from Lagna and natal Moon. Upcoming ingresses in Transits use the selected search window and UTC event. |

## Synthetic conversations

These examples summarize the observed calculations. They do not establish independent astrological accuracy.

- With Synthetic Ashwini in D9, “Mero Chandra kun ghar ma cha?” gives Aries, house 9. “And Jupiter?” gives Cancer, house 12. “No, D12 please” keeps Jupiter and gives Leo, house 4. The main chart stays on D9. “D9 or D3?” offers a choice.
- In D1, “बुधादित्य योग छ?” gives “योग छैन” with Sun in Capricorn and Mercury in Sagittarius. “Moon र गुरुको गजकेसरी योग” gives “योग छ” with Moon and Jupiter in Aries.
- With Ashwini as bride and Companion as groom, “Total score?” gives 18.5 of 36. With Window as groom, Yoni and Gana vary. The total is withheld. “Nadi kati?” gives 8/8 for that incomplete comparison.
- Select 13 December 2026 AD in Kathmandu and Jupiter’s retrograde station. “When is this station?” gives 06:15:57 local time. “Natal overlay” with Ashwini gives house 9 from Lagna and 5 from the natal Moon.

The resolver recognizes a bounded English, Nepali, Romanized Nepali and mixed vocabulary. Reply language starts in the workspace language. “In Nepali” or “In English” can repeat the previous subject. Use explicit names for corrections. Unrecognized phrasing can lead to clarification. The Assistant cannot resolve arbitrary names or relative dates, calculate D60, supply unsupported formation rules, infer missing birth times, certify an official Panchang, predict a marriage or advise accepting or rejecting a partner. Traditional classifications have no established predictive validity.

## Evidence, authorization and privacy

The baseline was SSH-verified `c91a471` on main, matching origin/main. The [temporary question route](../../backend/app/api/v1/chat.py) accepts a bounded question, language and capability only. It checks the local Prototype boundary, CHAT_USE permission and live account session and runs existing input screening. A capability can be evaluated separately for future access decisions. No plan, quota or billing state was added.

[Selection and follow-up resolution](../../frontend/src/lib/context-question.ts) and [answer formatting](../../frontend/src/components/user/context-answer.ts) run deterministically in the browser. The screen route grants no chart access. For each answer the browser requests fresh authenticated calculations using only the selected identifiers or calendar inputs. The owner-scoped chart services validate snapshots. Divisions must match the method, revision, geometry and source. Milan reads the two formation summaries before rechecking the ordered comparison, pinned methodology and half-point arithmetic. Events must match the requested event ID or calendar body, event type and instant. Overlays require the same instant and a current compatible owned chart. No chat-supplied score, placement or passage enters these calculations.

[Temporary conversations](../../frontend/src/components/user/ContextAssistant.tsx) use the existing progressive reply renderer. Closing, changing the bound workspace selection, signing out or 15 minutes of inactivity clears the in-memory dialogue. A failed verification clears previous answers and asks the user to reopen the result. Remote changes are checked on a fresh calculation, without background polling. The existing consent-based [saved conversations](saved-conversations.md) retain their previous scope. These new temporary questions are outside saved threads and practitioner review submission. Existing approved passage retrieval, citation checks, provider isolation and deterministic serving remain in place.

## Development verification

- The focused backend suite passed 340 tests, including input screening, unsupported payloads, context, chart tools, divisions, natal formations, Milan, Panchang and transits. A test fixture previously selected the first registered endpoint, now report readings. Resolving the actual chat route corrected 29 synthetic authentication failures. Ruff, mypy and all five import contracts passed.
- The focused frontend suite passed 44 tests across question resolution, chat, division and transit APIs, calendar, Milan summaries and report evidence. Separate TypeScript and ESLint checks passed. The production build generated 30 pages.
- [Connected Chromium check](../../frontend/e2e/context-assistant-connected.test.mjs) used the authorized loopback Prototype. The synthetic estimate fixture uses the example Kathmandu inputs from the walkthrough with approximate time. The exercise also used Ashwini, Companion and Window. It covered both languages, mixed and Romanized prompts, a division correction, a simulated stale division response, chart changes, complete and incomplete comparisons, date changes, a station, overlay and ingress. The existing natal composer resumed after the temporary exchange and displayed the approved Mercury passage and citation. An English division dialogue also passed a 200% CSS zoom width check. Horizontal fit was checked at 1440, 1280, 820, 768, 390 and 320 CSS pixels. The browser run uses reduced motion. Repeating it requires separate synthetic authorization, the four fixtures, a private D: directory in `KUNDALI_CONTEXT_OUTPUT` and the synthetic User password on standard input.
- A separate synthetic account received private 404s for the first account’s snapshot, six divisions, formation report, report readings, transit overlay and ordered comparison. The read-only admin inventory counted 26 serving sources, 332 active approvals and 332 retrieval-eligible revisions. This is a count check without a repeat of per-revision hash verification.
- Private screenshots and logs remain outside Git under `D:/DevCache/Kundali/v2e`. The screenshots are `division.png`, `formation.png`, `yoga-ne.png`, `milan.png`, `incomplete.png`, `day.png`, `station.png` and `ingress.png`.

Independent bilingual, practitioner, accessibility, Panchang convention, knowledge and rights reviews remain open under the [academic release restrictions](academic-release.md). No migrations, knowledge publication, hosted inference or public deployment. V2-F remains pending.

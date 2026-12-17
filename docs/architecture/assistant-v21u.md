# V2.1U · Interactive deterministic Assistant

17 December 2026. Based on [V2.1P-L](assistant-v21pl.md) at
`25fd395bdb9c5e135eaaa8db72524d4bceb0f89e`. The hosted study remains stopped.
Use only synthetic charts in this supervised local academic demonstration.

## Run on the provisioned Windows machine

Use the provisioning Windows account and a private browser window. Keep other
demo launchers stopped because they share browser cookie scope and Next dev
output. In PowerShell, start the supervisor if it is not already running.

```powershell
Set-Location D:\SYP\Kundali
.\scripts\academic-demo.ps1 Start -Prototype
```

Wait for the ready message. Open [local login](http://127.0.0.1:3201/login)
and enter `tier1-viva-user@example.com`. In a second PowerShell window run

```powershell
Set-Location D:\SYP\Kundali
.\scripts\academic-demo.ps1 Password -Prototype -Role user
```

Paste the local synthetic password, clear it with `Set-Clipboard -Value ''`
and sign in. Use a private clipboard with history and sync disabled.
Choose **Synthetic Ashwini** on the User chart page. Calculate, then use the
**Assistant** navigation link to keep the chart in the workspace. Select that
calculated chart in unsaved chat at `/user/assistant`. Look for **Academic
prototype** above the composer. The interface language sets the initial reply
language. English, Nepali, Romanized Nepali and mixed phrasing can all be used.

After the session, sign out, close the private window and run
`.\scripts\academic-demo.ps1 Stop -Prototype` in the second terminal.

## Walkthrough

| Ask | Expected interaction |
| --- | --- |
| Which sign is my Moon in? | Direct answer, Aries with the Moon fact ID |
| What about its Nakshatra? | Uses the previous Moon reference and shows Ashwini |
| Mero kundali ma Chandra kata parcha? | Choose House for house 5 or Sign for Aries |
| Can you interpret the sign my Moon occupies? | Cancel, then ask again and confirm. Expand Source details for the approved Moon in Aries passage |
| My Dasha | Choose Mahadasha, Antardasha or Pratyantardasha for the current lord |
| When does it end? | Current period boundaries for the selected level |
| मेरो चन्द्रमाको राशि र नक्षत्र बुझाउनुहोस् | Two separately cited interpretations in Nepali mode |
| मेरो Venus को house बुझाउनुहोस् | Confirm for house 12 and an explicit gap in approved interpretation |
| Where is my Moon? | Edit question cancels the proposal and restores the draft |
| Mero janma nakshatra ra pada ke ho? | Ashwini, Pada 1 |
| D60 | Unavailable |

The normal ten requests per user per minute include choice replies. Pause
between groups. Only the ordinary parser handles saved history, general
questions, overviews and other established operations. Existing compound
limits apply, with up to three clauses and room needed for missing evidence.
Astronomical positions are computed. Traditional interpretations are for
reflection and cultural exploration. They are not scientifically established
predictions.

## Isolation and limitations

The disposable directory `D:\DevCache\Kundali\academic-demo-v21u` was created
once from the stopped synthetic unified cluster, with its own TLS paths and
local DPAPI-protected demo settings. Start and stop never provision, reset or
reseed either cluster. This machine-specific prerequisite is outside Git.
The prototype uses web port 3201, API 8426 and PostgreSQL 56607 on loopback,
with a fresh JWT signing secret each launch. The API requires the explicit
development flag, local origin, authenticated chat permission, active session,
and dedicated database name, OID and port. The frontend flag alone grants
nothing. No model, provider credentials or production activation are needed.

One pending choice per owner and login family lives in a bounded, single-worker
memory store. It expires after two minutes or on restart. A new prototype
question supersedes it. A reply must match the nonce, original question,
language, chart and context. The server consumes it once and rechecks snapshot
evidence before execution. Editing cancels first. Clearing or leaving the
screen discards the visible controls. Unsubmitted choices then expire server
side. Saved conversations do not store proposals.

Location clarification covers single named planets. Unrecognized or complex
multi-planet ambiguity can still require rephrasing. No free-form prediction,
Yoga detection, D60 calculation or invented interpretation is supplied.
Next priorities are broader reviewed bilingual cues, clearer multi-clause
clarification and additional approved passages.

## Verification

The [browser check](../../frontend/e2e/assistant-prototype.mjs) runs from
`frontend` with the D-drive environment loaded, using the installed Playwright
Chromium, the synthetic user password on standard input and arguments `ne en`.
It signs in, calculates the chart and submits real requests. Screenshots are
in `D:\DevCache\Kundali\v21u-browser` including `en-conversation.png`,
`ne-conversation.png`, `en-placement.png`, `en-confirm.png` and `en-period.png`.
The browser check suppresses the Next development overlay in thread captures.
The English and Nepali composer checks cover 320, 390, 768, 820, 1280 and
1440 CSS pixels. These checks do not establish production readiness.

On the provisioned machine, 256 focused backend tests, 12 supervisor tests
and 12 frontend chat contract tests passed. Ruff, mypy, ESLint, TypeScript
and the Next production build passed. Both live Chromium sequences passed
with no uncaught page errors. Development logs included existing logo
aspect-ratio warnings and the reduced-motion notice. The first consecutive
language runs encountered HTTP 429. The final script waits 61 seconds between
language runs. An initial assertion assumed the missing Venus source would
be the only part. The verified response preserves the computed house first
and gives the evidence limitation second.

# Supervised Kundali demonstration · Phase 8.2A

14 December 2026 · Windows · Controlled Nepal academic use

**Use [the unified login](http://127.0.0.1:3200/login) for the entire viva.** It contains five fictional accounts, two synthetic profiles and six approved bilingual passages. The Assistant uses deterministic chart facts and reviewed evidence. No live model or independent practitioner assessment is involved.

## Start and sign in

Use the Windows account that provisioned this machine. Open two PowerShell terminals at `D:\SYP\Kundali`. Run this in the first and wait for the login URL. Cold compilation can take several minutes.

```powershell
.\scripts\academic-demo.ps1 Start -Unified
```

Run one matching command in the second terminal. Keep the clipboard private, disable clipboard history and sync, paste only into the local sign-in form and immediately run `Set-Clipboard -Value ''`. Log out between accounts or use isolated browser profiles. Never reuse personal data. Keep other demo launchers stopped because browser cookies share the host and the integrated launchers share a Next dev directory.

| Sign-in | Panel and purpose | Password command |
| --- | --- | --- |
| tier1-viva-user@example.com | User | `.\scripts\academic-demo.ps1 Password -Unified -Role user` |
| tier1-viva-astrologer@example.com | Approved Astrologer | `.\scripts\academic-demo.ps1 Password -Unified -Role astrologer` |
| tier1-viva-reviewer@example.com | Second approved Astrologer for blinded review | `.\scripts\academic-demo.ps1 Password -Unified -Role reviewer` |
| tier1-viva-admin@example.com | Admin for users, sources and candidate acceptance | `.\scripts\academic-demo.ps1 Password -Unified -Role admin` |
| tier1-viva-editor@example.com | Separate Admin for synthetic release authorization | `.\scripts\academic-demo.ps1 Password -Unified -Role editor` |

## One-session walkthrough

1. In User, choose **Synthetic Ashwini** or create a new profile using a unique fictional label, Gregorian 18 January 2024, exact 05:45, Asia/Kathmandu, 27.7172 N and 85.324 E. Use Lahiri, Whole Sign and 365.25 days. Avoid the built-in sample, which hides Dasha.
2. Calculate. Expect Sagittarius rising, Moon in Aries in house 5 at Ashwini Pada 1 and Venus in Scorpio in house 12. Switch North Indian to South Indian and compare the table. Select a Mahadasha, expand an Antardasha and show its nine Pratyantardashas.
3. Open Assistant and select that calculated snapshot. Ask “What does Mercury represent?” then “Explain my Moon sign and nakshatra”. Expand the Mercury citation and the two Moon citations. Check the language and the [three source locators](unified-acceptance.md). Switch to Nepali and repeat with “बुध के हो?” and “मेरो चन्द्रमाको राशि र नक्षत्र बुझाउनुहोस्”.
4. Ask “Where is my Moon?” followed by “What about its Nakshatra?” to show Aries then Ashwini. Ask “Show my Venus sign and dignity” for Scorpio and neutral. Compare “Birth chart overview”, “My Dasha” (clarification) and “D60” (unavailable). Allow a minute after ten chat requests. Honor Retry-After.
5. Clear temporary chat. Open saved history, start a new thread, choose the chart and show that creation needs storage consent. Consent only for the synthetic demonstration. Repeat the Moon pair, reload and reopen the thread. Review consent is separate.
6. Use Synthetic Companion as the second chart in Milan. Show the eight components. Open Panchang for 11 December 2026 in Kathmandu. Show Transits, the natal overlay and the Jupiter ingress preference. The scheduler and outbound delivery are off.
7. Show the synthetic review under User reviews. For a fresh exercise, request review on the cited Mercury answer with explicit consent. In Astrologer, claim the matching request and inspect the evidence. Clearly identify any decision as simulated. Reviewer can inspect the independent queue, which may be empty.
8. In Admin open User management and Knowledge library. Inspect the six `viva-` sources and the accepted synthetic contribution. Explain the separate author grant, Admin acceptance and Editor authorization. The rehearsal publication was withdrawn. Its fictional Venus entry cannot supply an Assistant citation even during promotion. Ask “What is Venus?” to show safe withholding. Leave the six approved sources unchanged.

Log out, close the private session and run this in the second terminal. Wait for closed ports. The database persists.

```powershell
.\scripts\academic-demo.ps1 Stop -Unified
```

See [connected results, boundaries and custody](unified-acceptance.md). Only the three topics above have published explanations here. The wider editorial inventory, real practitioner promotion, live generation, vector serving, quality telemetry, email and push delivery are outside this session.

---

# Fallback · Phase 8.1 two-environment demonstration

14 December 2026 · Windows · Controlled Nepal academic use

**Use 3196 for the working session and 3198 for a short published-source demonstration.** If only one session is possible, use 3196 and label all evidence synthetic. Show the [publication record](academic-assistant-acceptance.md) separately. The [release notes](academic-release.md) pin the build, rights boundaries and operator tasks.

The Assistant interprets recognized requests deterministically. It uses computed facts, checks approved sources against the requested subject and can withhold individual explanations. It ranks by keywords. Never describe an answer as live model output or practitioner certification.

## Before presenting

These are instructions for a separately authorized connected session. Phase 8.1 checked files and built the app offline from its services. It did not start either database, sign in, change records or test the current browser session.

Use the provisioning Windows account and two PowerShell terminals in `D:\SYP\Kundali`. Keep passwords off the projector, disable clipboard history and sync, paste only into the matching loopback login and clear the clipboard immediately. Use a fresh private browser session per role and close all its windows between environments. Cookies can cross ports on the same host. Never run the sessions together or use real birth details.

| Session | Supervisor and local state under `D:\DevCache\Kundali` | Browser | API | Configured PostgreSQL |
| --- | --- | --- | --- | --- |
| Integrated | [academic-demo.ps1](../../scripts/academic-demo.ps1), `academic-demo-0020` | [3196 login](http://127.0.0.1:3196/login) | 127.0.0.1 port 8421 | 52427 · `kundali_tier1_integrated_demo` |
| Nepal editorial | `editorial-nepal\local.ps1` and `serve.py` outside Git | [3198 login](http://127.0.0.1:3198/login) | 127.0.0.1 port 8423 | 54924 · `kundali_editorial_nepal` |

Both markers match. Both clusters reported shut down. The ports come from local configuration. DPAPI files are present. The local CA and server certificate expiry dates are 11 December 2027 for integrated and 12 December 2027 for editorial. A live TLS handshake remains untested here. The protected launcher values, active grants, users and row counts were not queried. Use the matching launcher only. Omit `-Legacy`.

### Integrated session

Run Start in the first terminal. Wait for the ready message after API health and login compilation. In the second terminal run only the Password line for the desired account. Run Stop there at the end.

```powershell
.\scripts\academic-demo.ps1 -Action Start

# Choose one at each sign-in
.\scripts\academic-demo.ps1 -Action Password -Role user
.\scripts\academic-demo.ps1 -Action Password -Role astrologer
.\scripts\academic-demo.ps1 -Action Password -Role reviewer
.\scripts\academic-demo.ps1 -Action Password -Role admin
.\scripts\academic-demo.ps1 -Action Password -Role editor
# After pasting
Set-Clipboard -Value ''

# After logout
.\scripts\academic-demo.ps1 -Action Stop
```

### Nepal editorial session

```powershell
D:\DevCache\Kundali\editorial-nepal\local.ps1 -Action Start

# Choose one in the second terminal
D:\DevCache\Kundali\editorial-nepal\local.ps1 -Action Password -Role user
D:\DevCache\Kundali\editorial-nepal\local.ps1 -Action Password -Role admin
# After pasting
Set-Clipboard -Value ''

# After logout
D:\DevCache\Kundali\editorial-nepal\local.ps1 -Action Stop
```

| Port | Password selector | Recorded sign-in | Demonstration responsibility |
| --- | --- | --- | --- |
| 3196 | user | tier1-demo-user@example.com | User chart, chat and consent |
| 3196 | astrologer | tier1-demo-astrologer@example.com | Astrologer queue, contributions and synthetic permission |
| 3196 | reviewer | tier1-demo-reviewer@example.com | Separate blinded practitioner assessment |
| 3196 | admin | tier1-demo-admin@example.com | Admin accounts, review oversight, moderation and reports |
| 3196 | editor | tier1-demo-editor@example.com | Separate synthetic release authorization and withdrawal |
| 3198 | user | editorial-reader@example.com | Reader for approved bilingual evidence |
| 3198 | admin | editorial-admin@example.com | Editorial administration. Leave unused during the viva |

Selectors identify accounts across three panels. No practitioner login is documented on 3198. Sources include both PowerShell mappings, [integrated acceptance](integrated-acceptance-traceability.md) and [editorial acceptance](academic-assistant-acceptance.md).

**On failure**, keep the browser closed. Check the selected directory, CA, DPAPI account, Windows CIM access and available ports. Inspect only the relevant local service log privately. Never kill a listener, erase a PID file or retry against a different database. Start on 3196 checks exclusive binds and refuses an existing live cluster PID. The external 3198 launcher retains its earlier orphan recovery on Start. Check for a running session before using it. Use the matching Stop to recover an orphan. Both supervisors use a Windows job for app processes and verify database identity before fast shutdown. Wait for port closure. Records persist after shutdown.

## Viva sequence

The following is one presentation with one environment switch. Use the [Phase 7.5B chart](assistant-phase7-closure.md) and [connected controls](assistant-connected-qualification.md) as reference results. Those tests used isolated fixtures. Never assume their citations or review queue exist on 3196.

1. On 3196 sign in as User. Open `/user`. Show the personal workspace and the absence of Admin controls. Use a separate sign-in for every role.
2. Create a new profile using invented inputs and a unique demonstration label. Skip the built-in sample, which hides the Dasha timeline. Enter Gregorian 18 January 2024, exact 05:45, Asia/Kathmandu, latitude 27.7172 and longitude 85.324 east. Select Lahiri, Whole Sign and a 365.25-day year.
3. Calculate and select the new snapshot. Check Sagittarius rising and Moon in Aries, house 5, Ashwini Pada 1. Read the actual ephemeris provenance. Stop the reference comparison if settings or results differ.
4. Switch North to South Indian view. Select Moon and compare its placement with the planetary table. Only the layout should change.
5. Show Venus in Scorpio, house 12, neutral dignity. Select a Mahadasha, then an Antardasha and its Pratyantardashas. Point out the changing date ranges. Avoid treating a historical current period as timeless.
6. Open `/user/assistant` with that chart selected. Ask “List my Mars sign, house, and pada” for Sagittarius, house 1 and Purva Ashadha Pada 1. Switch to Nepali and ask “मेरो शुक्रको राशि र अवस्था के हो” for Scorpio and neutral dignity. These are chart facts. The published citation check comes at the end.
7. In English ask “my current Antardasha” followed by “When does it end?” Expect the same subperiod and its timeline. Keep the chart and conversation unchanged.
8. Ask “Give me a birth chart overview” and expand the sections. Compare the Moon with step 3. Ask “Where is Jupiter in my D9 chart?” to show a divisional placement. A missing explanation can leave a partial reading. Never import sign values from a different test chart.
9. Ask “Dasha” for clarification and “D60” for an unavailable result. Contrast with the supported Mars list. A partial response can retain supported facts without resolving the unsupported part.
10. Show temporary chat first. Start saved chat with explicit storage consent, select the chart and repeat the Mars question. Reopen the saved thread after signing back in. Distinguish encrypted chat history from chart history at `/user/history` and separate review consent.
11. For a reviewable synthetic answer use Request review and explicitly consent to sharing derived evidence. Track it in `/user/reviews`. Sign in as Astrologer at `/astrologer`, show the queue, claim and inspect the matching item if available. Label any authorized decision simulated. If there is no eligible item, show the prior connected result instead. The synthetic practitioner claimed and verified an item, while the reader and Admin could not claim it.
12. On `/admin` show user management, review oversight, knowledge library, contribution queue, accepted candidates and quality reports. Explain the separate Reviewer and Editor accounts. A review does not publish content. Leave permissions, approvals and sources unchanged.
13. Demonstrate withholding with D60 or an uncovered explanation. Show the [recorded revocation experiment](assistant-connected-qualification.md) alongside it. Revoked Mars, withdrawn Jupiter and superseded Venus excerpts disappeared from history while Sun stayed available. The earlier integrated run replaced a synthetic Tier 1 citation. Neither result requires withdrawing genuine evidence today.
14. Return as User to `/user/transits`. Select the natal snapshot, inspect dated positions and overlay, then show preferences and `/user/notifications`. An empty inbox is valid. No scheduled delivery is running. Log out, stop 3196 and close its private session.
15. Start 3198 and sign in as the editorial reader. In Assistant use general questions without attaching a chart. Ask “What does Mercury represent?” in English and “बुध के हो?” in Nepali with the corresponding interface language. Expand each citation. Expect Mercury symbolism about speech and the first prince, with `kundali-jataka-symbolism-en@1/mercury-symbolism@1` and `kundali-jataka-symbolism-ne@1/mercury-symbolism@1` respectively. Compare [fixture IDs](../../frontend/e2e/editorial-citations.json) and [questions](../../frontend/e2e/editorial-assistant.mjs). If unavailable, report the discrepancy. Do not change approvals. Log out and stop 3198.

The 7.5B browser result of two citations for “Explain my Moon sign and nakshatra” required specific Moon-in-Aries and Ashwini approvals in its disposable cluster. Do not promise that count in either persistent session. Honor Retry-After on rate limits.

## Availability by environment

All rows remain **unqualified for public production**. Available means implemented for the indicated supervised use. The last published readback recorded 326 active revisions in 163 bilingual pairs. Earlier inventories of 36 pairs describe a prior release.

| Capability | 3196 integrated | 3198 editorial | Boundary |
| --- | --- | --- | --- |
| Login, profiles, chart views, table, three Dasha levels, chart history | Available | Available to reader | Use synthetic inputs. Avoid editorial writes during demonstration |
| Grounded Assistant, follow-ups, encrypted saved chat | Available with synthetic evidence | Available with approved local evidence | Consent for storage. Unsupported requests may abstain |
| Overviews, house rulers, D9/D10 | Available | Available | Precision and evidence gates, limited independent validation |
| Practitioner queue, contributions, blinded agreement and synthetic telemetry | Synthetic fixtures only for this demonstration | Restricted by accounts and flags | Real contributions stop at candidates |
| Admin user, review and source controls | Available on synthetic records | Restricted to authorized editorial work | No editorial changes |
| Tier 1 practitioner promotion and withdrawal | Synthetic fixtures only, database name and OID bound | Restricted | Genuine promotion pending rights and independent approval |
| Milan and Panchang | Synthetic academic workflows only | Disabled | Method and convention limits remain |
| Transit positions, ingresses, overlay, preferences and inbox | Available | Available to reader | Event search is bounded |
| Scheduled transit alerts and email including reset delivery | Disabled | Disabled | Worker and sender approval required. Simulations only in prior studies |
| Push, additional vargas and natal Yoga rules | Deferred | Deferred | Calendar Yoga is a separate Panchang element |
| Hosted generation and automatic routing | Experimental picker/status, no provider credentials | Disabled | No ordinary inference. No live dispatch |
| Vector ranking and local generation | Experimental, inactive | Experimental, inactive | pgvector installation does not activate retrieval |

Phase 8.2A separately authorized the unified session above. The fallback environments remain separate and unchanged.

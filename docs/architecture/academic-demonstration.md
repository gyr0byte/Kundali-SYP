# Unified academic demonstration

For [V2-I business analytics](v2-i-analytics.md#isolated-demonstration) use a separately authorized, disposable test fixture with the V2-F, G and H switches off. Keep both analytics switches off in the academic Prototype.

The [V2-H synthetic appointment walkthrough](v2-h-marketplace.md#operator-walkthrough) runs separately on an isolated fixture. Keep its switches off here and do not migrate this Prototype.

20 December 2026 · Supervised Nepal academic use · [Qualification matrix](product-qualification.md) · [Owner checklist](academic-owner-checklist.md)

Use the existing **-Prototype** installation for all three panels. The older -Unified and conversation labs contain smaller inventories. Keep other launchers stopped. Their cookies share a host and their development servers share a build directory.

For the [V2-G payment demonstration](v2-g-billing.md), use a separate disposable test cluster and browser context. Do not enable billing, install keys, migrate the Prototype or use its accounts for payment testing. The walkthrough below remains independent of checkout.

## Start and sign in

**Obtain separate authorization for database access before starting or using the application.** Confirm whether the session permits synthetic writes such as saving charts, conversations and reviews. If restricted to inspection, use existing records and the [connected evidence](product-qualification.md#connected-evidence) for missing steps. Do not provision, migrate or refresh reports.

On the provisioning Windows account, open PowerShell at `D:\SYP\Kundali`. Use a clean shell with temporary files and browser downloads on D:. If already running, confirm the operator's Prototype terminal and ready message before reuse. A login page alone cannot identify the installation. Use no mock switches.

```powershell
.\scripts\academic-demo.ps1 Start -Prototype
```

Keep this terminal open. Wait for **Assistant prototype demo ready** and open [local sign-in](http://127.0.0.1:3201/login). The API [health check](http://127.0.0.1:8426/health) can succeed while Next.js is still compiling. Allow several minutes for cold startup and first visits. Close spare tabs and avoid simultaneous builds. If startup fails, inspect the service logs under `D:\DevCache\Kundali\academic-demo-v21u` before retrying. Never substitute a different database.

In a second PowerShell terminal at the repository root, run the command for the chosen account. It copies a local protected password. Disable clipboard history and sync, paste only at the local login, then run `Set-Clipboard -Value ''`. Sign out before switching roles. Use the default workspace preference for the staff accounts.

| Fictional account | Password command |
| --- | --- |
| tier1-viva-user@example.com | `.\scripts\academic-demo.ps1 Password -Prototype -Role user` |
| tier1-viva-astrologer@example.com | `.\scripts\academic-demo.ps1 Password -Prototype -Role astrologer` |
| tier1-viva-admin@example.com | `.\scripts\academic-demo.ps1 Password -Prototype -Role admin` |

## Walkthrough

1. Choose **Birth Profiles**. Use only **Synthetic Ashwini** and **Synthetic Companion**. For a new fictional reference use 2024-01-18 AD or 2080-10-04 BS, 05:45 exact, Kathmandu, Asia/Kathmandu, latitude 27.7172 and longitude 85.324. Approximate time conditions the result on the entered time. Unknown time uses a civil-day Moon window.
2. In **My Kundali**, calculate Ashwini with Lahiri, Whole Sign and 365.25 days. Show Sagittarius rising and Moon in Aries, house 5, Ashwini Pada 1. Switch North and South, inspect the table, open the natal Yoga rules and download PNG or PDF. Select a Mahadasha and expand an Antardasha for nine Pratyantardashas. Switch to D9 and D10. Reopen a snapshot from Saved charts.
3. Use the navigation rail or **Workspace menu**. In Milan select two separate profiles and their snapshots. Inspect all eight components and the total out of 36. In Panchang use Kathmandu and 2026-12-11 AD. Distinguish the calendar Yoga from the two natal rules. In Transits show positions, ingress events and the chart overlay. Open Notifications with the All filter to inspect the synthetic Moon ingress. [Scheduled in-app checks](transit-notification-qualification.md) require a separate bounded operator command. New subscriptions receive only eligible events from their effective time.
4. In Grounded Assistant choose the calculated chart. Ask “Where is my Moon?” and “What does Mercury represent?” Expand the cited evidence. Switch to नेपाली and try “बुध के हो?” Try D60 to demonstrate a limit. Use **Saved conversations**, create a thread with explicit storage consent, ask the Mercury question, reload and reopen. Respect rate limits. Positions are computed. Traditional meanings support cultural reflection and have no established predictive validity.
5. Ask “Tell me about my relationships” on Ashwini. Expect a bounded seventh-house explanation without a forecast. For a review handoff, return to the cited Mercury answer. With permission, request review of one supported claim, grant separate review consent and find its reference in **My Reviews**. Show **Account → Account privacy** without erasing or exporting anything. Sign out.
6. As Astrologer, find that reference in Review workspace. Claim only that synthetic item if authorized. Compare the submitted claim with its evidence and cited passage. Explain verification, correction and rejection. Only record a simulated decision if explicitly in scope. Check My completed reviews after a final decision. If the queue is empty, use a completed example or the historical exercise. Never substitute someone else's item. Sign out.
7. As Admin, trace the same reference in Review oversight and inspect corresponding audit events. Admin can inspect the queue but cannot claim as practitioner. Show User management, Astrologer approvals, Moderation and Knowledge library without changing approvals or publishing. A review decision does not promote a passage. Open Calculation quality and AI quality. Expect stale AI evidence after the composition change. Check freshness and denominators before quoting results. The last connected inventory had 332 approved revisions. Sign out.

When intentionally ending the session, run `.\scripts\academic-demo.ps1 Stop -Prototype` and wait for port closure. A restart requires a fresh login. Saved records persist. Keep hosted inference, mail, push and unattended jobs off. See the [historical six-excerpt acceptance](unified-acceptance.md) and [operator boundaries](academic-release.md) for separate installations and outstanding permissions.

For historical reproduction only, the [earlier launcher instructions](https://github.com/gyr0byte/Kundali-SYP/blob/30d0ba41800f65115c8defb4d9c6c071e76abe00/docs/architecture/academic-demonstration.md) remain available at the original revision.

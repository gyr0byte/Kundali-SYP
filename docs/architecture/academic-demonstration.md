# Unified academic demonstration

19 December 2026 · Supervised Nepal academic use · [Qualification matrix](product-qualification.md)

Use the existing **-Prototype** installation for all three panels. The older -Unified and conversation labs contain smaller inventories. Keep other launchers stopped. Their cookies share a host and their development servers share a build directory.

## Start and sign in

On the provisioning Windows account, open PowerShell at `D:\SYP\Kundali`. If the login page is already running, skip startup.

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
5. Show **My Reviews** and **Account → Account privacy**. Use the export only with a dedicated fictional account. Leave deletion and revocation controls alone. For an application walkthrough use the Astrologer preference at sign-in with a fresh synthetic User and inspect Professional profile. Never enter real credentials.
6. As Astrologer, inspect Review workspace, My completed reviews, Professional profile and Knowledge authoring. A queue can be empty. Review consent is separate from storage. The qualification exercise used a fictional reviewer and a single cited claim. It confers no professional endorsement.
7. As Admin, inspect User management, Astrologer approvals, Review oversight, Moderation and Audit logs. In Knowledge library inspect the enabled sources. Submission, acceptance and release are separate decisions. Leave approvals and publication untouched. Open Calculation quality and AI quality. Check freshness and denominators before quoting results. The offline benchmarks have different evidence from the 332 live approved revisions.

When intentionally ending the session, run `.\scripts\academic-demo.ps1 Stop -Prototype` and wait for port closure. A restart requires a fresh login. Saved records persist. Keep hosted inference, mail, push and unattended jobs off. See the [historical six-excerpt acceptance](unified-acceptance.md) and [operator boundaries](academic-release.md) for separate installations and outstanding permissions.

For historical reproduction only, the [earlier launcher instructions](https://github.com/gyr0byte/Kundali-SYP/blob/30d0ba41800f65115c8defb4d9c6c071e76abe00/docs/architecture/academic-demonstration.md) remain available at the original revision.

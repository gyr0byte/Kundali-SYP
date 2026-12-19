# Transit notification qualification

19 December 2026 · [Plan feature 6](../Kundali_Project_Plan.md#5-feature-specification) · [Academic walkthrough](academic-demonstration.md)

**Passed for supervised, bounded in-app delivery on the existing Prototype.** Started from verified origin/main `c3c4efd`. A scheduled run recovered a pending calculation window and delivered exactly one notification to each of two eligible synthetic subscriptions. The two owners received different inbox records for the same astronomical event. A third account received none.

## Present the result

1. Sign in at [local login](http://127.0.0.1:3201/login) as the synthetic User using the [password instructions](academic-demonstration.md). Choose **Notifications → All**. Look for the Moon entering Aries from Pisces. The row may already be read. Check the sign transition, direct motion, source, calculation conventions and chart-relative houses.
2. Mark unread, filter to unread, reload and mark read. Switch to नेपाली. The displayed time follows the browser timezone independently of the language. The notification describes an observed calculation without forecasting effects.
3. In **Transits**, inspect notification preferences. A new subscription requires consent. Its effective time excludes earlier events. Disabling in-app delivery clears that subscription's in-app rows when email is off. Leave the retained personal Moon subscription enabled for future demonstrations.

For an explicitly authorized run while the Prototype is ready, use a second PowerShell terminal at the repository root.

```powershell
.\scripts\academic-demo.ps1 Transit -Prototype
```

The command starts the existing APScheduler interval job immediately, schedules a second pass 30 seconds later and exits. Wait for both passes to finish before stopping the app. A repeat run usually adds nothing. It evaluates eligible subscriptions across this isolated installation. It does not replay a requested date or guarantee that a new event occurred. Ordinary startup leaves the scheduler off. There is no unattended service.

## Event and clock evidence

The deterministic engine found a direct Moon ingress at **2026-12-19 10:28:14.381 UTC** (16:13:14.381 in Kathmandu). Swiss Ephemeris with Lahiri and mean nodes returned 359.999841585° one second before and 0.000158553° one second after. The sidereal sign indices changed from 11 to 0. Both inbox responses matched the canonical event ID `ingress-v1:moon:lahiri:mean:0:direct:1797676094381`. This brackets the crossing in the existing engine. Independent astronomical certification remains outside scope.

The controlled fixture signed in through FastAPI with two existing fictional accounts, using the actual Prototype database and runtime role. An in-process dependency override supplied subscription time ten minutes before the crossing. The User chose the existing Synthetic Ashwini snapshot. The second owner used a general subscription. No client-facing clock override was added. A separate real-time browser subscription exercised consent and withdrawal. It was created after the event and did not receive the earlier notification.

An initial stopped pass saved the window ending two seconds after the event and returned before scanning subscriptions. A new scheduler process using system UTC resumed that window. Its second pass overlapped the event by the existing five-minute replay rule. No event was inserted manually, the OS clock was unchanged and the durable checkpoint never advanced into the future.

## Connected verification

| Check | Evidence |
| --- | --- |
| Duplicate prevention | Both duplicate subscription requests returned 409. Overlapping passes returned one row per subscription. A second pair after full service restart retained the same personal notification and read timestamp. |
| Scope and privacy | Personal row showed house 5 from Lagna and house 1 from the natal Moon. Both house fields were empty on the general row. Two other accounts received 404 attempting to change the User's read state or subscription. |
| Read state | The API preserved the first read timestamp across repeated marks. Chromium toggled, filtered and reloaded the inbox in separate sessions. Read and unread changes persisted. |
| Preferences | Adding Saturn retained the general Moon row. Disabling cleared that test inbox. Re-enabling did not restore it. Withdrawal removed only the test subscription, subsequent updates returned 404 and the personal row was unchanged. The second owner remained unsubscribed after restart. |
| Browser | English desktop at 1440 px showed 10:28 UTC. Nepali mobile at 390 px showed १६:१३ in Kathmandu. Both rendered localized ingress and scope, keyboard controls and no page overflow. The subscription form rejected missing consent. Cancel preserved the fresh subscription and confirmation removed it. |
| Boundaries | Wrong-profile and stopped-Prototype checks refused execution. All 332 approved citations, unique approval IDs and UTF-8 content digests matched the protected inventory after the restart. They remained reviewed and retrieval-eligible. |

## Implementation and regression evidence

The [launcher](../../scripts/academic-demo.ps1) restricts Transit to the active full-corpus profile. Its [operator entry point](../../scripts/academic_transit.py) uses the provisioned marker, supervisor lock, API health, fixed loopback port 56607, TLS and the existing database identity and schema check. The restricted runtime account uses normal application transactions. No manual SQL, grants, migrations or reset were needed.

The [scheduler](../../backend/app/jobs/scheduler.py) shares the regular worker's interval configuration, advisory lock, checkpoint, event search and notification writer. Each pass handles at most four batches of 32 with a 48-hour catch-up limit for new windows. Pending work resumes on subsequent passes. Lock contention or an incomplete pair fails the command. The bounded path skips conversation, moderation and quality retention jobs. Mail, push, hosted inference and other service activation remain off. No calculation, Assistant, practitioner, Milan or Panchang contract changed.

Focused backend regression ran 98 passing tests and skipped one separate disposable TLS email fixture. All five import contracts passed. The [real-crossing regression](../../backend/tests/unit/test_academic_transit.py) covers replay and bounded worker safeguards. Two frontend transit API tests, the [connected Chromium test](../../frontend/e2e/transit-prototype-connected.test.mjs), Ruff, focused mypy, ESLint and TypeScript passed. A broader mypy invocation also reported existing untyped helpers in the older alerts and transit integration suites. Connected evidence covers ingress delivery. Station delivery, continuous scheduling, external delivery, physical mobile devices and screen-reader review were not qualified live.

The browser test targets this specific synthetic event and subscription. From the frontend directory, set `KUNDALI_PROTOTYPE_TRANSIT_SUBSCRIPTION` to the retained personal subscription ID and supply the synthetic User password through private stdin to `node e2e/transit-prototype-connected.test.mjs`. It toggles the selected row twice. The protected local verification files and logs stay under `D:\DevCache\Kundali\transit-q`. No credentials or owner identifiers are required in Git.

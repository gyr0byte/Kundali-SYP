# Academic release candidate

See the [21 December supervised release decision](academic-release.md) for the current scope. The assessment below records the earlier candidate review.

20 December 2026 · [Owner checklist](academic-owner-checklist.md) · [Walkthrough](academic-demonstration.md) · [13-feature matrix](product-qualification.md)

**Ready for a supervised synthetic demonstration in Nepal on the existing local Prototype, subject to authorized startup.** Hold public deployment, real records, new knowledge publication and professional or official claims. No release-blocking defect surfaced in the offline review. No runtime change was needed.

## Basis for the decision

- Local main, origin/main and GitHub agreed at `1e0490aa424b749fe90490d939f98cb30fdd96c6`. The SSH signature verified against the configured signing key. This candidate changes documentation only.
- The [connected exercise](product-qualification.md#connected-evidence) covered all three roles, persistence across restart and an identity and content check of 332 eligible revisions. The [later transit run](transit-notification-qualification.md) demonstrated bounded in-app delivery. These are prior observations. This checkpoint did not start services, inspect a database, refresh dashboards or repeat browser acceptance. Current installation health and inventory remain unconfirmed.
- Keep deterministic serving. The [offline mock](grounded-composition.md) was opt-in. The [closed hosted study](grounded-composition-results.md) reproduced the existing text eight times. Neither expands [interpretation coverage](assistant-v21k3.md). Treat the AI dashboard as stale after the code change. Check calculation report freshness separately.

## Operator review

The provisioning marker, project Python, PostgreSQL executable and Next.js entry point were present, and Node resolved on PATH. No backend `.env` or frontend `.env*` file was found. These file checks do not establish service readiness.

| Area | Finding and stop condition |
|---|---|
| Configuration and startup | [PowerShell](../../scripts/academic-demo.ps1) selects the dedicated [launcher](../../scripts/academic_demo.py) profile. Use only `-Prototype`, without mock switches. It checks ownership, ports, service dotenv files, database readiness, API health and login compilation. Stop on any mismatch or failed check. Never switch clusters or terminate an unidentified listener. |
| Exposure and roles | Development HTTP on loopback only, exact frontend origin, proxy headers disabled, separate runtime and editorial credentials, fresh session signing secret on restart. Mail, scheduler and hosted demo stay off. [Application gates](../../backend/app/main.py) restrict Milan and Panchang to flagged development or test builds. Stop on cross-account visibility, unexpected staff access or an external connection. |
| Custody | Use the provisioning Windows account and synthetic fixtures only. Protect DPAPI material, encryption keys, logs and downloads on D:. Clear the clipboard. Keep saved-chat and review consent separate. No export to third parties. Follow [outstanding operator actions](academic-release.md#operator-actions-still-outstanding) for protected material and the separate old cluster. No cleanup or retention extension is implied. |
| Wider deployment | Blocked pending the [release prerequisites](academic-release.md#phase-82-prerequisites-only) and [operational checks](operational-release.md). Require separate authorization before database access or infrastructure changes. Verify licensing, HTTPS, proxy and CSRF controls, cookie settings, database TLS and least privilege, key recovery, retention and purge, off-host restore with restriction replay, monitoring and rollback on the intended target. None was qualified here. |

## Focused offline verification

From the repository root in a clean PowerShell shell with TEMP and TMP on D:, using the existing environment, 16 mocked launcher checks and 16 Assistant checks passed. The selected cases cover partial responses, bypass and invalid composition fallback with mocked persistence. Ruff passed on the launcher, composition module and their test files. Root mypy passed on the two launcher files.

```powershell
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
backend\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider scripts/test_academic_demo.py
Push-Location backend
try {
    .\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider --noconftest tests/unit/test_composition.py -k 'bypass or partial or rejection'
} finally { Pop-Location }
```

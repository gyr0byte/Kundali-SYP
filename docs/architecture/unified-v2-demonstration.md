# Unified V2 demonstration

Use only on the supervised Windows workstation with disposable synthetic data. The existing Prototype has a different identity, data and approvals. Do not start it for this rehearsal. No customer, practitioner or merchant access is authorized. No real names, addresses, photographs, questions or birth details.

## Prerequisites

Use the D-drive checkout, the existing backend virtual environment with development dependencies, installed frontend dependencies and PostgreSQL 18.4 under D:\PostgreSQL. The local vector 0.8.7 extension overlay under D:\DevCache\Kundali\pg-qualification-0017\overlay and btree_gist must be available. No previous cluster or secret file is needed. The two existing local quality report directories are optional evidence inputs. Never populate them from accounts.

Use a private Windows account with a private D:\DevCache\Kundali\v2k directory. Use a new browser profile without extensions or password synchronization. Keep the browser profile and downloads on D. The development frontend and HTTP loopback connections are unsuitable for shared systems or forwarding. Both fixed ports must be available. Do not bypass production HTTPS checks.

## Start and sign in

After a lockfile change such as [V2-K.1](v2-k1-security.md), confirm the supervisor is stopped and run `npm ci` in `frontend` with the D-drive environment loaded. If the previous `D:\DevCache\Kundali\v2k\web` cache exists, rename that directory to an unused sibling name before starting. The launcher stages a new dependency tree and checks the lockfile digest. Never edit the digest to reuse stale modules. Leave session and database directories alone.

From PowerShell on the authorized machine run the following commands.

~~~powershell
Set-Location D:\SYP\Kundali
. .\scripts\env.ps1
.\scripts\unified-v2.ps1 Start -Synthetic
.\scripts\unified-v2.ps1 Status
$login = .\scripts\unified-v2.ps1 Credential -Account admin
$login.UserName
~~~

Open [local sign-in](http://127.0.0.1:3271/login) only after Ready. Credential returns a Windows current-user protected PSCredential. Use its UserName and Password in a trusted local sign-in tool. For manual entry in a private non-recorded console, reveal only the selected password with the following command. Do not use transcripts, chat, clipboard history or screenshots.

~~~powershell
$login.GetNetworkCredential().Password
$login = $null
~~~

Repeat Credential with -Account astrologer or -Account user in separate private browser profiles. Tabs of one profile share a session. Always check the displayed role. A fresh run generates new passwords and data. Keep only one supervisor active. Do not start multiple copies concurrently.

1. As Admin, open Astrologers and approve the pending synthetic application. This changes only a test account. Open Campaigns & support, create a bilingual Plus offer with current dates, 15 percent off and capacity, save the draft and activate it.
2. Sign in as the newly approved Astrologer. Under Consultations save the synthetic introduction without a photo, enable a service and request publication. Admin separately approves the listing in Marketplace. Refresh Consultations and add a future time.
3. From the original User open Help & referrals and copy the invitation link. Open it in another private profile and register a unique synthetic address ending in @example.com. Use a new disposable password. Sign in and verify attribution.
4. Save two fictitious, timed profiles with different dates, calculate each chart and inspect Free D1, D9, D10, Milan and daily Panchang. Under Offers use the active code in Membership. Review the price and confirm only the completed mock scenario. Check the receipt, history and Plus status.
5. Return to the saved charts. Inspect the remaining divisions, Yogas, Manglik, Assistant, transit calendar and PDF controls. The Assistant uses deterministic facts. Unavailable interpretation is expected without approved passages. Reports saved by the operator remain on disk.
6. In Astrologers choose a time. Share a current chart only for this synthetic test. Check the request as the assigned Astrologer and confirm. Check the User notification and withdraw chart access. Recheck that the practitioner can no longer retrieve placements. Compare Appointment insights and Business analytics.
7. Send a support ticket and have Admin respond and resolve it. Read the reply, check help search, reconcile the order and compare the campaign totals. Export or erase only disposable accounts. Sign out before changing profiles.

## Install, update and remove

On a supporting Chromium browser use Install Kundali in the address bar or application menu if offered. On supported Apple devices use the browser share menu and Add to Home Screen where available. A phone's loopback address resolves to the phone, so the local launcher does not provide remote access. Do not expose this server to test installation. On other browsers use the regular website. The [Next.js guide](https://nextjs.org/docs/app/guides/progressive-web-apps) and [MDN installation guide](https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Guides/Making_PWAs_installable) describe platform differences.

A disconnected full navigation displays public guidance. Reconnect and check existing orders and appointments before retrying manually. Finish work and close all Kundali windows to activate a waiting update. Never assume a saved PDF, OS preview or clipboard item disappears at logout. Remove the installation and clear site data in the disposable browser profile after use.

## Shutdown

~~~powershell
.\scripts\unified-v2.ps1 Stop
.\scripts\unified-v2.ps1 Status
~~~

For the isolated recovery exercise use Stop -VerifyRestore **instead of** Stop. It quiesces both app processes, encrypts a logical archive in memory and restores to a new sibling database in the same disposable cluster. It cannot restore an existing database. The supervisor retains child handles, checks PostgreSQL identity and refuses unrecognized targets. Never terminate by port. If readiness fails, inspect the current session's service.log and errors.log locally. Stop and check status before retrying. Failed identity checks require local process inspection. Startup is bounded to 900 polling intervals and shutdown waits up to four minutes. Stopped clusters, protected credential files and test outputs remain under the private V2-K directory for operator-managed disposal. They cannot be reused as a live installation.

## Automated rehearsal

Use a fresh Start -Synthetic in a private interactive PowerShell session with local Chromium, Playwright and both existing local quality reports available. Run from the repository root after Ready and **before** any manual steps. This creates its own referral, test grant, orders, bookings and erasure. It uses the browser clipboard for a synthetic referral code. Keep clipboard history and synchronization off. The run is stateful. Stop and start a fresh cluster before repeating it.

~~~powershell
$root = 'D:\DevCache\Kundali\v2k'
$env:KUNDALI_UNIFIED_OUTPUT = $root
$env:TEMP = $env:TMP = $env:XDG_CACHE_HOME = $root
$accounts = @{}
foreach ($role in 'user','admin','astrologer') {
    $accounts[$role] = (.\scripts\unified-v2.ps1 Credential -Account $role).GetNetworkCredential().Password
}
Push-Location frontend
try {
    foreach ($suite in 'connected','reports','operations') {
        $accounts | ConvertTo-Json -Compress | node "e2e/unified-$suite.test.mjs"
        if ($LASTEXITCODE) { throw "Check $suite before proceeding" }
    }
    node e2e/pwa-unified.test.mjs
    if ($LASTEXITCODE) { throw 'Check the browser and worker results' }
} finally {
    $accounts.Clear()
    $env:KUNDALI_UNIFIED_OUTPUT = $null
    Pop-Location
    .\scripts\unified-v2.ps1 Stop -VerifyRestore
    .\scripts\unified-v2.ps1 Status
}
~~~

Passwords travel through the child process input pipe. Never run the JSON conversion alone or redirect its output to a file. The end-to-end suites are intentionally excluded from ordinary frontend unit discovery.

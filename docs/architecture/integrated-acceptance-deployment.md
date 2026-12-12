# Deployment readiness and local demonstration

**Historical 0017 rehearsal.** For the current 0020 release use the [operational qualification and release checklist](operational-release.md). The commands below describe the frozen candidate only.

The feature-freeze baseline is application commit `c8d8ede5dd967b9028a7dc7b734a52a0957a70a2` on 2026-12-10. The approved target is supervised local academic use with synthetic accounts and material permitted for that use. The local PostgreSQL 18.4 rehearsal through `0017_knowledge_contributions` and the UTC replay correction supply retained evidence. A current hosted target has yet to be qualified. [Acceptance evidence](integrated-acceptance.md) · [Requirements traceability](integrated-acceptance-traceability.md)

## Controlled local startup

**Prerequisites.** Use an independently verified, already-running, separately authorized disposable PostgreSQL instance on loopback. The instance needs TLS with a D: CA and a certificate valid for the chosen loopback host, SCRAM channel binding, pgvector, the complete schema through `0017_knowledge_contributions`, the cumulative grants and the account erasure trigger. Have a restricted application credential, a distinct restricted corpus-editorial credential for Knowledge source administration, and a pre-provisioned synthetic Admin. Use the stable local Fernet key for any preserved encrypted fixtures, a local JWT secret, and synthetic User and approved Astrologer accounts or create the latter through registration, application and Admin approval. The application database identity handles contribution decisions under column-scoped grants. Sample saved conversations, review packets, alerts or approved corpus records require synthetic fixtures or content approved for this demo. Stop before the commands if the authorized disposable target or required identities are unavailable. [Database setup and grant contracts](DATABASE_SETUP.md) · [0017 grant](../../scripts/grant-knowledge-contributions.sql)

Use a fresh PowerShell **backend** shell. The prompts request credentials for the verified local database only. Avoid the hosted-development secret loader. Supply direct SQLAlchemy PostgreSQL URIs with explicit ports and without query options. Choose `localhost` or `127.0.0.1` according to the verified certificate.

```powershell
Set-Location D:\SYP\Kundali
. .\scripts\env.ps1
Get-ChildItem Env:PG* | ForEach-Object { Remove-Item -LiteralPath ('Env:' + $_.Name) }
$demoDbHost = Read-Host 'Verified loopback PostgreSQL hostname'
$demoDbPort = Read-Host 'Verified PostgreSQL port'
$demoDbName = Read-Host 'Verified disposable database name'
if ($demoDbHost -notin @('localhost', '127.0.0.1') -or
    $demoDbPort -notmatch '^[0-9]+$' -or [int]$demoDbPort -notin (1..65535) -or
    $demoDbName -notmatch '^[A-Za-z0-9_]+$') { throw 'Invalid disposable target' }

function Read-DemoSecret([string]$Prompt) {
    [System.Net.NetworkCredential]::new('', (Read-Host $Prompt -AsSecureString)).Password
}
$env:DATABASE_URL = Read-DemoSecret 'Restricted local application DSN'
$env:KUNDALI_EDITORIAL_DATABASE_URL = Read-DemoSecret 'Restricted local corpus editorial DSN'
foreach ($demoDsn in @($env:DATABASE_URL, $env:KUNDALI_EDITORIAL_DATABASE_URL)) {
    $demoUri = [Uri]$demoDsn
    if ($demoUri.Scheme -notin @('postgresql', 'postgresql+psycopg') -or
        $demoUri.Host -ne $demoDbHost -or $demoUri.Port -ne [int]$demoDbPort -or
        $demoUri.AbsolutePath -cne "/$demoDbName" -or $demoUri.Query -or $demoUri.Fragment) {
        throw 'DSN differs from verified disposable target'
    }
}
Remove-Variable demoDsn,demoUri
$env:KUNDALI_DB_CA_FILE = Read-Host 'Absolute path to the approved local CA PEM on D:'
if ($env:KUNDALI_DB_CA_FILE -notmatch '^D:[\\/]' -or
    -not (Test-Path -LiteralPath $env:KUNDALI_DB_CA_FILE -PathType Leaf)) { throw 'Invalid CA path' }

$env:JWT_SECRET = Read-DemoSecret 'Local JWT secret'
$env:ENCRYPTION_KEY = Read-DemoSecret 'Stable local Fernet key'
$env:ENVIRONMENT = 'dev'
$env:CORS_ALLOWED_ORIGINS = '["http://127.0.0.1:3000"]'
$env:KUNDALI_FRONTEND_ORIGIN = 'http://127.0.0.1:3000'
$env:MILAN_ACADEMIC_DEMO_ENABLED = 'true'
$env:PANCHANG_ACADEMIC_DEMO_ENABLED = 'true'
$env:MAIL_PROVIDER = 'disabled'
$env:TRANSIT_EMAIL_ENABLED = 'false'
$env:TRANSIT_SCHEDULER_ENABLED = 'false'
$env:CALCULATION_QUALITY_REPORT_DIR = 'D:\DevCache\Kundali\readiness-c8d8ede\calculation'
$env:AI_QUALITY_REPORT_DIR = 'D:\DevCache\Kundali\readiness-c8d8ede\ai'
& .\backend\.venv\Scripts\python.exe -B .\scripts\check_db.py
if ($LASTEXITCODE -ne 0) { throw 'The authorized disposable database is not ready' }
Set-Location .\backend
& .\.venv\Scripts\python.exe -B -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --no-proxy-headers
```

Use a separate **frontend** shell. Next.js development mode permits the local HTTP authentication BFF. The production BFF requires HTTPS on both configured origins. Use the exact `127.0.0.1` origin in the browser and keep both servers off reverse proxies and tunnels. Milan and Panchang require a loopback peer, Host and Origin, and reject forwarding headers.

```powershell
Set-Location D:\SYP\Kundali
. .\scripts\env.ps1
$env:KUNDALI_API_BASE_URL = 'http://127.0.0.1:8000/api/v1'
$env:NEXT_PUBLIC_API_BASE_URL = $env:KUNDALI_API_BASE_URL
$env:KUNDALI_FRONTEND_ORIGIN = 'http://127.0.0.1:3000'
Set-Location .\frontend
npm.cmd run dev -- --hostname 127.0.0.1 --port 3000
```

Open `http://127.0.0.1:3000` and sign in using separate browser contexts for the synthetic roles. The panel paths are `/user`, `/astrologer` and `/admin`. Stop both processes with Ctrl+C and close the dedicated shells when finished. The feature-freeze assessment verified command contracts and reused the prior connected runs. A database-backed execution of this complete startup sequence remains an operator acceptance step. [Manual acceptance checklist](integrated-acceptance.md#operator-manual-acceptance)

## Remaining release gates

1. **Human evaluation and rights.** Complete blinded multilingual evaluation of relevance, entailment, abstention and harm, especially mixed-language requests. Obtain independent review of the nine explanation passages and record disagreements and approved exposure. Confirm intended display and practitioner contribution rights, attribution and withdrawals. Tier 1 serving and withdrawal have synthetic local qualification. Hosted and real-contribution activation require separate authorization and rights decisions. Milan requires independent practitioner validation and resolution of third-party table provenance before unrestricted operation. Panchang requires national convention confirmation for official-conformity claims and continuous bounds and error certification for any completeness claim. [Human review](../evaluation/assistant-human-review-coordinator.md) · [Controlled promotion](practitioner-promotion.md) · [Milan](ashtakoota-maitreya-methodology.md) · [Panchang](panchang-convention-validation.md)
2. **Authorized staging and migration.** Pin the signed release, lockfiles, frontend build, native Swiss and ephemeris files, and checksummed offline reports. Confirm the actual database identity, starting revision, verified CA and backup receipts before touching staging. Stop incompatible writers, apply intervening migrations through `0017` as the designated owner, and verify effective application, editorial, scheduler and mail restrictions. The read-only probe at this checkpoint expected one `0017` revision, TLS, pgvector, contribution and moderation tables, and the enabled erasure trigger. Probe readiness supplements explicit allow/deny checks, including immutable submitted fields, editorial separation, lifecycle cascades and loss of access. [Database setup](DATABASE_SETUP.md) · [Readiness probe](../../scripts/check_db.py)
3. **Backup and recovery.** Test encrypted backup and key recovery independently. Keep a durable, access-restricted post-backup record for erasures, withdrawals, retention cutoffs and credential revocations. Restore privately, reconcile these events before allowing traffic and verify restored evidence and credentials cannot be released. The local rehearsal showed unreconciled subject rows in a pre-erasure backup. Approve retention, backup deletion and documented treatment of already delivered copies. Prefer compatible rollback or a forward repair. Downgrading `0017` or `0016` drops private workflow data. [Privacy lifecycle](privacy.md)
4. **Workers and outbound delivery.** Verify the effective scheduler identity, advisory lock, checkpoint, retries, catch-up bounds and idempotency. Prove in-app alert dispatch and immediate expiry plus bounded physical cleanup of conversations and moderation evidence. Arrange equivalent cleanup if the transit scheduler is disabled. Approve retention windows and monitor job health, lag and delivery. Keep live mail off until restricted mail grants, sender and delivery are qualified, recovery-link tracking is safe and the separate outbox key is recoverable. Push delivery is deferred. Keep external inference and embeddings disabled for this baseline. [Transit scheduler and grants](DATABASE_SETUP.md) · [Transactional mail](transactional-email.md)
5. **Supervised acceptance and release decision.** Complete the operator checklist on the same authorized candidate with separate synthetic roles. Exercise real sign-in, submission and stale decisions, consent loss, erasure, and restricted grants. Add screen-reader, Safari, physical-device, usability, privacy-safe logging and synthetic load checks. Approve support, abuse response, monitoring and rollback ownership before any hosted rollout. Leave hosted Milan, Panchang and Tier 1 disabled. [Manual acceptance](integrated-acceptance.md#operator-manual-acceptance)

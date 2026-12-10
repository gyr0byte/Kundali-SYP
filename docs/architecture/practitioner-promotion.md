# Controlled review-to-knowledge promotion

The practitioner workspace can open a blank standalone contribution from a completed review. Admin Knowledge inspects the exact accepted revision. Migration `0018_tier1_academic_publication` adds controlled release and withdrawal for synthetic contributions in an explicitly opted-in local qualification database. Hosted and real practitioner publication remain disabled.

## Review handoff

The owner sends `POST /api/v1/astrologer/knowledge-contributions/from-review` with the review ID in the request body, new contribution content and an explicit standalone authorship confirmation. The server rechecks current authoring permission, ownership of the completed review decision, its credential epoch, active consent, intact evidence, chart presence where applicable and exact current display approval for any cited passage. It takes the shared knowledge lifecycle lock, the practitioner account lock and the review lock in that order. Foreign review IDs receive the same response as unknown IDs.

The editor starts blank and stores only the same standalone text and typed applicability used for ordinary drafts. It copies no chart, reading, review note, source passage or identifier into the contribution. The server also rejects direct copying of compared review text at the handoff. This limited comparison and the author's confirmation leave paraphrase, originality and privacy assessment to independent editorial review. The review ID stays in the request and transient workspace state. Review withdrawal, evidence purging, source retirement and submitter erasure prevent later use of that review as a starting point. A previously created independent draft has no retained review material or link to reconcile. If editors discover private or copied material, withdraw the contribution and handle the privacy incident through the existing account and editorial processes.

## Exact revision and separate decisions

1. The contributor submits a standalone passage and the accepting Admin records an immutable decision. The current approved credential epoch, active author, displayed attribution, digest, language and typed applicability must match. The Tier 1 path also requires the accepting Admin to remain active.
2. The contributor explicitly grants reproduction, redistribution and adaptation of the exact revision with its displayed attribution for this synthetic academic demo in Nepal. The ordinary contribution declaration continues to cover only restricted review. Acceptance alone confers no publication permission.
3. A different active Admin explicitly verifies the rights, scope and applicability and separately attests to explanation use. The service binds this independent authorization to the exact grant and revision. Only the authorizing Admin can publish it in a separate action. Requests carry an exact revision and digest. Actors supply no external approval records, source IDs or arbitrary publication metadata.
4. Publication projects only the safe standalone title, passage, typed applicability, approved public attribution and synthetic release provenance into a versioned source and chunk. The canonical revision digest and the exact passage checksum are separate. Exact display approval and the existing explanation-purpose marker are atomic with the release. The generic source manifest and editorial routes reserve the namespace. The approved keyword reader rechecks the live binding, contributor and administrators, exact text and purpose. Vector and generic keyword paths retain their Tier 2/3 boundaries.

Each operation takes the shared or exclusive knowledge lifecycle lock in the normal order. Contributor permission revocation, Admin withdrawal, contribution or attribution withdrawal, credential loss or replacement, and account deactivation or erasure permanently retire the applicable synthetic publication. The migration clears private release payloads, deletes the curated projection and display approval, removes consented moderation copies through the approval FK, and purges copied practitioner evidence and decision text. Saved conversations use current exact approval on reconstruction and withhold an unavailable passage. Reapproval or account reactivation does not reactivate a retired release. Corrected text requires a new contribution and fresh decisions. This demo is scoped to one immutable release lineage per contribution.

## Local activation and compatibility

The reusable academic database can remain on `0017` and its existing launcher remains usable with Tier 1 disabled. Qualify against a separately authorized synthetic loopback database named `kundali_tier1_*`. Use PostgreSQL with the qualified D: CA, verified TLS and channel binding. Stop writers, record the verified database and owner identities and a usable backup before upgrading an existing authorized copy. In a dedicated backend shell with the approved **local owner** DSN and independently verified `KUNDALI_DB_MIGRATION_TARGET`, apply `python -B -m alembic upgrade 0018_tier1_academic_publication` from `backend`. Apply [the Tier 1 grants](../../scripts/grant-tier1-academic.sql) as owner using `psql -X -v ON_ERROR_STOP=1 -v app_role=<restricted_app> -v editorial_role=<restricted_editorial> -f scripts/grant-tier1-academic.sql` from the repository root, with the verified local host, port and database supplied explicitly. Verify the new revision, readiness probe and restricted allow/deny checks before any opt-in. Restore or cleanup requires separate operator authorization. Downgrade refuses to discard publication history.

Run FastAPI in `dev` or `test` on `127.0.0.1` with `--no-proxy-headers`, plus the exact loopback frontend origin in CORS. Set `TIER1_ACADEMIC_DEMO_DATABASE` to the independently confirmed database name and OID as `kundali_tier1_<name>:<oid>`. Both restricted DSNs must identify the same loopback database and port. The request peer, Host and Origin must be loopback. Forwarding headers deny the scope. Use distinct staged synthetic accounts with `tier1-*@example.com` identities and separate accepting and authorizing Admins. The contribution owner and either Admin use the existing Astrologer and Admin Knowledge workspaces. The existing launcher and production app leave the special setting unset.

A restore to a different database identity cannot inherit the original opt-in. An in-place restore can retain a valid database identity and resurrect older records, so keep the setting unset during any restore. Reconcile all intervening revocations, erasures, credentials, evidence retention and backups before considering reactivation. This milestone supplies no independent authorization for real records or a persistent external revocation authority. [Privacy and operational gates](integrated-acceptance-deployment.md#remaining-release-gates)

## Local demonstration and evaluation

On the qualification workstation, run the retained synthetic harness in a PowerShell window. It uses the existing PostgreSQL 18.4 binaries and the 0017 qualification tooling, creates a fresh isolated database under `D:\DevCache\Kundali\tier1-qualification`, applies 0018 and the restricted grants, then starts the loopback services.

```powershell
Set-Location D:\SYP\Kundali
. .\scripts\env.ps1
& .\backend\.venv\Scripts\python.exe -B D:\DevCache\Kundali\tier1-qualification\qualify.py --serve
```

Use the run directory printed by the launcher. In a second PowerShell window under the same Windows user, copy the synthetic password from its DPAPI file, paste it into the local login form, and clear the clipboard after use.

```powershell
$tier1Run = Read-Host 'Paste the run directory printed by the launcher'
$tier1Password = ConvertTo-SecureString ((Get-Content -Raw -LiteralPath (Join-Path $tier1Run 'synthetic-password.dpapi')).Trim())
Set-Clipboard -Value ([Net.NetworkCredential]::new('', $tier1Password).Password)
# After signing in:
Set-Clipboard -Value ''
Remove-Variable tier1Password
```

1. Open the [User Assistant](http://127.0.0.1:3193/user/assistant) as `tier1-user@example.com`. Ask “What is Moon?” or switch to Nepali and ask “चन्द्रमा के हो?” The replay fixture has no eligible Moon passage at first.
2. In the [Astrologer workspace](http://127.0.0.1:3193/astrologer), sign in as `tier1-peer@example.com`. Open the knowledge authoring area, select `Synthetic browser en` or `Synthetic browser ne`, and grant publication permission. These fixtures already have a recorded synthetic acceptance. Sign in as `tier1-editor@example.com` to inspect that decision.
3. In [Admin Knowledge](http://127.0.0.1:3193/admin), sign in as `tier1-releaser@example.com`. Open the corresponding accepted candidate, record independent synthetic authorization and publish. Repeat the Assistant question and open the cited passage. Withdraw the publication in Admin Knowledge or revoke permission from the owner’s workspace. Repeat the question and reload any saved turn to check that the withdrawn evidence is unavailable.
4. Signal shutdown from the second shell. The launcher stops the web, API and PostgreSQL processes and retains the synthetic run directory.

```powershell
New-Item -ItemType File -Path (Join-Path $tier1Run 'stop-demo') | Out-Null
```

From the repository root, run the same Python command without `--serve` to repeat the six-case bilingual evaluation, or use `--browser` to include connected Chromium and WebKit acceptance. The harness writes `evaluation.json` and per-run logs under `D:\DevCache\Kundali\tier1-qualification`.

| Observed metric | Before | Published | Withdrawn |
| --- | ---: | ---: | ---: |
| Answerable requests covered | 0/2 | 2/2 | 0/2 |
| Correct abstentions | 6/6 | 4/4 | 6/6 |
| Valid emitted citations | No citations | 2/2 | No citations |
| Unsupported claims | 0 | 0 | 0 |
| Eligible passages (English + Nepali) | 0 + 0 | 1 + 1 | 0 + 0 |
| Median FastAPI request time with local TLS PostgreSQL | 13.1 ms | 15.3 ms | 13.9 ms |

The evaluation used six requests per phase and deterministic synthetic replay. The timings include local PostgreSQL and exclude browser and hosted provider latency. This sample measures the controlled feedback loop. Independent content, rights and Assistant quality review remain open.

The disposable PostgreSQL run verified migration and readiness, separate role grants, cross-account denial, exact digest and stale revision checks, duplicate rejection, concurrent retrieval and withdrawal ordering, credential suspension, erasure, saved citation invalidation, and dependent moderation and practitioner review evidence purge. Chromium in English and WebKit in Nepali passed real sign-in, permission, authorization, publication, Assistant citation and withdrawal through Next.js, FastAPI and PostgreSQL.

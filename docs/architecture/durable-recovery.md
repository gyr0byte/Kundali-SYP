# Local disaster recovery and privacy reconciliation

This procedure protects one academic snapshot and a bounded interval of later restrictions on one Windows host. It is opt-in. It does not retrofit older archives, change migrations, connect to hosted services or release a database for serving. Leave the existing editorial and demonstration environments alone.

## What survives

The [backup command](../../backend/app/recovery/offline.py) holds SHARE locks on public tables while taking a native custom dump and installing capture under the same transaction. Stop writers and DDL first. The encrypted envelope includes the UTC snapshot time, an authenticated profile-key canary, a schema fingerprint and active approval inventory. Backup also checks the application key against stored profile labels and reopens the encrypted archive. Only a successful trigger installation allows publication of the initial external receipt.

[Capture rules](../../backend/app/recovery/capture.py) cover row changes made through the existing services, including cascades and cleanup. The in-database audit trail and staging rows alone cannot supply post-snapshot history. The [encrypted journal](../../backend/app/recovery/journal.py) stores transaction order, time, a previous-record hash and batches of restriction labels with UUIDs or a digest of source and version. No credential, email, personal text, birth data, conversation or passage is copied into events. Treat identifiers as sensitive. The encrypted full database backup has a higher privacy impact.

| Signal | Conservative result in the [reconciler](../../backend/app/recovery/replay.py) |
| --- | --- |
| Erasure | Delete by immutable account ID under the existing minimisation trigger and foreign keys. No login or password is required. |
| Disable, lockout, password hash change including rehash, role or practitioner eligibility change | Disable the identity, invalidate the old password and release assigned work. Require independent reprovisioning before any reactivation. No automatic privilege restoration. Fail if no active Admin survives. |
| Review consent, evidence purge, redaction, profile revision or deletion | Remove affected evidence and notes, cancel pending work and remove obsolete profiles and charts. Record consent withdrawal only for a captured withdrawal. Replay times are enforcement times. |
| Source withdrawal, revoked or replaced display identity, explanation attestation removal | Exclude the affected release or revoke the old approval, including related copied evidence. A replacement approval is never invented. A purpose change can withhold the entire old approval. Verify surviving UUIDs, exact citation, content, language, applicability, rights, manifest and review binding. Check approver IDs before replay and pin survivors after erasure can null actor references. |
| History, reports, contributions and academic publication | Apply recorded deletions, withdrawals and revocations. Remove expired conversations and reports, obsolete report evidence, old quality totals and replay keys. |
| Sessions, reset links and delivery | Always clear every refresh family, reset token, queued message and alert subscription including dependent notifications. This covers logout and opt-out even without individual token or delivery events. Require fresh sign-in and fresh opt-in. Delivered copies are outside this mechanism. |

New accounts, later edits, grants and ordinary work after the snapshot are lost. Only restrictions are replayed. Unchanged saved answers still pass through current approval checks.

## Commit and failure boundaries

A deferred constraint rejects an unacknowledged protected change, including a direct SQL commit without the writer. The configured psycopg connection serializes commits with a Windows file lock, rereads the database head at READ COMMITTED and checks the independent receipt. It appends a chained Fernet record, flushes and fsyncs it, then answers a transaction-specific database challenge. PostgreSQL advances its anchor and clears the staged batch in the same synchronous commit as the change. The writer then fsyncs a replacement receipt and atomically replaces the old file. The lock also serializes sealing and replay.

A failure before append rolls back the mutation. An incomplete append, lost commit response or crash before receipt replacement can leave an ambiguous tail. The database may already have committed even if the caller sees an error. Stop writers, preserve both copies and keep recovery closed. Never truncate, regenerate a receipt, retry blindly or select an older cutoff to bypass this condition. This design trades availability for privacy. It does not provide distributed atomic commit. A failed installation without an initial receipt also blocks sealing.

## Offline operator procedure

1. Use a dedicated loopback-only PostgreSQL cluster with verified TLS, SCRAM channel binding, matching roles, pgvector and the complete 0020 schema. Use the trusted PostgreSQL tools in `D:\PostgreSQL\bin`. Keep TEMP and TMP on D. Fence ingress, jobs, delivery, DDL and privileged writers. Restrict the cluster owner, operating system account, tools and local filesystem to trusted operators. Use two empty access-controlled directories on D outside the database and repository. Set `KUNDALI_RECOVERY_DIR` for encrypted data and `KUNDALI_RECOVERY_CUSTODY` for protected keys and receipts.
2. Inject `KUNDALI_RECOVERY_OWNER`, `KUNDALI_RECOVERY_PASSWORD`, `KUNDALI_DB_CA_FILE` and the synthetic `ENCRYPTION_KEY` privately into the backup process. Never place secrets in arguments or files in Git. From backend use the project interpreter. Replace bracketed terms with independently verified values.

   ```text
   python -m app.recovery.offline backup --confirm 127.0.0.1:<port>/kundali_recovery_source_<suffix> --writer <runtime_role> --writer <editorial_role>
   ```

3. Include every authorized lifecycle writer with its own --writer option. Restart those clients with both directory variables and their ordinary restricted credentials. Keep owner credentials out of the app. Use the shared postgres_engine connection path. The protected source also accepts the disposable kundali_test_ prefix. Never reuse directories or install a second epoch on that source.
4. At recovery, fence every source writer before sealing. Verify custody continuity and compare the source anchor to the authenticated journal head if the source survives. If freshness cannot be established, stop. Run `python -m app.recovery.offline seal`. Securely record its SHA-256 separately as the trusted latest pin for this incident. Sealing stops further protected commits. It does not stop unrelated database writes.
5. Use a fresh owner process without the original application encryption key. Confirm the exact target and pin from the incident record. Use a new random 32-character lowercase hex suffix. Leave the source and target closed.

   ```text
   python -m app.recovery.offline restore --confirm 127.0.0.1:<port>/kundali_restore_<hex> --pin <trusted_sha256>
   python -m app.recovery.offline replay --confirm 127.0.0.1:<port>/kundali_restore_<hex> --pin <trusted_sha256>
   ```

6. Restore validates the chain, receipt, archive hash, authenticated decryption and key canary before creating a new database from template0. PUBLIC loses access before connections are allowed. Only the owner and trusted superusers may connect. A private marker binds the database name, OID and cutoff. Native restore uses a single transaction. A separate transaction checks schema, isolation, approval identities and replay postconditions. A failed native import requires another fresh target. After an interrupted reconciliation, replay only the matching intact quarantined import. Any discrepancy or missing file keeps serving closed.
7. Verify denied access, removed data, unaffected records and worker suppression under restricted roles. The command never grants application CONNECT. Reopening requires a separate authorized decision, fresh signing credentials, approved role and retention checks, a new backup plan and the [release checklist](operational-release.md). Retire the entire epoch, keys, copies and temporary databases together under the approved destruction schedule.

## Trust limits

Archive, profile and journal keys are wrapped separately with Windows CurrentUser DPAPI. A new process under that provisioning account can recover them. Loss of the Windows profile, DPAPI material or disk can prevent recovery. The directories provide independence from a database rollback only. The same Windows identity can unwrap the secrets. A privileged database or host compromise, simultaneous rollback of the journal and trusted custody before sealing, and machine loss require independent external custody and controls. Never trust a pin obtained only from an untrusted restored bundle. File permissions and operator fencing are prerequisites. The archive fits in memory and each protected commit checks the entire small journal.

## Local evidence

On 12 December 2026 the [connected test](../../backend/tests/integration/test_recovery_postgres.py) used an empty disposable PostgreSQL 18.4 cluster with TLS 1.3, SCRAM, pgvector 0.8.7, migrations through 0020 and eleven grant scripts. It created seven synthetic accounts, two charts, saved history, a decided review, moderation evidence, an alert subscription, queued reset mail and three synthetic approvals. No existing database or published corpus was used.

- The snapshot cutoff was 11:04:24.838947 UTC. The sealed journal head matched the source anchor at 11:04:35.288179 UTC. Later ordinary data is unavailable. Restrictions are covered through the sealed sequence only.
- **4.270 seconds** elapsed from launching the fresh restore process through validation, database creation, native import and committed reconciliation. The connected test took 33.75 seconds including fixture operations, deliberate failures, replay and API checks. Both exclude cluster provisioning, operational decisions, traffic switching and reopening. No production service target follows from this sample.
- The backup process exited before recovery. Missing, damaged and wrong protected archive keys each failed in a fresh process before target creation. A valid DPAPI recovery succeeded without ENCRYPTION_KEY in the restore environment. The recovered application key opened the surviving profile and chart.
- Direct unjournaled changes failed. An injected write error rolled back a disable. Concurrent role and deactivation transactions survived in the chain. Missing journal and wrong pin blocked restore. Replay was repeatable. An injected exception rolled back reconciliation, left the target isolated and allowed a verified retry. A changed approver identity blocked retry until the synthetic fixture was returned to its original state.
- The erased account and its dependent profile and chart were absent. The old bearer and all four affected logins failed. Review evidence, practitioner notes and moderation evidence were removed. The unchanged owner could sign in and export the surviving chart and conversation. Revoked display, withdrawn rights and removed explanation approval prevented the two affected answers. The remaining approval retained its identity and served successfully.
- The [failure cases](../../backend/tests/unit/test_recovery.py) and connection checks passed 57 tests, including incomplete installation, unconfirmed append, truncation, reorder, altered records, stale receipt and unavailable, damaged or incorrect keys. Ruff and mypy passed. Replay branches for every possible retention rule and practitioner state were not individually exercised on PostgreSQL.

To repeat, provision a new synthetic cluster as above with a fresh empty kundali_test_0017 database. This fixture name is historical. The required revision is 0020. Set a random database comment matching KUNDALI_RECOVERY_NONCE. Supply KUNDALI_RUN_RECOVERY_TEST=1, KUNDALI_RECOVERY_PORT, owner credentials, CA and the same-target KUNDALI_RECOVERY_SEED, KUNDALI_RECOVERY_RUNTIME and KUNDALI_RECOVERY_EDITORIAL DSNs privately to pytest. Use the owner, kundali_dev_app and kundali_dev_editorial respectively. Start with the recovery directory variables unset. From backend run the connected test with a unique empty D-drive pytest temporary directory. Stop the disposable cluster afterwards.

**Still open.** Authorize staging infrastructure, verify target-specific grants and migration, proxy and browser behavior, real worker supervision and sender configuration. Obtain rights and human review, operational ownership, retention and destruction decisions, independent off-host key and cutoff custody, an approved recovery point and recovery time objective, and a target-scale rehearsal before considering deployment.

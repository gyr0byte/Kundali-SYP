# Milestone 20.2B.2 — Controlled Resend verification

**Complete within the academic scope. Live recovery email remains deferred.**

## Live probe evidence

| Check | Result |
| --- | --- |
| Resend authentication | Succeeded with the operator's sending key |
| Provider acceptance | Resend accepted one noncredential probe |
| Provider delivery status | The operator observed `Delivered` in Resend |
| Inbox arrival | The operator confirmed the message arrived in Gmail |
| Sender | Kundali display name with the Resend shared testing mailbox |
| Link inspection | The delivered link used a Resend tracking redirect with the original destination and dummy fragment encoded inside it |

The operator's dashboard and inbox observations establish live delivery of the noncredential probe. The tracking gate failed because a credential in that position would be carried in the request to the redirect service. The operator deferred live recovery delivery. No real password-reset credential or security notification was sent externally. The adapter, encrypted outbox, reset-token protections and tracking approval gate remain in place. [Transactional email policy](transactional-email.md#controlled-resend-verification)

## Local rehearsal evidence

Disposable loopback PostgreSQL passed migrations through `0013_transactional_email`, using verified TLS and separate migration, runtime, worker and read-only inspection roles. Chromium and the actual one-shot worker exercised recovery over a mocked Resend transport. Known and unknown addresses returned empty HTTP 202 responses. The browser removed the fragment before submitting the reset. The old password failed, the new one worked, and replay was rejected. The mocked recovery and security notification jobs cleared from the encrypted outbox. The scheduler checkpoint showed no progress.

The rehearsal and probe used the disposable test setup. The operator launchers restrict database connections to the disposable loopback instance. This verification made no connections or changes to the hosted development database. The operator runbook stopped the disposable database and removed the run directory. The database and preview ports were verified free after teardown. Both existing DPAPI files were verified present afterward and stay in operator custody. This record contains status evidence only.

## Future activation

Require a verified sender domain, disabled open and click tracking, an appropriate canonical origin and a fresh controlled delivery test. Verify the full fragment reaches the inbox in a direct link before authorizing any live recovery message. Public deployment remains deferred.

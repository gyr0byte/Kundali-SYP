# V2-F · Subscription plans and feature access

23 December 2026 · Started from `f1258f0` on main · [Roadmap](v2-roadmap.md) · [Academic restrictions](academic-release.md)

## Plan matrix

[Catalogue version 1](../../backend/app/services/entitlements.py) uses provisional monthly NPR amounts. Free is always zero. The server reads `PLUS_DEMO_NPR` and `PROFESSIONAL_DEMO_NPR` at startup, with defaults of 299 and 999. The amounts have no effect on validity, rights or permissions. No one is charged.

| Capability | Free · NPR 0 | Plus · NPR 299 | Professional · NPR 999 |
| --- | --- | --- | --- |
| Natal chart, Dasha, D9, D10 and basic exports | Included | Included | Planned |
| Basic Milan, daily Panchang, standard grounded Assistant and existing transit notifications | Included | Included | Planned |
| Comprehensive Kundali and Milan PDFs | Locked | Included | Planned |
| Monthly calendar, D2, D3, D7 and D12 | Locked | Included | Planned |
| Expanded natal Yogas and supplementary Manglik | Locked | Included | Planned |
| Contextual Assistant | Locked | Included | Planned |
| Account security, privacy export, deletion, existing records and supporting evidence | Preserved | Preserved | Independent of plan |

Professional is unavailable and has no assigned features. Every entry remains subject to the existing release, licensing, knowledge approval, practitioner review, account and input requirements. A grant cannot enable a disabled service.

## Operating modes

- The supervised unified Prototype retains the full academic feature set on its existing 0020 schema. It needs no grants. The server uses the existing request-local loopback scope, separate runtime and editorial identities, configured database name and OID, and live database identity check. The academic exception requires dev or test and the unified database. Membership displays the underlying Free plan with an academic explanation. Mutations are disabled.
- The connected comparison uses `ENVIRONMENT=test`, `SUBSCRIPTION_DEMO=true` and a disposable database named `kundali_test_v2f` at 127.0.0.1. The service checks the bound engine and actual PostgreSQL database and server address. Mutation requires a direct loopback request and synthetic actor and target addresses ending in `@example.com`. Use an isolated cluster containing only fixtures. Backend tests also support in-memory SQLite under test settings.
- Standard deployments resolve Free without reading synthetic grants, even if the demo switch is set. Production has no academic override, billing, self-upgrade or administrative grant path. Existing databases were neither opened nor migrated. The historical 332 approved knowledge revisions were left untouched and were not individually revalidated.

## Schema and transitions

[Migration 0021](../../backend/migrations/versions/0021_subscriptions.py) follows `0020_quality_observations`. The [SQLAlchemy model](../../backend/app/db/models/subscription.py) stores one current subscription per account. The versioned plan and feature definitions live in code. Only Plus v1 is assignable. Free is implicit, so existing users need no backfill.

| Column | Meaning |
| --- | --- |
| account_id | UUID primary key and foreign key to users, cascading on physical deletion |
| revision | Unique UUID replaced on every change to reject stale actions |
| plan, version | Checked pair identifying the catalogue entry |
| activated_at, valid_until | Required timezone-aware instants with positive duration |
| ended_at | Optional immediate cancellation or revocation within the period |

Time is UTC. Access starts at activation and ends before the first instant of expiry. A future start is pending. A recorded end means cancelled. Expired and cancelled accounts immediately resolve Free. No renewal job is needed. The self-service demonstration lasts 30 days. Admin grants last 1–30 days. A second active grant is refused. There is no scheduling, stacking, proration or automatic renewal.

The transaction locks the active user before reading the current grant, including on first use. The request must supply the last seen revision, initially null. Conflicts return 409. Each successful change writes an existing audit_logs entry with actor, target, operation, time, previous state, grant revision, version, duration and original expiry in the same transaction. Account deletion and deactivation remain independent. The test runtime needs SELECT, INSERT and UPDATE on subscriptions in addition to existing user and audit permissions. Downgrade drops the grant table and retains the audit log. No migration or grant is authorized against an existing database.

## API and workspace

In **User → Membership**, inspect the plan and account ID, try Plus, or confirm an immediate return to Free. In **Admin → Subscriptions**, look up the account ID, confirm a grant or revocation and inspect the ten most recent changes. The wider audit log remains available. Both screens use the authenticated account and the server catalogue.

| Boundary under /api/v1 | Decision |
| --- | --- |
| GET and POST /subscription | Own account only, with no caller-supplied target or role |
| GET and POST /admin/subscriptions/{account} | Admin user-management permission plus independent synthetic checks on changes |
| /charts/{id}/divisions/{code} and /charts/{id}/yogas | Existing owned snapshot first, then Plus for extra divisions and formations |
| /panchang/month | Plus before calendar work. Daily queries run independently. |
| /subscription/reports and /charts/{id}/report-readings | Both download actions request permission. The reading route also enforces Plus and its existing Prototype, ownership and publication checks. |
| /chat/context | Separate chat permission, Prototype and session checks, then Plus. Calculations independently check ownership. |

Basic Milan skips the supplementary Yoga calls on Free. The score is unchanged. No subscription logic enters the mathematical engine. The UI refreshes synthetic access on focus and periodically. The server checks fresh requests independently of cached UI state.

**Enforcement limits.** The PDF renderer and parts of contextual answer assembly run in the browser. A modified client can reproduce output from previously delivered facts, especially basic Milan results. The report permission endpoint cannot protect local rendering, saved downloads or existing records. Server-generated private artifacts and a server-side composition boundary would be needed for stronger protection. The dedicated synthetic database does not satisfy the separate Prototype gates for contextual conversations and approved readings. Those gates remain intact. Academic PDF accessibility and independent language, practitioner and rights reviews remain open.

## Verification

A disposable loopback PostgreSQL 18.4 cluster with TLS, SCRAM and pgvector ran the full chain, downgraded from 0021 to 0020, verified table removal and upgraded again. Two concurrent first grants from separate sessions produced one success and one 409. No historical academic release or database was changed.

[API tests](../../backend/tests/integration/test_subscriptions.py) cover account isolation, authentication, roles, rejected mutations, stale revisions, activation and expiration boundaries, cancellation, grants, revocation, audit entries, production denial and academic identity. Context and reading tests isolate the Prototype gate with test doubles. Browser verification uses disposable accounts and no hosted inference.

The focused run passed 80 backend tests, 26 frontend tests and all five import contracts. Mypy checked 254 application files. The [connected Chromium test](../../frontend/e2e/membership-connected.test.mjs) signs in to both workspaces, upgrades, cancels, reads daily Panchang on Free, looks up the account, grants seven days, revokes and checks the audit trail. It exercises the cancellation and revocation controls on mobile. Screenshots are local artifacts under `D:/DevCache/Kundali/v2f/`.

| Screen | English desktop, 1440 px | Nepali mobile, 390 and 320 px |
| --- | --- | --- |
| Membership | `user-free.png`, `user-plus.png` | `user-ne.png`, `user-320.png` |
| Admin | `admin-grant.png`, `admin-revoke.png` | `admin-ne.png`, `admin-320.png` |

## Future billing work

A separate owner decision is required before V2-G. Validate prices and commercial rights, define billing terms, renewals, refunds and failure handling, select a provider, verify signed events, deduplicate transactions and reconcile provider records with durable subscription history. Assess privacy, retention, accessibility and release readiness before any production rollout.

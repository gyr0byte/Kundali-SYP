# Kundali · System Design

**Software Year Project · Architecture reference**

Kundali is a bilingual Vedic astrology workbench for calculating, inspecting and preserving birth charts. Its Grounded Assistant answers supported questions against authorised evidence.

> **Compute First, Interpret Second.** Deterministic astronomy supplies the chart facts. Traditional interpretation draws on those facts and approved sources.

This reference includes hosted development privacy verification through Commit 17.4 and consolidated frontend acceptance through Commit 19.4. The project plan in `docs/Kundali_Project_Plan.md` defines the intended scope. Source code, migrations and recorded verification establish the current state. [Frontend acceptance and proposal reconciliation](docs/architecture/frontend-acceptance-19.4.md)

Milestone 18 evaluates the local Grounded Assistant on the same 284 synthetic multilingual cases as the 18.1 baseline. Held-out intent improved from 79/152 to 122/152, exact disposition from 86/152 to 125/152 and judged retrieval reach from 4/12 to 9/12. The serving path keeps canonical keyword ranking and skips reference-only passages for interpretation. Semantic adequacy of approved prose and independent annotation remain open. [Final comparative evaluation](docs/architecture/milestone-18-final-evaluation.md)

The Grounded Assistant workspace uses `POST /api/v1/chat?format=parts-v1` to serve up to three explicitly requested, independently grounded parts. It displays each cited passage and allows review of each selected supported claim. `POST /api/v1/chat` without the selector keeps its original single-claim response. The compound knowledge path requires an editorial explanation attestation as well as live applicability, publication and exact-text approval. [Serving and release contract](docs/architecture/grounded-chat-api.md#opt-in-compound-response)

The hybrid retrieval qualification adds an offline display-approved comparison pool, vector archive validation and Reciprocal Rank Fusion. The active chat ranker uses canonical keywords. Qualification requires compatible real vectors and independently adjudicated test labels. [Hybrid protocol and results](docs/architecture/knowledge-retrieval-evaluation.md#hybrid-qualification-protocol)

## System at a glance

| Architecture | API and storage | Access and language |
| --- | --- | --- |
| Next.js with an auth BFF, FastAPI with Swiss Ephemeris and local grounded selection, and PostgreSQL with pgvector | **67** mounted backend HTTP operations, including liveness. **19** application tables, with Alembic bookkeeping counted separately. | **3** account roles — user, astrologer and administrator. **2** interface languages — English and Nepali. |

| Capability status | At this baseline |
| --- | --- |
| **Implemented** | Private birth profiles, encrypted natal and Moon-only snapshots, Vimshottari Dasha, ingress subscriptions and the in-app inbox API, bilingual grounded facts and abstentions, astrologer applications, admin controls, astrologer review workflows, governed knowledge publication with persistent exact-text display approvals, and bilingual account privacy with owner export and transactional erasure. |
| **Evaluation-only at this baseline** | Hosted Gemini embedding and generation pilots. Optional semantic retrieval and the Vertex embedding adapter sit outside the serving path. |
| **Planned** | Human editorial and jurisdiction clearance UI and operations for candidate passages, Tier 1 contributor workflows, scheduled retention enforcement, and restore reconciliation. |

## Contents

| Product and application | Data and reasoning | Operations and evolution |
| --- | --- | --- |
| [01 System overview](#01-system-overview) | [06 Database architecture](#06-database-architecture) | [12 Deployment architecture](#12-deployment-architecture) |
| [02 High-level architecture](#02-high-level-architecture) | [07 Authentication, authorisation and security](#07-authentication-authorisation-and-security) | [13 Testing and quality assurance](#13-testing-and-quality-assurance) |
| [03 Technology stack](#03-technology-stack-and-justification) | [08 Astrological calculation engine](#08-astrological-calculation-engine) | [14 Architectural decisions](#14-architectural-decisions-and-trade-offs) |
| [04 Frontend architecture](#04-frontend-architecture) | [09 AI and retrieval-augmented architecture](#09-ai-and-retrieval-augmented-architecture) | [15 Limitations and future architecture](#15-known-limitations-and-future-architecture) |
| [05 Backend architecture](#05-backend-architecture) | [10 End-to-end system workflows](#10-end-to-end-system-workflows) · [11 Non-functional requirements](#11-non-functional-requirements) | [16 Source navigation and glossary](#16-source-code-navigation-and-glossary) |

## 01 System overview

Astrology tools can present the results of an astronomical calculation and a traditional interpretation in the same voice. Kundali gives users a way to inspect the underlying placements, conventions and sources, and to see when birth-time uncertainty prevents a result. Its main audience is Nepali and South Asian users working with English or Nepali interfaces and Gregorian or Bikram Sambat birth dates.

**Compute First, Interpret Second.** The engine computes astronomical positions and applies named Jyotish conventions. The resulting structured facts can support a chart answer or constrain an interpretation. Traditional astrological meanings are offered for reflection and cultural exploration. They have no established scientific basis for predicting personal outcomes.

```mermaid
flowchart LR
    U["User"] -->|"Profiles, charts, Dasha and questions"| K["Kundali"]
    R["Astrologer"] -->|"Application and protected queue access"| K
    A["Administrator"] -->|"Account and credential management, audit"| K
    K -->|"Private application records"| DB["Neon PostgreSQL"]
    D["Developer or evaluator"] -->|"Explicit synthetic pilot"| E["Evaluation runner"]
    E -.->|"Optional hosted experiment"| G["Google embedding or generation API"]
```

| Stakeholder | Current capability |
| --- | --- |
| Visitor and user | Public methodology and labelled sample, registration, private birth profiles, natal and Moon-only results, Dasha timeline, grounded questions. |
| Astrologer | Submit an application and view access status. Approved astrologers can claim eligible reviews, inspect consented evidence, release assignments and submit decisions. |
| Administrator | Filter and page through accounts, astrologer applications and audit entries. Activate or deactivate eligible users and approve or suspend eligible astrologers. |
| Maintainer and supervisor | Inspect calculation provenance, review corpus manifests and evaluations, and reproduce the supported test and migration checks. |

[Product boundaries](PRODUCT.md) · [Feature status](#15-known-limitations-and-future-architecture)

## 02 High-level architecture

Kundali is a monorepo with two web application processes and a relational store. The FastAPI application is a modular monolith. Authentication, profiles, calculations and assistant orchestration share process-local modules and explicit database transactions. Swiss Ephemeris and the bundled calendar and place data run inside that backend. The project keeps independent boundaries for the frontend, deterministic mathematics and editorial evidence, with two application processes to run during development.

```mermaid
flowchart LR
    P["Public pages and private workspaces"] --> S["Session and API client"]
    S --> R["API routers"]
    R --> I["Identity and ownership"]
    R --> C["Profile and chart services"]
    R --> A["Grounded chat service"]
    C --> N["Calculation engine"]
    A -->|"Snapshot facts"| C
    A --> K["Knowledge retrieval and grounding"]
    I --> DB[("PostgreSQL")]
    C --> DB
    K --> DB
```

### C4-inspired container view

```mermaid
flowchart LR
    subgraph B["Browser trust boundary"]
        UI["React workspaces"]
    end
    subgraph W["Next.js application"]
        WEB["App Router and auth BFF"]
    end
    subgraph F["FastAPI application"]
        API["JSON API and access checks"]
        LOCAL["Local calculation and selection"]
        API --> LOCAL
    end
    subgraph DATA["Managed database boundary"]
        PG[("PostgreSQL with pgvector")]
    end
    UI <-->|"Same-origin auth requests and cookie"| WEB
    WEB -->|"Auth JSON over HTTP locally or HTTPS in production"| API
    UI -->|"Bearer JSON requests with configured CORS"| API
    API -->|"SQLAlchemy and Psycopg over verified TLS"| PG
```

The Next.js backend-for-frontend (BFF) handles browser session operations. The browser sends authorised application requests directly to FastAPI. An action shown in a workspace is a navigation affordance, with FastAPI responsible for permission and ownership decisions. The assistant’s active path uses local selection. Hosted evaluation adapters run separately under explicit authorisation. [Monorepo decision](docs/adr/0007-monorepo-layout.md) · [Hosted and local paths](#09-ai-and-retrieval-augmented-architecture)

## 03 Technology stack and justification

Versions below are the resolutions in the baseline lock files, except where explicitly marked as an observed server or a manifest range.

| Technology | Layer and purpose | Why it fits and what it costs |
| --- | --- | --- |
| Next.js 16.4.6, React and React DOM 19.3.0 | App Router, client workspaces and auth BFF | One framework serves public pages and provides server-only cookie handling. An SPA with a separate auth proxy would add another boundary to maintain. |
| TypeScript 5.9.3, Tailwind CSS 4.3.3, next-intl 4.14.9 | Types, styling and locale support | Typed API data and shared design tokens support consistent views. Workspace strings also use explicit dictionaries and local state, so locale parity still needs tests. |
| Python and FastAPI 0.143.0, Pydantic 2.14.0, Uvicorn 0.54.0 | Runtime, request and response contracts, ASGI | Typed models and dependency injection suit a small JSON API. Python lets the app use the ephemeris binding directly. The manifest declares Python `>=3.11,<3.13`. Use 3.12 for this baseline because the source uses 3.12 generic syntax. |
| SQLAlchemy 2.1.4, Psycopg 3.3.6, Alembic 1.20.0 | Persistence and schema evolution | Explicit transactions support ownership, rotation and revision checks. SQLite is useful for offline fixtures. PostgreSQL tests cover behaviour that SQLite cannot establish. |
| Neon PostgreSQL 16.16 (observed in development), pgvector extension, Python pgvector 0.5.1 | Managed relational store and optional vector ranking | PostgreSQL handles both application records and vector storage. This avoids maintaining a second datastore at the current scale. Managed operation requires connectivity and explicit role and TLS configuration. |
| swisseph-ffi 1.0.0, tzdata 2026.5 | Astronomy and civil time | Native Swiss Ephemeris and pinned IANA data make calculation conventions testable. Global sidereal state requires locking, and coverage depends on ephemeris mode and data. |
| Argon2-cffi 25.1.0, PyJWT 2.15.1, cryptography 50.0.2 | Password hashing, signed access tokens, Fernet encryption | Reviewed primitives give separate controls for passwords, sessions and stored birth data. Stable key custody and recovery are operational requirements. |
| HTTPX 0.28.1, typed provider contracts | HTTP integration and optional hosted evaluation | HTTP adapters can be exercised with mocked transport. The serving path uses no model download or hosted inference. The optional local ML extra has no role in serving. |
| APScheduler 3.11.3 | Isolated transit worker | Explicit opt-in, coalesced intervals, graceful shutdown, and a PostgreSQL advisory lock across workers. |
| pytest 9.1.1, Playwright 1.65.1, ESLint 9.39.5, Ruff 0.16.10, mypy 2.4.0, import-linter 2.15 | Test and static tooling | Different checks cover mathematical regressions, real database behaviour, browser interaction, code quality and import restrictions. |
| uv, npm and PowerShell | Development workflows | Lock files, native Windows processes and D: cache redirection support repeatable development. Managed PostgreSQL avoids a container runtime requirement. |

[Backend manifest](backend/pyproject.toml) · [Python lock](backend/uv.lock) · [Frontend manifest](frontend/package.json) · [npm lock](frontend/package-lock.json) · [Swiss Ephemeris ADR](docs/adr/0002-swisseph-ffi-instead-of-pyswisseph.md)

[Back to contents](#contents)

## 04 Frontend architecture

```mermaid
flowchart TB
    ROOT["Root layout and AuthSessionProvider"]
    ROOT --> LAND["Public landing page"]
    ROOT --> AUTH["Login and registration"]
    ROOT --> USER["Shared user layout"]
    ROOT --> ASTRO["Astrologer workspace"]
    ROOT --> ADMIN["Admin console"]
    USER --> W["UserChartWorkspace"]
    W --> CH["Profile management and chart views"]
    CH --> VIS["Chart SVG, planetary table and Dasha timeline"]
    W --> CHAT["GroundedChat"]
    AUTH -.->|"Safe post-login destination"| USER
    CH -.->|"Calculated snapshot via Location header"| CHAT
```

| Route | Responsibility |
| --- | --- |
| `/`, `/login`, `/register` | Public Vedic Observatory landing page, including the labelled sample, sign-in and account creation. Login permits specific internal destinations. |
| `/user` | Shared workbench, birth-profile management and preferences. The natal view presents synchronised North and South Indian chart options and a planetary table as appropriate. Unknown-time results have a dedicated Moon-only view. |
| `/user/assistant` | Authenticated conversation area, optional selection of the current workspace snapshot, restrained suggestions, backend-provided answers, and consent-gated astrologer review submission on eligible turns. |
| `/user/reviews` | User review status list, decision inspection, pending cancellation, and post-decision consent withdrawal with evidence erasure notices. |
| `/user/transits` | Sidereal positions, bounded ingress searches, Whole Sign overlays for the workspace’s saved chart, and independent in-app and transit email preferences for ingresses and stations. |
| `/user/notifications` | Paginated in-app events with read and unread state, local timestamps, established natal house context when available, and a link to delivery preferences. |
| `/user/history` | Owner-scoped saved calculations with birth-profile filtering, reopening and comparison within the same birth profile. |
| `/astrologer`, `/admin` | Role-appropriate workspaces with server-authorised records and actions. The practitioner queue, evidence and decisions are in `/astrologer`. The administrator can inspect that queue read-only and use `/admin` for users, applications, audits, review oversight and assignment release, and knowledge library controls. |
| `/privacy` | Bilingual account data and retention information, owner JSON export and password-confirmed account erasure for users, astrologers and administrators. |
| `/account-deleted` | Public confirmation gated by a short-lived receipt from a committed erasure. |
| `/api/auth/{register,login,refresh,logout,logout-all}` | Next.js POST route handlers for browser authentication. Application resource calls use the FastAPI API client. |
| `/api/auth/account` | Same-origin DELETE route forwards the bearer and explicit password confirmation to FastAPI. A confirmed `204` clears the refresh cookie. |

The session provider keeps the access token in memory. It bootstraps from the BFF, coordinates refresh attempts and handles a single retry on an expired bearer token. The shared user layout preserves the current chart across navigation into the assistant. Profile revision and chart-setting checks prevent stale results from replacing the active view. Dasha uses the persisted chart’s conventions, with date input evaluated at midnight UTC.

Celestial Heritage governs the ivory and burgundy landing and account surfaces, the astronomical user workspace, and the practitioner and administrator consoles. English and Nepali strings cover the workspaces, and the frontend serves a bundled Devanagari font subset. Transcript and drafts are in component memory, with no conversation in browser storage. The assistant sends the current question and optional snapshot ID. Leaving the page or changing accounts clears the conversation, and context changes cancel pending submissions. [Design specification](frontend/DESIGN.md) · [Revamp acceptance](docs/architecture/celestial-heritage-acceptance.md) · [English messages](frontend/src/i18n/en.json) · [Nepali messages](frontend/src/i18n/ne.json)

Transit and inbox views use the existing in-memory session and validate response contracts. The chart overlay displays historical revisions, distinguishes established and conditional references, and retains all returned Moon-sign possibilities. Personalised subscription controls require a current saved chart with an established reference. Search and mutation requests stay in component memory. FastAPI exposes `Retry-After` to the browser so the workspace can delay a manual retry without polling. [Transit API client](frontend/src/lib/api/transits.ts)

[App routes](frontend/src/app) · [Session client](frontend/src/lib/auth/session-client.ts) · [API client](frontend/src/lib/api/client.ts) · [User workspace](frontend/src/components/user/UserChartWorkspace.tsx) · [Assistant](frontend/src/components/user/GroundedChat.tsx)

## 05 Backend architecture

```mermaid
flowchart TB
    H["FastAPI app factory and middleware"] --> R["Versioned routers"]
    R --> D["Dependencies: user, permissions, clock and database session"]
    R --> P["Pydantic request and response schemas"]
    R --> S["Application services and transactions"]
    S --> C["Independent calculation modules"]
    S --> A["Knowledge, intent and grounded selection"]
    S --> M["SQLAlchemy models and session"]
    M --> DB[("PostgreSQL")]
```

`create_app` wires settings, permitted CORS origins, routers and cache policy. Dependencies load the current user, release per-request sessions and provide a clock and in-memory limiter. Services coordinate writes, auditing and native computations. Typed validation rejects invalid payloads. Sensitive profile and chat failures use sanitised response shapes. `/health` checks application liveness. Database readiness is a separate CLI check. Import-linter forbids calculation modules from importing AI, API, database or core modules.

### API overview

Paths in the table use the `/api/v1` prefix unless shown otherwise. A handler can require both an active account and resource ownership.

<details>
<summary>Mounted API operations by domain</summary>

| Domain | Mounted operations | Contract and access |
| --- | --- | --- |
| System | `GET /health` (root) | Liveness. |
| Accounts | `POST /auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout`, `/auth/logout-all`, `/auth/change-password`, `/auth/forgot-password`, `/auth/reset-password`; `GET /me` | Credentials, tokens or bearer identity as appropriate. Password operations exist in the API. The current browser auth screens are sign-in and registration. |
| Birth profiles | `GET /profiles`, `POST /profiles`; `GET`, `PATCH`, `DELETE /profiles/{profile_id}`; `POST /birthplaces/search` | Own records, server-resolved dates and optional gazetteer selection. |
| Charts and Dasha | `POST /profiles/{profile_id}/chart`; `GET /charts/{snapshot_id}`, `GET /charts/{snapshot_id}/dasha` | Calculation returns a snapshot `Location`. Reads are owner-scoped. Dasha is derived from eligible snapshots. |
| Transits | `GET /transits/positions`, `GET /transits/upcoming`, `GET /charts/{snapshot_id}/transits` | Authenticated positions and bounded ingress searches. Owner-scoped Whole Sign overlays from natal or Moon-only snapshots. All responses use `no-store`. |
| Transit alerts | `POST /alerts/subscribe`, `GET /alerts/subscriptions`, `PATCH` and `DELETE /alerts/subscriptions/{subscription_id}`, `GET /alerts/notifications`, `PATCH /alerts/notifications/{notification_id}` | Authenticated explicit opt-in, body selection and enablement, paginated lists, and read or unread state. Foreign and missing IDs return the same `404`. All responses use `no-store`. |
| Assistant | `POST /chat` | One authenticated question, optional snapshot UUID and requested language. A successful request may return an explicit abstention. |
| Astrologer & Reviews | `POST /astrologer/apply`; `POST /reviews`, `GET /reviews`, `GET /reviews/{review_id}`, `POST /reviews/{review_id}/cancel`, `POST /reviews/{review_id}/withdraw-consent`; `GET /review/queue`, `GET /review/{review_id}`, `POST /review/{review_id}/claim`, `POST /review/{review_id}/release`, `POST /review/{review_id}/decide` | User-consented submission, ownership isolation (`404`), privacy-minimised queue and evidence DTOs, live approved-astrologer checks, `no-store` responses, and bounded request bodies (`8 KB`). |
| Account privacy | `GET /me/export`, `DELETE /me` | Bounded owner JSON export. Password-confirmed transactional account erasure requires migration `0012` and its privilege verification. Both return no-store responses. |
| Administration | `GET /admin/users`, `/admin/astrologers`, `/admin/audit`, `/admin/reviews`, `/admin/reviews/{review_id}`; `POST /admin/users/{user_id}/deactivate`, `/admin/users/{user_id}/reactivate`, `/admin/astrologers/{user_id}/approve`, `/admin/astrologers/{user_id}/suspend`, `/admin/reviews/{review_id}/release` | Administrator only. Lists use server filtering or pagination where supported. Account/astrologer mutations return `204`; review oversight returns privacy-minimised DTOs (`no-store`). |
| Knowledge administration | `GET /admin/knowledge/sources`, `/sources/{source_id}/{version}`, `/chunks`, `/chunks/{chunk_key}`, `/approvals`; `POST /manifests/validate`, `/manifests/import`, `/rights/{clear,reject}`, `/chunks/{chunk_key}/editorial/{approve,reject}`, `/chunks/{chunk_key}/display/{approve,revoke}`, `/publish`, `/withdraw` | Administrator (`KNOWLEDGE_PUBLISH`) authenticated via runtime DB before opening separate `KUNDALI_EDITORIAL_DATABASE_URL` session (`503` fail-closed when absent/unavailable, zero runtime fallback, `no-store`, bounded manifests/bodies, digest binding). |

</details>

[App factory](backend/app/main.py) · [Mounted routers](backend/app/api/v1) · [Schemas](backend/app/api/schemas) · [Dependencies](backend/app/core/dependencies.py) · [Services](backend/app/services) · [Import contracts](backend/.importlinter)

## 06 Database architecture

PostgreSQL is the reference database. Alembic applies the schema and SQLAlchemy maps its rows. The diagram shows persisted application tables with selected keys. `alembic_version` is maintained by Alembic.

```mermaid
erDiagram
    users ||--o{ refresh_tokens : owns
    users ||--o{ password_reset_tokens : owns
    users ||--o| astrologer_profiles : applies
    users o|--o{ astrologer_profiles : approves
    users o|--o{ audit_logs : acts
    users ||--o{ birth_profiles : owns
    birth_profiles ||--o{ chart_snapshots : contains
    refresh_tokens o|--o{ refresh_tokens : successor_of
    knowledge_sources o|--o| knowledge_sources : precedes
    knowledge_sources ||--o{ knowledge_chunks : releases
    knowledge_chunks ||--o{ knowledge_display_approvals : approved_for_display
    knowledge_chunks ||--o{ knowledge_chunk_vectors : provides
    embedding_builds ||--o{ knowledge_chunk_vectors : groups
    users o|--o{ review_items : submits
    users o|--o{ review_items : assigned_to
    chart_snapshots o|--o{ review_items : scopes
    review_items ||--o| review_decisions : resolved_by
    users o|--o{ review_decisions : decides

    users {
        uuid id PK
        string email UK
        string role
    }
    refresh_tokens {
        uuid id PK
        uuid user_id FK
        uuid replaced_by_id FK
        uuid family_id
        string token_hash UK
    }
    password_reset_tokens {
        uuid id PK
        uuid user_id FK
        string token_hash UK
    }
    astrologer_profiles {
        uuid user_id PK, FK
        uuid approved_by FK
        string status
    }
    audit_logs {
        uuid id PK
        uuid actor_id FK
        string action
    }
    birth_profiles {
        uuid id PK
        uuid owner_id FK
        int revision
        bytes entered_date_enc
    }
    chart_snapshots {
        uuid id PK
        uuid profile_id FK
        int profile_revision
        int schema_version
        string fingerprint_key
        bytes payload_enc
    }
    knowledge_sources {
        string source_id PK
        int version PK
        int supersedes_version FK
        boolean enabled
    }
    knowledge_chunks {
        string citation_id PK
        string source_id FK
        int source_version FK
        string content_sha256
    }
    knowledge_display_approvals {
        uuid id PK
        string citation_id FK
        string content_sha256 FK
        string language FK
        string status
    }
    embedding_builds {
        string id PK
        int dimension
        string provider
    }
    knowledge_chunk_vectors {
        string build_id PK, FK
        string citation_id PK, FK
        string content_sha256 FK
        vector embedding
    }
    review_items {
        uuid id PK
        uuid submitter_id FK
        uuid snapshot_id FK
        uuid assigned_astrologer_id FK
        string status
        string evidence_sha256
    }
    review_decisions {
        uuid id PK
        uuid review_item_id FK, UK
        uuid reviewer_id FK
        string decision
        string evidence_sha256
    }
```

| Records | Integrity and lifecycle |
| --- | --- |
| Accounts, tokens and credentials | Unique account email and token hashes. Refresh tokens index their account and family, with a nullable self-FK for replacement. The astrologer profile shares the user PK. Role lives on `users` and application status lives on `astrologer_profiles`. |
| Audit logs | Actor is an optional user FK. Target identifiers are descriptive fields. Action and actor indexes support audit queries. Account hard deletion would clear nullable actor and approver references. Admin deactivation is a status change. |
| Birth profiles | Owner FK and index, positive revision, calendar and birth-time checks. Fernet encrypts names, entered and resolved dates, time, place, coordinates and timezone. The calendar, certainty, owner and revision remain queryable. |
| Chart snapshots | Encrypted typed payloads and an opaque UUID. Unique `(profile_id, profile_revision, schema_version, fingerprint_key)` protects idempotency. Profile edits preserve historical snapshots. Deleting an owned profile cascades to its snapshots. |
| Transit alerts | `alert_subscriptions` permits one general subscription per account and event type and one personalised subscription per owned snapshot and event type. `transit_events` uses stable ingress or station IDs and a unique event constraint. `alert_notifications` permits one row per subscription and event, with nullable read time and established house numbers. `transit_scheduler_progress` keeps the pending window and last completed subscription UUID. |
| `knowledge_sources`, `knowledge_chunks` | Composite source release key `(source_id, version)` with accountable rights-clearance, publication, and withdrawal timestamps/actors (`ck_knowledge_source_rights_clearance`, `ck_knowledge_source_withdrawal`, `ck_knowledge_source_publication`), and a partial unique index for one enabled release per lineage. Chunks have citation PK, composite source FK, editorial review metadata (`ck_knowledge_chunk_review`), and a 5-column approval-binding unique index. |
| `knowledge_display_approvals` | Persistent exact-text display approvals bound via composite FK to `(citation_id, source_id, source_version, content_sha256, language)` with `active` / `revoked` / `superseded` lifecycle invariants and partial unique index `uq_knowledge_active_display_approval` (`status = 'active'`). |
| Embeddings | Explicit provider/build configuration and dimension checks. The vector PK is `(build_id, citation_id)`. A composite FK binds a vector to the citation and exact content checksum. Deleting a build or chunk cascades to its vectors. PostgreSQL uses `VECTOR(384)`. |
| Astrologer reviews | User-consented submissions (`review_items`) store versioned, privacy-minimised evidence packets bound by SHA-256 digest and single-assignee state constraints, with no self-assignment. Decisions (`review_decisions`) enforce one immutable decision per review item (`uq_review_decisions_item`). Cancellation, consent withdrawal and profile/snapshot deletion purge `evidence_payload` and redact decision free-text while retaining non-personal traceability. |

<details>
<summary>Migration history and operational constraints</summary>

| Revision | Change |
| --- | --- |
| `0001` | Users, astrologer profiles, refresh and reset tokens, and audit logs. |
| `0002` | Encrypted birth profiles. |
| `0003` | Enable pgvector on PostgreSQL. Downgrade leaves the extension in place. |
| `0004` | Profile revision and immutable chart snapshot storage. |
| `0005` | Permit resolved BS profiles. Legacy unresolved rows remain until the owner saves them. |
| `0006` | Versioned knowledge sources and chunks. |
| `0007_knowledge_embeddings` | Versioned embedding builds and chunk vectors. |
| `0008_astrologer_reviews` | Astrologer review items, privacy-minimised evidence retention and decision history. |
| `0009_knowledge_publication` | Accountable knowledge rights clearance, editorial/publication/withdrawal audit columns, and persistent `knowledge_display_approvals` table. |
| `0010_transit_alerts` | Opt-in ingress subscriptions, stable transit events, and the in-app inbox. |
| `0011_transit_scheduler` | Station subscriptions and station event constraints, and a singleton scheduler checkpoint. |
| `0012_account_erasure` | User deletion trigger for scoped review and audit anonymization. No wider runtime table grants. |
| `0013_transactional_email` | Encrypted email outbox and unique current reset credential. Previously issued unused reset links are revoked during upgrade. |

Migration identity and grants are managed separately from runtime. SQLite variants support offline tests and use JSON for vector and review-evidence fixtures.

</details>

[ORM models](backend/app/db/models) · [Alembic revisions](backend/migrations/versions) · [Database runbook](docs/architecture/DATABASE_SETUP.md)

[Back to contents](#contents)

## 07 Authentication, authorisation and security

```mermaid
sequenceDiagram
    actor U as User
    participant B as Next.js auth BFF
    participant A as FastAPI auth
    participant P as PostgreSQL
    U->>B: Register with email and password
    B->>A: Validate origin and forward registration
    A->>P: Insert account with Argon2id hash and audit event
    A-->>B: 201 with public account fields
    B-->>U: Account created
    U->>B: Sign in
    B->>A: Forward credentials
    A->>P: Lock account, verify password and store refresh hash
    A-->>B: Access JWT and refresh token
    B-->>U: Access JWT in response and HttpOnly refresh cookie
```

```mermaid
sequenceDiagram
    participant U as Browser session
    participant B as Next.js auth BFF
    participant A as FastAPI auth
    participant P as PostgreSQL
    U->>B: Refresh with session cookie
    B->>A: Forward refresh token
    A->>P: Find owner, lock account and re-read token
    alt Active valid token
        A->>P: Revoke old token and commit replacement in same transaction
        A-->>B: Replacement tokens
        B-->>U: Rotate cookie and update in-memory access token
    else Replayed revoked token
        A->>P: Revoke token family and commit audit event
        A-->>B: Reject refresh
        B-->>U: Session needs sign-in
    else Invalid token or inactive account
        A-->>B: Reject refresh
        B-->>U: Session needs sign-in
    end
```

| Capability | User | Astrologer | Administrator |
| --- | --- | --- | --- |
| Own profile, snapshot, Dasha and assistant | Yes | Yes | Yes |
| Apply as astrologer | Eligible accounts | Existing application and role checks apply | Admin identities are protected from demotion through application |
| Read practitioner review queue | No | Approved status required | Read-only access |
| Claim, release and decide practitioner assignments | No | Approved status and assignment checks apply | Administrator release through oversight only |
| Author practitioner knowledge entries or view evaluation trends | Planned | Planned knowledge authoring | Planned evaluation dashboard |
| Manage accounts and astrologer approvals, read audit | No | No | Yes |

- **Identity and session.** Access is an HS256 JWT with a default 15-minute lifetime. FastAPI reads current account status and role. Seven-day refresh tokens and 30-minute one-time reset tokens are stored as hashes. One-device logout revokes that refresh family. Logout-all and password changes or resets revoke account refresh tokens. Recovery and credential-change mail use an encrypted outbox and a separate worker. [Transactional email](docs/architecture/transactional-email.md)
- **Browser boundary.** The BFF checks trusted request origin for applicable mutations and sets the refresh cookie `HttpOnly`, `SameSite=Lax`, path `/api/auth`, and `Secure` in production. Access tokens stay in memory. Session refresh is coordinated in the frontend, while replay protection is enforced by the backend.
- **Transaction boundary.** Administration acquires a PostgreSQL transaction advisory lock before locking the target account and mutating child token records. Account session operations lock the user first. The administrative path rechecks authorisation and protects against self-deactivation and loss of the last active admin. Authorisation mutations and their audit events commit together.
- **Private data.** Own-record lookups hide foreign resource existence with 404. Birth details and chart payloads are encrypted at rest. The database client requires hostname and certificate verification and channel binding. A DPAPI loader supplies development credentials to a dedicated Windows process. Runtime uses scoped grants with separate credentials for migrations and DDL.
- **Request controls.** Login combines throttling and account lockout. Chat permits ten requests per account per minute per process and marks responses `no-store`. Audit events use restricted access and sanitised metadata.

<details>
<summary>Refresh token lifecycle</summary>

```mermaid
stateDiagram-v2
    [*] --> Active
    Active --> Rotated: Successful refresh
    Active --> Revoked: Logout or account revocation
    Active --> Expired: Lifetime elapsed
    Rotated --> FamilyRevoked: Reuse detected
    Revoked --> FamilyRevoked: Reuse detected
```

Successful rotation leaves a revoked record linked to its replacement. The states describe the service’s interpretation of timestamps and links, with no separate database state column.

</details>

> [!WARNING]
> Logout and password changes do not universally invalidate signed access JWTs immediately. Legitimate duplicate refreshes can revoke a family, direct SQL writers can bypass application locks, and rate limits are process-local. Stable Fernet key custody and a recoverable backup are essential for reading encrypted records.

[Security primitives](backend/app/core/security.py) · [Auth service](backend/app/services/auth_service.py) · [Lock ordering](backend/app/services/account_locks.py) · [BFF](frontend/src/lib/auth/bff.ts) · [Auth design](docs/architecture/auth-design.md)

## 08 Astrological calculation engine

```mermaid
flowchart TD
    I["Owned birth profile and requested conventions"] --> D["Decrypt and normalise birth date and place"]
    D --> T{"Birth time known?"}
    T -->|"Exact or approximate"| U["Resolve local instant to UTC and Julian day"]
    U --> S["Swiss Ephemeris and sidereal conventions"]
    S --> P["Positions, houses, Nakshatra, Pada and motion flags"]
    T -->|"Unknown"| W["Resolve complete local-date UTC intervals"]
    W --> M["Conservative Moon category enclosures"]
    P --> V["Typed result and deterministic identity"]
    M --> V
    V --> DB["Save or reuse encrypted snapshot after revision check"]
```

**Normalisation.** The checked-in BS conversion table covers BS 1975-01-01 through 2083-12-30 and AD 1918-04-13 through 2027-04-13 with four excluded historical periods. The gazetteer contains 10,284 GeoNames Nepal populated places and aliases, with CC BY 4.0 attribution. A selected place ID resolves to trusted coordinates and timezone on the server. Manual entry supports other places. UTC conversion uses pinned IANA 2026e rules, including Nepal’s 1920 and 1986 changes. Known-time validation rejects gaps and ambiguous folds. Saved chart calculations use saved coordinates and timezone.

**Natal calculation.** The default uses Lahiri ayanamsha, mean lunar nodes and whole-sign houses. The engine synchronises native calls that use global sidereal settings. It normalises longitudes to `[0°, 360°)` and maps them to 27 equal Nakshatras, each spanning 13°20′ and containing four Padas of 3°20′. Motion speed informs retrograde flags. Lagna close to a sign boundary carries a sensitivity warning. Provenance reports the ephemeris source, including analytical or mixed modes where applicable. Exact time yields a natal chart. Approximate time uses the entered time with conditional status.

**Unknown time.** Version 2 snapshots describe the Moon over the complete local civil date, which can span variable-length or repeated UTC intervals. Enclosures use short cells, a 30°/day motion assumption and a 0.01° margin. Categorisation accounts for angular wraparound. A range produces stable, possible or unavailable sign, Nakshatra and Pada categories based on enclosure and validation. Possible categories are conservative bounds on what could occur. Results contain no fabricated birth instant, houses or Lagna. Version 1 natal snapshots remain readable.

**Identity.** The calculation fingerprint reflects effective inputs, conventions and resolved result identity. The snapshot index uses an HMAC scoped to the profile and a uniqueness check per revision. The API returns a separate resource UUID. A stored revision records the input state at calculation time. A timezone release that changes the resolved instant changes the fingerprint, and the release itself is not stored per snapshot.

### Vimshottari Dasha

```mermaid
flowchart LR
    S["Owned natal snapshot"] --> M["Stored Moon longitude and birth instant"]
    M --> B["Nakshatra lord and initial balance"]
    B --> H["Mahadasha"]
    H --> A["Antardasha"]
    A --> P["Pratyantardasha"]
    P --> L["Complete timeline and instant-scoped active facts"]
```

The birth Nakshatra identifies the first lord and the remaining fraction of its Mahadasha. Each child duration is its parent duration multiplied by the child lord’s years divided by 120. The chosen year convention is 360, 365.2425 or 365.25 days. Exact rational arithmetic precedes rounding to UTC microseconds. Intervals are half-open and the 819 periods cover one cycle starting at the original Mahadasha start. The API derives the schedule and facts on demand from saved inputs, with conditional status for approximate times and rejection for unknown times.

[Calculation modules](backend/app/calc) · [Chart service](backend/app/services/chart_service.py) · [Dasha service](backend/app/services/dasha_service.py) · [Methods, references and limits](docs/architecture/calc-engine.md) · [Place data attribution](backend/app/geo/data/ATTRIBUTION.md)

### Sidereal transits

The calculation layer returns sidereal positions and measured motion for the nine natal bodies at an aware instant. It also searches a bounded UTC window for direct and retrograde entries into a zodiac sign. Both operations share the natal ephemeris policy and report the calculation conventions and source. Ingress events carry stable IDs for the same computed crossing across timezone representations and adjacent query windows. [Transit calculation contract](docs/architecture/calc-engine.md#sidereal-transits-and-sign-ingresses)

Ingress searches use a fixed three-hour UTC grid, refine bracketed speed reversals and sign crossings, and return reported UTC instants in half-open windows. Ketu ingress times use the Rahu track, with the boundary shifted by 180°. Multiple reversals in one cell can escape detection, especially near true-node stations. The millisecond timestamp specifies numerical reporting resolution. Verification used local Swiss Ephemeris calculations and synthetic cases. Independent astronomical validation remains outstanding.

The read-only API applies a 30-day default ingress window, a 90-day maximum and a budget of 270 body-days. Each backend process admits one transit calculation at a time and applies per-account rate limits. Personalised overlays use saved Lagna and Moon sign facts. Approximate-time overlays are conditional, and Moon-only snapshots supply either an established sign, a set of conditional possibilities, or an unavailable result. Historical snapshots remain accessible by UUID while the parent profile exists. [Transit API contract and limits](docs/architecture/calc-engine.md#read-only-transit-api)

Alert generation selects the requested bodies and matches the ingress destination sign or the sign at the station using the same Whole Sign calculation. General subscriptions use Lahiri and mean nodes. Personalised subscriptions require an owned, current snapshot and matching conventions. Exact charts can establish Lagna and Moon houses. A Moon-only snapshot can establish a Moon house when its sign is stable and supplies no Lagna. Approximate references and multiple possible Moon signs retain their conditional status in matching and produce no personalised notification.

Turning off in-app delivery clears the visible inbox for that subscription. Turning off transit email cancels its pending jobs. Removing bodies, deleting a subscription, and retiring chart evidence cancel the affected notifications and emails. Account deactivation disables both channels and clears pending jobs. Reactivated accounts must opt in again. Global crossing rows contain astronomical data only. Consent audit entries retain the account and opaque subscription ID without natal facts. [Transit email eligibility and deduplication](docs/architecture/transactional-email.md#opt-in-transit-email)

`station-v1` brackets a measured speed sign reversal on the UTC three-hour grid and refines to the first millisecond tick with the new sign. It confirms movement on both sides of an exact-zero grid point. A near-zero speed reading has no independent alert meaning. Mean nodes produce no stations. The true nodes share station times, with Ketu's sign six signs opposite Rahu's. Closely spaced reversals can fall inside one cell, and an extended zero plateau can be unresolved. Numeric reporting precision is one millisecond. Station rows carry the motion after the turn, the same sign in both sign fields, and the calculation settings and ephemeris source.

The isolated worker defaults to five-minute polling and produces notifications at or after a crossing or station. Each run processes up to four pages of 32 subscriptions and shares searches by body, convention and event family within the run. PostgreSQL holds a session advisory lock during the job. Native ephemeris calls run between database transactions. Each candidate write locks the active account before the parent profile and rechecks eligibility before recording one notification.

The checkpoint retains a pending UTC window and advances the subscription cursor only after completing a page. A retry replays the page and database uniqueness absorbs duplicate writes. The worker overlaps completed windows by up to five minutes and caps newly opened catch-up windows at the configured horizon, 48 hours by default. Pending pages survive beyond that horizon. [Database runbook](docs/architecture/DATABASE_SETUP.md)

[Back to contents](#contents)

## 09 AI and retrieval-augmented architecture

### Grounded assistant serving path

```mermaid
flowchart TD
    Q["Authenticated single question"] --> S{"Local safety policy"}
    S -->|"Restricted or crisis signal"| A["Safe fallback: restriction, support or abstention"]
    S -->|"Allowed"| I{"Supported intent with authorised context?"}
    S -->|"Uncertain risk"| A
    I -->|"Unsupported intent or missing context"| A
    I -->|"Chart or active Dasha fact"| F["Select eligible computed fact"]
    I -->|"General concept or interpretation"| K["Canonical retrieval with exact-text display approval"]
    F --> E{"Sufficient eligible evidence?"}
    K --> E
    E -->|"No: unavailable fact or insufficient knowledge"| A
    E -->|"Yes"| L["Deterministic local selection and grounding"]
    L -->|"Fails validation or final evidence check"| A
    L -->|"Passes"| R["Render one validated claim"]
```

The resolver recognises a bounded vocabulary in English, Nepali, common Romanised Nepali and mixed input. It maps variants to typed concepts and distinguishes general questions from chart-specific ones. User assertions supply intent cues. The system derives placement facts and active Dasha evidence from the authorised snapshot. A single server-controlled evaluation instant ties active Dasha evidence to the response.

Explicit fact questions can use calculated evidence directly. General explanations and chart interpretations require a matching, rights-cleared, editorially approved, and enabled knowledge passage backed by an active record in `knowledge_display_approvals` (checked via topic/language-bounded SQL queries rather than a fixed global approval cap, and rechecked live prior to response delivery). Interpretation requests outside the nine-passage shortlist can still abstain when the underlying astronomical fact is available. The assistant has no stored memory, external model dependency or open-ended generation path.

### Knowledge ingestion and retrieval

Commit 15.4C published the first nine English Kundali paraphrases from two
reviewed Iyer editions for controlled academic demonstration in Nepal with
Singapore-hosted storage. The [publication record](docs/architecture/knowledge-shortlist-review-15.4c.md#live-publication-and-verification)
records the edition evidence, release fingerprints, operator decisions and
live checks. Worldwide distribution is pending. The recorded restriction has
no technical geofence.

```mermaid
flowchart LR
    M["Versioned manifest and conceptual chunks"] --> D["Validate rights, provenance, IDs and hashes"]
    D --> I["Transactional, idempotent import"]
    I --> P["Disabled source and pending chunks"]
    P -.->|"Explicit editorial and publication review"| E["Eligible releases and chunks"]
    E --> A["Filter language, topic and typed applicability"]
    A --> K["Rank canonical keyword matches"]
    A -.->|"Optional compatible vector build"| V["Exact cosine ranking"]
```

A source release is tied to an edition and rights evidence. Its chunks carry language, topic, exact locator, structured applicability and content checksum. Citation IDs remain stable for that source and chunk revision. Historical citation resolution remains subject to rights and withdrawal rules. The two reviewed candidate manifests contain the 35 originally assessed English passages from the selected Wellcome editions of *Bṛhat Jātaka* and *Bṛhat Saṃhitā*. Nine Tier 2 passages were cleared, approved and published for the controlled demonstration. The other 26 remain outside the published corpus. Tier 3 is for curated reference summaries. Tier 1 is reserved for credentialed and approved contributions and remains empty. Pada-specific and Vimshottari interpretations are outside current corpus coverage.

Production eligibility excludes disabled, superseded, unapproved, withdrawn, unresolved-rights and test material. A placement rule must match an individual typed fact. Uncertain facts cannot satisfy a definite rule, and approximate-time conditionality survives ranking. Chat restricts candidates to exact citation, language and content-hash display approvals before ranking, then rechecks selected content and publication status before delivery. Publication filtering occurs in application queries. Runtime table-level SELECT still allows draft rows to be read outside those queries.

Optional semantic retrieval reuses the same applicability and eligibility checks, uses an explicit compatible 384-dimensional build, and ranks exact pgvector cosine distance. A semantic match can have zero keyword overlap. Vector absence or provider unavailability can yield a labelled keyword fallback. Query inputs are allowlisted concepts. Source passages need appropriate clearance for hosted processing. Test collections and synthetic builds are isolated.

### Claim validation and safety

```mermaid
flowchart TD
    I["Typed option and exact request evidence"] --> C{"Schema, scope and evidence membership valid?"}
    C -->|"Yes"| F{"One fact matches, Dasha instant agrees, citation applicable?"}
    F -->|"Yes"| G{"Certainty and display approval preserved?"}
    G -->|"Yes"| R["Fixed bilingual template or exact approved passage"]
    C -->|"No"| X["Reject and return safe fallback"]
    F -->|"No"| X
    G -->|"No"| X
```

The versioned reading contract validates typed chart, Dasha, general, interpretive and conditional claims or an explicit abstention. The opt-in public chat envelope carries up to three parts with claim-specific provenance and authorized context. General explanations receive no private chart context. Checks cover authorised fact IDs, snapshot and Dasha evaluation identity, rule applicability, confidence, citation membership and whole-answer consistency. One release transaction coordinates current account, snapshot and publication visibility under the account and knowledge lifecycle locks. The validator establishes structured consistency. It cannot prove semantic entailment, translation quality or the scientific validity of an interpretation.

```mermaid
flowchart TD
    Q["Bounded input"] --> S{"Deterministic safety policy"}
    S -->|"Crisis signals"| C["Supportive human-help response"]
    S -->|"Restricted or unclear risk"| B["Restricted response or abstention"]
    S -->|"Allowed"| I{"Supported intent and evidence?"}
    I -->|"No"| A["Localised absence or uncertainty response"]
    I -->|"Yes"| V["Select, validate and apply passage safety veto"]
    V -->|"Pass"| R["Render validated result"]
    V -->|"Fail"| A
```

Phrase and context rules cover certain harmful predictions, directives, private-evidence requests and instruction overrides. Crisis signals take priority. Paraphrases, dialect, obfuscation and ambiguous intent limit what deterministic checks can catch. The provider-independent generation orchestrator permits at most one correction of a malformed numeric selection. The two calls share a deadline. Unsafe output, grounding rejection, unauthorised choices and prose fail closed. Cancellation bounds how long the caller waits, while a provider that ignores cancellation can continue work in the background.

### Hosted evaluation boundary

```mermaid
flowchart LR
    subgraph SERVE["Active application"]
        U["Private questions and authorised facts"] --> L["Local retrieval and selection"]
        L --> R["Validated response"]
    end
    subgraph EVAL["Separate evaluation runner"]
        F["Pinned synthetic fixtures or canonical test intents"] --> G["Explicit authorisation and attempt budget"]
        G --> E["Gemini Developer API pilot"]
        G -.-> V["Optional Vertex embedding adapter"]
        E --> P["Evaluation report"]
        V -.-> P
    end
```

The Developer API adapter uses an API key. Vertex embedding transport uses Google Cloud authorisation and a regional endpoint, and remains unverified live. Provider and model configurations identify incompatible builds. The generation pilot sends numbered typed choices from a fixed synthetic fixture. Raw questions, private evidence, unpublished candidate passages and production chart data stay local.

In the embedding pilot, canonical keyword Recall@1 was 0.95 and Gemini’s was 0.90. Both reached Recall@5 of 1.00. Gemini’s median request duration was 893.33 ms across 22 requests, with local ranking measured separately. The generation pilot matched the local selector on seven fixture cases, with four accepted cases that all expected the first choice. The pilot confirms integration compatibility. Small fixtures, repeated question families, a ceiling effect and labels awaiting independent review limit conclusions about quality. Canonical keyword retrieval and deterministic local selection remain the serving choice.

[Corpus design](docs/architecture/knowledge-corpus-design.md) · [Ingestion](docs/architecture/knowledge-ingestion.md) · [Embedding storage](docs/architecture/knowledge-embeddings.md) · [Retrieval evaluation](docs/architecture/knowledge-retrieval-evaluation.md) · [Generation pilot](docs/architecture/gemini-generation-pilot.md) · [Grounding](docs/architecture/grounding-validator.md) · [Safety](docs/architecture/safety-and-generation.md) · [Chat API](docs/architecture/grounded-chat-api.md)

[Back to contents](#contents)

## 10 End-to-end system workflows

The [registration and login sequence](#07-authentication-authorisation-and-security) and [natal computation and Dasha derivation](#08-astrological-calculation-engine) show the internal steps. The following views connect those steps to the client-visible contracts.

### Birth profile creation

```mermaid
sequenceDiagram
    actor U as User
    participant W as Birth profile form
    participant A as Profiles API
    participant P as PostgreSQL
    U->>W: Enter birth data and choose a place or manual coordinates
    W->>A: Send bearer token and validated form fields
    A->>A: Check owner context, calendar, time and location
    alt Valid profile
        A->>P: Encrypt private fields and insert profile and audit event
        A-->>W: 201 with owned profile
    else Invalid data
        A-->>W: Validation response
    end
```

### Calculate, retrieve and derive

```mermaid
sequenceDiagram
    participant W as Chart workspace or API client
    participant A as Charts API
    participant P as PostgreSQL
    participant C as Calculation engine
    W->>A: Calculate chart for owned profile
    A->>P: Read owned profile and revision
    A->>C: Calculate outside the database read transaction
    C-->>A: Natal or Moon-only result
    A->>P: Recheck revision under lock and save or reuse snapshot
    A-->>W: 200 result and snapshot Location
    W->>A: Retrieve snapshot by UUID
    A->>P: Join profile to check ownership before decryption
    A-->>W: Historical result and revision metadata, or 404
    W->>A: Read Dasha for the same UUID and optional instant
    A->>C: Derive from stored natal inputs
    A-->>W: Timeline and active facts, or unknown-time 409
```

### Grounded request and rejection

```mermaid
sequenceDiagram
    participant W as Grounded Assistant
    participant A as Chat API
    participant E as Local evidence and validator
    W->>A: Send question, locale and optional snapshot UUID
    A->>A: Authenticate, bound request and check rate limit
    A->>E: Check safety, ownership, intent and available evidence
    alt Validated grounded selection
        E-->>A: Trusted rendered answer and evidence metadata
        A-->>W: 200 answered, no-store
    else Grounding or evidence unavailable
        E-->>A: Typed fallback reason
        A-->>W: 200 abstention, no-store
    else Transport or authorisation failure
        A-->>W: Appropriate HTTP error, no-store
    end
```

### Astrologer and administrator

```mermaid
flowchart LR
    U["Eligible account submits application"] --> P["Pending astrologer profile"]
    P --> R["Admin reads filtered applications"]
    R -->|"Approve an existing application"| A["Approved profile and astrologer role"]
    R -->|"Suspend an existing application"| S["Suspended credential state"]
    A --> Q["Protected queue shows eligible reviews"]
    Q --> V["Claim, inspect evidence and decide"]
    A -->|"Suspend approved profile"| S
    M["Admin account management"] --> I["Activate or deactivate under invariant checks"]
    A --> D["Audit commit"]
    S --> D
    I --> D
```

Suspension updates the astrologer profile, releases any active `assigned` reviews back to `submitted` in the same transaction, and revokes refresh sessions. The queue checks approved status independently of the account’s role.

> [!NOTE]
> Review persistence (`review_items`, `review_decisions`), lifecycle services (`review_service.py`), HTTP review endpoints (`reviews.py`), and bilingual frontend review workspaces (`/user/assistant`, `/user/reviews`, `/astrologer`, `/admin`) are implemented. Backend behaviour is verified offline, against disposable PostgreSQL, and on the migrated development database (`0008_astrologer_reviews`); Commit 15.3 frontend flows are verified with mocked Playwright browser suites (`EN`/`नेपाली`, `1440`/`768`/`375`/`320`) and live user and two-practitioner browser runs against FastAPI and Neon (`0` remaining synthetic profiles/snapshots). Commit 15.5 verified the complete cited review lifecycle, including live administrator assignment release, practitioner reassignment, and post-restart uniform cancelled-review HTTP `404` responses. Knowledge publication/withdrawal tooling and transit alerts are listed in [section 15](#15-known-limitations-and-future-architecture) and [astrologer review architecture](docs/architecture/astrologer-review.md).

## 11 Non-functional requirements

| Concern | Current evidence or architectural control | Open requirement |
| --- | --- | --- |
| Performance | Local reasoning, bounded search and short transaction scopes around native computation. See the development observations below. | Production concurrency, tail latency and capacity need measurement. |
| Security | Bearer and role checks, snapshot ownership, tested PostgreSQL account locks, strictly verified database transport. | Shared limits, production ingress controls and operational monitoring. |
| Privacy | Application-layer encryption, transient conversations, local questions and evidence, and bilingual owner export and password-confirmed transactional erasure verified against hosted development at `0012`. | Retention enforcement, restore reconciliation and validation of recoverable Fernet key custody. |
| Reliability | Transactional writes, versioned snapshots, idempotent ingestion and safe abstentions. | Production backup restore and failure drills. |
| Maintainability | Explicit layer boundaries, typed contracts, lock files, migrations and separate runbooks. | Keep developer entry documentation aligned with the code. |
| Scalability | Separate frontend and API processes with hosted relational storage. | Worker isolation affects rate limits. Native calculation locking and growing corpus size require measurement before tuning. |
| Accessibility and internationalisation | Keyboard interactions, responsive layouts, chart/table alternatives and English/Nepali workflows exercised in Chromium. | WCAG 2.1 AA remains a target. Independent language review and broader accessibility verification remain open. |
| Testability and reproducibility | Dependency overrides, synthetic fixtures, pinned timezone/calendar data, explicit provider configuration and stable snapshot identities. | Preserve evidence and version information when deployment datasets or adapters change. |
| Cost efficiency | Local selection and native development avoid an inference fee or infrastructure worker requirement for chat. | Hosting and storage costs depend on the deployment. Pilot cost estimates are limited to their fixtures. |

| Development measurement | Observation | Scope |
| --- | --- | --- |
| Chat API, Commit 14.2 | Median 845 ms, range 387–1,305 ms | 17 sequential HTTP 200 responses against the restricted Neon development runtime. |
| Browser assistant, Commit 14.3 | Median 977 ms, range 464–2,078 ms | Nine completed English desktop and Nepali mobile interactions. Timing began before entering the question and ended at HTTP headers, including browser, localhost and database work. |
| Snapshot Dasha | Median 482 ms, range 454–528 ms | Seven sequential live responses. Each returned the complete timeline, approximately 166–169 kB. |
| Synthetic generation pilot | Median accepted-response pipeline 4.3435 ms locally and 1,105.7225 ms hosted | Four accepted fixture cases per path. Hosted HTTP and local pipeline work were measured separately in the pilot report. |

These samples describe development observations. They do not establish service levels or deployment throughput. [Chat API evidence](docs/architecture/grounded-chat-api.md) · [Dasha evidence](docs/architecture/calc-engine.md#vimshottari-dasha) · [Generation evidence](docs/architecture/gemini-generation-pilot.md)

[Back to contents](#contents)

## 12 Deployment architecture

```mermaid
flowchart LR
    subgraph WIN["Current Windows development host"]
        B["Browser and installed Chromium"]
        N["Next.js on loopback"]
        F["Uvicorn and FastAPI on loopback"]
        M["Alembic in an authorised migration session"]
        S["DPAPI runtime loader"]
        B --> N
        N --> F
        B -->|"Bearer API requests"| F
        S -->|"Process-scoped runtime configuration"| F
    end
    subgraph DB["Neon development branch"]
        P[("PostgreSQL with pgvector")]
    end
    F -->|"Restricted grants, direct verified TLS"| P
    M -->|"Separate schema-owning migration role"| P
```

Development uses native Windows processes, D: storage for tools and artefacts, a trusted CA bundle and a direct development database connection. Managed PostgreSQL is preferred. Native PostgreSQL is an alternative when it meets the same verification requirements. This arrangement supersedes the proposal’s container-based setup. The migration role owns the objects it alters and receives extension permissions where required. The runtime role has scoped application grants, read/insert access on audit and snapshots, and SELECT-only access on migration, knowledge and vector tables. Disposable test targets are independently identified and use explicit opt-in.

> [!IMPORTANT]
> The Windows runtime loader and hosted pilot scripts serve different trust boundaries. Keep runtime, migration, test and provider credentials separate. Verify the authorised target before live operations. See the [database runbook](docs/architecture/DATABASE_SETUP.md) for operational details.

**Proposed production topology.** Run a deployed Next.js origin and a FastAPI service over HTTPS with explicit trusted origins and a separate production PostgreSQL target. Use a managed secret store, separate application and schema roles, backups and restore checks, observability and ingress controls. Provider access, if later authorised, remains an independent configuration and privacy decision. The baseline establishes development integration. Production hosting and operational readiness are still open.

[Native development ADR](docs/adr/0003-hosted-postgres-instead-of-docker.md) · [D: tooling ADR](docs/adr/0004-uv-for-python-tooling-and-d-drive-cache-redirection.md) · [Environment script](scripts/env.ps1) · [Readiness checker](scripts/check_db.py)

## 13 Testing and quality assurance

```mermaid
flowchart BT
    U["Unit tests, golden charts and numerical references"]
    S["Static checks and import boundaries"]
    I["API integration and SQLite fixtures"]
    P["Opt-in disposable PostgreSQL tests"]
    B["Mocked Chromium and scoped live smoke tests"]
    E["Separate retrieval and hosted evaluation fixtures"]
    U --> I --> P --> B
    S -.-> I
    U -.-> E
```

| Evidence | Scope |
| --- | --- |
| Mathematical references | Golden-chart fixtures, comparison against other chart tools with stated convention differences, three independent JPL lunar longitude comparisons within 0.01°, and Rao Dasha comparisons with a recorded 5.4432-second discrepancy. |
| Database and security | Opt-in native PostgreSQL checks cover migrations, refresh and admin concurrency, immutable snapshots, encrypted CRUD, corpus constraints and exact vector ranking. SQLite tests cover offline behaviour independently. |
| Chat API | 252 focused offline tests included 34 chat API cases. Live development smoke testing covered ownership, historic snapshots, safety fallbacks and rate limiting. |
| Assistant frontend | 41 focused frontend tests and eight mocked Chromium checks passed for Commit 14.3. The current resolver accepted all 14 suggested questions. Live verification passed at 1440 × 900 English desktop and 375 × 812 Nepali mobile. |
| Retrieval and generation | A labelled 60-case intent fixture and separate hosted pilot measure pipeline behaviour. Repeated query families and the lack of independent annotation review limit quality inference. |
| Static quality | Ruff, mypy, import-linter, ESLint, TypeScript and the production build are used on affected changes, with baseline-specific recorded results. |

These are milestone-specific results with overlapping coverage. [Backend tests](backend/tests) · [Browser tests](frontend/e2e) · [Evaluation methodology](docs/architecture/knowledge-retrieval-evaluation.md)

<details>
<summary>Public synthetic chart fixtures</summary>

- [Northern hemisphere](fixtures/charts/fixture_north_london.json)
- [Southern hemisphere](fixtures/charts/fixture_south_sydney.json)
- [Local date boundary](fixtures/charts/fixture_near_midnight_tokyo.json)

These links point to explicitly synthetic engine snapshots. A separate builder fixture and a regression example in the original proposal contain birth details whose provenance is unverified. This reference leaves both out of its clickable source list.

</details>

[Back to contents](#contents)

## 14 Architectural decisions and trade-offs

| Context and decision | Alternative | Benefit and trade-off | Revisit when |
| --- | --- | --- | --- |
| Browser UI and Python astronomy use separate Next.js and FastAPI processes | One web process | The BFF manages browser auth, and Python owns mathematics. Two origins and processes add configuration. | Origin management or operations outweigh the separation benefit. |
| Compute first with enforced import boundaries | Mix astronomy and interpretation | Reproducible facts, independently testable engine and clear failure ownership. Interface changes require coordinated types. | New calculation contracts need versioned evidence without weakening the boundary. |
| PostgreSQL plus pgvector on a managed service | Native PostgreSQL or dedicated vector store | Relational constraints and one datastore at current scale, with dependence on a hosted connection in development. | Native operation or measured query scale justifies new infrastructure. |
| Encrypted profiles and immutable snapshots | Store API inputs in plaintext or recalculate on read | Protects private fields and preserves historical provenance. Limits direct analysis and increases key-custody obligations and storage. | Rotation, volume or retention requirements call for a migration and recovery plan. |
| Canonical keyword retrieval as first serving path | Always-on hosted semantic retrieval | Strong initial fixture performance, local privacy and lower latency. Vocabulary and corpus coverage remain bounded. | Independently reviewed multilingual evaluation shows a material improvement under acceptable cost and privacy constraints. |
| Local selection, structured claims and trusted rendering | Hosted free-form generation | Auditable choices and predictable fallbacks. Answers cover a narrower range of wording and content. | Approved content and independently reviewed safety and quality evidence justify a wider contract. |
| Stateless chat with memory-only browser conversation | Server conversation history | Less sensitive state and predictable evidence scope. Each question requires its own context. | An authorised feature specifies persistence, user controls and a retention policy. |
| Hosted pilots restricted to synthetic or approved evaluation inputs | Send private prompts or production evidence | Preserves privacy and makes provider comparisons repeatable. Results generalise only as far as the fixtures. | Processing rights, data controls and independent quality evidence support a separately authorised use. |
| Native processes and no separate task queue at baseline | Container orchestration or separate broker and workers | Small operational footprint. Native setup and in-process state require local discipline. | Verified production workloads need durable scheduling, stronger isolation or shared coordination. |

[Architecture decision records](docs/adr)

## 15 Known limitations and future architecture

Several architecture records describe their original milestone. The current service revokes practitioner refresh sessions on suspension, and the queue checks the current account role and approval status. The serving chat route uses local, grounded selection. Browser recovery and password management are implemented. Production mail setup, chart PDF/PNG export and a snapshot history picker remain open. [Authentication design](docs/architecture/auth-design.md) · [Frontend acceptance](docs/architecture/frontend-acceptance-19.4.md)

| Status | Capability and limit |
| --- | --- |
| Implemented and verified for the tested paths | Auth and session rotation, role-scoped administration, encrypted profiles and snapshots, calendar and birthplace entry, natal and Moon-only calculations, Dasha, bilingual grounded chat, astrologer review backend APIs, and bilingual frontend review workflows (verified in mocked Playwright suites across desktop/mobile viewports and live against Neon/FastAPI for user and two-practitioner workflows, with synthetic profiles/snapshots cleaned up). |
| Implemented with data and verification limitations | BS dates are bounded and exclude four disputed periods. Offline birthplace search covers Nepal, and historical timezone data has gaps. Unknown-time enclosures depend on the documented motion bound and numerical margin. Dasha lookup returns a complete one-cycle timeline, with conditional approximate-time results. Commit 15.5 completed saved-chart citation, review lifecycle, targeted accessibility, and synthetic account cleanup verification. Exact Neon branch identities for the disposable test databases remain unverified. |
| Implemented with operational limitations | Snapshot history uses UUIDs without a history picker. Some Nepali answers retain canonical English terms. Nine English passages are published under restricted demonstration rights. Publication checks use application queries plus least-privilege SQL role separation (`kundali_dev_app` remains `SELECT`-only on knowledge and approval tables; publication tooling uses a separate `kundali_dev_editorial` role, and row-level security remains disabled for table-level `SELECT`). Shared rate limits, recovery, delivery and production hosting remain open. |
| Experimental or evaluation-only | Versioned vectors, optional semantic ranking, Developer API embedding and generation pilots, and the Vertex embedding adapter. No production embedding build is recorded in the development verification. Live Vertex behaviour and real-world multilingual or safety performance remain unverified. |
| Planned | Tier 1 authoring (requires verified practitioner credentials, signed contribution-rights agreements, and separate editorial/display approval), retention enforcement, restore reconciliation and production hardening. Compatibility, divisional charts and Yoga detection remain later features. |

<details>
<summary>Planned workflow boundaries</summary>

- **Astrologer verification.** Commits 15.1–15.3 implement the `review_items` / `review_decisions` schema (`0008_astrologer_reviews`), privacy-minimised `ReviewEvidenceV1` projection, consent/cancellation/erasure lifecycle, lock ordering, FastAPI review endpoints (`/api/v1/reviews*`, `/api/v1/review/*`, `/api/v1/admin/reviews*`), `ChatResponse.reviewable_claim` chat-to-review contract bridge, astrologer terminal-queue visibility filtering, uniform `404` responses on cancelled practitioner review actions, and bilingual frontend review workspaces (`/user/assistant`, `/user/reviews`, `/astrologer`, `/admin`). Mocked Playwright suites cover all roles; user and two-practitioner flows have been verified live against the development backend and Neon. Commit 15.5 verified saved-chart Sun in Aries and Moon in Taurus interpretations with exact approved passages and citations, conflicting-placement abstention, administrator assignment release and reassignment, practitioner correction, user-visible outcome, and persisted privacy cleanup. After restart, cancelled practitioner detail, claim, release, and decide matched nonexistent review HTTP `404` responses. See [astrologer review architecture](docs/architecture/astrologer-review.md).
- **Knowledge operations.** Commit 15.4A implements transactional publication lifecycle services (`backend/app/services/knowledge_publication_service.py`) and persistent exact-text display approvals (`0009_knowledge_publication` / `knowledge_display_approvals`), verified against offline suites, all 6 native PostgreSQL tests across two disposable databases, and Neon development migration `0009_knowledge_publication` (preserving `31` users, `19` review items, `6` review decisions, `178` audit logs, `0` profiles/snapshots, and `0` corpus/approval rows). Commit 15.4B adds the separate optional `KUNDALI_EDITORIAL_DATABASE_URL` connection boundary (`scripts/load-dev-editorial-secrets.ps1` / `D:\DevSecrets\Kundali\editorial-db.dpapi`, fail-closed `503` without runtime/owner fallback), 15 authenticated `/api/v1/admin/knowledge/*` endpoints with unconditional atomic `require_display_approval=True` enforcement on `/publish` (no `allow_empty_display_approvals` HTTP bypass), forward-version locking after editorial withdrawal, mandatory rights-withdrawal cleanup, translated `knowledge:*` audit labels, and the bilingual `EN` / `नेपाली` lifecycle-aware **Knowledge library** workspace inside `/admin`. Commit 15.4B passed offline unit/integration/static checks, mocked Chromium (`1440`/`768`/`375`/`320`), live runtime-only (`503`) and editorial-enabled (`200`, `kundali_dev_app` + `kundali_dev_editorial` with verified TLS) Neon + Chrome verification (`0` rows across all 5 knowledge tables), and focused native PostgreSQL checks on `kundali_test_pub_guard` (`2 passed, 33 deselected in 176.58s`). Dropping the disposable test databases (`kundali_test_publication`, `kundali_test_publication_retry`, `kundali_test_pub_guard`) remains pending. See the 15.4C publication record for the initial nine approved passages. Tier 1 remains disabled (`tier IN (2, 3)`) until practitioner contribution-rights agreements and credential-bound approval workflows are implemented. See [knowledge ingestion](docs/architecture/knowledge-ingestion.md) and [database setup](docs/architecture/DATABASE_SETUP.md).
- **Transit alerts.** The bilingual frontend and subscription API support ingress, direct stations and retrograde stations. The upcoming search lists sign crossings. The bounded 16.6 hosted run verified checkpoint progress and shutdown. Transit email opt-in and one-shot delivery were verified with disposable PostgreSQL and mocked transport in 20.2B.3. External transit email, routine production operation and PWA push remain deferred. [Transit email verification scope](docs/architecture/transactional-email.md#opt-in-transit-email)
- **Privacy lifecycle.** Profile deletion removes its snapshots and purges associated review evidence. Commit 17.3 adds bilingual browser controls, a proposed retention plan and a recovery procedure. Commit 17.4 verified hosted development export and account erasure for three fresh synthetic accounts. All 498 pre-existing rows and the exact corpus and scheduler checkpoint matched. The only deltas were 18 audit events, two review traces and one redacted decision. Retention enforcement and verification of recoverable key backups remain open. [Hosted privacy verification](docs/architecture/privacy-live-verification-17.4.md)
- **Production hardening.** Validate secrets and recoverability, deployment isolation, ingress and quotas, monitoring, failure recovery and representative concurrency before drawing production conclusions.

</details>

[Product boundaries](PRODUCT.md) · [Database operations and limits](docs/architecture/DATABASE_SETUP.md)

> [!TIP]
> For a viva demonstration, follow one result from normalised inputs to a stored snapshot, then compare a supported fact question with an interpretation that abstains. [Calculation path](#08-astrological-calculation-engine) · [Grounding path](#09-ai-and-retrieval-augmented-architecture)

[Back to contents](#contents)

## 16 Source code navigation and glossary

| Start here | Follow the implementation |
| --- | --- |
| Product intent and ownership | [Agent rules](AGENTS.md), [product brief](PRODUCT.md), proposal in `docs/Kundali_Project_Plan.md` |
| Browser and visual design | [App routes](frontend/src/app), [components](frontend/src/components), [API client](frontend/src/lib/api), [visual specification](frontend/DESIGN.md) |
| Application and persistence | [FastAPI app](backend/app/main.py), [routers and schemas](backend/app/api), [services](backend/app/services), [database models](backend/app/db/models), [migration series](backend/migrations/versions), [review architecture](docs/architecture/astrologer-review.md) |
| Deterministic calculation | [Calculation code](backend/app/calc), [gazetteer](backend/app/geo), [calculation specification](docs/architecture/calc-engine.md) |
| Retrieval and reasoning | [Knowledge code](backend/app/knowledge), [AI modules](backend/app/ai), [chat service](backend/app/services/chat_service.py), [candidate manifests](docs/architecture/knowledge-candidates) |
| Verification and operations | [Backend tests](backend/tests), [browser tests](frontend/e2e), [operations scripts](scripts), [database runbook](docs/architecture/DATABASE_SETUP.md) |

| Term | Meaning |
| --- | --- |
| AD and BS | Gregorian civil dates and Bikram Sambat civil dates. The server derives the Gregorian equivalent before astronomical time conversion. |
| Ayanamsha | The configured offset convention used for sidereal longitudes. |
| Lagna, Rashi and house | Ascendant, zodiac sign and a chart sector. In the whole-sign convention each house occupies a sign, starting at the Lagna sign. |
| Nakshatra and Pada | A lunar mansion and one of its four equal quarters. |
| Rahu and Ketu | Ascending and descending lunar nodes. The calculation uses the selected mean or true node convention. |
| Vimshottari Dasha | Traditional timing scheme with Mahadasha, Antardasha and Pratyantardasha levels. |
| Fact, fingerprint and snapshot | A typed computed claim, a deterministic result identity and a stored encrypted result addressed by UUID, respectively. |
| BFF and RBAC | Backend-for-frontend and role-based access control. The BFF handles browser session cookies and the API authorises resource access. |
| RAG and grounding | Retrieval-augmented generation is the broader interpretation architecture. Grounding checks that a structured claim agrees with authorised evidence and applicable source rules. |
| Applicability and display approval | A typed rule linking a passage to one concept or fact, and permission to display the specific citation, language and content hash. |
| pgvector and embedding build | PostgreSQL vector extension and an explicitly versioned, compatible set of vectors. |
| DPAPI and Fernet | Windows account-bound secret protection for local credentials and authenticated symmetric encryption for application data. |

[Back to contents](#contents)

# Kundali development history

Read [current status and remaining work](../progress.md) before using a historical result. The [project plan](Kundali_Project_Plan.md) defines scope and the [product brief](../PRODUCT.md) describes the three audiences. A planned capability becomes part of this history when a commit or report documents work on it.

## Contents

- [Evidence and maintenance](#evidence-and-maintenance)
- [Foundations and identity](#foundations-and-identity)
- [Panels and chart data](#panels-and-chart-data)
- [Grounding and review](#grounding-and-review)
- [Calculation and academic integration](#calculation-and-academic-integration)
- [Assistant experiments and recovery](#assistant-experiments-and-recovery)
- [Assistant qualification and academic release](#assistant-qualification-and-academic-release)
- [V2 delivery and maintenance](#v2-delivery-and-maintenance)
- [Log maintenance history](#log-maintenance-history)

## Evidence and maintenance

The reconstruction covers all 414 commits reachable from `c18a820` on main, including merged work. Dates are Git author dates. Each pair of commit IDs marks the inclusive first and last rows of a group in `git log --reverse --format="%as %h %s" c18a820`. The groups partition that listing. Single IDs mark individual commits. See the [migration files](../backend/migrations/versions) for the schema sequence.

Tests and decisions below come from the linked records at the time of the work. A test added to Git establishes coverage intent only. Some early run totals, exact work dates before commits and unrecorded review judgments cannot be recovered. A local demonstration establishes only the stated scope. Experimental results, failed criteria, superseded behavior and outstanding decisions are identified within each entry.

Follow [Mandatory Development Logging](../AGENTS.md#mandatory-development-logging). Read recent entries and progress.md first. Append a dated task heading at the bottom with the objective, changes, decisions, actual checks and results, limitations, links and available existing commits. Include informative failures and blocked work. Add a contents link for each new section. Keep corrections dated and additive, omit private material and commit the entry with the change. Never guess the current commit ID or create a recursive logging task.

## Foundations and identity

### 2026-10-09 · Project setup and the calculation boundary

The plan put computation before interpretation. The monorepo paired a Python backend and uv locks with Next.js, React, Tailwind, English and Nepali resources and placeholder panels. Import Linter prohibited calculation code from importing AI. A PowerShell character fix made setup more portable. Environment probes and stubs existed, but no end-to-end result is established here.

`4bdbb20` through `ac77840` · [Project plan](Kundali_Project_Plan.md) · [ADR 0006](adr/0006-import-linter-boundary-calc-ai.md)

### 2026-10-10 · Reproducible birth charts

Timezone and Julian Day conversion, locked Swiss Ephemeris calls, ayanamsha, houses and nakshatras fed typed chart facts and a CLI. Regression fixtures covered planetary positions and determinism. Hamro Patro comparisons examined nodes and Lagna sensitivity. The team relabelled synthetic fixtures as snapshots of engine output, so they establish repeatability only. The merge also carried the AGPL licence.

`c6601d2` through `f3e3b63` · [Calculation engine](architecture/calc-engine.md) · [ADR 0005](adr/0005-default-conventions-and-hamro-patro-compat-preset.md)

### 2026-10-11 · Architecture decisions 0001–0007

The accepted records explain the monorepo, swisseph-ffi, D-drive tooling and hosted PostgreSQL with pgvector. Lahiri, mean nodes and whole signs remained defaults. A separate compatibility preset preserved comparison conventions. The agent instructions recorded 40 engine tests and scaffolding elsewhere. That status describes this point in time. Database setup guidance preceded integration.

`4df3347` through `8410ba3` · [ADR 0001](adr/0001-record-decisions.md) · [ADR 0002](adr/0002-swisseph-ffi-instead-of-pyswisseph.md) · [ADR 0003](adr/0003-hosted-postgres-instead-of-docker.md) · [ADR 0004](adr/0004-uv-for-python-tooling-and-d-drive-cache-redirection.md) · [ADR 0007](adr/0007-monorepo-layout.md)

### 2026-10-15 – 2026-10-31 · Testable security services

After an October 15 tooling addition, the backend tightened imports and added validated settings, injectable clocks, environment-aware mail, sliding-window limits, permissions, Argon2 and JWT helpers. Unit suites covered defaults, security and time. The limiter was in memory and the console mailer left delivery unresolved.

`60377ba` through `3776cc4` · [Auth design](architecture/auth-design.md)

### 2026-10-31 · Authentication storage

Migration 0001 defined accounts, practitioner profiles, refresh and reset records and audit history. Portable ORM types allowed isolated schema and constraint tests. The migration was explicitly unapplied at this checkpoint.

`1a78018` through `086414b` · [ADR 0008](adr/0008-auth-design.md)

### 2026-10-31 · Authentication and role enforcement

FastAPI dependencies and Pydantic schemas connected registration, login, refresh rotation, account and practitioner workflows, admin provisioning and audit events. Isolated API fixtures, a role matrix and security edge tests accompanied the merge. Later work tightened concurrent revocation and browser sessions.

`8b5b122` through `908a5f1` · [Auth design](architecture/auth-design.md)

## Panels and chart data

### 2026-11-23 – 2026-11-25 · From role placeholders to a user workspace

The panel reorganization separated User, Astrologer and Admin components. Product and surface briefs guided the first chart workspace. A follow-up fixed adaptive tables and mobile placement rows. Live chart computation was still separate.

`6f5f830` through `0519363` · [Product brief](../PRODUCT.md) · [Progress](../progress.md)

### 2026-11-25 · Frontend dependency fixes

Next.js and its lint configuration moved to 16.4.6. The lock also addressed Zod and typescript-eslint dependencies, including a minimatch advisory. The fixes merged together. V2-K.1 later superseded this version.

`658dbff` through `1aaa444` · [Progress](../progress.md) · [V2-K.1 security](architecture/v2-k1-security.md)

### 2026-11-25 · Private birth profiles

Mandatory Fernet configuration protected sensitive fields. Migration 0002, privacy-conscious auditing and authenticated create, read, update and delete routes fed profile management. Validation covered calendar choice, unknown time and timezone edge cases. The archive reports 154 unit and regression tests plus 74 integration passes for the API. BS resolution came later.

`24ec565` through `581f9cc` · [Progress](../progress.md)

### 2026-11-25 · Browser authentication

A Next.js backend for frontend handled refresh credentials while access state stayed in memory. Bilingual login and registration followed fixes for races between termination and profile loading. The original flows still lacked browser password recovery.

`3135666` through `25a7ba3` · [Auth design](architecture/auth-design.md) · [Progress](../progress.md)

### 2026-11-26 · Chart API and calculation hardening

Swiss locking, flags, provenance, rounding and sanitized errors were tightened before connecting the chart workspace. The server resolved owned profiles, rejected overrides and strengthened result identity. The November archive reports 49 focused checks and 258 backend passes, then 275 with the API layered in. Its pending integration note was superseded by the frontend commit. Persistent history followed.

`fae9971` through `375bf7e` · [Calculation engine](architecture/calc-engine.md) · [Progress](../progress.md)

### 2026-11-26 – 2026-11-27 · Three operational panels

The Vedic Observatory landing page and redesigned dashboard led into the profile workspace. Practitioner applications and an administrative management console completed the role-specific entry points. Review queues and quality dashboards came later. The November design standards preceded Celestial Heritage.

`7db5fb8` through `1f2e396` · [Product brief](../PRODUCT.md) · [Design standards](../frontend/DESIGN.md)

### 2026-11-27 · PostgreSQL and immutable chart evidence

Migration 0003 enabled pgvector and 0004 stored encrypted chart snapshots and deterministic facts. Transactional checks protected session and administrator invariants. The database guide records hosted integration and role boundaries. Later work added lifecycle recovery and erasure.

`248b8b8` through `3df3f67` · [Database setup](architecture/DATABASE_SETUP.md) · [Calculation engine](architecture/calc-engine.md)

### 2026-11-27 · Nepal dates, uncertain times and Dasha

Migration 0005 supported resolved Bikram Sambat profiles. Offline birthplace search and historical timezone handling supplied calculation inputs. Unknown times became a civil interval with uncertain results withheld. The Vimshottari engine derived facts and an interactive timeline from snapshots. Initial BS verification passed 97 backend and 23 frontend tests. The calendar evidence applies only to supported dates.

`fbb834e` through `39f3696` · [Calculation engine](architecture/calc-engine.md)

## Grounding and review

### 2026-11-28 · Versioned knowledge and retrieval

Migrations 0006–0007 separated the corpus from embedding builds. Metadata filters narrowed eligible passages before vector comparison. Multilingual intent evaluation and a Gemini embedding pilot tested retrieval. Keywords led at Recall@1 (.95 vs .90), while both methods reached 1.00 at Recall@5 on the pilot sample. Ranking quality alone could confer no publication rights.

`01b2a7a` through `d57a5a8` · [Knowledge ingestion](architecture/knowledge-ingestion.md) · [Knowledge embeddings](architecture/knowledge-embeddings.md) · [Knowledge retrieval evaluation](architecture/knowledge-retrieval-evaluation.md)

### 2026-11-28 – 2026-11-29 · First grounded Assistant

A validator checked structured claims against chart facts and passage evidence. Safety routing could stop generation before a provider call. Authenticated chat and bilingual UI exposed the results. The Gemini pilot matched seven expected dispositions with four acceptable selections. This small synthetic success covered bounded selection only.

`77d1c4b` through `8c53204` · [Grounding validator](architecture/grounding-validator.md) · [Gemini generation pilot](architecture/gemini-generation-pilot.md) · [Grounded chat API](architecture/grounded-chat-api.md)

### 2026-12-01 – 2026-12-02 · Practitioner review lifecycle

Migration 0008 linked review state to evidence. Permission checks and bounded API responses supported bilingual review workspaces. Six database checks passed in the recorded retry. Workflow verification left actual practitioner agreement unmeasured.

`20c494d` through `a5a664c` · [Astrologer review](architecture/astrologer-review.md)

### 2026-12-03 – 2026-12-04 · Editorial publication and integration

Migration 0009 introduced controlled publication. Admin tools separated bilingual review from release. The initial reviewed classical corpus supported a connected grounded review cycle after an integration fix. The shortlist and candidate reviews document source choices. Approval applied only to the selected material and purpose.

`d90b176` through `25c4dc9` · [Knowledge shortlist review 15.4c](architecture/knowledge-shortlist-review-15.4c.md) · [Knowledge candidate review 15.4c](architecture/knowledge-candidate-review-15.4c.md) · [Knowledge ingestion](architecture/knowledge-ingestion.md)

### 2026-12-04 – 2026-12-06 · Transits and scheduled alerts

Deterministic positions and ingress searches powered bounded read-only requests and natal overlays. Migrations 0010–0011 added subscriptions, notification storage and scheduling. Bilingual controls completed the in-app flow. An end-to-end lifecycle test followed. Opt-in email and Prototype scheduling received separate checks later.

`e8b7d33` through `1e917ee` · [Transit notification qualification](architecture/transit-notification-qualification.md)

### 2026-12-06 · Account privacy and erasure

An authenticated inventory and export made stored data inspectable. Migration 0012 and transactional erasure connected to a bilingual privacy workspace. Hosted lifecycle verification exercised export and deletion. Restoring older backups could reintroduce restricted data, addressed later through reconciliation.

`734493f` through `c0dc133` · [Privacy](architecture/privacy.md) · [Privacy live verification 17.4](architecture/privacy-live-verification-17.4.md)

### 2026-12-07 · Milestone 18 multilingual regression

A frozen intent and retrieval baseline exposed missed questions. Routing and safety fixes, ranking comparisons and evidence sufficiency checks raised exact intent matches from 158 to 249 of 284 and exact targets from 30 to 103 of 128. Some answerable requests still failed. These are benchmark results for this revision.

`fa0dff1` through `c4487f8` · [Milestone 18 final evaluation](architecture/milestone-18-final-evaluation.md) · [Retrieval ranking 18.3](architecture/retrieval-ranking-18.3.md) · [Evidence adequacy 18.3.1](architecture/evidence-adequacy-18.3.1.md)

### 2026-12-07 – 2026-12-08 · Accessibility and Celestial Heritage

The usability audit drove shared focus, typography, responsive and role-specific fixes. Celestial Heritage then reached the landing page, animated Saturn hero, chart workspace, Assistant and operational panels. Browser checks included narrow layouts and zoom. Automated coverage left real assistive technology and device review open.

`8c4fa60` through `05d07d7` · [Frontend acceptance 19.4](architecture/frontend-acceptance-19.4.md) · [Celestial heritage acceptance](architecture/celestial-heritage-acceptance.md) · [Celestial heritage operational workspaces](architecture/celestial-heritage-operational-workspaces.md)

### 2026-12-08 – 2026-12-09 · Password recovery, delivery and chart exports

Browser password flows gained controlled issuance and transactional mail. Migrations 0013–0014 supported mail and opt-in transit delivery. A live Resend probe arrived, but a tracking redirect exposed the dummy fragment to the redirect service. The operator deferred live recovery mail. Saved history, snapshot comparison, classical dignity and bilingual PNG and PDF chart exports passed through milestone acceptance. These were the predecessors of full reports.

`2d03a17` through `162b1d6` · [Controlled resend verification 20.2b.2](architecture/controlled-resend-verification-20.2b.2.md) · [Milestone 20.2 acceptance](architecture/milestone-20.2-acceptance.md) · [Planetary dignity](architecture/planetary-dignity.md)

## Calculation and academic integration

### 2026-12-09 · Enhanced chart conventions

A validation plan preceded Navamsa D9 and Dashamsa D10. The owner-scoped division route derived placements from snapshots under documented conventions. Boundary and uncertainty rules limited which results could be shown. Broader divisional coverage waited until V2-D.

`fe1f82e` through `6b3477c` · [Enhanced calculation specification](architecture/enhanced-calculation-specification.md) · [Divisional charts](architecture/divisional-charts.md)

### 2026-12-09 · Milan scoring behind an inactive interface

Source adjudication led to eight Maitreya8 components scored in half-points up to 36 traditional points. The service compared owned inputs in explicit roles. Tests exposed an invalid Yoni index just below 360 degrees in the pinned method. The service withheld affected results instead of extending the table. Contradictory lunar windows were rejected and incomplete totals suppressed. The bilingual workspace stayed inactive pending the local decision. Parallel work added Panchang limbs, shared civil spans and offline corpus fingerprints.

`7ba541e` through `f255355` · [Ashtakoota source adjudication](architecture/ashtakoota-source-adjudication.md) · [Ashtakoota maitreya methodology](architecture/ashtakoota-maitreya-methodology.md) · [Milan eligibility contract](architecture/milan-eligibility-contract.md)

### 2026-12-09 · Nepal Panchang research and solver

Matched aviation and almanac comparisons gave mixed support for the visible upper limb horizon. A bounded transition solver and inactive horizon adapter followed. A regression fix excluded thresholds outside the half-open span. National convention review and continuous transition certification remained open. Offline release checks also gained lineage verification.

`705c100` through `02a4491` · [Panchang convention validation](architecture/panchang-convention-validation.md) · [Panchang external review](architecture/panchang-external-review.md)

### 2026-12-09 – 2026-12-10 · Practitioner feedback

Personal decision statistics moved from the service into the practitioner panel. The scope limited practitioners to their own decisions. Counts described review activity and could not establish independent agreement.

`38c1571` through `78cdd71` · [Astrologer review](architecture/astrologer-review.md)

### 2026-12-10 · Compound questions and provider controls

The response planner split requests into bounded claims. Each explanation required reviewed evidence, with claim-level review and Admin approval controls. Offline hybrid retrieval, provider authorization and failover checks exercised bounded fallback. Qualification of an adapter did not enable general hosted generation.

`89b84ca` through `957ba9c` · [Provider gateway](architecture/provider-gateway.md) · [Safety and generation](architecture/safety-and-generation.md) · [Knowledge ingestion](architecture/knowledge-ingestion.md)

### 2026-12-10 · Saved chat, moderation and quality dashboards

Migrations 0015–0016 added owner-scoped conversations and consent-based reports. Admin dashboards used reproducible artifacts. Two exact nakshatra pada failures prompted engine 0.2.1, which passed all 1,229 comparable observations out of 1,241. Integrated acceptance also exposed a stale moderation readiness probe, subsequently corrected. The comparison set has finite coverage.

`b0fa90d` through `a7ee7c9` · [Saved conversations](architecture/saved-conversations.md) · [Assistant moderation](architecture/assistant-moderation.md) · [Calculation quality](architecture/calculation-quality.md) · [Integrated acceptance](architecture/integrated-acceptance.md)

### 2026-12-10 · Practitioner publishing and local academic activation

Migrations 0017–0018 separated authorship from controlled Tier 1 promotion. A timestamp fix normalized persisted evidence. The operator authorized the documented Milan scope and local scoring became available alongside an academic Panchang demonstration. A launcher and synthetic publication exercised the baseline. Table clearance and national Panchang review stayed outstanding.

`7ce8595` through `d4ee707` · [Practitioner contributions](architecture/practitioner-contributions.md) · [Practitioner promotion](architecture/practitioner-promotion.md) · [Ashtakoota maitreya methodology](architecture/ashtakoota-maitreya-methodology.md) · [Integrated acceptance deployment](architecture/integrated-acceptance-deployment.md)

### 2026-12-11 · Agreement and quality trends

Migrations 0019–0020 supported blinded practitioner agreement, quality observations, proactive intake and Admin trends. These supplied tools for evaluation. Synthetic decisions cannot substitute for independent reviewers.

`3166ba0` through `d6f926a` · [Product qualification](architecture/product-qualification.md) · [AI quality dashboard](architecture/ai-quality-dashboard.md)

## Assistant experiments and recovery

### 2026-12-11 · Multilingual routing and model pilots

Natural follow-ups, passage-ID binding and operation-specific routing accompanied a supervised launcher and revised account navigation. A hosted Groq pilot achieved 12/12 intents but only 1/4 preferred selections. Offline embedding and classifier work found no accepted residual targets. Local Qwen reached 4/12 intents with spans and 0/4 preferred passages. Neither result justified general model routing.

`2240558` through `3635135` · [Assistant final assessment](architecture/assistant-final-assessment.md) · [Local AI phase 1](architecture/local-ai-phase-1.md) · [Local AI phase 2](architecture/local-ai-phase-2.md) · [Generative foundation](architecture/generative-foundation.md)

### 2026-12-12 · Bilingual editorial expansion

Public explanations required current purpose approval. Connected tests covered Mercury and Jupiter then all 17 prepared pairs. The team separated project teaching notes from traditional claims, fixed sixth-house phrasing and added 19 foundation pairs. Local publication checks exercised exact citations across English, Nepali, Romanized and mixed input. Wider rights remained separate.

`d7df89f` through `4e2dfd0` · [Assistant phase 3](architecture/assistant-phase-3.md) · [Academic assistant acceptance](architecture/academic-assistant-acceptance.md) · [Foundation review](architecture/foundation-review.md)

### 2026-12-12 · Revocation and durable recovery

Publication metadata was aligned with the migrated ledger. Private API responses, session revocation and password changes across sessions were hardened. A restriction journal let isolated restores reconcile later lifecycle changes. Local recovery evidence supported supervised operation. Independent key custody and deployment recovery were still unresolved.

`97ca303` through `a744993` · [Operational release](architecture/operational-release.md) · [Durable recovery](architecture/durable-recovery.md)

### 2026-12-12 · Generation Phase 1 and corrective comparison

The owner declined stopping at deterministic lookup. Ordinary chat stayed isolated while a metered LangChain and LangGraph study tested unsaved bilingual explanations with visible caveats and fallback. Only two initial drafts passed preliminary checks. After diagnosing abstentions, a frozen comparison produced prose on eight of 16 primaries and six preliminary passes. Dasha and independent evaluation remained unresolved.

`5e57575` through `f6c93d2` · [Generative foundation](architecture/generative-foundation.md) · [Assistant final assessment](architecture/assistant-final-assessment.md)

### 2026-12-12 · Phase 2 interpretation evidence

Ketu opening balances, dignity, lunar strength and timing rules now required matching facts. The team prepared 127 bilingual pairs, replayed the matrix on 43 synthetic charts and recorded local publication and connected acceptance. Missing conditions still suppressed interpretations. Reuse outside the reviewed scope remained restricted.

`98460d1` through `c0236cf` · [Phase 2 corpus](architecture/phase2/README.md) · [Academic assistant acceptance](architecture/academic-assistant-acceptance.md)

### 2026-12-13 · Phase 3 personalized generation failed release checks

The UI placed explanations beside facts and sources. In a sealed Groq study 11 of 12 attempts decoded, yet nine failed strict local validation. A correction tied bilingual drafts to request evidence and sanitized diagnostics. Controlled offline formulations passed 18/18 claims and 12/12 responses. That verified the validator change only. Independent assessment stayed open.

`e05c50b` through `44b9357` · [Personalized live results](architecture/personalized-live-results.md) · [Personalized contract correction](architecture/personalized-contract-correction.md) · [Personalized review worksheet](architecture/personalized-review-worksheet.md)

### 2026-12-13 · Phases 4–6 chart tools and context

Bounded tools supplied chart summaries. Follow-ups used session state or revalidated saved turns and could identify compound parts. The reading planner assembled bilingual sections and prompts. Offline qualification documented individual capabilities and missing integrated evidence. Saved overviews still needed fresh checks before reuse.

`f02645d` through `8637968` · [Assistant chart tools](architecture/assistant-chart-tools.md) · [Assistant context](architecture/assistant-context.md) · [Assistant overviews](architecture/assistant-overviews.md)

### 2026-12-13 · Phases 7.1–7.3 connected evidence

Placement clauses and replay rejection were fixed before integrated testing. The owner lock now rechecked session family and Admin login. Connected checks covered 161 Assistant and 54 contribution cases plus encrypted restore. Expanded retrieval examined 326 approved revisions. Canonical serving remained in place because the comparison did not justify switching.

`072c715` through `b04661f` · [Assistant integrated qualification](architecture/assistant-integrated-qualification.md) · [Assistant connected qualification](architecture/assistant-connected-qualification.md) · [Expanded corpus retrieval](architecture/expanded-corpus-retrieval.md)

### 2026-12-13 – 2026-12-14 · Phase 7.4 live intent and generation

Mock dispatch preceded a frozen twelve-turn study with one-use authorization and metering. Groq recovered two unfamiliar evidence questions and one fact-only request, missed all three multi-operation requests and guessed a period level. Zero of six generation attempts qualified for automatic release. The study ended with hosted serving disabled.

`755cf2f` through `3dcda70` · [Assistant integrated transport](architecture/assistant-integrated-transport.md) · [Assistant integrated live](architecture/assistant-integrated-live.md)

### 2026-12-14 · Phase 7.5 deterministic acceptance

Offline planning tightened reading language, proposition checks and compound field resolution. A final fix prevented incomplete questions from establishing context. Connected acceptance closed the phase for a supervised academic demonstration. Protected review expiry and independent judgments still constrained release.

`68740d9` through `751bd00` · [Assistant release assessment](architecture/assistant-release-assessment.md) · [Assistant phase 7 closure](architecture/assistant-phase7-closure.md)

### 2026-12-14 · Unified academic rehearsal

The launcher refused busy starts, narrowed supervisor access and checked database identity. Synthetic practitioner evidence was isolated from academic chat. A single-session walkthrough passed connected local qualification with six excerpts. This installation predates the larger Prototype corpus and the V2-K disposable mode.

`d2ef38d` through `6eacff3` · [Unified acceptance](architecture/unified-acceptance.md) · [Academic demonstration](architecture/academic-demonstration.md)

## Assistant qualification and academic release

### 2026-12-15 · V2.0 baseline and interrupted V2.1 comparison

The deterministic turn graph was isolated from hosted imports. Frozen multilingual contracts and a guarded Gemini and Groq comparison established explicit stop conditions. Both candidates stopped during the second semantic family. Gemini supplied no assessable fifth plan and Groq rejected the eighth request during JSON validation. No paired ranking or serving decision could be inferred.

`9c88150` through `6e17a54` · [Assistant v2](architecture/assistant-v2.md) · [V2.1 results](architecture/assistant-v21-results.md)

### 2026-12-15 · V2.1R development and confirmation

Stage B separated semantic diagnostics from presentation and tightened prediction screening. Neither candidate met prerequisites. Reported outside review lacked recorded votes. After offline career, timing and Dasha corrections, targeted Stage C still missed first-attempt criteria. The owner marked two Gemini and eight Groq finals as preserving meaning after prior exposure. Independent assessment remained unjudged. Draft removal was recorded.

`cfd2c5b` through `42dc5ec` · [V2.1R results](architecture/assistant-v21r-results.md) · [V2.1R closure](architecture/assistant-v21r-closure.md) · [V2.1RC results](architecture/assistant-v21rc-results.md)

### 2026-12-15 – 2026-12-17 · V2.1I executable capabilities

Offline execution tests progressed to internal request validation and release-lock checks for compound answers. Independent constraints recognized 32 of 34 cases. Admitted requests produced 45/45 expected chart artifacts, but only 43/46 requested items were supplied overall. Unsupported phrasing and Yoga scope limited coverage.

`251a083` through `a418559` · [V2.1I](architecture/assistant-v21i.md) · [V2.1I.1](architecture/assistant-v21i1.md)

### 2026-12-17 · V2.1H and P fallback studies

The team froze a comparison and rehearsed custody offline, then tested confirmation of placement proposals. Local cues resolved all five potential P-L fallback cases. Three could proceed after confirmation and two needed clarification. The coverage rule stopped hosted dispatch before any call.

`0e43e76` through `25fd395` · [V2.1H](architecture/assistant-v21h.md) · [V2.1P](architecture/assistant-v21p.md) · [V2.1PL](architecture/assistant-v21pl.md)

### 2026-12-17 · V2.1U interactive Prototype

The academic workspace integrated deterministic choices, natural chart questions and conversational replies bound to verified results. A Chromium check caught Stop resubmitting a cancelled draft as Send. Separate buttons and event cancellation fixed it. The team recorded 220 Python and 12 frontend passes. Manual screen-reader review remained open.

`e541806` through `4d9c6b7` · [V2.1U](architecture/assistant-v21u.md) · [V2.1U.1](architecture/assistant-v21u1.md)

### 2026-12-18 · V2.1K topic evidence and candidates

Approved house and ruler passages grounded topic readings. Offline ingestion checked 24 proposed bilingual pairs. Colour lessons were separated from personal predictions and the review packet refined. Candidates stayed unpublished pending human, scope and rights decisions.

`f954197` through `cbc81df` · [V2.1K](architecture/assistant-v21k.md) · [V2.1K.1](architecture/assistant-v21k1/README.md) · [V2.1K.2](architecture/assistant-v21k2/README.md)

### 2026-12-18 · V2.1E conversational baseline

A frozen 60-turn application evaluation found 17 complete first responses and four more useful partial steps. Of 39 misses, 34 involved failure to map language to an action. The sample motivated routing research and cannot estimate traffic-wide accuracy.

`33d2d3b` through `bd59381` · [V2.1E](architecture/assistant-v21e/README.md)

### 2026-12-18 · V2.1S semantic gains missed the live threshold

Ideal offline proposals raised complete results from 5/24 to 19/24. The one-use Groq run reached 12/24. Only 10/19 proposals preserved meaning against a minimum of 16. The team kept hosting disabled and examined context recovery and alternative contracts offline.

`ec92c74` through `41f5c8f` · [V2.1S](architecture/assistant-v21s/README.md) · [V2.1SL](architecture/assistant-v21sl.md) · [V2.1S.1](architecture/assistant-v21s1.md)

### 2026-12-19 · V2.1S.1–S.3 transport recovery and semantic loss

HTTP 400 stopped the first paired run after two requests with no complete pair. Two flat transport probes then succeeded. Both revised study arms passed all 11 wire checks, yet canonical fidelity was only 4/11 and 3/11. Neither reached 9/11 or justified preference.

`2833742` through `c3b79d0` · [V2.1S.1-L](architecture/assistant-v21s1l.md) · [V2.1S.2](architecture/assistant-v21s2.md) · [V2.1S.3](architecture/assistant-v21s3.md)

### 2026-12-19 · V2.1T context and Dasha choices

Verified focus and conversational Dasha choices improved local resolution. The frozen router matched 28/30 decisions. A later live fallback abstained unnecessarily and left the next reference unresolved. The context rule stopped T.2-L before row three. Hosted Dasha selection remained untested. Local confirmation was preferred.

`6848b97` through `50db146` · [V2.1T](architecture/assistant-v21t/README.md) · [V2.1T.1](architecture/assistant-v21t1.md) · [V2.1T.2](architecture/assistant-v21t2.md)

### 2026-12-19 · V2.1K.3 Prototype coverage

The Prototype gained access to 332 approved revisions across 163 distinct bilingual targets. Local confirmation recovered eight of eight sole operations in endpoint tests. The report records 305 focused Python and 12 client passes. Topic completeness varied by chart and the 24 proposed pairs remained at human review.

`8cfd477` · [V2.1K.3](architecture/assistant-v21k3.md)

### 2026-12-19 · Mixed Milan evidence and natal Yogas

Milan qualification covered timed and civil-window inputs, role-bound snapshots, bilingual components and withholding unstable totals. The team isolated hosted selector serialization from deterministic serving and added two source-backed D1 Yogas. Controlled engineering checks left practitioner review and table rights open.

`947a368` through `30d0ba4` · [Milan qualification](architecture/milan-qualification.md) · [Natal yoga](architecture/natal-yoga.md)

### 2026-12-19 · Thirteen-feature academic qualification

A scoring fix preserved dignity evidence and isolated quality reports. The supervised Prototype covered the 13 planned features. Calculation checks reported 1,241 observations with no failures. A separate scheduled in-app transit exercise verified bounded delivery. TLS email remained outside that run.

`6465f71` through `3418e9e` · [Product qualification](architecture/product-qualification.md) · [Transit notification qualification](architecture/transit-notification-qualification.md)

### 2026-12-19 – 2026-12-20 · Composition experiment closed without wording gains

Mock composition restricted choices to evidence-bound wording. Groq then retained all ten original claims. Eight reconstructed responses were byte-identical to deterministic output and median request time rose by 1.24 seconds. Integrity passed, wording improvement failed and deterministic rendering remained the recommendation.

`a70ea73` through `1e0490a` · [Grounded composition](architecture/grounded-composition.md) · [Grounded composition results](architecture/grounded-composition-results.md)

### 2026-12-20 · Academic release candidate

The candidate report and owner checklist turned the qualification evidence into session requirements. Ignore rules covered local agent and scratch paths. The candidate was limited to supervised synthetic use. Formal human decisions remained unresolved.

`b14ef3a` through `a15e3a5` · [Academic candidate](architecture/academic-candidate.md) · [Academic owner checklist](architecture/academic-owner-checklist.md)

### 2026-12-21 · Milan summaries and hosted comparison

Deterministic English and Nepali summaries explained verified scores and unavailable Kootas. Three of six hosted drafts failed checks. The UI retained deterministic wording and omitted unsupported totals. The experiment supplied no independent practitioner clearance.

`8ebdaab` through `6eed69a` · [Milan summary](architecture/milan-summary.md) · [Milan hosted evaluation](architecture/milan-hosted-evaluation.md)

### 2026-12-21 · Supervised release preparation

The owner reported personal testing and informal feedback. The release record tied supervised synthetic sessions in Nepal to application revision `6eed69a`, the existing 332 approvals and per-session authorization. Formal reviewer decisions and practitioner acceptance remained unconfirmed. The checklist and private confirmation form preserve that distinction.

`439c0bc` · [Academic release](architecture/academic-release.md) · [Academic review confirmation](architecture/academic-review-confirmation.md)

## V2 delivery and maintenance

### 2026-12-21 · V2-A · Bilingual reports

The V2 roadmap began with Kundali and Milan PDFs derived from verified snapshots. Five synthetic exports yielded 16 inspected pages. Timed Milan scored 18.5/36 while uncertain Yoni and Gana suppressed the total. Focused checks passed 169 backend and 44 frontend tests. Image-only pages limited text access until V2-K.

`8af59aa` · [V2 roadmap](architecture/v2-roadmap.md) · [Reports](architecture/v2-a-reports.md)

### 2026-12-22 · V2-B · Interactive calendar

The bilingual AD and BS month view combined daily Panchang, transit events and optional natal overlays. The team checked responsive layouts and zoom, passed 133 backend and 29 frontend tests and built 30 pages. The calendar retained the academic calculation conventions pending specialist review.

`5864d81` · [Calendar](architecture/v2-b-calendar.md)

### 2026-12-22 · V2-C · Natal formations and Manglik

D1 expanded to eight Yoga tests. Kundali and Milan showed the Kerala five-house Lagna-based Mars check separately, without cancellation analysis or a change to Ashtakoota scoring. All 161 focused Python cases passed, including angular pairs and missing Lagna. Independent interpretation review remained open.

`6f401f7` · [Natal](architecture/v2-c-natal.md)

### 2026-12-22 · V2-D · Additional divisions

D2, D3, D7 and D12 joined D9 and D10 in the workspace and report. Boundary checks covered 288 new bins, wrap and uncertain intervals. The team recorded 118 backend and 38 frontend passes. Practitioner and bilingual assessment remained pending.

`c91a471` · [Divisions](architecture/v2-d-divisions.md)

### 2026-12-23 · V2-E · Contextual Assistant

Temporary conversations bound questions to divisions, natal evidence, ordered Milan roles, a calendar day or a transit event. Saved chat kept its existing scope. Stale and cross-account checks accompanied four input styles, 340 backend and 44 frontend passes. The inventory counted 332 eligible revisions without extending approval.

`f1258f0` · [Assistant](architecture/v2-e-assistant.md)

### 2026-12-23 · V2-F · Subscription access

Migration 0021 introduced synthetic Free and Plus membership, expiry, cancellation, grants and Admin history. The server enforced access independently of displayed controls. A connected browser exercise and 80 backend and 26 frontend passes covered membership. Professional stayed deferred. The separate academic Prototype could remain on 0020.

`de02361` · [Subscriptions](architecture/v2-f-subscriptions.md)

### 2026-12-23 · V2-G · Sandbox billing

Migration 0022 added verified orders, idempotent 30-day Plus periods, manual renewals, non-fiscal receipts and Admin reconciliation. Mock checkout and 26 frontend regressions passed. eSewa sandbox connections timed out and Khalti merchant access was unavailable. Provider contracts and settlement remained unverified. No money moved.

`2161d47` through `a3c2142` · [Billing](architecture/v2-g-billing.md)

### 2026-12-23 · V2-H · Consultation scheduling

Migration 0023 supported moderated listings, discovery, reservations, scoped chart consent, history and in-app notices across all panels. The combined run passed 25 cases including stale approvals, withdrawal and ownership checks. Consultation payments, practitioner payouts and external messaging stayed outside the demonstration.

`0b741e4` through `26d284f` · [Marketplace](architecture/v2-h-marketplace.md)

### 2026-12-23 · V2-I · Business analytics

Admin reporting and practitioner-only appointment insights used Nepal reporting dates and retained records on 0023. Independent fixture counts matched Chromium and the bounded Admin CSV. Duplicate verification left gross at 89,700 synthetic paisa. There was no tracking or schema addition. These figures describe test activity only.

`cd4f9b5` · [Analytics](architecture/v2-i-analytics.md)

### 2026-12-23 · V2-J · Referrals, promotions and support

Migration 0024 added registration attribution, reserved discounts, private support, notices and campaign reporting. Upgrade and downgrade passed. Three verification calls yielded one receipt and contention produced one final-slot winner. A discounted mock order totalled NPR 254.15. Export and erasure were exercised. The separate analytics rerun waited until K.

`e3f1703` through `cb2c4df` · [Growth support](architecture/v2-j-growth-support.md)

### 2026-12-23 · V2-K · Unified Windows demonstration

A fresh disposable fixture brought all three panels together through 0024_growth. The walkthrough linked a referred purchase, consultation, consent withdrawal, support and analytics. Offline storage was limited to public fallback assets. Searchable bilingual PDF layers superseded image-only exports. An encrypted sibling restore passed. The broad backend run had 3,124 passes and 66 opt-in skips. Separate fixtures cleared the deferred analytics regression and all 159 frontend tests passed. Legacy skips and independent accessibility work remained open.

`01e9b8e` through `fbc44e3` · [Unified v2 demonstration](architecture/unified-v2-demonstration.md) · [Release qualification](architecture/v2-k-release-qualification.md)

### 2026-12-24 · V2-K.1 · Frontend security maintenance

Next.js and eslint-config-next moved from 16.4.6 to 16.5.3. The lock corrected semver and optional dependency resolution. Report tests now sign out before switching identities. Offline tests wait for a failed network probe. Application, worker and schema behavior stayed unchanged. Both recorded npm audits returned zero findings. All 159 frontend tests passed without skips, lint and TypeScript passed and the build produced 31 pages. Connected operation, four PDF extractions and encrypted restore passed. Both PWA tests passed three consecutive runs. The full backend suite and historical approvals were outside this rerun.

`c18a820` · [V2-K.1 security](architecture/v2-k1-security.md) · [Release checklist](architecture/v2-k-release-checklist.md)

**Release boundary at V2-K.1.** Supervised synthetic use requires a private workstation and the documented session controls. The private pilot is on hold and commercial release is blocked. Outstanding work includes independent security assessment, lint tooling migration, device and screen-reader testing, tagged PDFs, English and Nepali review, practitioner decisions, Panchang conventions, Milan table rights and knowledge redistribution. Providers, merchant onboarding, tax, refunds, privacy retention, recovery custody and production operations require separate decisions. The [release checklist](architecture/v2-k-release-checklist.md) tracks these dependencies. The disposable demonstration leaves the academic Prototype and its historical 332 approvals separate.

## Log maintenance history

### 2026-12-24 · Establish the permanent development log

Reconstructed the main history through `c18a820` and added mandatory append-only logging to [AGENTS.md](../AGENTS.md). Linked the log from the [README](../README.md) and updated [progress.md](../progress.md) to separate V2-K.1 from the earlier V2-K assessment. The historical record uses inclusive groups so readers can find intervening commits without reproducing every subject.

Documentation checks accounted for all 414 commits in order, resolved the cited commits and local links, checked the migration sequence and V2 coverage, and confirmed that the previous agent rules were preserved. Review of added text found no private data or protected responses. Historical runtime tests were not repeated. No application changes, database access, service launches, inference, knowledge decisions or V3 work were part of this audit.

### 2026-12-24 · Redesign the GitHub README

Starting at `f5a4167`, rebuilt [the README](../README.md) around the integrated V2 walkthrough, three roles, calculation and review boundaries, business simulation, mobile views, architecture and dated release evidence. Kept the historical Prototype separate. The V2-K.1 decision at `c18a820` stands.

Reused the approved bilingual social card. Added a local technology strip and eleven individually inspected lossless WebP crops in [README media](media/readme). The owner authorized privacy-safe synthetic crops only. Sources were the integrated landing smoke check, R5 dashboard, Milan summary, V2-B calendar, V2-D chart, V2.1-U.1 welcome screen, V2-F plan comparison, V2-H directory and V2-K.1 insights and analytics. Originals, identifiers, birth inputs and conversations remain outside Git. Earlier interface recordings lack clearance for a current walkthrough. Saturn footage is decorative. No video was published.

Local Chromium previews at 320, 390 and 1024 CSS pixels covered light and dark layouts, with no page overflow on opening details. All 13 images decoded with alt text. Checked 59 links, local targets and anchors, rendered Mermaid, reviewed the diff and checked the launcher examples against the script and runbook. New media totals 501,845 bytes. GitHub rendering requires a post-push check. No application tests, database access, service runs, inference, approval changes or V3 work. Physical device and screen-reader checks remain open.

### 2026-12-24 · Verify published README

After pushing `f122faf`, inspected the rendered GitHub repository in Chromium. All 13 images loaded with alternative text, five expandable sections opened, the decoded navigation targets resolved and the GitHub Mermaid frame rendered the architecture. The full-page capture missed the offscreen frame, so a separate viewport capture verified it. Previews remain local on D:. The preceding 501,845-byte figure measures working files. Git line-ending normalization reduces the SVG by one byte, giving 501,844 committed media bytes per `git ls-tree -rl`. No runtime or release status changed.

### 2026-12-24 · Correct the README hero

The showcase at `f122faf` used the earlier social card. Following owner feedback after `2162990`, replaced it in [README](../README.md) with the current [public hero](media/readme/hero.webp) and updated the alt text. The older local build timed out. Captured the public V2-K.1 frontend in Chromium with reduced motion, using the sage and Saturn poster. The page, hero, English copy and landing CSS matched current sources after line-ending normalization. The 1440 × 678 WebP is 143,514 bytes and contains only public content.

Inspected the capture and checked local README rendering at 320, 390 and 1024 pixels across light and dark themes. All 13 images and navigation targets resolved without page overflow. The temporary frontend stopped. No backend, database, application changes or runtime regression tests. GitHub displays a still image.

### 2026-12-24 · Refresh the public landing page through V2-K.1

Started on main at 7e3ceb0, the README hero correction after 2162990. Preserved the header, cinematic opening, interactive chart, Navagraha, method and timing demos. Added [bilingual editorial sections](../frontend/src/components/landing/WorkspaceTour.tsx) for seven chart views, eight natal Yoga checks, separate Manglik, Milan, calendar and transit overlays, synthetic appointments, illustrative memberships, reports and installation. Updated the Assistant, review, FAQ and social descriptions in both landing dictionaries. See [design](../frontend/DESIGN.md), landing.css, page.tsx and progress.md.

Five lazy WebPs in frontend/public/previews match the synthetic chart, Milan, calendar, marketplace and Nepali mobile images in docs/media/readme byte for byte (220,970 bytes). Originals keep their captured language. The expandable 20.5/36 example transcribes the approximate-time screenshot and reuses the bilingual Milan explanations. No new calculations. Catalogue defaults describe the demo only. No commerce controls, database, backend, deployment, inference or service worker changes.

All 159 frontend tests passed with zero skips. ESLint on src and e2e, targeted final lint, standalone TypeScript and the production build (31 static pages) passed. Initial capture blocked the session refresh request, and concurrent browser runs timed out on navigation. Repeated with the logged-out refresh stub and serial Chromium checks. [Landing regression](../frontend/e2e/landing-browser.test.mjs) passed English and Nepali at 1440, 1280, 820, 768, 390 and 320 px. All 12 reduced-motion header and hero PNG pairs were byte-identical. Verified anchors, preview decoding, routes, language switch, keyboard demos, Milan focus, Saturn playback and fallback. No final console or request errors, horizontal page overflow or targeted axe violations at 1440 and 320. Observed initial Nepali layout shifts below 0.001. Local captures and comparisons are under D:/DevCache/Kundali/landing-v2. Loopback server stopped.

Chromium emulation only. No physical device, screen reader, independent language or practitioner review, authenticated workflows, backend tests or public deployment. Existing academic and commercial restrictions remain.

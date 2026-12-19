# Unified academic acceptance · Phase 8.2A

> Historical six-excerpt installation. For the current 332-revision session see the
> [qualification matrix](product-qualification.md) and [walkthrough](academic-demonstration.md).

14 December 2026 · [Run the demonstration](academic-demonstration.md) · [Build and rights record](academic-release.md)

**Connected local qualification passed for the supervised Nepal demonstration.** Starting revision `f5cfd14f2216cce3a6975d22857bbda3ca7ea75f`. Signed runtime revision `31eb4407ae624c86d821616ea1cf204ff260d78c`. The installation is retained, stopped and restricted to the provisioning account.

## Installation

| Item | Verified value |
| --- | --- |
| Web and FastAPI | [Login](http://127.0.0.1:3200/login) · loopback API port 8425 |
| PostgreSQL | 18.4 · 127.0.0.1 port 56606 · system identifier `7719176848791030580` |
| Database | `kundali_tier1_unified` · OID 16388 · Alembic `0020_quality_observations` |
| Custody | `D:\DevCache\Kundali\academic-demo-unified` · restricted Windows ACL, local CA, CurrentUser DPAPI |
| Runtime | `kundali_dev_app`, separate `kundali_dev_editorial`, no runtime insertion into knowledge chunks |
| Retrieval | Deterministic keyword ranking. pgvector 0.8.7 installed for schema compatibility, zero stored vectors |

Reused the integrated provisioning procedure with a fresh loopback cluster, one application database, new keys and five fresh accounts. Applied the migration chain, base grants and eleven grant scripts. Verified process, path, port, TLS 1.3, SCRAM with required channel binding, rejection of plaintext and hostname mismatch, and positive and negative grants. The initial synthetic email prefix failed the candidate view. Corrected only the new accounts to `tier1-viva-` and confirmed eligibility without relaxing the view. Both fictional Astrologer profiles are approved fixtures. Neither represents a real credential.

An occupied web socket produced a port-specific error, left its listener bound and did not start PostgreSQL. The launcher now forwards readiness output from the hidden supervisor. FastAPI health and Next login returned 200. The read-only checker rejected a mismatched OID and accepted the correct one. Two start/stop cycles completed through the PowerShell launcher. Port closure and clean PostgreSQL shutdown were verified. Restart preserved the profiles, saved turns, preferences, six approvals and retired promotion.

Each browser sign-in used the newly protected account map in memory. All five actual Password commands decrypted the correct DPAPI-backed entry and printed the matching email without the password. The test substituted an in-memory destination for the system clipboard. Automatic approval review blocked the combined live clipboard check and duplicate-start probe, and also rejected the separate duplicate-start probe. The review supplied only “blocked by policy”. No live clipboard round trip or second live supervisor test is claimed. The unrelated-listener conflict test and mocked live PID refusal passed. No provisioned credential was found in the five provisioning and service logs.

## Approved evidence

Only the three specified English and Nepali pairs were reproduced. The [existing edition assessment](academic-assistant-acceptance.md), operator permission and original records cover this controlled use. Verified archived artifact and source manifest hashes, bibliographic attribution, licensed adaptations, Nepal scope, use permissions, clearance, publication, active approval identity, purpose, typed applicability, locator and UTF-8 SHA-256. Compared permitted uses as a set. No additional translation or new human assessment was made.

| Interpretation | Original source stem, version 1 | Locator | New key |
| --- | --- | --- | --- |
| Mercury symbolism | kundali-jataka-symbolism | Bṛhat Jātaka, Iyer 1885, II.1 p. 14 | mercury-symbolism |
| Moon in Aries | kundali-phase2-placements | Bṛhat Jātaka, Iyer 1885, XVII.1 p. 161 | moon-aries |
| Moon in Ashwini | kundali-samhita-packet | Bṛhat Saṃhitā, Iyer 1884–85, Part II LIV (101), verse 1 p. 235 and note p. 238 | ashwini-natal-motifs |

Each original citation uses `<stem>-<language>@1/<key>@1`. Each demo citation uses `viva-<key>-<language>@1/<key>@1`, with language en or ne. The six single-chunk manifests preserve original attribution, locators and exact passage bytes. The Admin API validated safety and conflicts, imported each excerpt, recorded rights clearance, editorial acceptance and exact display approval for its explanation target, then published. Each demo approval has a new UUID. Its review reference records the corresponding original approval and limited reproduction authority.

The operator-only mapping at `D:\DevCache\Kundali\unified-82\approvals.json` records both identities, citations, digests, locators and new manifest hashes. File SHA-256 is `846174dc1bf9b0e6ca305ca210193bb6c9da53d63dc9936b1e5dda108ac9ec8f`. Keep it local. No source exports, private approval records or credentials belong in Git.

## Connected evidence

Chromium used the real Next dev server, authentication BFF, FastAPI and PostgreSQL. No responses were substituted. The local verification harnesses are retained under `D:\DevCache\Kundali\unified-82`. These are operator evidence, not startup prerequisites. Do not replay provisioning or write tests over the presentation state.

- **Desktop English 1440 px and emulated mobile Nepali 390 px** passed after restart. Each calculated the exact Kathmandu reference through the User interface. Verified Lahiri, Whole Sign, 365.25 days, Sagittarius rising, Moon in Aries house 5 Ashwini Pada 1, Venus in Scorpio house 12 and neutral dignity. Both SVG layouts rendered. Changed MD, expanded AD and counted nine PD entries.
- **Assistant** matched Mercury and both Moon citation IDs and exact passage hashes in each language, with matching typed Moon targets. Expanded evidence, followed Moon to its star, showed the birth overview, distinguished ambiguous Dasha from unavailable D60, checked consent gating and reopened the saved pair after reload without horizontal overflow. Some follow-ups used English input in Nepali mode.
- **Panels** used real logins and browser-originated authenticated API calls for workflow mutations. Checked User denials for Admin and practitioner queues, Reviewer denial for Admin, independent queue access, all five active roles, rendered User management and Knowledge library and the six enabled sources. A review without consent failed. With consent the synthetic practitioner claimed and decided it. Admin could not claim it.
- **Synthetic promotion** used a fictional Venus note. The author submitted and granted permission, Admin accepted, the same Admin received 409 on authorization and Editor separately authorized, published and withdrew it. During publication a Venus explanation stayed unavailable and Mercury retained its approved citation. The unified retrieval gate excludes Tier 1 from search and citation revalidation while allowing isolated promotion exercises. Only the six editorial revisions remain active.
- **Other workflows** rendered Milan, Panchang and Transits. Authenticated requests returned eight Milan components, Kathmandu Panchang for 11 December 2026, nine transit positions and nine overlay positions. A Jupiter ingress opt-in persisted with email off. No delivery was triggered. A retained browser bearer returned 401 during one long combined run. Fresh sign-ins passed the role and promotion checks. No auth relaxation or injected response was used.
- **Limits** include dev logo sizing and loading warnings, reduced motion notices and occasional slow filesystem warnings. No physical handset, clean install, independent human qualification or production HTTPS acceptance. Ordinary model routing, hosted demo dispatch, vector serving, quality telemetry, live mail, scheduled notifications and push remained off. The hosted cases endpoint returned 404.

## Preservation and closeout

Before and after, each existing cluster ran alone for inspection with default read-only transactions, restricted runtime credentials, verified local CA, SCRAM and a repeatable-read read-only transaction. No existing application records were written. Compared database identity, role counts and aggregate counts and hashes of profiles, snapshots, conversations, turns, practitioner profiles, sources, chunks, display approvals and Tier 1 publications. The editorial comparison also matched the frozen 20 releases, 163 pairs and 326 active approval identities, purposes, locators and passage hashes. Both shut down cleanly.

| Matched before and after | SHA-256 of local inventory |
| --- | --- |
| Original integrated | `9ca27ebc2ab37e751760ff9e329842261861d5767e69c4feb7375c8f87af8370` |
| Nepal editorial | `999424c2c2fa4374f37dff2f71c05add5e34ff5f006bc0b8712914dc4adb7d70` |

**Focused checks.** Twelve launcher tests and 67 backend tests across scope, contributions and publication packet controls passed. Ruff checks and formatting, targeted mypy, Next production build (30 pages) and standalone TypeScript passed using installed dependencies. No package changes.

**Eventual disposal requires separate operator approval.** Stop the unified launcher, verify the exact directory and system identifier above, confirm the database is shut down and all three ports are closed. Check for redirection and any retention obligations. Approve and record destruction of this installation, its keys, logs, local verification material and any authorized copies together. Preserve the shared pgvector overlay and both original installations. Keep the blocked Phase 7.5B cleanup separate.

[Operator boundaries](academic-release.md#operator-actions-still-outstanding) remain unchanged. Historical review ends 19 December 2026 at 23:59 Nepal time and Phase 7.4B ends 21 December 2026 at 20:00 Nepal time. Follow the [existing expiry procedure](assistant-release-assessment.md#protected-assessment-and-operator-expiry). No extensions, early deletion or ledger reopening. Public hosting, redistribution, external processing, real promotion, independent language and practitioner evaluation, production security and recovery remain outside this approval.

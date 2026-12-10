# Controlled review-to-knowledge promotion

The practitioner workspace can open a blank standalone contribution from a completed review the practitioner verified or returned for correction. Admin Knowledge lists accepted revisions and shows promotion eligibility for the exact selected revision. Tier 1 has no serving path. This milestone adds no migration, grants, publication settings or release writes.

## Review handoff

The owner sends `POST /api/v1/astrologer/knowledge-contributions/from-review` with the review ID in the request body, new contribution content and an explicit standalone authorship confirmation. The server rechecks current authoring permission, ownership of the completed review decision, its credential epoch, active consent, intact evidence, chart presence where applicable and exact current display approval for any cited passage. It takes the shared knowledge lifecycle lock, the practitioner account lock and the review lock in that order. Foreign review IDs receive the same response as unknown IDs.

The editor starts blank and stores only the same standalone text and typed applicability used for ordinary drafts. It copies no chart, reading, review note, source passage or identifier into the contribution. The server also rejects direct copying of compared review text at the handoff. This limited comparison and the author's confirmation leave paraphrase, originality and privacy assessment to independent editorial review. The review ID stays in the request and transient workspace state. Review withdrawal, evidence purging, source retirement and submitter erasure prevent later use of that review as a starting point. A previously created independent draft has no retained review material or link to reconcile. If editors discover private or copied material, withdraw the contribution and handle the privacy incident through the existing account and editorial processes.

## Qualification and independent gates

`GET /api/v1/admin/knowledge/contributions/accepted` lists accepted candidates. `GET /api/v1/admin/knowledge/contributions/accepted/{id}/revisions/{revision}` returns the exact candidate, its private promotion binding, release status and specific blockers. Both routes require the existing publication permission and return `Cache-Control: no-store`. Inspection checks the active editor, current accepted revision, recalculated digest, language, applicability, original declaration, approval epoch and current attribution standing. An erased editor loses the identity needed to demonstrate independent acceptance. Withdrawal excludes the candidate. Contributor erasure removes its records. A reserved source lineage blocks a duplicate release, including a withdrawn lineage.

The proposed `PublicationPermission` record binds the contributor's independent grant of reproduction, redistribution and adaptation rights to the exact contribution, revision, digest, language, applicability and credentialed attribution. It carries a terms version, evidence reference, audience, jurisdictions, grant time and expiration or withdrawal. A separate `PublicationAuthorization` record attests to the applicable scope of that grant and binds the same exact revision, grant reference and scope to an authorized operator, time and revocation state. Neither model is accepted from a request. Production has no repository for approved grants or independent authorizations. Synthetic fixtures exercise the shape and binding checks while Tier 1 lifecycle qualification continues to block release. Original authorship, restricted processing and conditional credit consent remain in `academic-contribution-v1` and preserve contributor ownership.

| Gate | Meaning |
| --- | --- |
| Practitioner review | Verifies or corrects one submitted reading within its consent scope. |
| Authorship and rights declaration | Records a newly authored passage, academic processing permission and conditional consent to credit. |
| Candidate acceptance | Records an independent decision on that exact standalone revision. |
| Promotion eligibility | Checks the exact binding, current credential and attribution, independent acceptance, grant scope and authorization. |
| Rights clearance | Supplies accountable evidence of rights for the proposed source release. |
| Passage editorial approval | Records a separate corpus decision on the exact chunk. |
| Display approval | Binds publication provenance and display permission to the exact citation, text digest, language and version. |
| Explanation-purpose attestation | Records an independent semantic review for use as a general explanation. |
| Explicit publication | Switches the intended release into serving after rechecking each applicable gate. |

## Tier 1 boundary audit and release design

| Surface | Current boundary and future integration |
| --- | --- |
| Provenance, database and import | `Source.tier` and `ck_knowledge_source_tier` permit 2 and 3. Generic `Manifest` import continues through `Source` and excludes the `tier1-contribution-` namespace. A future dedicated entry into the existing ingestion service must derive Tier 1 source and chunk identity from a verified binding, never from supplied manifest credentials. Reserve one opaque lineage per contribution and require an exact uniqueness constraint for each promoted revision. Use ordinary source versioning, exact-text hashes and supersession rules. |
| Rights, passage and display decisions | `knowledge_publication_service` revalidates clearable rights for clearance, display approval and final publication. Chunk approval binds the exact text digest. The Tier constraint also protects every corpus lifecycle action. Future Tier 1 clearance must consult the trusted grant and actual authorization; candidate acceptance leaves passage approval to the existing service. |
| Explanation attestation | The existing explanation review requires a valid exact display approval and an applicable explanation rule. Retain the separate review and bind it to the same chunk and approval. |
| Retrieval and final release | Keyword and approved retrieval SQL, citation construction and display verification explicitly gate on Tiers 2 and 3. The Assistant's final release path rechecks approved matches. Tier 1 would require current qualification in the shared corpus query and final release guard before any answer can use it. |
| Citation contracts and rendering | The public citation contract can represent tier 1 and the review view can render its number. These display contracts confer no access. The Admin source library filters Tiers 2 and 3 and still needs a reviewed Tier 1 label and renderer path at activation. Public provenance may include approved attribution and release metadata. Keep account IDs, review IDs, credential files, chart and conversation details private. |

## Revocation and rollout

Before any Tier 1 release, approve actual contributor terms, rights verification, audience and jurisdiction policy. Establish a trusted, revocable record and isolate the role that verifies eligibility from the role that records release authorization. Require an immutable binding and atomic uniqueness for reserved sources. Obtain human review of the exact passage and its intended use. Candidate acceptance, synthetic checks and a source tier confer no scientific status.

Prove that withdrawal of the contribution, attribution, credential or grant, and contributor erasure, stop an affected passage at the serving gate. A correction needs a new exact candidate and all applicable approvals before replacing a release. Source withdrawal and supersession must use the existing publication invalidation paths for display approvals, saved conversations, moderation copies and practitioner evidence. Confirm what a rights withdrawal must also purge from historical records and backups. With separate runtime and editorial connections, a pair of sequential commits cannot ensure immediate revocation. Qualify an enforceable same-database authorization check and share the existing lifecycle lock through the final release check. Reconcile restores before reopening serving. The read-only inspection in this milestone establishes none of these live database properties.

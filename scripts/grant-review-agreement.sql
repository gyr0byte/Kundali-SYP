-- Apply as the isolated 0019 database owner using -v app_role=<restricted_runtime>.
BEGIN;
REVOKE ALL ON public.review_agreements FROM PUBLIC;
GRANT SELECT, INSERT (id, review_item_id, consent_at, evidence_sha256),
    UPDATE (reviewer_id, reviewer_epoch, decision, reason_code, decided_at, outcome, resolution, resolved_at)
ON public.review_agreements TO :"app_role";
COMMIT;

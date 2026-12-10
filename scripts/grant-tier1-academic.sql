-- Run as the 0018 owner on the isolated synthetic database.
BEGIN;
REVOKE ALL ON public.tier1_publications, public.tier1_accepted_candidates FROM PUBLIC;
GRANT SELECT ON public.tier1_publications, public.tier1_accepted_candidates TO :"app_role", :"editorial_role";
GRANT INSERT (contribution_id, revision, source_id, permission), UPDATE (revoked_at)
    ON public.tier1_publications TO :"app_role";
GRANT UPDATE (release_authorization, authorizer_id, published_at, revoked_at)
    ON public.tier1_publications TO :"editorial_role";
COMMIT;

-- Apply after 0017_knowledge_contributions using the designated migrator.
-- Supply app_role as a psql variable. This role never receives corpus publishing grants here.
BEGIN;
REVOKE ALL ON public.knowledge_contributions, public.knowledge_contribution_revisions FROM PUBLIC;
GRANT SELECT, INSERT, DELETE ON public.knowledge_contributions TO :"app_role";
GRANT UPDATE (status, version, current_revision, draft, updated_at, attribution_withdrawn_at)
    ON public.knowledge_contributions TO :"app_role";
GRANT SELECT ON public.knowledge_contribution_revisions TO :"app_role";
GRANT INSERT (contribution_id, revision, content, rights, credential_approved_at)
    ON public.knowledge_contribution_revisions TO :"app_role";
GRANT UPDATE (decision, reason, decided_at, decided_by)
    ON public.knowledge_contribution_revisions TO :"app_role";
COMMIT;

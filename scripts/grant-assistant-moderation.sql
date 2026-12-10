-- Apply after 0016_assistant_moderation using the designated migrator.
-- Supply app_role, editorial_role and scheduler_role as psql variables.
BEGIN;
REVOKE ALL ON public.moderation_reports, public.moderation_report_evidence FROM PUBLIC;
GRANT SELECT, INSERT, DELETE ON public.moderation_reports TO :"app_role";
GRANT UPDATE (status, revision, withdrawn_at, confirmed_at, decided_at, decision_reason, decided_by)
    ON public.moderation_reports TO :"app_role";
GRANT SELECT, INSERT, DELETE ON public.moderation_report_evidence TO :"app_role";
GRANT SELECT (approval_id), DELETE ON public.moderation_report_evidence TO :"editorial_role";
GRANT SELECT (id, expires_at), DELETE ON public.moderation_reports TO :"scheduler_role";
COMMIT;

-- Apply as the migration owner with explicit restricted runtime and scheduler roles.
BEGIN;
GRANT SELECT, INSERT (day, language, metric, value), UPDATE (value, triaged, disposition)
    ON public.quality_daily TO :"app_role";
GRANT SELECT, INSERT ON public.quality_replay_keys TO :"app_role";
GRANT SELECT (day), DELETE ON public.quality_daily, public.quality_replay_keys TO :"scheduler_role";
COMMIT;

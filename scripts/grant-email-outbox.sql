-- psql variables app_role and mail_role must name distinct, already provisioned roles.
BEGIN;
REVOKE ALL ON public.email_outbox FROM PUBLIC, :"app_role", :"mail_role";
GRANT INSERT, DELETE ON public.email_outbox TO :"app_role";
GRANT SELECT (id, user_id, priority, expires_at) ON public.email_outbox TO :"app_role";
GRANT DELETE ON public.password_reset_tokens TO :"app_role";
GRANT SELECT, UPDATE, DELETE ON public.email_outbox TO :"mail_role";
GRANT SELECT (id, is_active, deleted_at) ON public.users TO :"mail_role";
GRANT SELECT (id, used_at, expires_at) ON public.password_reset_tokens TO :"mail_role";
COMMIT;

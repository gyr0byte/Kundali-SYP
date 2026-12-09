-- Apply after revision 0014 and the existing alert, scheduler and outbox grants.
-- app_role also runs the scheduler. mail_role is the independent one-shot worker.
BEGIN;
REVOKE ALL ON public.transit_email_deliveries, public.email_provider_cooldowns
    FROM PUBLIC, :"app_role", :"mail_role";
GRANT SELECT, INSERT ON public.transit_email_deliveries TO :"app_role";
GRANT UPDATE (email_effective_at) ON public.alert_subscriptions TO :"app_role";
GRANT UPDATE (in_app) ON public.alert_notifications TO :"app_role";
GRANT SELECT (notification_id) ON public.email_outbox TO :"app_role";
GRANT SELECT (id, subscription_id) ON public.alert_notifications TO :"mail_role";
GRANT SELECT (id, owner_id, email_effective_at) ON public.alert_subscriptions TO :"mail_role";
GRANT SELECT, INSERT ON public.email_provider_cooldowns TO :"mail_role";
GRANT UPDATE (until) ON public.email_provider_cooldowns TO :"mail_role";
COMMIT;

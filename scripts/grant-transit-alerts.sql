REVOKE ALL PRIVILEGES ON TABLE public.alert_subscriptions, public.transit_events,
    public.alert_notifications FROM PUBLIC, kundali_dev_app, kundali_dev_editorial;

GRANT SELECT, INSERT, DELETE ON TABLE public.alert_subscriptions TO kundali_dev_app;
GRANT UPDATE (body_mask, enabled, effective_at) ON TABLE public.alert_subscriptions TO kundali_dev_app;
GRANT SELECT, INSERT ON TABLE public.transit_events TO kundali_dev_app;
GRANT SELECT, INSERT, DELETE ON TABLE public.alert_notifications TO kundali_dev_app;
GRANT UPDATE (read_at) ON TABLE public.alert_notifications TO kundali_dev_app;

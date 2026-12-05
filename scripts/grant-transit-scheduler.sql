REVOKE ALL PRIVILEGES ON TABLE public.transit_scheduler_progress
    FROM PUBLIC, kundali_dev_app, kundali_dev_editorial;

GRANT SELECT ON TABLE public.transit_scheduler_progress TO kundali_dev_app;
GRANT UPDATE (window_start, window_end, after_subscription_id)
    ON TABLE public.transit_scheduler_progress TO kundali_dev_app;

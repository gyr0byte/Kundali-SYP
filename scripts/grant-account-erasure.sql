-- Run atomically as the table and function owner on the confirmed migrated target.
REVOKE ALL ON FUNCTION public.minimise_deleted_account() FROM PUBLIC,
    kundali_dev_app, kundali_dev_editorial;

DO $verify$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_catalog.pg_trigger t
            JOIN pg_catalog.pg_proc f ON f.oid = t.tgfoid
            JOIN pg_catalog.pg_class c ON c.oid = t.tgrelid
        WHERE c.oid = 'public.users'::regclass AND t.tgname = 'minimise_deleted_account'
          AND t.tgtype = 11 AND t.tgenabled IN ('O', 'A')
          AND f.oid = 'public.minimise_deleted_account()'::regprocedure
          AND f.proowner = c.relowner AND f.prosecdef
          AND 'search_path=pg_catalog, pg_temp' = ANY(f.proconfig)
    ) OR NOT has_table_privilege('kundali_dev_app', 'public.users', 'DELETE')
      OR has_table_privilege('kundali_dev_editorial', 'public.users', 'DELETE')
      OR has_table_privilege('kundali_dev_app', 'public.audit_logs', 'INSERT WITH GRANT OPTION')
      OR has_any_column_privilege('kundali_dev_app', 'public.audit_logs', 'UPDATE')
      OR has_table_privilege('kundali_dev_app', 'public.audit_logs', 'DELETE')
      OR has_any_column_privilege('kundali_dev_editorial', 'public.audit_logs', 'UPDATE')
      OR has_table_privilege('kundali_dev_editorial', 'public.audit_logs', 'DELETE')
      OR has_column_privilege('kundali_dev_app', 'public.review_decisions', 'evidence_sha256', 'UPDATE')
      OR has_function_privilege('kundali_dev_app', 'public.minimise_deleted_account()', 'EXECUTE')
      OR has_function_privilege('kundali_dev_editorial', 'public.minimise_deleted_account()', 'EXECUTE') THEN
        RAISE EXCEPTION 'Account erasure privilege and trigger checks failed';
    END IF;
END;
$verify$;

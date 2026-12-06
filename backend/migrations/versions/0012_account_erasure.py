"""Minimise retained references when an account row is permanently deleted."""

from alembic import op

revision = "0012_account_erasure"
down_revision = "0011_transit_scheduler"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    CREATE FUNCTION public.minimise_deleted_account() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $body$
    DECLARE
        erased_at timestamptz := statement_timestamp();
        subject_ids text[];
        chart_ids uuid[];
        submitted_ids uuid[];
    BEGIN
        IF TG_OP <> 'DELETE' OR TG_RELID <> 'public.users'::regclass
           OR TG_WHEN <> 'BEFORE' OR TG_LEVEL <> 'ROW' THEN
            RAISE EXCEPTION 'Account erasure trigger called outside user deletion';
        END IF;

        SELECT ARRAY(SELECT s.id FROM public.chart_snapshots s
                     JOIN public.birth_profiles p ON p.id=s.profile_id WHERE p.owner_id=OLD.id)
          INTO chart_ids;
        -- Lock shared review rows in one deterministic order before changing any of them.
        PERFORM id FROM public.review_items
          WHERE submitter_id=OLD.id OR assigned_astrologer_id=OLD.id OR snapshot_id=ANY(chart_ids)
             OR id IN (SELECT review_item_id FROM public.review_decisions WHERE reviewer_id=OLD.id)
          ORDER BY id FOR UPDATE;
        SELECT ARRAY(SELECT id FROM public.review_items
                     WHERE submitter_id=OLD.id OR snapshot_id=ANY(chart_ids)) INTO submitted_ids;
        SELECT ARRAY(
            SELECT OLD.id::text
            UNION SELECT id::text FROM public.refresh_tokens WHERE user_id=OLD.id
            UNION SELECT family_id::text FROM public.refresh_tokens WHERE user_id=OLD.id
            UNION SELECT id::text FROM public.password_reset_tokens WHERE user_id=OLD.id
            UNION SELECT id::text FROM public.birth_profiles WHERE owner_id=OLD.id
            UNION SELECT unnest(chart_ids)::text
            UNION SELECT unnest(submitted_ids)::text
            UNION SELECT id::text FROM public.review_decisions
                WHERE review_item_id=ANY(submitted_ids) OR reviewer_id=OLD.id
            UNION SELECT id::text FROM public.alert_subscriptions
                WHERE owner_id=OLD.id OR snapshot_id=ANY(chart_ids)
            UNION SELECT n.id::text FROM public.alert_notifications n
                JOIN public.alert_subscriptions s ON s.id=n.subscription_id
                WHERE s.owner_id=OLD.id OR s.snapshot_id=ANY(chart_ids)
        ) INTO subject_ids;

        UPDATE public.review_decisions
           SET reviewer_note=NULL, proposed_text=NULL,
               notes_redacted_at=COALESCE(notes_redacted_at, erased_at),
               evidence_sha256=CASE WHEN review_item_id=ANY(submitted_ids) THEN repeat('0', 64)
                                    ELSE evidence_sha256 END
         WHERE review_item_id=ANY(submitted_ids) OR reviewer_id=OLD.id;
        UPDATE public.review_items
           SET status=CASE WHEN status IN ('submitted','assigned') THEN 'cancelled' ELSE status END,
               cancelled_at=CASE WHEN status IN ('submitted','assigned')
                                 THEN erased_at ELSE cancelled_at END,
               assigned_at=CASE WHEN status IN ('submitted','assigned')
                                THEN NULL ELSE assigned_at END,
               assigned_astrologer_id=NULL,
               submitter_id=CASE WHEN submitter_id=OLD.id THEN NULL ELSE submitter_id END,
               snapshot_id=NULL, evidence_payload=NULL,
               evidence_sha256=repeat('0', 64),
               consent_withdrawn_at=COALESCE(consent_withdrawn_at, erased_at),
               evidence_purged_at=COALESCE(evidence_purged_at, erased_at), updated_at=erased_at
         WHERE id=ANY(submitted_ids);
        UPDATE public.review_items SET status='submitted', assigned_astrologer_id=NULL,
               assigned_at=NULL,
               updated_at=erased_at WHERE assigned_astrologer_id=OLD.id AND status='assigned';

        -- Retain the event type and time. Existing allowlists may contain identifiers in JSON.
        UPDATE public.audit_logs a
            SET actor_id=CASE WHEN a.actor_id=OLD.id THEN NULL ELSE a.actor_id END,
            ip=NULL, target_id=NULL, metadata='{}'
         WHERE a.actor_id=OLD.id OR lower(a.target_id)=ANY(subject_ids)
            OR (OLD.email <> '' AND (strpos(lower(a.target_id), lower(OLD.email)) > 0
                                 OR strpos(lower(a.metadata::text), lower(OLD.email)) > 0))
            OR EXISTS (SELECT 1 FROM unnest(subject_ids) subject(id)
                        WHERE strpos(lower(a.metadata::text), subject.id) > 0);
        INSERT INTO public.audit_logs(id, action, target_type, metadata, created_at)
        VALUES (gen_random_uuid(), 'privacy:account_erased', 'user', '{}', erased_at);
        RETURN OLD;
    END;
    $body$
    """)
    op.execute("REVOKE ALL ON FUNCTION public.minimise_deleted_account() FROM PUBLIC")
    op.execute("""
        CREATE TRIGGER minimise_deleted_account BEFORE DELETE ON public.users
        FOR EACH ROW EXECUTE FUNCTION public.minimise_deleted_account()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER minimise_deleted_account ON public.users")
    op.execute("DROP FUNCTION public.minimise_deleted_account()")

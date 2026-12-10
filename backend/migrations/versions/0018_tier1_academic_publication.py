"""Add a dedicated, revocable synthetic practitioner publication ledger."""

import sqlalchemy as sa
from alembic import op

revision = "0018_tier1_academic_publication"
down_revision = "0017_knowledge_contributions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tier1_publications",
        sa.Column("contribution_id", sa.Uuid(), primary_key=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("source_id", sa.String(80), nullable=False, unique=True),
        sa.Column("permission", sa.JSON(), nullable=False),
        sa.Column("release_authorization", sa.JSON(none_as_null=True)),
        sa.Column("authorizer_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(
            ["contribution_id", "revision"],
            [
                "knowledge_contribution_revisions.contribution_id",
                "knowledge_contribution_revisions.revision",
            ],
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "source_id ~ '^tier1-contribution-[0-9a-f]{32}$'", name="ck_tier1_source_id"
        ),
        sa.CheckConstraint(
            "published_at IS NULL OR release_authorization IS NOT NULL OR revoked_at IS NOT NULL",
            name="ck_tier1_published_authorization",
        ),
    )
    op.create_index("ix_tier1_authorizer", "tier1_publications", ["authorizer_id"])
    op.drop_constraint("ck_knowledge_source_tier", "knowledge_sources", type_="check")
    op.create_check_constraint(
        "ck_knowledge_source_tier",
        "knowledge_sources",
        "(tier IN (2, 3) AND source_id NOT LIKE 'tier1-contribution-%') OR "
        "(tier = 1 AND source_id ~ '^tier1-contribution-[0-9a-f]{32}$' AND version = 1)",
    )
    op.execute("""
        CREATE VIEW public.tier1_accepted_candidates AS
        SELECT c.id AS contribution_id, c.owner_id, r.revision, r.content, r.rights,
               r.credential_approved_at, r.decided_at, r.decided_by
        FROM public.knowledge_contributions c
        JOIN public.knowledge_contribution_revisions r
          ON r.contribution_id = c.id AND r.revision = c.current_revision
        JOIN public.users u ON u.id = c.owner_id
        JOIN public.astrologer_profiles p ON p.user_id = u.id
        JOIN public.users editor ON editor.id = r.decided_by
        WHERE c.status = 'accepted' AND c.attribution_withdrawn_at IS NULL
          AND r.decision = 'accepted' AND r.decided_by <> c.owner_id
          AND u.role = 'astrologer' AND u.is_active AND u.deleted_at IS NULL
          AND left(u.email, 6) = 'tier1-' AND right(u.email, 12) = '@example.com'
          AND left(editor.email, 6) = 'tier1-' AND right(editor.email, 12) = '@example.com'
          AND p.status = 'approved' AND p.approved_at = r.credential_approved_at
          AND btrim(p.display_name) = r.rights ->> 'attribution'
          AND editor.role = 'admin' AND editor.is_active AND editor.deleted_at IS NULL
    """)
    # Revoke atomically in either role's transaction. Delete copied evidence before removing
    # the synthetic corpus projection. A retired ledger cannot be reused as a new approval.
    op.execute("""
        CREATE FUNCTION public.retire_tier1_publication() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $body$
        BEGIN
          IF TG_OP = 'UPDATE' THEN
            IF OLD.revoked_at IS NOT NULL AND NEW.revoked_at IS DISTINCT FROM OLD.revoked_at THEN
              RAISE EXCEPTION 'A retired Tier 1 decision cannot be amended';
            END IF;
            IF NEW.revoked_at IS NULL OR OLD.revoked_at IS NOT NULL THEN RETURN NEW; END IF;
            NEW.permission := '{}'::json;
            NEW.release_authorization := NULL;
            NEW.authorizer_id := NULL;
          END IF;
          IF OLD.published_at IS NOT NULL THEN
            WITH affected AS (
              UPDATE public.review_items i SET
                status = CASE WHEN i.status IN ('submitted','assigned')
                  THEN 'cancelled' ELSE i.status END,
                assigned_astrologer_id = CASE WHEN i.status IN ('submitted','assigned')
                  THEN NULL ELSE i.assigned_astrologer_id END,
                assigned_at = CASE WHEN i.status IN ('submitted','assigned')
                  THEN NULL ELSE i.assigned_at END,
                cancelled_at = CASE WHEN i.status IN ('submitted','assigned')
                  THEN now() ELSE i.cancelled_at END,
                snapshot_id = NULL, evidence_payload = NULL,
                evidence_purged_at = now(), updated_at = now()
              WHERE i.evidence_payload IS NOT NULL AND EXISTS (
                SELECT 1 FROM public.knowledge_chunks k WHERE k.source_id = OLD.source_id
                 AND (i.evidence_payload -> 'claim' ->> 'citation_id' = k.citation_id OR
                      (i.evidence_payload -> 'sources') @>
                      jsonb_build_array(jsonb_build_object('citation_id', k.citation_id)))
              ) RETURNING i.id
            ) UPDATE public.review_decisions d SET reviewer_note = NULL, proposed_text = NULL,
                notes_redacted_at = now() FROM affected WHERE d.review_item_id = affected.id;
            DELETE FROM public.knowledge_display_approvals WHERE source_id = OLD.source_id;
            DELETE FROM public.knowledge_chunks WHERE source_id = OLD.source_id;
            DELETE FROM public.knowledge_sources WHERE source_id = OLD.source_id AND tier = 1;
          END IF;
          IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
          RETURN NEW;
        END $body$
    """)
    op.execute("""
        CREATE FUNCTION public.revoke_ineligible_tier1() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $body$
        BEGIN
          IF TG_TABLE_NAME = 'knowledge_contributions' THEN
            UPDATE public.tier1_publications SET revoked_at = now()
              WHERE contribution_id = NEW.id AND revoked_at IS NULL;
          ELSIF TG_TABLE_NAME = 'astrologer_profiles' THEN
            UPDATE public.tier1_publications t SET revoked_at = now()
              FROM public.knowledge_contributions c
              WHERE c.id = t.contribution_id AND c.owner_id = OLD.user_id AND t.revoked_at IS NULL;
          ELSE
            UPDATE public.tier1_publications t SET revoked_at = now()
              FROM public.knowledge_contributions c, public.knowledge_contribution_revisions r
              WHERE c.id = t.contribution_id AND r.contribution_id = c.id
                AND r.revision = t.revision
                AND OLD.id IN (c.owner_id, r.decided_by, t.authorizer_id) AND t.revoked_at IS NULL;
          END IF;
          IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
          RETURN NEW;
        END $body$
    """)
    op.execute(
        "REVOKE ALL ON FUNCTION public.retire_tier1_publication(), "
        "public.revoke_ineligible_tier1() FROM PUBLIC"
    )
    op.execute("""CREATE TRIGGER tier1_retire BEFORE UPDATE OF revoked_at OR DELETE
                ON public.tier1_publications FOR EACH ROW
                EXECUTE FUNCTION public.retire_tier1_publication()""")
    op.execute("""CREATE TRIGGER tier1_contribution_loss
                BEFORE UPDATE OF status, current_revision, attribution_withdrawn_at
                ON public.knowledge_contributions FOR EACH ROW
                WHEN (OLD.status IS DISTINCT FROM NEW.status
                   OR OLD.current_revision IS DISTINCT FROM NEW.current_revision
                   OR OLD.attribution_withdrawn_at IS DISTINCT FROM NEW.attribution_withdrawn_at)
                EXECUTE FUNCTION public.revoke_ineligible_tier1()""")
    op.execute("""CREATE TRIGGER tier1_credential_loss
                BEFORE UPDATE OF status, approved_at, display_name
                ON public.astrologer_profiles FOR EACH ROW
                WHEN (OLD.status IS DISTINCT FROM NEW.status
                   OR OLD.approved_at IS DISTINCT FROM NEW.approved_at
                   OR OLD.display_name IS DISTINCT FROM NEW.display_name)
                EXECUTE FUNCTION public.revoke_ineligible_tier1()""")
    op.execute("""CREATE TRIGGER tier1_profile_deletion BEFORE DELETE ON public.astrologer_profiles
                FOR EACH ROW EXECUTE FUNCTION public.revoke_ineligible_tier1()""")
    op.execute("""CREATE TRIGGER tier1_account_loss
                BEFORE UPDATE OF is_active, deleted_at, role ON public.users FOR EACH ROW
                WHEN (OLD.is_active IS DISTINCT FROM NEW.is_active
                   OR OLD.deleted_at IS DISTINCT FROM NEW.deleted_at
                   OR OLD.role IS DISTINCT FROM NEW.role)
                EXECUTE FUNCTION public.revoke_ineligible_tier1()""")
    op.execute("""CREATE TRIGGER tier1_account_erasure BEFORE DELETE ON public.users
                FOR EACH ROW EXECUTE FUNCTION public.revoke_ineligible_tier1()""")


def downgrade() -> None:
    # Keep the operator's lifecycle record intact. An explicit forward retirement/archive
    # decision is needed before removing a ledger containing any publication history.
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT 1 FROM public.tier1_publications)
               THEN RAISE EXCEPTION 'Tier 1 publication history exists'; END IF; END $$""")
    for table, trigger in (
        ("users", "tier1_account_erasure"),
        ("users", "tier1_account_loss"),
        ("astrologer_profiles", "tier1_profile_deletion"),
        ("astrologer_profiles", "tier1_credential_loss"),
        ("knowledge_contributions", "tier1_contribution_loss"),
    ):
        op.execute(f"DROP TRIGGER {trigger} ON public.{table}")
    op.execute("DROP VIEW public.tier1_accepted_candidates")
    op.drop_table("tier1_publications")
    op.execute("DROP FUNCTION public.retire_tier1_publication(), public.revoke_ineligible_tier1()")
    op.drop_constraint("ck_knowledge_source_tier", "knowledge_sources", type_="check")
    op.create_check_constraint("ck_knowledge_source_tier", "knowledge_sources", "tier IN (2, 3)")

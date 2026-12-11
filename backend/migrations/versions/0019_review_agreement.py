"""Store independently consented assessments without copying review evidence."""

from alembic import op

revision = "0019_review_agreement"
down_revision = "0018_tier1_academic_publication"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE public.review_agreements (
            id uuid PRIMARY KEY,
            review_item_id uuid NOT NULL UNIQUE REFERENCES public.review_items ON DELETE CASCADE,
            consent_at timestamptz NOT NULL,
            evidence_sha256 varchar(64) NOT NULL,
            reviewer_id uuid REFERENCES public.users ON DELETE SET NULL,
            reviewer_epoch timestamptz,
            decision varchar(24), reason_code varchar(32), decided_at timestamptz,
            outcome varchar(16), resolution varchar(16), resolved_at timestamptz,
            CONSTRAINT ck_review_agreement_digest CHECK (length(evidence_sha256) = 64),
            CONSTRAINT ck_review_agreement_decision CHECK (
                decision IS NULL OR decision IN ('verified', 'correction_requested', 'rejected')
            ),
            CONSTRAINT ck_review_agreement_pair CHECK (
                (decision IS NULL AND outcome IS NULL AND decided_at IS NULL) OR
                (decision IS NOT NULL AND outcome IS NOT NULL
                 AND outcome IN ('agreement', 'disagreement') AND decided_at IS NOT NULL)
            ),
            CONSTRAINT ck_review_agreement_resolution CHECK (
                (resolution IS NULL AND resolved_at IS NULL) OR
                (outcome IS NOT NULL AND outcome = 'disagreement' AND resolution IS NOT NULL
                 AND resolution IN ('first', 'second', 'inconclusive') AND resolved_at IS NOT NULL)
            )
        );
        CREATE INDEX ix_review_agreements_reviewer_id ON public.review_agreements (reviewer_id);

        CREATE FUNCTION public.detach_review_agreement() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
        BEGIN
            UPDATE public.review_agreements SET reviewer_id = NULL, reviewer_epoch = NULL
            WHERE review_item_id = NEW.id;
            RETURN NEW;
        END;
        $$;
        REVOKE ALL ON FUNCTION public.detach_review_agreement() FROM PUBLIC;
        CREATE TRIGGER detach_review_agreement BEFORE UPDATE OF evidence_purged_at, submitter_id
        ON public.review_items FOR EACH ROW WHEN (
            (NEW.evidence_purged_at IS NOT NULL AND OLD.evidence_purged_at IS NULL) OR
            (OLD.submitter_id IS NOT NULL AND NEW.submitter_id IS NULL)
        ) EXECUTE FUNCTION public.detach_review_agreement();

        CREATE FUNCTION public.preserve_review_agreement() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
        BEGIN
            IF OLD.decided_at IS NOT NULL AND (
                (NEW.decision, NEW.reason_code, NEW.decided_at, NEW.outcome) IS DISTINCT FROM
                (OLD.decision, OLD.reason_code, OLD.decided_at, OLD.outcome) OR
                (NEW.reviewer_id IS NOT NULL AND NEW.reviewer_id IS DISTINCT FROM OLD.reviewer_id)
            ) THEN
                RAISE EXCEPTION 'Independent assessment is immutable' USING ERRCODE = '23514';
            END IF;
            IF OLD.resolved_at IS NOT NULL AND (NEW.resolution, NEW.resolved_at) IS DISTINCT FROM
                                               (OLD.resolution, OLD.resolved_at) THEN
                RAISE EXCEPTION 'Disagreement resolution is immutable' USING ERRCODE = '23514';
            END IF;
            IF NEW.reviewer_id IS NULL THEN NEW.reviewer_epoch := NULL; END IF;
            RETURN NEW;
        END;
        $$;
        REVOKE ALL ON FUNCTION public.preserve_review_agreement() FROM PUBLIC;
        CREATE TRIGGER preserve_review_agreement BEFORE UPDATE ON public.review_agreements
        FOR EACH ROW EXECUTE FUNCTION public.preserve_review_agreement();
    """)


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT FROM public.review_agreements) THEN
                RAISE EXCEPTION 'Review agreement records exist';
            END IF;
        END $$;
        DROP TRIGGER detach_review_agreement ON public.review_items;
        DROP FUNCTION public.detach_review_agreement();
        DROP TRIGGER preserve_review_agreement ON public.review_agreements;
        DROP FUNCTION public.preserve_review_agreement();
    """)
    op.drop_table("review_agreements")

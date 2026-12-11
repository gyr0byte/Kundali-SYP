"""Persist bounded categorical quality totals and anonymous, expiring replay keys."""

from alembic import op

revision = "0020_quality_observations"
down_revision = "0019_review_agreement"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE public.quality_daily (
            day date NOT NULL, language varchar(2) NOT NULL, metric varchar(24) NOT NULL,
            value bigint NOT NULL, triaged bigint NOT NULL DEFAULT 0, disposition varchar(12),
            PRIMARY KEY (day, language, metric),
            CONSTRAINT ck_quality_language CHECK (language IN ('en','ne')),
            CONSTRAINT ck_quality_metric CHECK (metric IN (
                'requests','supported','partial','unavailable','citations_checked','citations_valid',
                'validator_checks','validator_rejections','safety','validator_signal','latency_ms',
                'sampling_eligible','sampling_invited','sampling_submitted',
                'latency_le_25','latency_le_50','latency_le_100','latency_le_200','latency_le_400',
                'latency_le_800','latency_le_1600','latency_le_3200','latency_le_6400',
                'latency_le_12800','latency_le_30000','latency_le_120000')),
            CONSTRAINT ck_quality_triage CHECK (value >= 0 AND triaged >= 0 AND triaged <= value AND
                ((triaged = 0 AND disposition IS NULL) OR (triaged > 0 AND disposition IS NOT NULL
                 AND metric IN ('safety','validator_signal')
                 AND disposition IN ('dismissed','escalated'))))
        );
        CREATE TABLE public.quality_replay_keys (
            day date NOT NULL, key varchar(64) NOT NULL, PRIMARY KEY (day, key)
        );
        REVOKE ALL ON public.quality_daily, public.quality_replay_keys FROM PUBLIC;
    """)


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT FROM public.quality_daily) THEN
                RAISE EXCEPTION 'Quality observations exist';
            END IF;
        END $$;
    """)
    op.drop_table("quality_replay_keys")
    op.drop_table("quality_daily")

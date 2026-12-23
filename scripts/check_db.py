"""Report PostgreSQL connectivity and readiness without mutating the database."""

import os
import sys
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Engine

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.db.connection import (
    DatabaseConfigurationError,
    DatabaseConnectionError,
    postgres_engine,
    postgres_url,
)

HEAD = "0017_knowledge_contributions"
TIER1_SCHEMA = "0018_tier1_academic_publication"
AGREEMENT_SCHEMA = "0019_review_agreement"
QUALITY_SCHEMA = "0020_quality_observations"
SUBSCRIPTION_SCHEMA = "0021_subscriptions"
BILLING_SCHEMA = "0022_billing"
COMPATIBLE_REVISIONS = (
    HEAD,
    TIER1_SCHEMA,
    AGREEMENT_SCHEMA,
    QUALITY_SCHEMA,
    SUBSCRIPTION_SCHEMA,
    BILLING_SCHEMA,
)


def inspect_database(engine: Engine) -> tuple[str, str]:
    with engine.connect() as connection:
        connection.execute(text("SET TRANSACTION READ ONLY"))
        connection.execute(text("SET LOCAL statement_timeout = '5s'"))
        if connection.scalar(text("SELECT 1")) != 1:
            raise DatabaseConnectionError("Connectivity probe failed.")
        driver = connection.connection.driver_connection
        if driver is None or not driver.pgconn.ssl_in_use:
            raise DatabaseConnectionError("PostgreSQL did not negotiate TLS.")
        expected_demo = os.environ.get("TIER1_ACADEMIC_DEMO_DATABASE")
        if expected_demo is not None:
            actual_demo = connection.scalar(
                text(
                    "SELECT datname || ':' || oid::text FROM pg_catalog.pg_database "
                    "WHERE datname = current_database() AND inet_server_addr() = inet '127.0.0.1'"
                )
            )
            if actual_demo != expected_demo:
                raise DatabaseConnectionError("Academic database identity mismatch.")

        revision = "not migrated"
        if connection.scalar(text("SELECT to_regclass('public.alembic_version') IS NOT NULL")):
            revisions = connection.scalars(text("SELECT version_num FROM public.alembic_version"))
            known = {
                "0001_initial_auth_tables",
                "0002_birth_profiles_table",
                "0003_enable_pgvector",
                "0004_chart_snapshots",
                "0005_resolved_bs_profiles",
                "0006_knowledge_corpus",
                "0007_knowledge_embeddings",
                "0008_astrologer_reviews",
                "0009_knowledge_publication",
                "0010_transit_alerts",
                "0011_transit_scheduler",
                "0012_account_erasure",
                "0013_transactional_email",
                "0014_transit_email",
                "0015_assistant_conversations",
                "0016_assistant_moderation",
                *COMPATIBLE_REVISIONS,
            }
            detected = revisions.all()
            revision = detected[0] if len(detected) == 1 and detected[0] in known else "unknown"

        if revision in COMPATIBLE_REVISIONS and not connection.scalar(
            text(
                "SELECT to_regclass('public.review_items') IS NOT NULL "
                "AND to_regclass('public.review_decisions') IS NOT NULL "
                "AND to_regclass('public.knowledge_display_approvals') IS NOT NULL "
                "AND to_regclass('public.alert_subscriptions') IS NOT NULL "
                "AND to_regclass('public.transit_events') IS NOT NULL "
                "AND to_regclass('public.alert_notifications') IS NOT NULL "
                "AND to_regclass('public.transit_scheduler_progress') IS NOT NULL "
                "AND to_regclass('public.email_outbox') IS NOT NULL "
                "AND to_regclass('public.transit_email_deliveries') IS NOT NULL "
                "AND to_regclass('public.email_provider_cooldowns') IS NOT NULL "
                "AND to_regclass('public.assistant_conversations') IS NOT NULL "
                "AND to_regclass('public.assistant_conversation_turns') IS NOT NULL "
                "AND to_regclass('public.moderation_reports') IS NOT NULL "
                "AND to_regclass('public.moderation_report_evidence') IS NOT NULL "
                "AND to_regclass('public.knowledge_contributions') IS NOT NULL "
                "AND to_regclass('public.knowledge_contribution_revisions') IS NOT NULL "
                "AND to_regclass('public.uq_password_reset_current_user') IS NOT NULL"
            )
        ):
            revision = f"{revision} (incomplete tables)"
        if revision in COMPATIBLE_REVISIONS and not connection.scalar(
            text("""
            SELECT EXISTS(SELECT FROM pg_catalog.pg_trigger
                WHERE tgrelid = 'public.users'::regclass AND tgname = 'minimise_deleted_account'
                  AND tgtype = 11 AND tgenabled IN ('O', 'A')
                  AND tgfoid = to_regprocedure('public.minimise_deleted_account()'))
        """)
        ):
            revision = f"{revision} (missing erasure trigger)"
        if revision in (
            TIER1_SCHEMA,
            AGREEMENT_SCHEMA,
            QUALITY_SCHEMA,
            SUBSCRIPTION_SCHEMA,
            BILLING_SCHEMA,
        ) and not connection.scalar(
            text("""
            SELECT to_regclass('public.tier1_publications') IS NOT NULL
            AND to_regclass('public.tier1_accepted_candidates') IS NOT NULL
            AND (SELECT count(*) = 6 FROM pg_catalog.pg_trigger
                 WHERE tgenabled IN ('O', 'A') AND tgfoid IN (
                    to_regprocedure('public.retire_tier1_publication()'),
                    to_regprocedure('public.revoke_ineligible_tier1()')))
            AND NOT has_function_privilege(current_user,
                to_regprocedure('public.retire_tier1_publication()'), 'EXECUTE')
            AND NOT has_function_privilege(current_user,
                to_regprocedure('public.revoke_ineligible_tier1()'), 'EXECUTE')
        """)
        ):
            revision = f"{revision} (incomplete Tier 1 lifecycle)"

        if revision in (
            AGREEMENT_SCHEMA,
            QUALITY_SCHEMA,
            SUBSCRIPTION_SCHEMA,
            BILLING_SCHEMA,
        ) and not connection.scalar(
            text("""
            SELECT to_regclass('public.review_agreements') IS NOT NULL
            AND EXISTS (SELECT FROM pg_catalog.pg_trigger
                WHERE tgrelid = 'public.review_items'::regclass
                AND tgname = 'detach_review_agreement' AND tgenabled IN ('O', 'A'))
            AND EXISTS (SELECT FROM pg_catalog.pg_trigger
                WHERE tgrelid = to_regclass('public.review_agreements')
                AND tgname = 'preserve_review_agreement' AND tgenabled IN ('O', 'A'))
            AND NOT has_function_privilege(current_user,
                to_regprocedure('public.detach_review_agreement()'), 'EXECUTE')
        """)
        ):
            revision = f"{revision} (incomplete agreement lifecycle)"

        if revision in (
            QUALITY_SCHEMA,
            SUBSCRIPTION_SCHEMA,
            BILLING_SCHEMA,
        ) and not connection.scalar(
            text("""
            SELECT to_regclass('public.quality_daily') IS NOT NULL
            AND to_regclass('public.quality_replay_keys') IS NOT NULL
            AND has_table_privilege(current_user, 'public.quality_daily', 'SELECT')
            AND has_column_privilege(current_user, 'public.quality_daily', 'value', 'UPDATE')
            AND has_table_privilege(current_user, 'public.quality_replay_keys', 'INSERT')
        """)
        ):
            revision = f"{revision} (incomplete quality grants)"

        if revision in (SUBSCRIPTION_SCHEMA, BILLING_SCHEMA) and not connection.scalar(
            text("SELECT to_regclass('public.subscriptions') IS NOT NULL")
        ):
            revision = f"{revision} (missing subscriptions)"

        if revision == BILLING_SCHEMA and not connection.scalar(
            text(
                "SELECT to_regclass('public.payment_orders') IS NOT NULL "
                "AND to_regclass('public.payment_periods') IS NOT NULL "
                "AND to_regclass('public.payment_events') IS NOT NULL"
            )
        ):
            revision = f"{revision} (missing billing tables)"
        installed = connection.scalar(
            text("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector')")
        )
        available = connection.scalar(
            text("SELECT EXISTS (SELECT 1 FROM pg_available_extensions WHERE name = 'vector')")
        )
        vector = (
            "installed" if installed else "available, not installed" if available else "unavailable"
        )
        return revision, vector


def main() -> int:
    """Return 0 for ready, 1 for reachable but incomplete, 2 for config, 3 for probe failure."""
    engine = None
    try:
        url = postgres_url(os.environ.get("DATABASE_URL", ""), os.environ.get("KUNDALI_DB_CA_FILE"))
        engine = postgres_engine(url)
        revision, vector = inspect_database(engine)
    except DatabaseConfigurationError as error:
        print(f"Configuration error: {error}", file=sys.stderr)
        return 2
    except Exception:  # noqa: BLE001 - keep configuration and database values out of CLI output
        print("PostgreSQL connectivity or inspection failed.", file=sys.stderr)
        return 3
    finally:
        if engine is not None:
            engine.dispose()

    print("PostgreSQL reachable with verified TLS.")
    print(f"Alembic revision: {revision}")
    print(f"pgvector: {vector}")
    return 0 if revision in COMPATIBLE_REVISIONS and vector == "installed" else 1


if __name__ == "__main__":
    sys.exit(main())

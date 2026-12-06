"""Read-only PostgreSQL observations for the operator's 17.4 run."""

import json
import os
import re
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import text

REVISION = "0012_account_erasure"
RUNTIME = "kundali_dev_app"
SENTINEL = "0" * 64
DIGEST = re.compile(r"[0-9a-f]{64}\Z")
PUBLISHED = "s.enabled AND s.published_at IS NOT NULL AND s.withdrawn_at IS NULL"

# These are source-controlled SQL identifiers, never parameters from artifacts.
ROW_KEYS = {
    "users": "id::text",
    "refresh_tokens": "id::text",
    "password_reset_tokens": "id::text",
    "astrologer_profiles": "user_id::text",
    "birth_profiles": "id::text",
    "chart_snapshots": "id::text",
    "alert_subscriptions": "id::text",
    "alert_notifications": "id::text",
    "review_items": "id::text",
    "review_decisions": "id::text",
    "audit_logs": "id::text",
    "knowledge_sources": "jsonb_build_array(source_id,version)::text",
    "knowledge_chunks": "citation_id",
    "knowledge_display_approvals": "id::text",
    "embedding_builds": "id",
    "knowledge_chunk_vectors": "jsonb_build_array(build_id,citation_id)::text",
    "transit_events": "id",
    "transit_scheduler_progress": "id::text",
}


class CheckFailed(Exception):
    """Carries a fixed check identifier, never query text or an upstream message."""


def check(condition, identifier):
    if not condition:
        raise CheckFailed(identifier)


def diagnostic(error, phase, identifier=None):
    original = getattr(error, "orig", error)
    sqlstate = getattr(original, "sqlstate", None)
    return {
        "phase": phase,
        "check": str(error)
        if isinstance(error, CheckFailed)
        else identifier or "phase_execution",
        "exception": type(original).__name__,
        "sqlstate": sqlstate
        if isinstance(sqlstate, str) and re.fullmatch(r"[0-9A-Z]{5}", sqlstate)
        else None,
    }


def save_new(path, data):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, sort_keys=True, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())


def ids(connection, statement, **parameters):
    return set(connection.execute(text(statement), parameters).scalars())


@contextmanager
def readonly(engine, database):
    with engine.connect() as conn:
        conn.exec_driver_sql(
            "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"
        )
        conn.exec_driver_sql("SET LOCAL statement_timeout = '15s'")
        conn.exec_driver_sql("SET LOCAL TIME ZONE 'UTC'")
        check(conn.connection.driver_connection.pgconn.ssl_in_use, "verified_tls")
        check(
            tuple(
                conn.exec_driver_sql(
                    "SELECT current_database(), session_user, current_user"
                ).one()
            )
            == (database, RUNTIME, RUNTIME),
            "runtime_database_identity",
        )
        check(
            conn.exec_driver_sql("SELECT version_num FROM public.alembic_version")
            .scalars()
            .all()
            == [REVISION],
            "alembic_revision",
        )
        check(
            not conn.exec_driver_sql("""
            SELECT EXISTS (SELECT FROM pg_locks WHERE locktype='advisory' AND granted
              AND database=(SELECT oid FROM pg_database WHERE datname=current_database())
              AND classid=1263881796 AND objid=3 AND objsubid=2)
        """).scalar_one(),
            "scheduler_advisory_lock_absent",
        )
        yield conn


def snapshot(conn, identity):
    rows = {}
    for table, row_key in ROW_KEYS.items():
        # Only identifiers and database-computed digests cross the wire.
        result = conn.exec_driver_sql(
            f"SELECT {row_key}, encode(sha256(convert_to(to_jsonb(t)::text,'UTF8')),'hex')"
            f" FROM public.{table} t ORDER BY 1"
        ).all()
        rows[table] = dict(result)
        check(len(rows[table]) == len(result), "snapshot_row_identity_unique")

    def fetch(statement):
        return [list(row) for row in conn.exec_driver_sql(statement)]

    return {
        "format": 1,
        "identity": identity,
        "rows": rows,
        "sources": fetch(f"""
            SELECT s.source_id,s.version,s.manifest_sha256,s.artifact_sha256,s.content_sha256
              FROM public.knowledge_sources s WHERE {PUBLISHED} ORDER BY 1,2
        """),
        "passages": fetch(f"""
            SELECT c.citation_id,c.source_id,c.source_version,c.language,c.content_sha256,
                   encode(sha256(convert_to(c.content,'UTF8')),'hex')
              FROM public.knowledge_chunks c JOIN public.knowledge_sources s
                ON (s.source_id,s.version)=(c.source_id,c.source_version)
             WHERE {PUBLISHED} ORDER BY 1
        """),
        "approvals": fetch("""
            SELECT citation_id,source_id,source_version,language,content_sha256
              FROM public.knowledge_display_approvals WHERE status='active' ORDER BY 1
        """),
        "checkpoint": fetch("""
            SELECT id,window_start::text,window_end::text,after_subscription_id::text
              FROM public.transit_scheduler_progress ORDER BY id
        """),
    }


def validate(state, identity):
    check(
        isinstance(state, dict)
        and set(state)
        == {
            "format",
            "identity",
            "rows",
            "sources",
            "passages",
            "approvals",
            "checkpoint",
        }
        and state["format"] == 1
        and state["identity"] == identity,
        "baseline_format_identity",
    )
    rows = state["rows"]
    check(
        isinstance(rows, dict) and set(rows) == set(ROW_KEYS),
        "baseline_table_inventory",
    )
    check(
        all(
            isinstance(value, dict)
            and all(
                isinstance(key, str)
                and isinstance(digest, str)
                and DIGEST.fullmatch(digest)
                for key, digest in value.items()
            )
            for value in rows.values()
        ),
        "baseline_row_hashes",
    )
    for key, size, width in (
        ("sources", 2, 5),
        ("passages", 9, 6),
        ("approvals", 9, 5),
    ):
        records = state[key]
        check(
            isinstance(records, list)
            and len(records) == size
            and all(
                isinstance(record, list) and len(record) == width for record in records
            ),
            f"baseline_{key}_shape",
        )
        prefixes = {"sources": 2, "passages": 4, "approvals": 4}
        check(
            all(
                isinstance(value, str) and DIGEST.fullmatch(value)
                for record in records
                for value in record[prefixes[key] :]
            ),
            f"baseline_{key}_digests",
        )
    check(all(row[4] == row[5] for row in state["passages"]), "passage_content_hashes")
    check(
        state["approvals"] == [row[:5] for row in state["passages"]],
        "active_display_bindings",
    )
    check(
        set(rows["transit_scheduler_progress"]) == {"1"}
        and isinstance(state["checkpoint"], list)
        and len(state["checkpoint"]) == 1
        and isinstance(state["checkpoint"][0], list)
        and len(state["checkpoint"][0]) == 4
        and state["checkpoint"][0][0] == 1
        and all(
            value is None or isinstance(value, str)
            for value in state["checkpoint"][0][1:]
        ),
        "scheduler_singleton",
    )


def compare_baseline(path: Path, current, identity, allowed):
    with path.open(encoding="utf-8") as stream:
        original = json.load(stream)
    validate(original, identity)
    validate(current, identity)
    for category in ("sources", "passages", "approvals", "checkpoint"):
        check(current[category] == original[category], f"unchanged_{category}")
    delta = {}
    for table, initial in original["rows"].items():
        final = current["rows"][table]
        check(
            all(final.get(key) == digest for key, digest in initial.items()),
            f"preserved_{table}",
        )
        added = final.keys() - initial.keys()
        check(added == allowed.get(table, set()), f"reconciled_{table}")
        delta[table] = len(added)
    return delta


def account_by_email(conn, email):
    return conn.execute(
        text("""
        SELECT id::text, role, is_active FROM public.users WHERE lower(email)=lower(:email)
    """),
        {"email": email},
    ).all()


def owned(conn, account):
    filters = {
        "refresh_tokens": ("id::text", "user_id"),
        "password_reset_tokens": ("id::text", "user_id"),
        "astrologer_profiles": ("user_id::text", "user_id"),
        "birth_profiles": ("id::text", "owner_id"),
        "alert_subscriptions": ("id::text", "owner_id"),
    }
    result = {
        table: ids(
            conn,
            f"SELECT {key} FROM public.{table} WHERE {column}=:account",
            account=account,
        )
        for table, (key, column) in filters.items()
    }
    result["chart_snapshots"] = ids(
        conn,
        """
        SELECT c.id::text FROM public.chart_snapshots c JOIN public.birth_profiles p ON p.id=c.profile_id
         WHERE p.owner_id=:account
    """,
        account=account,
    )
    result["alert_notifications"] = ids(
        conn,
        """
        SELECT n.id::text FROM public.alert_notifications n JOIN public.alert_subscriptions s ON s.id=n.subscription_id
         WHERE s.owner_id=:account
    """,
        account=account,
    )
    return result


def assert_erased(conn, account, before):
    check(
        not ids(conn, "SELECT id FROM public.users WHERE id=:account", account=account),
        "account_uuid_erased",
    )
    for table, records in before.items():
        key = "user_id" if table == "astrologer_profiles" else "id"
        check(
            not ids(
                conn,
                f"SELECT {key} FROM public.{table} WHERE {key}::text=ANY(:records)",
                records=sorted(records),
            ),
            f"erased_{table}",
        )
    check(not any(owned(conn, account).values()), "no_owned_rows")


def review_state(conn, review):
    return dict(
        conn.execute(
            text("""
        SELECT i.submitter_id::text, i.snapshot_id::text, i.assigned_astrologer_id::text,
               i.status, i.evidence_sha256, i.evidence_payload IS NOT NULL AS evidence,
               i.evidence_purged_at IS NOT NULL AS purged,
               d.id::text AS decision_id, d.decision, d.reason_code, d.reviewer_id::text,
               d.evidence_sha256 AS decision_digest, d.reviewer_note IS NOT NULL AS note,
               d.proposed_text IS NOT NULL AS proposed, d.notes_redacted_at IS NOT NULL AS redacted
          FROM public.review_items i LEFT JOIN public.review_decisions d ON d.review_item_id=i.id
         WHERE i.id=:review
    """),
            {"review": review},
        )
        .mappings()
        .one()
    )


def audit_delta(conn, original_ids):
    return {
        row["id"]: dict(row)
        for row in conn.execute(
            text("""
        SELECT id::text, action, actor_id::text, target_id,
               ip IS NULL AS ip_removed, metadata='{}'::jsonb AS metadata_removed
          FROM public.audit_logs WHERE NOT (id::text=ANY(:original))
    """),
            {"original": sorted(original_ids)},
        ).mappings()
    }

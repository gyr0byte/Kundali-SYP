"""One protected backup epoch per disposable source, installed under a writer fence."""

from typing import Any

import psycopg
from psycopg import sql

# Only fixed labels, UUIDs and a digest of the exact source/version leave PostgreSQL.
RULES = (
    ("users", "DELETE", "erase", "id", ""),
    ("users", "UPDATE", "disable", "id", "OLD.is_active AND NOT NEW.is_active"),
    ("users", "UPDATE", "erase", "id", "OLD.deleted_at IS NULL AND NEW.deleted_at IS NOT NULL"),
    ("users", "UPDATE", "password", "id", "OLD.password_hash <> NEW.password_hash"),
    (
        "users",
        "UPDATE",
        "disable",
        "id",
        "NEW.locked_until IS NOT NULL AND OLD.locked_until IS DISTINCT FROM NEW.locked_until",
    ),
    ("users", "UPDATE", "role", "id", "OLD.role <> NEW.role"),
    ("astrologer_profiles", "UPDATE", "role", "user_id", "OLD.status <> NEW.status"),
    ("astrologer_profiles", "DELETE", "role", "user_id", ""),
    ("birth_profiles", "DELETE", "profile", "id", ""),
    ("birth_profiles", "UPDATE", "profile", "id", "OLD.revision <> NEW.revision"),
    ("assistant_conversations", "DELETE", "conversation", "id", ""),
    (
        "review_items",
        "UPDATE",
        "review",
        "id",
        "NEW.evidence_purged_at IS NOT NULL AND OLD.evidence_purged_at IS NULL",
    ),
    (
        "review_items",
        "UPDATE",
        "consent",
        "id",
        "NEW.consent_withdrawn_at IS NOT NULL AND OLD.consent_withdrawn_at IS NULL",
    ),
    (
        "review_decisions",
        "UPDATE",
        "review",
        "review_item_id",
        "OLD.notes_redacted_at IS NULL AND NEW.notes_redacted_at IS NOT NULL",
    ),
    ("moderation_reports", "DELETE", "report", "id", ""),
    (
        "moderation_reports",
        "UPDATE",
        "report",
        "id",
        "NEW.withdrawn_at IS NOT NULL AND OLD.withdrawn_at IS NULL",
    ),
    ("moderation_report_evidence", "DELETE", "evidence", "report_id", ""),
    ("knowledge_contributions", "DELETE", "contribution", "id", ""),
    (
        "knowledge_contributions",
        "UPDATE",
        "contribution",
        "id",
        "NEW.attribution_withdrawn_at IS NOT NULL AND OLD.attribution_withdrawn_at IS NULL",
    ),
    (
        "tier1_publications",
        "UPDATE",
        "tier",
        "contribution_id",
        "NEW.revoked_at IS NOT NULL AND OLD.revoked_at IS NULL",
    ),
    ("tier1_publications", "DELETE", "tier", "contribution_id", ""),
    (
        "knowledge_display_approvals",
        "UPDATE",
        "approval",
        "id",
        "OLD.status='active' AND (NEW.status <> 'active' OR "
        "OLD.review_reference <> NEW.review_reference)",
    ),
    ("knowledge_display_approvals", "DELETE", "approval", "id", ""),
    (
        "knowledge_sources",
        "UPDATE",
        "source",
        "",
        "(OLD.enabled AND NOT NEW.enabled) OR NEW.rights_clearance_status "
        "IN ('withdrawn','rejected') OR NEW.withdrawn_at IS NOT NULL",
    ),
    ("knowledge_sources", "DELETE", "source", "", ""),
)

SOURCE_HASH = "encode(sha256(convert_to(source_id || '@' || version::text,'UTF8')),'hex')"

_SETUP = """
CREATE SCHEMA recovery;
REVOKE ALL ON SCHEMA recovery FROM PUBLIC;
CREATE TABLE recovery.anchor (head text NOT NULL, verifier text NOT NULL);
CREATE TABLE recovery.pending (
    ordinal bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tx xid8 DEFAULT pg_current_xact_id(), nonce uuid DEFAULT gen_random_uuid(),
    kind text NOT NULL, subject text NOT NULL
);
CREATE FUNCTION recovery.must_flush() RETURNS trigger LANGUAGE plpgsql
SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
BEGIN
    IF EXISTS(SELECT FROM recovery.pending WHERE ordinal=NEW.ordinal) THEN
        RAISE EXCEPTION 'Missing independent recovery receipt';
    END IF;
    RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER require_receipt AFTER INSERT ON recovery.pending
DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION recovery.must_flush();

CREATE FUNCTION recovery.batch() RETURNS TABLE(
    previous text, challenge uuid, events jsonb, at_time timestamptz)
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    SELECT (SELECT head FROM recovery.anchor), (array_agg(nonce ORDER BY ordinal DESC))[1],
           jsonb_agg(jsonb_build_array(kind,subject) ORDER BY ordinal),clock_timestamp()
    FROM recovery.pending WHERE tx=pg_current_xact_id_if_assigned() HAVING count(*)>0
$$;
CREATE FUNCTION recovery.accept(next_head text, proof text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE challenge uuid;
BEGIN
    SELECT nonce INTO STRICT challenge FROM recovery.pending
      WHERE tx=pg_current_xact_id() ORDER BY ordinal DESC LIMIT 1;
    IF length(next_head) <> 64 THEN RAISE EXCEPTION 'Invalid digest'; END IF;
    UPDATE recovery.anchor SET head=next_head
    WHERE encode(sha256(convert_to(verifier||challenge::text||next_head,'UTF8')),'hex')=proof;
    IF NOT FOUND THEN RAISE EXCEPTION 'Invalid recovery receipt'; END IF;
    DELETE FROM recovery.pending WHERE tx=pg_current_xact_id();
END $$;
"""


def install(db: psycopg.Connection[Any], head: str, verifier: str, roles: list[str]) -> None:
    db.execute(_SETUP)
    db.execute("INSERT INTO recovery.anchor VALUES (%s,%s)", (head, verifier))
    for index, (table, operation, kind, column, condition) in enumerate(RULES):
        subject = (
            "OLD." + column + "::text"
            if column
            else SOURCE_HASH.replace("source_id", "OLD.source_id").replace("version", "OLD.version")
        )
        when = f"WHEN ({condition})" if condition else ""
        # All identifiers and expressions are module constants, never caller input.
        db.execute(
            sql.SQL(f"""
            CREATE FUNCTION recovery.capture_{index}() RETURNS trigger LANGUAGE plpgsql
            SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
            BEGIN
                INSERT INTO recovery.pending(kind,subject) VALUES ('{kind}',{subject});
                RETURN NULL;
            END $$;
            CREATE TRIGGER recovery_{index} AFTER {operation} ON public.{table}
            FOR EACH ROW {when} EXECUTE FUNCTION recovery.capture_{index}();
        """)
        )
    db.execute("REVOKE ALL ON ALL FUNCTIONS IN SCHEMA recovery FROM PUBLIC")
    for role in roles:
        db.execute(sql.SQL("GRANT USAGE ON SCHEMA recovery TO {}").format(sql.Identifier(role)))
        db.execute(
            sql.SQL(
                "GRANT EXECUTE ON FUNCTION recovery.batch(),recovery.accept(text,text) TO {}"
            ).format(sql.Identifier(role))
        )

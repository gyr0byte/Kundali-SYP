"""Restriction-only replay. Runs under the offline owner's single transaction."""

from collections import defaultdict
from typing import Any
from uuid import UUID

import psycopg
from psycopg import sql

from app.recovery.capture import RULES, SOURCE_HASH
from app.recovery.journal import digest, encode, require

DB = psycopg.Connection[Any]
REVISION = "0020_quality_observations"


def schema(db: DB) -> str:
    require(
        db.execute("SELECT version_num FROM public.alembic_version").fetchall()
        in ([(REVISION,)], [("0021_subscriptions",)], [("0022_billing",)], [("0023_marketplace",)])
    )
    require(
        db.execute("""SELECT 1 FROM pg_trigger WHERE tgrelid='public.users'::regclass
        AND tgname='minimise_deleted_account' AND tgenabled IN ('A','O') AND tgtype=11
        AND tgfoid='public.minimise_deleted_account()'::regprocedure""").fetchall()
        == [(1,)]
    )
    columns = db.execute("""SELECT table_name,column_name,udt_name,is_nullable
        FROM information_schema.columns WHERE table_schema='public' ORDER BY 1,2""").fetchall()
    triggers = db.execute("""SELECT pg_get_triggerdef(t.oid),t.tgenabled FROM pg_trigger t
        JOIN pg_class c ON t.tgrelid=c.oid WHERE c.relnamespace='public'::regnamespace
        AND NOT t.tgisinternal ORDER BY 1""").fetchall()
    return digest(encode([columns, triggers]))


def inventory(db: DB) -> dict[str, str]:
    # Actor foreign keys can be nullified by an account erasure. Preserve the
    # original decision UUID, exact binding, purpose and time for every survivor.
    return {
        str(key): digest(row.encode())
        for key, row in db.execute("""
        SELECT a.id,json_build_array(a.citation_id,a.source_id,a.source_version,
          a.content_sha256,a.language,a.review_reference,a.approved_at,k.content_sha256,
          k.content,k.applicability,k.editorial_status,s.manifest_sha256,
          s.enabled,s.rights_status,s.rights_clearance_status,s.rights)::text
        FROM public.knowledge_display_approvals a
        JOIN public.knowledge_chunks k USING(citation_id)
        JOIN public.knowledge_sources s ON s.source_id=a.source_id AND s.version=a.source_version
        WHERE a.status='active'
    """)
    }


def reconcile(db: DB, events: list[list[str]]) -> None:
    groups: dict[str, set[str]] = defaultdict(set)
    for kind, subject in events:
        require(kind in {r[2] for r in RULES})
        if kind == "source":
            require(len(subject) == 64 and bytes.fromhex(subject))
        else:
            require(str(UUID(subject)) == subject)
        groups[kind].add(subject)

    def ids(*kinds: str) -> list[UUID]:
        return [UUID(item) for name in kinds for item in sorted(groups[name])]

    # Preserve the application's deletion trigger and FK cascades, including
    # audit minimisation. Never compare email addresses or solicit user credentials.
    db.execute("DELETE FROM public.users WHERE id=ANY(%s)", (ids("erase"),))
    disabled = ids("disable", "password", "role")
    db.execute(
        """UPDATE public.users SET is_active=false, password_hash='!recovery-disabled'
        WHERE id=ANY(%s) AND (is_active OR password_hash<>'!recovery-disabled')""",
        (disabled,),
    )
    db.execute(
        """UPDATE public.review_items SET status='submitted',
        assigned_at=NULL,assigned_astrologer_id=NULL,updated_at=now()
        WHERE status='assigned' AND assigned_astrologer_id=ANY(%s)""",
        (disabled,),
    )
    db.execute(
        """UPDATE public.tier1_publications SET revoked_at=now()
        WHERE revoked_at IS NULL AND contribution_id=ANY(%s)""",
        (ids("tier"),),
    )
    db.execute(
        "DELETE FROM public.knowledge_contributions WHERE id=ANY(%s)", (ids("contribution"),)
    )
    db.execute(
        sql.SQL("""
        UPDATE public.knowledge_sources SET enabled=false, rights_status='excluded',
          rights_clearance_status='withdrawn', rights_cleared_at=now(),
          rights_clearance_reference='Recovery restriction',withdrawn_at=now(),
          withdrawal_reason='Recovery restriction',
          rights=rights || '{"status":"excluded","permitted_uses":[]}'::jsonb
        WHERE """)
        + sql.SQL(SOURCE_HASH)
        + sql.SQL("""=ANY(%s)
        AND (rights_clearance_status<>'withdrawn' OR enabled)"""),
        (list(groups["source"]),),
    )
    db.execute(
        """UPDATE public.knowledge_display_approvals a SET status='revoked',
        revoked_at=now(),revocation_reason='Recovery restriction'
        WHERE status='active' AND (id=ANY(%s) OR EXISTS (
            SELECT FROM public.knowledge_sources s WHERE s.source_id=a.source_id
            AND s.version=a.source_version AND s.rights_clearance_status='withdrawn'))""",
        (ids("approval"),),
    )
    # Include evidence still present in the old snapshot even if a later purge
    # had already removed it by the time the rights decision was made.
    db.execute(
        """CREATE TEMP TABLE restrict_review ON COMMIT DROP AS
        SELECT i.id FROM public.review_items i WHERE i.id=ANY(%s)
        OR i.snapshot_id IN (SELECT id FROM public.chart_snapshots WHERE profile_id=ANY(%s))
        OR EXISTS (SELECT FROM public.knowledge_display_approvals a
            WHERE (a.id=ANY(%s) OR EXISTS (
                SELECT FROM public.knowledge_sources s WHERE s.source_id=a.source_id
                AND s.version=a.source_version AND s.rights_clearance_status='withdrawn'))
              AND (i.evidence_payload->'claim'->>'citation_id'=a.citation_id
              OR i.evidence_payload->'sources' @>
                jsonb_build_array(jsonb_build_object('citation_id',a.citation_id))))""",
        (ids("review", "consent"), ids("profile"), ids("approval")),
    )
    db.execute("""UPDATE public.review_decisions SET reviewer_note=NULL,proposed_text=NULL,
        notes_redacted_at=coalesce(notes_redacted_at,now())
        WHERE review_item_id IN (SELECT id FROM restrict_review)""")
    db.execute(
        """UPDATE public.review_items SET
        status=CASE WHEN status IN ('submitted','assigned') THEN 'cancelled' ELSE status END,
        cancelled_at=CASE WHEN status IN ('submitted','assigned') THEN now() ELSE cancelled_at END,
        assigned_at=CASE WHEN status='assigned' THEN NULL ELSE assigned_at END,
        assigned_astrologer_id=CASE WHEN status='assigned' THEN NULL
            ELSE assigned_astrologer_id END,
        snapshot_id=NULL,evidence_payload=NULL,evidence_purged_at=coalesce(evidence_purged_at,now()),
        consent_withdrawn_at=CASE WHEN id=ANY(%s) THEN coalesce(consent_withdrawn_at,now())
            ELSE consent_withdrawn_at END
        WHERE id IN (SELECT id FROM restrict_review)""",
        (ids("consent"),),
    )
    db.execute("DELETE FROM public.birth_profiles WHERE id=ANY(%s)", (ids("profile"),))
    db.execute(
        """DELETE FROM public.assistant_conversations WHERE id=ANY(%s)
        OR expires_at<=now()""",
        (ids("conversation"),),
    )
    db.execute(
        """DELETE FROM public.moderation_reports WHERE id=ANY(%s)
        OR expires_at<=now() OR owner_id=ANY(%s)""",
        (ids("report"), disabled),
    )
    db.execute(
        """DELETE FROM public.moderation_report_evidence WHERE report_id=ANY(%s)
        OR approval_id IN (SELECT id FROM public.knowledge_display_approvals
        WHERE status<>'active')""",
        (ids("evidence"),),
    )
    # No old credential or delivery consent is transferable to the recovered system.
    for table in ("email_outbox", "password_reset_tokens", "refresh_tokens", "alert_subscriptions"):
        db.execute(sql.SQL("DELETE FROM public.{}").format(sql.Identifier(table)))
    db.execute("DELETE FROM public.quality_daily WHERE day<current_date-59")
    db.execute("DELETE FROM public.quality_replay_keys WHERE day<current_date-1")
    require(
        db.execute("""SELECT 1 FROM public.users WHERE role='admin' AND is_active
        AND deleted_at IS NULL LIMIT 1""").fetchone()
    )
    require(
        not db.execute(
            """SELECT 1 FROM public.users WHERE id=ANY(%s)
        OR (id=ANY(%s) AND is_active) UNION ALL SELECT 1 FROM public.email_outbox
        UNION ALL SELECT 1 FROM public.refresh_tokens
        UNION ALL SELECT 1 FROM public.password_reset_tokens
        UNION ALL SELECT 1 FROM public.alert_subscriptions
        UNION ALL SELECT 1 FROM public.alert_notifications
        UNION ALL SELECT 1 FROM public.review_items WHERE id IN (SELECT id FROM restrict_review)
        AND evidence_payload IS NOT NULL UNION ALL SELECT 1 FROM public.knowledge_display_approvals
        WHERE status='active' AND id=ANY(%s) LIMIT 1""",
            (ids("erase"), disabled, ids("approval")),
        ).fetchone()
    )

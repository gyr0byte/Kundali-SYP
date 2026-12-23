"""Test-only scope. Keep legacy fixture gates independent."""

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import Settings


def unified(db: Session, settings: Settings) -> bool:
    if not settings.UNIFIED_V2_DEMO or settings.ENVIRONMENT != "test":
        return False
    url = db.get_bind().engine.url
    return (
        url.get_backend_name() == "postgresql"
        and url.host == "127.0.0.1"
        and url.database == "kundali_test_v2k"
        and db.scalar(
            text("""SELECT current_database()='kundali_test_v2k'
        AND inet_server_addr()=inet '127.0.0.1' AND inet_client_addr()=inet '127.0.0.1'
        AND current_user='kundali_dev_app' AND NOT rolsuper AND NOT rolcreatedb
        AND NOT rolcreaterole AND NOT has_schema_privilege('public','CREATE')
        AND NOT has_table_privilege('knowledge_display_approvals','INSERT')
        FROM pg_roles WHERE rolname=current_user""")
        )
        is True
    )

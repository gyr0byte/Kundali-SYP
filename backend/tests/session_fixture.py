"""Issue family-bound credentials for fixtures that bypass HTTP sign-in."""

from sqlalchemy.orm import Session, object_session

from app.core.clock import SystemClock
from app.core.config import Settings
from app.db.models import User
from app.services.auth_service import create_token_pair


def session_access(user: User, settings: Settings) -> str:
    db = object_session(user)
    assert isinstance(db, Session)
    return create_token_pair(db, user, SystemClock(), settings)[0]

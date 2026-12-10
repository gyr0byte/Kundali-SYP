"""Owner-scoped saved conversations and atomically paired encrypted turns."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

CONVERSATION_LIMIT = 8
TURN_LIMIT = 12
TITLE_BYTES = 2048
TURN_BYTES = 12288


class Conversation(Base):
    __tablename__ = "assistant_conversations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["profile_id", "owner_id"],
            ["birth_profiles.id", "birth_profiles.owner_id"],
            ondelete="CASCADE",
            name="fk_conversation_owned_profile",
        ),
        ForeignKeyConstraint(
            ["snapshot_id", "profile_id", "snapshot_revision"],
            [
                "chart_snapshots.id",
                "chart_snapshots.profile_id",
                "chart_snapshots.profile_revision",
            ],
            ondelete="CASCADE",
            name="fk_conversation_snapshot",
        ),
        CheckConstraint(
            "(scope = 'general' AND snapshot_id IS NULL AND profile_id IS NULL "
            "AND snapshot_revision IS NULL) OR "
            "(scope = 'chart' AND snapshot_id IS NOT NULL AND profile_id IS NOT NULL "
            "AND snapshot_revision > 0 AND snapshot_revision IS NOT NULL)",
            name="ck_conversation_scope",
        ),
        CheckConstraint(
            f"revision > 0 AND turn_count BETWEEN 0 AND {TURN_LIMIT}",
            name="ck_conversation_revision",
        ),
        CheckConstraint(
            f"length(title_enc) BETWEEN 1 AND {TITLE_BYTES}", name="ck_conversation_title_size"
        ),
        Index("ix_conversation_owner_activity", "owner_id", "updated_at", "id"),
        Index("ix_conversation_expiration", "expires_at", "id"),
        Index("ix_conversation_snapshot", "snapshot_id"),
        Index("ix_conversation_profile", "profile_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    owner_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    scope: Mapped[str] = mapped_column(String(12), nullable=False)
    snapshot_id: Mapped[UUID | None] = mapped_column(Uuid)
    profile_id: Mapped[UUID | None] = mapped_column(Uuid)
    snapshot_revision: Mapped[int | None] = mapped_column(Integer)
    title_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    turn_count: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ConversationTurn(Base):
    __tablename__ = "assistant_conversation_turns"
    __table_args__ = (
        UniqueConstraint("conversation_id", "position", name="uq_conversation_turn_position"),
        UniqueConstraint("conversation_id", "request_id", name="uq_conversation_turn_request"),
        CheckConstraint(
            f"position BETWEEN 1 AND {TURN_LIMIT}", name="ck_conversation_turn_position"
        ),
        CheckConstraint(
            f"length(payload_enc) BETWEEN 1 AND {TURN_BYTES}", name="ck_conversation_turn_size"
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    conversation_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("assistant_conversations.id", ondelete="CASCADE"), nullable=False
    )
    request_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    payload_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)

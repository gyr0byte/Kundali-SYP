"""Private ledger for the synthetic practitioner publication lifecycle."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import JSON, DateTime, ForeignKey, ForeignKeyConstraint, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Tier1Publication(Base):
    __tablename__ = "tier1_publications"
    __table_args__ = (
        Index("ix_tier1_authorizer", "authorizer_id"),
        ForeignKeyConstraint(
            ["contribution_id", "revision"],
            [
                "knowledge_contribution_revisions.contribution_id",
                "knowledge_contribution_revisions.revision",
            ],
            ondelete="CASCADE",
        ),
    )

    contribution_id: Mapped[UUID] = mapped_column(primary_key=True)
    revision: Mapped[int]
    source_id: Mapped[str] = mapped_column(String(80), unique=True)
    permission: Mapped[dict[str, object]] = mapped_column(JSON)
    authorization: Mapped[dict[str, object] | None] = mapped_column(
        "release_authorization", JSON(none_as_null=True)
    )
    authorizer_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

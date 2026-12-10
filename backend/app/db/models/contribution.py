"""Private practitioner drafts and exact submitted revisions."""

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class KnowledgeContribution(Base):
    __tablename__ = "knowledge_contributions"
    __table_args__ = (
        sa.CheckConstraint(
            "status IN ('draft','submitted','accepted','changes_requested','rejected','withdrawn')"
            " AND version > 0 AND current_revision >= 0"
            " AND (status = 'draft') = (draft IS NOT NULL)"
            " AND (status = 'withdrawn') = (attribution_withdrawn_at IS NOT NULL)"
            " AND (status = 'draft' OR current_revision > 0)",
            name="ck_knowledge_contribution_state",
        ),
        sa.Index("ix_knowledge_contribution_owner", "owner_id", "updated_at", "id"),
        sa.Index("ix_knowledge_contribution_queue", "status", "updated_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(sa.String(20))
    version: Mapped[int]
    current_revision: Mapped[int]
    draft: Mapped[dict[str, Any] | None] = mapped_column(sa.JSON(none_as_null=True))
    updated_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
    attribution_withdrawn_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True))


class KnowledgeContributionRevision(Base):
    __tablename__ = "knowledge_contribution_revisions"
    __table_args__ = (
        sa.CheckConstraint("revision > 0", name="ck_knowledge_contribution_revision"),
        sa.CheckConstraint(
            "(decision IS NULL AND decided_at IS NULL AND reason IS NULL AND decided_by IS NULL)"
            " OR (decision IS NOT NULL AND decision IN ('accepted','changes_requested','rejected')"
            " AND decided_at IS NOT NULL AND (decision = 'accepted' OR reason IS NOT NULL))",
            name="ck_knowledge_contribution_decision",
        ),
        sa.Index("ix_knowledge_contribution_decider", "decided_by"),
    )

    contribution_id: Mapped[UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("knowledge_contributions.id", ondelete="CASCADE"), primary_key=True
    )
    revision: Mapped[int] = mapped_column(primary_key=True)
    content: Mapped[dict[str, Any]] = mapped_column(sa.JSON)
    rights: Mapped[dict[str, Any]] = mapped_column(sa.JSON)
    credential_approved_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
    decision: Mapped[str | None] = mapped_column(sa.String(20), server_default=sa.FetchedValue())
    reason: Mapped[str | None] = mapped_column(sa.String(1000), server_default=sa.FetchedValue())
    decided_at: Mapped[datetime | None] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.FetchedValue()
    )
    decided_by: Mapped[UUID | None] = mapped_column(
        sa.Uuid, sa.ForeignKey("users.id", ondelete="SET NULL"), server_default=sa.FetchedValue()
    )

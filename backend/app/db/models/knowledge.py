"""Versioned, shared editorial material and exact-text display approvals."""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, PortableJSON


class KnowledgeSource(Base):
    __tablename__ = "knowledge_sources"
    __table_args__ = (
        ForeignKeyConstraint(
            ["source_id", "supersedes_version"],
            ["knowledge_sources.source_id", "knowledge_sources.version"],
        ),
        CheckConstraint("version > 0", name="ck_knowledge_source_version"),
        CheckConstraint(
            "(tier IN (2, 3) AND source_id NOT LIKE 'tier1-contribution-%') OR "
            "(tier = 1 AND source_id LIKE 'tier1-contribution-%' AND length(source_id) = 51 "
            "AND version = 1)",
            name="ck_knowledge_source_tier",
        ),
        CheckConstraint("collection IN ('production', 'test')", name="ck_knowledge_collection"),
        CheckConstraint(
            "rights_status IN ('public_domain_mark', 'licensed', 'project_owned', "
            "'unresolved', 'excluded')",
            name="ck_knowledge_rights",
        ),
        CheckConstraint(
            "(version = 1 AND supersedes_version IS NULL) OR "
            "(version > 1 AND supersedes_version IS NOT NULL AND supersedes_version = version - 1)",
            name="ck_knowledge_source_supersedes",
        ),
        CheckConstraint(
            "rights_clearance_status IN ('pending', 'cleared', 'rejected', 'withdrawn') "
            "AND (rights_clearance_status = 'pending' OR "
            "(rights_cleared_at IS NOT NULL AND rights_clearance_reference IS NOT NULL)) "
            "AND (rights_clearance_status <> 'cleared' OR "
            "(collection = 'production' AND "
            "rights_status IN ('public_domain_mark', 'licensed', 'project_owned'))) "
            "AND (rights_clearance_status <> 'withdrawn' OR "
            "(rights_status = 'excluded' AND NOT enabled))",
            name="ck_knowledge_source_rights_clearance",
        ),
        CheckConstraint(
            "(withdrawn_at IS NULL AND withdrawal_reason IS NULL) "
            "OR (withdrawn_at IS NOT NULL AND withdrawal_reason IS NOT NULL AND NOT enabled)",
            name="ck_knowledge_source_withdrawal",
        ),
        CheckConstraint(
            "NOT enabled OR (collection = 'production' AND "
            "rights_status IN ('public_domain_mark', 'licensed', 'project_owned') AND "
            "rights_clearance_status = 'cleared' AND rights_cleared_at IS NOT NULL AND "
            "rights_clearance_reference IS NOT NULL AND publication_review IS NOT NULL AND "
            "published_at IS NOT NULL AND withdrawn_at IS NULL)",
            name="ck_knowledge_source_publication",
        ),
        Index(
            "uq_knowledge_enabled_source",
            "source_id",
            unique=True,
            postgresql_where=text("enabled"),
            sqlite_where=text("enabled"),
        ),
    )

    source_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True)
    supersedes_version: Mapped[int | None]
    tier: Mapped[int]
    collection: Mapped[str] = mapped_column(String(12))
    rights_status: Mapped[str] = mapped_column(String(24))
    rights_clearance_status: Mapped[str] = mapped_column(
        String(16), default="pending", server_default=text("'pending'")
    )
    rights_cleared_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey(
            "users.id",
            name="fk_knowledge_sources_rights_cleared_by",
            ondelete="SET NULL",
        ),
        nullable=True,
    )
    rights_cleared_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    rights_clearance_reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    bibliography: Mapped[dict[str, object]] = mapped_column(PortableJSON)
    rights: Mapped[dict[str, object]] = mapped_column(PortableJSON)
    artifact_sha256: Mapped[str] = mapped_column(String(64))
    content_sha256: Mapped[str] = mapped_column(String(64))
    manifest_sha256: Mapped[str] = mapped_column(String(64))
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    publication_review: Mapped[str | None] = mapped_column(Text)
    published_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey(
            "users.id",
            name="fk_knowledge_sources_published_by",
            ondelete="SET NULL",
        ),
        nullable=True,
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    withdrawn_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey(
            "users.id",
            name="fk_knowledge_sources_withdrawn_by",
            ondelete="SET NULL",
        ),
        nullable=True,
    )
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    withdrawal_reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"
    __table_args__ = (
        UniqueConstraint("source_id", "source_version", "chunk_key", name="uq_knowledge_chunk_key"),
        ForeignKeyConstraint(
            ["source_id", "source_version"],
            ["knowledge_sources.source_id", "knowledge_sources.version"],
        ),
        CheckConstraint("source_version > 0 AND revision > 0", name="ck_knowledge_chunk_version"),
        CheckConstraint(
            "editorial_status IN ('pending', 'approved', 'rejected') AND "
            "(editorial_status <> 'approved' OR "
            "(editorial_review IS NOT NULL AND editorial_reviewed_at IS NOT NULL))",
            name="ck_knowledge_chunk_review",
        ),
        Index("ix_knowledge_chunks_topic_source", "topic", "source_id", "source_version"),
        Index("uq_knowledge_chunk_checksum", "citation_id", "content_sha256", unique=True),
        Index(
            "uq_knowledge_chunk_approval_binding",
            "citation_id",
            "source_id",
            "source_version",
            "content_sha256",
            "language",
            unique=True,
        ),
    )

    citation_id: Mapped[str] = mapped_column(String(200), primary_key=True)
    source_id: Mapped[str] = mapped_column(String(80))
    source_version: Mapped[int]
    chunk_key: Mapped[str] = mapped_column(String(80))
    revision: Mapped[int]
    language: Mapped[str] = mapped_column(String(35))
    topic: Mapped[str] = mapped_column(String(24))
    tradition: Mapped[str] = mapped_column(String(100))
    locator: Mapped[dict[str, object]] = mapped_column(PortableJSON)
    applicability: Mapped[dict[str, object]] = mapped_column(PortableJSON)
    content: Mapped[str] = mapped_column(Text)
    content_sha256: Mapped[str] = mapped_column(String(64))
    editorial_status: Mapped[str] = mapped_column(
        String(12), default="pending", server_default=text("'pending'")
    )
    editorial_review: Mapped[str | None] = mapped_column(Text)
    editorial_reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey(
            "users.id",
            name="fk_knowledge_chunks_editorial_reviewed_by",
            ondelete="SET NULL",
        ),
        nullable=True,
    )
    editorial_reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class KnowledgeDisplayApproval(Base):
    """Persistent exact-text display approval bound to immutable citation, digest, and language."""

    __tablename__ = "knowledge_display_approvals"
    __table_args__ = (
        ForeignKeyConstraint(
            ["citation_id", "source_id", "source_version", "content_sha256", "language"],
            [
                "knowledge_chunks.citation_id",
                "knowledge_chunks.source_id",
                "knowledge_chunks.source_version",
                "knowledge_chunks.content_sha256",
                "knowledge_chunks.language",
            ],
            name="fk_knowledge_display_approvals_chunk",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["source_id", "source_version"],
            ["knowledge_sources.source_id", "knowledge_sources.version"],
            name="fk_knowledge_display_approvals_source",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "source_version > 0 AND length(content_sha256) = 64",
            name="ck_knowledge_display_approval_binding",
        ),
        CheckConstraint(
            "status IN ('active', 'revoked', 'superseded')",
            name="ck_knowledge_display_approval_status",
        ),
        CheckConstraint(
            "(status = 'active' AND revoked_at IS NULL AND revocation_reason IS NULL) "
            "OR (status IN ('revoked', 'superseded') AND revoked_at IS NOT NULL "
            "AND revocation_reason IS NOT NULL)",
            name="ck_knowledge_display_approval_lifecycle",
        ),
        Index(
            "uq_knowledge_active_display_approval",
            "citation_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
            sqlite_where=text("status = 'active'"),
        ),
        Index(
            "ix_knowledge_display_approvals_source_status",
            "source_id",
            "source_version",
            "status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    citation_id: Mapped[str] = mapped_column(String(200), nullable=False)
    source_id: Mapped[str] = mapped_column(String(80), nullable=False)
    source_version: Mapped[int] = mapped_column(Integer, nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    language: Mapped[str] = mapped_column(String(35), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), default="active", server_default=text("'active'"), nullable=False
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey(
            "users.id",
            name="fk_knowledge_display_approvals_approved_by",
            ondelete="SET NULL",
        ),
        nullable=True,
    )
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    review_reference: Mapped[str] = mapped_column(Text, nullable=False)
    revoked_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey(
            "users.id",
            name="fk_knowledge_display_approvals_revoked_by",
            ondelete="SET NULL",
        ),
        nullable=True,
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revocation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

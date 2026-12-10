"""Exact promotion bindings and the future release permission contract."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, StringConstraints

from app.knowledge.chunking import Applicability
from app.knowledge.provenance import (
    CONTRIBUTION_SOURCE_PREFIX,
    SERVING_USES,
    Digest,
    Key,
    Label,
    Record,
    Version,
    sha256,
)

PromotionBlocker = Literal[
    "credential_unavailable",
    "attribution_changed",
    "editorial_independence_unverified",
    "publication_permission_required",
    "publication_authorization_required",
    "duplicate_release",
    "tier1_lifecycle_unqualified",
]
Jurisdiction = Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")]


class PromotionBinding(Record):
    contribution_id: UUID
    revision: Version
    digest: Digest
    language: Literal["en", "ne"]
    applicability: Applicability
    attribution: Label
    credential_approved_at: AwareDatetime


class PublicationPermission(Record):
    """A future trusted contributor grant. No HTTP route accepts this record."""

    binding: PromotionBinding
    terms_version: Key
    grant_reference: Key
    uses: frozenset[Literal["reproduce", "redistribute", "adapt"]]
    audience: Literal["academic", "public"]
    jurisdictions: frozenset[Jurisdiction] = Field(min_length=1, max_length=40)
    granted_at: AwareDatetime
    expires_at: AwareDatetime | None = None
    withdrawn_at: AwareDatetime | None = None


class PublicationAuthorization(Record):
    """An independent future authorization of the exact grant and release scope."""

    binding: PromotionBinding
    grant_reference: Key
    authorization_reference: Key
    audience: Literal["academic", "public"]
    jurisdictions: frozenset[Jurisdiction] = Field(min_length=1, max_length=40)
    authorized_by: UUID
    authorized_at: AwareDatetime
    revoked_at: AwareDatetime | None = None


def promotion_source_id(contribution_id: UUID) -> str:
    """Reserve one source lineage per contribution using its private random ID."""
    return CONTRIBUTION_SOURCE_PREFIX + sha256(contribution_id.bytes)[:32]


def qualification_blockers(
    binding: PromotionBinding,
    *,
    owner_id: UUID,
    now: datetime,
    release_exists: bool,
    permission: PublicationPermission | None = None,
    authorization: PublicationAuthorization | None = None,
    lifecycle_qualified: bool = False,
) -> list[PromotionBlocker]:
    """Check supplied trusted evidence. Release wiring remains gated in this milestone."""
    blockers: list[PromotionBlocker] = []
    if release_exists:
        blockers.append("duplicate_release")
    if (
        permission is None
        or permission.binding != binding
        or permission.terms_version == "academic-contribution-v1"
        or not SERVING_USES <= permission.uses
        or not binding.credential_approved_at <= permission.granted_at <= now
        or permission.withdrawn_at is not None
        or (permission.expires_at is not None and permission.expires_at <= now)
    ):
        blockers.extend(("publication_permission_required", "publication_authorization_required"))
    elif (
        authorization is None
        or authorization.binding != binding
        or authorization.grant_reference != permission.grant_reference
        or authorization.audience != permission.audience
        or authorization.jurisdictions != permission.jurisdictions
        or authorization.authorized_by == owner_id
        or not permission.granted_at <= authorization.authorized_at <= now
        or authorization.revoked_at is not None
    ):
        blockers.append("publication_authorization_required")
    if not lifecycle_qualified:
        blockers.append("tier1_lifecycle_unqualified")
    return blockers

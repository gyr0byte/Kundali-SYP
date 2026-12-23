"""Public request and response contracts for locally selected chat."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, StringConstraints, model_validator

from app.ai.guardrails import MAX_QUESTION_CHARS
from app.ai.overview_scope import Topic
from app.ai.rendering import FallbackCode
from app.ai.schemas import (
    ActiveDashaClaim,
    CitationReference,
    ClaimKind,
    GeneralExplanation,
    Interpretation,
    Locale,
    ReviewableClaim,
)
from app.ai.validator import claim_identity
from app.db.models.profile import TimeCertainty
from app.knowledge.chunking import Applicability, DashaRule, HouseGeneral, NakshatraRule, PadaRule
from app.knowledge.provenance import Digest, Label, Language, Record, Version, sha256
from app.knowledge.retrieval import matches_target

MAX_CHAT_BODY_BYTES = 4096
MAX_CHAT_RESPONSE_BYTES = 12 * 1024
MAX_CHAT_PASSAGE_CHARS = 1200
MAX_CHAT_PARTS = 3


class Question(Record):
    question: Annotated[
        str,
        StringConstraints(
            strict=True, strip_whitespace=True, min_length=1, max_length=MAX_QUESTION_CHARS
        ),
    ]
    language: Locale = "en"


class ContextQuestion(Question):
    capability: Literal["division", "formation", "milan", "day", "event", "ingress"]


class ChatRequest(Question):
    context_token: str | None = Field(default=None, max_length=2048, exclude=True, repr=False)
    snapshot_id: UUID | None = None


class ChatClaim(Record):
    kind: ClaimKind
    target: Applicability
    text: str = Field(min_length=1, max_length=400)
    conditional: bool
    citation_id: CitationReference | None = None


class ChatCitation(Record):
    citation_id: CitationReference
    source_version: Version
    language: Language
    tier: Literal[1, 2, 3]
    title: Label
    author: Label | None = None
    edition: Label | None = None
    chapter: Label | None = None
    page: Label | None = None
    verse: Label | None = None
    attribution: Label


class ChatSnapshotContext(Record):
    snapshot_id: UUID
    is_current_profile_revision: bool
    time_certainty: TimeCertainty


class ChatResponse(Record):
    language: Locale
    outcome: Literal["answered"] | FallbackCode
    answer: str = Field(min_length=1, max_length=2000)
    approved_passage: str | None = Field(
        default=None, min_length=1, max_length=MAX_CHAT_PASSAGE_CHARS
    )
    claims: tuple[ChatClaim, ...] = Field(default=(), max_length=1)
    citations: tuple[ChatCitation, ...] = Field(default=(), max_length=1)
    disclaimer: Annotated[str, Field(max_length=400)] | None = None
    snapshot: ChatSnapshotContext | None = None
    evaluated_at: datetime | None = None
    reviewable_claim: ReviewableClaim | None = None


class CalculationResponse(ChatResponse):
    """Aggregate or derived result outside the reviewable claim vocabulary."""

    calculation: Literal[
        "get_house_details", "get_divisional_placement", "get_dasha_timeline", "get_transit_details"
    ]
    outcome: Literal["answered"] = "answered"
    snapshot: ChatSnapshotContext
    answer: str = Field(min_length=1, max_length=400)
    disclaimer: str = Field(min_length=1, max_length=400)


class ChatPartCitation(ChatCitation):
    applicability: Applicability
    content_sha256: Digest


class SupportedChatPart(Record):
    id: Literal["part-1", "part-2", "part-3"]
    disposition: Literal["supported"] = "supported"
    claim: ChatClaim
    snapshot: ChatSnapshotContext | None = None
    evaluated_at: AwareDatetime | None = None
    citation: ChatPartCitation | None = None
    approved_passage: str | None = Field(
        default=None, min_length=1, max_length=MAX_CHAT_PASSAGE_CHARS
    )
    reviewable_claim: ReviewableClaim

    @model_validator(mode="after")
    def verify_binding(self) -> "SupportedChatPart":
        review = self.reviewable_claim
        basis = review.basis if isinstance(review, Interpretation) else review
        general = isinstance(basis, GeneralExplanation)
        certainty = None if isinstance(basis, GeneralExplanation) else basis.certainty
        conditional = certainty == "approximate"
        if (
            self.claim.kind != review.kind
            or self.claim.target != basis.target
            or self.claim.conditional != conditional
            or (self.snapshot is None) != general
            or (self.snapshot is not None and self.snapshot.time_certainty != certainty)
            or isinstance(review, Interpretation)
            and (review.kind == "conditional_interpretation") != conditional
            or self.evaluated_at
            != (basis.evaluated_at if isinstance(basis, ActiveDashaClaim) else None)
        ):
            raise ValueError("Inconsistent part context")
        if isinstance(review, GeneralExplanation | Interpretation):
            if (
                self.citation is None
                or self.approved_passage is None
                or self.claim.citation_id != review.citation_id
                or self.citation.citation_id != review.citation_id
                or not matches_target(self.citation.applicability, basis.target)
                or self.citation.content_sha256 != sha256(self.approved_passage.encode("utf-8"))
            ):
                raise ValueError("Inconsistent part citation")
        elif any((self.claim.citation_id, self.citation, self.approved_passage)):
            raise ValueError("Unexpected citation for calculated fact")
        return self


class UnavailableChatPart(Record):
    id: Literal["part-1", "part-2", "part-3"]
    disposition: Literal["unavailable"] = "unavailable"
    reason: Literal[
        "unsupported_request",
        "insufficient_knowledge",
        "uncertain_birth_time",
        "snapshot_required",
        "dasha_unavailable",
    ]
    message: str = Field(min_length=1, max_length=400)


ChatPart = Annotated[SupportedChatPart | UnavailableChatPart, Field(discriminator="disposition")]


class Overview(Record):
    topic: Topic
    snapshot: ChatSnapshotContext
    evaluated_at: AwareDatetime | None
    method: str = Field(min_length=1, max_length=220)
    title: str = Field(min_length=1, max_length=80)
    lines: tuple[str, ...] = Field(min_length=1, max_length=16)
    limitation: str = Field(min_length=1, max_length=400)

    @model_validator(mode="after")
    def validate_scope(self) -> "Overview":
        if (
            (self.topic.timed or self.topic.kind == "transits") != (self.evaluated_at is not None)
            or not self.snapshot.is_current_profile_revision
            or any(not line or len(line) > 400 for line in self.lines)
        ):
            raise ValueError("Invalid overview")
        return self


class MultipartChatResponse(Record):
    overview: Overview | None = Field(default=None, exclude_if=lambda value: value is None)
    format: Literal["parts-v1"] = "parts-v1"
    language: Locale
    outcome: Literal["answered", "partial", "unavailable", "fallback"]
    parts: tuple[ChatPart, ...] = Field(default=(), max_length=MAX_CHAT_PARTS)
    fallback_code: FallbackCode | None = None
    message: str | None = Field(default=None, min_length=1, max_length=400)
    disclaimer: str | None = Field(max_length=400)

    @model_validator(mode="after")
    def verify_response(self) -> "MultipartChatResponse":
        supported = [part for part in self.parts if isinstance(part, SupportedChatPart)]
        expected = (
            "fallback"
            if not self.parts
            else "unavailable"
            if not supported
            else "answered"
            if len(supported) == len(self.parts)
            else "partial"
        )
        if self.overview:
            if len(self.parts) > 2 or any(
                (
                    p.snapshot != self.overview.snapshot
                    and not (
                        p.id == "part-1"
                        and self.overview.topic.kind
                        in {"career", "education", "relationships", "house"}
                        and isinstance(p.claim.target, HouseGeneral)
                        and p.claim.target.house == self.overview.topic.house_number
                        and isinstance(p.reviewable_claim, GeneralExplanation)
                    )
                )
                or (p.evaluated_at and p.evaluated_at != self.overview.evaluated_at)
                for p in supported
            ):
                raise ValueError("Unbound overview")
            expected = "answered" if len(supported) == len(self.parts) else "partial"
        fallback = expected == "fallback"
        if (
            self.outcome != expected
            or (self.fallback_code is not None) != fallback
            or (self.message is not None) != fallback
            or (self.disclaimer is None) != (self.fallback_code == FallbackCode.CRISIS_SUPPORT)
            or any(part.id != f"part-{index}" for index, part in enumerate(self.parts, 1))
            or len({claim_identity(part.reviewable_claim) for part in supported}) != len(supported)
            or len({part.snapshot for part in supported if part.snapshot is not None}) > 1
            or len({part.evaluated_at for part in supported if part.evaluated_at is not None}) > 1
        ):
            raise ValueError("Inconsistent multi-part response")
        properties: dict[tuple[str, str], object] = {}
        for part in supported:
            if part.snapshot is None:
                continue
            target = part.claim.target
            subject: str
            if isinstance(target, DashaRule):
                subject = target.level
            elif isinstance(target, NakshatraRule | PadaRule):
                subject = target.body
            else:
                subject = str(getattr(target, "planet", ""))
            for attribute, value in target.model_dump().items():
                if attribute in {
                    "house",
                    "sign",
                    "dignity",
                    "nakshatra",
                    "pada",
                    "lord",
                    "parent_lord",
                }:
                    if properties.setdefault((subject, attribute), value) != value:
                        raise ValueError("Conflicting chart properties across parts")
        return self


class GeneratedPart(Record):
    part_id: Literal["part-1", "part-2", "part-3"]
    explanation: str = Field(min_length=1, max_length=500)
    caveat: str = Field(min_length=1, max_length=200)


class PersonalizedResponse(MultipartChatResponse):
    generation: Literal["personalized", "fallback"]
    explanations: tuple[GeneratedPart, ...] = Field(max_length=3)

    @model_validator(mode="after")
    def bound(self) -> "PersonalizedResponse":
        eligible = {
            part.id
            for part in self.parts
            if isinstance(part, SupportedChatPart)
            and part.citation
            and part.citation.language == self.language
            and not part.claim.conditional
            and (not part.snapshot or part.snapshot.is_current_profile_revision)
        }
        ids = {item.part_id for item in self.explanations}
        if (
            (self.generation == "personalized") != bool(ids)
            or len(ids) != len(self.explanations)
            or not ids <= eligible
        ):
            raise ValueError("Unbound explanation")
        return self


class QualifiedResponse(MultipartChatResponse):
    generation: Literal["generated", "fallback"]
    explanation: str | None = Field(default=None, min_length=1, max_length=500)
    caveat: str | None = Field(default=None, min_length=1, max_length=200)

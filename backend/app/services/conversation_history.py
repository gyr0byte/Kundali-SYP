"""Authenticated storage envelopes and reconstruction of historical assistant claims."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field
from sqlalchemy.orm import Session

from app.ai.chart_tools import Context
from app.ai.conversation_context import Reference
from app.ai.embeddings import EmbeddingQuery
from app.ai.evidence_adequacy import is_reference_only
from app.ai.intent import (
    AuthorizedEvidence,
    IntentResolution,
    intent_search,
    project_authorized_evidence,
)
from app.ai.overview import build_overview, compose_topic
from app.ai.overview_scope import Topic
from app.ai.rendering import FallbackCode, disclaimer_text, fallback_text
from app.ai.response_planning import response_evidence, screen_question
from app.ai.schemas import (
    ActiveDashaClaim,
    GeneralExplanation,
    Interpretation,
    Locale,
    Reading,
    ReviewableClaim,
)
from app.ai.validator import GroundingEvidence, validate_reading
from app.api.schemas.chart import ChartSnapshotResponse, SnapshotResponse
from app.api.schemas.chat import (
    MAX_CHAT_PARTS,
    MAX_CHAT_PASSAGE_CHARS,
    MAX_CHAT_RESPONSE_BYTES,
    CalculationResponse,
    ChatPart,
    ChatSnapshotContext,
    MultipartChatResponse,
    UnavailableChatPart,
)
from app.api.schemas.conversation import PartId, Question, Scope, Title, TurnInput
from app.calc.dasha import DashaInputError
from app.core.clock import ensure_utc
from app.core.security import decrypt_text, encrypt_text
from app.db.models import Conversation, ConversationTurn
from app.knowledge.provenance import Digest, Record, canonical_bytes, sha256
from app.knowledge.retrieval import Evaluation, Match, approved_current_matches
from app.services.chat_service import render_supported_part
from app.services.dasha_service import derive_snapshot_dasha


class ConversationBinding(Record):
    id: UUID
    owner_id: UUID
    scope: Scope
    snapshot_id: UUID | None
    profile_id: UUID | None
    snapshot_revision: int | None
    created_at: AwareDatetime


class StoredTitle(Record):
    version: Literal[1] = 1
    binding: ConversationBinding
    title: Title
    snapshot_digest: Digest | None


class StoredCitation(Record):
    approval_id: UUID
    source_version: int
    content_sha256: Digest


class StoredClaim(Record):
    disposition: Literal["supported"] = "supported"
    id: PartId
    claim: ReviewableClaim
    citation: StoredCitation | None


class StoredUnavailable(Record):
    disposition: Literal["unavailable"] = "unavailable"
    id: PartId
    reason: Literal[
        "unsupported_request",
        "insufficient_knowledge",
        "uncertain_birth_time",
        "snapshot_required",
        "dasha_unavailable",
    ]


class StoredCalculation(Record):
    disposition: Literal["calculation"] = "calculation"
    reference: Reference
    evaluated_at: AwareDatetime | None
    digest: Digest


class StoredOverview(Record):
    disposition: Literal["overview"] = "overview"
    topic: Topic
    evaluated_at: AwareDatetime | None
    digest: Digest


StoredPart = Annotated[
    StoredOverview | StoredCalculation | StoredClaim | StoredUnavailable,
    Field(discriminator="disposition"),
]


class StoredTurn(Record):
    version: Literal[1] = 1
    format: Literal["parts-v1"] = "parts-v1"
    binding: ConversationBinding
    id: UUID
    request_id: UUID
    position: int
    created_at: AwareDatetime
    submission: TurnInput
    resolved_question: Question | None = None
    parts: tuple[StoredPart, ...] = Field(min_length=1, max_length=MAX_CHAT_PARTS)

    @property
    def question(self) -> str:
        original = self.submission.question or self.resolved_question
        if original is None:
            raise ValueError("Missing conversation question")
        return original


def binding(row: Conversation) -> ConversationBinding:
    return ConversationBinding.model_validate(
        dict(
            id=row.id,
            owner_id=row.owner_id,
            scope=row.scope,
            snapshot_id=row.snapshot_id,
            profile_id=row.profile_id,
            snapshot_revision=row.snapshot_revision,
            created_at=ensure_utc(row.created_at),
        )
    )


def seal_title(row: Conversation, title: str, snapshot_digest: str | None, key: str) -> bytes:
    value = StoredTitle(binding=binding(row), title=title, snapshot_digest=snapshot_digest)
    return encrypt_text(value.model_dump_json(), key)


def read_title(row: Conversation, key: str) -> StoredTitle:
    value = StoredTitle.model_validate_json(decrypt_text(row.title_enc, key))
    if value.binding != binding(row) or (value.snapshot_digest is None) != (
        row.snapshot_id is None
    ):
        raise ValueError("Conversation title binding failed")
    return value


def seal_turn(
    row: Conversation,
    turn: ConversationTurn,
    submission: TurnInput,
    question: str,
    response: MultipartChatResponse | CalculationResponse,
    approval_ids: dict[str, UUID],
    key: str,
    calculation: Reference | None = None,
) -> bytes:
    if type(response) not in (MultipartChatResponse, CalculationResponse):
        raise ValueError("Only deterministic responses can enter saved history")
    parts: list[StoredPart] = []
    if isinstance(response, MultipartChatResponse) and response.overview:
        summary = response.overview
        parts.append(
            StoredOverview(
                topic=summary.topic,
                evaluated_at=summary.evaluated_at,
                digest=sha256(summary.model_dump_json().encode()),
            )
        )
    if isinstance(response, CalculationResponse):
        if not calculation or calculation.name != response.calculation:
            raise ValueError("Missing calculation binding")
        parts.append(
            StoredCalculation(
                reference=calculation,
                evaluated_at=response.evaluated_at,
                digest=sha256(response.answer.encode()),
            )
        )
    for part in response.parts if isinstance(response, MultipartChatResponse) else ():
        if isinstance(part, UnavailableChatPart):
            parts.append(StoredUnavailable(id=part.id, reason=part.reason))
        else:
            citation = (
                StoredCitation(
                    approval_id=approval_ids[part.id],
                    source_version=part.citation.source_version,
                    content_sha256=part.citation.content_sha256,
                )
                if part.citation
                else None
            )
            parts.append(StoredClaim(id=part.id, claim=part.reviewable_claim, citation=citation))
    value = StoredTurn.model_validate(
        dict(
            binding=binding(row),
            id=turn.id,
            request_id=turn.request_id,
            position=turn.position,
            created_at=ensure_utc(turn.created_at),
            submission=submission,
            resolved_question=question if submission.follow_up else None,
            parts=tuple(parts),
        )
    )
    return encrypt_text(value.model_dump_json(), key)


def read_turn(row: Conversation, turn: ConversationTurn, key: str) -> StoredTurn:
    value = StoredTurn.model_validate_json(decrypt_text(turn.payload_enc, key))
    if (
        value.binding != binding(row)
        or value.id != turn.id
        or value.request_id != turn.request_id
        or value.position != turn.position
        or value.created_at != ensure_utc(turn.created_at)
        or turn.conversation_id != row.id
    ):
        raise ValueError("Conversation turn binding failed")
    return value


def _reconstruct_claim(
    db: Session, part: StoredClaim, snapshot: SnapshotResponse | None, language: Locale
) -> ChatPart | None:
    claim = part.claim
    basis = claim.basis if isinstance(claim, Interpretation) else claim
    general = isinstance(basis, GeneralExplanation)
    chart = None if general else snapshot
    dasha = None
    evaluation = None
    context = None
    authorized = AuthorizedEvidence()
    if not general:
        if not isinstance(chart, ChartSnapshotResponse):
            return None
        if isinstance(basis, ActiveDashaClaim):
            try:
                dasha = derive_snapshot_dasha(chart, basis.evaluated_at)
            except DashaInputError:
                return None
            evaluation = Evaluation(snapshot_id=chart.snapshot_id, instant=basis.evaluated_at)
        authorized = project_authorized_evidence(chart, dasha)
        context = ChatSnapshotContext(
            snapshot_id=chart.snapshot_id,
            time_certainty=chart.time_certainty,
            is_current_profile_revision=chart.is_current_profile_revision,
        )
    target = EmbeddingQuery(targets=(basis.target,))
    intent = IntentResolution("resolved", scope="general" if general else "chart", intent=target)
    match: Match | None = None
    if isinstance(claim, GeneralExplanation | Interpretation):
        if part.citation is None:
            return None
        search = intent_search(target, authorized, query="", limit=1)
        match = next(
            approved_current_matches(
                db,
                search,
                citation_ids=(claim.citation_id,),
                require_explanation=True,
                max_content_chars=MAX_CHAT_PASSAGE_CHARS,
            ),
            None,
        )
        if (
            match is None
            or part.citation.approval_id != match.display_approval_id
            or part.citation.source_version != match.source_version
            or part.citation.content_sha256 != sha256(match.content.encode("utf-8"))
            or is_reference_only(match.content, match.applicability)
        ):
            return None
    elif part.citation is not None:
        return None
    reading = Reading(
        schema_version=1,
        language=language,
        snapshot_id=chart.snapshot_id if chart else None,
        claims=(claim,),
    )
    result = validate_reading(
        canonical_bytes(reading.model_dump(mode="json")),
        GroundingEvidence(intent, language, chart, dasha, evaluation, (match,) if match else ()),
    )
    if result.reading is None:
        return None
    return render_supported_part(claim, part.id, context, language, match)


def historical_calculation(
    turn: StoredTurn, snapshot: SnapshotResponse | None
) -> CalculationResponse | None:
    """Recompute only a single authenticated operation at its original instant."""
    part = turn.parts[0]
    if (
        not isinstance(snapshot, ChartSnapshotResponse)
        or not snapshot.is_current_profile_revision
        or len(turn.parts) != 1
        or not isinstance(part, StoredCalculation)
        or isinstance(screen_question(turn.question), FallbackCode)
    ):
        return None
    try:
        op = part.reference.resolve()
        if op.clause() is not None:
            return None
        at = part.evaluated_at or turn.created_at
        dasha = derive_snapshot_dasha(snapshot, at) if op.level else None
        evidence = response_evidence(snapshot, dasha, current_at=at)
        result = Context(snapshot, evidence, dasha, at, lambda _: (), 0).execute(op)
        if not result.summary or result.instant != part.evaluated_at:
            return None
        lang = turn.submission.language
        answer = result.summary[lang == "ne"]
        if sha256(answer.encode()) != part.digest:
            # Existing turns retain their original boundaries-only digest.
            if op.name != "get_dasha_timeline":
                return None
            detailed = Context(
                snapshot, evidence, dasha, at, lambda _: (), 0, show_remaining=True
            ).execute(op)
            if not detailed.summary:
                return None
            answer = detailed.summary[lang == "ne"]
            if sha256(answer.encode()) != part.digest:
                return None
        return CalculationResponse.model_validate(
            dict(
                calculation=op.name,
                language=lang,
                answer=answer,
                evaluated_at=result.instant,
                disclaimer=disclaimer_text(lang),
                snapshot=ChatSnapshotContext(
                    snapshot_id=snapshot.snapshot_id,
                    is_current_profile_revision=True,
                    time_certainty=snapshot.time_certainty,
                ),
            )
        )
    except Exception:
        return None


def reconstruct(
    db: Session, turn: StoredTurn, snapshot: SnapshotResponse | None
) -> MultipartChatResponse | None:
    """Withhold the old answer if any original supported part no longer passes."""
    if isinstance(screen_question(turn.question), FallbackCode):
        return None
    language = turn.submission.language
    parts: list[ChatPart] = []
    overview = None
    for part in turn.parts:
        if isinstance(part, StoredOverview):
            if parts or overview or not isinstance(snapshot, ChartSnapshotResponse):
                return None
            try:
                at = part.evaluated_at or turn.created_at
                dasha = derive_snapshot_dasha(snapshot, at) if part.topic.timed else None
                ctx = Context(
                    snapshot,
                    response_evidence(snapshot, dasha, current_at=at),
                    dasha,
                    at,
                    lambda _: (),
                    0,
                )
                overview = build_overview(ctx, part.topic, language).facts
                overview_digest = part.digest
            except Exception:
                return None
            continue
        if isinstance(part, StoredCalculation):
            return None
        if isinstance(part, StoredUnavailable):
            current: ChatPart | None = UnavailableChatPart(
                id=part.id,
                reason=part.reason,
                message=fallback_text(FallbackCode(part.reason), language),
            )
        else:
            current = _reconstruct_claim(db, part, snapshot, language)
        if current is None:
            return None
        parts.append(current)
    if overview and sha256(overview.model_dump_json().encode()) != overview_digest:
        # Rebuild newer topic wording only after reauthorizing every citation.
        overview = compose_topic(overview, tuple(parts), language)
        if sha256(overview.model_dump_json().encode()) != overview_digest:
            return None
    supported = sum(part.disposition == "supported" for part in parts)
    if not supported and not overview:
        return None
    response = MultipartChatResponse(
        overview=overview,
        language=language,
        outcome="answered" if supported == len(parts) else "partial",
        parts=tuple(parts),
        disclaimer=disclaimer_text(language),
    )
    return response if len(response.model_dump_json().encode()) <= MAX_CHAT_RESPONSE_BYTES else None

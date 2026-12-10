"""Reconstruct only the selected, currently releasable evidence for a report."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.ai.evidence_adequacy import is_reference_only
from app.ai.guardrails import passage_is_safe
from app.api.schemas.chat import SupportedChatPart
from app.api.schemas.moderation import PreviewInput, SavedSelection, SharedCitation, SharedEvidence
from app.calc.facts import ENGINE_VERSION
from app.core.config import Settings
from app.core.security import decrypt_text
from app.db.models import (
    Conversation,
    ConversationTurn,
    KnowledgeChunk,
    KnowledgeDisplayApproval,
    KnowledgeSource,
    ModerationEvidence,
    ModerationReport,
    ReviewSubmissionReason,
)
from app.knowledge.evidence_purpose import explains_rule, parse_explanation_rule
from app.knowledge.provenance import Record
from app.knowledge.retrieval import verify_display_approval
from app.services.chart_service import get_owned_snapshot_revisions
from app.services.conversation_history import StoredClaim, read_turn, reconstruct
from app.services.conversation_service import _context, _owned
from app.services.review_service import (
    ReviewInvalidEvidenceError,
    ReviewResourceNotFoundError,
    ReviewSubmissionRequest,
    _build_submission_evidence,
)


class EvidenceEnvelope(Record):
    report_id: UUID
    owner_id: UUID
    evidence_id: UUID
    snapshot_id: UUID | None
    turn_id: UUID | None
    approval_id: UUID | None
    validated_engine: str
    evidence: SharedEvidence


@dataclass(frozen=True)
class Candidate:
    evidence: SharedEvidence
    snapshot_id: UUID | None
    turn_id: UUID | None
    approval_id: UUID | None


def _eligible_approval(
    db: Session, citation: SharedCitation, expected: UUID | None = None
) -> UUID | None:
    stmt = (
        select(KnowledgeChunk, KnowledgeSource, KnowledgeDisplayApproval)
        .join(
            KnowledgeDisplayApproval,
            KnowledgeDisplayApproval.citation_id == KnowledgeChunk.citation_id,
        )
        .join(
            KnowledgeSource,
            and_(
                KnowledgeSource.source_id == KnowledgeChunk.source_id,
                KnowledgeSource.version == KnowledgeChunk.source_version,
            ),
        )
        .where(KnowledgeChunk.citation_id == citation.citation_id)
        .where(KnowledgeDisplayApproval.status == "active")
        .execution_options(populate_existing=True)
    )
    if expected is not None:
        stmt = stmt.where(KnowledgeDisplayApproval.id == expected)
    row = db.execute(stmt).one_or_none()
    if row is None:
        return None
    chunk, source, approval = row
    rule = parse_explanation_rule(chunk.applicability, topic=chunk.topic)
    if (
        rule is None
        or not verify_display_approval(chunk, source, approval, session=db)
        or not explains_rule(rule, approval.review_reference)
        or is_reference_only(chunk.content, rule)
        or not passage_is_safe(chunk.content)
        or (chunk.content, chunk.language, chunk.source_version, chunk.content_sha256)
        != (citation.passage, citation.language, citation.source_version, citation.content_sha256)
    ):
        return None
    return approval.id


def _saved_evidence(
    db: Session,
    request: PreviewInput,
    selected: SavedSelection,
    owner_id: UUID,
    settings: Settings,
    now: datetime,
) -> Candidate | None:
    conversation = _owned(db, selected.conversation_id, owner_id, now)
    turn = db.scalar(
        select(ConversationTurn).where(
            ConversationTurn.id == selected.turn_id,
            ConversationTurn.conversation_id == conversation.id,
        )
    )
    if turn is None:
        raise HTTPException(404, "Item not found")
    if not request.include_evidence:
        return None
    stored = read_turn(conversation, turn, settings.ENCRYPTION_KEY)
    selected_part = next(
        (
            part
            for part in stored.parts
            if isinstance(part, StoredClaim) and part.id == selected.part_id
        ),
        None,
    )
    if selected_part is None:
        return None
    _, chart = _context(db, conversation, settings)
    rebuilt = reconstruct(db, stored, chart)
    part = (
        next(
            (
                part
                for part in rebuilt.parts
                if isinstance(part, SupportedChatPart) and part.id == selected.part_id
            ),
            None,
        )
        if rebuilt
        else None
    )
    if part is None:
        return None
    source = part.citation
    citation = (
        SharedCitation(
            citation_id=source.citation_id,
            title=source.title,
            source_version=source.source_version,
            language=source.language,
            passage=part.approved_passage,
            content_sha256=source.content_sha256,
        )
        if source and part.approved_passage
        else None
    )
    approval_id = None
    if citation:
        approval_id = _eligible_approval(
            db, citation, selected_part.citation.approval_id if selected_part.citation else None
        )
        if approval_id is None or selected_part.citation is None:
            return None
    if request.scope == "citation" and citation is None:
        return None
    from app.api.schemas.chart import ChartSnapshotResponse

    answer = request.scope == "answer"
    return Candidate(
        SharedEvidence(
            language=rebuilt.language if rebuilt else stored.submission.language,
            answer=part.claim.text if answer else None,
            conditional=part.claim.conditional if answer else None,
            engine_version=chart.chart.engine_version
            if answer and part.snapshot and isinstance(chart, ChartSnapshotResponse)
            else None,
            citation=citation,
        ),
        conversation.snapshot_id,
        turn.id,
        approval_id,
    )


def build_candidate(
    db: Session, request: PreviewInput, owner_id: UUID, settings: Settings, now: datetime
) -> Candidate | None:
    selected = request.selection
    try:
        if isinstance(selected, SavedSelection):
            return _saved_evidence(db, request, selected, owner_id, settings, now)
        if selected is None:
            return None
        if (
            selected.snapshot_id
            and get_owned_snapshot_revisions(db, selected.snapshot_id, owner_id=owner_id) is None
        ):
            raise HTTPException(404, "Item not found")
        if not request.include_evidence:
            return None
        evidence = _build_submission_evidence(
            db,
            submitter_id=owner_id,
            settings=settings,
            approvals=None,
            require_explanation=True,
            request=ReviewSubmissionRequest(
                consent_granted=True,
                submission_reason=ReviewSubmissionReason.USER_FLAGGED,
                language=selected.language,
                snapshot_id=selected.snapshot_id,
                claim=selected.claim,
            ),
        )
        citation = None
        approval_id = None
        if evidence.sources:
            source = evidence.sources[0]
            citation = SharedCitation(
                citation_id=source.citation_id,
                title=source.title,
                source_version=source.source_version,
                language=source.language,
                passage=source.passage_text,
                content_sha256=source.content_sha256,
            )
            approval_id = _eligible_approval(db, citation)
            if approval_id is None:
                return None
        if request.scope == "citation" and citation is None:
            return None
        answer = request.scope == "answer"
        return Candidate(
            SharedEvidence(
                language=evidence.language,
                answer=evidence.claim.claim_text if answer else None,
                conditional=evidence.claim.conditional if answer else None,
                engine_version=evidence.conventions.engine_version
                if answer and evidence.conventions
                else None,
                citation=citation,
            ),
            selected.snapshot_id,
            None,
            approval_id,
        )
    except ReviewResourceNotFoundError:
        raise HTTPException(404, "Item not found") from None
    except (ValueError, ReviewInvalidEvidenceError):
        return None


def read_evidence(
    db: Session, report: ModerationReport, settings: Settings, now: datetime
) -> EvidenceEnvelope | None:
    if report.withdrawn_at is not None or not report.had_evidence:
        return None
    row = db.get(ModerationEvidence, report.id, populate_existing=True)
    if row is None:
        return None
    if (
        row.turn_id is not None
        and db.scalar(
            select(ConversationTurn.id)
            .join(Conversation)
            .where(
                ConversationTurn.id == row.turn_id,
                Conversation.owner_id == report.owner_id,
                Conversation.expires_at > now,
            )
        )
        is None
    ):
        return None
    try:
        packet = EvidenceEnvelope.model_validate_json(
            decrypt_text(row.payload_enc, settings.ENCRYPTION_KEY)
        )
    except ValueError:
        return None
    if (
        packet.report_id != report.id
        or packet.owner_id != report.owner_id
        or packet.validated_engine != ENGINE_VERSION
        or (packet.snapshot_id, packet.turn_id, packet.approval_id)
        != (row.snapshot_id, row.turn_id, row.approval_id)
    ):
        return None
    citation = packet.evidence.citation
    if citation and (
        not row.approval_id or _eligible_approval(db, citation, row.approval_id) is None
    ):
        return None
    if (citation is None) != (row.approval_id is None):
        return None
    return packet

"""Local metadata-first keyword retrieval over reviewed knowledge releases."""

from __future__ import annotations

import hmac
from collections.abc import Iterable, Iterator, Sequence
from datetime import datetime
from typing import Annotated, Literal
from unicodedata import category, normalize
from uuid import UUID

from pydantic import Field, TypeAdapter, ValidationError
from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.orm import Session

from app.calc.dasha import DashaLevel, DashaLord
from app.calc.dignity import Dignity
from app.db.models.knowledge import KnowledgeChunk, KnowledgeDisplayApproval, KnowledgeSource
from app.knowledge.chunking import (
    Applicability,
    DashaRule,
    House,
    NakshatraRule,
    Pada,
    PadaRule,
    Planet,
    PlanetGeneral,
    PlanetInHouse,
    PlanetInSign,
    Sign,
    Topic,
)
from app.knowledge.conditions import ConditionStatus, InterpretationScope, UnsupportedFactor
from app.knowledge.evidence_purpose import EXPLANATION_PREFIX, explains_rule
from app.knowledge.provenance import (
    CLEARED,
    CONTRIBUTION_SOURCE_PREFIX,
    Label,
    Language,
    Record,
    Rights,
    sha256,
)
from app.knowledge.tier1_eligibility import active_tier1
from app.knowledge.tier1_scope import retrieval_enabled as tier1_enabled


class PlacementEvidence(Record):
    planet: Planet
    house: House | None = None
    sign: Sign | None = None
    dignity: Dignity | None = Field(default=None, exclude_if=lambda value: value is None)
    nakshatra: Label | None = None
    pada: Pada | None = None
    certainty: Literal["exact", "approximate", "uncertain"]


class Evaluation(Record):
    snapshot_id: UUID
    instant: datetime


class MahadashaTiming(Record):
    opening_lord: DashaLord
    balance_fact_id: str
    elapsed_fraction: tuple[int, int]
    opening_balance_years: tuple[int, int]
    nominal_active_years: int
    year_days: float
    active_remaining_microseconds: int


class DashaEvidence(Record):
    timing: MahadashaTiming | None = Field(default=None, exclude_if=lambda value: value is None)
    evaluation: Evaluation
    method: Literal["vimshottari-v1"]
    level: DashaLevel
    lord: DashaLord
    parent_lord: DashaLord | None = None
    certainty: Literal["exact", "approximate"]


class Search(Record):
    query: Annotated[str, Field(max_length=300)]
    topics: tuple[Topic, ...] = Field(min_length=1, max_length=8)
    languages: tuple[Language, ...] = Field(min_length=1, max_length=8)
    limit: Annotated[int, Field(strict=True, ge=1, le=20)] = 8
    targets: tuple[Applicability, ...] = Field(default=(), max_length=8)
    placements: tuple[PlacementEvidence, ...] = Field(default=(), max_length=16)
    dashas: tuple[DashaEvidence, ...] = Field(default=(), max_length=3)
    evaluation: Evaluation | None = None


class Citation(Record):
    citation_id: str
    content: str
    language: Language
    tradition: str
    topic: Topic
    locator: dict[str, object]
    source_id: str
    source_version: int
    bibliography: dict[str, object]
    rights: Rights
    tier: int


class Match(Citation):
    applicability: Applicability
    conditional: bool
    explanation_reviewed: bool = False
    display_approval_id: UUID | None = None

    @property
    def scope(self) -> InterpretationScope:
        """The maximum explanatory use of the passage, independent of approval."""
        return interpretation_scope(self.applicability, self.citation_id)


_RULE = TypeAdapter(Applicability)


def keyword_words(text: str) -> list[str]:
    folded = normalize("NFKC", text).casefold()
    return "".join(c if category(c)[0] in "LMN" else " " for c in folded).split()


def _tokens(text: str) -> set[str]:
    return set(keyword_words(text))


def keyword_document(match: Match) -> str:
    identifiers = " ".join(
        str(value)
        for key, value in match.applicability.model_dump(exclude_none=True).items()
        if key != "topic"
    )
    return match.content + " " + identifiers


def dasha_status(rule: DashaRule, search: Search, *, opening: bool = False) -> ConditionStatus:
    if opening and rule.level != "MD":
        return ConditionStatus.UNSUPPORTED
    if search.evaluation is None or search.evaluation.instant.utcoffset() is None:
        return ConditionStatus.UNKNOWN
    facts = [d for d in search.dashas if d.level == rule.level]
    if len(facts) != 1 or facts[0].evaluation != search.evaluation:
        return ConditionStatus.UNKNOWN
    fact = facts[0]
    if rule.parent_lord is not None and fact.parent_lord is None:
        return ConditionStatus.UNKNOWN
    if (fact.method, fact.lord) != (rule.method, rule.lord) or (
        rule.parent_lord is not None and rule.parent_lord != fact.parent_lord
    ):
        return ConditionStatus.CONTRADICTED
    if opening:
        if fact.timing is None:
            return ConditionStatus.UNKNOWN
        if fact.timing.opening_lord != rule.lord:
            return ConditionStatus.CONTRADICTED
    return ConditionStatus.SATISFIED


# The approved v1 rules predate opening-balance evidence. Keep their stored
# applicability and signed content intact. Active facts alone remain usable.
_OPENING_LESSONS = frozenset(
    f"kundali-lessons-packet-{language}@1/pair-17@1" for language in ("en", "ne")
)


def interpretation_scope(rule: Applicability, citation_id: str) -> InterpretationScope:
    if citation_id in _OPENING_LESSONS:
        return InterpretationScope.OPENING
    if isinstance(rule, DashaRule):
        return InterpretationScope.PERIOD
    if isinstance(rule, PlanetInHouse):
        return InterpretationScope.HOUSE
    if isinstance(rule, PlanetInSign):
        return InterpretationScope.DIGNITY if rule.dignity else InterpretationScope.SIGN
    if isinstance(rule, NakshatraRule) and rule.body == "Moon":
        return InterpretationScope.LUNAR
    if isinstance(rule, NakshatraRule | PadaRule):
        return InterpretationScope.SUBDIVISION
    return InterpretationScope.GENERAL


def unsupported_factors(scope: InterpretationScope) -> tuple[UnsupportedFactor, ...]:
    """Additional premises for stronger claims in the selected Iyer chapters.

    None of these can be inferred from matching the educational passage.
    An empty tuple never authorizes personal outcomes.
    """
    if scope == InterpretationScope.SIGN:
        return (UnsupportedFactor.PLANET, UnsupportedFactor.SIGN, UnsupportedFactor.SIGN_LORD)
    if scope == InterpretationScope.HOUSE:
        return (
            UnsupportedFactor.HOUSE,
            UnsupportedFactor.HOUSE_LORD,
            UnsupportedFactor.COMBUSTION,
            UnsupportedFactor.WEIGHTING,
        )
    if scope == InterpretationScope.LUNAR:
        return (UnsupportedFactor.MOON,)
    return ()


def passage_condition(rule: Applicability, search: Search, citation_id: str) -> bool | None:
    if interpretation_scope(rule, citation_id) == InterpretationScope.OPENING and (
        not isinstance(rule, DashaRule)
        or rule.lord != DashaLord.KETU
        or dasha_status(rule, search, opening=True) != ConditionStatus.SATISFIED
    ):
        return None
    return applicability_condition(rule, search)


def condition_status(rule: Applicability, search: Search) -> ConditionStatus:
    """Evaluate the whole typed rule against one unambiguous, authorized fact."""
    if isinstance(rule, DashaRule):
        return dasha_status(rule, search)
    if not isinstance(rule, PlanetInHouse | PlanetInSign | NakshatraRule | PadaRule):
        return ConditionStatus.SATISFIED  # Public glossary entries have no personal premise.
    if isinstance(rule, NakshatraRule) and rule.lunar_strength is not None:
        return ConditionStatus.UNSUPPORTED
    if isinstance(rule, PlanetInSign) and rule.dignity and rule.planet in ("Rahu", "Ketu"):
        return ConditionStatus.UNSUPPORTED
    planet = rule.planet if isinstance(rule, PlanetInHouse | PlanetInSign) else rule.body
    rows = [fact for fact in search.placements if fact.planet == planet]
    if len(rows) != 1 or rows[0].certainty == "uncertain":
        return ConditionStatus.UNKNOWN
    fact = rows[0]
    checks: list[tuple[object, object]]
    if isinstance(rule, PlanetInHouse):
        checks = [(fact.house, rule.house)]
    elif isinstance(rule, PlanetInSign):
        checks = [(fact.sign, rule.sign)]
        if rule.dignity is not None:
            checks.append((fact.dignity, rule.dignity))
    else:
        checks = [(fact.nakshatra, rule.nakshatra)]
        if isinstance(rule, PadaRule):
            checks.append((fact.pada, rule.pada))
    if any(actual is not None and actual != expected for actual, expected in checks):
        return ConditionStatus.CONTRADICTED
    if any(actual is None for actual, _ in checks):
        return ConditionStatus.UNKNOWN
    return ConditionStatus.SATISFIED


def applicability_condition(rule: Applicability, search: Search) -> bool | None:
    """Keep retrieval's existing conditionality contract, withholding unverified rules."""
    if condition_status(rule, search) != ConditionStatus.SATISFIED:
        return None
    if isinstance(rule, DashaRule):
        return any(d.level == rule.level and d.certainty == "approximate" for d in search.dashas)
    if isinstance(rule, PlanetInHouse | PlanetInSign | NakshatraRule | PadaRule):
        planet = rule.planet if isinstance(rule, PlanetInHouse | PlanetInSign) else rule.body
        return any(f.planet == planet and f.certainty == "approximate" for f in search.placements)
    return False


def matches_target(rule: Applicability, target: Applicability) -> bool:
    return rule == target or (
        isinstance(rule, DashaRule)
        and isinstance(target, DashaRule)
        and rule.parent_lord is None
        and rule == target.model_copy(update={"parent_lord": None})
    )


def eligible_statement(*, current: bool) -> Select[KnowledgeChunk, KnowledgeSource]:
    predicates = [
        KnowledgeSource.tier.in_((2, 3)),
        KnowledgeSource.collection == "production",
        KnowledgeSource.rights_status.in_(CLEARED),
        KnowledgeSource.rights_clearance_status == "cleared",
        KnowledgeSource.rights_cleared_at.is_not(None),
        KnowledgeSource.rights_clearance_reference.is_not(None),
        KnowledgeSource.withdrawn_at.is_(None),
        KnowledgeSource.publication_review.is_not(None),
        KnowledgeSource.published_at.is_not(None),
        KnowledgeChunk.editorial_status == "approved",
        KnowledgeChunk.editorial_review.is_not(None),
        KnowledgeChunk.editorial_reviewed_at.is_not(None),
    ]
    if current:
        predicates.append(KnowledgeSource.enabled.is_(True))
    return (
        select(KnowledgeChunk, KnowledgeSource)
        .join(
            KnowledgeSource,
            and_(
                KnowledgeChunk.source_id == KnowledgeSource.source_id,
                KnowledgeChunk.source_version == KnowledgeSource.version,
            ),
        )
        .where(*predicates)
    )


def _citation(
    chunk: KnowledgeChunk,
    source: KnowledgeSource,
    rule: Applicability,
    *,
    tier1_verified: bool = False,
) -> Citation | None:
    try:
        rights = Rights.model_validate(source.rights)
        if (
            (source.tier not in (2, 3) and not (source.tier == 1 and tier1_verified))
            or rights.status != source.rights_status
            or source.rights_clearance_status != "cleared"
            or source.rights_cleared_at is None
            or not source.rights_clearance_reference
            or not source.rights_clearance_reference.strip()
            or source.withdrawn_at is not None
            or source.published_at is None
            or rule.topic != chunk.topic
            or not source.publication_review
            or not source.publication_review.strip()
            or not chunk.editorial_review
            or not chunk.editorial_review.strip()
            or chunk.editorial_reviewed_at is None
            or not chunk.content_sha256
            or not hmac.compare_digest(sha256(chunk.content.encode("utf-8")), chunk.content_sha256)
        ):
            return None
        return Citation(
            citation_id=chunk.citation_id,
            content=chunk.content,
            language=chunk.language,
            tradition=chunk.tradition,
            topic=rule.topic,
            locator=chunk.locator,
            source_id=source.source_id,
            source_version=source.version,
            tier=source.tier,
            bibliography=source.bibliography,
            rights=rights,
        )
    except ValidationError:
        return None


def retrieve(session: Session, search: Search) -> tuple[Match, ...]:
    return rank_keyword(search, current_matches(session, search))


def rank_keyword(search: Search, candidates: Iterable[Match]) -> tuple[Match, ...]:
    terms = _tokens(search.query)
    if not terms:
        return ()
    matches: list[tuple[int, int, str, Match]] = []
    for match in candidates:
        score = len(terms & _tokens(keyword_document(match)))
        if score:
            matches.append((-score, match.tier, match.citation_id, match))
    matches.sort(key=lambda item: item[:3])
    return tuple(item[3] for item in matches[: search.limit])


def current_matches(
    session: Session,
    search: Search,
    *,
    citation_ids: tuple[str, ...] | None = None,
    max_content_chars: int | None = None,
) -> Iterator[Match]:
    if citation_ids == ():
        return
    statement = search_statement(search)
    if citation_ids is not None:
        statement = statement.where(KnowledgeChunk.citation_id.in_(citation_ids))
    if max_content_chars is not None:
        statement = statement.where(func.length(KnowledgeChunk.content) <= max_content_chars)
    for chunk, source in session.execute(statement.execution_options(populate_existing=True)):
        match = match_candidate(chunk, source, search)
        if match is not None:
            yield match


def search_statement(search: Search) -> Select[KnowledgeChunk, KnowledgeSource]:
    return eligible_statement(current=True).where(
        KnowledgeChunk.topic.in_(search.topics),
        KnowledgeChunk.language.in_(search.languages),
    )


def match_candidate(
    chunk: KnowledgeChunk, source: KnowledgeSource, search: Search, *, tier1_verified: bool = False
) -> Match | None:
    if (
        not source.enabled
        or source.collection != "production"
        or source.rights_status not in CLEARED
        or source.rights_clearance_status != "cleared"
        or source.withdrawn_at is not None
        or source.published_at is None
        or chunk.editorial_status != "approved"
        or chunk.editorial_reviewed_at is None
        or (chunk.source_id, chunk.source_version) != (source.source_id, source.version)
        or chunk.topic not in search.topics
        or chunk.language not in search.languages
    ):
        return None
    try:
        rule = _RULE.validate_python(chunk.applicability)
    except ValidationError:
        return None
    if search.targets and not any(matches_target(rule, target) for target in search.targets):
        return None
    conditional = passage_condition(rule, search, chunk.citation_id)
    if conditional is None:
        return None
    citation = _citation(chunk, source, rule, tier1_verified=tier1_verified)
    if citation is None:
        return None
    return Match(**citation.model_dump(), applicability=rule, conditional=conditional)


def verify_display_approval(
    chunk: KnowledgeChunk,
    source: KnowledgeSource,
    approval: KnowledgeDisplayApproval,
    *,
    session: Session | None = None,
) -> bool:
    """Verify exact-text display approval binding and active publication invariants fail-closed."""
    if (
        source.tier not in (1, 2, 3)
        or source.collection != "production"
        or not source.enabled
        or source.rights_status not in CLEARED
        or source.rights_clearance_status != "cleared"
        or source.rights_cleared_at is None
        or not source.rights_clearance_reference
        or not source.rights_clearance_reference.strip()
        or source.withdrawn_at is not None
        or not source.publication_review
        or not source.publication_review.strip()
        or source.published_at is None
        or chunk.editorial_status != "approved"
        or not chunk.editorial_review
        or not chunk.editorial_review.strip()
        or chunk.editorial_reviewed_at is None
        or approval.status != "active"
        or approval.revoked_at is not None
        or approval.revocation_reason is not None
        or approval.approved_at is None
        or not approval.review_reference
        or not approval.review_reference.strip()
        or approval.citation_id != chunk.citation_id
        or approval.source_id != chunk.source_id
        or approval.source_id != source.source_id
        or approval.source_version != chunk.source_version
        or approval.source_version != source.version
        or approval.language != chunk.language
        or not chunk.content_sha256
        or not approval.content_sha256
    ):
        return False
    try:
        rights = Rights.model_validate(source.rights)
    except ValidationError:
        return False
    if rights.status != source.rights_status:
        return False
    computed = sha256(chunk.content.encode("utf-8"))
    return (
        hmac.compare_digest(computed, chunk.content_sha256)
        and hmac.compare_digest(computed, approval.content_sha256)
        and (
            source.tier != 1
            or (session is not None and active_tier1(session, chunk, source, approval))
        )
    )


def _approved_base_statement(
    *, include_tier1: bool = False
) -> Select[KnowledgeChunk, KnowledgeSource, KnowledgeDisplayApproval]:
    return (
        select(KnowledgeChunk, KnowledgeSource, KnowledgeDisplayApproval)
        .join(
            KnowledgeSource,
            and_(
                KnowledgeChunk.source_id == KnowledgeSource.source_id,
                KnowledgeChunk.source_version == KnowledgeSource.version,
            ),
        )
        .join(
            KnowledgeDisplayApproval,
            and_(
                KnowledgeDisplayApproval.citation_id == KnowledgeChunk.citation_id,
                KnowledgeDisplayApproval.source_id == KnowledgeChunk.source_id,
                KnowledgeDisplayApproval.source_version == KnowledgeChunk.source_version,
                KnowledgeDisplayApproval.content_sha256 == KnowledgeChunk.content_sha256,
                KnowledgeDisplayApproval.language == KnowledgeChunk.language,
            ),
        )
        .where(
            KnowledgeSource.tier.in_((1, 2, 3) if include_tier1 else (2, 3)),
            KnowledgeSource.collection == "production",
            KnowledgeSource.enabled.is_(True),
            KnowledgeSource.rights_status.in_(CLEARED),
            KnowledgeSource.rights_clearance_status == "cleared",
            KnowledgeSource.rights_cleared_at.is_not(None),
            KnowledgeSource.rights_clearance_reference.is_not(None),
            KnowledgeSource.withdrawn_at.is_(None),
            KnowledgeSource.publication_review.is_not(None),
            KnowledgeSource.published_at.is_not(None),
            KnowledgeChunk.editorial_status == "approved",
            KnowledgeChunk.editorial_review.is_not(None),
            KnowledgeChunk.editorial_reviewed_at.is_not(None),
            KnowledgeDisplayApproval.status == "active",
            KnowledgeDisplayApproval.approved_at.is_not(None),
            KnowledgeDisplayApproval.review_reference.is_not(None),
            KnowledgeDisplayApproval.revoked_at.is_(None),
            KnowledgeDisplayApproval.revocation_reason.is_(None),
        )
        .order_by(KnowledgeSource.tier.asc(), KnowledgeChunk.citation_id.asc())
    )


def approved_search_statement(
    search: Search,
    *,
    include_tier1: bool = False,
) -> Select[KnowledgeChunk, KnowledgeSource, KnowledgeDisplayApproval]:
    return _approved_base_statement(include_tier1=include_tier1).where(
        KnowledgeChunk.topic.in_(search.topics),
        KnowledgeChunk.language.in_(search.languages),
    )


def approved_current_matches(
    session: Session,
    search: Search,
    *,
    citation_ids: tuple[str, ...] | None = None,
    max_content_chars: int | None = None,
    require_explanation: bool = False,
    scan_limit: int | None = None,
) -> Iterator[Match]:
    if citation_ids == ():
        return
    statement = approved_search_statement(search, include_tier1=tier1_enabled(session))
    if citation_ids is not None:
        statement = statement.where(KnowledgeChunk.citation_id.in_(citation_ids))
    if max_content_chars is not None:
        statement = statement.where(func.length(KnowledgeChunk.content) <= max_content_chars)
    if require_explanation:
        statement = statement.where(
            KnowledgeDisplayApproval.review_reference.startswith(EXPLANATION_PREFIX)
        )
    if search.targets and scan_limit is not None:
        # Narrow candidates in SQL before imposing the scan limit. Python still verifies the
        # complete typed rule, applicability, and exact-text approval for every candidate.
        predicates = []
        for target in search.targets:
            fields = target.model_dump(exclude={"parent_lord"})
            checks = [
                KnowledgeChunk.applicability[key].as_integer() == value
                if isinstance(value, int)
                else KnowledgeChunk.applicability[key].as_string() == value
                for key, value in fields.items()
            ]
            if isinstance(target, PlanetGeneral) and target.association is None:
                # Exclude specialised lessons before applying the bounded scan.
                checks.append(KnowledgeChunk.applicability["association"].as_string().is_(None))
            if isinstance(target, DashaRule):
                parent = KnowledgeChunk.applicability["parent_lord"].as_string()
                checks.append(or_(parent.is_(None), parent == target.parent_lord))
            predicates.append(and_(*checks))
        statement = statement.where(or_(*predicates)).limit(scan_limit + 1)
    rows = session.execute(statement.execution_options(populate_existing=True))
    if scan_limit is not None:
        bounded = rows.fetchmany(scan_limit + 1)
        if len(bounded) > scan_limit:
            return  # Withhold this clause rather than rank a truncated candidate pool.
        candidates = iter(bounded)
    else:
        candidates = iter(rows)
    for chunk, source, approval in candidates:
        if not verify_display_approval(chunk, source, approval, session=session):
            continue
        match = match_candidate(chunk, source, search, tier1_verified=source.tier == 1)
        if match is not None:
            reviewed = explains_rule(match.applicability, approval.review_reference)
            if reviewed or not require_explanation:
                yield match.model_copy(
                    update={"explanation_reviewed": reviewed, "display_approval_id": approval.id}
                )


def active_display_approval_tuples(
    session: Session,
    *,
    citation_ids: Sequence[str] | None = None,
) -> tuple[tuple[str, str, str], ...]:
    """Return verified active (citation_id, content_sha256, language) display approvals."""
    if citation_ids == ():
        return ()
    statement = _approved_base_statement(include_tier1=tier1_enabled(session))
    if citation_ids is not None:
        statement = statement.where(KnowledgeChunk.citation_id.in_(citation_ids))
    verified: list[tuple[str, str, str]] = []
    for chunk, source, approval in session.execute(
        statement.execution_options(populate_existing=True)
    ):
        if verify_display_approval(chunk, source, approval, session=session):
            verified.append((approval.citation_id, approval.content_sha256, approval.language))
    return tuple(verified)


def tier1_review_evidence_current(session: Session, payload: object) -> bool:
    """Copied review notes may only follow their currently eligible Tier 1 evidence."""
    if not isinstance(payload, dict):
        return True
    sources = payload.get("sources")
    if not isinstance(sources, list):
        return True
    refs: set[tuple[str, str, str]] = set()
    for source in sources:
        if not isinstance(source, dict):
            continue
        citation = source.get("citation_id")
        if not isinstance(citation, str) or not citation.startswith(CONTRIBUTION_SOURCE_PREFIX):
            continue
        digest, language = source.get("content_sha256"), source.get("language")
        if not isinstance(digest, str) or not isinstance(language, str):
            return False
        refs.add((citation, digest, language))
    if not refs:
        return True
    current = active_display_approval_tuples(
        session, citation_ids=tuple(sorted({ref[0] for ref in refs}))
    )
    return refs.issubset(current)


def validated_citation(chunk: KnowledgeChunk, source: KnowledgeSource) -> Citation | None:
    try:
        rule = _RULE.validate_python(chunk.applicability)
    except ValidationError:
        return None
    return _citation(chunk, source, rule)


def resolve_citation(session: Session, citation_id: str) -> Citation | None:
    """Resolve an approved historical citation while the release rights still permit it."""
    row = session.execute(
        eligible_statement(current=False).where(KnowledgeChunk.citation_id == citation_id)
    ).one_or_none()
    if row is None:
        return None
    chunk, source = row
    return validated_citation(chunk, source)

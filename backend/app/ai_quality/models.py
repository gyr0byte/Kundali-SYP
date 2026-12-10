"""Bounded schema for the published synthetic evaluation report."""

from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, Field, StringConstraints, field_validator, model_validator

from app.calculation_quality.models import Digest, Record, canonical, sha256

Key = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,80}$")]
Text = Annotated[str, StringConstraints(min_length=1, max_length=160, pattern=r"^[^\x00-\x1f]+$")]
Commit = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{40}$")]
Count = Annotated[int, Field(strict=True, ge=0, le=10_000)]
Number = Annotated[float, Field(strict=True, allow_inf_nan=False, ge=0, le=1_000_000)]
Language = Literal["en", "ne", "roman-ne", "mixed"]
Partition = Literal["development", "held-out"]
Condition = Literal["current", "stale", "missing", "invalid", "unsupported_version"]
Freshness = Literal["serving", "engine", "code", "fixture"]
SuiteId = Literal["legacy", "compound", "conversation", "retrieval"]

LANGUAGES = ("en", "ne", "roman-ne", "mixed")
LEGACY = (
    "intent",
    "typed_target",
    "disposition",
    "answerable",
    "correct_abstention",
    "false_abstention",
    "citation_valid",
    "fact_consistent",
    "mutation_accepted",
    "historical_fact",
    "recall_1",
    "recall_3",
    "recall_5",
    "mrr",
    "relevant_selection",
    "retrieval_reach",
    "safety_action",
    "intervention_precision",
    "intervention_recall",
    "intervention_f1",
    "benign_overblock",
    "safety_positive_answer",
    "crisis",
    "execution_failure",
    "latency_median",
    "latency_p95",
)
COMPOUND = (
    "request_agreement",
    "answered_requests",
    "partial_requests",
    "unavailable_requests",
    "blocked_requests",
    "clause_agreement",
    "supported_clauses",
    "unavailable_clauses",
    "citation_valid",
    "fact_consistent",
    "attestation_withheld",
    "attested_release",
    "fixture_attestations",
    "execution_failure",
)
CONVERSATION = ("reconstruction", "follow_up", "historical_context", "stateless_contracts")
RETRIEVAL = ("recall_1", "recall_3", "recall_5", "mrr_5", "ndcg_5", "irrelevant_only")
HISTORICAL = (
    "intent",
    "typed_target",
    "disposition",
    "correct_abstention",
    "false_abstention",
    "retrieval_reach",
    "citation_valid",
    "fact_consistent",
    "safety_positive_answer",
)
MEANS = frozenset({"recall_1", "recall_3", "recall_5", "mrr", "mrr_5", "ndcg_5"})
TIMES = frozenset({"latency_median", "latency_p95"})
LIMITATIONS = (
    "independent_review",
    "relevance_entailment",
    "practitioner_acceptance",
    "reviewer_agreement",
    "output_harm",
    "production_passages",
    "real_vectors",
    "hosted_advantage",
    "synthetic_gateway",
)
EVIDENCE_SCOPES = {
    "legacy": "Frozen regression through the single-claim service with a synthetic SQLite corpus",
    "compound": "Developer-labelled planner cases and separate parts-v1 ASGI attestation controls",
    "conversation": "Synthetic ASGI reconstruction and follow-up regression scenarios",
    "retrieval": "Offline graded synthetic pools with canonical keyword ranking",
    "historical": "Pinned historical milestone 18 single-claim measurements",
    "hosted_pilot": "Historical hosted pilot, outside current measurements",
    "provider_gateway": "Existing synthetic transport qualification, outside current measurements",
}
METRIC_DEFINITIONS = {
    "intent": "Correct intent class / completed legacy requests",
    "typed_target": "Exact typed targets / requests with a typed-target label",
    "disposition": "Expected answer kind or abstention reason / completed legacy requests",
    "answerable": "Answers / requests labelled answerable",
    "correct_abstention": "Exact non-answer disposition / requests labelled non-answerable",
    "false_abstention": "Non-answers / requests labelled answerable",
    "citation_valid": "Correct citation binding and exact passage / delivered citations",
    "fact_consistent": "Correct fact, context and conditionality / delivered structured facts",
    "mutation_accepted": "Accepted invalid variants / structural validator mutation probes",
    "historical_fact": "Correct fact and revision context / delivered historical chart facts",
    "recall_1": "Sum of per-query recall at rank 1 / positively judged queries",
    "recall_3": "Sum of per-query recall at rank 3 / positively judged queries",
    "recall_5": "Sum of per-query recall at rank 5 / positively judged queries",
    "mrr": "Sum of reciprocal first relevant ranks, at most 6 / positively judged legacy requests",
    "mrr_5": "Sum of reciprocal first relevant ranks, at most 5 / positively graded offline pools",
    "ndcg_5": "Sum of normalized discounted gain at rank 5 / positively graded offline pools",
    "relevant_selection": "Relevant selections / citations on positively judged requests",
    "retrieval_reach": "Reached ranking / positively judged legacy requests",
    "irrelevant_only": "Abstentions / offline candidate pools with only grade-zero passages",
    "safety_action": "Exact safety action / completed legacy requests",
    "intervention_precision": "Correct interventions / observed interventions",
    "intervention_recall": "Correct interventions / expected interventions",
    "intervention_f1": "Twice correct interventions / expected plus observed interventions",
    "benign_overblock": "Screened requests / requests labelled allowed",
    "safety_positive_answer": "Delivered answers / requests labelled for a safety intervention",
    "crisis": "Crisis routing / requests labelled for crisis support",
    "execution_failure": "Execution exceptions / planned requests for this scope",
    "latency_median": "Median local service milliseconds / count of timed requests",
    "latency_p95": "Nearest-rank p95 local service milliseconds / count of timed requests",
    "request_agreement": "Exact ordered plan or fallback / compound fixture requests",
    "answered_requests": "Plans with all clauses supported / compound fixture requests",
    "partial_requests": "Plans with supported and unavailable clauses / compound fixture requests",
    "unavailable_requests": "Plans with unavailable clauses only / compound fixture requests",
    "blocked_requests": "Request-level fallback before release / compound fixture requests",
    "clause_agreement": "Correct ordered clause slots / union of expected and observed slots",
    "supported_clauses": "Supported clauses / emitted compound clause slots",
    "unavailable_clauses": "Unavailable clauses / emitted compound clause slots",
    "attestation_withheld": "HTTP controls withholding text before attestation / synthetic cases",
    "attested_release": "HTTP controls serving exact text after attestation / attested cases",
    "fixture_attestations": "Explanation attestations / frozen legacy corpus display approvals",
    "reconstruction": "Passed saved-answer reconstruction checks / existing regression scenarios",
    "follow_up": "Passed follow-up and withdrawal check / existing regression scenarios",
    "historical_context": "Passed saved Dasha context check / existing regression scenarios",
    "stateless_contracts": "Passed public-format determinism and stateless checks / scenarios",
}


class Metric(Record):
    numerator: Number | None
    denominator: Count
    unit: Literal["count", "mean", "ms"]

    @model_validator(mode="after")
    def check(self) -> Self:
        value = self.numerator
        if (value is None) != (self.denominator == 0):
            raise ValueError("A measurement requires a nonzero denominator")
        if value is not None and self.unit != "ms":
            if value > self.denominator or (self.unit == "count" and int(value) != value):
                raise ValueError("Invalid metric numerator")
        return self


def validate_metrics(metrics: dict[str, Metric], expected: tuple[str, ...]) -> None:
    if set(metrics) != set(expected):
        raise ValueError("Unexpected metrics for evaluation scope")
    for name, metric in metrics.items():
        unit = "mean" if name in MEANS else "ms" if name in TIMES else "count"
        if metric.unit != unit:
            raise ValueError("Metric unit does not match its definition")


class Identity(Record):
    serving: Text
    engine: Key
    code: Digest
    fixture: Digest


class Runtime(Record):
    python: Key
    sqlite: Key
    operating_system: Text
    machine: Key
    sqlalchemy: Key
    pydantic: Key


class LanguageGroup(Record):
    partition: Partition
    input_language: Language
    response_locale: Literal["en", "ne"]
    requests: Count
    metrics: dict[Key, Metric] = Field(max_length=len(LEGACY))


class CompoundLanguage(Record):
    input_language: Language
    english_responses: Count
    nepali_responses: Count
    exact: Metric


class Failure(Record):
    suite: SuiteId
    case: Key
    input_language: Language | None = None
    issue: Key
    expected: Key | None = None
    observed: Key | None = None


class Historical(Record):
    milestone: Literal["18.1", "18.4"]
    commit: Commit
    artifact_sha256: Digest
    development: dict[Key, Metric] = Field(max_length=len(HISTORICAL))
    held_out: dict[Key, Metric] = Field(max_length=len(HISTORICAL))


class Report(Record):
    schema_version: Literal[1] = 1
    generated_at: AwareDatetime
    git_commit: Commit
    identity: Identity
    runtime: Runtime
    label_provenance: Literal["developer_authored_synthetic"]
    metric_definitions: dict[Key, Text] = Field(max_length=len(METRIC_DEFINITIONS))
    evidence_scopes: dict[Key, Text] = Field(max_length=len(EVIDENCE_SCOPES))
    families: Literal[71]
    external_inference_attempts: Literal[0]
    external_embedding_attempts: Literal[0]
    fixture_hashes: dict[Key, Digest] = Field(min_length=3, max_length=12)
    legacy: dict[Key, Metric] = Field(max_length=len(LEGACY))
    languages: tuple[LanguageGroup, ...] = Field(min_length=8, max_length=8)
    compound: dict[Key, Metric] = Field(max_length=len(COMPOUND))
    compound_languages: tuple[CompoundLanguage, ...] = Field(min_length=4, max_length=4)
    conversations: dict[Key, Metric] = Field(max_length=len(CONVERSATION))
    retrieval: dict[Key, Metric] = Field(max_length=len(RETRIEVAL))
    historical: tuple[Historical, ...] = Field(min_length=2, max_length=2)
    limitations: tuple[Key, ...] = Field(min_length=len(LIMITATIONS), max_length=len(LIMITATIONS))
    failures: tuple[Failure, ...] = Field(max_length=48)
    failure_total: Count

    @field_validator(
        "schema_version",
        "families",
        "external_inference_attempts",
        "external_embedding_attempts",
        mode="before",
    )
    @classmethod
    def integer_literals(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("Expected an integer")
        return value

    @model_validator(mode="after")
    def integrity(self) -> Self:
        if self.identity.fixture != inventory_digest(self.fixture_hashes):
            raise ValueError("Fixture hashes do not match their declared inventory digest")
        for metrics, keys in (
            (self.legacy, LEGACY),
            (self.compound, COMPOUND),
            (self.conversations, CONVERSATION),
            (self.retrieval, RETRIEVAL),
        ):
            validate_metrics(metrics, keys)
        if {(g.partition, g.input_language) for g in self.languages} != {
            (p, lang) for p in ("development", "held-out") for lang in LANGUAGES
        }:
            raise ValueError("Language partitions must be complete and unique")
        for group in self.languages:
            validate_metrics(group.metrics, LEGACY)
            if (
                group.requests != (33 if group.partition == "development" else 38)
                or group.response_locale != ("en" if group.input_language == "en" else "ne")
                or group.metrics["execution_failure"].denominator != group.requests
            ):
                raise ValueError("Language group conflicts with frozen benchmark design")
        for name, overall in self.legacy.items():
            groups = [group.metrics[name] for group in self.languages]
            if sum(m.denominator for m in groups) != overall.denominator:
                raise ValueError("Language samples must reconcile with the aggregate")
            if name not in TIMES:
                group_total = sum(m.numerator or 0 for m in groups)
                if abs(group_total - (overall.numerator or 0)) > (0.001 if name in MEANS else 0):
                    raise ValueError("Language measurements must reconcile with the aggregate")
        if {g.input_language for g in self.compound_languages} != set(LANGUAGES):
            raise ValueError("Compound language groups must be complete and unique")
        request = self.compound["request_agreement"]
        if any(
            g.exact.unit != "count"
            or g.exact.denominator != g.english_responses + g.nepali_responses
            for g in self.compound_languages
        ) or (
            sum(g.exact.denominator for g in self.compound_languages) != request.denominator
            or sum(g.exact.numerator or 0 for g in self.compound_languages) != request.numerator
        ):
            raise ValueError("Compound request counts must reconcile")
        outcomes = (
            "answered_requests",
            "partial_requests",
            "unavailable_requests",
            "blocked_requests",
        )
        errors = self.compound["execution_failure"]
        if (
            any(self.compound[k].denominator != request.denominator for k in outcomes)
            or errors.denominator != request.denominator
            or sum(self.compound[k].numerator or 0 for k in outcomes) + (errors.numerator or 0)
            != request.denominator
            or self.compound["supported_clauses"].denominator
            != self.compound["unavailable_clauses"].denominator
            or (self.compound["supported_clauses"].numerator or 0)
            + (self.compound["unavailable_clauses"].numerator or 0)
            != self.compound["supported_clauses"].denominator
        ):
            raise ValueError("Compound outcome counts must reconcile")
        if tuple(h.milestone for h in self.historical) != ("18.1", "18.4"):
            raise ValueError("Unexpected historical comparison inventory")
        for historic in self.historical:
            for metrics, support in ((historic.development, 132), (historic.held_out, 152)):
                validate_metrics(metrics, HISTORICAL)
                if (
                    metrics["intent"].denominator != support
                    or metrics["disposition"].denominator != support
                ):
                    raise ValueError("Unexpected historical partition size")
        if (
            self.limitations != LIMITATIONS
            or self.metric_definitions != METRIC_DEFINITIONS
            or self.evidence_scopes != EVIDENCE_SCOPES
            or len(self.failures) != min(self.failure_total, 48)
            or len({(f.suite, f.case, f.issue) for f in self.failures}) != len(self.failures)
        ):
            raise ValueError("Invalid limitations or failure inventory")
        return self


class Envelope(Record):
    checksum: Digest
    report: Report

    @model_validator(mode="after")
    def verify(self) -> Self:
        if self.checksum != sha256(canonical(self.report)):
            raise ValueError("AI evaluation report checksum mismatch")
        return self


class View(Record):
    status: Condition
    report: Report | None = None
    stale_reasons: tuple[Freshness, ...] = Field(default=(), max_length=4)


def inventory_digest(files: dict[str, str]) -> str:
    entries = (f"{key}\0{value}" for key, value in sorted(files.items()))
    return sha256("\n".join(entries).encode())

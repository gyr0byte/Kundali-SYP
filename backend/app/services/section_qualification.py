"""Local assessment of synthetic turns only. No dispatch or API response construction."""

from dataclasses import dataclass
from uuid import UUID

from app.ai.personalized import Draft, Plan, Proof, section_plan
from app.ai.personalized_study import release
from app.api.schemas.chat import ChatRequest, GeneratedPart, MultipartChatResponse
from app.knowledge.provenance import sha256
from app.services.chart_service import SnapshotEvidenceStamp


@dataclass(frozen=True, repr=False)
class Sections:
    plan: Plan
    owner: UUID
    revision: int
    ciphertext: bytes
    response_digest: str

    def assess(self, draft: Draft, fresh: "Sections | None") -> tuple[GeneratedPart, ...]:
        """Compare a second independently resolved turn before scoring any section."""
        return release(self.plan, draft) if fresh == self else ()


def bind_sections(
    request: ChatRequest,
    response: MultipartChatResponse,
    proofs: dict[str, Proof],
    stamps: list[SnapshotEvidenceStamp],
    owner: UUID,
) -> Sections | None:
    if len(stamps) != 1:
        return None
    plan = section_plan(request, response, proofs)
    if not plan:
        return None
    stamp = stamps[0]
    return Sections(
        plan,
        owner,
        stamp.profile_revision,
        stamp.ciphertext_sha256,
        sha256(response.model_dump_json().encode()),
    )

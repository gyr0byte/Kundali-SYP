"""LangChain adapter. The hosted gateway owns decoding, deadline and metering."""

import asyncio
import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from langchain.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, ValidationError

from app.ai.llm_adapter import ProviderFailure
from app.ai.personalized import POLICY, Draft, response_schema
from app.ai.provider_gateway import HostedAttempt, HostedFailure, HostedGateway, Operation
from app.ai.reading_contract import MODEL, REPAIR, SYSTEM, Evidence, ProseReading
from app.ai.reading_validation import Issue, validation_issues
from app.knowledge.provenance import canonical_bytes, sha256

COMPARISON = "f99cccb449c090c8ab0574b7b2df350a761446b5b50d8dcf5f162d329b1223c7"


class ReadingModel(BaseChatModel):
    dispatch: Callable[[str, bytes], BaseModel]

    @property
    def _llm_type(self) -> str:
        return "kundali-metered"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        instruction, packet = messages
        result = self.dispatch(instruction.text, packet.text.encode())
        return ChatResult(
            generations=[ChatGeneration(message=AIMessage(content=result.model_dump_json()))]
        )


def generate(
    gateway: HostedGateway,
    evidence: Evidence,
    reserve: Callable[[], bool],
    attempts: list[HostedAttempt],
    retry: bool,
    rejected: list[bytes],
) -> ProseReading:
    instruction = SYSTEM + (REPAIR if retry else "")
    payload = canonical_bytes(evidence.model_dump())
    return _invoke(gateway, instruction, retry, payload, reserve, attempts, rejected)


def comparison_attempt(
    gateway: HostedGateway,
    manifest: bytes,
    index: int,
    retry: bool,
    reserve: Callable[[], bool],
    attempts: list[HostedAttempt],
    rejected: list[bytes],
) -> ProseReading:
    """One metered evaluation only. The operator owns ordering and durable reservations."""
    if sha256(manifest) != COMPARISON or not 0 <= index < 16:
        raise ValueError("Unrecognized comparison")
    plan = json.loads(manifest)
    deadline = datetime.fromisoformat(plan["expires"])
    row = plan["requests"][index]["possible_repair" if retry else "primary"]
    system, user = row["body"]["messages"]
    instruction = system["content"]
    payload = user["content"].encode()
    from app.ai.hosted_transport import RestAdapter

    adapter = gateway.registrations[0].adapter
    if not isinstance(adapter, RestAdapter) or not adapter.reading:
        raise ValueError("Expected reading transport")
    url, _, body = adapter._request(instruction, payload, ProseReading.model_json_schema())
    if url != plan["url"] or sha256(body) != row["body_sha256"]:
        raise ValueError("Wire request changed")

    def current_reservation() -> bool:
        return datetime.now(UTC) < deadline and reserve()

    return _invoke(gateway, instruction, retry, payload, current_reservation, attempts, rejected)


def _invoke(
    gateway: HostedGateway,
    instruction: str,
    retry: bool,
    payload: bytes,
    reserve: Callable[[], bool],
    attempts: list[HostedAttempt],
    rejected: list[bytes],
) -> ProseReading:

    def validate(decoded: object) -> ProseReading:
        try:
            return ProseReading.model_validate(decoded)
        except ValidationError as exc:
            # Keep schema failures separate from readings, never as repair context.
            rejected.append(
                canonical_bytes(
                    {
                        "attempt": 2 if retry else 1,
                        "errors": exc.errors(
                            include_input=False, include_context=False, include_url=False
                        ),
                        "decoded": decoded,
                    }
                )
            )
            raise

    def dispatch(system: str, packet: bytes) -> ProseReading:
        if system != instruction or packet != payload:
            raise ValueError("Unexpected message")
        return asyncio.run(
            gateway.run(
                Operation.GENERATE_READING,
                system,
                packet,
                ProseReading.model_json_schema(),
                validate,
                attempts,
                timeout_seconds=6,
                allowed_models=frozenset({("groq", MODEL)}),
                reserve_probe=reserve,
            )
        )

    return ProseReading.model_validate(invoke(instruction, payload, dispatch, ProseReading))


def personalized(
    gateway: HostedGateway,
    payload: bytes,
    reserve: Callable[[], bool],
    attempts: list[HostedAttempt],
    issues: list[Issue],
) -> Draft:
    schema = response_schema(payload)
    keys = json.loads(payload)["evidence"]

    def validate(decoded: object) -> Draft:
        try:
            draft = Draft.model_validate(decoded)
        except ValidationError as exc:
            issues.extend(validation_issues(exc))
        else:
            for i, claim in enumerate(draft.claims):
                if claim.evidence not in keys:
                    issues.append(Issue("reference", "invalid_evidence", f"$.claims[{i}].evidence"))
            if not issues:
                return draft
        # Do not propagate the ValidationError, its input or its exception context.
        stage = issues[0].stage
        detail = "output_schema" if stage == "structure" else f"{stage}_rejection"
        raise HostedFailure(ProviderFailure.INVALID_RESPONSE, detail=detail)

    def dispatch(system: str, packet: bytes) -> Draft:
        if system != POLICY or packet != payload:
            raise ValueError("Unexpected message")
        return asyncio.run(
            gateway.run(
                Operation.PERSONALIZED,
                system,
                packet,
                schema,
                validate,
                attempts,
                timeout_seconds=6,
                allowed_models=frozenset({("groq", MODEL)}),
                reserve_probe=reserve,
            )
        )

    return Draft.model_validate(invoke(POLICY, payload, dispatch, Draft))


def invoke(
    instruction: str,
    payload: bytes,
    dispatch: Callable[[str, bytes], BaseModel],
    schema: type[BaseModel],
) -> BaseModel:
    prompt = ChatPromptTemplate.from_messages([("system", "{policy}"), ("human", "{data}")])
    chain = (
        prompt
        | ReadingModel(dispatch=dispatch, disable_streaming=True, cache=False)
        | PydanticOutputParser(pydantic_object=schema)
    )
    return schema.model_validate(chain.invoke({"policy": instruction, "data": payload.decode()}))

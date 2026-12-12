"""LangChain adapter. The hosted gateway owns decoding, deadline and metering."""

import asyncio
from collections.abc import Callable
from typing import Any

from langchain.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.prompts import ChatPromptTemplate

from app.ai.provider_gateway import HostedAttempt, HostedGateway, Operation
from app.ai.reading_contract import MODEL, REPAIR, SYSTEM, Evidence, ProseReading
from app.knowledge.provenance import canonical_bytes


class ReadingModel(BaseChatModel):
    dispatch: Callable[[str, bytes], ProseReading]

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
) -> ProseReading:
    instruction = SYSTEM + (REPAIR if retry else "")
    payload = canonical_bytes(evidence.model_dump())

    def dispatch(system: str, packet: bytes) -> ProseReading:
        if system != instruction or packet != payload:
            raise ValueError("Unexpected message")
        return asyncio.run(
            gateway.run(
                Operation.GENERATE_READING,
                system,
                packet,
                ProseReading.model_json_schema(),
                ProseReading.model_validate,
                attempts,
                timeout_seconds=6,
                allowed_models=frozenset({("groq", MODEL)}),
                reserve_probe=reserve,
            )
        )

    prompt = ChatPromptTemplate.from_messages([("system", "{policy}"), ("human", "{data}")])
    chain = (
        prompt
        | ReadingModel(dispatch=dispatch, disable_streaming=True, cache=False)
        | PydanticOutputParser(pydantic_object=ProseReading)
    )
    return ProseReading.model_validate(
        chain.invoke({"policy": instruction, "data": payload.decode()})
    )

"""Closed-language composition after release. No provider or persistence capabilities."""

import asyncio
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from app.ai.overview import nepali_label
from app.api.schemas.chat import MAX_CHAT_RESPONSE_BYTES, MultipartChatResponse, SupportedChatPart
from app.knowledge.chunking import PlanetInHouse, PlanetInSign

Composer = Callable[[str], Awaitable[str]]


@dataclass(frozen=True, slots=True)
class Evidence:
    fact: str
    source: str
    sentences: tuple[str, ...]


def _options(part: SupportedChatPart, ne: bool, continuation: bool) -> tuple[str, ...]:
    target = part.claim.target
    original = part.claim.text
    if not isinstance(target, (PlanetInSign, PlanetInHouse)):
        return (original,)
    planet = nepali_label(target.planet) if ne else target.planet
    if isinstance(target, PlanetInSign):
        if target.dignity is not None:
            return (original,)
        place = f"{nepali_label(target.sign)} राशिमा" if ne else target.sign
    else:
        ordinal = "पहिलो दोस्रो तेस्रो चौथो पाँचौँ छैटौँ सातौँ आठौँ नवौँ दसौँ एघारौँ बाह्रौँ".split()[
            target.house - 1
        ]
        place = f"{ordinal} भावमा" if ne else f"house {target.house}"
    if ne:
        lead = "तपाईंको कुण्डलीमा "
        if part.claim.conditional:
            lead = "अनुमानित जन्मसमयअनुसार "
        direct = f"{lead}{planet} {place} छ।"
        linked = f"{planet} {place} पनि छ।" if not part.claim.conditional else direct
    else:
        lead = "In your chart, "
        if part.claim.conditional:
            lead = "Based on the approximate birth time, "
        subject = f"the {planet}" if planet in {"Moon", "Sun"} else planet
        direct = f"{lead}{subject} is in {place}."
        linked = (
            f"{subject[0].upper()}{subject[1:]} is also in {place}."
            if not part.claim.conditional
            else direct
        )
    return (original, direct, linked) if continuation else (original, direct)


def evidence(answer: MultipartChatResponse) -> tuple[Evidence, ...]:
    if answer.overview or answer.outcome not in {"answered", "partial"}:
        return ()
    rows = []
    previous = None
    for part in answer.parts:
        if not isinstance(part, SupportedChatPart):
            previous = None
            continue
        if not part.snapshot or not part.snapshot.is_current_profile_revision:
            return ()
        linked = (
            previous is not None
            and previous.snapshot == part.snapshot
            and isinstance(previous.claim.target, (PlanetInSign, PlanetInHouse))
            and previous.claim.target.planet == getattr(part.claim.target, "planet", None)
        )
        rows.append(
            Evidence(
                part.id,
                f"source-{part.id}" if part.citation else "none",
                _options(part, answer.language == "ne", linked),
            )
        )
        previous = part
    return tuple(rows) if any(len(row.sentences) > 1 for row in rows) else ()


def packet(language: str, rows: tuple[Evidence, ...]) -> str:
    return json.dumps(
        {
            "language": language,
            "claims": [
                {"fact": r.fact, "source": r.source, "sentences": r.sentences} for r in rows
            ],
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )


async def mock_composer(bundle: str) -> str:
    return json.dumps(
        {
            "claims": [
                {"fact": r["fact"], "source": r["source"], "text": r["sentences"][-1]}
                for r in json.loads(bundle)["claims"]
            ]
        },
        ensure_ascii=False,
    )


def _unique(items: list[tuple[str, Any]]) -> dict[str, Any]:
    if len(items) != len(dict(items)):
        raise ValueError("Repeated key")
    return dict(items)


def validate(answer: MultipartChatResponse, raw: str) -> MultipartChatResponse:
    """Rebuild the allowed language locally. Never trust an echoed menu or source."""
    if len(raw.encode()) > 8192:
        return answer
    result = json.loads(raw, object_pairs_hook=_unique)
    if (
        not isinstance(result, dict)
        or set(result) != {"claims"}
        or not isinstance(result["claims"], list)
    ):
        return answer
    rows = evidence(answer)
    if not rows or len(rows) != len(result["claims"]):
        return answer
    data = answer.model_dump(mode="json")
    for row, claim in zip(rows, result["claims"], strict=True):
        if not any(
            claim == {"fact": row.fact, "source": row.source, "text": sentence}
            for sentence in row.sentences
        ):
            return answer
        part = next(p for p in data["parts"] if p["id"] == row.fact)
        part["claim"]["text"] = claim["text"]
    candidate = MultipartChatResponse.model_validate_json(json.dumps(data))
    return (
        candidate
        if len(candidate.model_dump_json().encode()) <= MAX_CHAT_RESPONSE_BYTES
        else answer
    )


async def compose(
    answer: MultipartChatResponse, composer: Composer = mock_composer
) -> MultipartChatResponse:
    try:
        rows = evidence(answer)
        if rows:
            raw = await asyncio.wait_for(composer(packet(answer.language, rows)), timeout=0.25)
            return validate(answer, raw)
    except Exception:
        # Adapter failures must never replace an already authorized answer.
        return answer
    return answer

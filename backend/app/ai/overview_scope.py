"""Closed reading requests. Only a subject and an operation survive a turn."""

import re
from typing import Literal
from unicodedata import normalize

from pydantic import Field, model_validator

from app.ai.intent import _NUMBERS, _PLANETS, _ordinal_or_number
from app.ai.tool_scope import _BODY
from app.knowledge.chunking import Planet
from app.knowledge.provenance import Record


class Topic(Record):
    kind: Literal[
        "birth",
        "placements",
        "career",
        "education",
        "relationships",
        "periods",
        "dignity",
        "D9",
        "D10",
        "transits",
        "house",
        "ruler",
        "ruler_dignity",
        "planet",
    ]
    house: int | None = Field(default=None, ge=1, le=12)
    planet: Planet | None = None

    @model_validator(mode="after")
    def check_subject(self) -> "Topic":
        if (self.kind in {"house", "ruler", "ruler_dignity"}) != (self.house is not None) or (
            self.kind == "planet"
        ) != (self.planet is not None):
            raise ValueError("Missing or extraneous subject")
        return self

    @property
    def house_number(self) -> int | None:
        return self.house or {"career": 10, "education": 4, "relationships": 7}.get(self.kind)

    @property
    def timed(self) -> bool:
        return self.kind in {"birth", "career", "periods"}


_ALIASES = {
    "birth": "birth chart|natal chart|chart|kundali|जन्म कुण्डली|जन्मकुण्डली|कुण्डली|janma kundali",
    "placements": "planetary placements|planetary placement|planet "
    "placements|ग्रहस्थिति|ग्रहहरूको स्थिति|graha sthiti",
    "career": "career|career-related|career-related chart|पेशा|करियर|पेसा|kariyar",
    "education": "education|education-related chart|शिक्षा|पढाइ|padhai",
    "relationships": "relationship|relationships|relationship-related chart|सम्बन्ध|sambandha",
    "periods": "vimshottari|vimshottari period|vimshottari dasha|dasha|"
    "current periods|दशा|विंशोत्तरी दशा",
    "dignity": "planetary dignity|dignity|ग्रहको अवस्था|ग्रहहरूको अवस्था",
    "D9": "d9|d9 chart|नवांश|नवांश कुण्डली",
    "D10": "d10|d10 chart|दशांश|दशांश कुण्डली",
    "transits": "transits|current transit|current transits|गोचर|हालको गोचर|gochar",
}


def needs_period_level(question: str, topic: Topic | None) -> bool:
    return bool(
        topic
        and topic.kind == "periods"
        and not re.search(
            r"overview|summary|summari[sz]e|सारांश|saransha", normalize("NFKC", question).casefold()
        )
    )


def topic_for(question: str) -> Topic | None:
    q = " ".join(normalize("NFKC", question).casefold().split()).rstrip("?.।")
    subject = re.sub(
        r"^(?:please )?(?:give me (?:a |an )?(?:overview of )?|show |read |"
        r"explore |summari[sz]e |explain |what about |tell me about |tell "
        r"me more about |अनि |ani )?(?:my |the |मेरो |mero )?",
        "",
        q,
    )
    subject = re.sub(
        r"(?: overview| reading| summary| exploration| part| chart "
        r"exploration|को सारांश| सारांश| देखाउनुहोस्| बुझाउनुहोस्| बारे "
        r"बताउनुहोस्| ko saransha| dekhaunu| चाहिँ)$",
        "",
        subject,
    )
    for kind, aliases in _ALIASES.items():
        if subject in aliases.split("|"):
            return Topic.model_validate({"kind": kind})
    if m := re.fullmatch(
        rf"(?:tell me more about my |explain my |मेरो ){_BODY}(?:बारे बताउनुहोस्)?", q
    ):
        if q.startswith("मेरो ") and not q.endswith("बताउनुहोस्"):
            return None
        return Topic.model_validate(dict(kind="planet", planet=_PLANETS[(m[1],)]))
    if m := re.fullmatch(
        r"(?:where is |who rules |what about |show |explain )?(?:the "
        r")?(?:(?:ruler|lord) of )?(?:my |मेरो |mero )?(\S+) (?:house|"
        r"भाव)(?: ruler| lord|को स्वामी|को स्वामी कहाँ छ)?",
        q,
    ):
        number = int(_NUMBERS.get((m[1],), _ordinal_or_number(m[1]) or "0"))
        if 1 <= number <= 12:
            return Topic(
                kind="ruler" if re.search("ruler|lord|rules|स्वामी", q) else "house", house=number
            )
    return None

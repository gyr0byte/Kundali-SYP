"""Closed chart operations. Request anchors constrain selection, never supply evidence."""

import re
from dataclasses import dataclass
from typing import Literal
from unicodedata import normalize

from pydantic import BaseModel, ConfigDict, Field

from app.ai.intent import _NUMBERS, _PLANETS, _ordinal_or_number, _parse
from app.knowledge.chunking import Planet


class Arguments(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


class Body(Arguments):
    planet: Planet


class ClassicalBody(Body):
    planet: Literal["Sun", "Moon", "Mercury", "Mars", "Venus", "Jupiter", "Saturn"]


class Placement(Body):
    field: Literal["sign", "house"]


class Star(Body):
    field: Literal["nakshatra", "pada"]


class House(Arguments):
    house: int = Field(ge=1, le=12)


class Period(Arguments):
    level: Literal["MD", "AD", "PD"]


class Varga(Body):
    division: Literal["D9", "D10"]


class Knowledge(Body):
    scope: Literal["sign", "house", "nakshatra", "pada", "dignity"]


REGISTRY: dict[str, tuple[type[Arguments], str]] = {
    "get_planet_placement": (Placement, "Read one natal whole-sign house or zodiac sign."),
    "get_house_details": (House, "List all nine-body chart occupants of a natal house."),
    "get_planetary_dignity": (
        ClassicalBody,
        "Read degree-based natal dignity, not overall strength.",
    ),
    "get_nakshatra_details": (Star, "Read natal Nakshatra or its Pada including star."),
    "get_active_dasha": (Period, "Find the active Vimshottari lord at server time."),
    "get_dasha_timeline": (Period, "Read current period start and exclusive end in UTC."),
    "get_divisional_placement": (Varga, "Read a determinate D9 or D10 sign only."),
    "get_transit_details": (Body, "Read current sidereal transit sign using chart settings."),
    "retrieve_approved_knowledge": (Knowledge, "Resolve a natal fact for approved interpretation."),
}


@dataclass(frozen=True)
class Operation:
    name: str
    args: Arguments

    @property
    def level(self) -> str | None:
        return self.args.level if isinstance(self.args, Period) else None

    def clause(self) -> str | None:
        args = self.args
        if isinstance(args, Knowledge):
            return f"my {args.planet} {args.scope} meaning"
        if isinstance(args, Placement | Star):
            return f"my {args.planet} {args.field}"
        if self.name == "get_planetary_dignity" and isinstance(args, Body):
            return f"my {args.planet} dignity"
        if self.name == "get_active_dasha" and isinstance(args, Period):
            return "my current " + LEVELS[args.level]
        return None


PLANET_NE = dict(
    zip(
        "Sun Moon Mars Mercury Jupiter Venus Saturn Rahu Ketu".split(),
        "सूर्य चन्द्रमा मंगल बुध बृहस्पति शुक्र शनि राहु केतु".split(),
        strict=True,
    )
)


LEVELS = {"MD": "Mahadasha", "AD": "Antardasha", "PD": "Pratyantardasha"}
KINDS = {
    "sign": "get_planet_placement",
    "house": "get_planet_placement",
    "dignity": "get_planetary_dignity",
    "nakshatra": "get_nakshatra_details",
    "pada": "get_nakshatra_details",
}


def operation(name: str, **values: object) -> Operation:
    return Operation(name, REGISTRY[name][0].model_validate(values))


def natal(body: str, field: str, explain: bool = False) -> Operation:
    if field == "dignity" and body in {"Rahu", "Ketu"}:
        raise ValueError("Dignity undefined for lunar nodes")
    if explain:
        return operation("retrieve_approved_knowledge", planet=body, scope=field)
    return operation(KINDS[field], planet=body, **({} if field == "dignity" else {"field": field}))


@dataclass(frozen=True)
class Scope:
    baseline: tuple[Operation, ...]
    optional: tuple[Operation, ...] = ()

    def permits(self, proposed: tuple[Operation, ...]) -> bool:
        return (
            1 <= len(proposed) <= 3
            and len(set(proposed)) == len(proposed)
            and set(self.baseline) <= set(proposed) <= set(self.baseline + self.optional)
        )


_BODIES = "|".join(re.escape(word) for (word,) in _PLANETS)
_BODY = f"({_BODIES})"
_FIELDS = {
    **{field: field for field in KINDS},
    "राशि": "sign",
    "भाव": "house",
    "नक्षत्र": "nakshatra",
    "चरण": "pada",
    "अवस्था": "dignity",
    "rashi": "sign",
    "bhav": "house",
    "charan": "pada",
}


def _field_request(q: str) -> tuple[str, list[str], bool] | None:
    if m := re.fullmatch(rf"(show|list|explain|interpret) my {_BODY}(?:'s)? (.+)", q):
        verb, subject, words = m.groups()
    elif m := re.fullmatch(rf"मेरो {_BODY}को (.+) (देखाउनुहोस्|बुझाउनुहोस्)", q):
        subject, words, verb = m.groups()
    elif m := re.fullmatch(rf"mero {_BODY} ko (.+) (dekhaunu|bujhaunu)", q):
        subject, words, verb = m.groups()
    else:
        return None
    explain = verb in {"explain", "interpret", "बुझाउनुहोस्", "bujhaunu"}
    fields = [_FIELDS.get(w, "") for w in re.split(r", (?:and )?| (?:and|र|ra) ", words)]
    return _PLANETS[(subject,)], fields, explain


def _invalid_fields(fields: list[str], explain: bool) -> bool:
    return len(set(fields)) != len(fields) or len(fields) > (2 if explain else 3)


def malformed_compound(question: str) -> bool:
    """Prevent the generic clause parser from silently answering only a prefix."""
    q = " ".join(normalize("NFKC", question).casefold().replace("’", "'").split()).rstrip("?.।! ")
    if re.search(
        r",$| (?:and|also|र|अनि|साथै|ani|ra)"
        r"(?:$| (?:देखाउनुहोस्|बुझाउनुहोस्|dekhaunu|bujhaunu)$| (?:and|र|ra) )",
        q,
    ):
        return True
    request = _field_request(q)
    if not request:
        return False
    _, fields, explain = request
    return "" not in fields and _invalid_fields(fields, explain)


def _field_list(q: str) -> Scope | None:
    """One verb and one subject govern every field. Never drop a qualifier."""
    request = _field_request(q)
    if not request:
        return None
    planet, fields, explain = request
    if "" in fields or _invalid_fields(fields, explain):
        return None
    return Scope(tuple(natal(planet, field, explain) for field in fields))


def _single(q: str) -> Scope | None:
    if fields_scope := _field_list(q):
        return fields_scope
    # A broad placement overview admits several equally relevant selections.
    # Never allow an overview to widen into interpretation or a different body.
    if m := re.fullmatch(
        rf"(?:summari[sz]e|describe|show|give me)(?: an overview of)? my {_BODY}"
        r" (?:natal )?(?:placements|chart details|placement overview)",
        q,
    ):
        body = _PLANETS[(m[1],)]
        options = ["house", "pada", "nakshatra"]
        if body not in {"Rahu", "Ketu"}:
            options.append("dignity")
        return Scope((natal(body, "sign"),), tuple(natal(body, f) for f in options))
    if m := re.fullmatch(rf"मेरो {_BODY} र {_BODY}को राशि के हो", q):
        calls = tuple(natal(_PLANETS[(word,)], "sign") for word in m.groups())
        return Scope(calls) if len(set(calls)) == 2 else None
    if m := re.fullmatch(
        rf"(?:where is my|where's my|locate my|show my) {_BODY}(?: placement)?", q
    ):
        body = _PLANETS[(m[1],)]
        return Scope((natal(body, "sign"),), (natal(body, "house"),))
    if m := re.fullmatch(
        rf"(?:compare my|show my|where are my) {_BODY} (?:and|ra|र) {_BODY}(?: placements| signs)?",
        q,
    ):
        calls = tuple(natal(_PLANETS[(word,)], "sign") for word in m.groups())
        return Scope(calls) if len(set(calls)) == 2 else None
    if m := re.fullmatch(
        rf"(?:where is|show|locate) (?:my )?{_BODY} in (?:my )?(d9|d10)(?: chart)?", q
    ):
        return Scope(
            (
                operation(
                    "get_divisional_placement", planet=_PLANETS[(m[1],)], division=m[2].upper()
                ),
            )
        )
    if m := re.fullmatch(rf"(?:where is {_BODY} transiting now|current transit of {_BODY})", q):
        return Scope((operation("get_transit_details", planet=_PLANETS[(m[1] or m[2],)]),))
    if m := re.fullmatch(
        r"(?:which planets are in my (\S+) house|मेरो (\S+) भावमा कुन ग्रहहरू छन्"
        r"|mero (\S+) house ma kun graha chan)",
        q,
    ):
        word = next(w for w in m.groups() if w)
        num = int(_NUMBERS.get((word,), _ordinal_or_number(word) or "0"))
        if 1 <= num <= 12:
            return Scope((operation("get_house_details", house=num),))
        return None
    if q in {
        "what is my birth nakshatra and pada",
        "what are my birth nakshatra and pada",
        "मेरो जन्म नक्षत्र र चरण के हो",
        "mero janma nakshatra ra pada ke ho",
        "my birth nakshatra and pada",
    }:
        return Scope((natal("Moon", "pada"),))
    if m := re.fullmatch(
        rf"(?:where is my {_BODY},? and what is its dignity"
        rf"|mero {_BODY} ko rashi ra dignity kasto cha"
        rf"|मेरो {_BODY}को राशि र अवस्था के हो)",
        q,
    ):
        body = _PLANETS[(next(w for w in m.groups() if w),)]
        return Scope((natal(body, "house" if m[1] else "sign"), natal(body, "dignity")))
    if m := re.fullmatch(
        rf"(?:what does my {_BODY}'s sign and nakshatra mean"
        rf"|मेरो {_BODY}को राशि र नक्षत्रको अर्थ के हो"
        rf"|mero {_BODY} ko rashi ra nakshatra ko artha ke ho)",
        q,
    ):
        body = _PLANETS[(next(w for w in m.groups() if w),)]
        return Scope(tuple(natal(body, f, True) for f in ("sign", "nakshatra")))
    if m := re.fullmatch(
        rf"(?:is (?:my )?{_BODY} (?:exalted|debilitated)(?: in my chart)?"
        rf"|mero {_BODY} ko dignity kasto cha)",
        q,
    ):
        return Scope((natal(_PLANETS[(m[1] or m[2],)], "dignity"),))
    for level, label in LEVELS.items():
        alias = {"MD": "महादशा", "AD": "अन्तर्दशा", "PD": "प्रत्यन्तर्दशा"}[level]
        if re.fullmatch(
            rf"(?:when does my current {label.lower()} end|my current {label.lower()} timeline"
            rf"|मेरो हालको {alias} कहिले सकिन्छ)",
            q,
        ):
            return Scope((operation("get_dasha_timeline", level=level),))
        if re.fullmatch(
            rf"(?:which {label.lower()} am i currently (?:going through|in)"
            rf"|अहिले मेरो कुन {alias} चलिरहेको छ"
            rf"|ahile mero kun {label.lower()} chalirako cha|my current {label.lower()})",
            q,
        ):
            return Scope((operation("get_active_dasha", level=level),))
    # Reuse the existing conservative multilingual vocabulary. Never strip asserted
    # signs, degrees, house numbers, other charts or additional qualifiers.
    if re.search(r"[?.।]| (?:and|र|ra) ", q):
        return None
    parsed = _parse(q)
    if (
        parsed
        and "chart" in parsed
        and len(parsed.get("planet_name", ())) == 1
        and set(parsed)
        <= ({"chart", "planet_name", "grammar", "question", "general"} | KINDS.keys())
        and len(fields := set(parsed) & KINDS.keys()) == 1
    ):
        body = next(iter(parsed["planet_name"]))
        return Scope(
            (natal(body, fields.pop(), "general" in parsed or "mean" in parsed.get("grammar", ())),)
        )
    return None


def request_scope(question: str) -> Scope | None:
    try:
        return _scope(question)
    except ValueError:
        return None


def _scope(question: str) -> Scope | None:
    q = " ".join(normalize("NFKC", question).casefold().replace("’", "'").split()).rstrip("?.।")
    if not q or len(q) > 300 or re.search(r"[/\\:@=<>]", q):
        return None
    if scope := _single(q):
        return scope
    chunks = re.split(r"[?.।]+ +|,? (?:and|र|ra) ", q)
    if not 2 <= len(chunks) <= 3:
        return None
    calls: list[Operation] = []
    for chunk in chunks:
        group = _single(chunk)
        if not group or any(c.clause() is None for c in group.baseline):
            return None
        calls.extend(group.baseline)
    # Reserve one part for a knowledge limitation if a search has no match.
    limit = 2 if any(isinstance(call.args, Knowledge) for call in calls) else 3
    concepts = {(call.clause() or "").removesuffix(" meaning") for call in calls}
    return Scope(tuple(calls)) if len(calls) == len(concepts) <= limit else None

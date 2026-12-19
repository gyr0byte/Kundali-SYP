"""Prototype only. Bind one released referent, then enumerate local operations."""

import re
from dataclasses import dataclass
from unicodedata import normalize

from app.ai.conversation_context import _LEVEL, Focus, Reference
from app.ai.intent import _PLANETS
from app.ai.natural_reading import natural_reading
from app.ai.overview_scope import Topic
from app.ai.tool_scope import (
    _BODY,
    _FIELDS,
    Body,
    Knowledge,
    Operation,
    Scope,
    natal,
    operation,
    request_scope,
)


@dataclass(frozen=True)
class Menu:
    options: tuple[Scope, ...] = ()
    inherited: bool = False
    prompt: str = ""
    temporal: str = "unspecified"
    action: str = ""

    def choices(self) -> tuple[tuple[int, tuple[str, ...]], ...]:
        """Isolated selector input. Local IDs and operation descriptions only."""
        if self.prompt != "action" or len(self.options) < 2:
            return ()
        return tuple(
            (
                i,
                tuple(
                    op.clause() or f"current {op.level} start and exclusive end"
                    for op in scope.baseline
                ),
            )
            for i, scope in enumerate(self.options)
        )

    def choose(self, index: int) -> Scope | None:
        """Offline selection only. No free-form arguments or client operations."""
        if type(index) is int and 0 <= index < len(self.options):
            return self.options[index]
        return None

    @property
    def automatic(self) -> Scope | None:
        return self.options[0] if len(self.options) == 1 and not self.prompt else None


PROMPTS = {
    "level": (
        "Which level do you mean — Mahadasha, Antardasha or Pratyantardasha?",
        "महादशा, अन्तर्दशा वा प्रत्यन्तर्दशा कुन तह सोध्नुभएको हो?",
    ),
    "planet": (
        "Which planet do you mean? Please name it and the placement you want.",
        "कुन ग्रहको कुन विवरण चाहनुहुन्छ?",
    ),
    "action": (
        "Do you want the current lord or the period dates? Please include the Dasha level.",
        "हालको दशाको स्वामी वा सुरु र अन्त्य मिति चाहनुहुन्छ? दशाको तह पनि लेख्नुहोस्।",
    ),
    "placement_time": (
        "Which planet do you mean, and are you asking about your birth chart or a transit?",
        "कुन ग्रहको जन्मकुण्डलीको स्थान वा हालको गोचर सोध्नुभएको हो?",
    ),
    "time": (
        "I can check periods active now only. I can’t calculate that time scope here.",
        "यहाँ हाल चलिरहेको दशा मात्र हेर्न सकिन्छ।",
    ),
}
_LEVELS = _LEVEL | {
    "md": "MD",
    "ad": "AD",
    "pd": "PD",
    "अंतरदशा": "AD",
    "अन्तरदशा": "AD",
    "प्रत्यन्तरदशा": "PD",
}
_LEVEL_WORD = "(?:" + "|".join(_LEVELS) + "|dasha|दशा)"
_NOW = r"(?:right now|currently|current|now|ahileko|ahile|अहिले|हालको|हाल)"
_SUBJECT = rf"(?:(?:{_NOW}|my|the|मेरो|mero|यो|this|running) ){{0,3}}(?P<level>{_LEVEL_WORD})"
_END = r"(?:end|ends|finish|finishes|expire|over|सकिन्छ|टुंगिन्छ|समाप्त हुन्छ|sakk?inchha|sakk?incha)"
_REF = r"(?:it|that|this|that period|त्यो|यो|yo|tyo)"
_SUFFIX = r"(?: please| bhannus| त| चाहिँ| chai)?"
_ACTIVE = (
    rf"(?:(?:which planet rules|which|what is|what's|what|kun|कुन|{_NOW}|"
    rf"मेरो|mero|my|and|अनि|ani|what about) ){{0,4}}{_SUBJECT}"
    r"(?: (?:am i (?:currently )?(?:running|in)|is (?:running|active|going on)|"
    r"चलिरहेको छ|चलिरहेछ|चल्दैछ|चल्दै छ|चल्छ|chaldai cha|chalirako cha|"
    rf"chaliraheko cha|kun ho|कुन हो|हो|ho))?(?: {_NOW})?"
)
_DATES = r"(?:dates|timeline|start and end dates|period dates|मिति|समयावधि)"
_PREFIX = r"(?:(?:show me|show|give me|tell me|please|could you show me|can you show me) )?"


def _period(q: str, last: Operation | None) -> Menu | None:
    time = "current" if re.search(rf"(?:^| ){_NOW}(?: |$)", q) else "unspecified"
    target = rf"(?:{_SUBJECT}|{_REF})"
    for action, pattern in (
        (
            "end",
            rf"(?:when (?:does|will|is) )?{target} (?:कहिले |kahile |कहिले सम्म |kati bela )?{_END}",
        ),
        ("timeline", rf"(?:how much time (?:is )?left in |how long (?:is )?left in ){target}"),
        ("timeline", rf"(?:is )?{target} almost (?:up|over)"),
        ("timeline", rf"{target}(?:मा| मा)? कति समय बाँकी छ"),
        ("timeline", rf"{target} (?:ma )?kati samaya baki (?:cha|chha)"),
        ("timeline", rf"(?:(?:what|which|the) )?{_DATES} (?:of |for )?{target}"),
        ("timeline", rf"{target}(?: को| ko)? {_DATES}(?: देखाउनुहोस्| dekhaunu)?"),
        ("active", _ACTIVE),
    ):
        m = re.fullmatch(_PREFIX + pattern + _SUFFIX, q)
        if not m:
            continue
        explicit = m["level"]
        level = _LEVELS.get(explicit) if explicit else last.level if last else None
        if not level:
            return Menu(prompt="level", action=action, temporal=time)
        if (
            action == "active"
            and re.fullmatch(
                rf"(?:and|अनि|ani|what about) (?:the |my |मेरो |mero )?{_LEVEL_WORD}", q
            )
            and last
            and last.name == "get_dasha_timeline"
        ):
            return Menu(
                (Scope((operation("get_dasha_timeline", level=level),)),),
                True,
                temporal=time,
                action="timeline",
            )
        name = "get_active_dasha" if action == "active" else "get_dasha_timeline"
        return Menu(
            (Scope((operation(name, level=level),)),), not explicit, temporal=time, action=action
        )
    if re.fullmatch(rf"when does {_REF} start|(?:कहिले|kahile) {_END}", q):
        if not last or not last.level:
            return Menu(prompt="level")
        return Menu(
            (Scope((operation("get_dasha_timeline", level=last.level),)),),
            True,
            action="timeline" if q.endswith("start") else "end",
        )
    # Closed vocabulary but uncertain syntax. Enumerate both actions from a level
    # anchor without deciding which relationship the user expressed.
    words = q.split()
    anchors = [_LEVELS[w] for w in words if w in _LEVELS]
    if len(anchors) == 1 and set(words) <= set(_LEVELS) | set(
        "could can i get the a window for my running current of ruler lord "
        "give me show dates span period duration details about "
        "please tell in effect time frame".split()
    ):
        return Menu(
            tuple(
                Scope((operation(name, level=anchors[0]),))
                for name in ("get_active_dasha", "get_dasha_timeline")
            ),
            prompt="action",
            temporal=time,
        )
    if re.search(rf"(?:^| ){_LEVEL_WORD}(?: |$)", q) and re.search(
        r"\d|next|last|previous|tomorrow|yesterday|was |will be|अर्को|गत |भोलि|arko|agami|पहिले", q
    ):
        return Menu(prompt="time", temporal="unsupported")
    return None


_FIELD = "(" + "|".join(_FIELDS) + "|ghar|घर)"


def _placement(q: str, last: Operation | None) -> Menu | None:
    args = last.args if last and last.clause() else None
    prior = args.planet if isinstance(args, Body) else None
    prop = args.scope if isinstance(args, Knowledge) else getattr(args, "field", "dignity")
    if re.fullmatch(
        r"(?:can you |please )?(?:explain|interpret) (?:that|this|its) "
        r"(?:placement|position|result)",
        q,
    ):
        return Menu((Scope((natal(prior, prop, True),)),), True) if prior else Menu(prompt="planet")
    if m := re.fullmatch(
        rf"(?:no,? |sorry,? |होइन,? |haina,? )?"
        rf"(?:i meant |what about |and |अनि |ani |मैले )?{_BODY}(?:को| ko)?"
        r"(?: instead| भन्न खोजेको| भनेको| bhanna khojeko| chai)",
        q,
    ):
        if not prior:
            return Menu(prompt="planet")
        return Menu((Scope((natal(_PLANETS[m[1],], prop, isinstance(args, Knowledge)),)),), True)
    if m := re.fullmatch(rf"(?:no,? i meant|sorry,? i meant|i meant|होइन,?|haina,?) {_BODY}", q):
        if not prior:
            return Menu(prompt="planet")
        return Menu((Scope((natal(_PLANETS[m[1],], prop, isinstance(args, Knowledge)),)),), True)
    if m := re.fullmatch(
        r"(?:and |अनि |ani )?(?:could you |can you |please )?"
        r"(?:show |tell me |explain |interpret |what is |what about |which |what )?"
        r"(?:its |that planet's |त्यसको |यसको |tesko |tyasko |yesko )?"
        + _FIELD
        + r"(?: is it in| does it occupy| के हो| कुन हो| ke ho| ko artha| को अर्थ|को अर्थ)?"
        r"(?: पनि| too)?"
        r"(?: please| बताउनुहोस्| बुझाउनुहोस्| bhannus| chai| चाहिँ| now)?",
        q,
    ):
        if q.endswith(" now"):
            return Menu(prompt="placement_time")
        if not prior:
            return Menu(prompt="planet")
        explain = bool(re.search("explain|interpret|अर्थ|artha|बुझाउनुहोस्", q))
        return Menu((Scope((natal(prior, _FIELDS.get(m[1], "house"), explain),)),), True)
    return None


def route(question: str, focus: Focus) -> Menu | None:
    q = " ".join(normalize("NFKC", question).casefold().replace("’", "'").split()).rstrip("?.।")
    if not q or len(q) > 300:
        return None
    try:
        last = focus[0].resolve() if len(focus) == 1 and isinstance(focus[0], Reference) else None
        if period := _period(q, last):
            return period
        if focus and isinstance(focus[0], Topic) and focus[0].planet:
            last = natal(focus[0].planet, "sign") if len(focus) == 1 else None
            # An overview has no single requested property to substitute.
            if not re.search(rf"(?:^| ){_FIELD}(?: |$)", q):
                return None
        if one := _placement(q, last):
            return one
        chunks = re.split(r",? (?:and|र|ra) ", q)
        if not 2 <= len(chunks) <= 3:
            return None
        # Bind parallel possessives to the same verified prior subject only.
        # Do not silently switch the antecedent midway through a compound.
        if re.match(r"(?:its|त्यसको|यसको|tesko|tyasko|yesko) ", q):
            groups = [_placement(chunk, last) for chunk in chunks]
            if any(g is None for g in groups):
                return None
            calls = tuple(g.automatic.baseline[0] for g in groups if g and g.automatic)
            if len(set(calls)) != len(chunks) or any(
                isinstance(op.args, Knowledge) for op in calls
            ):
                return Menu(prompt="planet")
            return Menu((Scope(calls),), True)
        items = []
        for chunk in chunks:
            m = re.fullmatch(
                rf"(?:मेरो |mero |my )?{_BODY}(?:को| ko|'s)? {_FIELD}"
                r"(?: बताउनुहोस्| देखाउनुहोस्| bhannus| dekhaunu)?",
                chunk,
            )
            if not m:
                return None
            items.append(natal(_PLANETS[m[1],], _FIELDS.get(m[2], "house")))
        if len(set(items)) == len(items) and q.startswith(("मेरो ", "mero ", "my ")):
            return Menu((Scope(tuple(items)),))
    except ValueError:
        return Menu(prompt="planet")
    return None


def candidates(question: str, focus: Focus) -> Menu | None:
    """After screening and any required UI confirmation, before execution."""
    if menu := route(question, focus):
        return menu
    standard = request_scope(question) or natural_reading(question)
    return Menu((standard,)) if isinstance(standard, Scope) else None

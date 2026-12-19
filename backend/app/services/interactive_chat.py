"""Single-worker temporary choices for the isolated synthetic assistant."""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from secrets import token_urlsafe
from threading import Lock
from typing import Literal
from unicodedata import normalize
from uuid import UUID

from fastapi import HTTPException
from pydantic import Field
from sqlalchemy.orm import Session

from app.ai import capability_constraints as cc
from app.ai.context_router import PROMPTS, route
from app.ai.intent import _PLANETS, colour_planet
from app.ai.rendering import FallbackCode
from app.ai.response_planning import screen_question
from app.ai.semantic_fallback import options
from app.ai.tool_scope import (
    LEVELS,
    PLANET_NE,
    Operation,
    Placement,
    Scope,
    Star,
    natal,
    operation,
    request_scope,
)
from app.api.schemas.chat import ChatRequest, MultipartChatResponse, UnavailableChatPart
from app.core.clock import Clock
from app.core.config import Settings
from app.knowledge.provenance import Record
from app.services import chat_service as chat
from app.services.chart_service import SnapshotEvidenceStamp
from app.services.tool_chat import TurnContext

# Positive vocabulary for the entire unfamiliar clause. No arbitrary trailing modifiers.
_OWNER = {"my", "mero", "मेरो"}
_FILLER = (
    set(
        """
a the in of on at is does can could you please tell me find show locate give which what
chart birth natal wheel number sits sit fall falls land lands occupy occupies placed
located would be i see for under to belong belongs
कुन कति नम्बर मा मेरो जन्म कुण्डली कुण्डलीमा छ पर्छ परेको बसेको रहेको देखिन्छ पर्दछ
भन्नुहोस् देखाउनुहोस् बताउनुहोस् बताइदिनुहोस् को चाहिँ हो
kun kati number ma janma kundali cha chha parcha parchha pareko baseko raheko dekhincha
bhannus dekhaunu bataunu bhandinus ko chai ho
""".split()
    )
    - _OWNER
)
_FIELDS = {
    **dict.fromkeys("house भाव भावमा घर घरमा bhav bhaw ghar".split(), "house"),
    **dict.fromkeys("sign राशि राशिमा rashi rasi zodiac".split(), "sign"),
}
_OPEN = set("where placement position location sector कता कहाँ स्थान स्थानमा kata kaha sthan".split())
_INTERPRET = {"interpret", "explain", "बुझाउनुहोस्", "bujhaunu"}


def _compatible(clause: str, item: cc.Read) -> bool:
    if item.field not in ("sign", "house") or item.planet not in PLANET_NE:
        return False
    words = clause.split()
    subjects = [_PLANETS[w,] for w in words if (w,) in _PLANETS]
    fields = {_FIELDS[w] for w in words if w in _FIELDS}
    return (
        sum(w in _OWNER for w in words) == 1
        and subjects == [item.planet]
        and (fields == {item.field} if fields else bool(_OPEN.intersection(words)))
        and item.interpret == bool(_INTERPRET.intersection(words))
        and all(
            w in _OWNER
            or w in _FILLER
            or w in _FIELDS
            or w in _OPEN
            or w in _INTERPRET
            or (w,) in _PLANETS
            for w in words
        )
    )


def _preview(items: tuple[cc.Read, ...]) -> str:
    en, ne = [], []
    for item in items:
        en.append(("interpret" if item.interpret else "show") + f" {item.planet}’s {item.field}")
        field = "भाव" if item.field == "house" else "राशि"
        action = "व्याख्या गरूँ" if item.interpret else "देखाऊँ"
        ne.append(f"{PLANET_NE[item.planet]}को {field} {action}")
    return (
        "In your birth chart, shall I "
        + " and ".join(en)
        + "?\nतपाईंको जन्मकुण्डलीमा "
        + " र ".join(ne)
        + "?"
    )


def describe_limit(req: ChatRequest, result: MultipartChatResponse) -> MultipartChatResponse:
    """Explain known gaps only after ordinary screening and evidence handling."""
    if result.outcome != "unavailable" or len(result.parts) != 1:
        return result
    part = result.parts[0]
    if not isinstance(part, UnavailableChatPart):
        return result
    q = " ".join(normalize("NFKC", req.question).casefold().split()).rstrip("?.।")
    ne = req.language == "ne"
    if part.reason == "insufficient_knowledge" and (planet := colour_planet(q)):
        message = (
            f"{PLANET_NE[planet]}सँग परम्परागत रूपमा जोडिने रङबारे यहाँ स्वीकृत पाठ उपलब्ध छैन। "
            f"ग्रहको परिचयका लागि ‘{PLANET_NE[planet]}को बारेमा बताउनुहोस्’ भनेर सोध्न सक्नुहुन्छ।"
            if ne
            else f"I don’t have an approved passage about the traditional colour of {planet}. "
            f"For its general symbolism, ask “What does {planet} represent?”"
        )
        return result.model_copy(update={"parts": (part.model_copy(update={"message": message}),)})
    if part.reason != "unsupported_request":
        return result
    personal = re.fullmatch(
        r"(?:(?:what(?: is|'s|’s)|tell me|show me) )?(?:my )?lucky colou?rs?"
        r"|(?:what|which) colou?r is lucky for me|(?:my )?lucky (?:रङ|रंग)"
        r"|(?:मेरो|mero|my) (?:शुभ|भाग्यशाली|lucky|shubh|subha|shubha) "
        r"(?:रङ|रंग|rang|ranga|colou?r)(?: के हो| कुन हो| ke ho| kun ho)?",
        q,
    )
    if personal:
        message = (
            "कुण्डलीबाट तपाईंको शुभ रङ छान्ने प्रमाणित विधि छैन। कुनै रङले भाग्यको ग्यारेन्टी गर्दैन। "
            "ग्रहको परम्परागत अर्थ बुझ्न ‘बुधको बारेमा बताउनुहोस्’ भनेर सोध्न सक्नुहुन्छ।"
            if ne
            else "I can’t choose a lucky colour from your chart. No colour guarantees luck. "
            "To explore traditional planetary symbolism, try “What does Mercury represent?”"
        )
    elif re.fullmatch(
        r"(?:what are |explain )?(?:traditional |planetary |zodiac )colou?r associations"
        r"|(?:ग्रहहरूको रङ|graha ko rang|planetary colou?rs)",
        q,
    ):
        message = (
            "एउटा ग्रहको नाम लिएर सोध्नुहोस्, जस्तै ‘बुधको परम्परागत रङ के हो?’ "
            "स्वीकृत स्रोत उपलब्ध भएमा मात्र रङको सम्बन्ध देखाउन सकिन्छ।"
            if ne
            else "Ask about one planet, for example “What colour is associated with Mercury?” "
            "I can only explain associations with an approved source."
        )
    else:
        message = ""
    if message:
        return result.model_copy(
            update={
                "parts": (
                    part.model_copy(
                        update={"reason": "insufficient_knowledge", "message": message}
                    ),
                )
            }
        )
    if q in {"d60", "d-60", "d60 chart", "my d60"}:
        message = (
            "यो सहायकमा D60 कुण्डली उपलब्ध छैन। जन्मकुण्डलीको राशि वा भाव सोध्नुहोस्।"
            if ne
            else "D60 charts are unavailable here. You can ask for a natal sign or house."
        )
    elif q in {
        "do i have gajakesari yoga",
        "check my gajakesari yoga",
        "gajakesari yoga",
        "गजकेसरी योग",
    }:
        message = (
            "यो सहायकले गजकेसरी योग जाँच गर्न सक्दैन।"
            if ne
            else "This assistant cannot check for Gajakesari Yoga."
        )
    else:
        return result
    return result.model_copy(update={"parts": (part.model_copy(update={"message": message}),)})


class Reply(Record):
    nonce: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")
    action: Literal["sign", "house", "MD", "AD", "PD", "lord", "dates", "confirm", "cancel"]


class InteractiveRequest(ChatRequest):
    reply: Reply | None = None


class Prompt(Record):
    nonce: str
    kind: Literal["placement", "period", "action", "confirm"]
    prompt: str


@dataclass(frozen=True)
class Choice:
    kind: Literal["placement", "period", "action", "confirm"]
    prompt: str
    options: dict[str, Scope]


def recognize(req: ChatRequest, turn: TurnContext) -> Choice | Scope | None:
    """None delegates to the full ordinary Assistant, including its safety screen."""
    if not req.snapshot_id or isinstance(screen_question(req.question), FallbackCode):
        return None
    q = " ".join(normalize("NFKC", req.question).casefold().replace("’", "'").split()).rstrip("?.।")
    ne = req.language == "ne"
    menu = route(q, turn.previous)
    if menu and menu.prompt == "action":
        # Bind the two server-generated candidates to the existing one-use choice.
        current, timeline = menu.options
        return Choice(
            "action",
            "हालको दशाको स्वामी जान्न चाहनुहुन्छ कि सुरु र अन्त्य मिति?"
            if ne
            else "Would you like the ruling planet or the start and end dates?",
            {"lord": current, "dates": timeline},
        )
    if menu and menu.prompt == "level":
        name = "get_active_dasha" if menu.action == "active" else "get_dasha_timeline"
        return Choice(
            "period", PROMPTS["level"][ne], {k: Scope((operation(name, level=k),)) for k in LEVELS}
        )
    if menu:
        # Let the shared service bind and recheck the selected referent.
        return None
    ordinary = request_scope(req.question)
    if ordinary and len(ordinary.optional) == 1 and len(ordinary.baseline) == 1:
        first = ordinary.baseline[0].args
        if isinstance(first, Placement) and ordinary.optional == (natal(first.planet, "house"),):
            q = f"where is my {first.planet.lower()}"
    elif ordinary:
        return None
    try:
        items, inherited = cc._constraints(q, turn.previous)
        if items and len(items) <= 3 and all(isinstance(i, (cc.Read, cc.Current)) for i in items):
            decision = cc.validate_request(
                req.question, cc.Proposal(requests=items).model_dump_json(), turn.previous
            )
            if decision.status == "verified":
                turn.inherited = inherited
                return Scope(tuple(s for s in decision.steps if isinstance(s, Operation)))
        clauses = re.split(r" (?:and|र|ra) ", q)
        if len(clauses) > 3:
            return None
        reads: list[cc.Read] = []
        for clause in clauses:
            words = clause.split()
            bodies = [_PLANETS[w,] for w in words if (w,) in _PLANETS]
            if len(bodies) != 1:
                return None
            body = bodies[0]
            fields = {_FIELDS[w] for w in words if w in _FIELDS}
            explain = bool(_INTERPRET.intersection(words))
            item = cc.Read.model_validate(
                dict(planet=body, field=next(iter(fields), "house"), interpret=explain)
            )
            if not _compatible(clause, item) or item in reads:
                return None
            if not fields:
                if len(clauses) != 1:
                    return None
                verb = "interpret" if explain else "show"
                action = "व्याख्या गरूँ" if explain else "देखाऊँ"
                return Choice(
                    "placement",
                    f"{PLANET_NE[body]}को राशि वा भाव कुन {action}?"
                    if ne
                    else f"Shall I {verb} the sign or house of your natal {body}?",
                    {f: Scope((natal(body, f, explain),)) for f in ("sign", "house")},
                )
            reads.append(item)
        if len(reads) > 2 and any(r.interpret for r in reads):
            return None
        if len({(r.planet, r.field) for r in reads}) != len(reads):
            return None
        return Choice(
            "confirm",
            _preview(tuple(reads)).splitlines()[int(ne)],
            {"confirm": Scope(tuple(natal(r.planet, r.field, r.interpret) for r in reads))},
        )
    except ValueError:
        return None


@dataclass(frozen=True, repr=False)
class Pending:
    nonce: str
    request: ChatRequest
    stamp: SnapshotEvidenceStamp
    issued: datetime
    choice: Choice


class Choices:
    """One outstanding choice per authenticated family. Never accept client operations."""

    def __init__(self) -> None:
        self.lock = Lock()
        self.entries: dict[tuple[UUID, UUID], Pending] = {}

    def exchange(
        self,
        key: tuple[UUID, UUID],
        req: InteractiveRequest,
        now: datetime,
        pending: Pending | None = None,
    ) -> Pending | None:
        with self.lock:
            self.entries = {
                k: v
                for k, v in self.entries.items()
                if timedelta() <= now - v.issued < timedelta(minutes=2)
            }
            old = self.entries.get(key)
            if req.reply:
                if not old or old.nonce != req.reply.nonce:
                    raise HTTPException(409, "Choice expired")
                del self.entries[key]
                if (
                    old.request.question,
                    old.request.language,
                    old.request.snapshot_id,
                    old.request.context_token,
                ) != (req.question, req.language, req.snapshot_id, req.context_token):
                    raise HTTPException(409, "Choice changed")
                return old
            self.entries.pop(key, None)
            if pending:
                if len(self.entries) >= 128:
                    raise HTTPException(429, "Too many choices")
                self.entries[key] = pending
            return None


choices = Choices()


def fallback_choice(
    req: ChatRequest, turn: TurnContext, response: MultipartChatResponse
) -> Choice | None:
    """Offer only a screened, unresolved clause. Never reinterpret a grounded refusal."""
    if (
        (isinstance(req, InteractiveRequest) and req.reply)
        or not req.snapshot_id
        or turn.inherited
        or turn.selector is not None
        or response.outcome != "unavailable"
        or len(response.parts) != 1
        or not isinstance(response.parts[0], UnavailableChatPart)
        or response.parts[0].reason != "unsupported_request"
    ):
        return None
    screened = screen_question(req.question)
    if isinstance(screened, FallbackCode) or len(screened) != 1:
        return None
    menu = options(req.question, turn.previous)
    if not menu:
        return None
    ne = req.language == "ne"
    if menu.prompt == "action":
        return Choice(
            "action",
            f"{menu.anchor} को स्वामी वा मिति र बाँकी समय?"
            if ne
            else f"For {menu.anchor}, show the lord or the dates and time left?",
            menu.operations,
        )
    if menu.prompt == "level":
        return Choice(
            "period",
            PROMPTS["level"][ne],
            {k: Scope((operation("get_active_dasha", level=k),)) for k in LEVELS},
        )
    planet = PLANET_NE[menu.anchor] if ne else menu.anchor
    if not menu.operations:
        return Choice(
            "placement",
            f"{planet}को राशि वा भाव देखाऊँ?" if ne else f"Show the sign or house of {planet}?",
            {k: Scope((natal(menu.anchor, k),)) for k in ("sign", "house")},
        )
    ((field, scope),) = menu.operations.items()
    label = {"house": "भाव", "sign": "राशि", "nakshatra": "नक्षत्र", "pada": "चरण"}[field]
    prompt = (
        f"जन्मकुण्डलीमा {planet}को {label} देखाऊँ?"
        if ne
        else f"Show {planet}’s natal {field.title() if field in ('nakshatra', 'pada') else field}?"
    )
    return Choice("confirm", prompt, {"confirm": scope})


def saved_clarification(
    req: ChatRequest, turn: TurnContext, response: MultipartChatResponse
) -> MultipartChatResponse:
    """Saved chat has no pending nonce. A full restatement is its own authorization."""
    choice = fallback_choice(req, turn, response)
    if not choice:
        return response
    message = choice.prompt
    if choice.kind == "confirm":
        op = choice.options["confirm"].baseline[0]
        args = op.args
        if not isinstance(args, Placement | Star):
            return response
        if req.language == "ne":
            field = {"house": "भाव", "sign": "राशि", "nakshatra": "नक्षत्र", "pada": "चरण"}[
                args.field
            ]
            message += f" हो भने ‘मेरो {PLANET_NE[args.planet]}को {field} के हो?’ लेख्नुहोस्।"
        else:
            message += f" To confirm, ask “My {args.planet} {args.field}?”"
    return chat.multipart_fallback(req.language, FallbackCode.UNSUPPORTED_REQUEST).model_copy(
        update={"message": message}
    )


def prepare(
    db: Session,
    req: InteractiveRequest,
    owner: UUID,
    family: UUID,
    settings: Settings,
    clock: Clock,
    turn: TurnContext,
) -> Prompt | Literal["cancel"] | tuple[Scope | None, SnapshotEvidenceStamp | None]:
    key = owner, family
    chat.recheck_chat_account(db, owner)
    if req.reply:
        old = choices.exchange(key, req, clock.now())
        if not old or (req.context_token and not turn.token):
            raise HTTPException(409, "Choice expired")
        if req.reply.action == "cancel":
            return "cancel"
        scope = old.choice.options.get(req.reply.action)
        if not scope:
            raise HTTPException(409, "Invalid choice")
        return scope, old.stamp
    result = recognize(req, turn)
    return offer(db, req, owner, family, settings, clock, turn, result)


def offer(
    db: Session,
    req: InteractiveRequest,
    owner: UUID,
    family: UUID,
    settings: Settings,
    clock: Clock,
    turn: TurnContext,
    result: Choice | Scope | None,
) -> Prompt | tuple[Scope | None, SnapshotEvidenceStamp | None]:
    key = owner, family
    choices.exchange(key, req, clock.now())
    if isinstance(result, Choice) and req.snapshot_id:
        loaded = chat.read_owned_snapshot_evidence(
            db, req.snapshot_id, owner_id=owner, app_settings=settings
        )
        if not loaded:
            raise HTTPException(404, "Item not found")
        snapshot, stamp = loaded
        if not snapshot.is_current_profile_revision:
            raise HTTPException(409, "Chart changed")
        if req.context_token and (
            not turn.token
            or (turn.token.revision, turn.token.digest)
            != (stamp.profile_revision, stamp.ciphertext_sha256.hex())
        ):
            raise HTTPException(409, "Context expired")
        pending = Pending(token_urlsafe(), req, stamp, clock.now(), result)
        choices.exchange(key, req, pending.issued, pending)
        return Prompt(nonce=pending.nonce, kind=result.kind, prompt=result.prompt)
    return (result if isinstance(result, Scope) else None), None

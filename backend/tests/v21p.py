"""Single-conversation offline experiment. Only the simulator can submit a user event."""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from secrets import token_urlsafe
from threading import Lock
from unicodedata import normalize
from uuid import UUID

from fastapi import HTTPException

from app.ai import capability_constraints as cc
from app.ai.capabilities import CATALOGUE
from app.ai.intent import _PLANETS
from app.ai.rendering import FallbackCode
from app.ai.response_planning import screen_question
from app.ai.tool_scope import Operation, Placement, request_scope
from app.ai.validator import decode_response
from app.api.schemas.chat import ChatRequest
from app.core.security import DecryptionError
from app.services import capability_rehearsal as service
from app.services import chat_service as chat
from app.services.capability_rehearsal import Outcome, Rehearsal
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
_NAMES = dict(
    zip(
        "Sun Moon Mars Mercury Jupiter Venus Saturn Rahu Ketu".split(),
        "सूर्य चन्द्रमा मंगल बुध बृहस्पति शुक्र शनि राहु केतु".split(),
        strict=True,
    )
)


def _compatible(clause: str, item: cc.Read) -> bool:
    if item.field not in ("sign", "house") or item.planet not in _NAMES:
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


def _candidate(q: str, raw: str) -> tuple[cc.Read, ...]:
    payload, _ = decode_response(raw)
    if len(payload) > 1024:
        raise ValueError
    items = cc.Proposal.model_validate_json(payload).requests
    clauses = re.split(r" (?:and|र|ra) ", q)
    reads = []
    for clause, item in zip(clauses, items, strict=True):
        if not isinstance(item, cc.Read) or not _compatible(clause, item):
            raise ValueError
        cap = CATALOGUE["interpret" if item.interpret else "read"]
        op = cc._compile(item)
        if cap.state != "operational" or not isinstance(op, Operation) or op.name not in cap.tools:
            raise ValueError
        if item in reads:
            raise ValueError
        reads.append(item)
    return tuple(reads)


def _preview(items: tuple[cc.Read, ...]) -> str:
    en, ne = [], []
    for item in items:
        en.append(("interpret" if item.interpret else "show") + f" {item.planet}’s {item.field}")
        field = "भाव" if item.field == "house" else "राशि"
        action = "व्याख्या गरूँ" if item.interpret else "देखाऊँ"
        ne.append(f"{_NAMES[item.planet]}को {field} {action}")
    return (
        "In your birth chart, shall I "
        + " and ".join(en)
        + "?\nतपाईंको जन्मकुण्डलीमा "
        + " र ".join(ne)
        + "?"
    )


@dataclass(frozen=True)
class Preview:
    nonce: str
    text: str


@dataclass(frozen=True, repr=False)
class Pending:
    preview: Preview
    request: tuple[str, str, UUID | None, str | None]
    owner: UUID
    family: UUID
    stamp: SnapshotEvidenceStamp
    issued: datetime
    items: tuple[cc.Read, ...]


def _binding(req: ChatRequest) -> tuple[str, str, UUID | None, str | None]:
    return req.question, req.language, req.snapshot_id, req.context_token


class Experiment:
    """One private pending record, consumed even on mismatch. No client-supplied plan on reply."""

    def __init__(self, runner: Rehearsal):
        self.runner = runner
        self._pending: Pending | None = None
        self._lock = Lock()

    def ask(self, req: ChatRequest, injected: str = "") -> Outcome | Preview:
        with self._lock:
            self._pending = None
            r = self.runner
            if r.db.in_transaction():
                raise RuntimeError("Use a fresh dedicated read session")
            if isinstance(screen_question(req.question), FallbackCode):
                return Outcome("unsupported")
            turn = TurnContext()
            turn.restore(req, r.family, r.owner, r.settings, r.clock)
            q = " ".join(
                normalize("NFKC", req.question).casefold().replace("’", "'").split()
            ).rstrip("?.।")
            items, inherited = cc._constraints(q, turn.previous)
            if items:
                if len(items) > 3:
                    return Outcome("unsupported")
                return r.run(req, cc.Proposal(requests=items).model_dump_json())
            if inherited or req.context_token is not None or not req.snapshot_id:
                return Outcome("clarify")
            try:
                # Preserve ordinary placement recognition even where I.1 has no grammar.
                scope = request_scope(req.question)
                if scope:
                    if scope.optional or not all(
                        isinstance(s.args, Placement) for s in scope.baseline
                    ):
                        return Outcome("unsupported")
                    local = cc.Proposal(requests=cc._from_scope(scope))
                    _candidate(q, local.model_dump_json())
                    return self._execute(req, cc.Decision("verified", scope.baseline), None)
                reads = _candidate(q, injected)
            except ValueError:
                return Outcome("unverified")
            try:
                expires = service._session(r.db, r.owner, r.family)
                now = r.clock.now()
                if not expires or now >= expires:
                    return Outcome("denied")
                loaded = chat.read_owned_snapshot_evidence(
                    r.db, req.snapshot_id, owner_id=r.owner, app_settings=r.settings
                )
                if not loaded:
                    return Outcome("denied")
                preview = Preview(token_urlsafe(), _preview(reads))
                self._pending = Pending(
                    preview, _binding(req), r.owner, r.family, loaded[1], now, reads
                )
                return preview
            except (HTTPException, DecryptionError):
                return Outcome("denied")
            finally:
                r.db.rollback()

    def user_reply(self, req: ChatRequest, shown: Preview, *, accept: bool) -> Outcome:
        with self._lock:
            p, self._pending = self._pending, None
            r = self.runner
            if (
                not p
                or accept is not True
                or type(shown) is not Preview
                or shown != p.preview
                or _binding(req) != p.request
                or (r.owner, r.family) != (p.owner, p.family)
                or not timedelta() <= r.clock.now() - p.issued < timedelta(minutes=2)
                or _preview(p.items) != shown.text
            ):
                return Outcome("denied")
            if r.db.in_transaction():
                raise RuntimeError("Use a fresh dedicated read session")
            decision = cc.Decision("verified", tuple(map(cc._compile, p.items)))
            return self._execute(req, decision, p.stamp)

    def _execute(
        self, req: ChatRequest, decision: cc.Decision, stamp: SnapshotEvidenceStamp | None
    ) -> Outcome:
        try:
            return self.runner._execute(req, decision, None, confirmed_stamp=stamp)
        except (HTTPException, DecryptionError):
            return Outcome("denied")
        finally:
            self.runner.db.rollback()

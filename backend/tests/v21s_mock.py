"""Single-use offline rehearsal. No HTTP, credentials, persistence or live authorization."""

import re
from typing import Any

from app.ai.hosted_transport import _text
from app.ai.validator import decode_response
from tests.v21h_packets import MODEL
from tests.v21s import Plan, Route, hybrid, norm
from tests.v21s_lab import prior, sample, wires
from tests.v21s_review import RESERVATION, manifest

# Separate prospective veto after the signed freeze. It cannot enable any action.
OUTSIDE = re.compile(
    r"\d|\b(?:will|would|next|last|later|previous|ago|future|yesterday|tomorrow|"
    r"months?|years?|weeks?|sibling|parents?|mother|father|brother|sister|child|"
    r"spouse|wife|husband|someone|neighbou?r|friend|their|his|her|another|aruko|"
    r"didi|dai|bhai|bahini|sathi|bholi|hijo|arko|pachi)\b|"
    r"वर्ष|महिना|हप्ता|अर्को|अघि|पछि|अन्य|अरू|भाइ|बहिनी|दिदी|दाइ|पत्नी|साथी"
)


def scope_veto(question: str, route: Route) -> Route:
    if route.query and OUTSIDE.search(norm(question)):
        return Route("keep")
    return route


class Rehearsal:
    """Consume a reservation before evaluating a simulated first response."""

    def __init__(self, records: list[dict[str, Any]]) -> None:
        self._slots = iter(manifest(records))
        self._records = records
        self._pending: str | None = None
        self.reserved = 0
        self.used = 0
        self.stopped = False

    def reserve(self) -> tuple[str, bytes]:
        if self.stopped or self._pending:
            raise ValueError("no new reservation")
        self.stopped = True
        slot = next(self._slots)
        if slot not in manifest(self._records):
            raise ValueError
        self.reserved += RESERVATION
        if self.reserved > 144576:
            raise ValueError
        body = wires()[slot]
        self._pending = slot
        self.stopped = False
        return slot, body

    def simulated(self, slot: str, envelope: bytes) -> Route:
        if self.stopped or not self._pending or slot != self._pending:
            self.stopped = True
            raise ValueError
        self.stopped = True
        self._pending = None
        _, obj = decode_response(envelope)
        if (
            not isinstance(obj, dict)
            or obj.get("model") != MODEL
            or {"billing", "cost", "error"} & obj.keys()
        ):
            raise ValueError
        raw, usage = _text(obj, True)
        message = obj["choices"][0]["message"]
        if (
            message.get("role") != "assistant"
            or message.get("reasoning")
            or message.get("function_call")
        ):
            raise ValueError
        i, o, total = usage.input_tokens, usage.output_tokens, usage.total_tokens
        if not i or not o or i > 5000 or o > 1024 or not total or total != i + o:
            raise ValueError
        self.used += total
        _, parsed = decode_response(raw)
        if Plan.model_validate_json(raw).model_dump(mode="json") != parsed:
            raise ValueError
        n = int(slot) - 1
        r = sample()[n]
        prev = self._records[n - 1]["base"] if n else {}
        focus = prior(r, prev)
        if focus != (r["focus"] or None):
            raise ValueError
        try:
            route = hybrid(r["question"], self._records[n]["base"]["data"], raw, focus)
        except ValueError:
            route = Route("keep")
        self.stopped = False
        return scope_veto(r["question"], route)

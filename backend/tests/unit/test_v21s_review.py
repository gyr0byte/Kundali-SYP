from typing import Any

import pytest

from tests.v21s_lab import sample, wires
from tests.v21s_review import RESERVATION, manifest, visible


@pytest.mark.parametrize(
    "modifier",
    ["next month", "for 1998", "for a sibling", "for my sister", "in २०३०", "अर्को वर्ष", "aruko"],
)
def test_prospective_veto(modifier: str) -> None:
    from tests.v21s import Route
    from tests.v21s_mock import scope_veto

    route = Route("shadow", "Which house is my Venus in?")
    assert scope_veto("my Venus house " + modifier, route).mode == "keep"
    assert scope_veto("my Venus house", route) == route


def test_manifest() -> None:
    batch: list[dict[str, Any]] = [
        dict(
            base=dict(id=r["id"], data=dict(parts=[dict(reason="unsupported_request")])),
            focus=r["focus"] or None,
        )
        for r in sample()
    ]
    ids = manifest(batch)
    assert 0 < len(ids) <= 24 and len(set(ids)) == len(ids)
    assert RESERVATION * 24 == 144576
    assert max(map(len, wires().values())) < 5000
    with pytest.raises(ValueError):
        manifest(batch[:-1])
    with pytest.raises(ValueError):
        manifest(list(reversed(batch)))
    for x in batch:
        x["base"]["data"] = {"fallback_code": "restricted_request"}
    assert manifest(batch) == []


def test_blind_excludes_machine_fields() -> None:
    assert visible({"prompt": "Question?", "nonce": "abc", "mode": "shadow"}) == "Question?"


def test_reservations() -> None:
    from tests.v21_packets import encode
    from tests.v21h_packets import MODEL
    from tests.v21s import ideal
    from tests.v21s_mock import Rehearsal

    records: list[dict[str, Any]] = [
        dict(
            base=dict(id=r["id"], data=dict(parts=[dict(reason="unsupported_request")])), focus=None
        )
        for r in sample()
    ]

    def reply(count: int) -> bytes:
        return encode(
            dict(
                model=MODEL,
                choices=[
                    dict(
                        finish_reason="stop",
                        message=dict(role="assistant", content=ideal("fact:Jupiter:sign").decode()),
                    )
                ],
                usage=dict(prompt_tokens=count, completion_tokens=1024, total_tokens=count + 1024),
            )
        )

    lab = Rehearsal(records)
    slot, body = lab.reserve()
    assert body == wires()[slot]
    assert lab.simulated(slot, reply(5000)).mode == "shadow"
    assert lab.used == lab.reserved == 6024
    with pytest.raises(ValueError):
        lab.simulated(slot, reply(5000))
    with pytest.raises(ValueError):
        lab.reserve()
    lab = Rehearsal(records)
    slot, _ = lab.reserve()
    with pytest.raises(ValueError):
        lab.simulated(slot, reply(5001))
    assert lab.stopped
    with pytest.raises(ValueError):
        lab.reserve()

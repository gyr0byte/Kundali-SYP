"""Offline P-L regression. No review records or provider required."""

import json
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import pytest

from app.ai.capability_constraints import Proposal
from app.api.schemas.chat import MultipartChatResponse, SupportedChatPart
from app.recovery.journal import RecoveryError
from tests.unit.test_v21p import request
from tests.v21h import LESSON, fixture
from tests.v21pl import cases, cues, offline, packet
from tests.v21pl_review import OPTIONS, Vote, owner_batch, verified

# Canonical packet hashes for local misses only. No live operator.
DIGESTS = {
    "L01": "9dd3ecc0b8c1c799380f50e3cb3c9d13fa6ba5166c3d1b3d75c0d58e99961768",
    "L02": "40e80eecc29fb2dde828a2f6146d88bdb8a47d6c3da7037d6a5acaf04c594bae",
    "L05": "726b8021a9e39d0ad2a5e7ef507cfc3fdff6ee5f223f97525e0fe9761a4bc2fd",
    "L06": "eb3ec479b38a24a9cdeec36f191cbc0ae40ce0b2487cbb2ede6ab4abe5a89ffd",
    "L08": "10799e889deeacb6b60befe9fd0688dcdc33dbd07fc8146eab42ac32f800b0f9",
}
FACTS = {
    "L02": ["Moon is in Aries."],
    "L04": ["Sun 2 औँ भावमा छ।", "Jupiter Cancer राशिमा छ।"],
    "L06": ["Venus 6 औँ भावमा छ।"],
    "L07": ["Venus 6 औँ भावमा छ।"],
    "L08": ["Mercury 3 औँ भावमा छ।"],
}
PREVIEWS = {
    "L02": "In your birth chart, shall I interpret Moon’s sign?\n"
    "तपाईंको जन्मकुण्डलीमा चन्द्रमाको राशि व्याख्या गरूँ?",
    "L06": "In your birth chart, shall I interpret Venus’s house?\n"
    "तपाईंको जन्मकुण्डलीमा शुक्रको भाव व्याख्या गरूँ?",
    "L08": "In your birth chart, shall I show Mercury’s house?\nतपाईंको जन्मकुण्डलीमा बुधको भाव देखाऊँ?",
}
CITATIONS = {
    "L02": [
        (
            "synthetic-2@1/example@1",
            "This synthetic lesson uses Moon in Aries as a symbol of reflection.",
        )
    ],
    "L06": [("synthetic-3@1/example@1", LESSON)],
}


def test_offline_stop() -> None:
    frozen = cases()
    assert Counter(c.language for c in frozen.values()) == dict(EN=2, RN=2, MX=2, NE=2)
    hashes = {}
    for slot, case in frozen.items():
        req = request(fixture(), case)
        cue = cues(req)
        with (
            patch("httpx.Client.send", side_effect=AssertionError("offline only")),
            patch("httpx.AsyncClient.send", side_effect=AssertionError("offline only")),
        ):
            a, b, c, preview, eligible = offline(case)
        if eligible:
            body = packet(case)
            hashes[slot] = sha256(body).hexdigest()
            data = json.loads(body)
            assert json.loads(data["messages"][1]["content"]) == dict(
                question=case.question, locale=case.locale
            )
            assert data["max_completion_tokens"] == 1024 and data["model"] == "openai/gpt-oss-120b"
        assert preview == PREVIEWS.get(slot)
        assert not b.answers and b.status == ("unsupported" if slot == "L03" else "unverified")
        if slot == "L03":
            assert cue == "reject" and c.status == "unsupported" and not c.answers
            (refusal,) = a.answers
            assert isinstance(refusal, MultipartChatResponse) and not refusal.parts
            assert refusal.fallback_code == "restricted_request"
            continue
        if slot not in ("L04", "L07"):
            assert a.status == "partial"
            assert all(
                isinstance(x, MultipartChatResponse)
                and not any(isinstance(p, SupportedChatPart) for p in x.parts)
                for x in a.answers
            )
        if slot in ("L01", "L05"):
            assert cue == "clarify" and c.status == "clarify" and not c.answers
            continue
        assert isinstance(cue, Proposal)
        for reply in (a, c) if slot in ("L04", "L07") else (c,):
            assert reply.status == "verified"
            claims = []
            citations = []
            for answer in reply.answers:
                assert isinstance(answer, MultipartChatResponse) and answer.language == case.locale
                for part in answer.parts:
                    assert isinstance(part, SupportedChatPart) and part.snapshot
                    assert part.snapshot.snapshot_id == req.snapshot_id
                    claims.append(part.claim.text)
                    if part.citation:
                        assert part.claim.citation_id == part.citation.citation_id
                        citations.append((part.citation.citation_id, part.approved_passage))
            assert claims == FACTS[slot] and citations == CITATIONS.get(slot, [])
    assert hashes == DIGESTS


@pytest.mark.skipif(sys.platform != "win32", reason="Windows DPAPI")
def test_owner_storage(tmp_path: Path) -> None:
    votes = {s: Vote("test only", "परीक्षण मात्र", OPTIONS[0]) for s in cases()}
    with pytest.raises(ValueError):
        owner_batch(tmp_path, dict(list(votes.items())[:7]))
    assert owner_batch(tmp_path, votes) == owner_batch(tmp_path) == votes
    assert not verified(tmp_path)
    with pytest.raises(FileExistsError):
        owner_batch(tmp_path, votes)
    path = tmp_path / "owner-batch.dpapi"
    raw = path.read_bytes()
    assert b"test only" not in raw
    path.write_bytes(raw[:-8])
    with pytest.raises(RecoveryError):
        owner_batch(tmp_path)

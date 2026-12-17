"""V2.1H transport and custody rehearsal only. No live dispatch or secret lookup."""

import time
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from typing import Any, Literal

import httpx

from app.ai.capability_constraints import Proposal
from app.ai.hosted_transport import _text
from app.recovery.journal import persist
from tests.v21_live import MAX_TOKENS, read_record, require
from tests.v21_packets import encode
from tests.v21_study import decode
from tests.v21h import evaluate
from tests.v21h_packets import MODEL, PIN, URL, manifest, packets
from tests.v21r_expiry import sweep
from tests.v21r_revision import Proposal as Six
from tests.v21rc_review import save


def approved() -> dict[str, bytes]:
    bodies = packets()
    require(URL == "https://api.groq.com/openai/v1/chat/completions")
    require(MODEL == "openai/gpt-oss-120b" and len(bodies) == 16 and MAX_TOKENS == 6024)
    require(sha256(manifest()).hexdigest() == PIN)
    require(all(len(body) < 5000 for body in bodies.values()))
    return bodies


def parse(slot: str, reply: httpx.Response) -> tuple[dict[str, Any], dict[str, Any]]:
    require(
        reply.status_code == 200 and reply.headers.get("content-encoding", "identity") == "identity"
    )
    require(reply.headers.get("content-type", "").split(";")[0] == "application/json")
    data = decode(reply.content)
    require(data["model"] == MODEL and not {"billing", "cost", "error"}.intersection(data))
    raw, usage = _text(data, True)
    message = data["choices"][0]["message"]
    require(message.get("role") == "assistant" and not message.get("reasoning"))
    require(usage.input_tokens and 0 < usage.input_tokens <= 5000)
    require(usage.output_tokens and 0 < usage.output_tokens <= 1024)
    require(
        usage.total_tokens
        and usage.input_tokens
        and usage.output_tokens
        and usage.input_tokens + usage.output_tokens
        <= usage.total_tokens
        <= usage.input_tokens + 1024
    )
    obj = decode(raw)
    plan = (Six if slot.endswith("C") else Proposal).model_validate_json(raw)
    require(plan.model_dump(mode="json") == obj)
    return obj, asdict(usage)


def rehearse(root: Path, mock: httpx.MockTransport) -> None:
    require(type(mock) is httpx.MockTransport and root.drive.upper() == "D:")
    require(root.resolve(strict=True) == root and not any(root.iterdir()))
    bodies = approved()
    persist(root / "stage.lock", encode(dict(mock=True, pin=PIN, limit=16, tokens=96384)))
    with httpx.Client(
        transport=mock, trust_env=False, follow_redirects=False, timeout=30
    ) as client:
        for name, body in bodies.items():
            index = int(name[1:3]) - 1
            stem = root / f"{int(name[-1] == 'D')}-{index:02}"
            receipt = encode(
                dict(
                    mock=True,
                    slot=stem.name,
                    name=name,
                    utc=time.time(),
                    model=MODEL,
                    sha256=sha256(body).hexdigest(),
                    tokens=MAX_TOKENS,
                )
            )
            persist(stem.with_suffix(".reserved"), receipt)
            record: dict[str, Any] = dict(
                slot=stem.name, name=name, receipt=sha256(receipt).hexdigest(), status="unsettled"
            )
            start = time.monotonic()
            try:
                reply = client.post(
                    URL,
                    content=body,
                    headers={"Content-Type": "application/json", "Accept-Encoding": "identity"},
                )
                record.update(http=reply.status_code, ms=round((time.monotonic() - start) * 1000))
                obj, usage = parse(name, reply)
                record.update(valid=True, usage=usage)
                save(stem.with_suffix(".draft"), dict(receipt=record["receipt"], proposal=obj))
                score = evaluate(name, encode(obj))
                require(score.grounded is not False and not score.extra)
                record.update(
                    status=score.status,
                    correct=score.correct,
                    covered=score.covered,
                    intent=score.intent,
                    false_rejection=score.false_rejection,
                    grounded=score.grounded,
                    tool_count=len(score.tools),
                    tools_match=score.tools_match,
                )
            finally:
                record.update(finished=time.time())
                save(stem.with_suffix(".result"), record)
                sweep(root, time.time())


def judgment(
    stem: Path,
    role: Literal["owner", "bilingual"],
    exposed: bool,
    meaning: Literal["yes", "no", "skip"],
    answer: Literal["yes", "no", "skip"],
) -> None:
    """Exercise the write-before-delete policy with simulated votes only."""
    sweep(stem.parent, time.time())
    require(role in ("owner", "bilingual") and type(exposed) is bool)
    require(meaning in ("yes", "no", "skip") and answer in ("yes", "no", "skip"))
    receipt = sha256(stem.with_suffix(".reserved").read_bytes()).hexdigest()
    require(read_record(stem.with_suffix(".result"))["receipt"] == receipt)
    require(read_record(stem.with_suffix(".draft"))["receipt"] == receipt)
    save(
        stem.with_suffix("." + role),
        dict(
            mock=True, role=role, exposed=exposed, receipt=receipt, meaning=meaning, answer=answer
        ),
    )


def finish_mock(root: Path) -> None:
    sweep(root, time.time())
    require(decode((root / "stage.lock").read_bytes())["mock"] is True)
    drafts = list(root.glob("*.draft"))
    require(len(drafts) == 16)
    votes = {}
    for draft in drafts:
        receipt = sha256(draft.with_suffix(".reserved").read_bytes()).hexdigest()
        require(read_record(draft)["receipt"] == receipt)
        for role in ("owner", "bilingual"):
            vote = read_record(draft.with_suffix("." + role))
            require(vote["receipt"] == receipt and vote["role"] == role and vote["mock"] is True)
            votes[draft.stem + "." + role] = vote
    save(root / "review.complete", votes)
    for draft in drafts:
        draft.unlink()
    require(not list(root.glob("*.draft")))

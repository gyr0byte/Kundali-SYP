"""Offline rehearsal only. No live client or secret lookup."""

import asyncio
import json
from dataclasses import dataclass, field
from hashlib import sha256
from time import monotonic
from typing import Any

import httpx
from pydantic import ValidationError

from app.ai.capabilities import Intent, Proposal
from app.ai.hosted_transport import _failure, _text
from app.ai.llm_adapter import HostedUsage, ProviderError
from app.ai.validator import _invalid_constant, _unique_object
from tests.v21_packets import MODELS, URLS, Draft, encode, payloads

PINS = (
    "2425a39f84d929bf2a7d46278ff389992fdc21aeb24cd2a6d78eddd39816d016",
    "3b9c420d85ec56140b4c06e97d17122f60e29cde9cf876ba19372cc2262d44d8",
)


def approved(model: str) -> dict[str, bytes]:
    rows = payloads(model, reserved=True)
    hashes = {k: sha256(v).hexdigest() for k, v in rows.items()}
    if len(rows) != 68 or sha256(encode(hashes)).hexdigest() != PINS[MODELS.index(model)]:
        raise ValueError("manifest")
    return rows


def decode(raw: bytes) -> Any:
    if len(raw) > 32768:
        raise ValueError("length")
    return json.loads(
        raw.decode(), object_pairs_hook=_unique_object, parse_constant=_invalid_constant
    )


@dataclass(frozen=True)
class Result:
    status: str
    usage: HostedUsage = HostedUsage()
    value: Proposal | Draft | None = field(default=None, repr=False)
    errors: tuple[str, ...] = ()


def parse(raw: bytes, explain: bool, usage: HostedUsage) -> Result:
    try:
        decode(raw)
    except (ValueError, RecursionError):
        return Result("decode", usage)
    try:
        if explain:
            return Result("valid", usage, Draft.model_validate_json(raw, strict=True))
        plan = Proposal.model_validate_json(raw, strict=True)
        if any(
            g.model_fields_set != set(Intent.model_fields)
            or len(set(g.entities)) != len(g.entities)
            for g in plan.goals
        ):
            return Result("fields", usage)
        return Result("valid", usage, plan)
    except ValidationError as exc:
        safe = set(Intent.model_fields) | {"goals", "claims", "cite", "text"}
        return Result(
            "schema",
            usage,
            errors=tuple(
                ".".join(str(x) if x in safe or isinstance(x, int) else "extra" for x in e["loc"])
                for e in exc.errors(include_input=False)[:12]
            ),
        )


def list_nanodollars(model: str, usage: HostedUsage) -> int:
    a, b = ((250, 1500), (330, 710))[MODELS.index(model)]
    i, o, t = usage.input_tokens, usage.output_tokens, usage.total_tokens
    if i is None or o is None or t is None or not (0 <= o <= t - i <= 1024 and 0 < i <= 5000):
        raise ValueError("usage")
    return a * i + b * (t - i)


@dataclass
class Rehearsal:
    attempts: set[tuple[str, str]] = field(default_factory=set, init=False)
    elapsed: list[float] = field(default_factory=list, init=False)
    stopped: bool = field(default=False, init=False)

    async def run(self, model: str, key: str, mock: httpx.MockTransport) -> Result:
        if self.stopped or type(mock) is not httpx.MockTransport:
            raise ValueError("disabled")
        vendor = MODELS.index(model)
        packet = approved(model)[key]
        slot = (model, key)
        if slot in self.attempts or len(self.attempts) >= 136:
            raise ValueError("budget")
        self.attempts.add(slot)
        start = monotonic()
        self.stopped = True
        usage = HostedUsage()
        try:
            async with (
                asyncio.timeout(30),
                httpx.AsyncClient(
                    transport=mock, trust_env=False, timeout=30, follow_redirects=False
                ) as client,
            ):
                response = await client.post(
                    URLS[vendor], content=packet, headers={"Content-Type": "application/json"}
                )
                if response.status_code != 200:
                    raise _failure(
                        response.status_code,
                        response.headers,
                        {} if response.status_code != 400 else decode(response.content),
                    )
                data = decode(response.content)
                if (
                    not isinstance(data, dict)
                    or data.get("model" if vendor else "modelVersion") != model
                ):
                    return Result("model")
                raw, usage = _text(data, bool(vendor))
                list_nanodollars(model, usage)
                result = parse(raw, key.startswith("E"), usage)
                self.stopped = False
                return result
        except ProviderError as exc:
            return Result(getattr(exc, "detail", None) or exc.reason.value, usage)
        except (TimeoutError, httpx.TimeoutException):
            return Result("timeout")
        except httpx.HTTPError:
            return Result("transport")
        except (ValueError, RecursionError):
            return Result("integrity", usage)
        finally:
            self.elapsed.append(monotonic() - start)

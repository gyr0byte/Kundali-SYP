"""Request-scoped categorical observations. No input or evidence is retained here."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass


@dataclass
class Observation:
    checks: int = 0
    rejections: int = 0
    safety: bool = False
    replayed: bool = False


current: ContextVar[Observation | None] = ContextVar("assistant_observation", default=None)


@contextmanager
def observe() -> Iterator[Observation]:
    observation = Observation()
    token = current.set(observation)
    try:
        yield observation
    finally:
        current.reset(token)


def record_validation(*, rejected: bool) -> None:
    if (observation := current.get()) is not None:
        observation.checks += 1
        observation.rejections += rejected

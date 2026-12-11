"""Explicit free-tier authorization and durable dispatch budget for the local demo."""

import os
from dataclasses import dataclass
from pathlib import Path
from time import monotonic

from pydantic import SecretStr

from app.ai.hosted_assistant import FIXTURE_SHA256, HostedAssistant
from app.ai.hosted_study import STUDY_SHA256, StudyAssistant, StudyLedger
from app.ai.hosted_transport import GEMINI_MODELS, GROQ_MODELS, RestAdapter
from app.ai.provider_gateway import HostedGateway, HostedRegistration, Operation

MAX_APPROVED_CALLS = 16
MODEL_IDS = {"groq": GROQ_MODELS, "gemini": GEMINI_MODELS}
_OPERATIONS = {op.value: op for op in (Operation.EXTRACT_INTENT, Operation.EXPLAIN_GENERAL)}
_LEDGER = Path("D:/DevSecrets/Kundali") / f"hosted-assistant-budget-{FIXTURE_SHA256[:16]}"
HOSTED_ENV_NAMES = (
    "HOSTED_ASSISTANT_STUDY_AUTHORIZED",
    "HOSTED_ASSISTANT_STUDY_SHA256",
    "HOSTED_ASSISTANT_FIXTURE_SHA256",
    "HOSTED_ASSISTANT_FREE_TIER_CALLS",
    "HOSTED_ASSISTANT_MODEL_ORDER",
    "HOSTED_ASSISTANT_GROQ_ZDR_CONFIRMED",
    "HOSTED_ASSISTANT_GEMINI_UNPAID_TERMS_ACCEPTED",
    "GROQ_API_KEY",
    "GEMINI_API_KEY",
)


@dataclass(frozen=True, slots=True)
class DispatchLedger:
    directory: Path
    limit: int

    def remaining(self) -> int:
        try:
            return sum(not self.slot(index).exists() for index in range(self.limit))
        except OSError:
            return 0

    def slot(self, index: int) -> Path:
        return self.directory / f"call-{index + 1:02}"

    def reserve(self) -> bool:
        try:
            self.directory.mkdir(exist_ok=True)
            for index in range(self.limit):
                try:
                    with self.slot(index).open("xb"):
                        return True
                except FileExistsError:
                    continue
        except OSError:
            return False
        return False


def _order(value: str) -> dict[tuple[str, str], frozenset[Operation]]:
    if not value or len(value) > 600:
        return {}
    allowed: dict[tuple[str, str], frozenset[Operation]] = {}
    for row in value.split(","):
        fields = row.split(":")
        if len(fields) != 3:
            return {}
        provider, model, permissions = fields
        identity = (provider, model)
        names = permissions.split("+")
        if (
            model not in MODEL_IDS.get(provider, ())
            or identity in allowed
            or len(names) != len(set(names))
            or not all(name in _OPERATIONS for name in names)
        ):
            return {}
        allowed[identity] = frozenset(_OPERATIONS[name] for name in names)
    return allowed


def _key(provider: str) -> SecretStr | None:
    value = os.environ.get(f"{provider.upper()}_API_KEY", "")
    if 0 < len(value) <= 512 and all(33 <= ord(char) <= 126 for char in value):
        return SecretStr(value)
    return None


@dataclass(frozen=True, slots=True)
class HostedDemo:
    assistant: HostedAssistant | StudyAssistant
    state: dict[tuple[str, str], str]
    ledger: DispatchLedger | StudyLedger

    def status(self) -> dict[str, object]:
        gateway = self.assistant.gateway
        remaining = self.ledger.remaining()
        models = []
        for (provider, model), status in self.state.items():
            if status == "ready":
                cooldown = max(
                    gateway.provider_cooldowns.get(provider, 0),
                    gateway.model_cooldowns.get((provider, model), 0),
                )
                if provider in gateway.disabled_providers:
                    status = "configuration_error"
                elif cooldown == float("inf"):
                    status = "retired"
                elif cooldown > monotonic():
                    status = "cooldown"
                elif remaining == 0:
                    status = "budget_exhausted"
            models.append({"provider": provider, "model": model, "status": status})
        return {
            "scope": "local_synthetic_study"
            if isinstance(self.assistant, StudyAssistant)
            else "local_synthetic",
            "models": models,
            "process_dispatches": gateway.attempts,
            "approved_budget_remaining": remaining,
            "outcomes": dict(gateway.outcomes),
        }


def configured_demo() -> HostedDemo:
    amount = os.environ.get("HOSTED_ASSISTANT_FREE_TIER_CALLS", "")
    limit = 0
    if (
        os.environ.get("HOSTED_ASSISTANT_FIXTURE_SHA256") == FIXTURE_SHA256
        and len(amount) <= 2
        and amount.isascii()
        and amount.isdecimal()
        and 1 <= int(amount) <= MAX_APPROVED_CALLS
    ):
        limit = int(amount)
    flags = {
        "groq": os.environ.get("HOSTED_ASSISTANT_GROQ_ZDR_CONFIRMED") == "true",
        "gemini": os.environ.get("HOSTED_ASSISTANT_GEMINI_UNPAID_TERMS_ACCEPTED") == "true",
    }
    if (study_digest := os.environ.get("HOSTED_ASSISTANT_STUDY_SHA256")) is not None:
        order = _order(os.environ.get("HOSTED_ASSISTANT_MODEL_ORDER", ""))
        if (
            os.environ.get("HOSTED_ASSISTANT_STUDY_AUTHORIZED") != "true"
            or study_digest != STUDY_SHA256
            or amount != "16"
            or len(order) != 1
        ):
            raise ValueError("Study requires its approved checksum, one model and sixteen probes")
        (provider, model), operations = next(iter(order.items()))
        key = _key(provider) if flags[provider] else None
        from app.ai.serving_assistance import PROVISIONAL_ORDER

        if (
            (provider, model) not in PROVISIONAL_ORDER
            or operations != frozenset(_OPERATIONS.values())
            or key is None
        ):
            raise ValueError(
                "Study requires the selected model's terms, key and both approved operations"
            )
        study = StudyAssistant(HostedRegistration(RestAdapter(provider, model, key), operations))
        return HostedDemo(study, {(provider, model): "ready"}, study.ledger)
    ledger = DispatchLedger(_LEDGER, limit)
    order = _order(os.environ.get("HOSTED_ASSISTANT_MODEL_ORDER", ""))
    states = {
        (provider, model): "unselected"
        for provider, models in MODEL_IDS.items()
        for model in models
    }
    registrations = []
    for (provider, model), operations in order.items():
        if not limit or not flags[provider]:
            states[provider, model] = "approval_required"
        elif (key := _key(provider)) is None:
            states[provider, model] = "missing_key"
        else:
            states[provider, model] = "ready"
            registrations.append(HostedRegistration(RestAdapter(provider, model, key), operations))
    gateway = HostedGateway(tuple(registrations), ledger.limit, reserve_call=ledger.reserve)
    return HostedDemo(HostedAssistant(gateway), states, ledger)

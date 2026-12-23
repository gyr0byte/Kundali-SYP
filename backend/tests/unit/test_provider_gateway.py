"""In-process transport qualification. Every provider here is synthetic."""

import asyncio
import json
from dataclasses import asdict, replace

import httpx
import pytest

from app.ai.generation import GenerationCode, generate_reading
from app.ai.llm_adapter import (
    MALFORMED_SELECTION_CORRECTION,
    ClaimChoice,
    GenerationRequest,
    ProviderError,
    ProviderFailure,
)
from app.ai.provider_gateway import (
    OFFLINE_GENERAL_SELECTION,
    DispatchKind,
    ExecutionScope,
    InputClass,
    ProviderGateway,
    ProviderRegistration,
    SyntheticPermit,
)
from app.ai.rendering import FallbackCode, passage_approval
from app.ai.response_planning import PlannedClaim, UnavailablePart, plan_response
from app.ai.validator import MAX_RESPONSE_BYTES, GroundingCode
from app.knowledge.chunking import PlanetGeneral, PlanetInHouse
from tests.unit.test_controlled_selection import _compound_evidence, _make_reviewed
from tests.unit.test_generation import _general
from tests.unit.test_grounding import _snapshot

_CAP = OFFLINE_GENERAL_SELECTION
_PRIVATE = "PRIVATE-UNAPPROVED-SENTINEL"


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    async def forbidden(*_args, **_kwargs):
        pytest.fail("Gateway verification attempted a network transport")

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", forbidden)


def _entry(name, handler=None):
    return ProviderRegistration(
        f"synthetic-{name}",
        f"fixture-{name}",
        _CAP,
        httpx.MockTransport(handler) if handler is not None else None,
    )


def _permit(entry):
    return SyntheticPermit(entry.provider_id, entry.model_id, entry.capability)


def _gateway(*entries, permits=None):
    gateway = ProviderGateway(entries, tuple(map(_permit, entries)) if permits is None else permits)
    gateway.enable_offline()
    return gateway


def _replies(calls, *items):
    replies = iter(items)

    async def handle(request):
        assert request.method == "POST" and str(request.url) == "https://selection.invalid/v1"
        assert "authorization" not in request.headers and "cookie" not in request.headers
        data = json.loads(request.content)
        assert _PRIVATE not in request.content.decode()
        calls.append(data)
        item = next(replies)
        if isinstance(item, Exception):
            raise item
        return item

    return handle


def _json(choices=(1,)):
    return httpx.Response(200, json={"choices": choices})


def _request(selection):
    return GenerationRequest(
        "ne",
        (
            ClaimChoice(
                1, "general_explanation", PlanetGeneral(topic="planet_general", planet="Moon")
            ),
        ),
        deadline=selection.deadline,
    )


async def _reading(selection, *, two_options=False):
    question, evidence, _ = _general("ne")
    first = _make_reviewed(evidence.matches[0], content="The Moon symbolizes reflection.")
    second = first.model_copy(update={"citation_id": "fixture-corpus@1/second@1"})
    matches = (first, second) if two_options else (first,)
    return await generate_reading(
        question,
        replace(evidence, matches=matches),
        approvals=frozenset(map(passage_approval, matches)),
        offline_selection=selection,
    )


def test_activation_and_authorization_are_separate_from_registration():
    calls = []
    entry = _entry("one", _replies(calls))
    dormant = ProviderGateway((entry,), (_permit(entry),))
    with pytest.raises(ProviderError, match="disabled"):
        dormant.start(_CAP)
    gateway = _gateway(entry, permits=())
    with pytest.raises(ProviderError, match="not_authorized"):
        gateway.start(_CAP)
    for capability in (
        replace(_CAP, scope=ExecutionScope.PRODUCTION_HOSTED),
        replace(_CAP, scope=ExecutionScope.PINNED_HOSTED_PILOT),
        replace(_CAP, scope=ExecutionScope.LOCAL),
        replace(_CAP, input_class=InputClass.PRIVATE_CHART),
        replace(_CAP, operation="embedding"),
        replace(_CAP, contract="general-selection-v1"),
    ):
        with pytest.raises(ProviderError, match="not_authorized"):
            _gateway(entry).start(capability)
    assert not calls


@pytest.mark.parametrize(
    "conflict",
    ["duplicate", "bad_id", "wrong_model", "unregistered", "wrong_input", "real_transport"],
)
def test_invalid_registration_or_permit_is_rejected(conflict):
    calls = []
    first = _entry("one", _replies(calls))
    registrations, permits = (first,), (_permit(first),)
    if conflict == "duplicate":
        registrations += (replace(first, model_id="different-model"),)
    elif conflict == "bad_id":
        registrations = (replace(first, provider_id="Synthetic-one"),)
    elif conflict == "wrong_model":
        permits = (replace(permits[0], model_id="different-model"),)
    elif conflict == "unregistered":
        permits = (replace(permits[0], provider_id="synthetic-unregistered"),)
    elif conflict == "wrong_input":
        permits = (
            replace(permits[0], capability=replace(_CAP, input_class=InputClass.PRIVATE_CHART)),
        )
    else:
        registrations = (replace(first, transport=object()),)
    with pytest.raises(ValueError, match="(?i)synthetic"):
        ProviderGateway(registrations, permits)
    assert not calls


@pytest.mark.parametrize(
    "payload",
    [
        "dict",
        "private-target",
        "forged-target",
        "extra-field",
        "qualified-planet",
        "wrong-number",
        "wrong-locale",
        "wrong-deadline",
        "forged-correction",
        "mixed-targets",
    ],
)
def test_payload_rejected_before_transport_and_diagnostic_keeps_no_input(payload):
    async def exercise():
        calls = []
        selection = _gateway(_entry("one", _replies(calls))).start(_CAP)
        request = _request(selection)
        [choice] = request.choices
        if payload == "dict":
            request = asdict(request) | {"account_id": _PRIVATE}
        elif payload == "private-target":
            request = replace(
                request,
                choices=(
                    replace(
                        choice,
                        target=PlanetInHouse(topic="planet_in_house", planet="Moon", house=5),
                    ),
                ),
            )
        elif payload == "forged-target":
            target = PlanetGeneral.model_construct(topic="planet_general", planet=_PRIVATE)
            request = replace(request, choices=(replace(choice, target=target),))
        elif payload == "qualified-planet":
            target = PlanetGeneral(topic="planet_general", planet="Moon", association="colour")
            request = replace(request, choices=(replace(choice, target=target),))
        elif payload == "extra-field":
            target = choice.target.model_copy(update={"editorial_note": _PRIVATE})
            request = replace(request, choices=(replace(choice, target=target),))
        elif payload == "wrong-number":
            request = replace(request, choices=(replace(choice, number=True),))
        elif payload == "wrong-locale":
            request = replace(request, language=_PRIVATE)
        elif payload == "wrong-deadline":
            request = replace(request, deadline=selection.deadline + 1)
        elif payload == "mixed-targets":
            request = replace(
                request,
                choices=(
                    choice,
                    replace(
                        choice,
                        number=2,
                        target=PlanetGeneral(topic="planet_general", planet="Venus"),
                    ),
                ),
            )
        else:
            request = replace(request, correction=replace(MALFORMED_SELECTION_CORRECTION))
        with pytest.raises(ProviderError, match="not_authorized") as error:
            await selection.generate(request)
        state = selection.diagnostics()
        assert state.invocations == 1 and state.transport_attempts == state.reservations == 0
        assert _PRIVATE not in str(error.value) and _PRIVATE not in repr(state)
        assert not calls

    asyncio.run(exercise())


@pytest.mark.parametrize(
    ("response", "failure", "received"),
    [
        (httpx.ConnectError(_PRIVATE), ProviderFailure.TRANSPORT, False),
        (httpx.Response(503, text=_PRIVATE), ProviderFailure.UNAVAILABLE, True),
        (httpx.Response(429, text=_PRIVATE), ProviderFailure.RATE_LIMIT, True),
    ],
)
def test_authorized_alternate_selects_with_identical_packet_and_budget(response, failure, received):
    async def exercise():
        initial, alternate = [], []
        gateway = _gateway(
            _entry("one", _replies(initial, response)),
            _entry("two", _replies(alternate, _json((2,)))),
        )
        selection = gateway.start(_CAP)
        result = await _reading(selection, two_options=True)
        assert result.claims[0].citation_id == "fixture-corpus@1/second@1"
        assert result.attempts == 1 and not result.used_local_fallback
        assert initial == alternate and len(initial) == 1
        [packet] = initial
        assert set(packet) == {"schema", "language", "choices"}
        assert packet["language"] == "ne"
        assert packet["choices"] == [
            {
                "number": n,
                "kind": "general_explanation",
                "target": {"topic": "planet_general", "planet": "Moon"},
            }
            for n in (1, 2)
        ]
        state = selection.diagnostics()
        assert state.invocations == 1 and state.reservations == state.transport_attempts == 2
        assert state.confirmed_responses == 1 + received
        first, second = state.dispatches
        assert (first.provider_id, first.model_id, first.kind, first.failure) == (
            "synthetic-one",
            "fixture-one",
            DispatchKind.INITIAL,
            failure,
        )
        assert second.provider_id == "synthetic-two" and second.kind == DispatchKind.FAILOVER
        assert second.failure is None and _PRIVATE not in repr(state)

    asyncio.run(exercise())


def test_unavailable_registration_and_unpermitted_alternate_cannot_dispatch():
    async def exercise():
        calls = []
        first, second = _entry("offline"), _entry("unpermitted", _replies(calls))
        selection = _gateway(first, second, permits=(_permit(first),)).start(_CAP)
        result = await _reading(selection)
        assert result.provider_failure == ProviderFailure.UNAVAILABLE
        assert result.used_local_fallback and result.claims and not calls
        assert selection.diagnostics().transport_attempts == 0

    asyncio.run(exercise())


@pytest.mark.parametrize(
    ("response", "provider_failure", "generation_failure", "fallback"),
    [
        (
            httpx.Response(422, text=_PRIVATE),
            ProviderFailure.SAFETY_REFUSAL,
            None,
            FallbackCode.RESTRICTED_REQUEST,
        ),
        (
            httpx.Response(401, text=_PRIVATE),
            ProviderFailure.CONFIGURATION,
            None,
            FallbackCode.PROVIDER_FAILURE,
        ),
        (RuntimeError(_PRIVATE), ProviderFailure.UNEXPECTED, None, FallbackCode.PROVIDER_FAILURE),
        (
            httpx.ReadError(_PRIVATE),
            ProviderFailure.TRANSPORT_UNCERTAIN,
            None,
            FallbackCode.PROVIDER_FAILURE,
        ),
        (
            httpx.Response(302, headers={"location": f"https://{_PRIVATE}.invalid"}),
            ProviderFailure.INTEGRITY,
            None,
            FallbackCode.GROUNDING_FAILED,
        ),
        (
            httpx.Response(200, text=_PRIVATE),
            ProviderFailure.INTEGRITY,
            None,
            FallbackCode.GROUNDING_FAILED,
        ),
        (
            httpx.Response(200, json={"choices": [1], "private": _PRIVATE}),
            None,
            GenerationCode.OUTPUT_POLICY_VIOLATION,
            FallbackCode.GROUNDING_FAILED,
        ),
        (_json((3,)), None, GenerationCode.UNAUTHORIZED_CHOICE, FallbackCode.GROUNDING_FAILED),
        (_json((1, 2)), None, GenerationCode.GROUNDING_REJECTED, FallbackCode.GROUNDING_FAILED),
    ],
)
def test_safety_integrity_and_unknown_failures_are_terminal(
    response, provider_failure, generation_failure, fallback
):
    async def exercise():
        initial, alternate = [], []
        selection = _gateway(
            _entry("one", _replies(initial, response)), _entry("two", _replies(alternate))
        ).start(_CAP)
        result = await _reading(selection, two_options=True)
        assert result.fallback == fallback
        assert result.provider_failure == provider_failure and result.failure == generation_failure
        if generation_failure == GenerationCode.GROUNDING_REJECTED:
            assert result.grounding_code == GroundingCode.DUPLICATE_CLAIM
        assert not result.used_local_fallback and not result.claims
        assert _PRIVATE not in result.message and _PRIVATE not in repr(selection.diagnostics())
        with pytest.raises(ProviderError):
            await selection.generate(_request(selection))
        assert len(initial) == selection.diagnostics().transport_attempts == 1 and not alternate

    asyncio.run(exercise())


def test_stream_limit_is_enforced_before_reading_further_chunks():
    async def exercise():
        closed = asyncio.Event()

        class Oversized(httpx.AsyncByteStream):
            async def __aiter__(self):
                yield b"x" * (MAX_RESPONSE_BYTES + 1)
                pytest.fail("Reading continued after the response size limit")

            async def aclose(self):
                closed.set()

        initial, alternate = [], []
        response = httpx.Response(
            200, headers={"content-type": "application/json"}, stream=Oversized()
        )
        selection = _gateway(
            _entry("one", _replies(initial, response)), _entry("two", _replies(alternate))
        ).start(_CAP)
        result = await _reading(selection)
        assert result.provider_failure == ProviderFailure.INTEGRITY
        assert closed.is_set() and len(initial) == 1 and not alternate

    asyncio.run(exercise())


@pytest.mark.parametrize("failure_order", ["failover-then-invalid", "correction-then-unavailable"])
def test_correction_and_failover_spend_the_same_two_reservations(failure_order):
    async def exercise():
        initial, alternate = [], []
        unavailable = httpx.Response(503, text=_PRIVATE)
        malformed = _json((1, 1))
        first, second = (
            ((unavailable,), (malformed,))
            if failure_order == "failover-then-invalid"
            else ((malformed, unavailable), ())
        )
        selection = _gateway(
            _entry("one", _replies(initial, *first)), _entry("two", _replies(alternate, *second))
        ).start(_CAP)
        matches, approvals = _compound_evidence()
        plan = await plan_response(
            "What is Moon? What is Venus? What is Sun?",
            "en",
            matches=matches,
            approvals=approvals,
            offline_selection=selection,
        )
        assert plan.fallback == FallbackCode.GROUNDING_FAILED and plan.parts == ()
        state = selection.diagnostics()
        assert state.reservations == state.transport_attempts == len(initial) + len(alternate) == 2
        assert state.invocations == 2
        assert state.dispatches[1].kind == (
            DispatchKind.FAILOVER if alternate else DispatchKind.CORRECTION
        )
        if not alternate:
            assert initial[0] == {k: v for k, v in initial[1].items() if k != "correction"}
            assert initial[1]["correction"] == "malformed_selection"

    asyncio.run(exercise())


def test_remaining_clauses_use_local_fallback_after_two_successful_transport_attempts():
    async def exercise():
        primary, alternate = [], []
        selection = _gateway(
            _entry("one", _replies(primary, _json(), _json())), _entry("two", _replies(alternate))
        ).start(_CAP)
        matches, approvals = _compound_evidence()
        plan = await plan_response(
            "What is Moon? What is Venus? What is Sun?",
            "en",
            matches=matches,
            approvals=approvals,
            offline_selection=selection,
        )
        assert plan.fallback is None and len(plan.parts) == 3
        assert all(isinstance(part, PlannedClaim) for part in plan.parts)
        assert len(primary) == selection.diagnostics().transport_attempts == 2 and not alternate
        assert selection.diagnostics().last_failure == ProviderFailure.ATTEMPT_BUDGET

    asyncio.run(exercise())


def test_only_reviewed_general_offers_reach_transport_in_mixed_compound_request():
    async def exercise():
        primary = []
        selection = _gateway(_entry("one", _replies(primary, _json()))).start(_CAP)
        snapshot = _snapshot()
        matches, _ = _compound_evidence()
        pool = (matches[0], matches[1].model_copy(update={"explanation_reviewed": False}))
        plan = await plan_response(
            "Which house is my Moon in? What is Moon? What is Venus?",
            "en",
            snapshot=snapshot,
            matches=pool,
            approvals=frozenset(map(passage_approval, pool)),
            offline_selection=selection,
        )
        fact, general, unavailable = plan.parts
        assert isinstance(fact, PlannedClaim) and fact.snapshot_id == snapshot.snapshot_id
        assert fact.claim.kind == "chart_fact"
        assert isinstance(general, PlannedClaim) and general.snapshot_id is None
        assert isinstance(unavailable, UnavailablePart)
        assert unavailable.reason == FallbackCode.INSUFFICIENT_KNOWLEDGE
        [packet] = primary
        [offer] = packet["choices"]
        assert offer["target"] == {"topic": "planet_general", "planet": "Moon"}
        assert str(snapshot.snapshot_id) not in repr(packet)
        assert selection.diagnostics().transport_attempts == 1

    asyncio.run(exercise())


def test_correction_cannot_target_a_different_request():
    async def exercise():
        calls = []
        selection = _gateway(_entry("one", _replies(calls, _json((1, 1))))).start(_CAP)
        request = _request(selection)
        await selection.generate(request)
        altered = replace(request, correction=MALFORMED_SELECTION_CORRECTION, language="en")
        with pytest.raises(ProviderError, match="integrity"):
            await selection.generate(altered)
        assert len(calls) == 1

    asyncio.run(exercise())


@pytest.mark.parametrize("action", ["disable-primary", "shutdown", "disable-alternate"])
def test_disable_blocks_corrections_failover_and_new_dispatch(action):
    async def exercise():
        calls, alternate = [], []

        async def first(request):
            calls.append(request)
            if action == "shutdown":
                gateway.shutdown()
            else:
                gateway.disable_provider(
                    "synthetic-two" if action == "disable-alternate" else "synthetic-one"
                )
            return (
                httpx.Response(503, text=_PRIVATE)
                if action == "disable-alternate"
                else _json((1, 1))
            )

        gateway = _gateway(_entry("one", first), _entry("two", _replies(alternate)))
        selection = gateway.start(_CAP)
        result = await _reading(selection)
        # A response from a disabled in-flight provider is discarded before any correction.
        expected = (
            ProviderFailure.UNAVAILABLE
            if action == "disable-alternate"
            else ProviderFailure.DISABLED
        )
        assert result.provider_failure == expected
        assert result.used_local_fallback == (action == "disable-alternate")
        assert len(calls) == selection.diagnostics().transport_attempts == 1 and not alternate
        if action == "shutdown":
            with pytest.raises(ProviderError, match="disabled"):
                gateway.start(_CAP)
            with pytest.raises(ProviderError, match="disabled"):
                gateway.enable_offline()

    asyncio.run(exercise())


def test_disabling_provider_between_selection_and_correction_blocks_it():
    async def exercise():
        first, second = [], []
        gateway = _gateway(
            _entry("one", _replies(first, _json((1, 1)))), _entry("two", _replies(second))
        )
        selection = gateway.start(_CAP)
        request = _request(selection)
        await selection.generate(request)
        gateway.disable_provider("synthetic-one")
        with pytest.raises(ProviderError, match="disabled"):
            await selection.generate(replace(request, correction=MALFORMED_SELECTION_CORRECTION))
        assert len(first) == 1 and not second

    asyncio.run(exercise())


def test_concurrent_reuse_starts_no_redundant_transport():
    async def exercise():
        started, release = asyncio.Event(), asyncio.Event()
        alternate = []

        async def first(_request):
            started.set()
            await release.wait()
            return _json()

        selection = _gateway(_entry("one", first), _entry("two", _replies(alternate))).start(_CAP)
        task = asyncio.create_task(selection.generate(_request(selection)))
        try:
            await asyncio.wait_for(started.wait(), 2)
            with pytest.raises(ProviderError, match="integrity"):
                await selection.generate(_request(selection))
        finally:
            release.set()
        with pytest.raises(ProviderError, match="integrity"):
            await asyncio.wait_for(task, 2)
        assert selection.diagnostics().transport_attempts == 1 and not alternate

    asyncio.run(exercise())


@pytest.mark.parametrize("caller_cancels", [False, True])
def test_uncooperative_transport_loses_its_late_result_and_cannot_fail_over(caller_cancels):
    async def exercise():
        started, interrupted, release, finished = (asyncio.Event() for _ in range(4))
        alternate = []

        async def slow(_request):
            started.set()
            while not release.is_set():
                try:
                    await release.wait()
                except asyncio.CancelledError:
                    interrupted.set()
            finished.set()
            return httpx.Response(503, text=_PRIVATE)

        selection = _gateway(_entry("one", slow), _entry("two", _replies(alternate))).start(
            _CAP, timeout_seconds=1 if caller_cancels else 0.1
        )
        task = asyncio.create_task(_reading(selection))
        reason = ProviderFailure.CANCELLED if caller_cancels else ProviderFailure.TIMEOUT
        try:
            await asyncio.wait_for(started.wait(), 2)
            if caller_cancels:
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
            else:
                result = await asyncio.wait_for(task, 2)
                assert result.provider_failure == reason and result.used_local_fallback
            await asyncio.wait_for(interrupted.wait(), 2)
            assert not finished.is_set()
            state = selection.diagnostics()
            assert state.transport_attempts == state.reservations == 1
            assert state.confirmed_responses == 0 and state.dispatches[0].failure == reason
            with pytest.raises(ProviderError, match=reason.value):
                await selection.generate(_request(selection))
        finally:
            release.set()
        await asyncio.wait_for(finished.wait(), 2)
        assert selection.diagnostics().confirmed_responses == 0 and not alternate

    asyncio.run(exercise())

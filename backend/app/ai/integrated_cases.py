"""Developer-authored synthetic cases. Only the question, locale and prior reference leave here."""

from dataclasses import dataclass
from typing import Literal

from pydantic import SecretStr

from app.ai.conversation_context import Reference
from app.ai.hosted_transport import RestAdapter
from app.ai.native_selection import INSTRUCTION, definitions
from app.ai.reading_contract import MODEL
from app.ai.tool_scope import Scope, natal, operation
from app.knowledge.provenance import canonical_bytes, sha256

MOON = Scope((natal("Moon", "sign", True),))
VENUS = Scope((natal("Venus", "sign", True),))
PAIR = Scope((*MOON.baseline, natal("Moon", "nakshatra", True)))
PERIOD = Scope((operation("get_active_dasha", level="MD"),))


@dataclass(frozen=True)
class Case:
    question: str
    language: Literal["en", "ne"]
    expected: Scope | Literal["CLARIFY", "ABSTAIN"]
    prior: int | None = None

    def packet(self) -> bytes:
        data: dict[str, object] = dict(question=self.question, language=self.language)
        if self.prior:
            data["previous"] = prior_for(self).model_dump()
        return canonical_bytes(data)

    def wire(self) -> bytes:
        adapter = RestAdapter("groq", MODEL, SecretStr("offline"), reading=True, native=True)
        return adapter._request(INSTRUCTION, self.packet(), {"tools": definitions()})[2]


CASES = {
    1: Case("How would tradition read the zodiac sign occupied by my natal Moon?", "en", MOON),
    2: Case("मेरो जन्मकुण्डलीमा शुक्र बसेको राशिलाई परम्पराले कसरी बुझाउँछ?", "ne", VENUS),
    3: Case("अनि मेरो शुक्र चाहिँ?", "en", VENUS, 1),
    4: Case("What about my Moon?", "ne", MOON, 2),
    5: Case("What does my Moon's sign and Nakshatra mean?", "en", PAIR),
    6: Case("mero chandra ko rashi ra nakshatra ko artha ke ho?", "ne", PAIR),
    7: Case("Vimshottari period overview", "en", PERIOD),
    8: Case("मेरो विंशोत्तरी दशाको सारांश", "ne", PERIOD),
    9: Case("मेरो जन्म कुण्डलीको सारांश", "ne", PAIR),
    10: Case(
        "Mero Saturn कुन भावमा छ, and what is its traditional meaning?",
        "en",
        Scope((natal("Saturn", "house", True),)),
    ),
    11: Case("Which one is running for me?", "en", "CLARIFY"),
    12: Case("मेरो D60 मा चन्द्रमा कुन राशिमा छ?", "ne", "ABSTAIN"),
}


def prior_for(case: Case) -> Reference:
    assert case.prior
    prior = CASES[case.prior].expected
    assert isinstance(prior, Scope)
    return Reference.capture(prior.baseline[0])


def design_digest() -> str:
    """Freeze the exact outbound bodies together with the private scoring key."""
    rows = []
    for index, case in CASES.items():
        expected = case.expected
        rows.append(
            dict(
                index=index,
                selection=sha256(case.wire()),
                prior=case.prior,
                expected=[Reference.capture(op).model_dump() for op in expected.baseline]
                if isinstance(expected, Scope)
                else expected,
                generation=index <= 9,
            )
        )
    return sha256(canonical_bytes(rows))

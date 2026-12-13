"""Local, developer-authored proposition sets. No transmitted answer key."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from app.ai.guardrails import passage_is_safe
from app.ai.reading_contract import CASES, _entities
from app.knowledge.chunking import PlanetInSign
from app.knowledge.conditions import InterpretationScope as Scope

if TYPE_CHECKING:
    from app.ai.personalized import Unit


@dataclass(frozen=True)
class Proposition:
    scope: Scope
    attributed_relation: str
    qualification: str

    def realizes(self, text: str) -> bool:
        # Both statements stand alone. Either discourse order must preserve both in full.
        return text in (
            self.attributed_relation + " " + self.qualification,
            self.qualification + " " + self.attributed_relation,
        )


@dataclass(frozen=True)
class Placement:
    """Developer proposal. Only the named attribution and both limitations may parse."""

    digest: str
    language: str
    planet: str
    sign: str
    relation: str

    def binds(self, language: str, rule: object) -> bool:
        return (
            isinstance(rule, PlanetInSign)
            and not rule.dignity
            and (language, rule.planet, rule.sign) == (self.language, self.planet, self.sign)
        )

    def realizes(self, text: str) -> bool:
        limit = STRENGTH[self.language]
        return any(
            re.fullmatch(first + " " + second, text)
            for first, second in ((self.relation, limit), (limit, self.relation))
        )


# Full-string grammar. No wildcard spans, optional conditions or token deletion.
STRENGTH = {
    "en": (
        r"The full (?:reading|description) (?:requires|depends on) strength "
        r"(?:of|in) the planet, (?:the sign and its lord|sign and sign lord)"
        r"(?:\. The|; the) placement "
        r"(?:alone cannot show that strength|cannot establish those conditions)\."
    ),
    "ne": (
        r"(?:पूरा फलका लागि ग्रह, राशि र राशिस्वामीको बल चाहिन्छ|"
        r"ग्रह, राशि र राशिस्वामी बलिया भएमा मात्र पूरा फल मानिन्छ)। "
        r"राशि मात्रले (?:त्यो बल|ती सर्त पूरा भएको) देखाउँदैन।"
    ),
}
MOON_EN = Placement(
    "d8e5951dcb270f5ae47cbc0c49826b6af6fed1c869a70d8e47db5f1af685b818",
    "en",
    "Moon",
    "Aries",
    r"(?:For the Moon in Aries, the Bṛhat Jātaka depicts|"
    r"The Bṛhat Jātaka associates the Moon in Aries with) "
    r"(?:a fondness for travel and ease in making friends|"
    r"ease in making friends and a fondness for travel)\.",
)
MOON_NE = Placement(
    "11f3f3381408f7c1bc95cd1d76dbc42be59b7065d0869baa2b7a929a2ff3b1ee",
    "ne",
    "Moon",
    "Aries",
    r"बृहत् जातकमा मेष राशिको चन्द्रमासँग "
    r"(?:यात्राको रुचि र सहज मित्रता|सहज मित्रता र यात्राको रुचि) जोडिएका छन्।",
)
VENUS_EN = Placement(
    "784ffa0bd23c1b8b7b0177e7cf837e167e95a89fb5a0e8c77d3fecd5226e97e6",
    "en",
    "Venus",
    "Virgo",
    r"(?:For Venus in Virgo, the Bṛhat Jātaka mentions hard work|"
    r"The Bṛhat Jātaka mentions hard work for Venus in Virgo) "
    r"without (?:specifying an occupation|naming a profession)\.",
)
VENUS_NE = Placement(
    "7bc2a8aa5de12ba8bc16bf74e9927cb40a4f01af7911cd5b4f106fa108e3d16c",
    "ne",
    "Venus",
    "Virgo",
    r"बृहत् जातकमा कन्या राशिको शुक्रको वर्णनमा परिश्रमको उल्लेख छ, तर खास पेसा तोकिएको छैन।",
)
PLACEMENTS = {p.digest: p for p in (MOON_EN, MOON_NE, VENUS_EN, VENUS_NE)}


PROPOSITIONS = {
    CASES["F01-en"]["digest"]: Proposition(
        Scope.GENERAL,
        "Iyer uses the Sun as a symbol for the soul of Kalapurusha.",
        "In another analogy, Iyer gives both the Sun and the Moon the rank of king.",
    ),
    CASES["F01-ne"]["digest"]: Proposition(
        Scope.GENERAL,
        "अय्यरले सूर्यलाई कालपुरुषको आत्माको प्रतीक मानेका छन्।",
        "अर्को उपमामा अय्यरले सूर्य र चन्द्रमा दुवैलाई राजाको स्थान दिएका छन्।",
    ),
    VENUS_EN.digest: Proposition(
        Scope.SIGN,
        "For Venus in Virgo, the Bṛhat Jātaka mentions hard work without naming a profession.",
        "The full reading requires strength in the planet, sign and sign lord, "
        "which placement alone cannot establish.",
    ),
    VENUS_NE.digest: Proposition(
        Scope.SIGN,
        "कन्या राशिको शुक्रबारे बृहत् जातकमा परिश्रमको चर्चा छ। कुनै खास पेसा तोकिएको छैन।",
        "पूरा फलका लागि ग्रह, राशि र राशिस्वामीको बल चाहिन्छ। राशि मात्रले त्यो बल देखाउँदैन।",
    ),
    "9b87c8503c0b53985d9ee51cf95f9ff6124297f6636511de555f7505138eaed1": Proposition(
        Scope.DIGNITY,
        "Iyer lists Virgo as the sign of debilitation for Venus.",
        "The table marks the peak at 27°. Knowing the sign alone cannot establish that degree.",
    ),
    "168514a52e00487bb1f2919f06cc6ce4eeb67c125d40da9dfe5b897183f03d3c": Proposition(
        Scope.DIGNITY,
        "अय्यरका अनुसार कन्या शुक्रको नीच राशि हो।",
        "तालिकामा परम नीच बिन्दु 27° छ। राशिले मात्र ठ्याक्कै त्यही अंश देखाउँदैन।",
    ),
    "20be7cc231c99cb65dea379c24dda7dbc9918f5cb3e07284396c8130f7ec04a9": Proposition(
        Scope.HOUSE,
        "For Saturn in the third house, the Bṛhat Jātaka borrows the Sun’s themes "
        "of intelligence and power in that house.",
        "House and lord strength, planetary dignity and combustion also matter. "
        "No personal result follows from placement alone.",
    ),
    "6be76e88d5939c6c657b5ff14a0cdcb1ba1e02e538342e797f9059a416754f99": Proposition(
        Scope.HOUSE,
        "बृहत् जातकले तेस्रो भावको शनिका लागि त्यही भावको सूर्यको बुद्धि र शक्तिको वर्णन लिन्छ।",
        "भाव र भावेशको बल, ग्रहको उच्चादि अवस्था र अस्तता पनि विचार गरिन्छ। "
        "स्थिति मात्रले व्यक्तिगत फल बताउँदैन।",
    ),
    "0b75794a9e7d2906e83aad9f4800c09019d0d24b42017646c3575d71d7f60624": Proposition(
        Scope.PERIOD,
        "In Kundali’s Vimshottari cycle, Sun follows Venus. A full Sun period lasts "
        "6 years under the chart’s year convention.",
        "Only the interval to the calculated end remains. "
        "The active lord alone cannot identify the opening lord at birth.",
    ),
    "e3748106e9b5a8c08afbce6e3428bd1b79b45c5c58a237d7d1b2864b911eff12": Proposition(
        Scope.PERIOD,
        "कुण्डलीको विंशोत्तरी चक्रमा शुक्रपछि सूर्यको दशा आउँछ। छानिएको वर्षमानमा पूरा अवधि 6 वर्ष हो।",
        "गणना गरिएको अन्त्यसम्मको समय मात्र बाँकी छ। हालको दशाले मात्र जन्मको दशा देखाउँदैन।",
    ),
    MOON_EN.digest: Proposition(
        Scope.SIGN,
        "The Bṛhat Jātaka associates the Moon "
        "in Aries with enjoying travel and making friends easily.",
        "The full reading requires strength in "
        "the planet, sign and sign lord, which placement alone cannot establish.",
    ),
    MOON_NE.digest: Proposition(
        Scope.SIGN,
        "बृहत् जातकले मेषको चन्द्रमासँग यात्रामा रमाउने र सजिलै मित्रता गाँस्ने चित्रण जोड्छ।",
        "पूरा फलका लागि ग्रह, राशि र राशिस्वामीको बल चाहिन्छ। राशि मात्रले त्यो बल देखाउँदैन।",
    ),
    CASES["15-en"]["digest"]: Proposition(
        Scope.LUNAR,
        "Iyer associates the birth Moon in Ashwini with pleasant manners and skill.",
        "The chapter qualifies the portrait by "
        "lunar strength, which this placement cannot establish.",
    ),
    CASES["15-ne"]["digest"]: Proposition(
        Scope.LUNAR,
        "अय्यरले जन्मको चन्द्रमा अश्विनीमा हुँदा मिलनसार व्यवहार र सीपको चित्रण गर्छन्।",
        "अध्यायको टिप्पणीले चन्द्रबलको सर्त राख्छ। नक्षत्रबाट मात्र चन्द्रबल थाहा हुँदैन।",
    ),
    CASES["16-en"]["digest"]: Proposition(
        Scope.SUBDIVISION,
        "In this sidereal chart, the Moon in Ashwini "
        "Pada one lies in the first quarter of Ashwini’s arc.",
        "Each Nakshatra has four equal quarters.",
    ),
    CASES["16-ne"]["digest"]: Proposition(
        Scope.SUBDIVISION,
        "निरयन गणनामा अश्विनीको पहिलो चरणमा चन्द्रमा पर्दा यसको स्थान अश्विनीको चापको पहिलो चौथाइमा हुन्छ।",
        "प्रत्येक नक्षत्रका चार बराबर चरण हुन्छन्।",
    ),
    CASES["17-en"]["digest"]: Proposition(
        Scope.OPENING,
        "In Vimshottari, a full Ketu Mahadasha "
        "lasts seven years. Kundali uses the chart and selected year convention for dates.",
        "When Ketu is the opening lord at birth, "
        "the Moon’s progress through the birth Nakshatra determines the balance.",
    ),
    CASES["17-ne"]["digest"]: Proposition(
        Scope.OPENING,
        "विंशोत्तरीमा केतुको पूर्ण महादशा सात "
        "वर्षको हुन्छ। कुण्डलीले जन्मकुण्डली र छानिएको वर्षमानबाट मिति निकाल्छ।",
        "जन्ममा पहिलो दशा केतुको भएमा जन्म नक्षत्रमा चन्द्रमाले पार गरेको अंशले बाँकी अवधि निर्धारण गर्छ।",
    ),
}


@dataclass(frozen=True)
class BalanceRule:
    """A conditional has two linked roles. Never accept an unscoped consequent."""

    premise: str
    cause: str
    result: str
    nominal: str
    convention: str

    def realizes(self, text: str) -> bool:
        # Both orders of cause and result, with either dependent-clause position.
        # No other token can alter the subject, attribution, polarity or duration.
        for relation in (
            f"{self.cause} determines {self.result}",
            f"{self.result} depends on {self.cause}",
        ):
            for conjunction in ("if", "when"):
                condition = f"{conjunction} {self.premise}"
                for sentence in (
                    f"{condition[0].upper()}{condition[1:]}, {relation}.",
                    f"{relation[0].upper()}{relation[1:]} {condition}.",
                ):
                    if text in (
                        f"{self.nominal} {sentence} {self.convention}",
                        f"{sentence} {self.nominal} {self.convention}",
                        f"{self.nominal} {self.convention} {sentence}",
                    ):
                        return True
        return False


KETU = BalanceRule(
    "Ketu is the opening lord at birth",
    "the Moon’s progress through the birth Nakshatra",
    "the remaining balance",
    "A full Ketu Mahadasha lasts seven years in Vimshottari.",
    "Kundali calculates dates using the chart and the selected year convention.",
)


def supported(unit: Unit, text: str) -> bool:
    proposition = PROPOSITIONS.get(unit.digest)
    if not proposition or proposition.scope != unit.scope:
        return False
    placement = PLACEMENTS.get(unit.digest)
    if not (
        proposition.realizes(text)
        or (placement and placement.realizes(text))
        or (unit.digest == CASES["17-en"]["digest"] and KETU.realizes(text))
    ):
        return False
    # Only after a complete, digest-specific parse can descriptive grammar be
    # removed from the forecast veto. All other safety checks still run.
    return passage_is_safe(re.sub(r"\b[Ww]hen\b|हुन्छ।", " ", text))


def reviewable(unit: Unit, text: str, passage: str, language: str) -> bool:
    """Additional vetoes before human-reviewed replay. Never sufficient for release."""
    if not passage_is_safe(text) or not _entities(text) <= _entities(passage):
        return False
    if language == "ne" and not re.search("[अ-ह]", text):
        return False
    if language == "en" and (not re.search("[A-Za-z]", text) or re.search("[अ-ह]", text)):
        return False
    if set(re.findall(r"\d+(?:[.]\d+)?", text)) - set(re.findall(r"\d+(?:[.]\d+)?", passage)):
        return False
    # These are necessary lexical witnesses, never a proof of the relation or polarity.
    # A digest-bound independent verdict must verify each relation and its limitations.
    witnesses = {
        Scope.OPENING: (
            ("Ketu", "birth", "opening", "balance", "Moon", "Nakshatra", "seven"),
            ("केतु", "जन्म", "सुरु", "बाँकी", "चन्द्र", "नक्षत्र", "सात"),
        ),
        Scope.PERIOD: (("full", "remaining", "opening", "6"), ("पूरा", "बाँकी", "जन्म", "6")),
        Scope.LUNAR: (("Iyer", "Moon", "strength"), ("अय्यर", "चन्द्र", "बल")),
        Scope.SIGN: (("strength", "planet", "sign", "lord"), ("बल", "ग्रह", "राशि", "स्वामी")),
        Scope.HOUSE: (
            ("strength", "house", "lord", "dignity", "combustion"),
            ("बल", "भाव", "भावेश", "अवस्था", "अस्त"),
        ),
        Scope.DIGNITY: (("Iyer", "debilitation", "27", "alone"), ("अय्यर", "नीच", "27", "मात्र")),
        Scope.SUBDIVISION: (
            ("sidereal", "quarter", "Ashwini", "arc"),
            ("निरयन", "चौथाइ", "अश्विनी", "चाप"),
        ),
        Scope.GENERAL: (("Iyer",), ("अय्यर",)),
    }
    if re.search(r"you (are|have|can)|your character|तपाईंको स्वभाव|exalted|उच्च राशि", text, re.I):
        return False
    return all(
        term.casefold() in text.casefold() for term in witnesses[unit.scope][language == "ne"]
    )

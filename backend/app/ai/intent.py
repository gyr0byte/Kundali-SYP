"""Conservative local resolution of a single knowledge topic."""

import re
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from typing import Literal
from unicodedata import category, normalize

from pydantic import TypeAdapter

from app.ai.embeddings import EmbeddingQuery
from app.api.schemas.chart import ChartSnapshotResponse, SnapshotResponse
from app.api.schemas.dasha import DashaResponse
from app.calc.dasha import nominal_years
from app.calc.dignity import classify_dignity
from app.calc.facts import ChartFactPlacement
from app.calc.houses import degree_in_sign, sign_name, sign_of
from app.calc.nakshatra import NAKSHATRA_NAMES, nakshatra_of_stored
from app.calc.stored_longitude import LEGACY_PADA_ENGINE_VERSION
from app.db.models.profile import TimeCertainty
from app.knowledge.chunking import (
    Applicability,
    HouseGeneral,
    Planet,
    PlanetGeneral,
    Sign,
    SignGeneral,
    Topic,
)
from app.knowledge.provenance import Language
from app.knowledge.retrieval import (
    DashaEvidence,
    Evaluation,
    MahadashaTiming,
    PlacementEvidence,
    Search,
)
from app.services.dasha_service import derive_snapshot_dasha

_PLANET = TypeAdapter(Planet)
_SIGN = TypeAdapter(Sign)


def project_placement(
    fact: ChartFactPlacement,
    certainty: Literal["exact", "approximate"],
    engine_version: str,
) -> PlacementEvidence:
    nakshatra: str | None = fact.nakshatra
    pada: int | None = fact.pada
    if engine_version == LEGACY_PADA_ENGINE_VERSION:
        try:
            _, current_nakshatra, current_pada = nakshatra_of_stored(fact.longitude)
        except ValueError:
            nakshatra, pada = None, None
        else:
            if nakshatra != current_nakshatra:
                nakshatra, pada = None, None
            elif pada != current_pada:
                pada = None
    # A sign name alone cannot resolve degree-dependent dignity subdivisions.
    dignity = None
    if (
        {"longitude", "degree", "sign_index"} <= fact.model_fields_set
        and 0 <= fact.longitude < 360
        and fact.sign_index == sign_of(fact.longitude)
        and fact.sign == sign_name(fact.sign_index)
        and fact.degree == round(degree_in_sign(fact.longitude), 6)
    ):
        dignity = classify_dignity(fact.planet, fact.sign_index, fact.degree)
    return PlacementEvidence(
        planet=_PLANET.validate_python(fact.planet),
        house=fact.house,
        sign=_SIGN.validate_python(fact.sign),
        dignity=dignity,
        nakshatra=nakshatra,
        pada=pada,
        certainty=certainty,
    )


@dataclass(frozen=True, slots=True)
class AuthorizedEvidence:
    """Local projection from server-side chart results after the caller checked ownership."""

    placements: tuple[PlacementEvidence, ...] = ()
    dashas: tuple[DashaEvidence, ...] = ()
    evaluation: Evaluation | None = None
    current_dasha_lookup: bool = False


def project_authorized_evidence(
    snapshot: SnapshotResponse,
    dasha: DashaResponse | None = None,
    *,
    current_at: datetime | None = None,
) -> AuthorizedEvidence:
    if (
        not isinstance(snapshot, ChartSnapshotResponse)
        or snapshot.schema_version != 1
        or snapshot.time_certainty not in (TimeCertainty.EXACT, TimeCertainty.APPROXIMATE)
    ):
        return AuthorizedEvidence()
    certainty: Literal["exact", "approximate"] = (
        "approximate" if snapshot.time_certainty == TimeCertainty.APPROXIMATE else "exact"
    )
    placements = tuple(
        project_placement(fact, certainty, snapshot.chart.engine_version)
        for fact in snapshot.chart.facts
        if isinstance(fact, ChartFactPlacement)
    )
    if (
        dasha is None
        or sum(p.planet == "Moon" for p in placements) != 1
        or not {
            "timeline_id",
            "year_days",
            "profile_revision",
            "birth_utc",
            "start_utc",
            "end_utc_exclusive",
        }.issubset(dasha.model_fields_set)
        or dasha.snapshot_id != snapshot.snapshot_id
        or dasha.chart_id != snapshot.chart.chart_id
        or dasha.time_certainty != certainty
        or dasha.is_conditional != (certainty == "approximate")
        or dasha.lookup.status != "active"
        or dasha.lookup.as_of is None
        or dasha.lookup.as_of.utcoffset() is None
        or dasha.lookup.periods is None
    ):
        return AuthorizedEvidence(placements)
    # Rebuild from the owned chart, independently of the supplied active lookup.
    # Missing balance evidence must never be inferred from the current lord.
    try:
        expected = derive_snapshot_dasha(snapshot, dasha.lookup.as_of)
    except (ValueError, OverflowError):
        return AuthorizedEvidence(placements)
    if (
        dasha.lookup != expected.lookup
        or dasha.timeline_id != expected.timeline_id
        or dasha.year_days != expected.year_days
        or dasha.profile_revision != expected.profile_revision
        or dasha.birth_utc != expected.birth_utc
        or dasha.start_utc != expected.start_utc
        or dasha.end_utc_exclusive != expected.end_utc_exclusive
    ):
        return AuthorizedEvidence(placements)
    timing = None
    if dasha == expected:
        initial = expected.initial_balance
        elapsed = initial.elapsed_fraction
        balance = initial.remaining_years
        md = dasha.lookup.periods.mahadasha
        remaining = md.end_utc_exclusive - dasha.lookup.as_of
        timing = MahadashaTiming(
            opening_lord=initial.lord,
            balance_fact_id=expected.facts[0].fact_id,
            elapsed_fraction=(elapsed.numerator, elapsed.denominator),
            opening_balance_years=(balance.numerator, balance.denominator),
            nominal_active_years=nominal_years(md.lord),
            year_days=dasha.year_days,
            active_remaining_microseconds=(
                (remaining.days * 86400 + remaining.seconds) * 1000000 + remaining.microseconds
            ),
        )
    evaluation = Evaluation(snapshot_id=snapshot.snapshot_id, instant=dasha.lookup.as_of)
    active = dasha.lookup.periods
    periods = (
        (active.mahadasha, None),
        (active.antardasha, active.mahadasha.lord),
        (active.pratyantardasha, active.antardasha.lord),
    )
    dashas = tuple(
        DashaEvidence(
            evaluation=evaluation,
            timing=timing if period.level == "MD" else None,
            method=dasha.method,
            level=period.level,
            lord=period.lord,
            parent_lord=parent,
            certainty=certainty,
        )
        for period, parent in periods
    )
    return AuthorizedEvidence(placements, dashas, evaluation, current_at == evaluation.instant)


Status = Literal["resolved", "ambiguous", "unsupported"]
Scope = Literal["general", "chart"]


@dataclass(frozen=True, slots=True)
class IntentResolution:
    status: Status
    reason: str | None = None
    scope: Scope | None = None
    intent: EmbeddingQuery | None = None


@dataclass(frozen=True, slots=True)
class QuestionOptions:
    chart_scoped: bool
    active_dasha: bool
    mode: Literal["interpretation", "facts"]


def _words(value: str) -> list[str]:
    local = normalize("NFKC", value).casefold()
    return "".join(char if category(char)[0] in "LMN" else " " for char in local).split()


def _alias_group(names: list[str], aliases: list[str]) -> dict[tuple[str, ...], str]:
    return {
        tuple(_words(alias)): name
        for name, group in zip(names, aliases, strict=True)
        for alias in (name, *group.split("|"))
    }


_PLANETS = _alias_group(
    ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"],
    [
        "सूर्य|सुर्य|surya|soorya",
        "चन्द्र|चन्द्रमा|चंद्र|चंद्रमा|chandra|chandrama|chandramaa",
        "मंगल|मङ्गल|mangal|mangala",
        "बुध|budh|budha",
        "बृहस्पति|गुरु|brihaspati|brhaspati|guru",
        "शुक्र|shukra|sukra",
        "शनि|shani|sani|shanee",
        "राहु|rahu",
        "केतु|ketu",
    ],
)
_SIGNS = _alias_group(
    [
        "Aries",
        "Taurus",
        "Gemini",
        "Cancer",
        "Leo",
        "Virgo",
        "Libra",
        "Scorpio",
        "Sagittarius",
        "Capricorn",
        "Aquarius",
        "Pisces",
    ],
    [
        "मेष|mesh|mesha",
        "वृषभ|वृष|vrishabh|vrishabha|brishabh|brishabha",
        "मिथुन|mithun|mithuna",
        "कर्कट|कर्क|karkat|karka",
        "सिंह|simha|singha",
        "कन्या|kanya",
        "तुला|tula",
        "वृश्चिक|vrishchik|vrischik|vrischika|brischik",
        "धनु|dhanu",
        "मकर|makar|makara",
        "कुम्भ|कुंभ|kumbha",
        "मीन|meen|mina",
    ],
)
_NAKSHATRAS = _alias_group(
    NAKSHATRA_NAMES,
    [
        "अश्विनी|aswini|ashvini",
        "भरणी|bharani",
        "कृत्तिका|कृतिका|kritika",
        "रोहिणी|rohini",
        "मृगशिरा|मृगशीर्ष|mrigashirsha",
        "आर्द्रा|ardra",
        "पुनर्वसु|punarvasu",
        "पुष्य|pushya",
        "आश्लेषा|ashlesha",
        "मघा|magha",
        "पूर्व फाल्गुनी|पूर्वाफाल्गुनी|purva falguni",
        "उत्तर फाल्गुनी|उत्तराफाल्गुनी|uttar falguni",
        "हस्त|hasta",
        "चित्रा|chitra",
        "स्वाती|swati",
        "विशाखा|visakha",
        "अनुराधा|anuradha",
        "ज्येष्ठा|jyeshta",
        "मूल|moola",
        "पूर्व आषाढा|पूर्वाषाढा",
        "उत्तर आषाढा|उत्तराषाढा",
        "श्रवण|sravana",
        "धनिष्ठा|dhanistha",
        "शतभिषा|shatabhishak",
        "पूर्व भाद्रपद|पूर्वभाद्रपद",
        "उत्तर भाद्रपद|उत्तरभाद्रपद",
        "रेवती|revathi",
    ],
)
_DIGNITIES = _alias_group(
    ["exalted", "debilitated", "moolatrikona", "own_sign", "friend", "neutral", "enemy"],
    [
        "exaltation|उच्च",
        "debilitation|नीच",
        "mulatrikona|मूलत्रिकोण",
        "own sign|स्वराशि",
        "friendly sign|मित्र राशि",
        "neutral sign|सम राशि",
        "enemy sign|शत्रु राशि",
    ],
)
# Relationship words alone could refer to a person rather than a sign.
for _relationship in ("friend", "neutral", "enemy"):
    _DIGNITIES.pop((_relationship,))
_LEVELS = _alias_group(
    ["MD", "AD", "PD"],
    [
        "mahadasha|mahadashaa|mahadasa|maha dasha|maha dasa|महादशा",
        "antardasha|antardasa|अन्तर्दशा|अंतर्दशा",
        "pratyantardasha|pratyantardasa|pratyantar|प्रत्यन्तर्दशा|प्रत्यंतरदशा",
    ],
)
_NUMBERS = _alias_group(
    [str(i) for i in range(1, 13)],
    [
        "first|one|पहिलो|pahilo|ek",
        "second|two|दोस्रो|dosro|dui",
        "third|three|तेस्रो|tesro|tin",
        "fourth|four|चौथो|chauttho|chautho|char",
        "fifth|five|पाँचौँ|पाँचौं|पाँचौ|panchau|pancham|paanch",
        "sixth|six|छैटौँ|छैटौं|chhaitau|chhaithau|chhaitou|chha",
        "seventh|seven|सातौँ|सातौं|satau|saatau|saatou|sat",
        "eighth|eight|आठौँ|aathau|aath",
        "ninth|nine|नवौँ|nawau|nau",
        "tenth|ten|दसौँ|दशौँ|dasau|das",
        "eleventh|eleven|एघारौँ|एघारौं|egharau|egharaun",
        "twelfth|twelve|बाह्रौँ|बाह्रौं|bahrau|barhau",
    ],
)
_WORDS = {
    "chart": "my mine chart horoscope snapshot kundali kundli mero meri mera afno aafno "
    "janma natal "
    "मेरो मेरी आफ्नो कुण्डली कुन्डली चार्ट जन्म",
    "current": "current active now running ahile aile chaldai अहिले हाल चलिरहेको",
    "general": "meaning meanings means define definition concept general generally symbolism "
    "interpretation "
    "signify artha arth matlab samanya saamanya parichaya अर्थ मतलब परिभाषा सामान्य "
    "प्रतीक व्याख्या परिचय चिनारी जनाउँछ जनाउने",
    "planet": "planet graha grah ग्रह",
    "sign": "sign rashi raashi rasi राशि राशी",
    "dignity": "dignity",
    "house": "house bhava bhav bhaav ghar भाव घर भावस्थिति",
    "nakshatra": "nakshatra naksatra nakshatram nakshetra nakshattra नक्षत्र",
    "pada": "pada paada quarter पद पाद चरण charan",
    "dasha": "dasha dasa vimshottari vimshodari दशा विंशोत्तरी विम्शोत्तरी",
    "ambiguous": "or versus vs not होइन वा कि hoina athawa",
    "question": "what which where explain introduce describe how ke k kun kaha kahan kata kasari "
    "bhaneko bhannus bujhaunus के कुन कहाँ कता कति कसरी भनेको भन्ने भन्नाले बताउनुहोस् बताइदिनु "
    "बताइदिनुहोस्",
    "grammar": "is are the a an in of for about tell me please does mean could can you "
    "as on with this that its give either simply only just holds contains contain occupies "
    "occupy occupied by number numbered used to represent associated usually show briefly "
    "help understand "
    "zodiac sidereal glossary astrology astrological traditional tradition traditionally symbol "
    "jyotish jyotisha saved historical old earlier approximate placed falls fall found located "
    "ho cha chha ma maa ko ka ki lai malai bata sanga bhanne pani chai chahi na raicha dinus "
    "sakincha gharma baseko basya pareko parda huda bhaye bhayeko tesko purano "
    "rupma barema bujhne bujhaidinus bujhaidinuhos bhannuhos yesko tesko kunchai madhye "
    "हो छ को का की मा लाई मलाई बाट सँग बारे र and रूपमा बुझिन्छ भनिन्छ "
    "दिनुहोस् चाहियो मात्रै मात्र विवरण बसेको परेको पर्छ पर्नु कुनचाहिँ हुनुको "
    "नम्बर दिनु देऊ भन्नु भन यो यसको त्यसको एउटा मध्ये छोटकरीमा पुरानो पहिले पहिलेको "
    "परम्परागत प्रतीकात्मक स्थिति",
}
_PHRASES = {
    "tell me about": "question",
    "बारेमा बताउनुहोस्": "question",
    "बारेमा बताइदिनुहोस्": "question",
    "केही बताइदिनुहोस्": "question",
    "barema bujhaidinus": "question",
    "barema bujhaidinuhos": "question",
    "birth time": "grammar",
    "unknown time": "grammar",
    "approximate time": "grammar",
    "जन्मसमय": "grammar",
    "जन्म समय": "grammar",
    "समय नखुलेको": "grammar",
    "janma samaya": "grammar",
    "chart house": "house",
    "zodiac sign": "sign",
    "राशि स्थिति": "dignity",
    "chart glossary": "grammar",
    "birth chart": "chart",
    "janma kundali nabhaye pani": "grammar",
    "without a birth chart": "grammar",
    "without a chart": "grammar",
    "without a saved chart": "grammar",
    "in a chart": "grammar",
    "chart terminology": "grammar",
    "समय नहुँदा पनि": "grammar",
    "nabhai": "grammar",
    "samanya rupma": "general",
    "chart selection": "chart",
    "select नगरी": "grammar",
    "kundali nachhani": "grammar",
    "कुण्डली नछानी": "grammar",
    "मैले": "chart",
    "हेर्न मिल्छ": "grammar",
    "bhanna milcha": "grammar",
}
_LEXICON = (
    {
        alias: (kind, value)
        for kind, aliases in (
            ("planet_name", _PLANETS),
            ("sign_name", _SIGNS),
            ("star_name", _NAKSHATRAS),
            ("dignity_name", _DIGNITIES),
            ("level", _LEVELS),
            ("number", _NUMBERS),
        )
        for alias, value in aliases.items()
    }
    | {(word,): (kind, word) for kind, words in _WORDS.items() for word in words.split()}
    | {tuple(phrase.split()): (kind, phrase) for phrase, kind in _PHRASES.items()}
)
_MAX_ALIAS_WIDTH = max(map(len, _LEXICON))
_LABEL_ALIASES = {
    "planet": _PLANETS,
    "body": _PLANETS,
    "lord": _PLANETS,
    "parent_lord": _PLANETS,
    "sign": _SIGNS,
    "dignity": _DIGNITIES,
    "nakshatra": _NAKSHATRAS,
    "house": _NUMBERS,
    "pada": _NUMBERS,
    "level": _LEVELS,
}
_LABEL_TOPICS = {
    "house_general": ("house",),
    "sign_general": ("sign",),
    "planet_in_house": ("house",),
    "planet_in_sign": ("sign",),
    "nakshatra": ("nakshatra",),
    "pada": ("nakshatra", "pada"),
    "dasha": ("dasha",),
}


@lru_cache(maxsize=256)
def concept_label_aliases(rule: Applicability) -> frozenset[tuple[str, ...]]:
    """Return spelling variants of the terms used to label this exact rule."""
    fields = rule.model_dump(exclude_none=True)
    names = {
        alias
        for field, aliases in _LABEL_ALIASES.items()
        if field in fields
        for alias, canonical in aliases.items()
        if canonical == str(fields[field])
    }
    for kind in _LABEL_TOPICS.get(rule.topic, ()):
        names.update((word,) for word in _WORDS[kind].split())
    if isinstance(rule, PlanetGeneral) and rule.association == "colour":
        names.update((term,) for term in ("colour", "color", "रङ", "रंग", "rang"))
    return frozenset(names)


_INFLECTED_KINDS = {
    "planet_name",
    "sign_name",
    "star_name",
    "dignity_name",
    "dignity",
    "level",
    "planet",
    "sign",
    "house",
    "nakshatra",
    "pada",
    "dasha",
    "chart",
    "current",
    "number",
    "general",
    "question",
}
_PARTICLES = ("मध्ये", "बारेमा", "बारे", "लाई", "बाट", "सँग", "को", "मा", "का", "की", "ले")
_ROMAN_PARTICLES = ("madhye", "sanga", "bata", "lai", "maa", "ko", "ma", "ka", "ki")
_SELECTION_QUALIFIER = re.compile(
    r"(?:^|[\s,])(?:if|when) (?:i|you) (?:haven['’]t|have not|didn['’]t|did not) "
    r"(?:picked|selected|chosen) (?:one|(?:a|the) (?:saved |birth )?chart)[?!.\s]*$"
)
_WH_CONTRACTION = re.compile(r"\b(what|where)['’]s\b")
_POSSESSIVE = re.compile(r"\b([a-z]+)['’]s\b")
_ORDINAL = re.compile(r"([1-9]|1[0-2])(st|nd|rd|th)")
_NE_ORDINAL_ENDINGS = {"औँ", "औं", "औ"}
_NE_ORDINAL = re.compile(r"(\d{1,2})(?:औँ|औं|औ)")
_PLACEMENT_QUESTIONS = frozenset(
    {"which", "where", "kun", "kaha", "kahan", "kata", "कुन", "कहाँ", "कता"}
)


def _latin_alias(word: str) -> str:
    if word.isascii():
        return word
    folded = "".join(char for char in normalize("NFD", word) if category(char) != "Mn")
    return folded if folded.isascii() and folded.isalpha() else word


def _lookup(words: tuple[str, ...]) -> tuple[str, str] | None:
    if match := _LEXICON.get(words):
        return match
    # Latin transliteration may carry diacritics. Devanagari marks remain significant.
    folded = tuple(map(_latin_alias, words))
    last = folded[-1]
    if folded != words and (match := _LEXICON.get(folded)) and match[0] in _INFLECTED_KINDS:
        return match
    for ending in (*_PARTICLES, *_ROMAN_PARTICLES):
        if last.endswith(ending):
            stem = last[: -len(ending)]
            match = _LEXICON.get((*folded[:-1], _latin_alias(stem)))
            if match is not None and match[0] in _INFLECTED_KINDS:
                return match
    return None


def _ordinal_or_number(word: str) -> str | None:
    if word.isdecimal() and len(word) <= 2 and 1 <= int(word) <= 12:
        return str(int(word))
    ordinal = _ORDINAL.fullmatch(word)
    if ordinal:
        number, suffix = ordinal.groups()
        if suffix == {"1": "st", "2": "nd", "3": "rd"}.get(number, "th"):
            return number
    nepali_ordinal = _NE_ORDINAL.fullmatch(word)
    if nepali_ordinal and 1 <= int(nepali_ordinal[1]) <= 12:
        return str(int(nepali_ordinal[1]))
    return None


def _known_possessive(match: re.Match[str]) -> str:
    word = match[1]
    return f"{word} of" if (word,) in _PLANETS or (word,) in _SIGNS else match[0]


def _parse(question: str) -> dict[str, set[str]] | None:
    if not 0 < len(question) <= 300:
        return None
    local = normalize("NFKC", question).casefold()
    if "@" in local or re.search(r"\d[.:/-]\d", local):
        return None
    local = _SELECTION_QUALIFIER.sub("", local)
    local = _WH_CONTRACTION.sub(r"\1 is", local)
    words = _words(_POSSESSIVE.sub(_known_possessive, local))
    result: dict[str, set[str]] = {}
    position = 0
    while position < len(words):
        word = words[position]
        if (
            word.isdecimal()
            and position + 1 < len(words)
            and words[position + 1] in _NE_ORDINAL_ENDINGS
        ):
            if ordinal_number := _ordinal_or_number(word + words[position + 1]):
                result.setdefault("number", set()).add(ordinal_number)
                position += 2
                continue
        for width in range(min(_MAX_ALIAS_WIDTH, len(words) - position), 0, -1):
            match = _lookup(tuple(words[position : position + width]))
            if match is not None:
                break
        else:
            number = _ordinal_or_number(word)
            if number is None:
                return None
            width, match = 1, ("number", number)
        kind, value = match
        result.setdefault(kind, set()).add(value)
        position += width
    return result


def _resolved(scope: Scope, **target: object) -> IntentResolution:
    return IntentResolution(
        "resolved",
        scope=scope,
        intent=EmbeddingQuery.model_validate({"targets": [target]}),
    )


def _chart_scoped(parsed: dict[str, set[str]]) -> bool:
    return bool({"chart", "current"} & parsed.keys()) or (
        len(parsed.get("planet_name", ())) == 1
        and bool(_PLACEMENT_QUESTIONS & parsed.get("question", set()))
        and bool({"house", "sign", "nakshatra", "pada", "dignity"} & parsed.keys())
        and "general" not in parsed
        and "ambiguous" not in parsed
    )


def question_options(question: str) -> QuestionOptions:
    """Identify which evidence to load without resolving meaning from unverified data."""
    parsed = _parse(question) or {}
    chart = _chart_scoped(parsed)
    return QuestionOptions(
        chart_scoped=chart,
        active_dasha=chart and len(parsed.get("level", ())) == 1,
        mode=(
            "interpretation"
            if not chart or "general" in parsed or "mean" in parsed.get("grammar", ())
            else "facts"
        ),
    )


_COLOUR = r"(?:colou?r|रङ|रंग|rang|ranga)"
_COLOUR_BODY = r"(?P<body>[^\s'’]+?)"
_COLOUR_FORMS = (
    rf"(?:what|which) {_COLOUR} is (?:traditionally )?(?:associated|linked) with "
    rf"(?:the )?{_COLOUR_BODY}",
    rf"(?:what|which) {_COLOUR} is (?:the )?{_COLOUR_BODY}",
    rf"(?:what|which) {_COLOUR} (?:represents|symboli[sz]es) (?:the )?{_COLOUR_BODY}",
    rf"(?:what is |explain |tell me )?(?:the )?(?:traditional )?{_COLOUR} "
    rf"(?:of|for|associated with) (?:the )?{_COLOUR_BODY}",
    rf"(?:what is |explain |tell me )?(?:the )?{_COLOUR_BODY}(?:'s|को| ko| को)? "
    rf"(?:traditional |परम्परागत |paramparagat )?{_COLOUR}(?: association)?"
    r"(?: के हो| कुन हो| ke ho| kun ho)?",
    rf"{_COLOUR_BODY}(?:सँग|संग| सँग| संग| sanga) (?:कुन|kun) {_COLOUR} "
    r"(?:जोडिएको छ|सम्बन्धित छ|jodiyeko cha|jodiyeko chha)",
)


def colour_planet(question: str) -> Planet | None:
    """A single explicit subject. Do not strip personal, remedy or outcome qualifiers."""
    if not 0 < len(question) <= 300:
        return None
    q = " ".join(normalize("NFKC", question).casefold().replace("’", "'").split()).rstrip("?.।")
    q = q.removeprefix("please ").replace("what's ", "what is ", 1)
    for pattern in _COLOUR_FORMS:
        if match := re.fullmatch(pattern, q):
            body = _PLANETS.get((match["body"],))
            if body:
                return _PLANET.validate_python(body)
    return None


def resolve_intent(
    question: str,
    evidence: AuthorizedEvidence = AuthorizedEvidence(),
) -> IntentResolution:
    if colour := colour_planet(question):
        return _resolved("general", topic="planet_general", planet=colour, association="colour")
    parsed = _parse(question)
    if not parsed:
        return IntentResolution("unsupported", "outside_supported_vocabulary")
    ambiguous = IntentResolution("ambiguous", "needs_single_concept_or_context")
    entity_kinds = ("planet_name", "sign_name", "star_name", "number", "level", "dignity_name")
    if "ambiguous" in parsed or any(len(parsed.get(kind, ())) > 1 for kind in entity_kinds):
        return ambiguous
    planet, sign, star, number, level, dignity = (
        next(iter(parsed.get(kind, ())), None) for kind in entity_kinds
    )
    scopes = set(parsed) & {"house", "sign", "nakshatra", "pada", "dasha"}
    if star:
        scopes.add("nakshatra")
    requires_dignity = "dignity" in parsed or dignity is not None
    if sign or requires_dignity:
        scopes.add("sign")
    if level:
        scopes.add("dasha")
    if "pada" in scopes:
        scopes.discard("nakshatra")
    if len(scopes) > 1:
        return ambiguous
    topic = next(iter(scopes), None)
    if number and topic not in {"house", "pada"}:
        return ambiguous
    if not _chart_scoped(parsed):
        if topic in {"dasha", "pada", "nakshatra"} or requires_dignity:
            return IntentResolution("unsupported", "requires_chart_context")
        if not {"general", "question"} & parsed.keys():
            return ambiguous
        if planet and topic is None:
            return _resolved("general", topic="planet_general", planet=planet)
        if sign and not planet:
            if sign == "Cancer" and "sign" not in parsed and "cancer" in _words(question):
                return ambiguous
            return _resolved("general", topic="sign_general", sign=sign)
        if topic == "house" and number and not planet:
            return _resolved("general", topic="house_general", house=int(number))
        return ambiguous

    unavailable = IntentResolution("unsupported", "authorized_evidence_unavailable")
    mismatch = IntentResolution("unsupported", "assertion_not_supported_by_chart")
    if topic == "dasha":
        if level is None:
            return ambiguous
        if "current" in parsed and not evidence.current_dasha_lookup:
            return unavailable
        active = [
            item
            for item in evidence.dashas
            if item.level == level
            and item.evaluation == evidence.evaluation
            and item.evaluation.instant.utcoffset() is not None
        ]
        if len(active) != 1:
            return unavailable
        dasha = active[0]
        if planet and planet != dasha.lord:
            return mismatch
        return _resolved(
            "chart",
            topic="dasha",
            method=dasha.method,
            level=dasha.level,
            lord=dasha.lord,
            parent_lord=dasha.parent_lord,
        )
    if topic is None or planet is None or (topic == "pada" and number and int(number) > 4):
        return ambiguous
    placements = [
        fact
        for fact in evidence.placements
        if fact.planet == planet and fact.certainty != "uncertain"
    ]
    if len(placements) != 1:
        return unavailable
    fact = placements[0]
    if topic == "house" and fact.house is not None:
        if number and int(number) != fact.house:
            return mismatch
        return _resolved("chart", topic="planet_in_house", planet=planet, house=fact.house)
    if topic == "sign" and fact.sign is not None:
        if sign and sign != fact.sign:
            return mismatch
        if requires_dignity:
            if fact.dignity is None:
                return unavailable
            if dignity and dignity != fact.dignity:
                return mismatch
            return _resolved(
                "chart", topic="planet_in_sign", planet=planet, sign=fact.sign, dignity=fact.dignity
            )
        return _resolved("chart", topic="planet_in_sign", planet=planet, sign=fact.sign)
    if topic in {"nakshatra", "pada"} and fact.nakshatra in NAKSHATRA_NAMES:
        if star and star != fact.nakshatra:
            return mismatch
        if topic == "nakshatra":
            return _resolved("chart", topic=topic, body=planet, nakshatra=fact.nakshatra)
        if fact.pada is not None:
            if number and int(number) != fact.pada:
                return mismatch
            return _resolved(
                "chart", topic="pada", body=planet, nakshatra=fact.nakshatra, pada=fact.pada
            )
    return unavailable


def general_question(target: PlanetGeneral | SignGeneral | HouseGeneral) -> str:
    """Form an unambiguous prompt for an already typed public general concept."""
    if isinstance(target, PlanetGeneral):
        if target.association == "colour":
            return f"What colour is associated with {target.planet}?"
        return f"What is {target.planet}?"
    if isinstance(target, SignGeneral):
        return f"What is the {target.sign} sign?"
    return f"What is house {target.house}?"


def general_continuation(previous: str, fragment: str) -> str | None:
    """Carry general scope across a conjunction only to one explicit same-kind name."""
    parsed = _parse(fragment)
    if not parsed or len(parsed) != 1:
        return None
    kind, names = next(iter(parsed.items()))
    if kind not in {"planet_name", "sign_name"} or len(names) != 1:
        return None
    intent = resolve_intent(previous)
    if intent.scope != "general" or intent.intent is None:
        return None
    target = intent.intent.targets[0]
    name = next(iter(names))
    if isinstance(target, PlanetGeneral) and kind == "planet_name":
        return general_question(
            PlanetGeneral(
                topic="planet_general",
                planet=_PLANET.validate_python(name),
                association=target.association,
            )
        )
    if isinstance(target, SignGeneral) and kind == "sign_name":
        return general_question(SignGeneral(topic="sign_general", sign=_SIGN.validate_python(name)))
    return None


def canonical_keyword_text(intent: EmbeddingQuery) -> str:
    return " ".join(
        str(value)
        for target in intent.targets
        for field, value in target.model_dump(exclude_none=True).items()
        if field not in {"topic", "method"}
    )


def intent_search(
    intent: EmbeddingQuery,
    evidence: AuthorizedEvidence,
    *,
    query: str,
    languages: tuple[Language, ...] = ("en", "ne"),
    limit: int = 5,
) -> Search:
    topics: tuple[Topic, ...] = tuple(dict.fromkeys(target.topic for target in intent.targets))
    return Search(
        query=query,
        topics=topics,
        languages=languages,
        targets=intent.targets,
        placements=evidence.placements,
        dashas=evidence.dashas,
        evaluation=evidence.evaluation,
        limit=limit,
    )

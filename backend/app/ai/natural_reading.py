"""Whole-question aliases for the synthetic Assistant. No keyword or substring routing."""

import re
from unicodedata import normalize

from app.ai.intent import _PLANETS
from app.ai.overview_scope import Topic
from app.ai.tool_scope import _BODY, _FIELDS, LEVELS, Scope, natal, operation

_SUBJECTS = {
    "career": "career|career path|professional life|profession|work life|"
    "करियर|क्यारियर|पेसा|पेशा|व्यावसायिक जीवन|kariyar|pesha",
    "education": "education|studies|academic life|शिक्षा|पढाइ|पढाई|padhai|shiksha",
    "relationships": "relationships|relationship|love life|सम्बन्ध|प्रेम सम्बन्ध|sambandha|sambandh",
    "birth": "birth chart|natal chart|chart|kundali|janma kundali|कुण्डली|जन्मकुण्डली|जन्म कुण्डली",
    "placements": "planetary placements|planet placements|graha sthiti|ग्रहस्थिति|ग्रहहरूको स्थिति",
}
_SUBJECT = "(" + "|".join(_SUBJECTS.values()) + ")"
_FRAMES = (
    rf"how (?:is|are) my {_SUBJECT}(?: looking)?",
    rf"how does my {_SUBJECT} look",
    rf"(?:tell me about|explain|describe|summari[sz]e|show me|give me an overview of) "
    rf"my {_SUBJECT}",
    rf"what does my (?:birth chart|natal chart|chart|kundali) "
    rf"(?:say|show|suggest|tell me) about (?:my )?{_SUBJECT}",
    rf"(?:मेरो|mero|my) {_SUBJECT} (?:कस्तो छ|कस्ती छ|कस्ता छन्|kast[oai] (?:chha|cha|chan))",
    rf"मेरो {_SUBJECT}(?:को बारेमा|बारे| बारेमा) (?:बताउनुहोस्|भन्नुहोस्|बुझाउनुहोस्|केही भन न)",
    rf"mero {_SUBJECT} (?:ko barema|barema|bare) (?:bhannus|bataunu|bataunus|bhannu)",
    rf"मेरो (?:कुण्डली|जन्मकुण्डली)ले (?:मेरो )?{_SUBJECT}बारे के भन्छ",
    rf"mero kundali le (?:mero )?{_SUBJECT} bare ke bhancha",
)


def natural_reading(question: str) -> Topic | Scope | None:
    q = " ".join(normalize("NFKC", question).casefold().replace("’", "'").split()).rstrip("?.।")
    q = q.removeprefix("please ").removesuffix(" please")
    # As with "birth nakshatra and pada", the Pada result includes the Moon’s star.
    if re.fullmatch(
        r"(?:(?:what is|what are|show me) )?my nakshatra and pada"
        r"|मेरो नक्षत्र र चरण(?: के हो)?|mero nakshatra ra pada(?: ke ho)?",
        q,
    ):
        return Scope((natal("Moon", "pada"),))
    for frame in _FRAMES:
        if match := re.fullmatch(frame, q):
            for kind, aliases in _SUBJECTS.items():
                if match[1] in aliases.split("|"):
                    return Topic.model_validate({"kind": kind})
    if re.fullmatch(
        r"(?:give me|can i get) (?:a|an) (?:general )?(?:birth chart|kundali|natal chart) "
        r"(?:overview|reading)",
        q,
    ):
        return Topic(kind="birth")
    for level, label in LEVELS.items():
        alias = {"MD": "महादशा", "AD": "अन्तर्दशा", "PD": "प्रत्यन्तर्दशा"}[level]
        period = f"(?:{label.lower()}|{alias})"
        if re.fullmatch(
            rf"(?:what is my (?:current )?{period}|which {period} am i in|"
            rf"(?:ahile |अहिले )?(?:mero|मेरो) (?:kun|कुन) {period} "
            r"(?:chalirako cha|chaliraheko cha|चलिरहेको छ|चल्दै छ))",
            q,
        ):
            return Scope((operation("get_active_dasha", level=level),))
        if re.fullmatch(
            rf"(?:when does my {period} end|mero (?:ahileko )?{period} kahile sakincha|"
            rf"मेरो {period} कहिले सकिन्छ)",
            q,
        ):
            return Scope((operation("get_dasha_timeline", level=level),))
    fields = {**_FIELDS, "ghar": "house", "घर": "house", "rasi": "sign", "bhaw": "house"}
    field = "(" + "|".join(fields) + ")"
    placement = rf"(?:my|मेरो|mero) {_BODY}(?:'s|को| ko)? {field}"
    for pattern, interpret in (
        (rf"what does {placement} mean", True),
        (rf"{placement}(?:को अर्थ के हो| ko artha ke ho| को अर्थ के हो)", True),
        (rf"(?:what is|show me|tell me) {placement}", False),
        (rf"{placement} (?:के हो|ke ho)", False),
        (
            rf"(?:मेरो|mero) {_BODY} (?:kun|कुन) {field}(?:मा| मा| ma) (?:छ|cha|chha|पर्छ|parcha)",
            False,
        ),
    ):
        if q and (m := re.fullmatch(pattern, q)) and fields[m[2]] != "dignity":
            return Scope((natal(_PLANETS[(m[1],)], fields[m[2]], interpret),))
    return None

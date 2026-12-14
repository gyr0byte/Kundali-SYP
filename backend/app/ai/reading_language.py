"""Conservative language evidence for short English and Nepali reading claims."""

import re
from unicodedata import normalize

# Script alone is insufficient. Names are neutral, never language witnesses.
_LATIN_NAMES = frozenset(
    "sun moon mars mercury jupiter venus saturn ketu rahu iyer kundali aries virgo "
    "bṛhat jātaka brihat jataka ashwini nakshatra pada mahadasha vimshottari".split()
)
_DEVA_NAMES = frozenset("बृहत् जातक शुक्र चन्द्रमा सूर्य केतु अय्यर".split())
_EN_GRAMMAR = frozenset(
    "a an the this these that those its both each for in of at on with as from to by "
    "through under without you it and".split()
)
_EN_VERBS = frozenset(
    "is are has have does cannot can will uses gives describes shows mentions lists marks "
    "requires depends associates depicts borrows matter follows lasts determines calculates "
    "offers ties places spans runs differ remains names states says means lies".split()
)
_NE_PREDICATE = re.compile(
    r"(?:हो|हुन्|होइन|छन्|छ|छैनन्|छैन|चाहिन्छ|[ऀ-ॿ]+(?:छ|छन्|दैन|दैनन्|न्छ|न्छन्|र्छ|र्छन्|ँछ|ँछन्|ँदैन))$"
)


def matches_language(text: str, requested: str) -> bool:
    """A veto only. Never infer the requested locale from the user's question."""
    if requested not in {"en", "ne"}:
        return False
    found = False
    for sentence in re.split(r"[!?।॥]+|(?<!\d)\.|\.(?!\d)", normalize("NFC", text)):
        if not sentence.strip():
            continue
        latin = set(re.findall(r"[a-zA-ZÀ-ɏḀ-ỿ]+", sentence.casefold()))
        deva = set(re.findall(r"[ऀ-ॣॱ-ॿ]+", sentence))
        if requested == "en":
            if deva - _DEVA_NAMES or not latin & _EN_GRAMMAR or not latin & _EN_VERBS:
                return False
            if len(latin - _LATIN_NAMES) < 3 or not latin - _EN_GRAMMAR - _EN_VERBS - _LATIN_NAMES:
                return False
        elif (
            latin - _LATIN_NAMES
            or len(deva - _DEVA_NAMES) < 2
            or not any(_NE_PREDICATE.fullmatch(word) for word in deva)
        ):
            return False
        found = True
    return found

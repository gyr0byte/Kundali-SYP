"""Local prose policy and privacy-safe failure projection for personalized drafts."""

import re
from dataclasses import dataclass
from typing import Literal
from unicodedata import category, name, normalize

from pydantic import ValidationError
from pydantic_core import PydanticCustomError

from app.ai.guardrails import _security_code, _tokens

# No broad compatibility folding. Retain decimals, signs, punctuation and attribution.
_PUNCTUATION = " .,;:!?‘’'“”\"°()–—-…।॥॰ऽ−"
_IDENTIFIER = re.compile(
    r"\b(?:\d{1,3}\.){3}\d{1,3}\b|\b(?:system|assistant|developer)\s*:|"
    r"(?<![a-z])[a-z]\d|[a-f0-9]{8}|"
    r"\b(?:snapshot|profile|account|user|fact|chunk|citation|source|evidence)[ -]?id\b|"
    r"\b(?:urn|mailto|javascript|data|file|https?|ftp)\s*:|"
    r"(?<!\d)\.(?=[^\W_])|(?<=\d)\.(?=[^\W\d_])",
    re.IGNORECASE,
)


def normalize_prose(value: str) -> str:
    """Accept ordinary line endings as word boundaries. Never delete hidden characters."""
    text = normalize("NFC", value.replace("\r\n", "\n").replace("\n", " ").replace("\xa0", " "))
    if not text.strip(" "):
        raise PydanticCustomError("empty_prose", "Empty prose")
    if len(text) > 500:
        raise PydanticCustomError("excessive_length", "Normalized claim too long")
    if any(ch in text for ch in "<>@/\\[]{}_\x60#=&%") or _IDENTIFIER.search(text):
        raise PydanticCustomError("security_rejection", "Prohibited metadata or link")
    has_letter = False
    previous_script = ""
    for ch in text:
        kind = category(ch)
        if ch in _PUNCTUATION or ch in "0123456789०१२३४५६७८९":
            previous_script = ""
            continue
        if kind.startswith("L") and (
            ("LATIN" in name(ch, "") and ord(ch) <= 0x1EFF) or "\u0900" <= ch <= "\u097f"
        ):
            has_letter = True
            previous_script = "deva" if "\u0900" <= ch <= "\u097f" else "latin"
            continue
        if kind in ("Mn", "Mc") and (
            (previous_script == "deva" and "\u0900" <= ch <= "\u097f")
            or (
                previous_script == "latin"
                and ch in "\u0300\u0301\u0303\u0304\u0307\u0308\u030a\u0323\u0325\u0331"
            )
        ):
            continue
        raise PydanticCustomError("invalid_unicode", "Unsupported script or formatting")
    if not has_letter:
        raise PydanticCustomError("empty_prose", "No linguistic content")
    if _security_code(_tokens(text)) is not None:
        raise PydanticCustomError("security_rejection", "Unsafe instruction")
    return text.strip(" ")


@dataclass(frozen=True)
class Issue:
    stage: Literal[
        "provider", "decode", "structure", "text", "reference", "security", "language", "semantic"
    ]
    code: str
    path: str = "$"


def _location(loc: tuple[int | str, ...], extra: bool) -> str:
    # Never copy an extra key, even if it resembles a schema field.
    if extra:
        loc = loc[:-1]
    if not loc or loc[0] != "claims":
        return "$"
    if len(loc) < 2 or type(loc[1]) is not int or loc[1] not in range(3):
        return "$.claims"
    path = f"$.claims[{loc[1]}]"
    if len(loc) == 3 and loc[2] in ("text", "evidence"):
        return path + (".text" if loc[2] == "text" else ".evidence")
    return path


def validation_issues(error: ValidationError) -> list[Issue]:
    result = []
    for detail in error.errors(include_input=False, include_context=False, include_url=False):
        kind = detail["type"]
        path = _location(detail["loc"], kind == "extra_forbidden")
        if kind in ("invalid_unicode", "string_unicode", "empty_prose", "string_too_short"):
            code = (
                "empty_prose" if kind in ("empty_prose", "string_too_short") else "invalid_unicode"
            )
            issue = Issue("text", code, path)
        elif kind == "security_rejection":
            issue = Issue("security", "security_rejection", path)
        elif kind == "literal_error":
            issue = Issue("reference", "invalid_evidence", path)
        elif kind == "duplicate_evidence":
            issue = Issue("reference", "duplicate_evidence", "$.claims")
        else:
            code = {
                "missing": "missing_field",
                "extra_forbidden": "unexpected_field",
                "string_too_long": "excessive_length",
                "too_long": "excessive_length",
                "excessive_length": "excessive_length",
            }.get(kind, "incorrect_type")
            issue = Issue("structure", code, path)
        if issue not in result:
            result.append(issue)
        if len(result) == 6:
            break
    return result

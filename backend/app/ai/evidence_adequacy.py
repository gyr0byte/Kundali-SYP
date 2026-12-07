"""Recognize complete reference-only passages at the interpretation boundary."""

from unicodedata import normalize

from app.ai.intent import concept_label_aliases
from app.knowledge.chunking import Applicability
from app.knowledge.retrieval import keyword_words

_INDEX_MARKERS = frozenset({"index", "अनुक्रमणिका", "सूचीपत्र"})
_LABEL_CONNECTORS = frozenset({"the", "in", "of", "मा", "को", "का", "की"})
_PAGE_MARKERS = frozenset({"p", "pp", "page", "pages", "पृष्ठ"})


def is_reference_only(content: str, rule: Applicability) -> bool:
    """Recognize labels and index entries without judging the meaning of prose."""
    normalized = normalize("NFKC", content).casefold().strip()
    prefix, sep, remainder = normalized.partition(":")
    index = bool(sep and prefix.strip() in _INDEX_MARKERS)
    words = keyword_words(remainder if index else normalized)
    if all(word.isdecimal() for word in words):
        return True

    aliases = concept_label_aliases(rule)
    width = max(map(len, aliases), default=0)
    connectors = _LABEL_CONNECTORS | _PAGE_MARKERS if index else _LABEL_CONNECTORS
    start = 0
    while start < len(words):
        word = words[start]
        if word in connectors or (index and word.isdecimal()):
            start += 1
            continue
        for size in range(min(width, len(words) - start), 0, -1):
            # Convert digit spelling only for typed numeric labels. Preserve original text.
            term = tuple(
                str(int(token)) if token.isdecimal() and len(token) <= 2 else token
                for token in words[start : start + size]
            )
            if term in aliases:
                start += size
                break
        else:
            return False
    return True

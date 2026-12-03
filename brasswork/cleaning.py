"""Tidy up typed text so that disguised or messy values can be compared."""

import re
import unicodedata
from datetime import date

# Characters that take up no space on screen but are not in Unicode's "format" (Cf) group.
OTHER_INVISIBLE = {"͏", "ᅟ", "ᅠ", "឴", "឵", "ㅤ", "ﾠ"}


def is_invisible(character: str) -> bool:
    code = ord(character)
    return (
        unicodedata.category(character) == "Cf"  # zero-width spaces and joiners, direction marks
        or character in OTHER_INVISIBLE
        or 0xFE00 <= code <= 0xFE0F  # variation selectors
        or 0xE0100 <= code <= 0xE01EF
    )


def is_hidden_control(character: str) -> bool:
    """Control characters other than tabs and line breaks, which are spacing."""
    return unicodedata.category(character) == "Cc" and not character.isspace()


def clean_text(value: object) -> str:
    """Drop invisible characters, normalise, ignore capitals and collapse spacing.

    Anything that is not text counts as blank.
    """
    if not isinstance(value, str):
        return ""
    value = "".join(c for c in value if not is_invisible(c) and not is_hidden_control(c))
    # Normalise after removing, so that a letter and its accent can join up again.
    value = unicodedata.normalize("NFKC", value)
    return " ".join(value.casefold().split())


def comparable(text: str) -> str:
    """clean_text, with typed curly apostrophes made plain, ready to search for words."""
    return clean_text(text).replace("\u2019", "'")


def words(pattern: str) -> re.Pattern:
    """A pattern that only matches whole words."""
    return re.compile(rf"\b(?:{pattern})\b")


# After ".", "!", "?" or "]" (but not "e.g." or "i.e."), after the full stops of other scripts,
# and at line breaks, unless the next line carries on with a small letter.
SENTENCE_END = re.compile(
    r"(?<=[.!?\]])(?<!e\.g\.)(?<!i\.e\.)\s+|(?<=[।。！？])|[\r\n]+(?![\r\na-z])"
)


def split_sentences(text: str) -> list[str]:
    """The sentences and lines of a text, each exactly as typed, so that it can be quoted."""
    return [piece.strip() for piece in SENTENCE_END.split(text) if piece.strip()]


def read_date(value: object) -> date | None:
    """A typed date such as 2026-03-17, or None if it is not a real date."""
    try:
        return date.fromisoformat(clean_text(value))
    except ValueError:
        return None

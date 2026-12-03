"""Tidy up typed text so that disguised or messy values can be compared."""

import unicodedata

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

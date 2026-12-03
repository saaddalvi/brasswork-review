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


def clean_text(value: object) -> str:
    """Normalise, drop invisible characters, ignore capitals and collapse spacing.

    Anything that is not text counts as blank.
    """
    if not isinstance(value, str):
        return ""
    value = unicodedata.normalize("NFKC", value)
    value = "".join(character for character in value if not is_invisible(character))
    return " ".join(value.casefold().split())

"""Find which tags a sentence points to, by looking for words, leaving out what is not wanted."""

import re

from brasswork.cleaning import clean_text


def words(pattern: str) -> re.Pattern:
    """A pattern that only matches whole words."""
    return re.compile(rf"\b(?:{pattern})\b")


# The allowed tags, in the order of the data dictionary, and the words that point to each.
TAG_WORDS = {
    "woodworking": words(
        r"wood|wooden|woodwork\w*|woodshop|woodturning|carpent\w+|joinery|furniture|timber|plywood"
        r"|shelf|shelves|bookshel\w+|workbench\w*|birdhouse\w*|whittl\w+"
    ),
    "electronics": words(
        r"electronics|electronic (?:kit|circuit|project|component)s?|solder\w*|arduino\w*"
        r"|raspberry pi|circuit\w*|microcontroller\w*|multimeter\w*|pcbs?|radios?|battery tester"
        r"|leds|led (?:lamp|light|strip|matrix|sign)\w*"
    ),
    "3d_printing": words(r"3-?d[ -]?print\w*|printers?|printing|print (?:them|it)"),
    "laser_cutting": words(r"laser\w*|engrav\w+"),
    "textiles": words(
        r"textiles?|sew(?:s|n|ed|ing)?|knit\w*|embroider\w+|quilt\w*|crochet\w*|weav\w+"
        r"|dressmak\w+|pattern cutting|fabrics?|garments?|clothes|costumes?|tote bags?"
    ),
    "metalwork": words(
        r"metal|metalwork\w*|steel|weld\w*|brazing|blacksmith\w*|forging|machinist"
        r"|fabrication shop|knife|knives|barbecue grill"
    ),
    "software": words(r"software|programm(?:er|ing)|coding|code|python|javascript"),
    "repair": words(r"repair\w*|fix(?:es|ed|ing)?|mend\w*|broken"),
}

# Phrases that hold one of the words above but mean something else.
OTHER_MEANINGS = words(
    r"(?:laser|inkjet|paper|photo|screen|block|lino|fabric)[ -]print(?:ers?|ing)"
    r"|heavy metal|(?:cad|3-?d) software|(?:dress|post) ?code"
)

# Where one statement ends and another begins, so that "not" does not carry over.
CLAUSE_BREAK = re.compile(
    r";|\bbut\b|\bso\b|\bthough\b|\bhowever\b|\byet\b|\binstead\b(?! of)"
    r"|\band (?=i\b)|,\s*(?=(?:and )?(?:i|we|what)\b)"
)
# Words after one of these, in the same clause, are not wanted.
NOT_WANTED = words(
    r"(?:don'?t|do not|doesn'?t|won'?t|wouldn'?t|not|never) (?:really |ever |actually )?"
    r"(?:want|wanna|like|enjoy|need|plan|care|do|be doing)"
    r"|not (?:interested|keen|looking|into|here for)|no (?:interest|desire|wish)"
    r"|rather not|rather than|instead of|except|avoid\w*|hate\w*|dislike\w*"
    r"|stay(?:ing)? away from|sick of|tired of|done with"
)
# "no welding", "never welded", "not into any welding".
JUST_BEFORE = re.compile(r"\b(?:no|not|never) (?:(?:any|more|the|a|doing) )?$")
LOOK_BACK = 20  # characters; enough for the longest of the phrases above
# The whole clause is not wanted: "woodwork is not for me".
NOT_FOR_ME = words(r"not (?:for me|my thing)|isn'?t (?:for me|my thing)")
# "Software is my day job, so here I only want to weld": what came before is set aside.
ONLY_THIS = words(r"here i only|i only want|only want to|only interested in|only here (?:to|for)")


def find_tags(sentence: str) -> list[str]:
    """The tags the sentence points to, in the order of the allowed list."""
    text = clean_text(sentence).replace("’", "'").replace("anything but", "except")
    clauses = CLAUSE_BREAK.split(text)
    for index, clause in enumerate(clauses):
        if ONLY_THIS.search(clause):
            clauses = clauses[index:]
            break

    found = set()
    for clause in clauses:
        if NOT_FOR_ME.search(clause):
            continue
        clause = OTHER_MEANINGS.sub(" ", clause)
        not_wanted = NOT_WANTED.search(clause)
        wanted_up_to = not_wanted.start() if not_wanted else len(clause)
        for tag, pattern in TAG_WORDS.items():
            for match in pattern.finditer(clause):
                near = max(0, match.start() - LOOK_BACK)  # searching further back is slow on long text
                if match.start() < wanted_up_to and not JUST_BEFORE.search(clause, near, match.start()):
                    found.add(tag)
    return [tag for tag in TAG_WORDS if tag in found]

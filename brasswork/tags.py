"""Find which tags a sentence points to, by looking for words, leaving out what is not wanted."""

import re

from brasswork.cleaning import comparable, words


# The allowed tags, in the order of the data dictionary, and the words that point to each.
TAG_WORDS = {
    "woodworking": words(
        r"wood|wooden|woodwork\w*|woodshop|woodturning|carpent\w+|joinery|furniture|timber|plywood"
        r"|shelf|shelves|bookshel\w+|workbench\w*|birdhouse\w*|whittl\w+"
    ),
    "electronics": words(
        r"electronics|electronic (?:kit|circuit|project|component)s?|solder\w*|arduino\w*"
        r"|raspberry pi|circuit\w*|microcontroller\w*|multimeter\w*|pcbs?|radios?"
        r"|leds|led (?:lamp|light|strip|matrix|sign)\w*"
    ),
    "3d_printing": words(r"3-?d[ -]?print\w*|printers?|printing|print (?:them|it)"),
    "laser_cutting": words(r"laser\w*|engrav\w+"),
    "textiles": words(
        r"textiles?|sew(?:s|n|ed|ing)?|knit\w*|embroider\w+|quilt\w*|crochet\w*|weav\w+"
        r"|dressmak\w+|fabrics?|garments?|clothes|costumes?|tote bags?"
    ),
    "metalwork": words(
        r"metal|metalwork\w*|steel|weld\w*|brazing|blacksmith\w*|forging|machinist"
        r"|metal fabrication|fabrication (?:shop|work)|knife|knives"
    ),
    "software": words(r"software|programm(?:er|ing)|coding|code|python|javascript"),
    "repair": words(r"repair\w*|fix(?:es|ed|ing)?|mend\w*|broken"),
}

# What each tag covers, in the words given to a model. Keep it in step with TAG_WORDS.
TAG_MEANINGS = {
    "woodworking": "making things from wood",
    "electronics": "circuits, soldering, electronic components",
    "3d_printing": "using a 3D printer",
    "laser_cutting": "cutting or engraving with a laser",
    "textiles": "sewing, knitting and other work with cloth or yarn",
    "metalwork": "welding, forging, machining and other work with metal",
    "software": "writing computer programs",
    "repair": "mending or fixing things of any kind, whatever the thing is",
}

# Phrases that hold one of the words above, or of the phrases below, but mean something else.
OTHER_MEANINGS = words(
    r"(?:laser|inkjet|paper|photo|screen|block|lino|fabric)[ -]print(?:ers?|ing)"
    r"|heavy metal|(?:cad|3-?d) software|(?:dress|post) ?code"
    r"|broken english|english is broken|fixed (?:shift|hours|term|price|income)"
    r"|never (?:get |got )?(?:tired|sick) of"
)

# Where one statement ends and another begins, so that "not" does not carry over.
CLAUSE_BREAK = re.compile(
    r";|\bbut\b|\bso\b|\bthough\b|\bhowever\b|\byet\b|\binstead\b(?! of)"
    r"|\band (?=i\b)|,\s*(?=(?:and )?(?:i|we|what)\b)"
)
# Words after one of these, in the same clause, are not wanted. "Instead of buying shelves"
# and the like are left alone: it is the buying that is not wanted.
NOT_WANTED = words(
    r"(?:(?:don'?t|do not|doesn'?t|won'?t|wouldn'?t|not|never) (?:really |ever |actually )?"
    r"(?:want|wanna|like|enjoy|plan|care|do|be doing)"
    r"|not (?:interested|keen|looking|into|here for|a fan of)|no (?:interest|desire|wish|plans?)"
    r"|can'?t stand|cannot stand|rather not|rather than|instead of|except|avoid\w*|hate\w*|dislike\w*"
    r"|stay(?:ing)? away from|sick of|tired of)(?! (?:buy|throw|bin|pay)\w*)"
)
# "no welding", "never welded", "not into any welding".
JUST_BEFORE = re.compile(r"\b(?:no|not|never) (?:(?:any|more|the|a|doing) )?$")
LOOK_BACK = 20  # characters; enough for the longest of the phrases above
# The whole clause is not wanted: "woodwork is not for me".
NOT_FOR_ME = words(r"not (?:for me|my thing)|isn'?t (?:for me|my thing)")
# "In the evenings I only want to weld": if what follows has a tag, earlier ones are set aside.
ONLY_THIS = words(r"only want to|only interested in|only here (?:to|for)")


def find_tags(sentence: str) -> list[str]:
    """The tags the sentence points to, in the order of the allowed list."""
    text = comparable(sentence).replace("anything but", "except")
    found: set[str] = set()
    for clause in CLAUSE_BREAK.split(text):
        wanted = wanted_tags(clause)
        if wanted and ONLY_THIS.search(clause):
            found = wanted
        else:
            found |= wanted
    return [tag for tag in TAG_WORDS if tag in found]


def wanted_tags(clause: str) -> set[str]:
    """The tags one clause points to, leaving out what it says is not wanted."""
    if NOT_FOR_ME.search(clause):
        return set()
    clause = OTHER_MEANINGS.sub(" ", clause)
    not_wanted = NOT_WANTED.search(clause)
    wanted_up_to = not_wanted.start() if not_wanted else len(clause)
    found = set()
    for tag, pattern in TAG_WORDS.items():
        for match in pattern.finditer(clause):
            near = max(0, match.start() - LOOK_BACK)  # searching further back is slow on long text
            if match.start() < wanted_up_to and not JUST_BEFORE.search(clause, near, match.start()):
                found.add(tag)
    return found

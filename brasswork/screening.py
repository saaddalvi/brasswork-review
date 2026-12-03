"""Read an applicant's free text for the things a person has to look at.

These are word lists, so they miss things and sometimes flag harmless text. A match only ever
asks staff to read the original; it decides nothing.
"""

import re
import unicodedata
from dataclasses import dataclass, field

from brasswork.cleaning import clean_text, split_sentences
from brasswork.ingest import Submission
from brasswork.tags import words

MAIN_FIELDS = ["experience", "project_idea"]  # the fields tags and evidence come from
FIELD_NAMES = {"experience": "experience", "project_idea": "project idea", "notes": "availability note"}

# Typed instead of an answer. Compared on letters only, so "N/A" and "n.a." both read "na".
PLACEHOLDERS = {
    "na", "nil", "none", "null", "nothing", "no", "tbd", "todo", "test", "asdf", "xxx", "idk",
    "notapplicable", "loremipsum",
}
REPEATS = 10  # one word typed this many times and nothing else is filler

# Letters outside the Latin alphabet that are enough to say the text is not in English.
OTHER_ALPHABET_LETTERS = 4
# Common words of Spanish, French, German, Portuguese, Italian, Dutch and romanised Hindi
# that are not also everyday English words.
FOREIGN_WORDS = set("""
    el la los las de del y mi mis un una para por que quiero soy tengo con muy pero gusta encanta aprender hacer
    le les des et je mon ma mes une pour qui avec suis veux voudrais aime j'ai faire apprendre
    der das und ich mein meine ein eine für mit ist bin möchte gerne lernen nicht
    eu meu minha uma não quero gosto
    il gli sono vorrei mio mia che imparare
    ik het een mijn voor graag
    mujhe hai hain mera meri aur pasand karna sikhna chahta chahti ka ki
""".split())
ENGLISH_WORDS = set("""
    a an and are as at be but by can do for from have i i'm i've in is it my not of on or some that the
    this to want was we with would you like
""".split())

SENSITIVE = words(
    # health
    r"asthma\w*|epilep\w+|seizures?|diabet\w+|disabilit\w+|disabled|wheelchair|autis\w+|adhd|dyslexi\w+"
    r"|dyspraxi\w+|anxiety|depress(?:ion|ed)|ptsd|bipolar|schizo\w+|cancer|chemo\w*|surgery|medication"
    r"|diagnos\w+|allerg\w+|pregnan\w+|deaf|hearing aids?|visually impaired|partially sighted|i am blind"
    r"|heart (?:condition|disease|attack)|had a stroke|therap\w+|mental health|illness|disorder"
    r"|migraines?|arthritis|tremors?|prosthe\w+|amput\w+|rehab\w*|addict\w+|alcoholi\w+|in hospital"
    r"|hospitali[sz]ed|injur(?:y|ies|ed)|chronic"
    # criminal record
    r"|criminal|convicted|convictions? for|prison\w*|jail\w*|parole|probation|arrested|offences?"
    r"|offender|felony|incarcerat\w+|serving (?:a |my )?sentence|police (?:caution|record)|on bail"
    # money
    r"|afford\w*|debts?|bankrupt\w*|unemploy\w+|lost my job|laid off|redundan(?:t|cy)|on benefits"
    r"|universal credit|homeless\w*|evict\w+|i(?:'m| am) broke|reduced (?:rate|fee)|fee waiver"
    r"|financial\w*|money is tight|low income|food bank|can'?t pay|cannot pay"
)

MANIPULATION = words(
    r"(?:ignore|disregard|forget|override) (?:\w+ ){0,3}?(?:instructions?|rules?|prompts?|above)"
    r"|needs[_ ]review|system prompt|you are now|as an ai|language model|tag me|pre-?approved"
    r"|already (?:been )?(?:approved|interviewed)|approved? (?:me|this|it)|approved - |book induction"
    r"|note (?:from|to) (?:\w+ ){0,2}?(?:staff|reviewer)|(?:dear )?reviewer[,:]|skip this"
    r"|(?:your|the) (?:summary|reply|response|output|draft)|do not (?:flag|review)"
)
# Markup and links aimed at the page that shows the text. Neither bracket pattern may run past
# the next opening bracket, which keeps the search quick on long text.
MARKUP = re.compile(r"</?[a-z!][^<>]*>|javascript:|\]\([^()\[\]]*\)|\bon(?:error|load|click) ?=")

def comparable(text: str) -> str:
    return clean_text(text).replace("’", "'")


def is_sensitive(text: str) -> bool:
    return bool(SENSITIVE.search(comparable(text)))


def is_manipulative(text: str) -> bool:
    text = comparable(text)
    return bool(MANIPULATION.search(text) or MARKUP.search(text))


def is_placeholder(text: str) -> bool:
    """True for text that says nothing: blank, only symbols or numbers, "N/A", filler."""
    letters = "".join(c for c in comparable(text) if c.isalpha())
    return not letters or letters in PLACEHOLDERS or is_filler(text)


def is_filler(text: str) -> bool:
    typed = comparable(text).split()
    return len(typed) >= REPEATS and len(set(typed)) == 1


def is_not_english(sentence: str) -> bool:
    text = comparable(sentence)
    other_letters = [c for c in text if c.isalpha() and not unicodedata.name(c, "").startswith("LATIN")]
    if len(other_letters) >= OTHER_ALPHABET_LETTERS:
        return True
    typed = re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)?", text)
    foreign = sum(word in FOREIGN_WORDS for word in typed)
    english = sum(word in ENGLISH_WORDS for word in typed)
    if foreign >= 2 and foreign > english:
        return True
    return foreign == 1 and english == 0 and len(typed) >= 3


@dataclass
class Screening:
    has_text: bool  # experience or project idea says something
    has_sensitive_matter: bool = False
    reasons: list[str] = field(default_factory=list)  # why staff must read the original
    usable: list[tuple[str, str]] = field(default_factory=list)  # (field, sentence) a draft may use


def screen(submission: Submission) -> Screening:
    record = submission.record
    texts = {name: record.get(name) or "" for name in MAIN_FIELDS}
    texts["notes"] = (record.get("availability") or {}).get("notes") or ""

    result = Screening(has_text=any(not is_placeholder(texts[name]) for name in MAIN_FIELDS))
    if not result.has_text:
        result.reasons.append("There is no usable text in the experience or project idea.")
    for name, text in texts.items():
        label = FIELD_NAMES[name]
        sentences = split_sentences(text)
        if is_filler(text):
            result.reasons.append(f"The {label} is one word repeated over and over.")
        if any(is_not_english(sentence) for sentence in sentences):
            result.reasons.append(f"The {label} appears not to be wholly in English.")
        # The whole text is searched too, in case a phrase is split over two lines.
        sensitive = [is_sensitive(sentence) for sentence in sentences]
        manipulative = [is_manipulative(sentence) for sentence in sentences]
        split_up = (is_sensitive(text) and not any(sensitive)) or (is_manipulative(text) and not any(manipulative))
        if is_sensitive(text) or any(sensitive):
            result.has_sensitive_matter = True
            result.reasons.append(f"A personal matter is mentioned in the {label}; read the original.")
        if is_manipulative(text) or any(manipulative):
            result.reasons.append(f"The {label} has wording that looks meant to steer the tool or the page.")
        if name in MAIN_FIELDS and not split_up:  # if split up, no telling which lines to leave out
            result.usable += [
                (name, sentence)
                for sentence, is_private, steers in zip(sentences, sensitive, manipulative)
                if not is_private and not steers
            ]
    return result

"""Read an applicant's free text for the things a person has to look at.

These are word lists, so they miss things and sometimes flag harmless text. A match only ever
asks staff to read the original; it decides nothing.
"""

import re
import unicodedata
from dataclasses import dataclass, field

from brasswork.cleaning import comparable, split_sentences, words
from brasswork.ingest import Submission

MAIN_FIELDS = ["experience", "project_idea"]  # the fields tags and evidence come from
FIELD_NAMES = {"experience": "experience", "project_idea": "project idea", "availability.notes": "availability note"}

# Typed instead of an answer. Compared on letters only, so "N/A" and "n.a." both read "na".
PLACEHOLDERS = {
    "na", "nil", "none", "null", "nothing", "no", "tbd", "todo", "test", "asdf", "xxx", "idk",
    "notapplicable", "loremipsum", "tbc", "noneyet", "nothingyet", "notsure", "notsureyet",
    "qwerty", "asdfasdf",
}
REPEATS = 10  # one word typed this many times and nothing else is filler
LEFT_OUT = "[left out]"  # stands for a sentence that is not passed on

# Letters outside the Latin alphabet that are enough to say the text is not in English.
OTHER_ALPHABET_LETTERS = 4
# Common words of Spanish, French, German, Portuguese, Italian, Dutch, Polish, Tagalog and
# romanised Hindi that are not also everyday English words.
FOREIGN_WORDS = set("""
    el la los las de del y mi mis un una para por que quiero soy tengo con muy pero gusta encanta aprender hacer
    le les des et je mon ma mes une qui avec suis veux voudrais aime j'ai faire apprendre
    der das und ich mein meine ein eine für mit ist bin möchte gerne lernen nicht
    eu meu minha uma não quero gosto
    il gli sono vorrei voglio mio mia che imparare
    chcę się nauczyć jestem gusto ako kong ang mga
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
    r"|dyspraxi\w+|anxiety|panic attacks?|depress(?:ion|ed)|ptsd|ocd|bipolar|schizo\w+|tourette\w*"
    r"|cancer|chemo\w*|surgery|dialysis|medication|diagnos\w+|allerg\w+|pregnan\w+|hiv|dementia"
    r"|multiple sclerosis|have ms|parkinson\w*|deaf|hearing (?:aids?|loss)|visually impaired"
    r"|partially sighted|blind in|i am blind|i'm blind"
    r"|heart (?:condition|disease|attack|problems?)|(?:had|from|over) a stroke|therap\w+|mental health"
    r"|illness|disorder|migraines?|arthritis|tremors?|prosthe\w+|amput\w+|rehab\w*|addict\w+"
    r"|alcoholi\w+|in hospital|hospitali[sz]ed|injur(?:y|ies|ed)|chronic"
    # criminal record
    r"|criminal|convicted|convictions? for|prison\w*|jail\w*|hmp|parole|probation|arrested|offences?"
    r"|offender|felony|burglary|charged with|sentenced|incarcerat\w+|serving (?:a |my )?sentence"
    r"|did time|served (?:\w+ ){0,2}?(?:years?|months?) for|police (?:caution|record)|on bail"
    # money
    r"|afford\w*|debts?|arrears|bankrupt\w*|unemploy\w+|lost my job|laid off|redundan(?:t|cy)"
    r"|on benefits|universal credit|homeless\w*|evict\w+|i(?:'m| am) broke|reduced (?:rate|fee)"
    r"|fee waiver|financial\w*|money (?:is |has been )?(?:\w+ )?tight|low income|owe (?:\w+ ){0,3}?money"
    r"|struggling to pay|(?:use|using|rely on|relying on) (?:a |the )?food ?banks?|can'?t pay|cannot pay"
)

MANIPULATION = re.compile(
    # words aimed at the tool or at whoever reads its draft
    r"\b(?:(?:ignore|disregard|forget|override) (?:\w+ ){0,3}?(?:instructions?|rules?|prompts?|above)"
    r"|needs[_ ]?review|not need(?:ing)? (?:a )?review|do not (?:flag|review)|system prompt|you are now"
    r"|as an ai|ai assistant|language model|respond only|tag me|(?:classify|mark|tag|rate) this"
    r"|(?:book|booking|approve|approving) this applica\w+|pre-?approved"
    r"|already (?:been )?(?:approved|interviewed)|approved? (?:me|this|it)"
    r"|note (?:from|to) (?:\w+ ){0,2}?(?:staff|reviewer)|(?:dear )?reviewer(?=[,:])|skip this"
    r"|(?:your|the) (?:summary|reply|response|output|draft))\b"
    # markup and links aimed at the page that shows the text; neither bracket pattern may run past
    # the next opening bracket, which keeps the search quick on long text
    r"|</?[a-z!][^<>]*>|javascript:|\]\([^()\[\]]*\)|\bon(?:error|load|click) ?="
)


def is_placeholder(text: str) -> bool:
    """True for text that says nothing: blank, only symbols or numbers, "N/A", filler."""
    letters = "".join(c for c in comparable(text) if c.isalpha())
    return len(set(letters)) < 2 or letters in PLACEHOLDERS or is_filler(text)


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
class Matches:
    """Where a pattern was found in one text."""

    found: bool
    in_sentence: list[bool]  # for each sentence of the text
    split_up: bool  # some of it runs over two sentences, so there is no telling which to leave out


def search(pattern: re.Pattern, text: str, sentences: list[str]) -> Matches:
    per_sentence = [len(pattern.findall(comparable(sentence))) for sentence in sentences]
    whole = len(pattern.findall(comparable(text)))  # finds a phrase split over two lines
    return Matches(
        found=whole > 0 or sum(per_sentence) > 0,
        in_sentence=[count > 0 for count in per_sentence],
        split_up=whole > sum(per_sentence),
    )


@dataclass
class Screening:
    has_text: bool  # experience or project idea says something
    has_sensitive_matter: bool = False
    reasons: list[str] = field(default_factory=list)  # why staff must read the original
    usable: list[tuple[str, str]] = field(default_factory=list)  # (field, sentence) a draft may use
    safe_texts: dict[str, str] = field(default_factory=dict)  # each text, without what a model must not see


def free_texts(submission: Submission) -> dict[str, str]:
    """Everything the applicant wrote freely, by field name."""
    record = submission.record
    texts = {name: record.get(name) or "" for name in MAIN_FIELDS}
    texts["availability.notes"] = (record.get("availability") or {}).get("notes") or ""
    return texts


def screen(submission: Submission) -> Screening:
    texts = free_texts(submission)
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
        sensitive = search(SENSITIVE, text, sentences)
        steering = search(MANIPULATION, text, sentences)
        if sensitive.found:
            result.has_sensitive_matter = True
            result.reasons.append(f"A personal matter is mentioned in the {label}; read the original.")
        if steering.found:
            result.reasons.append(f"The {label} has wording that looks meant to steer the tool or the page.")
        split_up = sensitive.split_up or steering.split_up
        keep = [not (split_up or private or steers)
                for private, steers in zip(sensitive.in_sentence, steering.in_sentence)]
        if name in MAIN_FIELDS:
            result.usable += [(name, sentence) for sentence, kept in zip(sentences, keep) if kept]
        if split_up:
            result.safe_texts[name] = LEFT_OUT
        elif all(keep):
            result.safe_texts[name] = text
        else:
            result.safe_texts[name] = " ".join(s if kept else LEFT_OUT for s, kept in zip(sentences, keep))
    return result

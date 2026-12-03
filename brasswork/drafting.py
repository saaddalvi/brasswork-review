"""Write a draft for each current application. A draft is a note for staff and decides nothing."""

from collections.abc import Iterator
from dataclasses import dataclass, field

from brasswork.areas import AreasFile, WorkArea
from brasswork.identity import submitted_time
from brasswork.ingest import Submission
from brasswork.rules import NO_GUARDIAN, UNCLEAR, RuleCheck, distinct_areas
from brasswork.screening import Screening, screen
from brasswork.tags import TAG_WORDS, find_tags

LONGEST_QUOTE = 200  # characters
# The values of drafted_by.
BY_MODEL = "llm"
BY_CODE = "offline"
BY_CODE_AFTER_FAILURE = "offline-fallback"
# What to ask the applicant when a check could not be settled.
QUESTIONS = {
    "age": "Can they confirm their date of birth and age?",
    "induction": "When did they complete the safety induction on their record?",
    "availability": "Which days and times can they come, and in which time zone?",
}


@dataclass
class Draft:
    """One line of drafts.jsonl. The fields and their order are the ones the brief gives."""

    application_id: str
    tags: list[str] = field(default_factory=list)
    summary: str = ""
    suggested_areas: list[dict] = field(default_factory=list)
    evidence: list[dict] = field(default_factory=list)
    questions_for_staff: list[str] = field(default_factory=list)
    needs_review: bool = False
    review_reasons: list[str] = field(default_factory=list)
    drafted_by: str = BY_CODE
    model: str = ""


def offline_draft(submission: Submission, areas_file: AreasFile, checks: list[RuleCheck],
                  earlier_time_unusable: bool) -> Draft:
    """A draft made by code alone, from words in the text.

    checks are this application's rule checks. earlier_time_unusable says that a submission
    this one replaced has no usable submission time, so the order of the two is in doubt.
    """
    screening = screen(submission)
    tags, evidence = tags_with_evidence(screening.usable)
    reasons = screening.reasons + data_doubts(submission, checks, earlier_time_unusable)
    return Draft(
        application_id=submission.application_id,
        tags=tags,
        summary=summarise(submission, areas_file, screening, tags),
        suggested_areas=suggest_areas(submission, areas_file, tags),
        evidence=evidence,
        questions_for_staff=staff_questions(screening, checks),
        needs_review=bool(reasons),
        review_reasons=reasons,
    )


def tags_with_evidence(sentences: list[tuple[str, str]]) -> tuple[list[str], list[dict]]:
    """The tags found in the (field, sentence) pairs, and a quote backing each."""
    found = set()
    quotes: dict[str, dict] = {}  # tag -> the first quote found for it
    for name, sentence in sentences:
        for tag in find_tags(sentence):
            found.add(tag)
            quote = quote_for(tag, sentence)
            if quote:
                quotes.setdefault(tag, {"field": name, "quote": quote})

    tags = [tag for tag in TAG_WORDS if tag in found]
    evidence: list[dict] = []
    for tag in tags:
        if tag in quotes and quotes[tag] not in evidence:  # one sentence may back several tags
            evidence.append(quotes[tag])
    return tags, evidence


def quote_for(tag: str, sentence: str) -> str:
    """The sentence, or for a very long one a short stretch of it that points to the tag."""
    return next((piece for piece in short_pieces(sentence) if tag in find_tags(piece)), "")


def short_pieces(sentence: str) -> Iterator[str]:
    """Cut a sentence, between words where possible, into pieces short enough to quote."""
    start = 0
    while len(sentence) - start > LONGEST_QUOTE:
        cut = sentence.rfind(" ", start + 1, start + LONGEST_QUOTE)
        if cut < 0:
            cut = start + LONGEST_QUOTE
        yield sentence[start:cut].strip()
        start = cut
    yield sentence[start:].strip()


def suggest_areas(submission: Submission, areas_file: AreasFile, tags: list[str]) -> list[dict]:
    """Open areas whose name points to one of the tags, whether or not they were asked for."""
    requested = requested_areas(submission, areas_file)
    suggested = []
    for area in areas_file.areas.values():
        shared = [tag for tag in find_tags(area.name) if tag in tags]
        if area.status != "open" or not shared:
            continue
        reason = f"The text points to {tag_phrase(shared)}."
        if area not in requested:
            reason += f" {area.name} is not among the areas they asked for."
        suggested.append({"area_id": area.area_id, "reason": reason})
    return suggested


def requested_areas(submission: Submission, areas_file: AreasFile) -> list[WorkArea | None]:
    """Each distinct area asked for, or None for one that is not in the areas file."""
    return [areas_file.find(a) for a in distinct_areas(submission.record["requested_areas"])]


def data_doubts(submission: Submission, checks: list[RuleCheck], earlier_time_unusable: bool) -> list[str]:
    """Why the data itself, apart from the free text, needs a person to look."""
    reasons = [f"The {c.check} check for {c.area_id} is unclear." for c in checks if c.result == UNCLEAR]
    if submitted_time(submission) is None:
        reasons.append("The submission time is missing or unusable.")
    if earlier_time_unusable:
        reasons.append("An earlier submission from this person has an unusable submission time, "
                       "so check which is the latest.")
    return reasons


def summarise(submission: Submission, areas_file: AreasFile, screening: Screening, tags: list[str]) -> str:
    """One or two sentences, built without repeating anything the applicant typed."""
    found = requested_areas(submission, areas_file)
    names = [area.name for area in found if area]
    unknown = found.count(None)
    if unknown:
        names.append("an unknown area" if unknown == 1 else f"{unknown} unknown areas")

    if tags:
        text = f"the text points to {tag_phrase(tags)}"
    elif screening.has_text:
        text = "no tag was found in the text"
    else:
        text = "there is no usable text"
    summary = f"Asks for {join_with_and(names) or 'no area'}; {text}."
    if screening.has_sensitive_matter:
        summary += " A personal matter is mentioned."
    return summary


def staff_questions(screening: Screening, checks: list[RuleCheck]) -> list[str]:
    """Questions for the applicant that would close gaps. None is ever about a personal matter."""
    asked = []
    if not screening.has_text:
        asked.append("What have they done before, and what would they like to make?")
    asked += [QUESTIONS[c.check] for c in checks if c.result == UNCLEAR and c.check in QUESTIONS]
    if any(NO_GUARDIAN in c.detail for c in checks):
        asked.append("Who is their parent or guardian?")
    return list(dict.fromkeys(asked))  # each question once, in order


def tag_phrase(tags: list[str]) -> str:
    return join_with_and([tag.replace("_", " ") for tag in tags])


def join_with_and(items: list[str]) -> str:
    """"a", "a and b" or "a, b and c"."""
    if len(items) < 2:
        return "".join(items)
    return f"{', '.join(items[:-1])} and {items[-1]}"

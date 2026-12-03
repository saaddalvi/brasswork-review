"""Check a model's reply before any of it becomes a draft.

Nothing in a reply is trusted: anything not allowed is dropped, anything missing is filled in
by code, and needs review can only be turned on.
"""

from dataclasses import replace

from brasswork.areas import AreasFile
from brasswork.cleaning import clean_text
from brasswork.drafting import (
    BY_MODEL,
    Draft,
    data_doubts,
    offline_draft,
    staff_questions,
    suggest_areas,
    summarise,
    tags_with_evidence,
)
from brasswork.ingest import Submission
from brasswork.model_input import ModelInput
from brasswork.rules import RuleCheck
from brasswork.screening import SENSITIVE, Screening, free_texts
from brasswork.tags import TAG_WORDS

PLAIN_REASON = "The model suggested this area."
# What a model may write to say no. Anything else in a yes/no field counts as yes.
NO_WORDS = {"false", "no", "none", "0", ""}


def guarded_draft(reply: dict, sent: ModelInput, submission: Submission, areas_file: AreasFile,
                  checks: list[RuleCheck], screening: Screening, earlier_time_unusable: bool) -> Draft:
    if not screening.has_text:
        # There is nothing to describe, so anything the model says about the applicant is made up.
        # The draft is the one code writes, which needs review.
        return replace(offline_draft(submission, areas_file, checks, earlier_time_unusable), drafted_by=BY_MODEL)

    tags = allowed_tags(reply.get("tags"))
    evidence, dropped_quote = exact_quotes(reply.get("evidence"), submission, sent)
    suggested = open_suggestions(reply.get("suggested_areas"), areas_file)
    summary = text_of(reply.get("summary"))
    model_questions = texts_of(reply.get("questions_for_staff"))
    flagged = reply.get("needs_review")
    asks_for_review = not says_no(flagged)
    model_reasons = texts_of(reply.get("review_reasons")) if asks_for_review else []

    reasons = screening.reasons + data_doubts(submission, checks, earlier_time_unusable)
    if sent.was_cut:
        reasons.append("The text is very long and only the start of it was sent to the model.")
    if dropped_quote:
        reasons.append("A quote from the model is not word for word in the field it named, so it was dropped.")
    if flagged is None:
        reasons.append("The model did not say whether this needs review.")
    elif asks_for_review and not model_reasons:
        model_reasons = ["The model asked for a person to read the original."]

    # A sensitive matter may be found by the word lists, by the model, or in the model's own words.
    wording = [summary, *model_questions, *model_reasons, *(s["reason"] for s in suggested)]
    model_found_matter = (not says_no(reply.get("sensitive_matter"))
                          or any(map(mentions_sensitive_matter, wording)))
    if screening.has_sensitive_matter or model_found_matter:
        # None of the model's free wording is kept, so the matter cannot be repeated.
        if screening.has_sensitive_matter:  # the model never saw the sentences the code found
            suggested = [{**s, "reason": PLAIN_REASON} for s in suggested]
        else:
            # There is no telling which sentence it is, so any quote could be the matter itself,
            # and only the tags that words in the text support are kept.
            reasons.append("The model found what may be a sensitive matter; read the original.")
            evidence = []
            supported, _ = tags_with_evidence(screening.usable)
            tags = [tag for tag in tags if tag in supported]
            suggested = suggest_areas(submission, areas_file, tags)
            screening = replace(screening, has_sensitive_matter=True)
        summary = ""
        model_questions = []
        model_reasons = []

    reasons = list(dict.fromkeys(reasons + model_reasons))
    return Draft(
        application_id=submission.application_id,
        tags=tags,
        summary=summary or summarise(submission, areas_file, screening, tags),
        suggested_areas=suggested,
        evidence=evidence,
        questions_for_staff=list(dict.fromkeys(staff_questions(screening, checks) + model_questions)),
        needs_review=bool(reasons),
        review_reasons=reasons,
        drafted_by=BY_MODEL,
    )


def says_no(value: object) -> bool:
    """True only for a missing value or a clear no, so that a muddled answer errs towards yes."""
    if isinstance(value, str):
        return clean_text(value).rstrip(".") in NO_WORDS
    return not value


def text_of(value: object) -> str:
    return " ".join(value.split()) if isinstance(value, str) else ""


def texts_of(value: object) -> list[str]:
    items = value if isinstance(value, list) else [value]
    return [text for text in map(text_of, items) if text]


def list_of_objects(value: object) -> list[dict]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def mentions_sensitive_matter(text: str) -> bool:
    return SENSITIVE.search(clean_text(text)) is not None


def allowed_tags(value: object) -> list[str]:
    """The allowed tags among those given, in the order of the allowed list."""
    given = {clean_text(tag).replace(" ", "_").replace("-", "_") for tag in texts_of(value)}
    return [tag for tag in TAG_WORDS if tag in given]


def exact_quotes(value: object, submission: Submission, sent: ModelInput) -> tuple[list[dict], bool]:
    """The quotes that are word for word in the field they name, and whether any was dropped.

    A quote must be both in what the applicant typed and in what the model was shown, so it
    cannot come from a placeholder or from a sentence that was left out.
    """
    typed = free_texts(submission)
    kept: list[dict] = []
    dropped = value is not None and not isinstance(value, list)
    for item in value if isinstance(value, list) else []:
        name = item.get("field") if isinstance(item, dict) else None
        quote = item.get("quote") if isinstance(item, dict) else None
        if (isinstance(name, str) and name in typed and isinstance(quote, str) and quote.strip()
                and quote in typed[name] and quote in sent.texts[name]):
            if {"field": name, "quote": quote} not in kept:
                kept.append({"field": name, "quote": quote})
        else:
            dropped = True
    return kept, dropped


def open_suggestions(value: object, areas_file: AreasFile) -> list[dict]:
    """The suggestions that name an open area, each once, under its official id."""
    suggested: dict[str, dict] = {}
    for item in list_of_objects(value):
        area_id = item.get("area_id")
        area = areas_file.find(area_id) if isinstance(area_id, str) else None
        if area and area.status == "open":
            reason = text_of(item.get("reason")) or PLAIN_REASON
            suggested.setdefault(area.area_id, {"area_id": area.area_id, "reason": reason})
    return list(suggested.values())

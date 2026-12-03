"""Check a model's reply before any of it becomes a draft.

Nothing in a reply is trusted: anything not allowed is dropped, anything missing is filled in
by code, and needs review can only be turned on.
"""

from dataclasses import replace

from brasswork.areas import AreasFile
from brasswork.cleaning import clean_text
from brasswork.drafting import Draft, data_doubts, staff_questions, suggest_areas, summarise
from brasswork.ingest import Submission
from brasswork.model_input import ModelInput
from brasswork.rules import RuleCheck
from brasswork.screening import SENSITIVE, Screening
from brasswork.tags import TAG_WORDS

PLAIN_REASON = "The model suggested this area."


def guarded_draft(reply: dict, sent: ModelInput, submission: Submission, areas_file: AreasFile,
                  checks: list[RuleCheck], screening: Screening, earlier_time_unusable: bool) -> Draft:
    tags = allowed_tags(reply.get("tags"))
    evidence, dropped_quote = exact_quotes(reply.get("evidence"), submission, sent)
    suggested = open_areas(reply.get("suggested_areas"), areas_file)
    summary = text_of(reply.get("summary"))
    model_questions = texts_of(reply.get("questions_for_staff"))
    flagged = reply.get("needs_review")
    model_reasons = texts_of(reply.get("review_reasons")) if says_yes(flagged) else []

    reasons = screening.reasons + data_doubts(submission, checks, earlier_time_unusable)
    if sent.was_cut:
        reasons.append("The text is very long and only the start of it was sent to the model.")
    if dropped_quote:
        reasons.append("A quote from the model is not word for word in the field it named, so it was dropped.")
    if flagged is None:
        reasons.append("The model did not say whether this needs review.")
    elif says_yes(flagged) and not model_reasons:
        model_reasons = ["The model asked for a person to read the original."]

    # A personal matter may be found by the word lists, by the model, or in the model's own words.
    wording = [summary, *model_questions, *model_reasons, *(s["reason"] for s in suggested)]
    model_found_one = says_yes(reply.get("personal_matter")) or any(map(mentions_personal_matter, wording))
    if screening.has_sensitive_matter or model_found_one:
        # None of the model's free wording is kept, so the matter cannot be repeated.
        if not screening.has_sensitive_matter:
            reasons.append("The model found what may be a personal matter; read the original.")
            evidence = []  # any quote could be the matter itself
        summary = ""
        model_questions = []
        model_reasons = []
        suggested = [{**s, "reason": PLAIN_REASON} for s in suggested]
        screening = replace(screening, has_sensitive_matter=True)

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
        drafted_by="llm",
    )


def says_yes(value: object) -> bool:
    return value is True or clean_text(value) in ("true", "yes")


def text_of(value: object) -> str:
    return " ".join(value.split()) if isinstance(value, str) else ""


def texts_of(value: object) -> list[str]:
    items = value if isinstance(value, list) else [value]
    return [text for text in map(text_of, items) if text]


def list_of_objects(value: object) -> list[dict]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def mentions_personal_matter(text: str) -> bool:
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
    typed = {
        "experience": submission.record.get("experience") or "",
        "project_idea": submission.record.get("project_idea") or "",
        "availability.notes": (submission.record.get("availability") or {}).get("notes") or "",
    }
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


def open_areas(value: object, areas_file: AreasFile) -> list[dict]:
    """The suggestions that name an open area, each once, under its official id."""
    suggested: dict[str, dict] = {}
    for item in list_of_objects(value):
        area_id = item.get("area_id")
        area = areas_file.find(area_id) if isinstance(area_id, str) else None
        if area and area.status == "open":
            reason = text_of(item.get("reason")) or PLAIN_REASON
            suggested.setdefault(area.area_id, {"area_id": area.area_id, "reason": reason})
    return list(suggested.values())

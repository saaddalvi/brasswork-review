"""Read the pipeline's output folder into what the review app shows."""

import csv
import json
from dataclasses import dataclass, field
from pathlib import Path

from brasswork.decisions import DECISION_TYPES
from brasswork.drafting import BY_CODE, BY_CODE_AFTER_FAILURE, BY_MODEL

# What the app reads from the pipeline's output folder.
OUTPUT_FILES = [
    "current_applications.jsonl", "drafts.jsonl", "rule_checks.csv", "rejected.csv", "superseded_submissions.jsonl",
]
# How the app names each value of a draft's drafted_by.
DRAFTED_BY = {
    BY_MODEL: "a model",
    BY_CODE: "code alone, offline, without a model",
    BY_CODE_AFTER_FAILURE: "code alone, because the model failed (offline fallback)",
}
# A failed induction check only means one must be booked, which is the normal case.
NORMAL_FAILURES = {"induction"}
# Booking despite one of these checks failing or being unclear needs a tick and a note.
CHECKS_TO_OVERRIDE = {"area_open", "age", "availability"}
# The decision states an application can be in, and how the app names them.
DECISION_STATES = {"undecided": "Not decided", **DECISION_TYPES}


class OutputNotReady(Exception):
    """The output files are missing, half written or disagree, as while the pipeline rewrites them."""


@dataclass
class RuleCheck:
    area_id: str
    check: str
    result: str
    detail: str

    @property
    def is_problem(self) -> bool:
        return self.result == "unclear" or (self.result == "fail" and self.check not in NORMAL_FAILURES)


@dataclass
class Application:
    """A current application with everything the pipeline wrote about it."""

    application_id: str
    record: dict
    draft: dict
    checks: list[RuleCheck] = field(default_factory=list)
    decision: str = "undecided"  # a key of DECISION_STATES: the latest decision recorded on this id

    @property
    def name(self) -> str:
        return text_at(self.record, "applicant", "name")

    @property
    def tags(self) -> list[str]:
        return self.draft["tags"]

    @property
    def needs_review(self) -> bool:
        return self.draft["needs_review"]

    @property
    def areas(self) -> list[str]:
        """The distinct requested areas, as the rule checks name them."""
        return list(dict.fromkeys(check.area_id for check in self.checks))

    @property
    def problems(self) -> list[RuleCheck]:
        return [check for check in self.checks if check.is_problem]

    @property
    def checks_to_override(self) -> list[RuleCheck]:
        """The failed or unclear checks that a booking must acknowledge."""
        return [c for c in self.checks if c.check in CHECKS_TO_OVERRIDE and c.result in ("fail", "unclear")]

    @property
    def submitted_at(self) -> str:
        """The submission time as typed, which tells this version apart from others under the same id."""
        value = self.record.get("submitted_at")
        return value if isinstance(value, str) else json.dumps(value)

    def contains(self, text: str) -> bool:
        """Whether any text of the application or its draft summary holds text, ignoring case."""
        wanted = text.casefold()
        return any(wanted in value.casefold() for value in texts_in([self.record, self.draft.get("summary")]))


@dataclass
class Filters:
    """What a staff member chose to narrow the list by. A blank value leaves the list as it is."""

    area: str = ""
    tag: str = ""
    review: str = ""  # "yes" or "no"
    rule: str = ""  # "fail", "unclear", or "none" for no rule problems
    decision: str = ""  # a key of DECISION_STATES
    text: str = ""

    def keep(self, application: Application) -> bool:
        results = {check.result for check in application.problems}
        return (
            (not self.area or self.area in application.areas)
            and (not self.tag or self.tag in application.tags)
            and (not self.review or self.review == ("yes" if application.needs_review else "no"))
            and (not self.rule or self.rule in results or (self.rule == "none" and not results))
            and (not self.decision or self.decision == application.decision)
            and (not self.text.strip() or application.contains(self.text.strip()))
        )


@dataclass
class SupersededSubmission:
    """An earlier submission from a person, replaced by their current application."""

    line_number: int
    application_id: str
    replaced_by: str
    record: dict


def read_applications(output_folder: Path) -> list[Application]:
    drafts = {draft["application_id"]: draft for draft in read_jsonl(output_folder / "drafts.jsonl")}
    records = read_jsonl(output_folder / "current_applications.jsonl")
    if set(drafts) != {record["application_id"] for record in records}:
        raise OutputNotReady("drafts.jsonl and current_applications.jsonl name different applications")
    applications = {
        record["application_id"]: Application(record["application_id"], record, drafts[record["application_id"]])
        for record in records
    }
    for row in read_csv(output_folder / "rule_checks.csv"):
        if row["application_id"] not in applications:
            raise OutputNotReady("rule_checks.csv names an application that is not current")
        applications[row["application_id"]].checks.append(
            RuleCheck(row["area_id"], row["check"], row["result"], row["detail"])
        )
    return list(applications.values())


def read_superseded(output_folder: Path) -> list[SupersededSubmission]:
    return [
        SupersededSubmission(line["line_number"], line["application_id"], line["replaced_by"], line["submission"])
        for line in read_jsonl(output_folder / "superseded_submissions.jsonl")
    ]


def read_rejected(output_folder: Path) -> list[dict]:
    """The rows of rejected.csv: line_number, application_id and reason."""
    return read_csv(output_folder / "rejected.csv")


def read_jsonl(path: Path) -> list[dict]:
    try:
        with open(path, encoding="utf-8") as file:
            return [json.loads(line) for line in file]
    except (OSError, ValueError) as error:
        raise OutputNotReady(f"{path.name}: {error}") from error


def read_csv(path: Path) -> list[dict]:
    try:
        with open(path, newline="", encoding="utf-8") as file:
            return list(csv.DictReader(file))
    except (OSError, ValueError) as error:
        raise OutputNotReady(f"{path.name}: {error}") from error


def texts_in(value: object) -> list[str]:
    """Every piece of text inside nested lists and objects, in order, however deep they go."""
    texts = []
    waiting = [value]  # a stack rather than recursion, which typed data could nest past Python's limit
    while waiting:
        item = waiting.pop()
        if isinstance(item, str):
            texts.append(item)
        elif isinstance(item, (dict, list)):
            waiting += reversed(list(item.values()) if isinstance(item, dict) else item)
    return texts


def text_at(record: dict, *keys: str) -> str:
    """The text found by following keys into nested objects, or "" when it is not there."""
    value: object = record
    for key in keys:
        value = value.get(key) if isinstance(value, dict) else None
    return value if isinstance(value, str) else ""

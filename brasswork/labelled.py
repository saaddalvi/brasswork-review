"""Read labelled_sample.jsonl: made-up applications with the tags and review mark expected."""

import hashlib
from dataclasses import dataclass
from pathlib import Path

from brasswork.areas import AreasFile
from brasswork.ingest import Submission, parse_line, shape_problem, split_lines
from brasswork.tags import TAG_WORDS


@dataclass
class Case:
    submission: Submission  # the sample's text, as an application the drafters can read
    expected_tags: list[str]  # in the order of the allowed list
    expected_needs_review: bool


@dataclass
class LabelledSample:
    cases: list[Case]
    fingerprint: str  # changes whenever the file does, so old results are not scored against new labels


def read_sample(path: Path, areas_file: AreasFile) -> LabelledSample:
    """Read the labelled sample. Raises ValueError, saying what is wrong, if it cannot be used.

    Unlike applications, one bad line stops everything: a figure from part of a sample misleads.
    """
    content = path.read_bytes()
    cases: dict[str, Case] = {}
    for number, line in enumerate(split_lines(content), start=1):
        record, reason = parse_line(line)
        if record is not None:
            reason = shape_problem(record) or label_problem(record)
        if record is None or reason:
            raise ValueError(f"{path.name}, line {number}: {reason}")
        sample_id = record["sample_id"]
        if sample_id in cases:
            raise ValueError(f"{path.name}, line {number}: sample_id is used twice")
        cases[sample_id] = case_from(number, record, areas_file)
    if not cases:
        raise ValueError(f"{path.name}: no samples")
    return LabelledSample(list(cases.values()), hashlib.sha256(content).hexdigest())


def label_problem(record: dict) -> str:
    sample_id, tags = record.get("sample_id"), record.get("expected_tags")
    if not isinstance(sample_id, str) or not sample_id.strip():
        return "missing sample_id"
    if not isinstance(tags, list) or not all(isinstance(tag, str) and tag in TAG_WORDS for tag in tags):
        return "expected_tags is not a list of allowed tags"
    if not isinstance(record.get("expected_needs_review"), bool):
        return "expected_needs_review is not true or false"
    return ""


def case_from(number: int, record: dict, areas_file: AreasFile) -> Case:
    application = {
        "application_id": record["sample_id"],
        # A sample has no submission time. Without one every draft would need review.
        "submitted_at": f"{areas_file.export_date.isoformat()}T00:00:00+00:00",
        "applicant": {},
        "requested_areas": [],
        "experience": record.get("experience"),
        "project_idea": record.get("project_idea"),
    }
    return Case(
        submission=Submission(number, record["sample_id"], application),
        expected_tags=[tag for tag in TAG_WORDS if tag in record["expected_tags"]],
        expected_needs_review=record["expected_needs_review"],
    )

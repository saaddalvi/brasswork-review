"""Read applications.jsonl and separate usable submissions from rejected lines."""

import codecs
import json
from dataclasses import dataclass
from pathlib import Path

from brasswork.cleaning import clean_text


@dataclass
class Submission:
    line_number: int
    application_id: str
    record: dict


@dataclass
class RejectedLine:
    line_number: int
    application_id: str
    reason: str


def read_applications(path: Path) -> tuple[list[Submission], list[RejectedLine]]:
    submissions = []
    rejected = []
    for line_number, line in enumerate(split_lines(path.read_bytes()), start=1):
        record, reason = parse_line(line)
        application_id = readable_id(record)
        if record is not None:
            reason = find_problem(record)
        if record is None or reason:
            rejected.append(RejectedLine(line_number, application_id, reason))
        else:
            submissions.append(Submission(line_number, application_id, record))
    return submissions, rejected


def split_lines(content: bytes) -> list[bytes]:
    content = content.removeprefix(codecs.BOM_UTF8)
    lines = content.split(b"\n")
    if lines[-1] == b"":
        lines.pop()  # the newline at the end of the file does not start another line
    return lines


def parse_line(line: bytes) -> tuple[dict | None, str]:
    """Return the line's JSON object, or None and the reason it cannot be read."""
    try:
        text = line.decode("utf-8")
    except UnicodeDecodeError:
        return None, "not valid UTF-8"
    if not text.strip():
        return None, "blank line"
    try:
        value = json.loads(text)
    except (ValueError, RecursionError):  # RecursionError: nested too deeply to read
        return None, "not valid JSON"
    if not isinstance(value, dict):
        return None, "not a JSON object"
    return value, ""


def readable_id(record: dict | None) -> str:
    value = (record or {}).get("application_id")
    return value.strip() if isinstance(value, str) and clean_text(value) else ""


def find_problem(record: dict) -> str:
    """Return why this record cannot be used, or an empty string if it can."""
    return shape_problem(record) or missing_field(record)


def shape_problem(record: dict) -> str:
    """Check that each field is the kind of value the rest of the program expects.

    A field that is absent or null is fine here; missing_field handles the required ones.
    """
    applicant = record.get("applicant")
    availability = record.get("availability")
    for name, value in [("applicant", applicant), ("availability", availability),
                        ("guardian", record.get("guardian")),
                        ("emergency_contact", record.get("emergency_contact"))]:
        if value is not None and not isinstance(value, dict):
            return f"badly shaped: {name} is not an object"
    applicant = applicant or {}
    availability = availability or {}

    for name, value in [("application_id", record.get("application_id")),
                        ("applicant.name", applicant.get("name")),
                        ("applicant.email", applicant.get("email")),
                        ("applicant.phone", applicant.get("phone")),
                        ("availability.notes", availability.get("notes")),
                        ("experience", record.get("experience")),
                        ("project_idea", record.get("project_idea"))]:
        if value is not None and not isinstance(value, str):
            return f"badly shaped: {name} is not text"

    for name, value, item_type, item_name in [
        ("requested_areas", record.get("requested_areas"), str, "text"),
        ("availability.windows", availability.get("windows"), dict, "an object"),
        ("inductions", record.get("inductions"), dict, "an object"),
    ]:
        if value is None:
            continue
        if not isinstance(value, list):
            return f"badly shaped: {name} is not a list"
        if not all(isinstance(item, item_type) for item in value):
            return f"badly shaped: {name} holds something that is not {item_name}"
    return ""


def missing_field(record: dict) -> str:
    """Check the fields every application must have. Blank values count as missing."""
    applicant = record.get("applicant") or {}
    if not clean_text(record.get("application_id")):
        return "missing application_id"
    if not clean_text(applicant.get("name")):
        return "missing applicant name"
    if not clean_text(applicant.get("email")) and not clean_text(applicant.get("phone")):
        return "missing both email and phone"
    if not any(clean_text(area) for area in record.get("requested_areas") or []):
        return "missing requested area"
    return ""

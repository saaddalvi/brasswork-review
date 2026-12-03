"""Work out which submissions come from the same person, and which one is current."""

import unicodedata
from collections.abc import Callable, Hashable
from dataclasses import dataclass
from datetime import date, datetime, timezone

from brasswork.cleaning import clean_text
from brasswork.ingest import RejectedLine, Submission

MATCHED_PHONE_DIGITS = 10
SHORTEST_PHONE = 7  # fewer digits than this is a placeholder such as "0", not a phone number
OLDEST = datetime.min.replace(tzinfo=timezone.utc)


@dataclass
class SupersededSubmission:
    line_number: int
    application_id: str
    replaced_by: str


def resolve_repeats(
    submissions: list[Submission],
) -> tuple[list[Submission], list[SupersededSubmission], list[RejectedLine]]:
    """Return the current applications, the superseded submissions and any more rejected lines."""
    rejected: list[RejectedLine] = []
    # A rejected line must not help to link other submissions, so group again without it.
    while True:
        people = group_people(submissions)
        reused = find_reused_ids(people)
        if not reused:
            break
        rejected += reused
        rejected_numbers = {line.line_number for line in reused}
        submissions = [s for s in submissions if s.line_number not in rejected_numbers]

    current = []
    superseded = []
    for person in people:
        latest = max(person, key=age_rank)
        current.append(latest)
        superseded += [
            SupersededSubmission(s.line_number, s.application_id, latest.application_id)
            for s in person
            if s is not latest
        ]
    current.sort(key=lambda s: s.line_number)
    superseded.sort(key=lambda s: s.line_number)
    return current, superseded, rejected


def group_people(submissions: list[Submission]) -> list[list[Submission]]:
    """Group submissions by person: same name plus a shared email or phone, following chains."""
    people = []
    for group in group_by_shared_keys(submissions, contact_keys):
        if len({birth_date(s) for s in group} - {None}) <= 1:
            people.append(group)
        else:
            # The chain reaches two birth dates, so it covers more than one person. Within it,
            # only submissions with the very same birth date (or all without one) stay together.
            people += group_by_shared_keys(
                group, lambda s: [(key, birth_date(s)) for key in contact_keys(s)]
            )
    return people


def group_by_shared_keys(
    submissions: list[Submission], keys_of: Callable[[Submission], list]
) -> list[list[Submission]]:
    """Put submissions in one group when they share a key, directly or through others."""
    parent = list(range(len(submissions)))

    def root(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]  # shorten the path for next time
            index = parent[index]
        return index

    first_with_key: dict[Hashable, int] = {}
    for index, submission in enumerate(submissions):
        for key in keys_of(submission):
            other = first_with_key.setdefault(key, index)
            parent[root(index)] = root(other)

    groups: dict[int, list[Submission]] = {}
    for index, submission in enumerate(submissions):
        groups.setdefault(root(index), []).append(submission)
    return list(groups.values())


def contact_keys(submission: Submission) -> list[tuple[str, str, str]]:
    applicant = submission.record["applicant"]
    name = clean_text(applicant["name"])
    keys = []
    email = "".join(clean_text(applicant.get("email")).split())
    if "@" in email:  # "n/a" and the like are not addresses
        keys.append((name, "email", email))
    digits = "".join(
        str(unicodedata.decimal(c)) for c in clean_text(applicant.get("phone")) if c.isdecimal()
    )
    if len(digits) >= SHORTEST_PHONE:
        keys.append((name, "phone", digits[-MATCHED_PHONE_DIGITS:]))
    return keys


def birth_date(submission: Submission) -> date | None:
    try:
        return date.fromisoformat(clean_text(submission.record["applicant"].get("date_of_birth")))
    except ValueError:
        return None


def submitted_time(submission: Submission) -> datetime | None:
    """The submission time, or None if it is missing, unreadable or has no offset."""
    value = submission.record.get("submitted_at")
    if not isinstance(value, str):
        return None
    try:
        time = datetime.fromisoformat(value.strip())
    except ValueError:
        return None
    return time if time.utcoffset() is not None else None


def age_rank(submission: Submission) -> tuple[bool, datetime, int]:
    """Sorts older submissions first: unusable times, then by time, then by line."""
    time = submitted_time(submission)
    return (time is not None, time or OLDEST, submission.line_number)


def find_reused_ids(people: list[list[Submission]]) -> list[RejectedLine]:
    """Reject each line whose application id an earlier line of a different person already uses."""
    owners: dict[str, tuple[int, int]] = {}  # application id -> (person, line number)
    reused = []
    numbered = [(number, s) for number, person in enumerate(people) for s in person]
    for number, submission in sorted(numbered, key=lambda pair: pair[1].line_number):
        owner, line_number = owners.setdefault(submission.application_id, (number, submission.line_number))
        if owner != number:
            reason = f"application_id already used by a different person on line {line_number}"
            reused.append(RejectedLine(submission.line_number, submission.application_id, reason))
    return reused

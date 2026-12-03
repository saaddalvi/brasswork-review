"""Work out which submissions come from the same person, and which one is current."""

import unicodedata
from collections.abc import Callable, Hashable
from dataclasses import dataclass
from datetime import date, datetime, timezone

from brasswork.cleaning import clean_text, read_date
from brasswork.ingest import RejectedLine, Submission

MATCHED_PHONE_DIGITS = 10
SHORTEST_PHONE = 7  # digits
OLDEST = datetime.min.replace(tzinfo=timezone.utc)


@dataclass
class SupersededSubmission:
    line_number: int
    application_id: str
    replaced_by: str
    time_unusable: bool  # its submission time cannot be read, so it was ranked oldest
    record: dict  # the submission as it was read


def resolve_repeats(
    submissions: list[Submission],
) -> tuple[list[Submission], list[SupersededSubmission], list[RejectedLine]]:
    """Return the current applications, the superseded submissions and any more rejected lines."""
    rejected: list[RejectedLine] = []
    # A rejected line must not affect how the others are grouped, so reject one line at a
    # time and group again without it.
    people = group_people(submissions)
    while reused := find_reused_id(people):
        rejected.append(reused)
        submissions = [s for s in submissions if s.line_number != reused.line_number]
        people = group_people(submissions)

    current = []
    superseded = []
    for person in people:
        latest = max(person, key=recency_rank)
        current.append(latest)
        superseded += [
            SupersededSubmission(
                s.line_number, s.application_id, latest.application_id, submitted_time(s) is None, s.record
            )
            for s in person
            if s is not latest
        ]
    current.sort(key=lambda s: s.line_number)
    superseded.sort(key=lambda s: s.line_number)
    return current, superseded, rejected


def group_people(submissions: list[Submission]) -> list[list[Submission]]:
    """Group submissions by person: same name plus a shared email or phone, following chains."""
    people = []
    for chain in group_by_shared_keys(submissions, contact_keys):
        if len({birth_date(s) for s in chain} - {None}) <= 1:
            people.append(chain)
        else:
            people += split_by_birth_date(chain)
    return people


def split_by_birth_date(chain: list[Submission]) -> list[list[Submission]]:
    """Split a chain of matches that reaches two or more birth dates, so covers several people.

    Submissions without a birth date join the date they match. If they match more than one,
    there is no telling whose they are, so they are kept apart from all of them.
    """
    assumed = {s.line_number: birth_date(s) for s in chain}

    def keys_with_date(submission: Submission) -> list:
        return [(key, assumed[submission.line_number]) for key in contact_keys(submission)]

    dated = [s for s in chain if birth_date(s)]
    undated = [s for s in chain if not birth_date(s)]
    for group in group_by_shared_keys(undated, contact_keys):
        keys = {key for s in group for key in contact_keys(s)}
        matched_dates = {birth_date(s) for s in dated if keys.intersection(contact_keys(s))}
        if len(matched_dates) == 1:
            (matched,) = matched_dates
            assumed.update({s.line_number: matched for s in group})
    return group_by_shared_keys(chain, keys_with_date)


def group_by_shared_keys(
    submissions: list[Submission], keys_of: Callable[[Submission], list]
) -> list[list[Submission]]:
    """Put submissions in one group when they share a key, directly or through others.

    For example, if A and B share an email, and B and C share a phone, A, B and C are one group.
    Each submission points to another in its group; following the pointers ends at the
    group's "root", so two submissions are in the same group when they reach the same root.
    """
    points_to = list(range(len(submissions)))

    def root(index: int) -> int:
        while points_to[index] != index:
            index = points_to[index]
        return index

    first_with_key: dict[Hashable, int] = {}
    for index, submission in enumerate(submissions):
        for key in keys_of(submission):
            other = first_with_key.setdefault(key, index)
            points_to[root(index)] = root(other)  # join the two groups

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
    # "0", "0000000000" and the like are placeholders, not phone numbers.
    if len(digits) >= SHORTEST_PHONE and len(set(digits)) > 1:
        keys.append((name, "phone", digits[-MATCHED_PHONE_DIGITS:]))
    return keys


def birth_date(submission: Submission) -> date | None:
    return read_date(submission.record["applicant"].get("date_of_birth"))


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


def recency_rank(submission: Submission) -> tuple[bool, datetime, int]:
    """Sorts older submissions first: unusable times, then by time, then by line."""
    time = submitted_time(submission)
    return (time is not None, time or OLDEST, submission.line_number)


def find_reused_id(people: list[list[Submission]]) -> RejectedLine | None:
    """The first line whose application id an earlier line of a different person already uses."""
    owners: dict[str, tuple[int, int]] = {}  # application id -> (person, line number)
    numbered = [(person, s) for person, group in enumerate(people) for s in group]
    for person, submission in sorted(numbered, key=lambda pair: pair[1].line_number):
        owner, line_number = owners.setdefault(submission.application_id, (person, submission.line_number))
        if owner != person:
            reason = f"application_id already used by a different person on line {line_number}"
            return RejectedLine(submission.line_number, submission.application_id, reason)
    return None

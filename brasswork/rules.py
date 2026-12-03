"""Check each current application against the makerspace's rules. No model is involved."""

from dataclasses import dataclass
from datetime import date
from zoneinfo import ZoneInfo

from brasswork.areas import AreasFile, WorkArea
from brasswork.cleaning import clean_text, read_date
from brasswork.ingest import Submission
from brasswork.schedule import find_zone, overlap, read_weekly_time

PASS = "pass"
FAIL = "fail"
UNCLEAR = "unclear"

OLDEST_POSSIBLE_AGE = 120
NEEDED_OVERLAP = 60  # minutes a window must share with an open slot
NO_GUARDIAN = "a named guardian is needed and none is given"  # in the detail of that age failure
LONGEST_SHOWN_VALUE = 40  # characters of a typed value repeated in a detail
# Typed where a name should be. Compared on letters only, so "N/A" and "n.a." both read "na".
NOT_NAMES = {"", "na", "nil", "none", "null"}


@dataclass
class RuleCheck:
    application_id: str
    area_id: str
    check: str
    result: str
    detail: str


def check_applications(submissions: list[Submission], areas_file: AreasFile) -> list[RuleCheck]:
    return [check for s in submissions for check in checks_for(s, areas_file)]


def checks_for(submission: Submission, areas_file: AreasFile) -> list[RuleCheck]:
    checks = []
    for requested in distinct_areas(submission.record["requested_areas"]):
        area = areas_file.find(requested)
        area_id = area.area_id if area else requested
        results = {"area_open": check_area_open(area, requested)}
        if area and area.status == "open":  # nothing else matters for other areas
            results["age"] = check_age(submission, area, areas_file.export_date)
            results["induction"] = check_induction(submission, area, areas_file.export_date)
            results["availability"] = check_availability(submission, area, areas_file)
        checks += [
            RuleCheck(submission.application_id, area_id, check, result, detail)
            for check, (result, detail) in results.items()
        ]
    return checks


def distinct_areas(requested: list[str]) -> list[str]:
    """The requested area ids in the order asked, without blanks or repeats."""
    distinct: dict[str, str] = {}
    for area_id in requested:
        key = clean_text(area_id)
        if key:
            distinct.setdefault(key, area_id.strip())
    return list(distinct.values())


def check_area_open(area: WorkArea | None, requested: str) -> tuple[str, str]:
    if area is None:
        return FAIL, f"Unknown area: {requested} is not in the areas file."
    if area.status == "open":
        return PASS, f"{area.name} is open."
    until = f" until {area.closed_until}" if area.closed_until else ""
    return FAIL, f"{area.name} is {area.status}{until}."


def check_age(submission: Submission, area: WorkArea, export_date: date) -> tuple[str, str]:
    applicant = submission.record["applicant"]
    typed = applicant.get("date_of_birth")
    stated = applicant.get("stated_age")
    stated_note = "" if is_blank(stated) else f" (stated age {shown(stated)})"
    if is_blank(typed):
        return UNCLEAR, f"Birth date is missing{stated_note}."
    born = read_date(typed)
    if born is None or born > export_date or age_on(born, export_date) > OLDEST_POSSIBLE_AGE:
        return UNCLEAR, f"Birth date {shown(typed)} is not a possible date{stated_note}."

    age = age_on(born, export_date)
    if not is_blank(stated) and not stated_age_agrees(stated, age):
        return UNCLEAR, (
            f"Stated age {shown(stated)} disagrees with birth date {born}, "
            f"which makes them {age} on {export_date}."
        )
    on_date = f"Age {age} on {export_date}"
    if age < area.min_age:
        return FAIL, f"{on_date}: under the minimum age of {area.min_age}."
    if age >= area.guardian_below:
        return PASS, f"{on_date} meets the minimum age of {area.min_age}."
    if not has_named_guardian(submission):
        return FAIL, f"{on_date}: under {area.guardian_below}, so {NO_GUARDIAN}."
    return PASS, f"{on_date} meets the minimum age of {area.min_age}; a guardian is named."


def is_blank(value: object) -> bool:
    return value is None or (isinstance(value, str) and not clean_text(value))


def age_on(born: date, day: date) -> int:
    """Whole years of age. Someone born on 29 February gets older on 1 March in other years."""
    had_birthday = (day.month, day.day) >= (born.month, born.day)
    return day.year - born.year - (0 if had_birthday else 1)


def stated_age_agrees(stated: object, age: int) -> bool:
    if isinstance(stated, str):
        return clean_text(stated) == str(age)
    return stated == age


def has_named_guardian(submission: Submission) -> bool:
    name = clean_text((submission.record.get("guardian") or {}).get("name"))
    return "".join(c for c in name if c.isalpha()) not in NOT_NAMES


def shown(value: object) -> str:
    """A typed value as repeated in a detail: short, and safe whatever was typed.

    Lists and objects are not written out, because a very deeply nested one would stop the run.
    """
    if isinstance(value, (list, dict)):
        return "(a list or object)"
    if isinstance(value, str) and len(value) > LONGEST_SHOWN_VALUE:
        value = value[:LONGEST_SHOWN_VALUE] + "..."
    return repr(value)


def check_induction(submission: Submission, area: WorkArea, export_date: date) -> tuple[str, str]:
    """Pass means a valid induction is already on record; fail means one must be booked."""
    code = clean_text(area.induction)
    typed_dates = [
        item.get("completed_on")
        for item in submission.record.get("inductions") or []
        if clean_text(item.get("induction")) == code
    ]
    completed = []
    unusable = []
    for typed in typed_dates:
        day = read_date(typed)
        if day and day <= export_date:
            completed.append(day)
        else:
            unusable.append(typed)

    latest = max(completed, default=None)
    if latest and export_date <= last_valid_day(latest):
        return PASS, f"{area.induction} completed on {latest} is valid through {last_valid_day(latest)}."
    if unusable:  # it might be the recent one, so a person has to look
        if is_blank(unusable[0]):
            return UNCLEAR, f"{area.induction} is on record without a completion date."
        return UNCLEAR, f"{area.induction} is on record with an unusable completion date: {shown(unusable[0])}."
    if latest:
        return FAIL, f"{area.induction} completed on {latest} expired after {last_valid_day(latest)}."
    return FAIL, f"No {area.induction} induction on record."


def last_valid_day(completed: date) -> date:
    """The 12-month anniversary. For 29 February that is 28 February of the next year."""
    day = 28 if (completed.month, completed.day) == (2, 29) else completed.day
    return completed.replace(year=completed.year + 1, day=day)


def check_availability(submission: Submission, area: WorkArea, areas_file: AreasFile) -> tuple[str, str]:
    """Pass means one window overlaps one open slot long enough, in the week from the export date."""
    availability = submission.record.get("availability") or {}
    windows = availability.get("windows") or []
    typed_zone = availability.get("timezone")
    zone = find_zone(typed_zone)
    if zone:
        zone_problem = ""
    elif is_blank(typed_zone):
        zone_problem = "Time zone is missing."
    else:
        zone_problem = f"Time zone {shown(typed_zone)} is not known."

    if not windows:
        note = "" if is_blank(availability.get("notes")) else "There is a written availability note to read."
        return UNCLEAR, join_sentences("No availability windows are given.", zone_problem, note)
    if zone:
        return compare_windows(windows, zone, area, areas_file)

    # Say what the answer would be in the makerspace's own zone, but leave a person to confirm it.
    makerspace = areas_file.slot_zone
    result, detail = compare_windows(windows, makerspace, area, areas_file)
    would = {PASS: "they would fit", FAIL: "they would not fit", UNCLEAR: "it cannot be told whether they fit"}
    return UNCLEAR, f"{zone_problem} If the times are in {makerspace.key}, {would[result]}: {detail}"


def join_sentences(*sentences: str) -> str:
    return " ".join(sentence for sentence in sentences if sentence)


def compare_windows(windows: list[dict], zone: ZoneInfo, area: WorkArea, areas_file: AreasFile) -> tuple[str, str]:
    """Compare the typed windows, taken to be in zone, with the area's open slots."""
    if not area.open_slots:
        return FAIL, "The area has no open slots."

    readable = []
    unreadable = []
    for item in windows:
        window = read_weekly_time(item.get("day"), item.get("from"), item.get("to"))
        if window:
            readable.append(window)
        else:
            unreadable.append(item)

    makerspace = areas_file.slot_zone
    best = None
    for window in readable:
        for slot in area.open_slots:
            found = overlap(window, zone, slot, makerspace, areas_file.export_date)
            if found and (best is None or found.minutes > best.minutes):
                best = found

    if best and best.minutes >= NEEDED_OVERLAP:
        if zone.key == makerspace.key:
            return PASS, f"{best.window} overlaps the {best.slot} slot ({makerspace.key}) by {best.minutes} minutes."
        return PASS, (
            f"{best.window} ({zone.key}) is {best.converted} in {makerspace.key} "
            f"and overlaps the {best.slot} slot by {best.minutes} minutes."
        )

    needed = f"overlaps an open slot by {NEEDED_OVERLAP} minutes"
    if unreadable:  # it might be one that fits, so a person has to look
        counted = "1 window" if len(unreadable) == 1 else f"{len(unreadable)} windows"
        first = ", ".join(f"{part} {shown_part(unreadable[0].get(part))}" for part in ("day", "from", "to"))
        others = f"No other window {needed}." if readable else ""
        return UNCLEAR, join_sentences(f"{counted} cannot be read, the first being {first}.", others)
    longest = best.minutes if best else 0
    return FAIL, f"No window {needed}; the longest overlap is {longest} minutes."


def shown_part(value: object) -> str:
    return "missing" if is_blank(value) else shown(value)

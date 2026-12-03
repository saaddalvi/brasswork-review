"""Weekly times, such as "Sat 10:00-16:00", in a time zone, and how long they overlap."""

import re
import zoneinfo
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from functools import cache
from zoneinfo import ZoneInfo

from brasswork.cleaning import clean_text

FULL_DAY_NAMES = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
# Both "sat" and "saturday", numbered as date.weekday() numbers them.
DAY_NUMBERS = {name: number for number, name in enumerate(FULL_DAY_NAMES)}
DAY_NUMBERS.update({name[:3]: number for number, name in enumerate(FULL_DAY_NAMES)})
MINUTES_IN_A_DAY = 24 * 60
NOT_PLACES = {"localtime", "posixrules", "factory"}  # entries some computers list beside real zones


@dataclass
class WeeklyTime:
    weekday: int  # 0 is Monday
    start: int  # minutes after midnight
    end: int  # minutes after midnight; if it is before start, it is on the next day

    def __str__(self) -> str:
        return f"{FULL_DAY_NAMES[self.weekday][:3].title()} {clock(self.start)}-{clock(self.end)}"


@dataclass
class Overlap:
    minutes: int
    window: WeeklyTime  # as given, in the applicant's zone
    slot: WeeklyTime  # in the makerspace's zone
    converted: WeeklyTime  # the window in the makerspace's zone, on the date compared


def clock(minutes: int) -> str:
    return f"{minutes // 60:02}:{minutes % 60:02}"


def read_weekly_time(day: object, start: object, end: object) -> WeeklyTime | None:
    """A typed day and two times, or None if they cannot be understood or cover no time."""
    weekday = DAY_NUMBERS.get(clean_text(day))
    start_minutes, end_minutes = read_clock(start), read_clock(end)
    if weekday is None or start_minutes is None or end_minutes is None:
        return None
    if start_minutes == MINUTES_IN_A_DAY or start_minutes == end_minutes:
        return None
    return WeeklyTime(weekday, start_minutes, end_minutes)


def read_clock(value: object) -> int | None:
    """A typed time such as 09:30, as minutes after midnight. 24:00 is the end of the day."""
    match = re.fullmatch(r"(\d{1,2}):(\d\d)", clean_text(value))
    if not match:
        return None
    hours, minutes = int(match[1]), int(match[2])
    total = hours * 60 + minutes
    return total if minutes <= 59 and total <= MINUTES_IN_A_DAY else None


def find_zone(name: object) -> ZoneInfo | None:
    """The time zone with this IANA name, ignoring capitals and stray spacing, or None."""
    known = zone_names().get(clean_text(name))
    return ZoneInfo(known) if known else None


@cache
def zone_names() -> dict[str, str]:
    """Every zone this computer knows, by cleaned name. Only these are ever opened."""
    return {clean_text(n): n for n in zoneinfo.available_timezones() if clean_text(n) not in NOT_PLACES}


def overlap(window: WeeklyTime, window_zone: ZoneInfo, slot: WeeklyTime, slot_zone: ZoneInfo,
            week_start: date) -> Overlap | None:
    """The longest overlap of the window with the slot in the week starting on week_start, if any."""
    longest = None
    for slot_start, slot_end in occurrences(slot, slot_zone, week_start, days=7):
        # A window dated just outside the week can still reach into it: zones are up to about a
        # day apart and a time can run past midnight. So take 2 extra days on each side.
        for start, end in occurrences(window, window_zone, week_start - timedelta(days=2), days=2 + 7 + 2):
            minutes = int((min(end, slot_end) - max(start, slot_start)).total_seconds() // 60)
            if minutes > 0 and (longest is None or minutes > longest.minutes):
                longest = Overlap(minutes, window, slot, as_weekly(start, end, slot_zone))
    return longest


def occurrences(weekly: WeeklyTime, zone: ZoneInfo, first: date, days: int) -> list[tuple[datetime, datetime]]:
    """The start and end, in UTC, of each time it happens on the days from first."""
    end = weekly.end
    if end < weekly.start:  # it runs past midnight
        end += MINUTES_IN_A_DAY
    found = []
    for offset in range(days):
        day = first + timedelta(days=offset)
        if day.weekday() == weekly.weekday:
            found.append((moment(day, weekly.start, zone), moment(day, end, zone)))
    return found


def moment(day: date, minutes: int, zone: ZoneInfo) -> datetime:
    """The clock time that many minutes after the day's midnight, in UTC."""
    local = datetime.combine(day, time(), tzinfo=zone) + timedelta(minutes=minutes)
    return local.astimezone(timezone.utc)


def as_weekly(start: datetime, end: datetime, zone: ZoneInfo) -> WeeklyTime:
    start, end = start.astimezone(zone), end.astimezone(zone)
    return WeeklyTime(start.weekday(), start.hour * 60 + start.minute, end.hour * 60 + end.minute)

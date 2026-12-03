"""Read areas.json: the work areas, their rules and the date everything is judged on."""

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfo

from brasswork.cleaning import clean_text
from brasswork.schedule import WeeklyTime, find_zone, read_weekly_time


@dataclass
class WorkArea:
    area_id: str
    name: str
    status: str
    closed_until: str
    min_age: int
    guardian_below: int
    induction: str
    open_slots: list[WeeklyTime]


@dataclass
class AreasFile:
    export_date: date
    slot_zone: ZoneInfo  # the makerspace's time zone
    areas: dict[str, WorkArea]  # by cleaned area id

    def find(self, area_id: str) -> WorkArea | None:
        return self.areas.get(clean_text(area_id))


def read_areas(path: Path) -> AreasFile:
    """Read the areas file. Raises ValueError, saying what is wrong, if it cannot be used."""
    try:
        content = json.loads(path.read_text(encoding="utf-8-sig"))
        areas = [read_area(item) for item in content["areas"]]
        export_date = date.fromisoformat(content["as_of"])
        if export_date.year in (date.min.year, date.max.year):  # no room to count weeks and years
            raise ValueError(f"as_of {export_date} is at the very edge of the calendar")
        slot_zone = find_zone(content["slot_timezone"])
        if slot_zone is None:
            raise ValueError("slot_timezone is not a known time zone")
        return AreasFile(export_date, slot_zone, {clean_text(a.area_id): a for a in areas})
    except KeyError as error:
        raise ValueError(f"{path.name}: missing {error}") from error
    except (ValueError, TypeError, AttributeError, ArithmeticError, RecursionError) as error:
        raise ValueError(f"{path.name}: {error}") from error


def read_area(item: dict) -> WorkArea:
    area_id = required_text(item, "area_id")
    status = required_text(item, "status")
    # Only an open area's hours are ever compared, so only those have to be readable.
    slots = item["open_slots"] if status == "open" else []
    return WorkArea(
        area_id=area_id,
        name=required_text(item, "name"),
        status=status,
        closed_until=item.get("closed_until") or "",
        min_age=int(item["min_age"]),
        guardian_below=int(item["guardian_below"]),
        induction=required_text(item, "induction"),
        open_slots=[required_slot(slot) for slot in slots],
    )


def required_text(item: dict, key: str) -> str:
    value = item[key]
    if not isinstance(value, str) or not clean_text(value):
        raise ValueError(f"an area has no usable {key}")
    return value


def required_slot(value: object) -> WeeklyTime:
    """One opening time, written as [day, from, to]."""
    slot = read_weekly_time(*value) if isinstance(value, list) and len(value) == 3 else None
    if slot is None:
        raise ValueError("an area has an unusable open slot; each must be [day, from, to]")
    return slot

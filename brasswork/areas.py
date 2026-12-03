"""Read areas.json: the work areas, their rules and the date everything is judged on."""

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from brasswork.cleaning import clean_text


@dataclass
class WorkArea:
    area_id: str
    name: str
    status: str
    closed_until: str
    min_age: int
    guardian_below: int
    induction: str


@dataclass
class AreasFile:
    export_date: date
    areas: dict[str, WorkArea]  # by cleaned area id

    def find(self, area_id: str) -> WorkArea | None:
        return self.areas.get(clean_text(area_id))


def read_areas(path: Path) -> AreasFile:
    """Read the areas file. Raises ValueError, saying what is wrong, if it cannot be used."""
    try:
        content = json.loads(path.read_text(encoding="utf-8-sig"))
        areas = [
            WorkArea(
                area_id=required_text(item, "area_id"),
                name=required_text(item, "name"),
                status=required_text(item, "status"),
                closed_until=item.get("closed_until") or "",
                min_age=int(item["min_age"]),
                guardian_below=int(item["guardian_below"]),
                induction=required_text(item, "induction"),
            )
            for item in content["areas"]
        ]
        return AreasFile(date.fromisoformat(content["as_of"]), {clean_text(a.area_id): a for a in areas})
    except KeyError as error:
        raise ValueError(f"{path.name}: missing {error}") from error
    except (ValueError, TypeError, AttributeError, ArithmeticError, RecursionError) as error:
        raise ValueError(f"{path.name}: {error}") from error


def required_text(item: dict, key: str) -> str:
    value = item[key]
    if not isinstance(value, str) or not clean_text(value):
        raise ValueError(f"an area has no usable {key}")
    return value

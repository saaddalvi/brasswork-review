"""The pipeline command: read an input folder and write the output files."""

import argparse
import csv
import sys
from pathlib import Path

from brasswork.areas import read_areas
from brasswork.identity import resolve_repeats
from brasswork.ingest import read_applications
from brasswork.rules import check_applications


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python3 -m brasswork", description="Process Brasswork applications.")
    parser.add_argument("--input", required=True, type=Path, help="folder holding applications.jsonl and areas.json")
    parser.add_argument("--output", required=True, type=Path, help="folder to write the results to")
    parser.add_argument("--offline", action="store_true", help="make no network calls and need no key")
    args = parser.parse_args(argv)

    try:
        submissions, rejected = read_applications(args.input / "applications.jsonl")
        areas_file = read_areas(args.input / "areas.json")
    except (OSError, ValueError) as error:
        print(f"Cannot read the input: {error}", file=sys.stderr)
        return 1

    current, superseded, reused = resolve_repeats(submissions)
    rejected = sorted(rejected + reused, key=lambda line: line.line_number)

    checks = check_applications(current, areas_file)

    try:
        args.output.mkdir(parents=True, exist_ok=True)
        write_csv(
            args.output / "rejected.csv",
            ["line_number", "application_id", "reason"],
            [[line.line_number, line.application_id, line.reason] for line in rejected],
        )
        write_csv(
            args.output / "superseded.csv",
            ["application_id", "replaced_by"],
            [[s.application_id, s.replaced_by] for s in superseded],
        )
        write_csv(
            args.output / "rule_checks.csv",
            ["application_id", "area_id", "check", "result", "detail"],
            [[c.application_id, c.area_id, c.check, c.result, c.detail] for c in checks],
        )
    except OSError as error:
        print(f"Cannot write the output: {error}", file=sys.stderr)
        return 1

    print(f"Lines read: {len(rejected) + len(superseded) + len(current)}")
    print(f"Rejected lines: {len(rejected)}")
    print(f"Superseded submissions: {len(superseded)}")
    print(f"Current applications: {len(current)}")
    print(f"Results written to {args.output}")
    return 0


def write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    with open(path, "w", newline="", encoding="utf-8", errors="backslashreplace") as file:
        writer = csv.writer(file)
        writer.writerow(header)
        writer.writerows(rows)

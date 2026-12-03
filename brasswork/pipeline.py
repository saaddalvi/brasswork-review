"""The pipeline command: read an input folder and write the output files."""

import argparse
import csv
import json
import os
import sys
from dataclasses import asdict
from pathlib import Path

from brasswork.areas import AreasFile, read_areas
from brasswork.drafting import BY_CODE_AFTER_FAILURE, Draft, offline_draft
from brasswork.identity import SupersededSubmission, resolve_repeats
from brasswork.ingest import Submission, read_applications
from brasswork.model_client import read_settings
from brasswork.model_drafting import ModelDrafter
from brasswork.rules import RuleCheck, check_applications

PROGRESS_EVERY = 10  # applications, when a model makes drafting slow


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python3 -m brasswork", description="Process Brasswork applications.")
    parser.add_argument("--input", required=True, type=Path, help="folder holding applications.jsonl and areas.json")
    parser.add_argument("--output", required=True, type=Path, help="folder to write the results to")
    parser.add_argument("--offline", action="store_true", help="make no network calls and need no key")
    args = parser.parse_args(argv)

    try:
        drafter = None if args.offline else ModelDrafter(read_settings(os.environ))
    except ValueError as error:
        print(f"Cannot use the model: {error}. Set it as .env.example shows, or add --offline.", file=sys.stderr)
        return 1

    try:
        submissions, rejected = read_applications(args.input / "applications.jsonl")
        areas_file = read_areas(args.input / "areas.json")
    except (OSError, ValueError) as error:
        print(f"Cannot read the input: {error}", file=sys.stderr)
        return 1

    current, superseded, reused = resolve_repeats(submissions)
    rejected = sorted(rejected + reused, key=lambda line: line.line_number)

    checks = check_applications(current, areas_file)
    drafts = draft_all(current, superseded, areas_file, checks, drafter)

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
        write_jsonl(args.output / "drafts.jsonl", [asdict(draft) for draft in drafts])
        # So that the review app shows what was checked and drafted, without reading the input again.
        write_jsonl(
            args.output / "current_applications.jsonl",
            [{**s.record, "application_id": s.application_id} for s in current],
        )
        # So that staff can check in the review app that nothing was wrongly set aside.
        write_jsonl(
            args.output / "superseded_submissions.jsonl",
            [{"line_number": s.line_number, "application_id": s.application_id, "replaced_by": s.replaced_by,
              "submission": s.record} for s in superseded],
        )
    except OSError as error:
        print(f"Cannot write the output: {error}", file=sys.stderr)
        return 1

    print(f"Lines read: {len(rejected) + len(superseded) + len(current)}")
    print(f"Rejected lines: {len(rejected)}")
    print(f"Superseded submissions: {len(superseded)}")
    print(f"Current applications: {len(current)}")
    print(f"Drafts: {len(drafts)}, of which {sum(d.needs_review for d in drafts)} need review")
    if drafter:
        fallbacks = sum(d.drafted_by == BY_CODE_AFTER_FAILURE for d in drafts)
        print(f"Drafted by the model: {len(drafts) - fallbacks}, offline fallback: {fallbacks}")
        if drafter.last_failure:
            print(f"The latest model failure: {drafter.last_failure}.")
    print(f"Results written to {args.output}")
    return 0


def draft_all(current: list[Submission], superseded: list[SupersededSubmission], areas_file: AreasFile,
              checks: list[RuleCheck], drafter: ModelDrafter | None) -> list[Draft]:
    """One draft for each current application; offline when there is no model drafter."""
    # Current applications belong to different people, so their ids differ.
    own_checks: dict[str, list[RuleCheck]] = {s.application_id: [] for s in current}
    for check in checks:
        own_checks[check.application_id].append(check)
    in_doubt = {s.replaced_by for s in superseded if s.time_unusable}
    draft = drafter.draft if drafter else offline_draft
    drafts = []
    for number, s in enumerate(current, start=1):
        drafts.append(draft(s, areas_file, own_checks[s.application_id], s.application_id in in_doubt))
        if drafter and (number % PROGRESS_EVERY == 0 or number == len(current)):
            print(f"Drafted {number} of {len(current)}", flush=True)
    return drafts


def write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    with open(path, "w", newline="", encoding="utf-8", errors="backslashreplace") as file:
        writer = csv.writer(file)
        writer.writerow(header)
        writer.writerows(rows)


def write_jsonl(path: Path, records: list[dict]) -> None:
    """One JSON object per line. Text outside ASCII is escaped, so any typed text can be written."""
    with open(path, "w", encoding="utf-8", newline="\n") as file:
        for record in records:
            file.write(json.dumps(record) + "\n")

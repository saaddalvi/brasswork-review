"""The evaluation command: draft the labelled sample as the pipeline would, and measure it.

Each model's raw results are saved in a file of their own, and eval.md is written from every
saved file, so that models evaluated one at a time appear side by side.
"""

import argparse
import hashlib
import json
import os
import re
import sys
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from brasswork.areas import AreasFile, read_areas
from brasswork.drafting import BY_CODE, BY_MODEL, offline_draft
from brasswork.eval_report import write_report
from brasswork.labelled import LabelledSample, read_sample
from brasswork.model_client import read_settings
from brasswork.model_drafting import ModelDrafter
from brasswork.pipeline import PROGRESS_EVERY

RUNS = 3  # enough to show whether the drafts change
RESULTS_FOLDER = "eval"  # inside the output folder


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python3 -m brasswork.evaluate",
                                     description="Measure the drafting step on the labelled sample.")
    parser.add_argument("--input", required=True, type=Path, help="folder holding labelled_sample.jsonl and areas.json")
    parser.add_argument("--output", required=True, type=Path, help="folder to write eval.md and the raw results to")
    parser.add_argument("--offline", action="store_true", help="evaluate the offline drafter; no network, no key")
    parser.add_argument("--runs", type=int, default=RUNS, help=f"times to draft the whole sample (default {RUNS})")
    args = parser.parse_args(argv)
    if args.runs < 1:
        parser.error("--runs must be at least 1")

    try:
        settings = None if args.offline else read_settings(os.environ)
    except ValueError as error:
        print(f"Cannot use the model: {error}. Set it as .env.example shows, or add --offline.", file=sys.stderr)
        return 1

    try:
        areas_file = read_areas(args.input / "areas.json")
        sample = read_sample(args.input / "labelled_sample.jsonl", areas_file)
    except (OSError, ValueError) as error:
        print(f"Cannot read the input: {error}", file=sys.stderr)
        return 1

    model = settings.model if settings else ""
    run_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    folder = args.output / RESULTS_FOLDER
    path = folder / results_name(model)
    runs: list[list[dict]] = []
    for number in range(1, args.runs + 1):
        # A new drafter for each run, so one run giving up on the endpoint does not decide the next.
        drafter = ModelDrafter(settings) if settings else None
        entries = draft_sample(sample, areas_file, drafter, f"Run {number} of {args.runs}")
        if drafter and not any(entry["draft"]["drafted_by"] == BY_MODEL for entry in entries):
            kept = f"The {len(runs)} earlier runs are saved" if runs else "No results were saved"
            print(f"The model drafted nothing in run {number}: {drafter.last_failure}. {kept}.", file=sys.stderr)
            return 1
        runs.append(entries)
        # Saved after every run, so that an interrupted evaluation keeps the runs it finished.
        results = {"model": model, "run_at": run_at, "sample_fingerprint": sample.fingerprint, "runs": runs}
        try:
            folder.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8", newline="\n")
            write_report(args.output / "eval.md", folder, sample)
        except OSError as error:
            print(f"Cannot write the output: {error}", file=sys.stderr)
            return 1

    print(f"Raw results saved to {path}")
    print(f"Report written to {args.output / 'eval.md'}")
    return 0


def draft_sample(sample: LabelledSample, areas_file: AreasFile, drafter: ModelDrafter | None, label: str) -> list[dict]:
    """One draft of every sample, each with the seconds it took."""
    draft_one = drafter.draft if drafter else offline_draft
    entries = []
    for number, case in enumerate(sample.cases, start=1):
        started = time.perf_counter()
        # The sample has no applicant or areas to check, so there are no rule checks.
        draft = draft_one(case.submission, areas_file, [], False)
        seconds = time.perf_counter() - started
        entries.append({"sample_id": case.submission.application_id, "seconds": seconds, "draft": asdict(draft)})
        if drafter and (number % PROGRESS_EVERY == 0 or number == len(sample.cases)):
            print(f"{label}: drafted {number} of {len(sample.cases)}", flush=True)
    return entries


def results_name(model: str) -> str:
    """The file holding one model's raw results. An empty model name means the offline drafter."""
    if not model:
        return f"{BY_CODE}.json"
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", model)[-80:]
    if safe != model.lower():  # two different names must not share a file, even where case is ignored
        safe += "-" + hashlib.sha256(model.encode("utf-8", "backslashreplace")).hexdigest()[:8]
    return f"model-{safe}.json"


if __name__ == "__main__":
    sys.exit(main())

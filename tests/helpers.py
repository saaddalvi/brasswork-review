"""Helpers that run the pipeline command the way a staff member would."""

import csv
import json
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def submission(application_id, name="Asha Rao", email="asha@example.com", phone="", **extra):
    """One usable input line. Pass extra keyword arguments to add or replace fields."""
    record = {
        "application_id": application_id,
        "submitted_at": "2026-11-10T10:00:00+05:30",
        "applicant": {"name": name, "email": email, "phone": phone},
        "requested_areas": ["WOOD"],
    }
    record.update(extra)
    return record


def run_pipeline(tmp_path, lines):
    """Write the lines as applications.jsonl, run the command and return its result.

    A line may be a dict (written as JSON), a str or raw bytes (written as they are).
    """
    input_folder = tmp_path / "input"
    input_folder.mkdir(exist_ok=True)
    encoded = []
    for line in lines:
        if isinstance(line, dict):
            line = json.dumps(line)
        if isinstance(line, str):
            line = line.encode("utf-8")
        encoded.append(line + b"\n")
    (input_folder / "applications.jsonl").write_bytes(b"".join(encoded))
    return run_command("--input", input_folder, "--output", tmp_path / "output", "--offline")


def run_command(*arguments):
    return subprocess.run(
        [sys.executable, "-m", "brasswork", *map(str, arguments)],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
    )


def read_csv(tmp_path, name):
    with open(tmp_path / "output" / name, newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))

"""Helpers that run the pipeline command the way a staff member would."""

import csv
import json
import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def area(area_id, name, min_age=12, guardian_below=16, status="open", **extra):
    """One work area for areas.json."""
    return {
        "area_id": area_id,
        "name": name,
        "min_age": min_age,
        "guardian_below": guardian_below,
        "induction": f"IND-{area_id}",
        "open_slots": [["Sat", "10:00", "16:00"]],
        "status": status,
        **extra,
    }


AREAS = {
    "as_of": "2026-12-01",
    "slot_timezone": "Asia/Kolkata",
    "areas": [
        area("WOOD", "Woodshop", min_age=16, guardian_below=18),
        area("ELEC", "Electronics bench"),
        area("LASER", "Laser cutter", status="closed", closed_until="2027-02-15"),
    ],
}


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


def run_pipeline(tmp_path, lines, areas=AREAS, offline=True, env=None):
    """Write the lines as applications.jsonl, run the command and return its result.

    A line may be a dict (written as JSON), a str or raw bytes (written as they are).
    areas is written as areas.json; pass a str to write it as it is.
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
    (input_folder / "areas.json").write_text(areas if isinstance(areas, str) else json.dumps(areas))
    flags = ["--offline"] if offline else []
    return run_command("--input", input_folder, "--output", tmp_path / "output", *flags, env=env)


def run_command(*arguments, env=None):
    return subprocess.run(
        [sys.executable, "-m", "brasswork", *map(str, arguments)],
        cwd=PROJECT_ROOT,
        env=env,
        capture_output=True,
        text=True,
    )


def read_csv(tmp_path, name):
    with open(tmp_path / "output" / name, newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def read_jsonl(tmp_path, name):
    with open(tmp_path / "output" / name, encoding="utf-8") as file:
        return [json.loads(line) for line in file]


# Python runs this file at start-up. It makes any use of the network an error.
BLOCK_NETWORK = """
import sys

def refuse(event, args):
    if event.startswith("socket."):
        raise RuntimeError("network use: " + event)

sys.addaudithook(refuse)
"""


def environment_without_key_or_network(tmp_path):
    (tmp_path / "sitecustomize.py").write_text(BLOCK_NETWORK)
    kept = {name: value for name, value in os.environ.items() if not name.startswith("LLM_")}
    return {**kept, "PYTHONPATH": str(tmp_path)}

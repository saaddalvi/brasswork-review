"""Offline mode needs no key and no network, and writes every output file."""

import os
import subprocess
import sys
import time

from tests.helpers import PROJECT_ROOT, read_csv, read_jsonl, run_pipeline, submission

OUTPUT_FILES = {
    "rejected.csv", "superseded.csv", "rule_checks.csv", "drafts.jsonl", "current_applications.jsonl",
}
# Python runs this file at start-up. It makes any use of the network an error.
BLOCK_NETWORK = """
import sys
import time

def refuse(event, args):
    if event.startswith("socket."):
        raise RuntimeError("network use: " + event)

sys.addaudithook(refuse)
"""


def environment_without_key_or_network(tmp_path):
    (tmp_path / "sitecustomize.py").write_text(BLOCK_NETWORK)
    kept = {name: value for name, value in os.environ.items() if not name.startswith("LLM_")}
    return {**kept, "PYTHONPATH": str(tmp_path)}


def test_offline_mode_writes_every_file_with_no_key_and_no_network(tmp_path):
    environment = environment_without_key_or_network(tmp_path)
    blocked = subprocess.run([sys.executable, "-c", "import socket; socket.socket()"],
                             env=environment, capture_output=True, text=True)
    assert "network use" in blocked.stderr  # the block really is in force

    (tmp_path / "input").mkdir()
    for name in ["applications.jsonl", "areas.json"]:
        (tmp_path / "input" / name).write_bytes((PROJECT_ROOT / "data" / name).read_bytes())
    result = subprocess.run(
        [sys.executable, "-m", "brasswork", "--input", tmp_path / "input", "--output", tmp_path / "output",
         "--offline"],
        cwd=PROJECT_ROOT, env=environment, capture_output=True, text=True,
    )

    assert result.returncode == 0, result.stderr
    assert {path.name for path in (tmp_path / "output").iterdir()} == OUTPUT_FILES
    drafts = read_jsonl(tmp_path, "drafts.jsonl")
    current = read_jsonl(tmp_path, "current_applications.jsonl")
    assert [d["application_id"] for d in drafts] == [a["application_id"] for a in current]


def test_current_applications_are_written_as_typed_for_the_review_app(tmp_path):
    typed = submission("  APP-2 ", experience="I knit <b> \ud800.", extra_field={"kept": [1, None]})
    lines = [submission("APP-1"), typed]  # the same person, applying again
    assert run_pipeline(tmp_path, lines).returncode == 0

    (written,) = read_jsonl(tmp_path, "current_applications.jsonl")
    assert written == {**typed, "application_id": "APP-2"}


def test_a_very_deeply_nested_extra_field_never_stops_the_run(tmp_path):
    for depth in [500, 900, 990, 1000, 1500, 5000, 50000, 200000]:
        nested = "[" * depth + "]" * depth
        line = ('{"application_id": "APP-9", "applicant": {"name": "Ben", "email": "b@example.com"}, '
                '"requested_areas": ["WOOD"], "extra": ' + nested + "}")
        folder = tmp_path / str(depth)
        folder.mkdir()
        result = run_pipeline(folder, [line, submission("APP-1")])
        assert result.returncode == 0, result.stderr[-500:]
        ids = [a["application_id"] for a in read_jsonl(folder, "current_applications.jsonl")]
        assert "APP-1" in ids
        rejected = [row["application_id"] for row in read_csv(folder, "rejected.csv")]
        assert "APP-9" in ids or len(rejected) == 1


def test_very_long_awkward_text_is_drafted_quickly(tmp_path):
    texts = ["wood " * 100_000, "<a " * 100_000, "](" * 100_000, "ignore " * 100_000, "w" * 500_000]
    lines = [submission(f"APP-{n}", name=f"Person {n}", email=f"{n}@example.com", experience=text)
             for n, text in enumerate(texts)]
    started = time.monotonic()
    assert run_pipeline(tmp_path, lines).returncode == 0
    assert time.monotonic() - started < 20
    assert len(read_jsonl(tmp_path, "drafts.jsonl")) == len(texts)

import json

import pytest

from tests.helpers import read_csv, run_command, run_pipeline, submission


def test_broken_json_is_rejected_and_the_run_continues(tmp_path):
    result = run_pipeline(tmp_path, [submission("APP-1"), '{"application_id": "APP-2",', submission("APP-3", name="Ben Roy", email="ben@example.com")])

    assert result.returncode == 0, result.stderr
    [row] = read_csv(tmp_path, "rejected.csv")
    assert row["line_number"] == "2"
    assert row["application_id"] == ""
    assert "not valid JSON" in row["reason"]
    assert "Lines read: 3" in result.stdout
    assert "Rejected lines: 1" in result.stdout
    assert "Current applications: 2" in result.stdout


@pytest.mark.parametrize(
    "line, reason",
    [
        ("", "blank line"),
        ("   ", "blank line"),
        (b'{"application_id": "\xff"}', "not valid UTF-8"),
        ("[" * 100_000, "not valid JSON"),
        ('{"n": ' + "9" * 10_000 + "}", "not valid JSON"),
        ('["APP-1"]', "not a JSON object"),
        ('"APP-1"', "not a JSON object"),
        ("null", "not a JSON object"),
    ],
)
def test_a_line_that_is_not_a_json_object_is_rejected(tmp_path, line, reason):
    result = run_pipeline(tmp_path, [line, submission("APP-9")])

    assert result.returncode == 0, result.stderr
    [row] = read_csv(tmp_path, "rejected.csv")
    assert (row["line_number"], row["reason"]) == ("1", reason)
    assert "Current applications: 1" in result.stdout


@pytest.mark.parametrize(
    "changes, reason",
    [
        ({"application_id": None}, "missing application_id"),
        ({"application_id": "  "}, "missing application_id"),
        ({"application_id": 17}, "badly shaped: application_id is not text"),
        ({"applicant": None}, "missing applicant name"),
        ({"applicant": "Asha"}, "badly shaped: applicant is not an object"),
        ({"applicant": {"email": "a@example.com"}}, "missing applicant name"),
        ({"applicant": {"name": " ​ ", "email": "a@example.com"}}, "missing applicant name"),
        ({"applicant": {"name": ["Asha"], "email": "a@example.com"}}, "badly shaped: applicant.name is not text"),
        ({"applicant": {"name": "Asha", "email": "", "phone": "  "}}, "missing both email and phone"),
        ({"applicant": {"name": "Asha"}}, "missing both email and phone"),
        ({"applicant": {"name": "Asha", "phone": 7000012345}}, "badly shaped: applicant.phone is not text"),
        ({"requested_areas": None}, "missing requested area"),
        ({"requested_areas": []}, "missing requested area"),
        ({"requested_areas": [" "]}, "missing requested area"),
        ({"requested_areas": "WOOD"}, "badly shaped: requested_areas is not a list"),
        ({"requested_areas": [{"area_id": "WOOD"}]}, "badly shaped: requested_areas holds something that is not text"),
        ({"guardian": "Mum"}, "badly shaped: guardian is not an object"),
        ({"emergency_contact": []}, "badly shaped: emergency_contact is not an object"),
        ({"availability": "weekends"}, "badly shaped: availability is not an object"),
        ({"availability": {"windows": "Sat"}}, "badly shaped: availability.windows is not a list"),
        ({"availability": {"windows": ["Sat"]}}, "badly shaped: availability.windows holds something that is not an object"),
        ({"availability": {"notes": 3}}, "badly shaped: availability.notes is not text"),
        ({"experience": ["none"]}, "badly shaped: experience is not text"),
        ({"project_idea": {}}, "badly shaped: project_idea is not text"),
        ({"inductions": {}}, "badly shaped: inductions is not a list"),
        ({"inductions": ["IND-WOOD"]}, "badly shaped: inductions holds something that is not an object"),
    ],
)
def test_a_line_missing_a_required_field_or_badly_shaped_is_rejected(tmp_path, changes, reason):
    bad = submission("APP-1")
    bad.update(changes)
    result = run_pipeline(tmp_path, [submission("APP-9", name="Ben Roy", email="ben@example.com"), bad])

    assert result.returncode == 0, result.stderr
    [row] = read_csv(tmp_path, "rejected.csv")
    assert (row["line_number"], row["reason"]) == ("2", reason)
    expected_id = "" if "application_id" in changes else "APP-1"
    assert row["application_id"] == expected_id


@pytest.mark.parametrize(
    "changes",
    [
        {"guardian": None, "availability": None, "experience": None, "inductions": None},
        {"applicant": {"name": "Asha", "email": None, "phone": "+91 70000 12345"}},
        {"requested_areas": ["NOWHERE"], "submitted_at": 5},
        {"applicant": {"name": "Asha", "email": "a@example.com", "date_of_birth": 1990}},
        {"availability": {"windows": [{"day": 4}]}, "inductions": [{"completed_on": "soon"}]},
    ],
)
def test_other_oddities_do_not_reject_a_line(tmp_path, changes):
    odd = submission("APP-1")
    odd.update(changes)
    result = run_pipeline(tmp_path, [odd])

    assert result.returncode == 0, result.stderr
    assert read_csv(tmp_path, "rejected.csv") == []


def test_odd_characters_are_read_without_stopping_the_run(tmp_path):
    marked = "﻿".encode() + json.dumps(submission("APP-1")).encode() + b"\r"
    lone_surrogate = '{"application_id": "APP-\\ud800", "applicant": {"name": "Cy"}}'
    result = run_pipeline(tmp_path, [marked, lone_surrogate])

    assert result.returncode == 0, result.stderr
    [row] = read_csv(tmp_path, "rejected.csv")
    assert row["line_number"] == "2"


@pytest.mark.parametrize("missing", ["--input", "--output"])
def test_input_and_output_are_required(tmp_path, missing):
    arguments = {"--input": tmp_path, "--output": tmp_path / "output"}
    del arguments[missing]

    result = run_command(*[part for pair in arguments.items() for part in pair])

    assert result.returncode != 0
    assert missing in result.stderr


def test_a_missing_applications_file_is_explained(tmp_path):
    result = run_command("--input", tmp_path, "--output", tmp_path / "output", "--offline")

    assert result.returncode != 0
    assert "applications.jsonl" in result.stderr
    assert "Traceback" not in result.stderr


def test_an_output_folder_that_cannot_be_written_is_explained(tmp_path):
    (tmp_path / "output").write_text("a file, not a folder")

    result = run_pipeline(tmp_path, [submission("APP-1")])

    assert result.returncode != 0
    assert "Cannot write the output" in result.stderr
    assert "Traceback" not in result.stderr

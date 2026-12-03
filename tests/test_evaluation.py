"""The evaluation command: draft the labelled sample and write eval.md."""

import json
import subprocess
import sys

import pytest

from tests.fake_model import GOOD_REPLY, Answer, model, settings  # noqa: F401
from tests.helpers import AREAS, PROJECT_ROOT, environment_without_key_or_network


def labelled(sample_id, experience, tags, needs_review=False, project_idea=""):
    """One line of labelled_sample.jsonl."""
    return {"sample_id": sample_id, "experience": experience, "project_idea": project_idea,
            "expected_tags": tags, "expected_needs_review": needs_review}


# What the offline drafter makes of these is plain: S2 misses "software", and S4 is not marked.
SAMPLE = [
    labelled("S1", "I enjoy woodwork.", ["woodworking"]),
    labelled("S2", "I knit scarves.", ["textiles", "software"]),
    labelled("S3", "", [], needs_review=True),
    labelled("S4", "I solder circuits.", ["electronics"], needs_review=True),
]


def evaluate(tmp_path, *flags, sample=SAMPLE, env=None):
    input_folder = tmp_path / "input"
    input_folder.mkdir(exist_ok=True)
    (input_folder / "areas.json").write_text(json.dumps(AREAS))
    lines = [line if isinstance(line, str) else json.dumps(line) for line in sample]
    (input_folder / "labelled_sample.jsonl").write_text("".join(line + "\n" for line in lines))
    return subprocess.run(
        [sys.executable, "-m", "brasswork.evaluate", "--input", str(input_folder),
         "--output", str(tmp_path / "output"), *flags],
        cwd=PROJECT_ROOT, env=env, capture_output=True, text=True,
    )


def report(tmp_path):
    return (tmp_path / "output" / "eval.md").read_text(encoding="utf-8")


def section(text, heading):
    """The part of eval.md under one heading, up to the next heading of the same or a higher level."""
    level = heading.split(" ")[0]
    body = text.split(f"\n{heading}\n", 1)[1]
    for number in range(2, len(level) + 1):
        body = body.split(f"\n{'#' * number} ")[0]
    return body


def row(text, first_cell):
    """The other cells of the one table row that starts with this cell."""
    (line,) = [line for line in text.splitlines() if line.startswith(f"| {first_cell} |")]
    return [cell.strip() for cell in line.strip("|").split(" | ")][1:]


def test_an_offline_evaluation_needs_no_key_or_network(tmp_path):
    result = evaluate(tmp_path, "--offline", env=environment_without_key_or_network(tmp_path))

    assert result.returncode == 0, result.stderr
    text = report(tmp_path)
    side_by_side = section(text, "## Side by side")
    assert row(side_by_side, "Measure") == ["offline"]
    assert row(side_by_side, "Runs") == ["3"]
    # Pooled over 3 runs of 4 samples.
    assert row(side_by_side, "Tag exact match") == ["75% (9 of 12)"]
    assert row(side_by_side, "Needs review agreement") == ["75% (9 of 12)"]
    assert row(side_by_side, "Samples whose tags changed between runs") == ["0 of 4"]

    tags = section(text, "## Per-tag precision and recall")
    assert row(tags, "textiles") == ["100% (3 of 3)", "100% (3 of 3)"]
    assert row(tags, "software") == ["– (0 of 0)", "0% (0 of 3)"]
    assert row(tags, "metalwork") == ["– (0 of 0)", "– (0 of 0)"]

    wrong = section(text, "## Wrong cases")
    assert "S2" in wrong and "S4" in wrong
    assert "S1" not in wrong and "S3" not in wrong

    raw = json.loads((tmp_path / "output" / "eval" / "offline.json").read_text(encoding="utf-8"))
    assert [len(run) for run in raw["runs"]] == [4, 4, 4]
    first = raw["runs"][0][0]
    assert first["sample_id"] == "S1" and first["draft"]["tags"] == ["woodworking"]
    assert first["seconds"] >= 0
    assert first["draft"]["summary"] == "Asks for no area; the text points to woodworking."


def reply(*tags, **changes):
    return {**GOOD_REPLY, "tags": list(tags), **changes}


def test_a_model_is_evaluated_end_to_end_and_shown_beside_the_offline_drafter(tmp_path, model):
    sample = [labelled("A", "I enjoy woodwork.", ["woodworking"]),
              labelled("B", "I knit scarves.", ["textiles"])]
    steered = "Odd `text` <b>here</b>."
    model.answers = [  # A then B, for each of two runs; the second run gets B wrong
        Answer(reply("woodworking")),
        Answer(reply("textiles"), delay=0.3),
        Answer(reply("woodworking")),
        Answer(reply("repair", needs_review=True, review_reasons=[steered])),
    ]
    assert evaluate(tmp_path, "--offline", "--runs", "2", sample=sample).returncode == 0

    result = evaluate(tmp_path, "--runs", "2", sample=sample, env=settings(model.url, LLM_API_KEY="secret-key"))

    assert result.returncode == 0, result.stderr
    assert len(model.requests) == 4
    assert "I knit scarves." in model.sent(1) and "expected" not in model.sent(1)
    text = report(tmp_path)
    side_by_side = section(text, "## Side by side")
    assert row(side_by_side, "Measure") == ["offline", "test-model"]
    assert row(side_by_side, "Tag exact match") == ["100% (4 of 4)", "75% (3 of 4)"]
    assert row(side_by_side, "Needs review agreement") == ["100% (4 of 4)", "75% (3 of 4)"]
    assert row(side_by_side, "Needs review missed (expected, not marked)") == ["0 of 0", "0 of 0"]
    assert row(side_by_side, "Needs review added (marked, not expected)") == ["0 of 4", "1 of 4"]
    assert row(side_by_side, "Fallback drafts among them") == ["0", "0"]
    assert row(side_by_side, "Samples whose tags changed between runs") == ["0 of 2", "1 of 2"]
    assert row(side_by_side, "Samples whose needs review changed between runs") == ["0 of 2", "1 of 2"]
    assert float(row(side_by_side, "Seconds per draft, slowest")[1]) >= 0.3

    tags = section(text, "## Per-tag precision and recall")
    assert row(tags, "textiles") == ["100% (2 of 2)", "100% (2 of 2)", "100% (1 of 1)", "50% (1 of 2)"]
    assert row(tags, "repair")[2] == "0% (0 of 1)"

    each_run = section(section(text, "## Each run"), "### test-model")
    assert row(each_run, "1") == ["100% (2 of 2)", "100% (2 of 2)", "0"]
    assert row(each_run, "2") == ["50% (1 of 2)", "50% (1 of 2)", "0"]
    assert "Tags changed between runs for: `B`." in each_run

    wrong = section(section(text, "## Wrong cases"), "### test-model")
    assert "- `B` (run 2)" in wrong and "`A`" not in wrong
    assert "expected textiles, got repair" in wrong
    assert "expected no, got yes" in wrong
    assert f"``{steered}``" in wrong  # written so that its markup does nothing

    saved = sorted(path.name for path in (tmp_path / "output" / "eval").iterdir())
    assert saved == ["model-test-model.json", "offline.json"]
    for path in (tmp_path / "output").rglob("*.*"):
        assert "secret-key" not in path.read_text(encoding="utf-8")


def test_a_model_that_drafts_nothing_saves_no_results(tmp_path, model):
    assert evaluate(tmp_path, env=settings(model.url), sample=SAMPLE[:1]).returncode == 0
    before = report(tmp_path)
    model.answers = [Answer(status=401)]

    result = evaluate(tmp_path, env=settings(model.url), sample=SAMPLE[:1])

    assert result.returncode == 1
    assert "HTTP 401" in result.stderr and "Traceback" not in result.stderr
    assert report(tmp_path) == before
    saved = json.loads((tmp_path / "output" / "eval" / "model-test-model.json").read_text(encoding="utf-8"))
    assert saved["runs"][0][0]["draft"]["drafted_by"] == "llm"


def test_fallback_drafts_are_counted_and_pointed_out(tmp_path, model):
    model.answers = [Answer(reply("woodworking")), Answer(status=422)]

    result = evaluate(tmp_path, "--runs", "1", sample=SAMPLE[:2], env=settings(model.url))

    assert result.returncode == 0, result.stderr
    text = report(tmp_path)
    side_by_side = section(text, "## Side by side")
    assert row(side_by_side, "Fallback drafts among them") == ["1"]
    assert row(side_by_side, "Samples whose tags changed between runs") == ["not measured with 1 run"]
    assert "1 of 2 drafts are offline fallbacks" in side_by_side
    assert "- `S2` (run 1, offline fallback)" in section(text, "## Wrong cases")


def test_a_fallback_is_not_counted_as_a_change_between_runs(tmp_path, model):
    # The model says the same both times, but its second answer for S2 never arrives.
    model.answers = [Answer(reply("woodworking")), Answer(reply("repair")),
                     Answer(reply("woodworking")), Answer(status=422)]

    result = evaluate(tmp_path, "--runs", "2", sample=SAMPLE[:2], env=settings(model.url))

    assert result.returncode == 0, result.stderr
    text = report(tmp_path)
    side_by_side = section(text, "## Side by side")
    for changed in ["tags", "needs review", "draft changed in any way"]:
        (line,) = [line for line in side_by_side.splitlines() if f"{changed} " in line and "between runs" in line]
        assert line.endswith("| 0 of 1 |")  # only S1 was drafted by the model twice
    assert row(section(text, "## Each run"), "2")[-1] == "1"


def test_completed_runs_are_kept_when_a_later_run_gets_nothing(tmp_path, model):
    model.answers = [Answer(), Answer(), Answer(status=401)]

    result = evaluate(tmp_path, "--runs", "3", sample=SAMPLE[:1], env=settings(model.url))

    assert result.returncode == 1
    assert "run 3" in result.stderr and "2 earlier runs are saved" in result.stderr
    assert row(section(report(tmp_path), "## Side by side"), "Runs") == ["2"]


@pytest.mark.parametrize("names", [["qwen-3b-q4", "qwen/3b:q4"], ["Qwen", "qwen"]])  # macOS ignores case
def test_two_models_whose_names_look_alike_are_kept_apart(tmp_path, model, names):
    for name in names:
        env = settings(model.url, LLM_MODEL=name)
        assert evaluate(tmp_path, "--runs", "1", sample=SAMPLE[:1], env=env).returncode == 0

    side_by_side = section(report(tmp_path), "## Side by side")
    assert row(side_by_side, "Measure") == names
    assert len({path.name.lower() for path in (tmp_path / "output" / "eval").iterdir()}) == 2


def test_results_from_a_different_sample_are_left_out(tmp_path, model):
    assert evaluate(tmp_path, "--offline", sample=SAMPLE[:2]).returncode == 0

    assert evaluate(tmp_path, sample=SAMPLE, env=settings(model.url)).returncode == 0

    text = report(tmp_path)
    assert row(section(text, "## Side by side"), "Measure") == ["test-model"]
    assert "`offline.json`" in section(text, "## Saved results left out")


@pytest.mark.parametrize("line", [
    "not json",
    {"experience": "x", "expected_tags": [], "expected_needs_review": False},
    labelled("S1", "Said twice.", []),
    labelled("S9", "x", ["pottery"]),
    labelled("S9", "x", [], needs_review="yes"),
    labelled("S9", ["x"], []),
])
def test_an_unusable_sample_line_stops_with_a_clear_message(tmp_path, line):
    result = evaluate(tmp_path, "--offline", sample=[SAMPLE[0], line])

    assert result.returncode == 1
    assert "labelled_sample.jsonl, line 2" in result.stderr and "Traceback" not in result.stderr
    assert not (tmp_path / "output").exists()


def test_missing_model_settings_stop_with_a_clear_message(tmp_path):
    env = settings("http://127.0.0.1:9/v1")
    del env["LLM_MODEL"]

    result = evaluate(tmp_path, env=env)

    assert result.returncode == 1
    assert "LLM_MODEL" in result.stderr and "--offline" in result.stderr
    assert not (tmp_path / "output").exists()

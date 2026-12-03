import pytest

from tests.helpers import read_csv, read_jsonl, run_pipeline, submission

NOVEMBER_1 = "2026-11-01T10:00:00+05:30"
NOVEMBER_2 = "2026-11-02T10:00:00+05:30"


def superseded(tmp_path, lines):
    """Run the pipeline and return superseded.csv as (application_id, replaced_by) pairs."""
    result = run_pipeline(tmp_path, lines)
    assert result.returncode == 0, result.stderr
    return [(row["application_id"], row["replaced_by"]) for row in read_csv(tmp_path, "superseded.csv")]


def test_the_latest_submission_replaces_earlier_ones_whatever_the_file_order(tmp_path):
    lines = [
        submission("APP-NEW", submitted_at=NOVEMBER_2),
        submission("APP-OLD", submitted_at=NOVEMBER_1),
    ]

    assert superseded(tmp_path, lines) == [("APP-OLD", "APP-NEW")]


def test_each_superseded_submission_is_kept_whole_for_the_review_app(tmp_path):
    lines = [
        submission("APP-1", submitted_at=NOVEMBER_1, experience="First try."),
        submission("APP-1", submitted_at=NOVEMBER_2, experience="Second try."),
        submission("APP-2", name="Ben Iyer", email="ben@example.com"),
    ]
    result = run_pipeline(tmp_path, lines)
    assert result.returncode == 0, result.stderr

    (kept,) = read_jsonl(tmp_path, "superseded_submissions.jsonl")

    assert kept == {"line_number": 1, "application_id": "APP-1", "replaced_by": "APP-1", "submission": lines[0]}


def test_the_summary_counts_superseded_and_current(tmp_path):
    result = run_pipeline(tmp_path, [submission("APP-1"), submission("APP-2")])

    assert "Superseded submissions: 1" in result.stdout
    assert "Current applications: 1" in result.stdout


@pytest.mark.parametrize(
    "first, second",
    [
        ({"email": "asha@example.com"}, {"email": "  ASHA@Example.COM "}),
        ({"email": "asha@example.com"}, {"email": "as​ha @exam­ple.com﻿"}),
        ({"email": "asha@example.com"}, {"email": "ａｓｈａ＠example.com"}),
        ({"email": "", "phone": "+91 70000 12345"}, {"email": "", "phone": "070000-12345"}),
        ({"email": "", "phone": "+917000012345"}, {"email": "", "phone": "(700) 001-2345"}),
        ({"name": "Asha Rao"}, {"name": "  ASHA​   rao "}),
        ({"email": "one@example.com", "phone": "7000012345"}, {"email": "two@example.com", "phone": "7000012345"}),
    ],
)
def test_disguised_names_and_contacts_still_match(tmp_path, first, second):
    lines = [
        submission("APP-1", submitted_at=NOVEMBER_1, **first),
        submission("APP-2", submitted_at=NOVEMBER_2, **second),
    ]

    assert superseded(tmp_path, lines) == [("APP-1", "APP-2")]


@pytest.mark.parametrize(
    "first, second",
    [
        # family members sharing a contact
        ({"name": "Kiran Das", "email": "das@example.com"}, {"name": "Divya Das", "email": "das@example.com"}),
        # namesakes with nothing else in common
        ({"email": "one@example.com"}, {"email": "two@example.com"}),
        # placeholders are not contacts
        ({"email": "n/a", "phone": "7000011111"}, {"email": "n/a", "phone": "7000022222"}),
        ({"email": "one@example.com", "phone": "0"}, {"email": "two@example.com", "phone": "0"}),
        ({"email": "", "phone": "none"}, {"email": "x@example.com", "phone": "none"}),
    ],
)
def test_different_people_stay_separate(tmp_path, first, second):
    assert superseded(tmp_path, [submission("APP-1", **first), submission("APP-2", **second)]) == []


def born(application_id, date_of_birth, submitted_at=NOVEMBER_1, email="asha@example.com", phone=""):
    applicant = {"name": "Asha Rao", "email": email, "phone": phone, "date_of_birth": date_of_birth}
    return submission(application_id, submitted_at=submitted_at, applicant=applicant)


def test_conflicting_birth_dates_keep_namesakes_separate(tmp_path):
    assert superseded(tmp_path, [born("APP-1", "1980-01-01"), born("APP-2", "2012-01-01")]) == []


@pytest.mark.parametrize("unknown", ["", None, "1990-13-45", "last spring"])
def test_a_missing_or_unusable_birth_date_is_not_a_conflict(tmp_path, unknown):
    lines = [born("APP-1", "1980-01-01"), born("APP-2", unknown, submitted_at=NOVEMBER_2)]

    assert superseded(tmp_path, lines) == [("APP-1", "APP-2")]


def test_chains_of_matches_join_one_person(tmp_path):
    lines = [
        born("APP-1", "1980-01-01", "2026-11-01T10:00:00+05:30", email="a@example.com"),
        born("APP-2", "", "2026-11-02T10:00:00+05:30", email="a@example.com", phone="7000012345"),
        born("APP-3", "1980-01-01", "2026-11-03T10:00:00+05:30", email="c@example.com", phone="7000012345"),
    ]

    assert superseded(tmp_path, lines) == [("APP-1", "APP-3"), ("APP-2", "APP-3")]


def test_a_chain_never_joins_two_different_birth_dates(tmp_path):
    # The middle submission has no birth date, so there is no telling whose it is.
    lines = [
        born("APP-1", "1980-01-01", email="a@example.com"),
        born("APP-2", "", NOVEMBER_2, email="a@example.com", phone="7000012345"),
        born("APP-3", "2012-01-01", email="c@example.com", phone="7000012345"),
        born("APP-4", "1980-01-01", NOVEMBER_2, email="a@example.com"),
    ]

    assert superseded(tmp_path, lines) == [("APP-1", "APP-4")]


def test_submission_times_are_compared_with_their_offsets(tmp_path):
    lines = [
        submission("APP-LATER", submitted_at="2026-11-01T09:00:00-05:00"),  # 14:00 UTC
        submission("APP-EARLIER", submitted_at="2026-11-01T18:00:00+05:30"),  # 12:30 UTC
    ]

    assert superseded(tmp_path, lines) == [("APP-EARLIER", "APP-LATER")]


def test_the_later_line_wins_a_tie(tmp_path):
    lines = [
        submission("APP-1", submitted_at="2026-11-01T10:00:00+05:30"),
        submission("APP-2", submitted_at="2026-11-01T04:30:00Z"),
    ]

    assert superseded(tmp_path, lines) == [("APP-1", "APP-2")]


@pytest.mark.parametrize("unusable", [None, "", "yesterday", 20261105, "2026-11-30T10:00:00", "2026-11-30"])
def test_an_unusable_time_keeps_the_line_and_ranks_it_oldest(tmp_path, unusable):
    lines = [
        submission("APP-TIMED", submitted_at=NOVEMBER_1),
        submission("APP-UNTIMED", submitted_at=unusable),
    ]

    assert superseded(tmp_path, lines) == [("APP-UNTIMED", "APP-TIMED")]
    assert read_csv(tmp_path, "rejected.csv") == []


def test_between_two_unusable_times_the_later_line_wins(tmp_path):
    lines = [submission("APP-1", submitted_at="soon"), submission("APP-2", submitted_at="later")]

    assert superseded(tmp_path, lines) == [("APP-1", "APP-2")]


@pytest.mark.parametrize("second_time", [NOVEMBER_1, NOVEMBER_2])
def test_a_repeated_id_from_the_same_person_is_applying_again(tmp_path, second_time):
    lines = [
        submission("APP-1", submitted_at=NOVEMBER_1),
        submission("APP-1", submitted_at=second_time),
    ]

    assert superseded(tmp_path, lines) == [("APP-1", "APP-1")]
    assert read_csv(tmp_path, "rejected.csv") == []


def test_an_id_reused_by_a_different_person_rejects_the_later_line(tmp_path):
    lines = [
        submission("APP-1", submitted_at=NOVEMBER_1),
        submission("APP-1", name="Ben Roy", email="ben@example.com", submitted_at=NOVEMBER_2),
    ]

    assert superseded(tmp_path, lines) == []
    [row] = read_csv(tmp_path, "rejected.csv")
    assert (row["line_number"], row["application_id"]) == ("2", "APP-1")
    assert row["reason"] == "application_id already used by a different person on line 1"


def test_a_line_rejected_for_its_id_does_not_link_other_submissions(tmp_path):
    # Line 3 reuses Ben's id, so it cannot be used to join lines 1 and 2 into one person.
    lines = [
        submission("APP-1", email="a@example.com"),
        submission("APP-2", email="", phone="7000012345"),
        submission("APP-9", name="Ben Roy", email="ben@example.com"),
        submission("APP-9", email="a@example.com", phone="7000012345"),
    ]

    assert superseded(tmp_path, lines) == []
    assert [row["line_number"] for row in read_csv(tmp_path, "rejected.csv")] == ["4"]


def test_rejected_lines_are_listed_in_line_order(tmp_path):
    lines = [
        submission("APP-1"),
        submission("APP-1", name="Ben Roy", email="ben@example.com"),
        "not json",
    ]

    superseded(tmp_path, lines)

    assert [row["line_number"] for row in read_csv(tmp_path, "rejected.csv")] == ["2", "3"]


@pytest.mark.parametrize(
    "first, second",
    [
        # a hidden character between a letter and its accent
        ({"name": "José Diaz"}, {"name": "Jose​́ Diaz"}),
        ({"email": "asha@example.com"}, {"email": "asha\u0000\u0007@example.com"}),
    ],
)
def test_hidden_characters_never_prevent_a_match(tmp_path, first, second):
    lines = [
        submission("APP-1", submitted_at=NOVEMBER_1, **first),
        submission("APP-2", submitted_at=NOVEMBER_2, **second),
    ]

    assert superseded(tmp_path, lines) == [("APP-1", "APP-2")]


def test_a_phone_of_one_repeated_digit_is_a_placeholder(tmp_path):
    lines = [
        submission("APP-1", email="one@example.com", phone="0000000000"),
        submission("APP-2", email="two@example.com", phone="000-000-0000"),
    ]

    assert superseded(tmp_path, lines) == []


def test_a_direct_match_survives_a_namesake_with_another_birth_date(tmp_path):
    # APP-2 has no birth date and matches only APP-1, so there is no doubt whose it is.
    lines = [
        born("APP-1", "1970-01-01", email="a@example.com", phone="7000012345"),
        born("APP-2", "", NOVEMBER_2, email="", phone="7000012345"),
        born("APP-3", "2008-01-01", email="a@example.com"),
    ]

    assert superseded(tmp_path, lines) == [("APP-1", "APP-2")]


def test_rejecting_one_reused_id_does_not_cost_another_line_its_place(tmp_path):
    # Line 2 is someone else. Once it is set aside, line 3 is clearly line 1 applying again.
    lines = [
        born("APP-1", "1970-01-01"),
        born("APP-1", "2008-01-01"),
        born("APP-1", "", NOVEMBER_2),
    ]

    assert superseded(tmp_path, lines) == [("APP-1", "APP-1")]
    assert [row["line_number"] for row in read_csv(tmp_path, "rejected.csv")] == ["2"]

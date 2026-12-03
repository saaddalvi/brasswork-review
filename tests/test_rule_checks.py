import json

import pytest

from tests.helpers import AREAS, area, read_csv, run_pipeline, submission


def checks(tmp_path, lines, areas=AREAS):
    """Run the pipeline and return the rows of rule_checks.csv."""
    result = run_pipeline(tmp_path, lines, areas=areas)
    assert result.returncode == 0, result.stderr
    return read_csv(tmp_path, "rule_checks.csv")


def rows_for(rows, check):
    return [(row["area_id"], row["result"]) for row in rows if row["check"] == check]


def test_each_distinct_requested_area_is_checked_for_being_open(tmp_path):
    lines = [submission("APP-1", requested_areas=["ELEC", "LASER", "ROBOTICS", " elec ", ""])]

    rows = checks(tmp_path, lines)

    assert rows_for(rows, "area_open") == [("ELEC", "pass"), ("LASER", "fail"), ("ROBOTICS", "fail")]
    details = {row["area_id"]: row["detail"] for row in rows if row["check"] == "area_open"}
    assert details["ELEC"] == "Electronics bench is open."
    assert details["LASER"] == "Laser cutter is closed until 2027-02-15."
    assert details["ROBOTICS"] == "Unknown area: ROBOTICS is not in the areas file."


def test_a_closed_or_unknown_area_gets_only_its_area_open_row(tmp_path):
    rows = checks(tmp_path, [submission("APP-1", requested_areas=["LASER", "ROBOTICS"])])

    assert [(row["application_id"], row["area_id"], row["check"]) for row in rows] == [
        ("APP-1", "LASER", "area_open"),
        ("APP-1", "ROBOTICS", "area_open"),
    ]


def test_superseded_submissions_are_not_checked(tmp_path):
    lines = [
        submission("APP-OLD", submitted_at="2026-11-01T10:00:00+05:30"),
        submission("APP-NEW", submitted_at="2026-11-02T10:00:00+05:30"),
    ]

    rows = checks(tmp_path, lines)

    assert {row["application_id"] for row in rows} == {"APP-NEW"}


@pytest.mark.parametrize(
    "areas, message",
    [("not json", "areas.json"), ('{"areas": []}', "as_of"), ('{"as_of": "2026-12-01", "areas": [{}]}', "area_id")],
)
def test_an_unusable_areas_file_is_explained(tmp_path, areas, message):
    result = run_pipeline(tmp_path, [submission("APP-1")], areas=areas)

    assert result.returncode == 1
    assert message in result.stderr
    assert "Traceback" not in result.stderr


# Ages are judged on the export date, 1 December 2026. WOOD: minimum 16, guardian below 18.


def age_check(tmp_path, date_of_birth, stated_age=None, guardian=None):
    """Run one WOOD application and return its age result and detail."""
    applicant = {"name": "Asha Rao", "email": "asha@example.com", "date_of_birth": date_of_birth}
    if stated_age is not None:
        applicant["stated_age"] = stated_age
    rows = checks(tmp_path, [submission("APP-1", applicant=applicant, guardian=guardian)])
    (row,) = [row for row in rows if row["check"] == "age"]
    return row["result"], row["detail"]


GUARDIAN = {"name": "Meera Rao", "relationship": "parent"}


@pytest.mark.parametrize(
    "date_of_birth, guardian, expected",
    [
        ("2010-12-02", GUARDIAN, "fail"),  # 15, 16 tomorrow
        ("2010-12-01", GUARDIAN, "pass"),  # 16 today
        ("2008-12-02", None, "fail"),  # 17 without a guardian
        ("2008-12-02", GUARDIAN, "pass"),  # 17 with a guardian
        ("2008-12-01", None, "pass"),  # 18 today needs no guardian
        ("2008-12-02", {"name": " ​ ", "relationship": "parent"}, "fail"),
        ("2008-12-02", {"name": None}, "fail"),
        ("2008-12-02", {}, "fail"),
    ],
)
def test_age_limits_and_guardians(tmp_path, date_of_birth, guardian, expected):
    assert age_check(tmp_path, date_of_birth, guardian=guardian)[0] == expected


def test_a_missing_guardian_is_named_in_the_detail(tmp_path):
    result, detail = age_check(tmp_path, "2009-06-15")

    assert detail == "Age 17 on 2026-12-01: under 18, so a named guardian is needed and none is given."


def test_under_the_minimum_age_is_named_in_the_detail(tmp_path):
    result, detail = age_check(tmp_path, "2012-06-15", guardian=GUARDIAN)

    assert detail == "Age 14 on 2026-12-01: under the minimum age of 16."


@pytest.mark.parametrize("as_of, expected", [("2025-02-28", "fail"), ("2025-03-01", "pass")])
def test_someone_born_on_29_february_turns_a_year_older_on_1_march(tmp_path, as_of, expected):
    # Born 29 February 2008: still 16 on 28 February 2025, 17 from 1 March.
    areas = {**AREAS, "as_of": as_of, "areas": [area("ELEC", "Electronics bench", min_age=17)]}
    applicant = {"name": "Asha Rao", "email": "asha@example.com", "date_of_birth": "2008-02-29"}

    rows = checks(tmp_path, [submission("APP-1", applicant=applicant, requested_areas=["ELEC"])], areas=areas)

    assert rows_for(rows, "age") == [("ELEC", expected)]


@pytest.mark.parametrize(
    "date_of_birth, stated_age, detail",
    [
        (None, None, "Birth date is missing."),
        ("", 20, "Birth date is missing (stated age 20)."),
        ("2010-02-30", 16, "Birth date '2010-02-30' is not a possible date (stated age 16)."),
        ("15/06/2000", None, "Birth date '15/06/2000' is not a possible date."),
        ("2027-01-01", None, "Birth date '2027-01-01' is not a possible date."),
        ("1890-01-01", None, "Birth date '1890-01-01' is not a possible date."),
        (20000615, None, "Birth date 20000615 is not a possible date."),
        ("2000-06-15", 19, "Stated age 19 disagrees with birth date 2000-06-15, which makes them 26 on 2026-12-01."),
        ("2012-06-15", 19, "Stated age 19 disagrees with birth date 2012-06-15, which makes them 14 on 2026-12-01."),
        ("2000-06-15", "twenty", "Stated age 'twenty' disagrees with birth date 2000-06-15, which makes them 26 on 2026-12-01."),
        ("2000-06-15", 26.5, "Stated age 26.5 disagrees with birth date 2000-06-15, which makes them 26 on 2026-12-01."),
    ],
)
def test_age_is_unclear_when_the_birth_date_or_stated_age_cannot_be_trusted(tmp_path, date_of_birth, stated_age, detail):
    assert age_check(tmp_path, date_of_birth, stated_age=stated_age) == ("unclear", detail)


@pytest.mark.parametrize("stated_age", [26, 26.0, "26", " 26 ", "", None])
def test_an_agreeing_or_blank_stated_age_does_not_matter(tmp_path, stated_age):
    assert age_check(tmp_path, "2000-06-15", stated_age=stated_age) == (
        "pass",
        "Age 26 on 2026-12-01 meets the minimum age of 16.",
    )


# For induction, pass means a valid one is already on record. It lasts 12 months.


def induction_check(tmp_path, inductions, as_of="2026-12-01"):
    """Run one ELEC application and return its induction result and detail."""
    line = submission("APP-1", requested_areas=["ELEC"], inductions=inductions)
    rows = checks(tmp_path, [line], areas={**AREAS, "as_of": as_of})
    (row,) = [row for row in rows if row["check"] == "induction"]
    return row["result"], row["detail"]


def done(completed_on, induction="IND-ELEC"):
    return {"induction": induction, "completed_on": completed_on}


@pytest.mark.parametrize(
    "completed_on, as_of, expected",
    [
        ("2026-12-01", "2026-12-01", "pass"),  # completed on the export date
        ("2025-12-01", "2026-12-01", "pass"),  # the anniversary is the last valid day
        ("2025-11-30", "2026-12-01", "fail"),  # a day past it
        ("2024-02-29", "2025-02-28", "pass"),  # no 29 February in 2025: valid to the 28th
        ("2024-02-29", "2025-03-01", "fail"),
        ("2023-03-01", "2024-02-29", "pass"),
        ("2023-02-28", "2024-02-29", "fail"),
    ],
)
def test_an_induction_is_valid_through_its_12_month_anniversary(tmp_path, completed_on, as_of, expected):
    assert induction_check(tmp_path, [done(completed_on)], as_of=as_of)[0] == expected


def test_a_valid_induction_detail_says_how_long_it_lasts(tmp_path):
    assert induction_check(tmp_path, [done("2026-03-17")]) == (
        "pass",
        "IND-ELEC completed on 2026-03-17 is valid through 2027-03-17.",
    )


def test_an_expired_induction_detail_gives_the_latest_one(tmp_path):
    assert induction_check(tmp_path, [done("2024-05-01"), done("2025-05-01")]) == (
        "fail",
        "IND-ELEC completed on 2025-05-01 expired after 2026-05-01.",
    )


@pytest.mark.parametrize("inductions", [None, [], [done("2026-03-17", induction="IND-WOOD")], [{}]])
def test_no_induction_for_the_area_on_record_fails(tmp_path, inductions):
    assert induction_check(tmp_path, inductions) == ("fail", "No IND-ELEC induction on record.")


@pytest.mark.parametrize(
    "completed_on, detail",
    [
        (None, "IND-ELEC is on record without a completion date."),
        ("  ", "IND-ELEC is on record without a completion date."),
        ("last spring", "IND-ELEC is on record with an unusable completion date: 'last spring'."),
        ("2026-02-30", "IND-ELEC is on record with an unusable completion date: '2026-02-30'."),
        ("2026-12-02", "IND-ELEC is on record with an unusable completion date: '2026-12-02'."),
        (2026, "IND-ELEC is on record with an unusable completion date: 2026."),
    ],
)
def test_an_unusable_completion_date_makes_the_induction_unclear(tmp_path, completed_on, detail):
    assert induction_check(tmp_path, [done(completed_on)]) == ("unclear", detail)


@pytest.mark.parametrize(
    "inductions, expected",
    [
        ([done("soon"), done("2026-03-17")], "pass"),  # one valid record settles it
        ([done("2020-01-01"), done("soon")], "unclear"),  # the unusable one might be recent
    ],
)
def test_several_records_of_the_same_induction(tmp_path, inductions, expected):
    assert induction_check(tmp_path, inductions)[0] == expected


def test_a_disguised_induction_code_still_matches(tmp_path):
    assert induction_check(tmp_path, [done("2026-03-17", induction=" ind-elec​ ")])[0] == "pass"


def test_each_open_area_gets_its_rows_in_the_order_asked(tmp_path):
    rows = checks(tmp_path, [submission("APP-1", requested_areas=["ELEC", "LASER", "WOOD"])])

    assert [(row["area_id"], row["check"]) for row in rows] == [
        ("ELEC", "area_open"),
        ("ELEC", "age"),
        ("ELEC", "induction"),
        ("ELEC", "availability"),
        ("LASER", "area_open"),
        ("WOOD", "area_open"),
        ("WOOD", "age"),
        ("WOOD", "induction"),
        ("WOOD", "availability"),
    ]


def nested_list(depth):
    return "[" * depth + "]" * depth


@pytest.mark.parametrize("field", ["stated_age", "completed_on"])
def test_a_very_deeply_nested_value_does_not_stop_the_run(tmp_path, field):
    line = json.dumps(
        submission(
            "APP-1",
            requested_areas=["ELEC"],
            applicant={"name": "Asha Rao", "email": "a@example.com", "date_of_birth": "2000-06-15", "stated_age": "S"},
            inductions=[done("C")],
        )
    )
    line = line.replace('"S"' if field == "stated_age" else '"C"', nested_list(100_000))

    # Whether Python can read this deep varies, so the line may be checked or rejected.
    checks(tmp_path, [line, submission("APP-2", email="two@example.com")])


@pytest.mark.parametrize(
    "stated_age, shown",
    [([26], "(a list or object)"), ("x" * 500, "'" + "x" * 40 + "...'")],
)
def test_odd_values_are_shown_briefly(tmp_path, stated_age, shown):
    result, detail = age_check(tmp_path, "2000-06-15", stated_age=stated_age)

    assert result == "unclear"
    assert detail.startswith(f"Stated age {shown} disagrees")


@pytest.mark.parametrize("name", ["-", ".", "?", "N/A", "n.a.", "None", "nil", "NULL", "123"])
def test_a_placeholder_is_not_a_named_guardian(tmp_path, name):
    assert age_check(tmp_path, "2009-06-15", guardian={"name": name})[0] == "fail"


@pytest.mark.parametrize("name", ["Li", "मीरा राव", "Nina"])
def test_short_and_non_latin_guardian_names_count(tmp_path, name):
    assert age_check(tmp_path, "2009-06-15", guardian={"name": name})[0] == "pass"


@pytest.mark.parametrize(
    "field, value",
    [("induction", None), ("induction", " "), ("area_id", 7), ("name", None), ("status", None), ("min_age", float("inf"))],
)
def test_an_area_with_an_unusable_value_is_explained(tmp_path, field, value):
    areas = {**AREAS, "areas": [{**area("ELEC", "Electronics bench"), field: value}]}

    result = run_pipeline(tmp_path, [submission("APP-1")], areas=areas)

    assert result.returncode == 1
    assert "areas.json" in result.stderr
    assert "Traceback" not in result.stderr

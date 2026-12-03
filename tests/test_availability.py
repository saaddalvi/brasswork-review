import pytest

from tests.helpers import AREAS, area, read_csv, run_pipeline, submission

# The export date, 1 December 2026, is a Tuesday. The makerspace's zone is Asia/Kolkata
# (UTC+5:30) and, unless a test says otherwise, ELEC is open Saturday 10:00 to 16:00.


def window(day, start, end):
    return {"day": day, "from": start, "to": end}


def availability_check(tmp_path, windows, timezone="Asia/Kolkata", slots=None, as_of="2026-12-01",
                       slot_timezone="Asia/Kolkata"):
    """Run one ELEC application and return its availability result and detail."""
    elec = area("ELEC", "Electronics bench")
    if slots is not None:
        elec["open_slots"] = slots
    areas = {**AREAS, "as_of": as_of, "slot_timezone": slot_timezone, "areas": [elec]}
    availability = {"timezone": timezone, "windows": windows}
    line = submission("APP-1", requested_areas=["ELEC"], availability=availability)

    return availability_row(tmp_path, line, areas)


def availability_row(tmp_path, line, areas=AREAS):
    """Run one line asking for one area and return its availability result and detail."""
    result = run_pipeline(tmp_path, [line], areas=areas)

    assert result.returncode == 0, result.stderr
    (row,) = [row for row in read_csv(tmp_path, "rule_checks.csv") if row["check"] == "availability"]
    return row["result"], row["detail"]


@pytest.mark.parametrize(
    "start, end, expected",
    [
        ("09:00", "11:00", "pass"),  # 60 minutes at the start of the slot
        ("09:00", "10:59", "fail"),  # 59 minutes
        ("15:00", "18:00", "pass"),  # 60 minutes at the end
        ("15:01", "18:00", "fail"),
        ("12:00", "13:00", "pass"),  # wholly inside
        ("08:00", "20:00", "pass"),  # wholly around
        ("17:00", "20:00", "fail"),  # no overlap at all
    ],
)
def test_a_window_must_overlap_a_slot_by_60_minutes(tmp_path, start, end, expected):
    assert availability_check(tmp_path, [window("Sat", start, end)])[0] == expected


def test_a_pass_detail_names_the_window_the_slot_and_the_overlap(tmp_path):
    assert availability_check(tmp_path, [window("Sat", "14:00", "17:00")]) == (
        "pass",
        "Sat 14:00-17:00 overlaps the Sat 10:00-16:00 slot (Asia/Kolkata) by 120 minutes.",
    )


def test_a_fail_detail_gives_the_longest_overlap(tmp_path):
    windows = [window("Sat", "09:00", "10:30"), window("Sat", "15:15", "18:00"), window("Mon", "10:00", "16:00")]

    assert availability_check(tmp_path, windows) == (
        "fail",
        "No window overlaps an open slot by 60 minutes; the longest overlap is 45 minutes.",
    )


def test_any_one_window_and_any_one_slot_are_enough(tmp_path):
    slots = [["Mon", "17:00", "20:00"], ["Sun", "11:00", "15:00"]]
    windows = [window("Tue", "11:00", "15:00"), window("Sun", "14:00", "16:00")]

    assert availability_check(tmp_path, windows, slots=slots)[0] == "pass"


def test_two_short_overlaps_do_not_add_up(tmp_path):
    windows = [window("Sat", "09:00", "10:40"), window("Sat", "15:20", "17:00")]

    assert availability_check(tmp_path, windows)[0] == "fail"


@pytest.mark.parametrize(
    "availability",
    [None, {}, {"timezone": "Asia/Kolkata"}, {"timezone": "Asia/Kolkata", "windows": None},
     {"timezone": "Asia/Kolkata", "windows": []}],
)
def test_no_windows_is_unclear(tmp_path, availability):
    line = submission("APP-1", availability=availability)

    result, detail = availability_row(tmp_path, line)

    assert result == "unclear"
    assert detail.startswith("No availability windows are given.")


def test_a_written_availability_note_is_pointed_to_when_there_are_no_windows(tmp_path):
    availability = {"timezone": "Asia/Kolkata", "windows": [], "notes": "weekday evenings"}

    _, detail = availability_row(tmp_path, submission("APP-1", availability=availability))

    assert detail == "No availability windows are given. There is a written availability note to read."


@pytest.mark.parametrize(
    "timezone, detail",
    [
        ("Asia/Kolkata", "No availability windows are given."),
        (None, "No availability windows are given. Time zone is missing."),
        ("Mars/Olympus", "No availability windows are given. Time zone 'Mars/Olympus' is not known."),
    ],
)
def test_a_time_zone_to_follow_up_is_mentioned_even_without_windows(tmp_path, timezone, detail):
    line = submission("APP-1", availability={"timezone": timezone, "windows": []})

    assert availability_row(tmp_path, line) == ("unclear", detail)


@pytest.mark.parametrize(
    "bad",
    [
        {},
        window("Funday", "10:00", "16:00"),
        window("Sat", "25:00", "26:00"),
        window("Sat", "10:60", "16:00"),
        window("Sat", "ten", "16:00"),
        window("Sat", "10:00", None),
        window(6, 1000, 1600),
        window(["Sat"], {"at": "10:00"}, "16:00"),
        window("Sat", "12:00", "12:00"),  # empty
        window("Sat", "24:00", "12:00"),
    ],
)
def test_a_window_that_cannot_be_read_is_unclear(tmp_path, bad):
    result, detail = availability_check(tmp_path, [bad])

    assert result == "unclear"
    assert detail.startswith("1 window cannot be read, the first being day ")


def test_missing_parts_of_a_window_are_called_missing(tmp_path):
    _, detail = availability_check(tmp_path, [{"to": " "}])

    assert detail == "1 window cannot be read, the first being day missing, from missing, to missing."


def test_an_unreadable_window_is_shown_as_typed(tmp_path):
    windows = [window("Sat", "late", "x" * 500), window("Sat", "17:00", "20:00"), {}]

    assert availability_check(tmp_path, windows) == (
        "unclear",
        "2 windows cannot be read, the first being day 'Sat', from 'late', to '" + "x" * 40 + "...'. "
        "No other window overlaps an open slot by 60 minutes.",
    )


def test_one_good_window_is_enough_beside_unreadable_ones(tmp_path):
    assert availability_check(tmp_path, [{}, window("Sat", "10:00", "12:00")])[0] == "pass"


@pytest.mark.parametrize(
    "typed",
    [window("saturday", "10:00", "12:00"), window(" SAT ", " 10:00 ", "12:00"), window("Sat", "9:00", "11:00"),
     window("Sat", "15:00", "24:00")],
)
def test_harmless_differences_in_how_a_window_is_typed_are_accepted(tmp_path, typed):
    assert availability_check(tmp_path, [typed])[0] == "pass"


def test_an_area_with_no_open_slots_fails(tmp_path):
    assert availability_check(tmp_path, [window("Sat", "10:00", "12:00")], slots=[]) == (
        "fail",
        "The area has no open slots.",
    )


def with_open_slots(open_slots):
    return {**AREAS, "areas": [{**area("ELEC", "Electronics bench"), "open_slots": open_slots}]}


@pytest.mark.parametrize(
    "areas, message",
    [
        ({**AREAS, "slot_timezone": "Mars/Olympus"}, "slot_timezone"),
        ({**AREAS, "slot_timezone": None}, "slot_timezone"),
        ({key: value for key, value in AREAS.items() if key != "slot_timezone"}, "slot_timezone"),
        (with_open_slots(None), "areas.json"),
        (with_open_slots([["Sat", "10:00"]]), "open slot"),
        (with_open_slots([["Someday", "10:00", "16:00"]]), "open slot"),
        (with_open_slots([["Sat", "16:00", "16:00"]]), "open slot"),
        (with_open_slots(["Sat"]), "open slot"),
        (with_open_slots([{"day": "Sat", "from": "10:00", "to": "16:00"}]), "open slot"),
    ],
)
def test_unusable_opening_hours_in_the_areas_file_are_explained(tmp_path, areas, message):
    result = run_pipeline(tmp_path, [submission("APP-1")], areas=areas)

    assert result.returncode == 1
    assert "areas.json" in result.stderr
    assert message in result.stderr
    assert "Traceback" not in result.stderr


# Other time zones. In the week from 1 December 2026, London is UTC+0, Dubai UTC+4,
# Singapore UTC+8, Los Angeles UTC-8 and Auckland UTC+13.


@pytest.mark.parametrize(
    "timezone, typed, expected",
    [
        # The Saturday 10:00-16:00 slot is 04:30-10:30 UTC.
        ("Europe/London", window("Sat", "03:00", "05:30"), "pass"),
        ("Europe/London", window("Sat", "03:00", "05:29"), "fail"),
        ("Asia/Dubai", window("Sat", "13:30", "16:00"), "pass"),
        ("Asia/Dubai", window("Sat", "13:31", "16:00"), "fail"),
        ("Asia/Singapore", window("Sat", "11:00", "13:30"), "pass"),
        ("Asia/Singapore", window("Sat", "11:00", "13:29"), "fail"),
        # Friday evening in Los Angeles is Saturday morning at the makerspace.
        ("America/Los_Angeles", window("Fri", "20:00", "21:30"), "pass"),
        ("America/Los_Angeles", window("Sat", "10:00", "12:00"), "fail"),
        # Saturday 17:30 to 19:00 in Auckland is Saturday 10:00 to 11:30 at the makerspace.
        ("Pacific/Auckland", window("Sat", "17:30", "19:00"), "pass"),
        (" asia/DUBAI ", window("Sat", "13:30", "16:00"), "pass"),
    ],
)
def test_windows_are_converted_from_the_applicants_time_zone(tmp_path, timezone, typed, expected):
    assert availability_check(tmp_path, [typed], timezone=timezone)[0] == expected


def test_a_converted_window_detail_shows_both_times(tmp_path):
    assert availability_check(tmp_path, [window("Fri", "20:00", "22:00")], timezone="America/Los_Angeles") == (
        "pass",
        "Fri 20:00-22:00 (America/Los_Angeles) is Sat 09:30-11:30 in Asia/Kolkata "
        "and overlaps the Sat 10:00-16:00 slot by 90 minutes.",
    )


@pytest.mark.parametrize(
    "as_of, expected",
    [
        ("2026-03-24", "pass"),  # London still on UTC+0 on Saturday 28 March
        ("2026-03-29", "fail"),  # on UTC+1 by Saturday 4 April
    ],
)
def test_the_clocks_used_are_those_of_the_week_from_the_export_date(tmp_path, as_of, expected):
    # The window ends at 19:30 at the makerspace on UTC+0, and at 18:30 on UTC+1.
    result, _ = availability_check(tmp_path, [window("Sat", "11:30", "14:00")], timezone="Europe/London",
                                   slots=[["Sat", "18:30", "21:00"]], as_of=as_of)

    assert result == expected


# Crossing midnight, and the two ends of the week from Tuesday 1 December.


@pytest.mark.parametrize(
    "typed, slot, expected",
    [
        (window("Fri", "22:00", "11:00"), ["Sat", "10:00", "16:00"], "pass"),  # runs into Saturday
        (window("Fri", "22:00", "10:59"), ["Sat", "10:00", "16:00"], "fail"),
        (window("Sat", "22:00", "00:00"), ["Sat", "23:00", "24:00"], "pass"),
        (window("Sat", "00:00", "01:00"), ["Fri", "22:00", "02:00"], "pass"),  # the slot crosses
        (window("Sun", "23:00", "01:00"), ["Mon", "00:00", "02:00"], "pass"),
        (window("Mon", "23:00", "01:00"), ["Tue", "00:00", "02:00"], "pass"),  # starts before the week
        (window("Tue", "00:00", "02:00"), ["Mon", "23:00", "01:00"], "pass"),  # ends after the week
        (window("Sat", "22:00", "21:00"), ["Sun", "10:00", "11:00"], "pass"),  # nearly a whole day
    ],
)
def test_windows_and_slots_may_cross_midnight(tmp_path, typed, slot, expected):
    assert availability_check(tmp_path, [typed], slots=[slot])[0] == expected


@pytest.mark.parametrize(
    "timezone, typed, slot",
    [
        # Monday 13:00 in Los Angeles, the day before the export date, is Tuesday 02:30 at the makerspace.
        ("America/Los_Angeles", window("Mon", "13:00", "14:00"), ["Tue", "02:30", "03:30"]),
        # Tuesday 01:00 in Auckland a week later is Monday 17:30 at the makerspace, the week's last day.
        ("Pacific/Auckland", window("Tue", "01:00", "02:00"), ["Mon", "17:30", "18:30"]),
    ],
)
def test_conversion_can_move_a_window_across_the_ends_of_the_week(tmp_path, timezone, typed, slot):
    assert availability_check(tmp_path, [typed], timezone=timezone, slots=[slot])[0] == "pass"


# A missing or unknown time zone leaves the check unclear, with what it would say at the makerspace.


@pytest.mark.parametrize("timezone", [None, "", "  "])
def test_a_missing_time_zone_is_unclear_and_says_if_the_times_would_fit(tmp_path, timezone):
    assert availability_check(tmp_path, [window("Sat", "10:00", "12:00")], timezone=timezone) == (
        "unclear",
        "Time zone is missing. If the times are in Asia/Kolkata, they would fit: "
        "Sat 10:00-12:00 overlaps the Sat 10:00-16:00 slot (Asia/Kolkata) by 120 minutes.",
    )


def test_a_missing_time_zone_with_times_that_would_not_fit(tmp_path):
    assert availability_check(tmp_path, [window("Sat", "17:00", "19:00")], timezone=None) == (
        "unclear",
        "Time zone is missing. If the times are in Asia/Kolkata, they would not fit: "
        "No window overlaps an open slot by 60 minutes; the longest overlap is 0 minutes.",
    )


def test_a_missing_time_zone_with_unreadable_times_cannot_say(tmp_path):
    result, detail = availability_check(tmp_path, [{}], timezone=None)

    assert result == "unclear"
    assert detail.startswith(
        "Time zone is missing. If the times are in Asia/Kolkata, it cannot be told whether they fit: "
    )


@pytest.mark.parametrize(
    "timezone, shown",
    [
        ("IST+5", "'IST+5'"),
        ("Mars/Olympus", "'Mars/Olympus'"),
        ("Asia", "'Asia'"),
        ("../../etc/passwd", "'../../etc/passwd'"),
        ("/etc/localtime", "'/etc/localtime'"),
        ("localtime", "'localtime'"),
        ("Asia/Kolkata\x00x" * 100, None),
        (5.5, "5.5"),
        (["Asia/Kolkata"], "(a list or object)"),
    ],
)
def test_an_unknown_time_zone_is_unclear(tmp_path, timezone, shown):
    result, detail = availability_check(tmp_path, [window("Sat", "10:00", "12:00")], timezone=timezone)

    assert result == "unclear"
    assert "If the times are in Asia/Kolkata, they would fit" in detail
    if shown:
        assert detail.startswith(f"Time zone {shown} is not known.")


@pytest.mark.parametrize("open_slots", [None, "never", [["Sat", "00:00", "00:00"]]])
def test_the_opening_hours_of_an_area_that_is_not_open_are_not_read(tmp_path, open_slots):
    closed = area("LASER", "Laser cutter", status="closed")
    closed["open_slots"] = open_slots
    areas = {**AREAS, "areas": [*AREAS["areas"][:2], closed]}

    result = run_pipeline(tmp_path, [submission("APP-1")], areas=areas)

    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("as_of", ["0001-01-01", "9999-12-28"])
def test_an_export_date_at_the_edge_of_the_calendar_is_explained(tmp_path, as_of):
    availability = {"timezone": "Asia/Kolkata", "windows": [window("Sat", "10:00", "12:00")]}
    line = submission("APP-1", availability=availability)

    result = run_pipeline(tmp_path, [line], areas={**AREAS, "as_of": as_of})

    assert result.returncode == 1
    assert "as_of" in result.stderr
    assert "Traceback" not in result.stderr

"""Recording decisions in the review app, and exporting them, over HTTP against pipeline output."""

import csv
import io
import re

import pytest

from tests.helpers import submission
from tests.test_review_app import MARKUP, SETTLED, assert_shown_as_text, listed_ids, page, review_app, section, table


def decide(client, application_id, decision="", staff="Priya", note="", acknowledged=False):
    """Post the decision form as a staff member would fill it in."""
    form = {"decision": decision, "staff": staff, "note": note}
    if acknowledged:
        form["acknowledged"] = "yes"
    return client.post("/application/decide", query_string={"id": application_id}, data=form)


def history(client, application_id):
    return table(page(client, f"/application?id={application_id}"), "history")


def test_a_staff_member_books_an_induction_and_it_shows_in_the_history(tmp_path):
    client = review_app(tmp_path, [submission("APP-1", experience="I knit.", **SETTLED)])

    response = decide(client, "APP-1", "book", staff="Priya Nair")

    assert response.status_code == 303
    (row,) = history(client, "APP-1")
    assert row["Decision"] == "Book an induction"
    assert row["Staff"] == "Priya Nair"


def listed_decisions(client, url="/"):
    return {row["Application"]: row["Decision"] for row in table(page(client, url), "applications")}


@pytest.mark.parametrize("decision, note, label", [
    ("book", "", "Book an induction"),
    ("more-information", "Which weekend suits you?", "Ask for more information"),
    ("decline", "We only take people who can come on Saturdays.", "Decline"),
])
def test_each_decision_type_is_recorded_with_its_note_and_shown_on_the_list(tmp_path, decision, note, label):
    client = review_app(tmp_path, [submission("APP-1", experience="I knit.", **SETTLED)])

    assert decide(client, "APP-1", decision, staff="Priya", note=note).status_code == 303

    (row,) = history(client, "APP-1")
    assert (row["Decision"], row["Reason or note"], row["Staff"], row["Current"]) == (label, note, "Priya", "Yes")
    assert listed_decisions(client) == {"APP-1": label}


@pytest.mark.parametrize("note", ["", "   \n "])
def test_a_decline_without_a_reason_is_refused_and_nothing_is_recorded(tmp_path, note):
    client = review_app(tmp_path, [submission("APP-1", **SETTLED)])

    response = decide(client, "APP-1", "decline", staff="Priya", note=note)

    assert response.status_code == 400
    assert "A decline needs a reason." in section(response.get_data(as_text=True), "errors")
    assert "No decision yet." in section(page(client, "/application?id=APP-1"), "decision")
    assert listed_decisions(client) == {"APP-1": "Not decided"}


@pytest.mark.parametrize("decision, staff, problem", [
    ("", "Priya", "Choose a decision."),
    ("approve", "Priya", "Choose a decision."),
    ("book", "", "Put your name on the decision."),
    ("book", "  ", "Put your name on the decision."),
])
def test_a_decision_needs_a_known_type_and_a_staff_name(tmp_path, decision, staff, problem):
    client = review_app(tmp_path, [submission("APP-1", **SETTLED)])

    response = decide(client, "APP-1", decision, staff=staff)

    assert response.status_code == 400
    assert problem in section(response.get_data(as_text=True), "errors")
    assert listed_decisions(client) == {"APP-1": "Not decided"}


def test_a_refused_form_keeps_what_the_staff_member_entered(tmp_path):
    client = review_app(tmp_path, [submission("APP-1", **SETTLED)])

    html = decide(client, "APP-1", "decline", staff="Priya Nair").get_data(as_text=True)

    assert 'value="decline" checked' in html
    assert 'value="Priya Nair"' in html


def test_nothing_is_chosen_in_the_decision_form_beforehand(tmp_path):
    client = review_app(tmp_path, [submission("APP-1", experience="I build shelves and tables.", **SETTLED)])

    html = page(client, "/application?id=APP-1")

    form = html[html.index('id="decision"'):]
    assert " checked" not in form
    assert re.search(r'name="staff" value=""', form)
    assert re.search(r"<textarea[^>]*></textarea>", form)


# Each application books WOOD with one check that a booking must acknowledge.
NEEDS_ACKNOWLEDGING = {
    "age fails": ({**SETTLED, "applicant": {**SETTLED["applicant"], "date_of_birth": "2014-01-01"}},
                  "WOOD age: fail"),
    "age unclear": ({**SETTLED, "applicant": {**SETTLED["applicant"], "date_of_birth": "1990-13-45"}},
                    "WOOD age: unclear"),
    "area closed": ({**SETTLED, "requested_areas": ["LASER"]}, "LASER area_open: fail"),
    "availability unclear": ({**SETTLED, "availability": {"windows": [{"day": "Sat", "from": "10:00", "to": "12:00"}]}},
                             "WOOD availability: unclear"),
    "availability fails": ({**SETTLED, "availability": {"timezone": "Asia/Kolkata",
                                                        "windows": [{"day": "Mon", "from": "10:00", "to": "12:00"}]}},
                           "WOOD availability: fail"),
}


@pytest.mark.parametrize("fields, check", NEEDS_ACKNOWLEDGING.values(), ids=NEEDS_ACKNOWLEDGING.keys())
def test_booking_despite_a_failed_or_unclear_check_needs_a_tick_and_a_note(tmp_path, fields, check):
    client = review_app(tmp_path, [submission("APP-1", **fields)])
    assert check in section(page(client, "/application?id=APP-1"), "decision")  # the form names the check

    without_tick = decide(client, "APP-1", "book", note="Their guardian rang us.")
    without_note = decide(client, "APP-1", "book", acknowledged=True)
    assert (without_tick.status_code, without_note.status_code) == (400, 400)
    assert "tick the box" in section(without_tick.get_data(as_text=True), "errors")
    assert listed_decisions(client) == {"APP-1": "Not decided"}

    assert decide(client, "APP-1", "book", note="Their guardian rang us.", acknowledged=True).status_code == 303
    (row,) = history(client, "APP-1")
    assert row["Decision"] == "Book an induction"
    assert row["Override"] == f"Acknowledged: {check}"


def test_other_decisions_on_an_application_with_failed_checks_need_no_tick(tmp_path):
    fields, _ = NEEDS_ACKNOWLEDGING["age fails"]
    client = review_app(tmp_path, [submission("APP-1", **fields)])

    assert decide(client, "APP-1", "more-information").status_code == 303
    assert decide(client, "APP-1", "decline", note="Too young for the woodshop.").status_code == 303
    assert [row["Override"] for row in history(client, "APP-1")] == ["", ""]


def test_a_missing_induction_needs_no_tick(tmp_path):
    client = review_app(tmp_path, [submission("APP-1", **SETTLED)])  # no induction on record: it fails
    html = page(client, "/application?id=APP-1")
    assert ("WOOD", "induction", "fail") in [(c["Area"], c["Check"], c["Result"]) for c in table(html, "checks")]

    assert 'name="acknowledged"' not in html
    assert decide(client, "APP-1", "book").status_code == 303
    assert history(client, "APP-1")[0]["Override"] == ""


def test_every_decision_is_added_to_the_history_and_the_latest_is_current(tmp_path):
    client = review_app(tmp_path, [submission("APP-1", **SETTLED), submission("APP-2", name="Ben Iyer",
                                                                              email="ben@example.com")])

    decide(client, "APP-1", "more-information", staff="Priya", note="Ask about weekends.")
    decide(client, "APP-1", "decline", staff="Ravi", note="Cannot come on Saturdays.")
    decide(client, "APP-1", "book", staff="Priya", note="They can come after all.")

    rows = history(client, "APP-1")
    assert [(r["Decision"], r["Staff"], r["Reason or note"], r["Current"]) for r in rows] == [
        ("Book an induction", "Priya", "They can come after all.", "Yes"),
        ("Decline", "Ravi", "Cannot come on Saturdays.", ""),
        ("Ask for more information", "Priya", "Ask about weekends.", ""),
    ]
    assert listed_decisions(client) == {"APP-1": "Book an induction", "APP-2": "Not decided"}


def test_the_decision_filter_follows_recorded_decisions(tmp_path):
    client = review_app(tmp_path, [
        submission("APP-1", **SETTLED),
        submission("APP-2", name="Ben Iyer", email="ben@example.com"),
        submission("APP-3", name="Chen Das", email="chen@example.com"),
    ])
    decide(client, "APP-1", "decline", note="No.")
    decide(client, "APP-1", "book")
    decide(client, "APP-2", "decline", note="Not now.")

    assert listed_ids(client, "/?decision=book") == ["APP-1"]
    assert listed_ids(client, "/?decision=decline") == ["APP-2"]
    assert listed_ids(client, "/?decision=undecided") == ["APP-3"]
    assert listed_ids(client, "/?decision=more-information") == []


def test_decisions_survive_a_pipeline_run_again(tmp_path):
    lines = [submission("APP-1", **SETTLED)]
    client = review_app(tmp_path, lines)
    decide(client, "APP-1", "more-information", staff="Priya", note="Ask about weekends.")

    client = review_app(tmp_path, lines)  # runs the pipeline into the same folder, then a fresh app

    (row,) = history(client, "APP-1")
    assert (row["Decision"], row["Staff"]) == ("Ask for more information", "Priya")
    assert listed_decisions(client) == {"APP-1": "Ask for more information"}


def test_each_decision_records_the_version_it_was_made_on_and_a_newer_one_is_pointed_out(tmp_path):
    first = submission("APP-1", submitted_at="2026-11-10T10:00:00+05:30", **SETTLED)
    client = review_app(tmp_path, [first])
    decide(client, "APP-1", "more-information", note="Ask about weekends.")
    assert "newer submission" not in page(client, "/application?id=APP-1")

    # The person sends the form again under the same id.
    client = review_app(tmp_path, [first, {**first, "submitted_at": "2026-11-20T09:00:00+05:30"}])
    html = page(client, "/application?id=APP-1")

    assert "submitted at 2026-11-10T10:00:00+05:30" in section(html, "newer-version")
    assert "2026-11-20T09:00:00+05:30" in section(html, "newer-version")
    (row,) = table(html, "history")
    assert row["Version decided on"] == "submitted 2026-11-10T10:00:00+05:30 (earlier version)"

    decide(client, "APP-1", "book")
    rows = table(page(client, "/application?id=APP-1"), "history")
    assert rows[0]["Version decided on"] == "submitted 2026-11-20T09:00:00+05:30"
    assert "newer submission" not in page(client, "/application?id=APP-1")


def test_decisions_on_a_superseded_submission_are_shown_on_the_current_application(tmp_path):
    older = submission("APP-1", submitted_at="2026-11-10T10:00:00+05:30", **SETTLED)
    client = review_app(tmp_path, [older])
    decide(client, "APP-1", "decline", staff="Ravi", note="Cannot come on Saturdays.")

    # The same person applies again under a new id.
    client = review_app(tmp_path, [older, submission("APP-7", submitted_at="2026-11-20T09:00:00+05:30", **SETTLED)])
    html = page(client, "/application?id=APP-7")

    (row,) = table(html, "earlier-decisions")
    assert (row["Application"], row["Decision"], row["Staff"]) == ("APP-1", "Decline", "Ravi")
    assert "No decision yet." in section(html, "decision")
    assert listed_decisions(client) == {"APP-7": "Not decided"}


def test_only_a_current_application_can_be_decided(tmp_path):
    client = review_app(tmp_path, [submission("APP-1", **SETTLED)])

    assert decide(client, "APP-9", "book").status_code == 404


def test_a_form_sent_from_another_site_is_refused(tmp_path):
    client = review_app(tmp_path, [submission("APP-1", **SETTLED)])

    response = client.post("/application/decide", query_string={"id": "APP-1"},
                           data={"decision": "book", "staff": "x"}, headers={"Origin": "https://bad.example"})

    assert response.status_code == 403
    assert listed_decisions(client) == {"APP-1": "Not decided"}


def test_staff_text_in_decisions_is_shown_as_plain_text(tmp_path):
    client = review_app(tmp_path, [submission("APP-1", **SETTLED)])
    decide(client, "APP-1", "decline", staff=f"Priya {MARKUP}", note=f"Because {MARKUP}")

    assert_shown_as_text(page(client, "/application?id=APP-1"))


def exported(client):
    response = client.get("/decisions.csv")
    assert response.status_code == 200
    assert "decisions.csv" in response.headers["Content-Disposition"]
    return list(csv.DictReader(io.StringIO(response.get_data(as_text=True))))


def test_the_list_links_to_the_export(tmp_path):
    client = review_app(tmp_path, [submission("APP-1", **SETTLED)])

    assert 'href="/decisions.csv"' in page(client, "/")


def test_the_export_holds_every_decision_with_the_current_one_marked(tmp_path):
    fields, _ = NEEDS_ACKNOWLEDGING["age fails"]
    client = review_app(tmp_path, [
        submission("APP-1", submitted_at="2026-11-10T10:00:00+05:30", **fields),
        submission("APP-2", name="Ben Iyer", email="ben@example.com"),
    ])
    decide(client, "APP-1", "decline", staff="Ravi", note="Too young.")
    decide(client, "APP-2", "more-information", staff="Priya", note="Which day?")
    decide(client, "APP-1", "book", staff="Priya", note="Guardian named by phone.", acknowledged=True)

    rows = exported(client)

    assert list(rows[0]) == [
        "application_id", "submitted_at", "decision", "reason_or_note", "staff", "override_acknowledged",
        "overridden_checks", "decided_at", "current",
    ]
    assert [(r["application_id"], r["decision"], r["staff"], r["reason_or_note"], r["current"]) for r in rows] == [
        ("APP-1", "decline", "Ravi", "Too young.", "no"),
        ("APP-2", "more-information", "Priya", "Which day?", "yes"),
        ("APP-1", "book", "Priya", "Guardian named by phone.", "yes"),
    ]
    assert rows[0]["submitted_at"] == "2026-11-10T10:00:00+05:30"
    assert (rows[2]["override_acknowledged"], rows[2]["overridden_checks"]) == ("yes", "WOOD age: fail")
    assert rows[0]["override_acknowledged"] == "no"
    assert all(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00", r["decided_at"]) for r in rows)


def test_the_export_with_no_decisions_has_only_its_header(tmp_path):
    client = review_app(tmp_path, [submission("APP-1", **SETTLED)])

    assert exported(client) == []


@pytest.mark.parametrize("text", ["=HYPERLINK(\"https://bad.example\")", "+1+1", "-2+3", "@SUM(A1)", "\uff1d1"])
def test_exported_cells_a_spreadsheet_could_run_as_formulas_are_neutralised(tmp_path, text):
    client = review_app(tmp_path, [submission(text, experience="I knit.", **SETTLED)])
    decide(client, text, "decline", staff=text, note=text)

    (row,) = exported(client)

    assert (row["application_id"], row["staff"], row["reason_or_note"]) == ("'" + text,) * 3


@pytest.mark.parametrize("submitted_at", ["\t=1", "\r=1", "  =1", "\n@x"])
def test_a_formula_behind_spaces_or_control_characters_is_neutralised_too(tmp_path, submitted_at):
    client = review_app(tmp_path, [submission("APP-1", **{**SETTLED, "submitted_at": submitted_at})])
    decide(client, "APP-1", "book", acknowledged=True, note="Time unreadable; booked anyway.")

    (row,) = exported(client)

    assert row["submitted_at"] == "'" + submitted_at


def test_ordinary_exported_text_is_left_as_it_is(tmp_path):
    client = review_app(tmp_path, [submission("APP-1", **SETTLED)])
    decide(client, "APP-1", "decline", staff="Priya", note="Too young: under 16 - sorry")

    (row,) = exported(client)

    assert (row["application_id"], row["staff"], row["reason_or_note"]) == ("APP-1", "Priya", "Too young: under 16 - sorry")


def test_reading_pages_and_exporting_write_nothing_until_a_decision_is_made(tmp_path):
    client = review_app(tmp_path, [submission("APP-1", **SETTLED)])
    before = sorted(path.name for path in (tmp_path / "output").iterdir())

    for url in ["/", "/application?id=APP-1", "/?decision=book", "/decisions.csv"]:
        client.get(url)

    assert sorted(path.name for path in (tmp_path / "output").iterdir()) == before

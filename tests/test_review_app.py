"""The review app, used over HTTP through Flask's test client, against pipeline output."""

import re
import subprocess
import sys
import urllib.parse
import urllib.request
from html.parser import HTMLParser

import pytest

from brasswork.app import create_app
from tests.fake_model import GOOD_REPLY, Answer, model, settings  # noqa: F401
from tests.helpers import PROJECT_ROOT, run_pipeline, submission

# Fields that make the rule checks for WOOD settle, so that none is unclear by accident.
SETTLED = {
    "applicant": {"name": "Asha Rao", "email": "asha@example.com", "date_of_birth": "1990-05-01"},
    "availability": {"timezone": "Asia/Kolkata", "windows": [{"day": "Sat", "from": "10:00", "to": "12:00"}]},
}


def review_app(tmp_path, lines, env=None):
    """Run the pipeline on the lines, then return a test client for the app over its output.

    Drafting is offline unless env gives model settings.
    """
    result = run_pipeline(tmp_path, lines, offline=env is None, env=env)
    assert result.returncode == 0, result.stderr
    app = create_app(tmp_path / "output")
    app.testing = True
    return app.test_client()


def page(client, url):
    response = client.get(url)
    assert response.status_code == 200, response.status_code
    return response.get_data(as_text=True)


class TableReader(HTMLParser):
    """Collects the text of each cell of one table, found by its id."""

    def __init__(self, table_id):
        super().__init__()
        self.table_id = table_id
        self.inside = False
        self.rows = []
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "table" and ("id", self.table_id) in attrs:
            self.inside = True
        elif self.inside and tag == "tr":
            self.rows.append([])
        elif self.inside and tag in ("td", "th"):
            self.cell = ""

    def handle_endtag(self, tag):
        if tag == "table":
            self.inside = False
        elif self.inside and tag in ("td", "th") and self.cell is not None:
            self.rows[-1].append(" ".join(self.cell.split()))
            self.cell = None

    def handle_data(self, data):
        if self.cell is not None:
            self.cell += data


def table(html, table_id):
    """The rows of a table as dicts keyed by its header cells."""
    reader = TableReader(table_id)
    reader.feed(html)
    assert reader.rows, f"no table {table_id}"
    header, *rows = reader.rows
    return [dict(zip(header, row)) for row in rows]


def listed_ids(client, url="/"):
    return [row["Application"] for row in table(page(client, url), "applications")]


def test_the_list_shows_every_current_application_and_no_earlier_one(tmp_path):
    client = review_app(tmp_path, [
        submission("APP-1", experience="I knit."),
        submission("APP-2", name="Ben Iyer", email="ben@example.com"),
        submission("APP-3", submitted_at="2026-11-11T10:00:00+05:30"),  # replaces APP-1
    ])

    rows = table(page(client, "/"), "applications")

    assert [(row["Application"], row["Name"]) for row in rows] == [("APP-2", "Ben Iyer"), ("APP-3", "Asha Rao")]


def test_the_list_shows_areas_tags_needs_review_rule_problems_and_decision_state(tmp_path):
    client = review_app(tmp_path, [
        submission("APP-1", experience="I knit and sew.", **SETTLED),
        submission(
            "APP-2", name="Ben Iyer", email="ben@example.com", requested_areas=["WOOD", "LASER"],
            experience="I build shelves.",
            applicant={"name": "Ben Iyer", "email": "ben@example.com", "date_of_birth": "2014-01-01"},
            availability={"windows": [{"day": "Sat", "from": "10:00", "to": "12:00"}]},
        ),
    ])

    first, second = table(page(client, "/"), "applications")

    assert first["Areas"] == "WOOD"
    assert first["Tags"] == "textiles"
    assert first["Needs review"] == "No"
    assert first["Rule problems"] == "None"  # no induction on record is normal: one gets booked
    assert first["Decision"] == "Not decided"
    assert second["Areas"] == "WOOD, LASER"
    assert second["Tags"] == "woodworking"
    assert second["Needs review"] == "Yes"
    assert second["Rule problems"] == "WOOD age: fail; WOOD availability: unclear; LASER area_open: fail"


def three_applications(tmp_path):
    """APP-1 settles every check; APP-2 fails and is unclear; APP-3 is only unclear."""
    no_zone = {"windows": [{"day": "Sat", "from": "10:00", "to": "12:00"}]}
    return review_app(tmp_path, [
        submission("APP-1", experience="I knit and sew.", **SETTLED),
        submission(
            "APP-2", requested_areas=["WOOD", "LASER"], experience="I build shelves.",
            applicant={"name": "Ben Iyer", "email": "ben@example.com", "date_of_birth": "2014-01-01"},
            availability=no_zone,
        ),
        submission(
            "APP-3", requested_areas=["ELEC"], experience="I solder Arduino kits.",
            applicant={"name": "Chen Das", "email": "chen@example.org", "date_of_birth": "1990-05-01"},
            availability=no_zone,
        ),
    ])


@pytest.mark.parametrize("query, expected", [
    ("", ["APP-1", "APP-2", "APP-3"]),
    ("?area=WOOD", ["APP-1", "APP-2"]),
    ("?area=LASER", ["APP-2"]),
    ("?tag=textiles", ["APP-1"]),
    ("?tag=electronics", ["APP-3"]),
    ("?tag=metalwork", []),
    ("?review=yes", ["APP-2", "APP-3"]),
    ("?review=no", ["APP-1"]),
    ("?rule=fail", ["APP-2"]),
    ("?rule=unclear", ["APP-2", "APP-3"]),
    ("?rule=none", ["APP-1"]),
    ("?decision=undecided", ["APP-1", "APP-2", "APP-3"]),
    ("?decision=decline", []),
    ("?text=SHELVES", ["APP-2"]),
    ("?text=chen%40example", ["APP-3"]),
    ("?text=app-1", ["APP-1"]),
    ("?text=nothing+like+this", []),
    ("?area=WOOD&review=yes", ["APP-2"]),
    ("?area=&tag=&review=&rule=&decision=&text=", ["APP-1", "APP-2", "APP-3"]),
])
def test_the_list_filters_by_area_tag_needs_review_rule_result_decision_and_text(tmp_path, query, expected):
    client = three_applications(tmp_path)

    assert listed_ids(client, "/" + query) == expected


def test_the_filter_form_keeps_what_was_chosen(tmp_path):
    client = three_applications(tmp_path)

    html = page(client, "/?area=LASER&tag=woodworking&review=yes&rule=fail&decision=undecided&text=shel")

    assert '<option value="LASER" selected>' in html
    assert '<option value="woodworking" selected>' in html
    assert '<option value="yes" selected>' in html
    assert '<option value="fail" selected>' in html
    assert '<option value="undecided" selected>' in html
    assert 'value="shel"' in html


def section(html, element_id):
    """The text of the element with this id, with tags and extra spaces removed."""
    class Reader(HTMLParser):
        depth = 0
        text = ""

        def handle_starttag(self, tag, attrs):
            if self.depth or ("id", element_id) in attrs:
                self.depth += 1

        def handle_endtag(self, tag):
            if self.depth:
                self.depth -= 1

        def handle_data(self, data):
            if self.depth:
                self.text += " " + data

    reader = Reader()
    reader.feed(html)
    assert reader.text, f"no element {element_id}"
    return " ".join(reader.text.split())


def test_each_listed_application_links_to_its_own_page(tmp_path):
    client = three_applications(tmp_path)

    html = page(client, "/")

    assert 'href="/application?id=APP-2"' in html


def test_the_application_page_shows_the_original_fields_rule_checks_and_draft_together(tmp_path):
    client = three_applications(tmp_path)

    html = page(client, "/application?id=APP-2")

    original = section(html, "original")
    assert "Ben Iyer" in original and "ben@example.com" in original and "2014-01-01" in original
    assert "I build shelves." in original
    assert "WOOD" in original and "LASER" in original
    checks = table(html, "checks")
    assert [(c["Area"], c["Check"], c["Result"]) for c in checks] == [
        ("WOOD", "area_open", "pass"),
        ("WOOD", "age", "fail"),
        ("WOOD", "induction", "fail"),
        ("WOOD", "availability", "unclear"),
        ("LASER", "area_open", "fail"),
    ]
    assert all(c["Detail"] for c in checks)
    draft = section(html, "draft")
    assert "woodworking" in draft
    assert "offline" in draft  # how it was made


def test_the_draft_is_labelled_as_a_draft_and_not_a_decision(tmp_path):
    client = three_applications(tmp_path)

    draft = section(page(client, "/application?id=APP-1"), "draft")

    assert draft.startswith("Draft")
    assert "not a decision" in draft


def test_the_draft_shows_needs_review_with_its_reasons(tmp_path):
    client = three_applications(tmp_path)

    draft = section(page(client, "/application?id=APP-3"), "draft")

    assert "Needs review: yes" in draft
    assert "availability" in draft.lower()


@pytest.mark.parametrize("odd_id", ["..", ".", "../list", "a/../b", "a/./b", "a//b", "a/"])
def test_a_link_still_leads_to_its_application_after_a_browser_tidies_the_address(tmp_path, odd_id):
    client = review_app(tmp_path, [submission(odd_id, experience="I knit.")])

    (href,) = re.findall(r'href="([^"]*)">' + re.escape(odd_id) + "<", page(client, "/"))
    tidied = urllib.parse.urlsplit(urllib.parse.urljoin("http://localhost/", href.replace("&amp;", "&")))

    html = page(client, tidied.path + ("?" + tidied.query if tidied.query else ""))
    assert f"application_id {odd_id} submitted_at" in section(html, "original")


def test_a_field_nested_very_deep_does_not_break_the_page(tmp_path):
    deep = "bottom"
    for _ in range(1000):
        deep = {"inner": deep}
    client = review_app(tmp_path, [submission("APP-1", extra_field=deep)])

    html = page(client, "/application?id=APP-1")

    assert "bottom" in section(html, "original")


def test_output_files_that_disagree_while_the_pipeline_runs_ask_for_a_reload(tmp_path):
    client = three_applications(tmp_path)
    drafts = tmp_path / "output" / "drafts.jsonl"
    drafts.write_text(drafts.read_text().splitlines()[0] + "\n")  # as if only part were written

    for url in ["/", "/application?id=APP-2"]:
        response = client.get(url)
        assert response.status_code == 503
        assert "reload" in response.get_data(as_text=True).lower()


def test_an_application_that_is_not_current_is_not_found(tmp_path):
    client = three_applications(tmp_path)

    assert client.get("/application?id=APP-9").status_code == 404


def test_an_application_id_with_slashes_spaces_and_other_characters_has_a_working_page(tmp_path):
    odd_id = "APP 7/b?x=1&y#c%20"
    client = review_app(tmp_path, [submission(odd_id, experience="I knit.")])

    (link,) = re.findall(r'href="(/application\?id=[^"]*)"', page(client, "/"))

    assert f"application_id {odd_id} submitted_at" in section(page(client, link.replace("&amp;", "&")), "original")


# Text that would do something if a page rendered it as markup rather than as text.
MARKUP = '<script>alert("x")</script> <img src=x onerror=alert(1)> <a href="https://bad.example">here</a>'
ESCAPED = "&lt;script&gt;alert(&#34;x&#34;)&lt;/script&gt;"


def assert_shown_as_text(html):
    assert "<script" not in html
    assert "<img" not in html
    assert 'href="https://bad.example"' not in html
    assert ESCAPED in html


def test_applicant_text_is_shown_as_plain_text(tmp_path):
    client = review_app(tmp_path, [submission(
        "APP-1", name=f"Asha {MARKUP}", experience=f"I knit. {MARKUP}",
        project_idea="**bold** [click](javascript:alert(1)) https://bad.example/x",
    )])

    for url in ["/", "/application?id=APP-1", "/?text=" + "<script>"]:
        assert_shown_as_text(page(client, url))
    html = page(client, "/application?id=APP-1")
    assert "**bold** [click](javascript:alert(1)) https://bad.example/x" in html  # no Markdown, no links


def test_model_text_is_shown_as_plain_text(tmp_path, model):
    model.answers = [Answer({
        **GOOD_REPLY,
        "summary": f"Summary {MARKUP}",
        "suggested_areas": [{"area_id": "WOOD", "reason": f"Reason {MARKUP}"}],
        "questions_for_staff": [f"Question {MARKUP}"],
        "needs_review": True,
        "review_reasons": [f"Reason to review {MARKUP}"],
    })]
    client = review_app(tmp_path, [submission("APP-1", experience="I made a stool.")], env=settings(model.url))

    html = page(client, "/application?id=APP-1")

    assert_shown_as_text(html)
    assert html.count(ESCAPED) >= 3  # the summary, the reason for the area and the question at least
    assert "test-model" in section(html, "draft")


def set_aside(tmp_path):
    """Two rejected lines and two superseded submissions, one of them under a repeated id."""
    return review_app(tmp_path, [
        submission("APP-1", submitted_at="2026-11-01T10:00:00+05:30", experience="First try."),
        "not json",
        submission("APP-1", submitted_at="2026-11-02T10:00:00+05:30", experience="Second try."),
        submission("APP-2", name="Ben Iyer", email="", phone=""),
        submission("APP-3", submitted_at="2026-11-03T10:00:00+05:30", experience="Third try."),
    ])


def test_every_page_links_to_rejected_lines_and_superseded_submissions(tmp_path):
    client = set_aside(tmp_path)

    for url in ["/", "/application?id=APP-3", "/rejected", "/superseded"]:
        html = page(client, url)
        assert 'href="/rejected"' in html and 'href="/superseded"' in html


def test_rejected_lines_show_their_line_number_application_id_and_reason(tmp_path):
    client = set_aside(tmp_path)

    rows = table(page(client, "/rejected"), "rejected")

    assert [(row["Line"], row["Application"]) for row in rows] == [("2", ""), ("4", "APP-2")]
    assert all(row["Reason"] for row in rows)


def test_superseded_submissions_show_what_replaced_them(tmp_path):
    client = set_aside(tmp_path)

    html = page(client, "/superseded")

    rows = table(html, "superseded")
    assert [(row["Line"], row["Application"], row["Replaced by"]) for row in rows] == [
        ("1", "APP-1", "APP-3"),
        ("3", "APP-1", "APP-3"),
    ]
    assert 'href="/superseded/1"' in html and 'href="/superseded/3"' in html
    assert 'href="/application?id=APP-3"' in html


def test_a_superseded_submission_can_be_read_in_full(tmp_path):
    client = set_aside(tmp_path)

    original = section(page(client, "/superseded/3"), "original")

    assert "Second try." in original and "Asha Rao" in original
    assert client.get("/superseded/5").status_code == 404  # current, not superseded
    assert client.get("/superseded/x").status_code == 404


def test_the_application_page_links_to_the_submissions_it_replaced(tmp_path):
    client = set_aside(tmp_path)

    html = page(client, "/application?id=APP-3")

    assert 'href="/superseded/1"' in html and 'href="/superseded/3"' in html


def test_set_aside_lines_are_shown_as_plain_text(tmp_path):
    client = review_app(tmp_path, [
        submission(MARKUP, submitted_at="2026-11-01T10:00:00+05:30", experience=MARKUP),
        submission("APP-2", submitted_at="2026-11-02T10:00:00+05:30"),
        submission(MARKUP, name="Ben Iyer", email="ben@example.com"),  # rejected: the id is someone else's
    ])

    for url in ["/rejected", "/superseded", "/superseded/1"]:
        assert_shown_as_text(page(client, url))


def test_pages_forbid_scripts_and_content_from_elsewhere(tmp_path):
    client = three_applications(tmp_path)

    for url in ["/", "/application?id=APP-1", "/rejected", "/superseded"]:
        policy = client.get(url).headers["Content-Security-Policy"]
        assert "default-src 'none'" in policy
        assert "script-src" not in policy


def test_one_command_starts_the_app_on_this_machine_only(tmp_path):
    result = run_pipeline(tmp_path, [submission("APP-1")])
    assert result.returncode == 0, result.stderr
    server = subprocess.Popen(
        [sys.executable, "-m", "brasswork.app", "--output", str(tmp_path / "output"), "--port", "0"],
        cwd=PROJECT_ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    try:
        said = ""
        while not (address := re.search(r"Running on (http://\S+)", said)):
            line = server.stdout.readline()
            assert line, f"the app stopped: {said}"
            said += line

        assert address.group(1).startswith("http://127.0.0.1:")
        assert "all addresses" not in said
        with urllib.request.urlopen(address.group(1) + "/", timeout=5) as response:
            assert "APP-1" in response.read().decode("utf-8")
    finally:
        server.terminate()
        server.wait(timeout=5)


def test_an_output_folder_the_pipeline_has_not_written_stops_with_a_clear_message(tmp_path):
    result = run_command_for_app("--output", tmp_path / "empty")

    assert result.returncode == 1
    assert "python3 -m brasswork --input" in result.stderr


def run_command_for_app(*arguments):
    return subprocess.run(
        [sys.executable, "-m", "brasswork.app", *map(str, arguments)],
        cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=30,
    )

"""The review app: staff read current applications beside their rule checks and drafts.

Run it with: python3 -m brasswork.app --output <folder the pipeline wrote>
"""

import argparse
import csv
import io
import sys
from pathlib import Path

from flask import Flask, Response, abort, redirect, render_template, request, url_for
from werkzeug.wrappers import Response as BaseResponse

from brasswork.decisions import DECISION_TYPES, Decision, DecisionStore
from brasswork.review import (
    DECISION_STATES, DRAFTED_BY, OUTPUT_FILES, Application, Filters, OutputNotReady, read_applications,
    read_rejected, read_superseded, texts_in,
)
from brasswork.tags import TAG_WORDS

# Pages load only this app's style sheet: no scripts, and nothing from another site.
SECURITY_POLICY = "default-src 'none'; style-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
LOCAL_ONLY = "127.0.0.1"
DEFAULT_PORT = 5050  # 5000 is taken by AirPlay on macOS
DECISIONS_FILE = "decisions.sqlite"
# A spreadsheet may run a cell that starts with one of these as a formula.
FORMULA_STARTS = ("=", "+", "-", "@", "\uff1d", "\uff0b", "\uff0d", "\uff20")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python3 -m brasswork.app", description="Review Brasswork applications.")
    parser.add_argument("--output", required=True, type=Path, help="the folder the pipeline wrote its results to")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"default {DEFAULT_PORT}")
    parser.add_argument("--decisions", type=Path, help=f"the decisions database; default {DECISIONS_FILE} in the "
                        "output folder, which the pipeline never touches")
    args = parser.parse_args(argv)

    missing = [name for name in OUTPUT_FILES if not (args.output / name).is_file()]
    if missing:
        print(f"{args.output} has no {', '.join(missing)}. Run the pipeline first, for example:\n"
              f"  python3 -m brasswork --input data --output {args.output} --offline", file=sys.stderr)
        return 1
    # The app needs no settings from .env, which may hold a model key.
    create_app(args.output, args.decisions).run(host=LOCAL_ONLY, port=args.port, load_dotenv=False)
    return 0


def create_app(output_folder: Path, decisions_path: Path | None = None) -> Flask:
    """An app that shows the pipeline output in output_folder and records decisions in decisions_path.
    Files are read on each request, so a new pipeline run shows without a restart."""
    app = Flask(__name__)
    app.jinja_env.globals["texts_in"] = texts_in
    store = DecisionStore(decisions_path or output_folder / DECISIONS_FILE)

    def applications_with_decisions() -> list[Application]:
        applications = read_applications(output_folder)
        latest = store.latest()
        for application in applications:
            if application.application_id in latest:
                application.decision = latest[application.application_id].decision
        return applications

    def current_application(application_id: str) -> Application:
        found = [a for a in applications_with_decisions() if a.application_id == application_id]
        if not found:
            abort(404)
        return found[0]

    def show_application(application: Application, form: dict[str, str] | None = None,
                         errors: list[str] | None = None) -> str:
        earlier_submissions = [
            s for s in read_superseded(output_folder) if s.replaced_by == application.application_id
        ]
        earlier_ids = {s.application_id for s in earlier_submissions} - {application.application_id}
        decisions = store.all()
        return render_template(
            "application.html", application=application, earlier_submissions=earlier_submissions,
            decision_states=DECISION_STATES, drafted_by=DRAFTED_BY, decision_types=DECISION_TYPES,
            history=[d for d in decisions if d.application_id == application.application_id],
            earlier_decisions=[d for d in decisions if d.application_id in earlier_ids],
            form=form or {}, errors=errors or [],
        )

    @app.after_request
    def forbid_scripts(response: Response) -> Response:
        response.headers["Content-Security-Policy"] = SECURITY_POLICY
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.get("/")
    def application_list() -> str:
        applications = applications_with_decisions()
        filters = Filters(
            area=request.args.get("area", ""),
            tag=request.args.get("tag", ""),
            review=request.args.get("review", ""),
            rule=request.args.get("rule", ""),
            decision=request.args.get("decision", ""),
            text=request.args.get("text", ""),
        )
        return render_template(
            "list.html",
            applications=[a for a in applications if filters.keep(a)],
            total=len(applications),
            filters=filters,
            areas=sorted({area for a in applications for area in a.areas}),
            tags=list(TAG_WORDS),
            decision_states=DECISION_STATES,
        )

    # The id goes in the query, not the path: a browser would tidy an id such as ".." out of a path.
    @app.get("/application")
    def application_page() -> str:
        return show_application(current_application(request.args.get("id", "")))

    @app.post("/application/decide")
    def decide() -> BaseResponse | tuple[str, int]:
        if not from_this_app():
            abort(403)
        application = current_application(request.args.get("id", ""))
        form = {name: request.form.get(name, "").strip() for name in ("decision", "staff", "note", "acknowledged")}
        errors = decision_problems(application, form)
        if errors:
            return show_application(application, form, errors), 400
        overriding = form["decision"] == "book" and bool(application.checks_to_override)
        store.add(
            application.application_id, application.submitted_at, form["decision"], form["note"], form["staff"],
            override_acknowledged=overriding,
            overridden_checks="; ".join(f"{c.area_id} {c.check}: {c.result}" for c in application.checks_to_override)
            if overriding else "",
        )
        return redirect(url_for("application_page", id=application.application_id), 303)

    @app.get("/decisions.csv")
    def export_decisions() -> Response:
        response = Response(decisions_csv(store.all()), mimetype="text/csv")
        response.headers["Content-Disposition"] = "attachment; filename=decisions.csv"
        return response

    @app.get("/rejected")
    def rejected_list() -> str:
        return render_template("rejected.html", rejected=read_rejected(output_folder))

    @app.get("/superseded")
    def superseded_list() -> str:
        return render_template("superseded.html", superseded=read_superseded(output_folder))

    @app.get("/superseded/<int:line_number>")
    def superseded_page(line_number: int) -> str:
        found = [s for s in read_superseded(output_folder) if s.line_number == line_number]
        if not found:
            abort(404)
        return render_template("superseded_submission.html", submission=found[0])

    @app.errorhandler(OutputNotReady)
    def output_not_ready(error: OutputNotReady) -> tuple[str, int]:
        return render_template("not_ready.html", problem=str(error)), 503

    return app


def from_this_app() -> bool:
    """Whether a form was sent from this app's own pages, so that another site open in the
    browser cannot record decisions."""
    origin = request.headers.get("Origin")
    return origin is None or origin == request.host_url.rstrip("/")


def decision_problems(application: Application, form: dict[str, str]) -> list[str]:
    """Why a decision cannot be recorded as filled in; none when it can."""
    problems = []
    if form["decision"] not in DECISION_TYPES:
        problems.append("Choose a decision.")
    if not form["staff"]:
        problems.append("Put your name on the decision.")
    if form["decision"] == "decline" and not form["note"]:
        problems.append("A decline needs a reason.")
    if form["decision"] == "book" and application.checks_to_override and not (form["acknowledged"] and form["note"]):
        problems.append("Some checks failed or are unclear. To book anyway, tick the box and say why in the note.")
    return problems


def decisions_csv(decisions: list[Decision]) -> str:
    """Every decision, oldest first, with the latest one for each application marked current."""
    current = {decision.application_id: decision.number for decision in decisions}
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow([
        "application_id", "submitted_at", "decision", "reason_or_note", "staff", "override_acknowledged",
        "overridden_checks", "decided_at", "current",
    ])
    for d in decisions:
        writer.writerow([neutralised(cell) for cell in [
            d.application_id, d.submitted_at, d.decision, d.note, d.staff, "yes" if d.override_acknowledged else "no",
            d.overridden_checks, d.decided_at, "yes" if current[d.application_id] == d.number else "no",
        ]])
    return out.getvalue()


def neutralised(text: str) -> str:
    """The text, with a ' in front if a spreadsheet could take it for a formula."""
    if text[:1] in ("\t", "\r") or text.lstrip().startswith(FORMULA_STARTS):
        return "'" + text
    return text


if __name__ == "__main__":
    sys.exit(main())

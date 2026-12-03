"""The review app: staff read current applications beside their rule checks and drafts.

Run it with: python3 -m brasswork.app --output <folder the pipeline wrote>
"""

import argparse
import sys
from pathlib import Path

from flask import Flask, Response, abort, render_template, request

from brasswork.review import (
    DECISION_STATES, DRAFTED_BY, OUTPUT_FILES, Filters, OutputNotReady, read_applications, read_rejected,
    read_superseded, texts_in,
)
from brasswork.tags import TAG_WORDS

# Pages load only this app's style sheet: no scripts, and nothing from another site.
SECURITY_POLICY = "default-src 'none'; style-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
LOCAL_ONLY = "127.0.0.1"
DEFAULT_PORT = 5050  # 5000 is taken by AirPlay on macOS


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python3 -m brasswork.app", description="Review Brasswork applications.")
    parser.add_argument("--output", required=True, type=Path, help="the folder the pipeline wrote its results to")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"default {DEFAULT_PORT}")
    args = parser.parse_args(argv)

    missing = [name for name in OUTPUT_FILES if not (args.output / name).is_file()]
    if missing:
        print(f"{args.output} has no {', '.join(missing)}. Run the pipeline first, for example:\n"
              f"  python3 -m brasswork --input data --output {args.output} --offline", file=sys.stderr)
        return 1
    # The app needs no settings from .env, which may hold a model key.
    create_app(args.output).run(host=LOCAL_ONLY, port=args.port, load_dotenv=False)
    return 0


def create_app(output_folder: Path) -> Flask:
    """An app that shows the pipeline output in output_folder. Files are read on each request,
    so a new pipeline run shows without a restart."""
    app = Flask(__name__)
    app.jinja_env.globals["texts_in"] = texts_in

    @app.after_request
    def forbid_scripts(response: Response) -> Response:
        response.headers["Content-Security-Policy"] = SECURITY_POLICY
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.get("/")
    def application_list() -> str:
        applications = read_applications(output_folder)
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
        application_id = request.args.get("id", "")
        found = [a for a in read_applications(output_folder) if a.application_id == application_id]
        if not found:
            abort(404)
        earlier_submissions = [s for s in read_superseded(output_folder) if s.replaced_by == application_id]
        return render_template(
            "application.html", application=found[0], earlier_submissions=earlier_submissions,
            decision_states=DECISION_STATES, drafted_by=DRAFTED_BY,
        )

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


if __name__ == "__main__":
    sys.exit(main())

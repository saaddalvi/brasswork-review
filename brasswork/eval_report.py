"""Score the saved evaluation results and write eval.md. Every figure in it is worked out here."""

import json
import re
import statistics
from dataclasses import dataclass
from pathlib import Path

from brasswork.drafting import BY_CODE, BY_CODE_AFTER_FAILURE
from brasswork.labelled import Case, Sample
from brasswork.tags import TAG_WORDS

NOTHING = "–"


@dataclass
class Result:
    """The saved runs of one model, or of the offline drafter."""

    name: str
    run_at: str
    runs: list[list[dict]]  # each run: entries with "sample_id", "seconds" and "draft"

    @property
    def entries(self) -> list[dict]:
        return [entry for run in self.runs for entry in run]


def write_report(path: Path, folder: Path, sample: Sample) -> None:
    """Write eval.md from every result saved in the folder."""
    results, left_out = load_results(folder, sample)
    cases = {case.submission.application_id: case for case in sample.cases}
    lines = [
        "# Evaluation of the drafting step",
        "",
        "Written by `python3 -m brasswork.evaluate`. Do not edit it by hand: run the command again.",
        "",
        f"The labelled sample holds {len(cases)} made-up applications. Figures are pooled over all runs",
        "of a model, so each sample counts once per run. The sample has no applicant details, requested",
        "areas or availability, so rule checks and suggested areas are not measured.",
        "",
        *side_by_side(results, cases),
        *per_tag(results, cases),
        *across_runs(results, cases),
        *wrong_cases(results, cases),
    ]
    if left_out:
        lines += ["## Saved results left out", "",
                  "These could not be read, or were made from a different labelled sample. Run them again.", ""]
        lines += [f"- {code(name)}" for name in left_out]
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8", errors="backslashreplace", newline="\n")


def load_results(folder: Path, sample: Sample) -> tuple[list[Result], list[str]]:
    """The saved results that can be scored, offline first, and the names of the files that cannot."""
    results = []
    left_out = []
    for path in sorted(folder.glob("*.json")):
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
            if saved["sample_fingerprint"] != sample.fingerprint:
                raise ValueError
            results.append(Result(saved["model"] or BY_CODE, saved["run_at"], saved["runs"]))
        except (ValueError, KeyError, TypeError):
            left_out.append(path.name)
    results.sort(key=lambda r: (r.name != BY_CODE, r.name))
    return results, left_out


def side_by_side(results: list[Result], cases: dict[str, Case]) -> list[str]:
    columns = []
    for result in results:
        judged = [(cases[e["sample_id"]], e["draft"]) for e in result.entries]
        exact = sum(draft["tags"] == case.expected_tags for case, draft in judged)
        agree = sum(draft["needs_review"] == case.expected_needs_review for case, draft in judged)
        wanted = [draft["needs_review"] for case, draft in judged if case.expected_needs_review]
        unwanted = [draft["needs_review"] for case, draft in judged if not case.expected_needs_review]
        seconds = [e["seconds"] for e in result.entries if e["draft"]["drafted_by"] != BY_CODE_AFTER_FAILURE]
        columns.append({
            "Runs": str(len(result.runs)),
            "Run at (UTC)": result.run_at,
            "Drafts scored": str(len(judged)),
            "Fallback drafts among them": str(fallbacks(result)),
            "Tag exact match": rate(exact, len(judged)),
            "Needs review agreement": rate(agree, len(judged)),
            "Needs review missed (expected, not marked)": f"{wanted.count(False)} of {len(wanted)}",
            "Needs review added (marked, not expected)": f"{unwanted.count(True)} of {len(unwanted)}",
            "Samples whose tags changed between runs": changed(result, lambda d: d["tags"]),
            "Samples whose needs review changed between runs": changed(result, lambda d: d["needs_review"]),
            "Samples whose draft changed in any way between runs": changed(result, lambda d: d),
            "Seconds per draft, median": timing(seconds, statistics.median),
            "Seconds per draft, mean": timing(seconds, statistics.fmean),
            "Seconds per draft, slowest": timing(seconds, max),
        })
    rows = [[measure, *(column[measure] for column in columns)] for measure in (columns[0] if columns else [])]
    lines = ["## Side by side", "", *table(["Measure", *(r.name for r in results)], rows), "",
             "A tag exact match means the draft's tags are the expected ones, no more and no fewer.",
             "Times are for drafts that did not fall back, and include any retries and waits for a",
             "rate limit.", ""]
    for result in results:
        if fallbacks(result):
            lines += [f"**{cell(result.name)}:** {fallbacks(result)} of {len(result.entries)} drafts are "
                      "offline fallbacks, made without the model. They are scored with the rest, as staff "
                      "would receive them, so these figures are not the model's alone.", ""]
    return lines


def per_tag(results: list[Result], cases: dict[str, Case]) -> list[str]:
    header = ["Tag", *(f"{r.name} {measure}" for r in results for measure in ("precision", "recall"))]
    rows = []
    for tag in TAG_WORDS:
        row = [tag]
        for result in results:
            judged = [(tag in e["draft"]["tags"], tag in cases[e["sample_id"]].expected_tags)
                      for e in result.entries]
            right = judged.count((True, True))
            row.append(rate(right, sum(given for given, _ in judged)))
            row.append(rate(right, sum(expected for _, expected in judged)))
        rows.append(row)
    return ["## Per-tag precision and recall", "",
            "Precision: of the drafts given the tag, how many were expected to have it. Recall: of the",
            f"drafts expected to have it, how many were given it. {NOTHING} means there were none.", "",
            *table(header, rows), ""]


def across_runs(results: list[Result], cases: dict[str, Case]) -> list[str]:
    lines = ["## Each run", ""]
    for result in results:
        rows = []
        for number, run in enumerate(result.runs, start=1):
            exact = sum(e["draft"]["tags"] == cases[e["sample_id"]].expected_tags for e in run)
            agree = sum(e["draft"]["needs_review"] == cases[e["sample_id"]].expected_needs_review for e in run)
            rows.append([str(number), rate(exact, len(run)), rate(agree, len(run))])
        lines += [f"### {cell(result.name)}", "",
                  *table(["Run", "Tag exact match", "Needs review agreement"], rows), ""]
        for label, part in [("Tags", "tags"), ("Needs review", "needs_review")]:
            ids = changed_ids(result, lambda d: d[part])
            if ids:
                lines += [f"{label} changed between runs for: {', '.join(map(code, ids))}.", ""]
    return lines


def wrong_cases(results: list[Result], cases: dict[str, Case]) -> list[str]:
    lines = ["## Wrong cases", "",
             "Every draft whose tags or needs review mark differ from what was expected.", ""]
    for result in results:
        lines += [f"### {cell(result.name)}", ""]
        found = []
        for sample_id, case in cases.items():
            # Runs that went wrong in the same way are listed together.
            outcomes: dict[str, tuple[dict, list[int]]] = {}
            for number, run in enumerate(result.runs, start=1):
                for entry in run:
                    draft = entry["draft"]
                    if entry["sample_id"] != sample_id or (
                            draft["tags"] == case.expected_tags
                            and draft["needs_review"] == case.expected_needs_review):
                        continue
                    key = json.dumps([draft["tags"], draft["needs_review"], draft["drafted_by"]])
                    outcomes.setdefault(key, (draft, []))[1].append(number)
            for draft, numbers in outcomes.values():
                found += wrong_case(case, draft, numbers)
        lines += found or ["None."]
        lines.append("")
    return lines


def wrong_case(case: Case, draft: dict, numbers: list[int]) -> list[str]:
    record = case.submission.record
    runs = f"run{'s' if len(numbers) > 1 else ''} {', '.join(map(str, numbers))}"
    fallback = ", offline fallback" if draft["drafted_by"] == BY_CODE_AFTER_FAILURE else ""
    lines = [f"- {code(case.submission.application_id)} ({runs}{fallback})",
             f"  - Experience: {code(record['experience'])}",
             f"  - Project idea: {code(record['project_idea'])}"]
    if draft["tags"] != case.expected_tags:
        lines.append(f"  - Tags: expected {tag_list(case.expected_tags)}, got {tag_list(draft['tags'])}")
    if draft["needs_review"] != case.expected_needs_review:
        lines.append(f"  - Needs review: expected {yes_no(case.expected_needs_review)}, "
                     f"got {yes_no(draft['needs_review'])}")
        lines += [f"    - Reason given: {code(reason)}" for reason in draft["review_reasons"]]
    return lines


def fallbacks(result: Result) -> int:
    return sum(e["draft"]["drafted_by"] == BY_CODE_AFTER_FAILURE for e in result.entries)


def changed_ids(result: Result, part) -> list[str]:
    """The samples for which this part of the draft was not the same in every run."""
    seen: dict[str, set[str]] = {}
    for entry in result.entries:
        value = json.dumps(part(entry["draft"]), sort_keys=True)
        seen.setdefault(entry["sample_id"], set()).add(value)
    return [sample_id for sample_id, values in seen.items() if len(values) > 1]


def changed(result: Result, part) -> str:
    if len(result.runs) < 2:
        return "not measured with 1 run"
    return f"{len(changed_ids(result, part))} of {len(result.runs[0])}"


def rate(count: int, total: int) -> str:
    share = f"{100 * count / total:.0f}%" if total else NOTHING
    return f"{share} ({count} of {total})"


def timing(seconds: list[float], measure) -> str:
    if not seconds:
        return NOTHING
    value = measure(seconds)
    return "under 0.01" if value < 0.01 else f"{value:.2f}"


def table(header: list[str], rows: list[list[str]]) -> list[str]:
    written = [header, ["---"] * len(header), *rows]
    return [f"| {' | '.join(map(cell, row))} |" for row in written]


def cell(text: str) -> str:
    """Text that cannot break out of a table cell or a line."""
    return " ".join(text.split()).replace("|", "\\|").replace("<", "&lt;")


def code(text: str | None) -> str:
    """Typed or model-written text, shown as it is: no markup or link in it takes effect."""
    text = " ".join((text or "").split())
    if not text:
        return "(nothing)"
    fence = "`" * (1 + max(map(len, re.findall("`+", text)), default=0))
    gap = " " if text.startswith("`") or text.endswith("`") else ""
    return f"{fence}{gap}{text}{gap}{fence}"


def tag_list(tags: list[str]) -> str:
    return ", ".join(tags) if tags else "none"


def yes_no(value: bool) -> str:
    return "yes" if value else "no"

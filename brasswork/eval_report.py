"""Score the saved evaluation results and write eval.md. Every figure in it is worked out here."""

import json
import re
import statistics
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from brasswork.drafting import BY_CODE, BY_CODE_AFTER_FAILURE
from brasswork.labelled import Case, LabelledSample
from brasswork.tags import TAG_WORDS

NOTHING = "–"
Part = Callable[[dict], object]  # picks out of a draft what is to be compared


@dataclass
class Result:
    """The saved runs of one model, or of the offline drafter."""

    name: str
    run_at: str
    runs: list[list[dict]]  # each run: entries with "sample_id", "seconds" and "draft"

    @property
    def entries(self) -> list[dict]:
        return [entry for run in self.runs for entry in run]


def write_report(path: Path, folder: Path, sample: LabelledSample) -> None:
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


def load_results(folder: Path, sample: LabelledSample) -> tuple[list[Result], list[str]]:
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
    columns = [measures(result, cases) for result in results]
    names = list(columns[0]) if columns else []
    rows = [[name, *(column[name] for column in columns)] for name in names]
    lines = ["## Side by side", "", *table(["Measure", *(r.name for r in results)], rows), "",
             "A tag exact match means the draft's tags are the expected ones, no more and no fewer.",
             "Changes between runs compare only drafts that did not fall back, for the samples that",
             "have at least two. Times are for drafts that did not fall back, and include any retries",
             "and waits for a rate limit.", ""]
    for result in results:
        if count := fallbacks(result.entries):
            lines += [f"**{cell(result.name)}:** {count} of {len(result.entries)} drafts are offline "
                      "fallbacks, made without the model. They are scored with the rest, as staff would "
                      "receive them, so the scores are not the model's alone.", ""]
    return lines


def measures(result: Result, cases: dict[str, Case]) -> dict[str, str]:
    """One column of the side by side table: each measure's name and figure."""
    entries = result.entries
    marked = [(cases[e["sample_id"]].expected_needs_review, e["draft"]["needs_review"]) for e in entries]
    expected = sum(wanted for wanted, _ in marked)
    seconds = [e["seconds"] for e in entries if not is_fallback(e["draft"])]
    return {
        "Runs": str(len(result.runs)),
        "Run at (UTC)": result.run_at,
        "Drafts scored": str(len(entries)),
        "Fallback drafts among them": str(fallbacks(entries)),
        "Tag exact match": exact_match(entries, cases),
        "Needs review agreement": review_agreement(entries, cases),
        "Needs review missed (expected, not marked)": f"{marked.count((True, False))} of {expected}",
        "Needs review added (marked, not expected)": f"{marked.count((False, True))} of {len(marked) - expected}",
        "Samples whose tags changed between runs": changed(result, lambda d: d["tags"]),
        "Samples whose needs review changed between runs": changed(result, lambda d: d["needs_review"]),
        "Samples whose draft changed in any way between runs": changed(result, lambda d: d),
        "Seconds per draft, median": timing(seconds, statistics.median),
        "Seconds per draft, mean": timing(seconds, statistics.fmean),
        "Seconds per draft, slowest": timing(seconds, max),
    }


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
        rows = [[str(number), exact_match(run, cases), review_agreement(run, cases), str(fallbacks(run))]
                for number, run in enumerate(result.runs, start=1)]
        header = ["Run", "Tag exact match", "Needs review agreement", "Fallback drafts"]
        lines += [f"### {cell(result.name)}", "", *table(header, rows), ""]
        changes: list[tuple[str, Part]] = [("Tags", lambda d: d["tags"]),
                                           ("Needs review", lambda d: d["needs_review"])]
        for label, part in changes:
            ids, _ = compare_runs(result, part)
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
                            tags_right(case, draft) and review_right(case, draft)):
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
    fallback = ", offline fallback" if is_fallback(draft) else ""
    lines = [f"- {code(case.submission.application_id)} ({runs}{fallback})",
             f"  - Experience: {code(record['experience'])}",
             f"  - Project idea: {code(record['project_idea'])}"]
    if not tags_right(case, draft):
        lines.append(f"  - Tags: expected {tag_list(case.expected_tags)}, got {tag_list(draft['tags'])}")
    if not review_right(case, draft):
        lines.append(f"  - Needs review: expected {yes_no(case.expected_needs_review)}, "
                     f"got {yes_no(draft['needs_review'])}")
        lines += [f"    - Reason given: {code(reason)}" for reason in draft["review_reasons"]]
    return lines


def tags_right(case: Case, draft: dict) -> bool:
    return draft["tags"] == case.expected_tags


def review_right(case: Case, draft: dict) -> bool:
    return draft["needs_review"] == case.expected_needs_review


def is_fallback(draft: dict) -> bool:
    return draft["drafted_by"] == BY_CODE_AFTER_FAILURE


def fallbacks(entries: list[dict]) -> int:
    return sum(is_fallback(e["draft"]) for e in entries)


def exact_match(entries: list[dict], cases: dict[str, Case]) -> str:
    return rate(sum(tags_right(cases[e["sample_id"]], e["draft"]) for e in entries), len(entries))


def review_agreement(entries: list[dict], cases: dict[str, Case]) -> str:
    return rate(sum(review_right(cases[e["sample_id"]], e["draft"]) for e in entries), len(entries))


def compare_runs(result: Result, part: Part) -> tuple[list[str], int]:
    """The samples whose drafts differ in this part between runs, and how many could be compared.

    A fallback is left out: it differs because the model did not answer, not because it varies.
    """
    seen: dict[str, list[str]] = {}
    for entry in result.entries:
        if not is_fallback(entry["draft"]):
            seen.setdefault(entry["sample_id"], []).append(json.dumps(part(entry["draft"]), sort_keys=True))
    compared = {sample_id: values for sample_id, values in seen.items() if len(values) > 1}
    return [sample_id for sample_id, values in compared.items() if len(set(values)) > 1], len(compared)


def changed(result: Result, part: Part) -> str:
    if len(result.runs) < 2:
        return "not measured with 1 run"
    ids, compared = compare_runs(result, part)
    return f"{len(ids)} of {compared}"


def rate(count: int, total: int) -> str:
    share = f"{100 * count / total:.0f}%" if total else NOTHING
    return f"{share} ({count} of {total})"


def timing(seconds: list[float], measure: Callable[[list[float]], float]) -> str:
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

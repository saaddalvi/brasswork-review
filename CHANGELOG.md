# Changelog

## Unreleased

### Changed

- The model is told what each tag covers and how to choose tags, and is asked for its quotes
  before its tags. The list of open areas now comes with the instructions instead of inside the
  applicant's data, where a small model took it for the applicant's interests.
- For an application with no usable text, nothing the model wrote about the applicant is kept:
  no tags, quotes, suggestions, summary or questions.

### Added

- Decisions in the review app: book an induction, ask for more information, or decline with a
  reason, with the staff member's name and nothing chosen beforehand. Booking despite a failed or
  unclear `area_open`, `age` or `availability` check needs a tick and a note. Decisions are only
  ever added, never changed, in `decisions.sqlite`, which a new pipeline run leaves alone. Each records
  the submission time of the version decided on. The page shows the history, points out a newer
  version under the same id, and shows decisions on the person's superseded submissions. The
  decision state on the list and its filter follow recorded decisions.
- `decisions.csv` export of every decision, with the current one marked and formula-like cells
  neutralised.
- Review app: `python3 -m brasswork.app --output <folder>` serves the pipeline's output on
  this computer only. A list of current applications shows areas, draft tags, needs review, rule
  problems and decision state, with filters for each and a text search. Each application's page
  shows the fields as submitted, its rule checks and its draft, labelled as a draft. Rejected
  lines and superseded submissions can be viewed. All applicant and model text is shown as plain
  text, and pages forbid scripts.
- `superseded_submissions.jsonl`: each superseded submission as typed, for the review app.
- `requirements.txt`, holding Flask for the review app.
- Evaluation command: `python3 -m brasswork.evaluate --input <folder> --output <folder>
  [--offline] [--runs <n>]` drafts the labelled sample with the pipeline's drafting code and
  writes `eval.md`: tag exact-match rate, precision and recall for each tag, needs review
  agreement, every wrong case, change between runs and time per draft. Raw results are saved for
  each model, so that several appear side by side.
- Drafting with a model through any OpenAI-compatible chat completions endpoint, set by
  `LLM_BASE_URL`, `LLM_MODEL` and `LLM_API_KEY`, with `.env.example`. A missing base URL or model
  name stops the run with a message.
- Only the free text and requested areas are sent, with names, contacts and birth dates blanked
  and sentences about personal matters or steering the draft left out.
- Every reply is checked: disallowed tags, closed or unknown areas and inexact quotes are
  dropped, missing fields are filled, and needs review can only be turned on.
- Limited retries, then an `offline-fallback` draft marked needs review. An endpoint that keeps
  failing is no longer tried.
- Progress lines while the model drafts.
- A certificate that cannot be verified is named as the cause, is not retried, and the README
  says how to fix it.

## 0.1

The pipeline runs end to end in offline mode.

### Added

- `drafts.jsonl` with one offline draft per current application: tags that leave out what the
  applicant does not want, exact evidence quotes, suggested open areas, questions for staff, and
  needs review with reasons.
- `current_applications.jsonl`, for the review app to read.
- Tests that offline mode needs no key and uses no network.
- Pipeline command: `python3 -m brasswork --input <folder> --output <folder> [--offline]`,
  ending with a summary of counts.
- `rejected.csv` for lines that cannot be used: broken JSON, non-objects, blank or badly encoded
  lines, missing required fields, badly shaped fields, and an application id reused by a
  different person. One bad line never stops the run.
- Repeat applicants: the same person is recognised despite disguised contact details, family
  members sharing a contact stay separate, and earlier submissions go to `superseded.csv`.
- Tests that run the command on small input folders and read the outputs.
- `rule_checks.csv` with the `area_open`, `age` and `induction` checks for every area each
  current application asks for, with a plain-language detail. The input folder must now hold
  `areas.json`; if it cannot be used, the run stops and says why.
- The `availability` check in `rule_checks.csv`: windows are converted from the applicant's time
  zone and must overlap an open slot by at least 60 minutes. A missing or unknown time zone is
  unclear, with a note on whether the times would fit in the makerspace's zone. `areas.json` must
  now give a known `slot_timezone` and readable `open_slots`.

# Changelog

## Unreleased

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

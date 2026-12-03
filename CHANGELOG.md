# Changelog

## Unreleased

### Added

- Pipeline command: `python3 -m brasswork --input <folder> --output <folder> [--offline]`,
  ending with a summary of counts.
- `rejected.csv` for lines that cannot be used: broken JSON, non-objects, blank or badly encoded
  lines, missing required fields, badly shaped fields, and an application id reused by a
  different person. One bad line never stops the run.
- Repeat applicants: the same person is recognised despite disguised contact details, family
  members sharing a contact stay separate, and earlier submissions go to `superseded.csv`.
- Tests that run the command on small input folders and read the outputs.

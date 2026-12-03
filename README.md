# Brasswork application review

Reads applications to use work areas at Brasswork Makerspace and prepares them for a staff
member. A model drafts; a person decides. Nothing here decides anything about an applicant.

So far the pipeline reads the applications, sets aside unusable lines and handles people who
applied more than once. Rule checks, drafts, the review app and the evaluation are still to come.
Words such as *current application* and *superseded submission* are defined in
[GLOSSARY.md](GLOSSARY.md).

## Setup

You need Python 3.11 or newer. Running the pipeline needs nothing else.

## Run the pipeline

From this folder:

```sh
python3 -m brasswork --input data --output output --offline
```

| Option | Meaning |
| --- | --- |
| `--input` | Folder holding `applications.jsonl`. It is only read, never changed. |
| `--output` | Folder to write the results to. It is created if needed. |
| `--offline` | Make no network calls and need no key. No model is used yet, so for now the results are the same without it. |

| Output file | Contents |
| --- | --- |
| `rejected.csv` | `line_number` (from 1), `application_id` where it could be read, `reason` |
| `superseded.csv` | `application_id`, `replaced_by` (the same person's current application) |

## How repeat applicants are recognised

- Two submissions come from the same person when their names match and they share an email or
  a phone number, and their birth dates do not conflict. Chains of matches count.
- Names and contacts are compared ignoring capitals, spacing and invisible characters. Phones
  are compared on their last 10 digits. An email without `@`, or a phone with fewer than 7
  digits or only one repeated digit, is treated as a placeholder and matches nothing.
- If a chain of matches reaches two different birth dates, it is split by birth date. A
  submission without one joins the date it matches, or stays apart if it matches several.
- The latest `submitted_at` is current, and the later line wins a tie. A time that is unreadable
  or has no offset ranks oldest.
- A repeated `application_id` from the same person is treated as applying again. From a
  different person, the later line is rejected.

## Tests and type check

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest
.venv/bin/mypy brasswork tests
```

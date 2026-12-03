# Brasswork application review

Reads applications to use work areas at Brasswork Makerspace and prepares them for a staff
member. A model drafts; a person decides. Nothing here decides anything about an applicant.

So far the pipeline reads the applications, sets aside unusable lines, handles people who
applied more than once, checks whether each requested area is open, the applicant's age,
any induction on record and whether their availability fits the opening hours, and drafts a note
on each current application without a model. Drafting with a model, the review app and the
evaluation are still to come.
Words such as *current application* and *superseded submission* are defined in
[GLOSSARY.md](GLOSSARY.md).

## Setup

You need Python 3.11 or newer. Running the pipeline needs nothing else on macOS or Linux. Windows
has no built-in time zone data, so there also run `pip install tzdata` (the test requirements
include it).

## Run the pipeline

From this folder:

```sh
python3 -m brasswork --input data --output output --offline
```

| Option | Meaning |
| --- | --- |
| `--input` | Folder holding `applications.jsonl` and `areas.json`. It is only read, never changed. |
| `--output` | Folder to write the results to. It is created if needed. |
| `--offline` | Make no network calls and need no key. Model drafting is not built yet, so for now the drafts are made the same way without it. |

| Output file | Contents |
| --- | --- |
| `rejected.csv` | `line_number` (from 1), `application_id` where it could be read, `reason` |
| `superseded.csv` | `application_id`, `replaced_by` (the same person's current application) |
| `rule_checks.csv` | `application_id`, `area_id`, `check`, `result` (`pass`, `fail` or `unclear`), `detail` |
| `drafts.jsonl` | One draft per current application, with the fields given in the brief |
| `current_applications.jsonl` | Each current application as typed (spaces around its id removed), for the review app. It holds personal data. |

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

## Rule checks

Code runs these for each distinct area a current application asks for. Ages and inductions are
judged on the `as_of` date in `areas.json`. A result is information for the staff member, not a
decision.

| Check | `pass` | `fail` | `unclear` |
| --- | --- | --- | --- |
| `area_open` | The area's status is `open` | It has another status, or is not in `areas.json` | Never |
| `age` | Old enough, with a named guardian if young enough to need one | Below the minimum age, or needs a guardian and none is named | Birth date missing or impossible (including in the future or over 120 years ago), or the stated age disagrees with it |
| `induction` | A valid induction is already on record | None on record, or it has expired | The area's induction is on record with a missing, unreadable or future date, and no other record of it is valid |
| `availability` | One window overlaps one open slot by at least 60 minutes | No window does, or the area has no open slots | The time zone is missing or unknown, no windows are given, or none fits and some cannot be read |

- A closed or unknown area gets only its `area_open` row.
- A guardian counts as named unless the name is blank, has no letters, or is `n/a`, `none`,
  `nil` or `null`.
- An induction is valid through the 12-month anniversary of its completion. For one completed on
  29 February, that is 28 February.
- A stated age is compared with the age on the export date.
- Availability windows (in the applicant's `timezone`) and open slots (in `slot_timezone`) are
  compared as real moments in the week starting on the export date, so daylight saving time is
  that week's. Overlaps are not added together.
- A window or slot that ends earlier than it starts runs past midnight. `24:00` means the end of
  the day. One that starts and ends at the same time covers nothing and counts as unreadable.
- A day is a name such as `Sat` or `Saturday`, and a time is `HH:MM` on the 24-hour clock. A time
  zone is an IANA name such as `Europe/London`. Capitals do not matter.
- With a missing or unknown time zone, the detail says whether any times given would fit if they
  were in the makerspace's zone. The free-text availability note is not interpreted.
- The run stops with a message if `areas.json` has an unknown `slot_timezone`, or an open area has
  a slot that is not a readable `[day, from, to]`. The slots of other areas are not read.

## Offline drafts

A draft is a note for a staff member and has no authority. With `--offline`, code writes it from
word lists: `drafted_by` is `offline` and `model` is empty.

- **Tags** come from words in the experience and project idea. Words after "don't want", "not
  interested in", "instead of" and similar, in the same clause, are left out.
- **Evidence** quotes the sentence, or part of a very long one, exactly as typed.
- **Suggested areas** are open areas whose name points to one of the tags, asked for or not.
  Nothing is suggested for `software` or `repair` unless an area's name says so.
- **Needs review** is set, with reasons, when neither the experience nor the project idea says
  anything (blank, only symbols, "N/A", one word repeated), when text looks non-English, mentions
  health, a criminal record or money trouble, or seems meant to steer the tool or the page, when a
  rule check is unclear, and when a submission time is unusable (also on a superseded submission
  of the same person).
- A sentence that mentions a personal matter, or tries to steer the draft, is not used for tags,
  suggestions or quotes. The summary and questions never repeat applicant text.

Word lists miss things and sometimes flag harmless text (a wheelchair ramp project reads as a
health matter). They know little beyond English, so
non-English text usually gets no tags, and a rare phrasing of a personal matter or of "not
wanted" can slip through. Read the original application before deciding.

## Tests and type check

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest
.venv/bin/mypy brasswork tests
```

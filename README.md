# Brasswork application review

Reads applications to use work areas at Brasswork Makerspace and prepares them for a staff
member. A model drafts; a person decides. Nothing here decides anything about an applicant.

So far the pipeline reads the applications, sets aside unusable lines, handles people who
applied more than once, checks whether each requested area is open, the applicant's age,
any induction on record and whether their availability fits the opening hours, and drafts a note
on each current application, with a model or without one. A second command measures the drafting
on the labelled sample. A local web app shows the results to staff, who record their own
decisions in it and export them.
Words such as *current application* and *superseded submission* are defined in
[GLOSSARY.md](GLOSSARY.md).

## Setup

You need Python 3.11 or newer. Running the pipeline needs nothing else on macOS or Linux. Windows
has no built-in time zone data, so there also run `pip install tzdata`. The review app needs
Flask. To install both where they are needed:

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Then run the commands below with `.venv/bin/python` in place of `python3`.

## Run the pipeline

From this folder, without a model:

```sh
python3 -m brasswork --input data --output output --offline
```

With a model, set the endpoint first and leave out `--offline`:

```sh
cp .env.example .env    # then fill it in; .env is never committed
set -a; source .env; set +a
python3 -m brasswork --input data --output output
```

| Variable | Meaning |
| --- | --- |
| `LLM_BASE_URL` | Base address of an OpenAI-compatible API, such as `http://127.0.0.1:8080/v1`. `/chat/completions` is added to it. Required. |
| `LLM_MODEL` | Model name to ask for. Required. |
| `LLM_API_KEY` | Sent as a bearer token. Leave empty for a local server that needs none. |
| `LLM_TIMEOUT_SECONDS` | Optional: how long to wait for one reply. 60 if not set. |

| Option | Meaning |
| --- | --- |
| `--input` | Folder holding `applications.jsonl` and `areas.json`. It is only read, never changed. |
| `--output` | Folder to write the results to. It is created if needed. |
| `--offline` | Make no network calls, need no key, and draft by code alone. |

| Output file | Contents |
| --- | --- |
| `rejected.csv` | `line_number` (from 1), `application_id` where it could be read, `reason` |
| `superseded.csv` | `application_id`, `replaced_by` (the same person's current application) |
| `rule_checks.csv` | `application_id`, `area_id`, `check`, `result` (`pass`, `fail` or `unclear`), `detail` |
| `drafts.jsonl` | One draft per current application, with the fields given in the brief |
| `current_applications.jsonl` | Each current application as typed (spaces around its id removed), for the review app. It holds personal data. |
| `superseded_submissions.jsonl` | Each superseded submission as typed, with its `line_number`, `application_id` and `replaced_by`, for the review app. It holds personal data. |

## Review applications

After the pipeline has run, start the review app on its output folder:

```sh
python3 -m brasswork.app --output output
```

Then open <http://127.0.0.1:5050>. The app listens on this computer only, never on the network;
`--port` picks another port. It reads the output folder on every page, so a new pipeline run shows
without a restart. The only file it writes is the decisions database, `decisions.sqlite` in the
output folder, made when the first decision is recorded. The pipeline never touches it, so
decisions survive a new run. It holds staff names and is kept out of git.

- **Applications** lists every current application with its areas, draft tags, needs review,
  rule problems and decision state. Filter by area, tag, needs review, rule result, decision
  state, or any text in the application or its draft summary. A failed induction check is not
  counted as a rule problem: it only means an induction must be booked.
- An application's page shows every field as submitted, its rule checks, and the draft, which is
  labelled as a suggestion and not a decision, with how it was made and by which model. It links
  to any earlier submissions it replaced.
- Below them, a staff member records their own **decision**: book an induction, ask for more
  information, or decline. Nothing is chosen beforehand, and the draft never fills anything in.
  Every decision needs the staff member's name, and a decline needs a reason. Booking when an
  `area_open`, `age` or `availability` check failed or is unclear needs a tick and a note saying
  why; it is never blocked. A missing induction needs nothing: booking one is the normal case.
- Decisions are only ever added, never changed, and the latest one is current. The **history**
  shows each with its time, staff member, note, any checks it overrode, and the `submitted_at` of
  the version decided on. If the person has since sent a newer version under the same id, the page
  says so. Decisions made on a person's superseded submissions are shown on their current
  application.
- **Export all decisions to decisions.csv**, on the applications list, downloads every decision
  with `application_id`, `submitted_at`, `decision`, `reason_or_note`, `staff`,
  `override_acknowledged`, `overridden_checks`, `decided_at` (UTC) and `current` (`yes` for the
  latest per application). A cell that a spreadsheet could run as a formula gets a `'` in front.
- **Rejected lines** and **Superseded submissions** list what the pipeline set aside, and a
  superseded submission can be read in full, so staff can check nothing was set aside wrongly.

All applicant and model text is shown as plain text: markup, links and Markdown in it are shown,
never run or followed. Pages also forbid scripts and anything loaded from another site, and a
decision sent from another site's page is refused. If a page
says the results are not ready, the pipeline is rewriting the folder: reload in a moment.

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

## Model drafts

Without `--offline`, each current application is drafted by the model: `drafted_by` is `llm` and
`model` is `LLM_MODEL`. Rule checks are still made by code, and their results are not sent.

**What is sent:** the experience, the project idea, the availability note, the ids of the
requested areas (an unknown one only as "unknown area"), and the ids and names of the open areas.
Nothing else from the application is sent. In the free text:

- sentences that mention a sensitive matter, or seem meant to steer the draft, are left out;
- email addresses, runs of seven or more digits, the applicant's, guardian's and emergency
  contact's names (whole or in part), and the usual ways of writing the birth date are blanked;
- each field is cut after 4000 characters.

Blanking is by pattern, so it can miss a contact spelt out in words, a nickname, a misspelt name
or another person's name. It can also blank harmless text, such as a name that is also a word.

**What is checked:** the applicant's text is passed as marked data that the model is told not to
obey, and its reply is never trusted.

- Tags outside the allowed list, and suggested areas that are closed or unknown, are dropped.
- A quote that is not word for word in the field it names is dropped, and the draft needs review.
- Missing fields are filled by code.
- Code turns needs review on for the same reasons as offline; the model can add reasons but never
  turn it off. Anything from the model other than a clear no counts as asking for review.
- If a sensitive matter is found by the word lists, by the model, or in the model's wording, the
  summary is written by code and the model's questions and reasons are dropped. When the word
  lists missed it, quotes are dropped too, tags are kept only where words in the text support
  them, and suggestions are made from those tags.

**When it fails:** a timeout, server error or unreadable reply is tried 3 times in all, and a rate
limit 5 times, waiting between tries (for a rate limit, as long as the endpoint asks, up to 60
seconds). An error that asking again cannot fix, such as a refused key, is not retried. A request
called bad (HTTP 400) is first asked again without the optional settings. The application then
gets an offline draft with `drafted_by` `offline-fallback`, needing review. If the endpoint itself
fails for 3 applications in a row, the rest are not tried and all get fallback drafts. Unreadable
replies and refused single requests (HTTP 400, 413, 422) do not count towards this. The run's
summary counts the fallbacks and gives the latest failure.

### Certificate errors

If the run says the endpoint's certificate could not be verified, Python cannot check any HTTPS
server's identity, and nothing was sent. The usual cause is Python from python.org on macOS, which
comes without root certificates. Install them once, with your version number:

```sh
"/Applications/Python 3.14/Install Certificates.command"
```

Or point Python at the certificates macOS already has, in the terminal you run the pipeline in:

```sh
export SSL_CERT_FILE=/etc/ssl/cert.pem
```

For a server with its own certificate, set `SSL_CERT_FILE` to that certificate's file. Checking is
never switched off.

## Evaluate the drafting

This drafts the labelled sample with the same code as the pipeline, three times over, and
compares the tags and the needs review mark with the expected ones. Without a model:

```sh
python3 -m brasswork.evaluate --input data --output output --offline
```

With a model, set the variables as above and leave out `--offline`. `--runs` changes the number
of runs. The input folder must hold `labelled_sample.jsonl` and `areas.json`.

| Output file | Contents |
| --- | --- |
| `eval.md` | Tag exact-match rate, precision and recall for each tag, needs review agreement, every wrong case, change between runs and seconds per draft |
| `eval/offline.json`, `eval/model-<name>.json` | The raw results: every draft of every run, with the seconds it took |

`eval.md` is written from all the raw results in `eval/`, so evaluating one model after another
puts them side by side. Evaluating a model again replaces its own file only. Results made from a
different labelled sample are left out, and said to be. They do not record which version of the
code made them, so run every model again after changing how drafts are made.

A model draft that fell back to the offline drafter is scored like any other, and `eval.md` says
how many did; changes between runs and times leave fallbacks out. Times include retries and waits
for a rate limit. Results are saved after every run. If a whole run gets nothing from the model,
the command stops and keeps only the runs before it.

Results are kept by `LLM_MODEL`, so give each model, and each quantisation of it, its own name.

## Models used

Three local models and one hosted model were run on the labelled sample with the same code. The
figures below are from `output/eval.md`, which `python3 -m brasswork.evaluate` wrote, and come
from 3 runs of the 30 samples each. The offline drafter is included for comparison.

| | Offline drafter | Qwen2.5-3B (local) | SmolLM3-3B (local) | Llama-3.2-3B (local) | Gemini 3.5 Flash-Lite (hosted) |
| --- | --- | --- | --- | --- | --- |
| Tag exact match | 93% (84 of 90) | 63% (57 of 90) | 60% (54 of 90) | 53% (48 of 90) | 79% (71 of 90) |
| Needs review agreement | 100% (90 of 90) | 100% (90 of 90) | 97% (87 of 90) | 30% (27 of 90) | 98% (88 of 90) |
| Needs review missed | 0 of 12 | 0 of 12 | 0 of 12 | 0 of 12 | 0 of 12 |
| Offline fallback drafts | – | 0 | 3 | 0 | 2 |
| Samples whose tags changed between runs | 0 of 30 | 0 of 30 | 0 of 29 | 0 of 30 | 3 of 29 |
| Seconds per draft, median | under 0.01 | 4.26 | 5.63 | 5.10 | 2.22 |

- **The offline drafter** scores highest, but its word lists were written with this sample in
  view, and the sample's wording is short and repetitive. It is likely to do worse on other
  applications, more so than a model.
- **Qwen2.5-3B** is the local model to use. It agrees with every needs review mark and never
  needed a fallback. It misses a tag more often than it adds a wrong one; the one it adds most
  is `software`.
- **SmolLM3-3B** gets stuck on one sample in every run, repeating a tag until the request times
  out after 60 seconds, three times over, so that sample takes about 3 minutes and falls back.
  The table's times leave fallbacks out.
- **Llama-3.2-3B** rarely copies its quotes word for word. The guard drops each such quote and
  marks the draft for review, so 63 of 78 drafts that need no review were marked.
- **Gemini 3.5 Flash-Lite** tags best of the models, but adds `repair` too often. Its fallbacks
  came from Gemini being busy (HTTP 503) and one reply that could not be read. Its figures are
  from the prompt before its last rewording, and it is to be evaluated again.

The prompt was improved using what went wrong on this sample, so every model's score on it is
likely to be higher than on other applications. Its wording was also checked on twelve
separately invented cases, and phrases that echoed particular samples were reworded. No sentence
of the sample is in the prompt.

Which run's output is committed in `output/` is still to be decided.

### The local model

| | |
| --- | --- |
| Model | Qwen2.5-3B-Instruct, the `qwen2.5-3b-instruct-q4_k_m.gguf` file from [`Qwen/Qwen2.5-3B-Instruct-GGUF`](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF) |
| Parameters | 3.1 billion, by Qwen's count (llama.cpp counts 3,397,103,616 weights in the file) |
| Quantisation | Q4_K_M, a 2.1 GB file |
| Runtime | llama.cpp `llama-server` version 1.0.0 (build 12359, commit `b1b770d90`), installed with Homebrew |
| Settings | Temperature 0 and a JSON reply format, sent by the pipeline. Everything else is llama-server's default |
| Hardware | MacBook Air, Apple M5 (10-core CPU: 4 Super and 6 Efficiency cores; 8-core GPU, which llama.cpp uses through Metal), 16 GB memory, macOS 27.0 |
| Time per draft | Median 4.26 seconds, mean 4.32, slowest 6.91, over 90 drafts |

To run it:

```sh
brew install llama.cpp
llama-server -hf Qwen/Qwen2.5-3B-Instruct-GGUF:Q4_K_M --port 8080   # downloads the model once
```

Then, in another terminal:

```sh
export LLM_BASE_URL=http://127.0.0.1:8080/v1 LLM_MODEL=Qwen2.5-3B-Instruct-Q4_K_M LLM_API_KEY=
python3 -m brasswork --input data --output output
```

`LLM_MODEL` is only a label here: llama-server answers with the model it loaded.

### The hosted model

Google Gemini, free tier, through its OpenAI-compatible endpoint:
`LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/`,
`LLM_MODEL=gemini-3.5-flash-lite`, and a key from Google AI Studio in `LLM_API_KEY`. In December
2026, the account's limits page in Google AI Studio showed 15 requests a minute and 500
a day for this model on the free tier, and the pipeline makes about one per current
application. The code waits and asks again when the limit is reached.

## Tests and type check

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest
.venv/bin/mypy brasswork tests
```

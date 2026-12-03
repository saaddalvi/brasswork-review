# AI log

## Tools used

- **Claude Code** (Anthropic's coding assistant): planning questions, writing the spec and
  tickets, writing code and tests, and reviewing them.

## Where the AI was wrong or was changed

### 1. It would have kept an older submission over a newer one (planning)

- **What happened:** the AI first proposed rejecting any repeated `application_id` and keeping
  the first line that used it.
- **How it was noticed:** a review of the plan against the data dictionary ("a person may apply
  again. Their latest submission replaces the earlier ones"), before any code was written.
- **Change:** a repeated id from the same person now counts as applying again, and the latest
  submission is current. Only an id reused by a different person rejects the later line.

### 2. It reported a blank line that is not in the data (planning)

- **What happened:** while looking through `applications.jsonl`, the AI reported a blank line.
- **How it was noticed:** on rechecking, the "line" came from how it had split the file: the
  newline at the end of the file produced an empty last piece.
- **Change:** the finding was withdrawn, and the spec says a trailing newline is not a line.

### 3. Its first grouping code could lose a person's latest submission (ticket 01)

- **What happened:** the AI's code rejected every line with a reused `application_id` in one
  pass. A line judged "a different person" only because of another line that was rejected in
  the same pass was thrown out too. Its split of conflicting birth dates also separated two
  submissions that matched directly, and it removed hidden characters after normalising text,
  so some disguised names still did not match.
- **How it was noticed:** a separate AI review of the code against the spec, which gave small
  inputs that reproduced each fault.
- **Change:** each fault got a failing test first. Reused ids are now rejected one at a time
  with regrouping, a submission without a birth date joins the one date it matches, and
  hidden characters are removed before normalising.

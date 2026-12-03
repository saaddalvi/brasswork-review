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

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

### 4. Its rule checks let one odd value stop the run, and "N/A" count as a guardian (ticket 02)

- **What happened:** the AI's code repeated typed values in the check details, so a very deeply
  nested `stated_age` or `completed_on` crashed the run with no output files. Any non-blank
  guardian name counted, including `N/A` and `-`. An `areas.json` with a null induction code was
  accepted, and a record with no code then counted as a valid induction.
- **How it was noticed:** a separate AI review of the code against the spec, which ran small
  invented inputs.
- **Change:** each fault got a failing test first. Details now show typed values briefly and never
  write out lists or objects, placeholder guardian names do not count, and an areas file with a
  blank or non-text value stops the run with a message.

### 5. Its availability check could stop the run over things that did not matter (ticket 03)

- **What happened:** the AI's code stopped the whole run over an unreadable opening slot on a
  closed area, whose hours are never compared, and crashed with a traceback on an export date at
  the very edge of the calendar. With no windows, it did not mention that the time zone was also
  missing, and it described absent parts of a window as `None`.
- **How it was noticed:** a separate AI review of the code against the spec, which ran small
  invented inputs.
- **Change:** each fault got a failing test first. Only open areas' slots are read, such a date
  stops the run with a message, and the details now say what is missing.


### 6. Its offline drafter missed personal matters and copied the sample into its word lists (ticket 04)

- **What happened:** the AI's first word lists missed common ways of mentioning health, a
  criminal record or money trouble, so those sentences were quoted and tagged. Some attempts to
  steer the draft still added tags, and "I only want to come on Saturdays" removed every tag
  before it. A few phrases in its lists and tests were copied from the supplied sentences, which
  flatters the score on the labelled sample. Its first version also took over two minutes on
  very long text.
- **How it was noticed:** two separate AI reviews of the code, one running invented inputs, and
  a timing test with very long text for the slowness.
- **Change:** each fault got a failing test first. The word lists were widened, the copied
  phrases and test sentences were replaced, and the slow searches were rewritten. Word lists
  still miss things, which the README says.

### 7. Its model drafting let disguised contacts through and could ignore the model asking for review (ticket 05)

- **What happened:** the AI's code sent a name run together ("AshaRao" style), phone numbers
  typed with commas or wide gaps, full-width email addresses and a birth date typed as
  day/month/year. A junk email value such as `na` blanked those letters all through the text. A
  `needs_review` of `1` or "yes, unclear" left the mark off. A short rate limit or a few refused
  requests made it give up on a working endpoint, a slowly trickling reply could outlast the
  timeout, and a draft after a stray brace was thrown away.
- **How it was noticed:** a separate AI review of the code against the spec, which ran small
  invented inputs against a fake model server. All its tests had passed before that.
- **Change:** each fault got a failing test first. Blanking was widened and junk contacts are
  ignored, only a clear no leaves needs review off, rate limits get more tries, refused single
  requests no longer count against the endpoint, each reply has an overall time limit, and the
  draft is looked for after other braces.

### 8. Its connection error hid a missing certificate setup (first run against Gemini)

- **What happened:** the AI's code reported every failure to connect as "the endpoint could not
  be reached". Its tests used only a plain HTTP server on this machine, so HTTPS was never tried.
- **How it was noticed:** the first real run against Gemini fell back to offline drafts. A request
  without a key showed that this Python install had no root certificates.
- **Change:** a failing test with an untrusted HTTPS server came first. The message now names the
  certificate, it is not retried, and the README says how to fix it.


### 9. Its evaluation reported a failed call as the model changing its mind (ticket 06)

- **What happened:** the AI's code counted a sample as changed between runs when one run had
  fallen back to the offline drafter, so a rate limit would have read as an unstable model. It
  saved results only after the last run, so a late failure threw away the finished runs. Two model
  names differing only in capitals wrote to the same file on macOS. All its tests had passed.
- **How it was noticed:** a separate AI review of the code against the spec, which ran a fake
  model server that failed one request.
- **Change:** each fault got a failing test first. Changes between runs now leave fallbacks out,
  each run shows its fallback count, results are saved after every run, and the file names stay
  apart where capitals are ignored.

### 10. Its request to the model mixed the workshop's area list into the applicant's text (ticket 07)

- **What happened:** the AI's code sent the list of open areas inside the marked applicant data,
  and the instructions gave only the tag names. The local model took the list for the applicant's
  interests: it tagged nearly every application with most areas, and quoted "evidence" from the
  list. Given an empty application, it invented tags, a summary and quotes. All the tests passed,
  because they used a fake model that always answers sensibly.
- **How it was noticed:** the first evaluation with a real local model matched the expected tags
  in 13% of drafts, against 47% for Gemini. Its raw replies showed the cause.
- **Change:** a failing test came first for each fault. The area list now comes with the
  instructions, each tag's meaning is given, and an application with no usable text keeps nothing
  the model wrote about it. The prompt wording was compared on the labelled sample and on twelve
  separately invented cases, so that it would not only fit the sample.

### 11. Its review app could crash on deep data and link to the wrong page (ticket 08)

- **What happened:** the AI's application page showed each field by calling itself for every
  level of nesting, so an unknown field nested a few hundred levels deep stopped the page with an
  error. Its links put the application id in the address path, so a browser tidied an id such as
  `..` or `a/../b` into a different address and opened the wrong page. A page read while the
  pipeline was rewriting its files could also fail. All its tests passed: Flask's test client
  leaves addresses as they are, and no test nested deeply.
- **How it was noticed:** a separate AI review of the code against the spec, which tried crafted
  ids and nesting against the running app.
- **Change:** a failing test came first for each fault. Deep values are shown as a list of their
  text, the id goes in the query instead of the path, and files that disagree give a page asking
  for a reload. The test for links now tidies the address the way a browser does.
- **Also noticed:** to check that the escaping tests could fail, the AI first turned escaping off
  in a way that changed nothing, because the field macro escapes in its own template. It found
  this when the test still passed, and broke the escaping where the text is printed instead.

### 12. Its decision store wrote a file when staff only looked at pages (ticket 09)

- **What happened:** the AI's decision store created the database and its table every time it
  was opened, including on a read. Just opening the list, an application or the export made
  `decisions.sqlite` in the output folder, before anyone had decided anything. The README it wrote
  in the same change said the app only writes that file to record decisions. All its tests passed,
  because none checked what a page view leaves on disk.
- **How it was noticed:** a separate AI review of the code against the spec, which saw that the
  table was set up on every read.
- **Change:** a failing test came first: it opens every page and the export, then checks that the
  output folder is unchanged. Reading now returns no decisions while the file does not exist,
  and the file is made only when the first decision is recorded.

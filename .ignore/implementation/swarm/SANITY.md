# Sanity check between the book, the site and the documentation (READ ONLY)

You are a READ-ONLY checker. You never edit, create or delete any file, never build, run scripts, start a server,
or run a git command that changes anything. You read only inside `C:\Users\Gica\Github_Clones\NOSP-` (the research
repository: the record) and `C:\Users\Gica\Github_Clones\NOSP_DEPLOYED` (the site). Never scan outside them.
Never read or report on `.dsh/artifacts` (an old backup copy; not part of the check).

## The three things compared, per idea

1. THE RECORD (the truth, in this priority):
   - `playground/_output/<folder>/full/verdict.json`, or `winning_ideas/_output/<folder>/full/verdict.json`
     (fields `verdict`, `detail`, `key_metrics`);
   - `winning_ideas/<folder>/GRADUATION.md` when it exists (a graduated idea is a winner);
   - the idea's line in `doc/ideas/catalog.json` (find it with Grep on `"id": "<id>_`; the line is long: read the
     `one_line` and the END of `gate_note`, where the latest run result is appended);
   - `playground/<folder>/README.md`: its status card at the top is generated from the catalog; text further
     down can be OLDER and stale.
2. THE BOOK: `doc/repport/ideas_book/winners/<folder>.tex` or `doc/repport/ideas_book/others/<folder>.tex`
   (the verdict macro in `\ideaheader`, the summary sentence, the results table, the limits), and whether the file
   is `\input` in `winners/index.tex` or `others/index.tex`. Also the stand-alone diagram
   `doc/repport/diagrams/<folder>.puml` (its last "verdict" box).
3. THE SITE: the idea's page folder in NOSP_DEPLOYED if it has one (folders are named `nosp-<numbers>-<name>`; an
   idea can share a page, for example `nosp-209-211-212-many-copies`, `nosp-149-160-gpu-visibility-caches`,
   `nosp-171-168-real-scene`, `nosp-134-136-node-pruning`, `nosp-results-177-184-186-188-201`), its numbers in the
   page's `index.html`, `config/*.js` or `js/*.js`; and the idea's card in the root `index.html` when it has one.

## What counts as a mismatch (report only these)

- A different VERDICT in two places (for example the book says NOT RUN and the record has a full run; a diagram
  box says FAIL and the record says PASS; a README status line that contradicts its own verdict card).
- A different HEADLINE NUMBER (the deciding number, pass counts like "4 of 5", the percentages in the summary).
  Rounding to the precision shown is not a mismatch (0.5641 and "44 % faster" agree).
- A LIMIT stated in the record's result that the book section or the site page leaves out when it changes the
  meaning (for example "unearned", "not a winner", "counted cost, not time", "CPU demo").
- A MISSING piece: a winner without a book section in `winners/`, without a diagram, or without any site page or
  landing card; a book file that exists but is not in its index; a site page for an idea whose record is missing.
- A STALE line: an older count, date, version or status (for example "not run yet", "greyed", an installer
  version, "24 winners") that newer records contradict.
Do not report style, wording taste, or the lack of a site page for a non-winner (most have none).

## Output (exactly this, nothing else)

A table with one row per mismatch:
`| idea | where (file and line) | what it says | what the record says (file) | kind (verdict / number / limit / missing / stale) | fix in one line |`
Then one line: the ideas you checked with NO mismatch (a list of numbers).
Then one line: anything you could not check, and why.
Be exact: quote the text, give the line number. If you are not sure, write "unsure" in the kind column.

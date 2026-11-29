# Sanity fixes (EDIT ONLY) : second step of the sanity check, owner's picks of 2026-11-29

You already produced a table of mismatches for your range. The owner has seen the summary and picked: fix all,
verify each. Now fix the rows of YOUR OWN table, one by one. First read
`C:\Users\Gica\Github_Clones\NOSP-\.ignore\implementation\swarm\RULES.md` (rules 1 to 8 apply, with the changes below).

## For every row

1. VERIFY FIRST. Open the record file again (verdict.json, GRADUATION.md, summary, the catalog line) and the place
   you flagged. If the record does not clearly support the fix, or you marked the row "unsure" and it stays unsure
   after reading, DO NOT EDIT: list it in your report as "left, reason".
2. Make the smallest edit that makes the text agree with the record. Keep the sentence style of the file. Do not
   rewrite sections. Do not touch anything that is not in your table.
3. Numbers are copied from the record, rounded as the file already rounds. Never invent.

## What you may edit

- `doc/repport/ideas_book/others/<idea>.tex` and `winners/<idea>.tex` of your ideas.
- `doc/repport/diagrams/<idea>.puml` of your ideas (text of boxes only; never change arrows or structure; inside a
  puml string a line break is the two characters backslash and n, keep them as they are). Do not touch `.png`.
- `playground/<idea>/README.md` of your ideas: ONLY text below the generated status card (never the card at the top,
  never line 7 "Current status").
- Site page folders of your ideas in `C:\Users\Gica\Github_Clones\NOSP_DEPLOYED\nosp-...` (html, config js, ui js).

## What you must NOT edit (list the row in your report as "for the main session")

- `doc/ideas/catalog.json`, anything under `winning_ideas/`, anything under `playground/_output/` or
  `winning_ideas/_output/` (records are never edited), `index.tex`, `main.tex`, `preamble.tex`,
  the site's root `index.html`, the site's `README.md`, `common/`, `.ignore/`, `.dsh/`.
- No scripts, no builds, no git, no new files except where your message names one.

## Tex rules

- Escape `%` as `\%` and `_` as `\_` in text. No em dashes. First person. The word "agent" never appears.
- HEADER WORD (owner's pick: "run word plus the final standing"). Where your table says the header verdict differs
  from the run file, replace the third argument of `\ideaheader` (the `\verdictFail` / `\verdictRest` macro) by a
  short coloured text of at most nine words that gives the run file's word first and the standing second. Use
  exactly this form: `\textcolor{nospRest}{\textbf{PASS 3 of 3; confirmation FAILED, not graduated}}`
  Other examples: `PASS 9 of 9, not graduated`, `INCOMPLETE, recorded BLOCKED`, `PASS 30 of 30, measurement only`,
  `FAIL 0 of 6, closed for good`. Use colour `nospFail` when the run word is FAIL, `nospRest` otherwise.
  Also fix a "Verdict word: ..." sentence in the same file so that it says the same thing.
- A missing limit (invalid hardware record, "unearned", integrity REVIEW flag) is added as ONE sentence in the limits
  part of the section, or one short line in the diagram's verdict box.

## Report (short)

A table: `| idea | file | fixed / left / for the main session | one line |`. Nothing else. No background shells.

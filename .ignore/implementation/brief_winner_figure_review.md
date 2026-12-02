# Brief: review every figure of the winner sections (2026-12-01)

Owner's request: figures and diagrams in the winners report have mistakes. Check each one. Correct: accept. Correct but
unclear or badly drawn: adjust. Wrong: fix.

Repository: `C:\Users\Gica\Github_Clones\NOSP-`. Python: `tools/training/.venv/Scripts/python.exe`.

## Where things are
- Section text: `doc/repport/ideas_book/winners/<id>_*.tex` (every `\includegraphics` and its `\caption`).
- Pictures: `doc/repport/figures/winners/*.png`, each drawn by `doc/repport/figures/winners/scripts/<same name>.py`
  (run it with no arguments to re-render). Diagrams: `doc/repport/diagrams/*.puml` + `.png`. App screenshots:
  `doc/repport/figures/snapshots/`.
- The record to check against (READ ONLY): `winning_ideas/<id>_*/README.md`, `GRADUATION.md`, its `_output` verdict
  files, and the numbers in the section's own tables.

## For each figure of your sections
1. Read the PNG with the Read tool (look at it), read its caption, and read the script that drew it.
2. Check, against the record and the script's own geometry:
   - geometry and logic: what is coloured kept/skipped/hit/missed must follow the rule the idea states (compute it, do
     not eyeball); arrows, cones, frusta point the right way and cover what they claim to cover;
   - numbers: every number drawn or captioned matches the record (same value, same unit, same scene);
   - labels and legend: every colour and mark is in the legend, nothing in the legend is unused, no text overlaps or is
     cut off, titles match the content;
   - caption: says what the picture shows, says "schematic" when it is one, names its source.
3. Decide: ACCEPT (correct and clear), ADJUST (correct, but unclear, cluttered, cut off, or misleading at a glance),
   or FIX (wrong).
4. For ADJUST and FIX: edit the script, re-render, READ the new PNG, and repeat until it is right. Edit the caption in
   the .tex when the picture's meaning changed.

## Hard rules
- Never edit anything under `winning_ideas/`, `playground/`, `src/`, `_shared`. Only the figure scripts, their PNGs,
  `.puml` files and the winner `.tex` captions.
- Never invent a number. If the record does not give it, remove it from the picture or mark the picture schematic.
- App screenshots are not re-shot: only crop/annotation scripts may change. If a screenshot itself is wrong, report it.
- In .tex: never write the word "agent", no em dash, escape `_` and `%`, no `\url` inside a caption.
- Do not build the book, do not run git, do not start long runs. Do not scan outside the repository.
- Do not stop early: every figure of your sections gets a verdict.

## Report back (plain text, short)
One line per figure: `<section id> | <file name> | ACCEPT / ADJUST / FIX | what was wrong and what you changed`.
Then a list of the files you changed, and anything you could not fix and why.

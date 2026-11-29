# Rules for every worker of the 2026-11-29 swarm (read fully before anything else)

Repository: `C:\Users\Gica\Github_Clones\NOSP-`. Site repository: `C:\Users\Gica\Github_Clones\NOSP_DEPLOYED`.

1. You EDIT FILES ONLY. Never build, compile, test, run a flow, run Python scripts, start a server, or run any git
   command that changes anything (no add, commit, push, checkout, stash). Reading with Read, Grep, Glob is fine.
2. Write ONLY the files your brief lists. Never touch: `winning_ideas/`, any folder that holds a `GRADUATED.md`,
   `playground/_shared/`, `doc/ideas/catalog.json`, index files (`index.tex`, `main.tex`, `FeatureRegistry.*`,
   `CMakeLists.txt`), the site's root `index.html`, `.ignore/todo/*`, `.ignore/owner_decisions.md`.
   If your task seems to need one of them, do not edit it: say so in your final report.
3. Never scan the whole drive. Search only inside the two repositories above.
4. Every number you write comes from the record: the idea's line in `doc/ideas/catalog.json` (fields `one_line`,
   `abstract`, `gate_note`; find it with Grep on `"id": "<id>_`), the idea's `playground/<folder>/README.md`, its
   `configs/`, its `scripts/`, its plan in `.ignore/implementation/plan_<id>*.md`, and summaries under
   `playground/_output/<folder>/`. Never invent, round differently, or guess a number. If a number is not on record,
   write "not recorded".
5. Plain, short English sentences. Simple percentages ("5 % faster"). First person ("I tested"). The word "agent"
   must never appear in any file you write. No em dashes.
6. A FAIL is written as a FAIL, a recorded pass that is not a winner is written as that. Never upgrade a verdict.
7. Wrongly hidden parts ("holes") are reported, never called a pass criterion.
8. Finish with a short report: the files you wrote, anything you could not find on record, anything you left undone.
   No background shells.

## Book sections (tex)

- Copy the structure of `doc/repport/ideas_book/template_idea.tex`: the nine parts in the same order.
- Imitate a finished section: `doc/repport/ideas_book/others/207_tree_model_picker.tex` (a loser) or
  `doc/repport/ideas_book/winners/183_curved_occlusion_statues.tex` (a winner). Read one fully first.
- File name: `<playground folder name>.tex`. In `\ideaheader` write underscores as `\string_`.
- Verdict macro: use the ones the example files use (`\verdictWin`, `\verdictFail`); for another verdict look at how
  other files in `others/` mark it (Grep `\\verdict` in that folder) and use an existing macro only.
- Use only macros and TikZ styles that already appear in other sections or in `preamble.tex` / `diagrams.tex`.
  Escape `%`, `_`, `&`, `#` in text. Every `\begin` has its `\end`. Tables: `booktabs` as in the template.
- Each section has at least the Mechanism TikZ diagram and the Test gate TikZ diagram.

## Stand-alone diagrams (puml)

- One file per idea: `doc/repport/diagrams/<playground folder name>.puml`.
- Copy the header block (theme and skinparams) and the style of `doc/repport/diagrams/78_root_bvh_wider_meshes.puml`
  exactly; read it and one more (`75_root_split_bvh_index.puml`) first.
- Content: the idea's flow stage by stage (packages = stages from the idea's `scripts/` and README), the arms and
  baselines, the gate, and a last box with the recorded verdict and its deciding number.
- Valid PlantUML: starts `@startuml`, ends `@enduml`, every alias unique, arrows only between declared aliases.
- Do not write the `.png`: the main session renders it.

## Site pages

- Read `C:\Users\Gica\Github_Clones\NOSP_DEPLOYED\CLAUDE.md` first and obey it (you never commit or push there).
- Copy the layout of an existing page folder (`nosp-205-growth-rule`, `nosp-183-curved-occlusion`): `index.html`,
  `css/`, `js/`, shared files from `common/` used the same way. No new external libraries.
- A page is simple and interactive: one plain sentence on top, the viewer drives the scene (slider, drag), details
  folded away below. Works at phone width. Numbers from the record only.
- Never change the landing page counts or the installer line.

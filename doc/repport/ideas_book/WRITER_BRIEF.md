# Brief for the ideas-book writers (todo `tex-ideas-book`, owner 2026-11-21)

Repository: `C:\Users\Gica\Github_Clones\NOSP-`. You write LaTeX files for the NOSP ideas book in
`doc/repport/ideas_book/`. Read `preamble.tex` and `template_idea.tex` there first: every idea file
follows the template's nine parts in order, uses the `\ideaheader` macro and the `nosp/...` TikZ styles.

## Hard rules

1. **Write only your own output files** (named in your task). Never edit anything else: not `playground/`,
   not `winning_ideas/`, not the engine, not `.ignore/`, not another writer's file, not `preamble.tex`.
2. **Every number comes from a repository file you read**, and that file is listed under Sources with
   what it gave. If a number is not recorded, write `\notrecorded`. Never estimate, round up, or invent.
   When two files disagree, use `.ignore/owner_decisions.md` (the record of decisions) and say so.
3. **Plain language**: short sentences, simple percentages ("30 % faster"), no ratios, no jargon
   without a one-line explanation.
4. **Read only inside the repository.** Never search the whole drive. Do not run builds, programs,
   tests, training or timed runs. The only program you may run is LaTeX on your own files (below).
5. Stop any background shell you start. Do not commit or push (the main session does).
6. Escape LaTeX special characters in text (`_ % & # $`); idea ids in text go inside `\texttt{}`
   with `\_` for underscores (or `\detokenize{}`).

## Where the facts are (read in this order)

- `doc/ideas/catalog.json`: each idea's family, one line, abstract, plans, `graduated` (winners),
  `fail_class` (why a failed idea failed), `gate_note`.
- `.ignore/owner_decisions.md`: the numbered decisions; search for the idea's number (e.g. `idea 175`,
  `175_`). Results, gates, verdicts, limits, owner choices.
- Winners: `winning_ideas/<id>/README.md`, `GRADUATION.md`, `configs/`.
- Every idea: `playground/<id>/` (README.md, PLAN or summary files, `configs/*.json` with the gate and
  arms), and its run outputs in `playground/_output/<id>/` (`quick/`, `full/`: summary and verdict files).
- Plans: `.ignore/implementation/plan_*.md` named in the catalog entry.
- Existing pictures for the Visual part: `doc/repport/diagrams/<id>.png` and
  `doc/repport/diagrams/mechanism_<id>.png` (89 exist); `.dsh/artifacts/` pages; run pictures under
  `.ignore/benchmark_results/`. Include them with a path from the repository root, e.g.
  `\includegraphics[width=.8\linewidth]{doc/repport/diagrams/01_axis_split_model1.png}`.
  Only include a file you have checked exists. If none exists, draw a TikZ sketch whose caption starts
  with "Schematic:".
- Older report tables: `doc/repport/figures/idea_reports/` (winning and failed): useful, but check
  their numbers against the decisions file.
- Rules and process: `playground/PLAYGROUND_RULES.md`, `doc/ideas/LINEAGE.md`, `doc/ideas/lineage.json`,
  `tools/runq/` (the run queue).
- Hardware and libraries: `external/dependency.md`, the root `CMakeLists.txt`, `tools/runq/`
  (thermal guard, pinned cores), `.ignore/owner_decisions.md`.

## Verdict words

`\verdictWin` (graduated, in `winning_ideas/`), `\verdictFail` (ran, failed its gate),
`\verdictRest` (at rest: stopped or parked before a verdict, by a pre-check or the owner),
`\verdictInvalid` (a run thrown out, e.g. idea 167), `\verdictNotRun` (built or planned, never run).
Take the verdict from the decisions file; when unsure, say so in Limits.

## Checking your files compile

Make `doc/repport/ideas_book/_check_<GROUP>.tex`:

```latex
\documentclass[11pt]{article}
\input{preamble.tex}
\begin{document}
\input{winners/09_recursive_node_wise_predictor.tex}  % one \input per file you wrote
\end{document}
```

and from `doc/repport/ideas_book/` run
`latexmk -pdf -interaction=nonstopmode -halt-on-error -outdir=_build_<GROUP> _check_<GROUP>.tex`.
Fix every error. Missing-picture errors mean a wrong path. Leave the `_check_` file and the build
folder in place; the main session removes them.

## Your report (under 250 words)

Files written; which ideas have a picture from the repository and which have a schematic; any idea
where the facts were thin or the sources disagreed (name the files); the compile result (last lines).

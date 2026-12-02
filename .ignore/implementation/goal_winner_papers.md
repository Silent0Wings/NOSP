# Goal: one paper per winning idea or winner family, without asking

Owner, 2026-12-02: "Next winner paper in a loop create a goal prompt so that you dont ask every time".
This file is the standing instruction of that loop. Each turn of the loop writes ONE paper from the queue below,
from start to push, then moves to the next. Do not ask the owner which winner, which format or whether to go on.

## The queue (in this order; tick a line when its paper is pushed)

- [x] 183 (+190, 222 in the discussion): occlusion field on statues -> `doc/papers/183_occlusion_field/`
- [x] 223: shadow rays with the learned surface -> `doc/papers/223_shadow_rays/`
- [x] 220: opacity stop on real splat scenes -> done (decision 440)
- [x] 205: growth rule, five percent -> done (decision 441)
- [x] 75 + 81 + 191: per-view root split of the ray-tracing tree, counted, timed, re-timed in Turbo -> done (decision 442)
- [x] 222: sine field with a small file (its own short paper; variant of 183) -> done (decision 443)
- [x] 164: tiled lights, wide pose table -> done (decision 444)
- [x] 145 + 147: stored table against live occlusion; normal bins on one mesh -> done (decision 445)
- [x] 146 + 162: shadow-caster table, and the tuned baseline -> done (decision 446)
- [x] 168 + 169 + 174: scene stored tables, sun shadow tables, GPU bins pass -> done (decision 447)
- [x] 157: grid classifier with offset bins -> done (decision 448)
- [x] 56 + 62: split classifier against SAH, and its re-jittered confirmation -> done (decision 449)
- [x] 47 + 61: hybrid global and local split, and its confirmation -> done (decision 450)
- [x] 09 + 59: recursive node-wise predictor, and its confirmation -> done (decision 451)
- [x] 14: per-view structure selection (a measurement) -> done (decision 453)

Not in the queue: the onion family (125, 149, 160, 165, 171, 175, 180, 209, 211, 212, 213, 231, 232, 238). The onion
paper in `C:\Users\Gica\Github_Clones\Onion 1-NN cache\paper\` already covers them. Never touch that folder's git.

## One paper, step by step

1. Read the records, only these: `winning_ideas/<id>/GRADUATION.md` and `README.md`, the full-run summary or
   `verdict.json` under `winning_ideas/_output/<id>/full/` (or `playground/_output/` when the winner's output lives
   there), the parent idea's README for the mechanism, and the run pictures. Never edit `winning_ideas/`,
   `playground/` or `_shared`.
2. Folder `doc/papers/<id>_<short_name>/` with `paper.tex`, `<name>.bib`, `build.sh`, `.gitignore` (`_build/`),
   `scripts/make_figures.py`, `figures/`. Copy the layout of `doc/papers/223_shadow_rays/`; use
   `doc/papers/common/paperstyle.py` for the palette and helpers.
3. Figures, drawn by the script, every number copied from a record file named in the script's docstring:
   - the three-panel overview (the problem, the idea, what it gave with "Limits, stated first" in red);
   - the gated result with the 95 % interval;
   - time or cost by part, when the record has it;
   - the other arms that put the result in proportion (faster arms included);
   - the recorded frames as before, after, difference, with the best view per mesh, when the run has pictures.
   View every figure after drawing it. Text must stay inside its boxes. Only good pictures: no dark, tiny or
   covered renders.
4. Paper: single column, 11 pt, 1 inch margins, the preamble of `doc/papers/223_shadow_rays/paper.tex`. Sections:
   abstract, introduction with the overview figure, related work, method, setup, results, discussion and limits,
   conclusion, reproducibility. Simple, direct English. Limits first, as the graduation record states them: if a
   reported arm beats the gated one, the abstract says so. A `% source:` line under every claim, figure and table.
   Every figure cited before it appears. No em dash. Never the word that the tex rule forbids (see memory
   `no-agent-word-in-tex`). Author line as in the two finished papers.
5. Numbers: copy, never round into a better number; when the graduation line and the summary table disagree, use the
   table and write the difference into the decision. Check each number of the abstract, the tables and the
   conclusion against the record once more before building.
6. References: reuse checked entries from the finished papers' bib files. A new entry written from memory gets a
   comment "NOT yet checked" in the bib and is added to the todo `pilot-paper-183-references`.
7. Build with `bash build.sh` (0 errors, 0 undefined, 0 overfull). Render the pages with Ghostscript
   (`mgs.exe`, as before) and read every page. Fix what is wrong, rebuild.
8. Record: a decision in `.ignore/owner_decisions.md` (next number), the STATE line of `.ignore/todo/queue.md`, a
   done line in `.ignore/todo/todo.md`, and tick the queue line in this file. Commit and push NOSP with
   `NOSP_DEPLOYED/.commit_guard/safe_commit.py commit -m "<title>" --all --push` (title only). The papers do not go
   on the site.
9. Send the PDF to the owner with one line, then go on to the next queue line.

## Choices already made (do not ask again)

- Which winner next: the queue order above.
- Format: single column, as the two finished papers.
- Families: a confirmation or a re-time goes into its parent's paper, as listed.
- A winner whose own record says another arm is faster still gets its paper; the paper says it first.
- A missing record or picture: write "not recorded", never a guess; leave the figure out.

## When to stop and tell the owner instead of going on

- A record contradicts itself in a way that changes the verdict.
- A build or a tool fails and two different fixes did not help.
- The queue is empty: then look up the references written from memory (todo `pilot-paper-183-references`) and
  report the whole set.

Nothing here allows: a timed run, training, a change to a winner folder, a site update, a push of the onion folder,
or making a repository public.

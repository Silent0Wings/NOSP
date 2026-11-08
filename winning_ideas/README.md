# Winning ideas

This folder keeps the playground ideas whose win held up. Each one had a full-run PASS, and the win survived a harder test: more views, fresh seeds, or a baseline outside the model's own choices. The passing-ideas review of 2026-11-07 decided which ideas those are; see `.ignore/review/passing_ideas_2026-11-07.md`. A confirmation idea that passed graduated with the idea it confirms.

The layout follows `playground/`:

```
winning_ideas/
  <idea>/                  copy of playground/<idea>/ (code, configs, tests, README)
  <idea>/GRADUATION.md     source commit, verdict, integrity at graduation, evidence
  <idea>/MANIFEST.sha256   sha256 of every copied file, relative to this folder
  _output/<idea>/full/     copy of the full run: verdict.json, state.json, every stage's CSV, log, model and report
```

## Rules

- **This folder is a frozen record.** Never edit it, never build its `cpp/` folders (their targets already exist under `playground/`), and never run it. Its scripts find `_shared` and `_output` relative to `playground/`, so they cannot run from here.
- **Re-run from `playground/<idea>/run_all.bat`.** The source folder is unchanged, apart from a `GRADUATED.md` that points here. A later re-run there does not change this copy.
- **Changes are caught.** `tests/lint/test_winning_ideas.py` (CTest `winning_ideas_lint`) fails when a file here no longer matches its `MANIFEST.sha256`. To check by hand: `cd winning_ideas && sha256sum -c <idea>/MANIFEST.sha256`.
- **Data is kept whole.** `.gitignore` here re-includes the `*.csv` and `*.log` files that the global gitignore drops, and `.gitattributes` stops git from changing line endings. `playground/PLAYGROUND_RULES.md` rule 11 explains how an idea graduates.

## The winners

| Idea | Confirmed by | Baseline | Result | What it means |
|---|---|---|---|---|
| [09](09_recursive_node_wise_predictor/GRADUATION.md) recursive node-wise predictor | [59](59_recursive_node_wise_confirm/GRADUATION.md), at 1024 views (256 held out) | depth-2 heuristic split | model / heuristic 0.939, 0.932, 0.939 | about 6-7 % cheaper than the heuristic on every seed |
| [14](14_per_view_structure_selection/GRADUATION.md) per-view structure selection | no confirmation needed: its gate is structural | best single structure | PASS 9/11; oracle gain 5.693 %; view-dependence index 0.3955 | choosing the structure per view is worth up to 5.7 %, measured in-sample by an oracle |
| [47](47_hybrid_global_local_split/GRADUATION.md) hybrid global/local split | [61](61_hybrid_root_confirm/GRADUATION.md), at 1024 views (256 held out) | depth-2 heuristic, and fully node-wise H0 | H1 / heuristic 0.981, 0.982, 0.982; H1 / H0 0.990, 0.992, 0.991 | about 1.8 % cheaper than the heuristic; H1 / SAH is 1.010-1.011 (reported, not gated) |
| [56](56_classifier_vs_sah/GRADUATION.md) classifier vs SAH | [62](62_classifier_rejittered_rays/GRADUATION.md), on re-jittered rays | SAH | classifier / SAH 0.9947, 0.9964, 0.9978; CI upper bound below 1 on every seed | 0.2-0.5 % cheaper than SAH, the strongest baseline here |

**Read these with care:**
- The costs are counted traversal costs from the cost model, not measured time. Timing a win is a separate test (ideas 55 and 58).
- A PASS only means that idea's own gate held. Each `GRADUATION.md` quotes the gate.
- The baselines differ. Only 56 and 62 beat SAH. Ideas 09 and 47 beat a hand-written heuristic, which is the easier bar.

Ideas that did not graduate, and why, are in the review: 23 and 24 failed on fresh seeds (63, 64); 43 only tied SAH (60).

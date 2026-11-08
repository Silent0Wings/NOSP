# Graduation record: 59_recursive_node_wise_confirm

- **Graduated:** 2026-11-08, from commit `94ff17ef0e3882383c6c583c989732fcdea01dff`
- **Verdict:** PASS 3/3, full run finished 2026-11-07T22:46:41+00:00
- **verdict.json sha256:** `c721700aa94b0e289ebb79241c96001e289b3583441c1578eaf316b50fba0ca8`
- **Integrity at graduation:** OK
- **Confirms:** `09_recursive_node_wise_predictor` (`winning_ideas/09_recursive_node_wise_predictor/`)
- **Evidence:** Confirms idea 09 with its threshold and quantifier at 1024 views, 256 held out: depth-2 model / depth-2 heuristic 0.93939, 0.93248, 0.93856, every seed below 1.0 (gate declared in owner_decisions.md round 7 before any run).
- **Runs with:** `playground/09_recursive_node_wise_predictor/` (tools or outputs this idea reads; they stay in playground/)

**Gate:** for every seed: pooled depth-2 model cost / pooled depth-2 heuristic cost (longest axis, t = 0.5) on the held-out views < 1.0

**Detail:** every seed must satisfy ratio_vs_heuristic < 1: 3/3 pass; model / heuristic depth-2 cost per seed: seed 1337 0.9394, seed 42 0.9386, seed 7 0.9325 (reported, not gated: depth-2 / depth-1 0.5829)

## This is a frozen record

`winning_ideas/59_recursive_node_wise_confirm/` and `winning_ideas/_output/59_recursive_node_wise_confirm/full/` are byte copies of `playground/59_recursive_node_wise_confirm/` and `playground/_output/59_recursive_node_wise_confirm/full/` at graduation. Paths inside `state.json` and `verdict.json` still point at `playground/`, where the run happened. Nothing here is built or run: re-run the idea from `playground/59_recursive_node_wise_confirm/run_all.bat`. `MANIFEST.sha256` lists the sha256 of every copied file, and `tests/lint/test_winning_ideas.py` fails if one changes.

# Graduation record: 09_recursive_node_wise_predictor

- **Graduated:** 2026-11-08, from commit `94ff17ef0e3882383c6c583c989732fcdea01dff`
- **Verdict:** PASS 3/3, full run finished 2026-11-05T13:15:43+00:00
- **verdict.json sha256:** `6cfe0270ba5d5bf16b972955b3b835ece5bf6c3581ef8211aee521c85efbe3c7`
- **Integrity at graduation:** REVIEW: verdict-is-not-trivial: 240 views < 256
- **Confirmed by:** `59_recursive_node_wise_confirm` (`winning_ideas/59_recursive_node_wise_confirm/`)
- **Evidence:** Full run PASS 3/3 at 240 views (60 held out). Confirmed by idea 59 at 1024 views (256 held out): depth-2 model / depth-2 heuristic 0.93939, 0.93248, 0.93856, every seed below 1.0 (review .ignore/review/passing_ideas_2026-11-07.md).
- **Runs with:** none (tools or outputs this idea reads; they stay in playground/)

**Gate:** for every seed: pooled depth-2 model cost / pooled depth-2 heuristic cost (longest axis, t = 0.5) on the held-out views < 1.0

**Detail:** every seed must satisfy ratio_vs_heuristic < 1: 3/3 pass; model / heuristic depth-2 cost per seed: seed 1337 0.9367, seed 42 0.9344, seed 7 0.9322 (reported, not gated: depth-2 / depth-1 0.5771)

## This is a frozen record

`winning_ideas/09_recursive_node_wise_predictor/` and `winning_ideas/_output/09_recursive_node_wise_predictor/full/` are byte copies of `playground/09_recursive_node_wise_predictor/` and `playground/_output/09_recursive_node_wise_predictor/full/` at graduation. Paths inside `state.json` and `verdict.json` still point at `playground/`, where the run happened. Nothing here is built or run: re-run the idea from `playground/09_recursive_node_wise_predictor/run_all.bat`. `MANIFEST.sha256` lists the sha256 of every copied file, and `tests/lint/test_winning_ideas.py` fails if one changes.

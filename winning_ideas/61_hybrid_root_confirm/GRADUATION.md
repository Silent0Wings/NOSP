# Graduation record: 61_hybrid_root_confirm

- **Graduated:** 2026-11-08, from commit `94ff17ef0e3882383c6c583c989732fcdea01dff`
- **Verdict:** PASS 3/3, full run finished 2026-11-07T23:19:19+00:00
- **verdict.json sha256:** `912b6769688a63be5d7da9e45ecd37ef24ae7be79786ed25d73fc649be530af3`
- **Integrity at graduation:** OK
- **Confirms:** `47_hybrid_global_local_split` (`winning_ideas/47_hybrid_global_local_split/`)
- **Evidence:** Confirms idea 47 with its thresholds and quantifier at 1024 views, 256 held out: H1 / H0 0.98987, 0.99177, 0.99081 (gate <= 1.0) and H1 / heuristic 0.98103, 0.98193, 0.98197 (gate < 1.0), every seed. Runs idea 47's tools.
- **Runs with:** `playground/47_hybrid_global_local_split/` (tools or outputs this idea reads; they stay in playground/)

**Gate:** for every seed: pooled H1 (fixed root + node-wise below) cost / pooled H0 (fully node-wise) cost on the held-out views <= 1.0, and pooled H1 cost / pooled depth-2 heuristic cost < 1.0

**Detail:** every seed must satisfy ratio_vs_node_wise <= 1 and ratio_vs_heuristic < 1: 3/3 pass; H1 / SAH (reported, not gated): seed 1337 1.0102, seed 7 1.0111, seed 42 1.0112; gate declared under owner round 7 (owner_decisions.md, round 7 confirmation-idea gates, item 3)

## This is a frozen record

`winning_ideas/61_hybrid_root_confirm/` and `winning_ideas/_output/61_hybrid_root_confirm/full/` are byte copies of `playground/61_hybrid_root_confirm/` and `playground/_output/61_hybrid_root_confirm/full/` at graduation. Paths inside `state.json` and `verdict.json` still point at `playground/`, where the run happened. Nothing here is built or run: re-run the idea from `playground/61_hybrid_root_confirm/run_all.bat`. `MANIFEST.sha256` lists the sha256 of every copied file, and `tests/lint/test_winning_ideas.py` fails if one changes.

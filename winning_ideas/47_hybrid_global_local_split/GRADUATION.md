# Graduation record: 47_hybrid_global_local_split

- **Graduated:** 2026-11-08, from commit `94ff17ef0e3882383c6c583c989732fcdea01dff`
- **Verdict:** PASS 3/3, full run finished 2026-11-07T22:19:18+00:00
- **verdict.json sha256:** `a7e62cd285c534578db41007e6393da84001888ed42968465930cd2b6b69e4f1`
- **Integrity at graduation:** REVIEW: verdict-is-not-trivial: 240 views < 256
- **Confirmed by:** `61_hybrid_root_confirm` (`winning_ideas/61_hybrid_root_confirm/`)
- **Evidence:** Re-run 2026-11-07 PASS 3/3. Confirmed by idea 61 at 1024 views (256 held out): H1 / H0 0.98987, 0.99177, 0.99081 and H1 / depth-2 heuristic 0.98103, 0.98193, 0.98197, every seed. H1 / SAH is 1.010-1.011, reported, not gated.
- **Runs with:** none (tools or outputs this idea reads; they stay in playground/)

**Gate:** for every seed: pooled H1 (fixed root + node-wise below) cost / pooled H0 (fully node-wise) cost on the held-out views <= 1.0, and pooled H1 cost / pooled depth-2 heuristic cost < 1.0

**Detail:** every seed must satisfy ratio_vs_node_wise <= 1 and ratio_vs_heuristic < 1: 3/3 pass; H1 / SAH (reported, not gated): seed 1337 1.0111, seed 7 1.0090, seed 42 1.0084; PROVISIONAL: the gate's thresholds await owner confirmation

## This is a frozen record

`winning_ideas/47_hybrid_global_local_split/` and `winning_ideas/_output/47_hybrid_global_local_split/full/` are byte copies of `playground/47_hybrid_global_local_split/` and `playground/_output/47_hybrid_global_local_split/full/` at graduation. Paths inside `state.json` and `verdict.json` still point at `playground/`, where the run happened. Nothing here is built or run: re-run the idea from `playground/47_hybrid_global_local_split/run_all.bat`. `MANIFEST.sha256` lists the sha256 of every copied file, and `tests/lint/test_winning_ideas.py` fails if one changes.

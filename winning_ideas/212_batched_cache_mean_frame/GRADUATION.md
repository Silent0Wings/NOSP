# Graduation record: 212_batched_cache_mean_frame

- **Graduated:** 2026-11-26, from commit `f767776db392367a520c328971b7ef441c5c2c71`
- **Verdict:** PASS 2/2, full run finished 2026-11-27T04:20:15+00:00
- **verdict.json sha256:** `3cf32cb66a039dab6babca06a6abb813b0b0a984ae80838a7abc2b092d57202f`
- **Integrity at graduation:** OK
- **Not copied:** `02_scenes/`, `05_timing/` of the full run (1410 files); they stay in `playground/_output/212_batched_cache_mean_frame/full/` on the machine that ran it, their sha256 are in `SKIPPED.sha256`
- **Evidence:** Run of 2026-11-26, 27 NEW camera paths per scene (never timed by ideas 209 or 211), Turbo, alone, A/A control within 1.5 % on mean and median at both sizes; gate fixed before the run (owner's choice: mean frame time and the worst path). Mean frame time of the batched shared cache, worst of 3 model seeds, at 160 and 640 copies: 69 % and 67 % below idea 209's arm (ratio 0.31 and 0.33, upper ends 0.49); 61 % and 67 % below live culling (0.40 and 0.33, upper ends 0.42 and 0.35); 46 % and 56 % below winner 168's tables (0.54 and 0.45, upper ends 0.56 and 0.48); slowest path against live culling 0.52 and 0.43. Median frame against 209's arm: 0.94 and 0.995 (a tie at 640). Wrongly hidden pixels equal idea 209's arm. Uniform scale only.
- **Runs with:** `playground/211_shared_cache_non_blocking_batch/`, `playground/209_many_copies_shared_cache_timed/`, `playground/168_culling_recovery_gpu_table/`, `playground/166_culling_recovery_many_meshes/` (tools or outputs this idea reads; they stay in playground/)

**Gate:** GATE - owner's choice 2026-11-26: mean frame time and the worst path. Fixed before the run. For every scene size (single-mesh S160 and S640 of T100k_1): the MEAN frame time of arm shared_batch against each baseline, per camera path, median over paths, with its 95 % bootstrap upper end below 1, worst of the 3 model seeds; baselines shared (idea 209's cache), live (the faster of live_frustum and live_hiz on pooled mean frame time) and tables_168 (winner 168's stored tables). Worst path: for every path and seed, the ratio against live; the largest per seed; the worst seed's largest below 1. The A/A control (draw_all_b against draw_all, on the mean and on the median) within 1.5 %, else INCOMPLETE. The block GATE_MEAN in scripts/run_flow.py holds the criteria.

**Detail:** every scene size must satisfy vs_shared_med < 1 and vs_shared_hi < 1 and vs_live_med < 1 and vs_live_hi < 1 and vs_tables_168_med < 1 and vs_tables_168_hi < 1 and worst_path_vs_live < 1: 2/2 pass; gate: shared_batch's mean frame time against shared, live and tables_168 at every scene size, and the worst path against live

## This is a frozen record

`winning_ideas/212_batched_cache_mean_frame/` and `winning_ideas/_output/212_batched_cache_mean_frame/full/` are byte copies of `playground/212_batched_cache_mean_frame/` and `playground/_output/212_batched_cache_mean_frame/full/` at graduation. Paths inside `state.json` and `verdict.json` still point at `playground/`, where the run happened. Nothing here is built or run: re-run the idea from `playground/212_batched_cache_mean_frame/run_all.bat`. `MANIFEST.sha256` lists the sha256 of every copied file, and `tests/lint/test_winning_ideas.py` fails if one changes.

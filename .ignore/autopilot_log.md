# Autopilot log

Record of what is running, done and next, so work can resume after a session restart.

## Running
- Nothing. The goal's done condition was met on 2026-11-04.

## Results so far (2026-11-04)
- Idea 53 FAIL at pre-check, provisional (reads idea 26's Gate 1; later stages deliberately unbuilt). Idea 55 FAIL, provisional: worst policy / best single 0.9975-1.0000 (needs 0.985), timing VALID.
- Ideas 37-55 are all done: 17 FAIL, 2 PASS (43, 47), and neither PASS beats SAH. All 55 ideas: 47 FAIL, 6 PASS (09, 14, 23, 24, 43, 47), 1 INCOMPLETE (35), idea 13 not implemented.
- Idea 16 FAIL (1.016 x AA-SAH). Idea 36 FAIL, provisional (hit rate 0). Idea 35 INCOMPLETE: no model, because idea 34 stopped at Gate 0; blocked unless the owner reopens idea 34.
- Idea 37 FAIL, provisional: pooled ray cost 2.60 % worse than static SAH (needs 5 % better).
- Idea 38 FAIL at pre-check, provisional: family choice gains 0.011 % (needs 2 %).
- Idea 39 FAIL at pre-check, provisional: oracle stop gain 0.566 % (needs 2 %). Idea 13 was on hold until this had a result; it still has no full verdict.
- Idea 46 FAIL, provisional: regret loss worse than CE (1.005-1.009), but the CE selector reaches 0.958 against oracle 0.9565 on interleaved views.
- Idea 40 FAIL, provisional: fallback policy 1.2 % worse than the selector alone.
- Idea 44 FAIL, provisional: rerank net / top-1 1.0005-1.0020.
- Engine fix for the final batch: `nosp_structsel --rays` under 16 (see secondary_benefits_findings.md).
- Idea 45 FAIL at pre-check, provisional: raw selector switches on 0.516 % of frames (needs 5 %), so it is already stable.
- Idea 41 FAIL at pre-check, provisional: M3 upper bound 0.995-0.9996 (needs 0.99).
- Idea 42 FAIL, provisional: B1 0.985-0.991 (needs 0.98).
- Docs stage: fix corrupted run commands near line 107 of idea 41 README; regenerate idea cards.
- Idea 43 PASS, provisional, but NOT a gain over SAH: 0.9993-0.9996 x SAH, equal to SAH on 51-54 of 60 views; it beats a model that is 1.03 x SAH.
- Idea 47 PASS, provisional, but still 1.011-1.014 x SAH.
- Idea 48 FAIL, provisional: curriculum 1.0008-1.0032 of control.
- Final batch of engine and flow fixes: `nosp_structsel --rays`; idea 17 report prints "confirming cross-mesh generalization" on its FAIL (`17_*/scripts/run_flow.py:274`).
- Idea 50 FAIL, provisional: 3/15 units; idea 09 does not transfer to an unseen mesh (up to 5.65 x heuristic).
- Idea 54 FAIL, provisional: 0.991-0.997 of members (needs 0.99), 1.014-1.020 x SAH.
- Idea 51 FAIL, provisional: 2/6; speedup 5,400-6,300 x VALID, eta fails on unseen directions. First real gain over SAH: classifier 0.989-0.990 x SAH on interleaved views.
- Idea 49 FAIL, provisional: conditioned 1.236 x control (0.44 on elongated, 1.32 on bunny).
- Idea 52 FAIL at pre-check, provisional: oracle net gain -11.28 % (needs 1 %).

## Next
- Owner: decisions in the final table (private Artifact, NOSP Run Ledger). Check CI after pushing.

## Watch
One Monitor at a time, on scratchpad `watch_runs3.sh <task output>`. It exits by itself after 29 min; re-arm it. Before re-arming on a new chain, kill any leftover script: a stopped monitor's script keeps running.

## Done
- Full build OK. Correctness suite 345/347 at 2026-11-03 23:51: `playground_integrity_selftest` (stale verdicts) and `todo_critical_path_drift_lint`; both fixed and Passed on 2026-11-04 09:45.
- Stale reruns, all matching earlier results: 14 PASS, 26 FAIL, 27 FAIL, 34 FAIL, 07 FAIL (0.685 / 0.892 / 0.146 %, 0/6 shells).
- `python playground/_shared/integrity.py` on 2026-11-04 09:44: exit 0, 33 OK, 22 REVIEW, 0 BROKEN.

## Measurements (2026-11-04)
- View-depth A/B: VALID, rerun pinned to CPU 2; 1000 instances +0.0202 ms (within threshold), 10000 instances +0.0950 ms (real loss).
- Path-specialized partition, bunny: held-out vs SAH front_arc 0.9625, great_circle 0.9749, helix 0.9910, VALID but mostly on-path; culling scene paths blocked (generators do not exist).
- Swap scheduler: tool says PASS only at lambda x0 on all four paths; none at x1. 0 stall frames in lookup replay.

## Code batch A done (2026-11-04)
- `run_measured` no longer reads VALID on a launch failure. `nosp_structsel --rays` clamps to [16,128]. Idea 17's conclusion follows its verdict. `requirements.lock` is a real pin. RenderDoc evidence was false: documents now say unverified, entry reopened, needs RenderDoc installed.
- Stale at the final build: idea 17 now (flow changed); 14, 40, 44, 45, 46, 55 (`nosp_structsel`); 11, 12, 25 (test exes including the harness header); plus whatever batch B adds.
- C++ changes compiled on gcc only so far; the final build is their first MSVC compile.
- IMPORTANT order at the end: `nosp_datagen` embeds git HEAD at configure time, so a commit before the final build stales more ideas. Tell the owner: do not commit between now and the final build, or expect those reruns.
- To fix later: comment damage in `playground/39_*/run_all.bat` and `playground/52_*/run_all.bat`; stale `[8,128]` comments in ideas 14 and 44 (only edit if those are being re-run anyway).

## Code batch B done (2026-11-04)
- Ticked: `greedy-vs-joint-check` (gap mean 0.76 %), PCA row (1.07216), `cache-interpolation-and-hysteresis` (provisional), `view-aligned-occlusion-measurement`, `raylib-instanced-renderer`, `oracle-predictor-and-benchmark`. Open: `obvh-mode-hardening` (one allocation per rebuild), `model2-learned-lut`. `nosp_core` untouched, no verdict stale from this batch.
- Owner: adopt blended lookup in the engine? accept one allocation per rebuild? move idea 15 to a real path?

## Code batch C done (2026-11-04)
- 8 of 10 items done, 2 partly. Audit premises false for several: the code was already fixed. `view_depth_root_plane_report.md` regenerated: its one positive cell (+8.646 %) is gone. Recursive tuning: 120 epochs gives model / heuristic 0.93443 against the default 0.96240 (idea 09's flow not changed; owner decides). Human visual review of gizmo work still open.
- Owner: apply 120 epochs to idea 09? plans for three ticked entries? thin more scripts?

## Final build (2026-11-04 20:30)
- Build exit 0, no errors, first MSVC link of the new code. Correctness suite 384/384 passed. `nosp_datagen` was NOT relinked, so the feared mass rerun is not needed: 10 BROKEN only (11, 12, 14, 17, 25, 40, 44, 45, 46, 55).

## Decisions recorded
- Ideas 16, 35, 36 run before the code entries, so the machine is not idle while code is written. They need no code changes first.
- Ideas 28, 29, 30, 32, 33 and the occlusion G1 audit: verdicts provisional, thresholds not confirmed by the owner.

## Commit points
- Before committing `.ignore/`: `benchmark_results/path_segment_swap_scheduler_runs/` is 270 MB and not gitignored; its `.nospsws` files can be regenerated.
- 2026-11-04 17:15: good point. All ideas 37-55 ran, integrity exit 0 with 15 OK, 40 REVIEW, 0 BROKEN. New folders to include: `playground/37_*` to `playground/55_*` (`scripts/`, `cpp/`, `configs/`, `tests/`), root `CMakeLists.txt`, `.ignore/`. Idea 48 and later import idea 47's `scripts/`, so commit those together.
- 2026-11-04 09:45: good point. Idea 07 finished, integrity clean, selftest green. Ideas 16, 35, 36 are now writing to `playground/_output`, so commit that folder only between runs.
- CI result of the last push is still unknown: the owner has to paste it.

# Session resume: 2026-10-15 (paused on the owner's request)

Read this first when the conversation restarts. Detailed per-item evidence lives in the todo entries and in `session_2026-10-14_progress.md`; this file is the index.

## Ground rules still in force
- **No mutating git** (no add/commit/checkout/stash/reset...). Read-only git is fine. Everything below is **uncommitted** on top of `729d36d`.
- Build: `cmake --build build`. Test: `ctest --test-dir build -C Release -LE perf -j8 --output-on-failure` (always use `--output-on-failure`). **Last full run: 151/151.**
- **Timing only on AC power**: check `(Get-CimInstance Win32_Battery).BatteryStatus` (2 = AC). It was **1 (battery)** at pause, so all timing work is blocked.
- Ask before runs longer than about 1 min. Use `build-variants/<name>/` for extra trees and delete them afterwards. Play `scripts\play_sound.bat 1` at batch end.
- The Bash tool halves backslashes in heredocs and inline Python. Write C++ string escapes (`\n`) with the Edit/Write tools or script files only.
- Owner approved (2026-10-15) these four long work streams: **Camera Stage 2 + prov v3**, **split families**, **fake-data idea rebuilds**, **viewer tools**. Announce run lengths for anything over about a minute.

## In progress at pause: `orbit-generator-reconciliation` Stage 2 (`todo_camera_rig.md`)
Done [x]
- [x] `include/nosp/camera/CameraQuaternion.hpp` (header-only): `QuatFromBasis`, `BasisQuatFromLookAt`, `DirectionYawPitchQuat`, `MakePoseRecordWith(cam, id, PoseQuatConvention)`.
- [x] All 4 legacy `MakePoseRecord` copies plus `TrajectorySample::FromCamera/FromOrbitPose` now call it. Bytes unchanged: goldens from the pre-refactor code (probe at scratchpad `golden_probe.cpp`) and every dataset CRC pin; 151/151.
- [x] `tests/camera/test_camera_quaternion.cpp` (CTest `camera_quaternion`) covers goldens, the measured relation and roll aliasing.
- [x] **Finding:** the relation is `q_b = [Ry(-90) Rx(180)] q_l [Rx(180)]^-1`. It is none of the plan's three forms. Roll-free poses: same information.

Remaining [ ] (next steps, in order)
- [ ] `one-quaternion-lint` (new entry): lint CTest with a seeded case.
- [ ] R5 pointer comment beside `CameraPoseRecord` in `include/nosp/Core.hpp`.
- [ ] **Owner question first:** `basis-default-for-new-datasets`.
- [ ] Then `provenance-v3-key-set` (new entry): v3 writer/reader/Python mirror with `pose_quat_convention` + `orbit_path_kind` (+ sweep keys); `dataset_preprocessor` refuses mixed conventions. This unblocks `nosp_datagen --path`.
- [ ] `ComputeSamplingStats` unique-direction overload + datagen telemetry + exit-3 rule (shared with `spacing-telemetry-per-run`).

## Done this session (all [x], details in the entries)
`example-top-edge-garbled-label` (E12 overlay overflow); `runtime-latency-zero-alloc-bridge` sub-tasks: claim verification, stamp-wrap test, alloc ratchet (`zero_alloc_runtime_bridge`), ONNX binding cache (5 -> 0 allocations), fixed prediction arrays (+ stale-logits fix), back-buffer refit (2 -> 0), set-exact parity, unordered queries, refit cooldown + telemetry, per-thread `QueryScratch` (grid/BVH/octree, T9), degenerate half of `robust-frustum-coherency` (NaN/inf boxes, `PlacementBoxes.hpp`, T10); `e06-ray-fan-single-column`; `dispatch-debris-cleanup` (E06 `build-d` bug fixed; trees deleted on owner's answer); `benchmark-option-default-mismatch` (stale `-EnableBenchmarks` + lint); `neural-index-center-proxy-classification` (box classifier; owner chose the centre-side straddle policy after A failed the gate); `orbit-generator-reconciliation` Stage 3 (`OrbitTrajectory` great circle / helix + tests, demo key T, validity flag); `bunny-latency-rows` code (not measured).

## Open, blocked, by reason
- **AC power (timing):** `unordered-query-latency-measurement`, `bunny-latency-rows` measurement + N_break-even, the speed half of `robust-frustum-coherency`, `sub-frame-refit-criterion`, and diagnosing `neural-index-shot-parity-timeout-under-load` (sporadic stalls in 3 windowed demos, also solo).
- **Needs async infrastructure:** `double-buffer-tearing-test`.
- **Waiting for an occurrence with output:** `candidate-sweep-model-unexplained-fail`.
- **Provenance v3 design:** `nosp_datagen --path` (`stage3-trajectory-mode`), `orbit-target-fov-roll-sweeps`.
- **Owner decisions:** jitter label policy / `k-seed-label-averaging-adoption`, selftest saturation timeout, ONNX node-namespace metadata (`onnx-export-hash-depends-on-invocation` `decide`), neural-index ordering, `decide-idea17-mean-eta-gate`, **`basis-default-for-new-datasets` (new)**.

## Approved but not started
- Split families: `camera-frame-split-family`, `free-oriented-split-family`, `pca-split-family` (+ `per-view-structure-selection`, `collection-campaign-runner`), in `todo_spatial_splitting.md`.
- Fake-data idea rebuilds: `fake-data-idea-02..06`, `playground-fake-data-purge` (`todo_models_ml.md`); these need long collection/training runs (announce lengths).
- Viewer tools: `collection-flow-viewer`, `split-gallery-viewer`, `example-review-viewer`, `runtime-inference-replay-runner` (`todo_raylib_integration.md`).

## New entries added at pause (in `todo_camera_rig.md`, mirrored in `todo.md`)
`quaternion-relation-plan-text-wrong`, `basis-default-for-new-datasets` (question), `provenance-v3-key-set`, `one-quaternion-lint`, `orbit-demo-hud-elev-in-path-modes`.

## Resumed 2026-10-15 (after the pause)
- [x] `one-quaternion-lint` (CTest `one_quaternion_lint`; flags all 4 copies at `729d36d`; E06 decoder is a named exception).
- [x] R5 pointer comment in `Core.hpp`.
- [x] Owner decision: legacy default, basis when roll != 0.
- [x] Provenance v3 (C++ + Python mirror + preprocessor guards); suite 152/152.
- NOTE: the owner committed this session's earlier work during the pause (`e945754`, `d0d80eb`); `729d36d` is the pre-session reference.
- Next: `nosp_datagen --path` (now unblocked), the `ComputeSamplingStats` unique-direction item, then the approved streams (split families, fake-data rebuilds, viewer tools).
- [x] `nosp_datagen --path` (collector + flag + provenance + regression test); 152/152.
- Next: the `ComputeSamplingStats` unique-direction item (check whether `spacing-telemetry-per-run` already covers it), then the approved streams.
- [x] v3 gained `orbit_min_nn_deg_raw/_relaxed` (missed in the first v3 cut, added before any commit); `spacing-telemetry-per-run` closed; scatter telemetry is skipped for paths.
- Stage 2 remaining: none of the code items. Stage 1 (docs reconciliation R1-R4) and `closing-e2e` remain for this entry.
- [x] Split families 2-4 (camera_frame / free_oriented / pca) implemented + `split_families_ext` test; 153/153. Findings: icosphere L1 = 21 (axes already vertices), camera-frame cost equivariance fails by design (counts equivariant), `families-register-and-cli` and `pca-frame-dedupe` opened.
- [x] `orbit-generator-reconciliation` Stages 1-3 done (Stage 1 docs: R1-R4 verified, §7 written, history kept).
- Next: `families-register-and-cli` (collector `--families` + `.nospfam` writer), then fake-data rebuilds, viewer tools.
- [x] `families-register-and-cli`: `--families`, `.nospfam` writer, provenance `split_families`; 153/153.
- Families still open: the `E` row (comparison report, entry `family-comparison-report`), `pca-frame-dedupe`, the `camera-frame-equivariance-test-ill-posed` decision, and the `free-oriented` 'oriented-label-generation' closure.
- [x] `pca-frame-dedupe` / `hoist-pca-frame`: one shared `SymmetricEigen3`; 153/153.
- [x] `nosp_family_compare` + `family_compare` test + `family_comparison_bunny.md` (axis best at both budgets on 64 views); `--families view_depth` stores its 19 costs in the sidecar. 154/154. Open in that entry: angle histograms, per-level wins, sliver guard, orchestrator stage.
- Next: the fake-data idea rebuilds (approved; long runs, announce), then the viewer tools.
- [x] `nosp_pred_eval` ROOT mode + `prediction_evaluator` test (parity self-check, regenerated poses); suite 154/155. The 1 failure was the shot-parity stall, which passed alone; its message was lost to my grep. PROCEDURE: always tee full ctest output to a scratch file before filtering.
- Next for fake-data rebuilds: Python stages `S.onnx_predictions` / `S.measured_eval` calling `nosp_pred_eval`, then per-idea flows (long runs, announce).
- [x] `nosp_pred_eval` rebuilt to the PLAN's contract (CSV v1, --labels/--out PREFIX, JSON keys, exit codes 0/1/2/3/4/6), plus `PlaneFromParams` on all families (P7) and the shared `ScoreDefaultSah`; 155/155 (full log kept in the scratchpad).
- Next: fake-data idea rebuilds can now score real predictions. Each needs a trained model + ONNX + its flow rewritten (long runs; announce lengths).

## Paused 2026-10-15: idea 05 rebuild in progress
- [x] `fc.ensure_dataset` / `S.datagen` take `families` (the cache tag includes them; the cache requires the `.nospfam`).
- [x] `playground/05_pca_split_family/scripts/model.py` (new: labels from `.nospfam` family 4, MLP, ONNX + provenance) and `run_flow.py` rewritten (8 stages: dataset, audit, reaudit, train, predict, eval, baselines, summary). README rewritten.
- [x] The gate text gained "all" ("on all 3 seeds x 2 splits") for GateSpec C4. Owner to confirm.
- [x] CMake: `nosp_pred_eval` and `nosp_family_compare` moved out of the tests block, now built into `build/bin` (they were in `build/tests`, so the flows reported them missing). `_nosp_pred_eval_sources` is defined before `if(NOSP_BUILD_TESTS)`.
- [x] Quick run: G1 FAIL, mean PCA headroom -0.142 %, pooled -2.19 %, axis oracle +3.72 %, 240 views. Stages after G1 were smoke-tested with `--only`: all ran.
- [x] V3: the oracle params reproduce the sidecar bestCost exactly on 240/240 views. `prediction_evaluator` test now has a family-4 P1 case (78 checks, pass).
- [x] BUILT + PASS (153 checks): `TestPcaMeshFixedAndStability` was added to `tests/spatial/test_split_families_ext.cpp` (V4 plane identity across poses + bunny stability vs the Python 0.1751). Build, then run `split_families_ext`.
- [x] The full ctest at pause: 161/161 (before the new test). A re-run follows (log: scratchpad `ctest_full_idea05.txt`). Re-run after the build above.
- [x] Synced the todo entries `fake-data-idea-05` (todo.md:250, todo_models_ml.md:370: `frame-stability-flag` bunny = 0.1751; `mesh-fixed-frame-consequence` V4) and the plan_fake_data_idea_05 execution log.
- [x] Recorded as `eta-negative-denominator-finding` (todo_models_ml): when oracleCostRatio >= 1, η's denominator is <= 0 and η rises as predictions get worse. The idea 05 summary warns about this; other flows do not yet.
- [ ] The full idea 05 run (1000 views x 6 shells) needs owner approval.
- [x] Ideas 03 / 04 / 05 now share `playground/_shared/family_root.py`; idea 05's `model.py` was folded into it and deleted. All three quick runs are OK end to end (05 stops at G1).
- [x] `nosp_pred_eval` views CSV gains `order_mismatch_frac` (`OrderingMismatchFraction`, header-inline). `OrderingAxis` moved from SplitConstrainedBuilder.cpp to the header.
- [x] `split_families_ext`: camera-frame planes are pose-dependent (9/9); free_oriented axis members vs the axis family were measured as not identical (centroid vs AABB range).
- [ ] Owner decisions: gate text "all" (03/04/05); `g1-mean-vs-pooled`; `eta-negative-denominator-finding`; full runs of 03/04/05.
- Next: ideas 02 and 06 (02 needs `view-depth-camera-to-object-slide`; 06 needs tree mode).
- [x] `view-depth-camera-to-object-slide` dense mode (C++, CLI, provenance token, `nosp_pred_eval`) + test `view_depth_slide` + bunny report.
- [x] Idea 02 flow rebuilt (`scripts/model.py`, run_flow); quick run G1 FAIL (-0.919 %); post-G1 stages smoke-tested.
- [x] Shared: `S.datagen(datagen_args=...)`, `measured_eval` rows carry `views_csv`, `family_root.Labels.p0`.
- Next: idea 06 (needs `nosp_pred_eval --mode tree` = oriented `BuildWithSplitTree`, owner `multi-level-mixed-family-labels`); viewer tools.
- [x] Idea 06 chain: explicit-plane tree nodes, labeler family loop (owner decisions), NOSPHIE v2 (+Python), `nosp_hier_datagen --families`, `nosp_pred_eval` tree mode, idea 06 flow; quick run OK. 162/162.
- [ ] Owner decisions pending: gate-text "all" (02-06), `g1-mean-vs-pooled`, `eta-negative-denominator-finding`, full runs of 02-06 (run-length estimates in the READMEs).
- Next: viewer tools (approved stream), crosscheck_08, the idea-02 kNN baseline.
- [x] Viewer stream: `nosp_dataset_verify` (+ shared `EvaluatePoseForDataset`), `scripts\viewer.bat` + `tools/viewer/` (CTests viewer_unit / viewer_server_contract), E07 family gallery (5 registry tiles, new invariants), `nosp_runtime_replay` (controller cache/stabilizer hooks, 6 paths, exit codes 2/4).
- [ ] Owner decisions added: `runtime-encoder-parity` now blocks the real-model replay (7-wide trained Model 1 vs 28-feature runtime encoder); example-review-viewer visual acceptance; dashboard retirement.
- Last full CTest: 165/166, then the one lint failure (wall-clock lint false positive on simulated-time asserts) fixed via its allowlist; both re-run green.
- [x] Owner decisions 2026-10-15: Pose7 runtime mode (done); gate text accepted; G1 = mean; full runs 05 -> 03 -> 04 -> 02 -> 06 approved, sequential.
- [ ] RUNNING: full-run chain (scratchpad `full_chain.bat`, logs in scratchpad `full_runs/`, `chain.txt` status). DO NOT rebuild C++ while it runs (the flows execute build/bin tools).
- [x] Full-run chain DONE 2026-10-16 01:44. All 5 FAIL: 05 G1 -2.05 %; 03 G1 -0.81 %; 04 G1 +0.969 % (pooled +1.215 %); 02 G1 -2.24 %; 06 G1 PASS +2.19 % but G2 0/6 (model costRatio 1.02-1.06 > best fixed tree, > label root). The axis family averages +1.23 % on the same 6000 views. C++ builds are allowed again.
- [x] 2026-10-16: integrity checker fix (early pre-check FAIL is legitimate, rule 4) + I1 lint now "a full verdict on disk is trusted"; the fix changed _shared code, so the 5 full runs were RE-RUN (owner approved; caches reused, 6 min): every metric reproduced exactly; check_integrity 02-06 OK; lint 18/18.
- [x] NeuralRuntimeDemo migrated (real ONNX via ConfigureModel1, no stub, ShouldRefit every frame); manifest-summary semicolon bug fixed.

## 2026-10-16: ideas 04 and 06 re-run after the nosp_pred_eval rebuild
- Today's refactors (MakeSplitFamilyAsCollected hoist, verifier split, GeneratePoses hoist) rebuilt `nosp_pred_eval.exe`; `playground_integrity_selftest` then (correctly) marked the 04 / 06 full verdicts as produced by an older binary.
- Owner approved a sequential re-run. 04: 40 s, FAIL, G1 mean +0.969 %. 06: 1839 s (not the ~5 min I estimated for the pair; the cached labels were apparently regenerated after the hier tool rebuild, not verified), FAIL 0/6, G1 mean +2.19 %, crosscheck_08 worst gap 0.0002 points. Both identical to the earlier verdicts; `check_integrity` OK for both.
- 2026-10-16 (later): `nosp_hier_datagen` rebuilt (poses from the dataset's provenance with --dataset) -> idea 06 flagged again; owner approved a re-run: 1344 s, FAIL 0/6, G1 mean +2.1899 %, crosscheck worst gap 0.0002, costRatio_interleaved 1.02136 -- identical; check_integrity 06 OK.
- 2026-10-16 (later): `nosp_pred_eval` rebuilt again (`--poses` / poses_file in RegenerateCollectorPoses) -> ideas 04 and 06 flagged; owner approved re-runs: 04 42 s FAIL G1 +0.969 %; 06 1621 s FAIL 0/6 G1 +2.19 % crosscheck gap 0.0002 -- identical; integrity OK for 02-06, 08, 15.

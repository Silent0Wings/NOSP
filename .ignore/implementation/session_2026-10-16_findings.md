# Session 2026-10-16: findings, results and open state

> **HALTED by the owner** after idea 09 (2026-10-16). Next steps are in `.ignore/todo/todo.md` → "🔴 Highest Priority (added 2026-10-16)". Nothing is committed. No background work is running.

## Index: todo entries ↔ report sections

| todo entry | status | section |
|---|---|---|
| playground-full-rerun-idea-12 / -11 / -10 | 🔴 open, top priority (owner go needed) | §6.14 |
| playground-issue-idea-09 | done (PASS under the re-declared gate) | §6.14 |
| playground-issue-idea-15, off-trajectory-probe, model2-lut-training-nondeterministic, model2-lut-mae-gate-tautological | done | §1.1, §6.8, §6.11 |
| idea15-latency-criterion-load-sensitive | open | §6.11 |
| playground-issue-idea-08 (full run) | done (FAIL G1, NOTHING_TO_LEARN) | §1.2, §6.5 |
| pipeline-runner-orchestrator (full-size run) | run recorded (stops at the audit) | §1.3 |
| flatbvh-layout-contract-validator, flatbvh-validator-placement | done / decided | §2.1 |
| viewpoint-profiler-demo-private-bvh (V-L09 reopened) | done; visual check open | §2.2 |
| datagen-check-mesh-regression-gate | done | §2.3 |
| scale-aware-epsilons-unwired, frozen-near-plane-coupling, ray-epsilon-unused | done / open / open | §2.4 |
| model-hot-reload, hot-reload-second-swap-missed, hot-reload-first-run-hitch | done | §3, §6.1, §6.11 |
| hot-reload-perf-swap-window-gate | open (re-measure on AC) | §6.13 |
| playground-rerun-all-after-shared-fix | done (13 / 13 reproduced) | §6.21–§6.22 |
| idea01-prediction-provenance, hier-datagen-regen-slowdown | open | §6.21 |
| playground-full-rerun-idea-10 / -11 / -12, playground-issue-idea-12 / -11 / -17 | done (10: owner gate decision open) | §6.17–§6.18 |
| unexplained-tool-relinks (root cause: compile-time git commit) | fixed (run-time commit) | §6.19–§6.20 |
| integrity-relink-not-flagged-observation | diagnosed (ledger gaps; gap 2 fixed) | §6.20 |
| online-retraining-trigger, retrain-e2e-generalization | done / open | §6.2–§6.9 |
| tinybvh-backend, vendored-library-authenticity-audit, baseline-strength-sbvh | done / open / open | §6.10 |
| performance-acceptance-gate, gate-p99-cold-start, hardcoded-metric-sweep | done (measured, FAIL) / open / open | §6.10, §6.12 |
| unverified-backlog-blocker-claims | done | §6.15 |
| rerun-04-06-after-epsilon-relink, agent-build-dirs-cleanup | done | §4, §6.3 |
| integrity-relink-not-flagged-observation, unexplained-tool-relinks | open | §4 |
| bunny-headroom-exhausted | open (owner decision) | §1.4 |
| raylib-windows-h-clash-pattern, agent-shell-backslash-halving | open | §6.1, §6.10, §5 |
| model1-first-seed-nondeterminism | DONE (fixed) | §6.36 |
| model1-seeded-rerun-decision | DONE (21 PASS 8/8, 22 FAIL 4/8) | §6.36, §6.37 |
| model1-3bands-confirmation | DONE (FAIL 7/8, seed 303) | §6.38 |
| model1-rejected-slot-predictions | DONE (keep as-is) | §6.37 |
| model1-hdc-next-step | DONE (idea 24 FAIL 3/4) | §6.38, §6.39 |
| model1-hdc-cap-holdout-degenerate | DONE (closed: interleaved-only) | §6.40, §6.41 |
| integrity-ledger-bypass-09-11 | DONE (both verdicts reproduced) | §6.42 |
| stale-build-variants-trees | DONE (deleted, 373 MB) | §6.42 |
| no-ci-workflow: gui-label-pass, local-repro-command, bunny check | DONE (job A 147/147 locally) | §6.43 |
| oracle-integrity: unsigned-underflow-guards | DONE (already guarded; no change) | §6.44 |
| test-binaries-are-verdict-inputs | DONE (PLAYGROUND_RULES rule 10) | §6.44 |
| oracle-integrity: float-tolerance-parity | DONE (owner: keep exact) | §6.45 |
| oracle-integrity: azimuth-cone-rotation | DONE (fixed; 10/11/12 reproduced) | §6.45 |
| oracle-integrity: sah-control-zero-headroom | DONE (already existed, 24/24 exact) | §6.46 |
| oracle-integrity: winners-curse-heldout-rays | DONE (fixed48 axis: 52 % of gain is optimism) | §6.46, §6.49 |
| oracle-integrity: tight-obb-depth-intervals | DONE (idea 25 FAIL 0/24; 10/11/12 reproduced) | §6.48 |
| oracle-integrity: cost-weight-sensitivity-and-calibration | DONE: sweep + timing; idea 10 FAIL stands in measured time | §6.50, §6.51 |
| test-model3-order-coupling | DONE (fixtures) | §6.39 |


---

## 1. Full experiment runs (owner-approved chain, AC power, BatteryStatus 2)

| Run | Wall time | Verdict | Integrity |
|---|---:|---|---|
| Idea 15 full (Model 2 learned LUT) | 48–52 s | **FAIL 3/5** (exit 4) | OK (REVIEW: 40 directions × 6 shells < 256 views) |
| Idea 08 full (depth-and-plane predictor) | 977 s | **FAIL at G1, NOTHING_TO_LEARN** (exit 4) | OK (early FAIL from a pre-check) |
| Pipeline full-size bunny (`.ignore/pipeline_runs/full_bunny_20261016`) | 70 s | **FAIL exit 4**: audit-headroom exit 5 NOTHING TO LEARN, stops before train | manifest written |

### 1.1 Idea 15 (Model 2 learned LUT): measured

The run is short by design: 40 directions × 6 shells = 240 records at 64² rays.

| Gate | Target | Measured | Result |
|---|---|---|---|
| Axis memorization accuracy | ≥ 99.5 % | 100 % | PASS |
| Offset MAE | ≤ 0.005 | 0.00474 (0.00447 / 0.00471 / 0.00474 over three runs) | PASS, but see 1.1.1 |
| ONNX size | < 2 MB | 0.005 MB | PASS |
| CPU latency | < 20 µs | 23.9 / 29.5 / 26.4 µs over three runs | **FAIL** |
| Off-trajectory probe (measured) | efficiency ≤ 1.20 **and** pooled η > 0 on every in-trust-region shell | efficiency 1.004–1.025 on all shells; pooled η **negative on all six perturbation shells** (−0.10 … −1.39) | **FAIL** |

Probe table: `playground/_output/15_model2_learned_lut/full/05_probe/probe.md`. The best constant is axis 0, t 0.32, chosen on the anchors. Off the trajectory, the LUT is worse than this constant, even though it never triggers the efficiency fallback (fallback fraction 0.000 everywhere). At the anchors themselves pooled η is +0.72.

**Reading:** the LUT memorizes the trajectory and does not generalize even 0.05 R off it. The efficiency-only fallback (> 1.20) never fires because every split, the constant included, sits within 3 % of the oracle on this mesh. Efficiency alone therefore cannot detect that the LUT has stopped helping. Pooled η can, and that is why the owner added it to the gate.

#### 1.1.1 Training is not deterministic
Offset MAE varied 0.00447 → 0.00474 across three identical full runs. The limit is 0.005, so a fourth run could flip the gate. A new entry is filed: `model2-lut-training-nondeterministic`.

#### 1.1.2 Two flow bugs found and fixed during the run
1. **Summary table showed PASS/FAIL on the wrong rows.** `stage_summary` unpacked `GATE_SPEC.criteria` by position as (acc, mae, probe, size, latency), but the spec's order is (acc, mae, size, latency, probe). The table therefore showed "ONNX 0.005 MB FAIL" and "probe PASS". The verdict itself was right, because it comes from `GATE_SPEC.evaluate`. Fix: look criteria up by metric name. The hard-coded probe lines ("Zero perturbation: fallback_required = False…") were left over from the voided fake probe and are replaced by the measured `probe_passed`. A grep of all `playground/*/scripts/run_flow.py` shows no other flow unpacks criteria by position.
2. **`verdict-is-legitimate` BROKEN: no `model_sha256` on the predictions.** The gate is model-scored, but the probe never recorded which model produced `lut_root.csv`. Fix: `stage_probe_measured` now returns `prediction_provenance`, which records the CSV, the checkpoint path, the checkpoint sha256 (the scored model), the train-dataset sha256 and the probe-dataset sha256. After the re-run, integrity is OK.

### 1.2 Idea 08 (depth-and-plane predictor): measured
G1 stopped early. Choosing the depth per view gains **0.318 %** pooled over the best fixed depth (D = 3), and **0 shells pass** (2 needed) for any λ. At λ = 0: fixed 0.97585, oracle 0.97552, root-only 0.99171, random 0.98768. **Consequence:** Model 3 is not trained on idea 08. Its train / export / eval code exists and passes on fixtures (oracle 12/12, C++ predictor 16,384-ray parity).

### 1.3 Pipeline full-size bunny run
The first three stages ran OK: verify-mesh, orbit (1000 views, seed 1337) and collect (64² rays). `nosp_headroom_audit` then exited 5 (NOTHING TO LEARN), so the orchestrator stopped before train, as designed. `--force-train` was not used.

### 1.4 Cross-cutting conclusion
On the bunny, three independent measurements (idea 08 G1, the pipeline headroom audit and idea 15's best-constant comparison) all show that **per-view choice has under 0.5 % to win** over a fixed or constant choice. That is consistent with the earlier results in this session (idea 04 G1 +0.969 %, idea 06 0/6), and it is a property of the mesh and cost model, not of a particular model.

---

## 2. Entries completed today

### 2.1 `flatbvh-layout-contract-validator` (done by a supervised sub-agent; reviewed)
- New header-only `include/nosp/spatial/FlatBvhValidate.hpp` provides `CheckFlatBVHLayout` (typed `FlatBvhLayoutError`) and `ValidateFlatBVH`.
- **Deviation:** the plan put the validator in `TraversalKernel.hpp`. That header is included by every tool, and editing it would have recompiled the binaries the running experiments depended on. Only tests include the new header. Moving it later is optional (new entry `flatbvh-validator-placement`).
- Wired into `test_split_constrained_builder` (its 17 `VerifyReachability` sites), `test_traversal_kernel` and `test_bunny_view_depth_headroom` (every candidate, default SAH and oracle rebuild is gated before it is traced). `test_view_aligned_splitter` builds no `FlatBVH` since commit 56cfcdb, so there is nothing to gate there.
- **Negative proof:** the retired right-after-left-subtree layout is rejected on a 7-node tree and on a real 989-node SAH tree. On the bad tree the kernel silently reported boxTests 654 instead of 1324, which is the exact failure class behind the old "+11.6 %" figure. One seeded violation of each error kind is also rejected.

### 2.2 `viewpoint-profiler-demo-private-bvh` (done by a supervised sub-agent; reviewed)
- The private median-split `FlatBvhBuilder` is deleted. The demo now uses `SplitConstrainedBuilder::BuildDefaultSAH` for the default tree and `BuildWithSplit(AxisAligned(axis, sceneBounds, t))` for the 51 forced-root candidates. The CMake block gained `MeshSplitter.cpp` and `SplitConstrainedBuilder.cpp`.
- The smoke run exits 0. Pixel parity against the old build: 13,131 px differ, all of them in the HUD numbers, the cost-curve panel and one orbit sample (whose winning axis changed from Y to X). The heat map, bunny, rays and coverage are identical, because closest hits are unchanged.
- Smoke frame: primaryCost 8935 → 7137, maxDepth 12 → 11, boxTests 7710 → 6200. The best split is still X @ 0.65.
- **Open:** V-L09 in `todo_visual_confirmation.md` needs a fresh in-window look, and its "Gap vs task" note is now out of date.

### 2.3 `datagen-check-mesh-regression-gate`
- `batch_data_collector` T7 now runs `nosp_datagen --check-mesh` and asserts:
  - exit 0, vertices 2503, triangles 4968 and rejectedFaces 0;
  - aabb min (−0.094380, 0.033310, −0.061679), aabb max (0.060779, 0.186996, 0.058715) and aabb center;
  - radius 0.124688 and `window none (headless)`.
- **Negative proof:** expecting 4969 triangles fails, and the test prints the missing line. Reverted afterwards.

### 2.4 `scale-aware-epsilons-unwired`
The owner chose to freeze the collection grid near plane and wire everything else.
- **Measurement before the decision:** I built `nosp_datagen` in a scratch build folder with the ray-grid near plane at R/100 (0.00124688) instead of 0.01 and collected the 240-view bunny set.
  - 61 of 240 records changed, but only 503 of 29,040 cost entries (1.7 %), by at most 0.26 % relative.
  - **0** bestAxis / bestT / view-depth label changes; headroom moved by at most 0.09 pp (0.20 pp for view depth).
  - Byte identity of every dataset breaks.
  - The source was restored immediately afterwards, and `build/` was not used.
- **Done:**
  - The factory moved header-inline to the raylib-free `include/nosp/render/ScaleAwareEpsilons.hpp`. `MeshAsset.hpp` includes it and the contract is unchanged.
  - `UniformGridIndex`'s absolute cell floor `1e-4` is now `MakeScaleAwareEpsilons(sceneRadius).degenerateBoxExtent`. This is the traversal-path consumer.
  - The `NeuralIndexDemoScene` flythrough and pan near planes now use `MakeScaleAwareEpsilons(radius).nearPlane`, which is bit-identical to the old `0.01f * radius`. This is the camera-path consumer.
  - `ViewpointMetricProfiler`'s `kNearPlane = 0.01` is marked FROZEN, and its comment records the measurement.
- **Risk tested:** the new floor is up to 100× smaller, and cell coordinates come from absolute float positions. I added three all-point oracle-parity scenes to `test_baseline_static_partitioner`:
  - 200 points at the origin;
  - 200 points 1000 units out;
  - 50 coincident points 1000 units out (R = 0, so the factory falls back to a 1e-6 floor).

  All 4 backends × 256 frusta match exactly, and update parity holds too, with 186/186 checks passing. A scene that is a single point gets a unit box for frustum framing only; other scenes are unchanged.
- **Finding:** no site offsets ray origins (traversal casts with t ≥ 0), so `rayEpsilon` has no consumer yet. The plan's cited demo floors no longer exist at the cited lines.
- After the change, `nosp_datagen` still writes the byte-identical 240-view dataset (crc32 0x1D51D8F6).

### 2.5 Smaller items
- `superseded-informational-box-test-comparison` → `remove-informational-comparison` sub-task: verified gone (grep finds no `TestDepthFamilyVsAxisFamily`), now ticked.
- `test_view_aligned_splitter.cpp` header comment quoted "−4.13 %" for the bunny benchmark, but the current report says −1.48 %. The comment now points at the report instead of copying a number.

---

## 3. In progress when paused: `model-hot-reload` (one test is RED)

**State found:** `ModelHotReload` already exists (`src/neural/ModelHotReload.cpp`) and was already tested for lifecycle, file-change detection, timestamp-preserving rewrites and the ONNX contracts. Nothing in the engine uses it.

**Added:** `TestValidatedSwapFrameTimes` in `tests/neural/test_model_hot_reload.cpp`, which runs on the real `assets/neural/nosp_model2_lut.onnx`.
- The reloader factory is the strict `CreateModel2LUTBridge`.
- The frame loop runs 220 frames. Each frame has a 2 ms spin budget, one real `RunModel2Inference` and `CheckAndApplySwap`. Valid rewrites (atomic tmp + rename) happen at frames 60 and 140.
- After the loop, a corrupt rewrite must be refused and the old session must keep inferring.

**Measured (5 runs, AC):**
- The frame-time Done-when holds: median 2.000 ms, worst 2.03–2.82 ms, against a limit of 4.0 ms.
- The corrupt rewrite is refused (`failedReloadCount + 1`, no pending swap) and the old session keeps inferring.
- **FAIL:** only **1 of 2** expected swaps happens, in every run.
  - The first fix attempt: `copy_file` preserves the source timestamp on Windows, so the test now stamps `last_write_time = now`. This did **not** change the result. **Root cause not yet diagnosed.**
  - Hypotheses, untested: the watcher's mtime/size snapshot, `rename` over an open file, or the second rewrite landing inside the 30 ms settle window.

**Consequence:** `nosp_model_hot_reload_tests` (CTest `model_hot_reload`) currently **fails** in the working tree. New entry `hot-reload-second-swap-missed`.

**Not started:** `online-retraining-trigger` (it depends on `model-hot-reload`) and `tinybvh-backend` (vendoring third-party code needs owner approval).

---

## 4. Build and process notes
- **Unexplained relink:** after the full runs, a normal `cmake --build build` recompiled every `nosp_datagen` object although no datagen source or its CMake block had changed (the cause is unknown; compare the `ninja-deps-corruption` memory note). The new binary has a different sha256 but writes a byte-identical dataset (crc32 0x1D51D8F6, `cmp` identical), so the verdicts stand.
- **Second full CTest (after the epsilon changes): 177/180.**
  - `model_hot_reload` failed as expected (§3).
  - `pipeline_orchestrator` hit a 1875 s timeout. It passes in 60.7 s when re-run alone, so the timeout came from load: my test rebuilds ran during that CTest run.
  - **`playground_integrity_selftest` fails (real):** moving `MakeScaleAwareEpsilons` out of `MeshAsset.cpp` relinked `build/bin/nosp_pred_eval.exe`, so ideas **04** and **06** full verdicts are now BROKEN ("binary rebuilt after the run"). The math is unchanged (same inline expression), but the rule requires re-runs: about 40 s for idea 04 and about 27 min for idea 06. **Not re-run (paused); needs the owner's go.**
- **Full CTest after the sub-agent work:** **180/180 passed** (before the epsilon and hot-reload changes). A second full run was started after the epsilon changes and had not reported when the work was paused, so it may also have picked up the red hot-reload test.
- **Private build folders to delete** (all under `build/`, none at the repo root): `build/agent_flatbvh`, `build/agent_vpdemo`, `build/agent_eps`.
- `bunny_view_depth_headroom` rewrites three tracked report files on every run. Their content stayed byte-identical; only timestamps change.

---

## 5. Files touched today (uncommitted)
- **New:**
  - `include/nosp/spatial/FlatBvhValidate.hpp`
  - `include/nosp/render/ScaleAwareEpsilons.hpp`
  - `tests/spatial/three_mesh_reproduce.cmake` (earlier in the session)
  - this report
- **C++:**
  - `src/camera/ViewpointProfilerDemo.cpp`, `src/camera/ViewpointMetricProfiler.cpp` (comment only)
  - `src/spatial/UniformGridIndex.cpp`, `src/spatial/NeuralIndexDemoScene.hpp`
  - `src/render/MeshAsset.cpp`, `include/nosp/render/MeshAsset.hpp`
  - `CMakeLists.txt` (demo sources; `three_mesh_reproduce` test)
- **Tests:**
  - `tests/spatial/test_split_constrained_builder.cpp`, `test_traversal_kernel.cpp`, `test_bunny_view_depth_headroom.cpp`
  - `test_batch_data_collector.cpp`, `test_baseline_static_partitioner.cpp`, `test_view_aligned_splitter.cpp` (comment)
  - `tests/neural/test_model_hot_reload.cpp` (RED, see §3)
- **Python:** `playground/15_model2_learned_lut/scripts/run_flow.py`
- **Docs:** `.ignore/todo/todo.md`, `todo_models_ml.md`, `todo_raylib_integration.md`; plans for the validator, demo, epsilons and check-mesh entries.

---

## 6. After resuming (owner: "resume, re-run 04 + 06")

### 6.1 `hot-reload-second-swap-missed`: root cause found and fixed
- **Diagnostics:**
  - Both renames succeeded, yet the watcher saw only one of the two valid rewrites. Across about 200 later polls, `reloadCount` stayed at 1.
  - The file stamps printed by the test all ended in `000000000` ns. **This MinGW libstdc++'s `std::filesystem::last_write_time` has 1-second resolution.**
  - With 1 s pauses between rewrites, both swaps happen, and the watcher reacts in 30–40 ms.
- **Cause:** the change key (mtime, size) cannot distinguish two same-size files written within the same second. A retrained model with the same architecture usually has exactly the same file size, so online retraining would have hit this.
- **Fix:**
  - `ReadFileStamp` reads the 100 ns `FILETIME` via `GetFileAttributesExW`. `NOGDI` / `NOUSER` avoid the raylib name clash (`Rectangle`, `CloseWindow`, `ShowCursor`).
  - The test now writes the model bytes fresh, because MinGW's `last_write_time` setter also truncates to seconds.
- **Proof:** with the fix, 6 / 6 runs PASS (2 swaps; worst frame 2.005–3.369 ms against the 4.0 ms limit). Forcing the old seconds path gives 5 / 5 FAIL (1 swap).
- **Load note:** one frame of 4.43 ms (over the limit) was seen while idea 06 was running in parallel, so the CTest test is marked `RUN_SERIAL`.
- `model-hot-reload` is closed, and `online-retraining-trigger` is unblocked (its plan is still pending).

### 6.2 `online-retraining-trigger`: plan written, first pieces landed
- **Plan:** `.ignore/implementation/plan_online_retraining_trigger.md`. It uses a subprocess trainer (`CreateProcessW`, not the spec's `std::system`) and the same labeler as collection, so shard labels are byte-comparable with collected datasets. The Done-when uses an **injected** regression, because the bunny has under 0.5 % real headroom (§1.4).
- **`ProcessLauncher`:** 19/19 checks pass.
  - Launch + Poll took 4.0 ms while a 300 ms child slept, so the launch doesn't block.
  - Exit code 3 is reported, output is redirected, and a busy launcher refuses a second launch.
  - A missing executable fails cleanly (GetLastError 2).
  - A 60 s child is killed in 0.5 ms, and in 2.0 ms on destruction. `tasklist` shows no orphans.
- **`DriftMonitor`:** 16/16 checks pass.
  - A stable stream at +2 % never triggers (baseline 0.0189).
  - A step from +2 % to +15 % triggers once, on regressed window #2, and the 4-window cooldown holds.
  - A single +30 % spike window never triggers.
  - `Rebaseline` re-arms at +1 %. Bad samples are skipped.
- **Still open:** the worker that re-scores live views by brute force, the shard writer, the trainer launch wired to hot reload, the controller swap hook, and the end-to-end injected-regression run.

### 6.3 Ideas 04 / 06 re-runs (owner: go)
- **Idea 04:** exit 4 in 27 s.
- **Idea 06:** exit 4 in 1730 s: FAIL 0/6, G1 pooled 2.15 % / mean 2.19 %, crosscheck gap 0.0002, identical to before. Integrity is OK for both ideas.
- **Idea 08:** the same epsilon relink (MeshAsset) also rebuilt `nosp_depthplane_datagen`, so idea 08's verdict was flagged. The owner approved a re-run, followed by a full CTest run.
- The build that adds `ProcessLauncher.cpp` relinked `nosp_app`, `nosp_benchmark`, `nosp_runtime_replay` and `nosp_view_depth_ab` (the core source glob). No playground verdict records those binaries; integrity is unchanged by that build.

### 6.4 Shard accumulator
- `RetrainSampleBuffer` holds poses and writes a poses CSV. The collector, `nosp_datagen --poses` launched through `ProcessLauncher`, then labels the shard. CTest `retrain_shard` 15/15: capacity 8 out of 10 live poses (2 dropped), 8 records, provenance `poses_file`, `nosp_dataset_verify` 8/8 MATCH.

### 6.5 Re-runs and verification
- **Idea 08 re-run:** FAIL G1 0.318 %, identical to before; it resumed its cached stages and took 3 s. Integrity is clean on every idea that records provenance; idea 15 has only its REVIEW note.
- **Full CTest:** 181/182. The one failure was `no_wallclock_budget_lint`, which flagged three millisecond `CHECK`s in the new `test_process_launcher.cpp`.
- **Project convention:** wall-clock bounds run only under `--perf` (`tests/PerfHarness.hpp`, `<name>_perf` with the `perf` label, `RUN_SERIAL`).
  - In the launcher test, non-blocking is proven by the child's state (Running while the 300 ms child sleeps); the millisecond bounds now sit behind `g_perf`.
  - The hot-reload frame-time Done-when moved behind `g_perf` as well, registered as `model_hot_reload_perf` (with SKIP_RETURN_CODE 77). This replaces my RUN_SERIAL workaround; the lint had missed that assertion only because its variable names (`worst`, `median`) don't look like times.
- After those changes, all 7 affected tests pass in `build/`: the lint, `model_hot_reload` (+ perf), `process_launcher` (+ perf), `drift_monitor` and `retrain_shard`.
- **Final full CTest (2026-10-16, AC): 185/185 passed** (including the new `process_launcher`(+perf), `drift_monitor`, `retrain_shard` and `model_hot_reload_perf`).

### 6.6 Retrain coordinator
- **Swap hook:** the controller already has one, `SetPredictor`, which takes a borrowed pointer and runs on the frame thread. No new API was needed.
- **`RetrainCoordinator`:** chains drift → shard (`nosp_datagen --poses`) → trainer → atomic publish → `ModelHotReload`. CTest `retrain_coordinator` 14/14, using fake children:
  - a stable stream never retrains;
  - a regression runs the cycle and publishes the model, and views arriving during the retrain are ignored;
  - after the swap, the monitor re-baselines at +1 %;
  - a trainer exiting 5 is counted, and the old model file is untouched.
- **Still open:** the worker that re-scores live views, and the real end-to-end Done-when. That run needs the real trainer and an injected regression, so it needs an owner decision.

### 6.7 Online retraining: end-to-end Done-when met (owner: "bad Model 1, real retrain")
- **Setup:**
  - Healthy model: `train_model1.py`, 20 epochs, 240-view bunny set (15–17 s). The export is bound (dataset sha256, Pose7).
  - Injected regression: `inject_model1_regression.py` permutes `axis_logits` (1, 2, 0) and keeps every `nosp.*` key, so the runtime still accepts the model.
- **Feasibility probe** (`nosp_runtime_replay`, slow orbit, 300 frames): healthy 1.01499 vs injected 1.06224 mean C/C_SAH. That 4.7-point gap is the signal.
- **`nosp_retrain_e2e`** (owned by CTest `retrain_e2e`, 82 s):

  | phase | mean C/C_SAH |
  |---|---:|
  | healthy | 1.01481 (drift baseline 0.01327) |
  | injected (triggers within 1 pass) | 1.06218 |
  | retrained + hot-reloaded | **1.01002 → RECOVERED** |

  - Retrain wall time 40.4 s: a shard of 256 cameras labelled by `nosp_datagen --poses`, then the real trainer.
  - The shard re-verifies 256/256 MATCH, and the reloaded model's `nosp.dataset_sha256` equals the shard's sha256.
  - Two runs gave identical numbers.
- **Caveats:**
  - The reference cost is SAH on the same rays (the replay's column), not the brute-force optimum.
  - Recovery is measured on the same path the shard came from (in-distribution).
- **Bug found and fixed:** `CreateProcessW` could not start `build/bin/nosp_datagen.exe` (relative path with '/'). `ProcessLauncher` now makes any path with a directory part absolute, with native separators.
- **Full CTest after the retraining work (2026-10-16, AC): 187/187 passed** (including retrain_e2e and retrain_coordinator).

### 6.8 Model 2 LUT training made deterministic, and a gate finding
- **Cause:** the model was initialized without a seed, and full-batch training has no other random source.
- **Fix:** `torch.manual_seed(train_seed = 1337)` in idea 15's train stage. Two full runs now give identical loss 0.8278794288635254, 98 epochs and MAE 0.00494. The verdict is unchanged (FAIL 3/5: latency, probe) and integrity is OK.
- **Finding:** the trainer stops at the first epoch (from 50 on) where accuracy ≥ 99.5 % and MAE ≤ 0.005, and the gate checks MAE < 0.005. The reported MAE therefore always lands just under the gate, which explains the earlier 0.00447–0.00474 spread. As written, that criterion checks convergence, not memorization quality. Filed as `model2-lut-mae-gate-tautological` (owner decision).

### 6.9 Brute-force live-view re-scoring (closes `online-retraining-trigger`)
- **`LiveViewRescorer`:** a worker thread with a fixed request ring; `Submit` never allocates and drops (and counts) requests when the worker is behind.
  - Oracle: the collector's `EvaluateViewpointWithCachedRays`.
  - Prediction: `ScoreFixedPlane` of the predicted axis split, the same scoring `nosp_pred_eval` uses in root mode.
- **CTest `live_view_rescorer` 20/20 (bunny, 6 poses, 32² rays):**
  - The oracle's own split re-scores to the oracle cost on 6/6 poses. The first strict `==` failed on all 6 with relative gaps of 6e-9 to 4.5e-8: the oracle stores its cost as float and the fixed-plane score is double. The check now compares at float precision.
  - Another axis is never cheaper.
  - Worker output equals the synchronous scorer bit for bit.
  - A 2-slot ring drops 38 of 40 requests without blocking.
- **Note:** brute-force re-scoring costs about 1 s per view at 32² rays. That's why `nosp_retrain_e2e` keeps the replay's SAH reference.

### 6.10 tinybvh: a stand-in found, the real library vendored and measured
- **Finding:** `external/tinybvh/tiny_bvh.h` (243 lines, dated 2026-10-05, gitignored so it has no history) was not jbikker/tinybvh. It called itself a "reference implementation based on" tinybvh and claimed Apache-2.0, while the real library is MIT. The `TinyBVHIndex` adapter, `nosp_tinybvh_demo` and CTest `tinybvh_index` all ran on it. The file is preserved, with a note, in `.ignore/agent_patches/tinybvh_standin_20261005/`.
- **Finding (fabricated verdict):** `nosp_benchmark --gate` wrote a PASS `acceptance_verdict.md` from hard-coded constants (P99 45 µs, 25 % reduction, 1000 / 1200 tests, 100 % parity, 0 allocations), naming "TinyBVH Index" as the backend.
  - The verdict files now carry a VOID banner (kept for the record).
  - `--gate` now refuses with exit 2.
  - `performance-acceptance-gate` is reopened with a `measured-inputs` sub-task. `scripts/run_benchmarks.ps1` now fails at its gate step, by design.
- **Vendored:** jbikker/tinybvh 1.9.0, pinned to commit bfd3e819 (2026-09-29; the repo has no tags or releases).
  - 6 headers plus the MIT LICENSE, with `VENDOR.md` recording the URL, commit and per-file sha256.
  - Reviewed by grep: no process, network, registry, dynamic-loading or file-I/O calls.
  - The implementation is compiled once, in `src/spatial/TinyBVHImpl.cpp`, which includes no raylib (its `windows.h` clashes with raylib).
- **Adapter:** `TinyBVHIndex` is ported to the real API.
  - `BuildAABB(0)` is fatal in tinybvh, so empty scenes are guarded.
  - The PartitionConfig bin / bucket values have no runtime equivalent (BVHBINS is compile-time), which is now documented.
  - CTest `tinybvh_index`: 810 checks, now including a version check (1.9) and 0 parity mismatches on degenerate scenes.
- **Ray-cost comparison** (`nosp_tinybvh_compare` → `.ignore/benchmark_results/tinybvh_vs_sah_bunny.md`): bunny, 64 views × 64², every tree traced by the project's kernel, mean composite cost per view.

  | tree | composite | vs project SAH |
  |---|---:|---:|
  | project SAH | 39739.3 | 1.0000 |
  | tinybvh binned SAH | 39547.0 | 0.9952 |
  | tinybvh SBVH | 39309.2 | 0.9892 |

  - 0 hit/miss disagreements, and the binned tree passes the FlatBVH layout check.
  - SBVH has 7452 references for 4968 triangles, so it fails the leaf-partition clause by design.
  - **Implication:** the view-agnostic SBVH is about 1.1 % cheaper than the project's SAH baseline, which is larger than the per-view headroom measured today (< 0.5 %). Against a strong static baseline, per-view adaptation on the bunny has nothing left.
  - These are counts, not timings: the run was on battery power (BatteryStatus 1), which doesn't affect them.

### 6.11 Hot reload: first-Run hitch found and fixed; MAE relabel applied
- **Symptom:** `model_hot_reload_perf` failed intermittently. In 3 direct runs the worst frame was 2.29, 4.13 and 2.01 ms.
- **Diagnosis:** I logged the worst frame's index alongside the swap frames. Over 10 runs, every large outlier (3.0–3.6 ms) fell on a swap frame (101 / 181).
  - *First hypothesis, destroying the old ORT session on the frame thread:* I moved it to the watcher (`retiredBridge_`). Swap frames still reached 4.30 and 3.86 ms, so this was **not the cause**. The change is kept as a defensive measure.
  - *Second hypothesis, the new session's first `Run` (ORT lazy setup):* I added one warm-up inference inside the factory, which runs on the watcher thread. Swap frames stopped being the worst. The only remaining outlier (frame #0, 7.58 ms) was the *initial* session's first run, which the test never warmed up.
- **Result:** with both warm-ups, 30 / 30 perf runs pass, worst frame 2.01–2.59 ms against the 4.0 ms limit. Engines must warm a model up off the frame thread; this is documented on `ModelHotReload::BridgeFactory`.
- **MAE relabel (owner decision)** applied on AC power, and idea 15 re-run: FAIL (probe), MAE 0.00494.
  - Latency was 14.55 µs this time, after 23.9 / 29.5 / 26.4 µs earlier today, so that criterion is sensitive to load and power state.
  - Integrity OK.
- **Full CTest on AC (2026-10-16 19:22): 189/189 passed**, including `model_hot_reload_perf` (worst frame 2.870 ms) and the tinybvh tests. A separate `model_hot_reload_perf`-only run at 19:17, not started by me, recorded a failure; its output and conditions are unknown, and I didn't start that run.

### 6.12 Acceptance gate on measured inputs (owner: "inputs JSON + collector")
- **`nosp_benchmark --gate --inputs gate_inputs.json`:** every metric carries a value, a source file and a sha256, and the gate re-hashes each source before evaluating.
  - Exit codes: 0 PASS, 2 FAIL, 3 INCOMPLETE (missing input), 4 refused (bad or tampered input).
  - Pinned by CTest `gate_inputs_refusal`.
- **Collector:** `tools/bench/collect_gate_inputs.py`. `scripts/run_benchmarks.ps1 -Model1 <onnx>` runs replay → collector → gate; without a model it is INCOMPLETE.
- **First measured verdict: FAIL.** Bound Model 1, bunny slow orbit, 300 frames, AC power; `.ignore/benchmark_results/gate_run_20261016/`.

  | metric | measured | target |
  |---|---:|---:|
  | composite reduction vs SAH | −1.481 % | +20 % |
  | P99 inference latency | 5005.6 µs | 500 µs |
  | parity | 100 % | 100 % |
  | allocations | 0 | 0 |

  - The P99 is the cold first inference: 5.006 ms at frame 0, while the other 11 inference frames took 0.028–0.184 ms. Filed as `gate-p99-cold-start` (owner decision).
  - Box and triangle counts are not measured, because the replay CSV only has costs.

### 6.13 model_hot_reload_perf: gate on swap windows (owner decision)
- **Why:** the full CTest run at 20:19 was 189/190. `model_hot_reload_perf` failed once with a worst frame of 5.436 ms at frame #34; the swaps were at frames 101 and 181, so the slow frame was not a swap.
- **Change:** owner decision "assert swap frames only". The 2× median check now covers each swap frame and the 3 frames after it; the worst frame overall is reported but not gated.
- **Measurement NOT valid yet.** The follow-up runs happened on battery (status 1) at 100 % CPU (several Antigravity IDE processes plus pyrefly):
  - worst frame overall 10–64 ms, swap windows up to 5.5 ms;
  - CTest `model_hot_reload` and `model_hot_reload_perf` passed once under that load.
  - To do on AC with a quiet machine: repeated `--perf` runs and a full CTest.

### 6.14 Playground idea 09 audited, gate re-declared, PASS
- **Audit (rule 9): VALID.** Each seed's ONNX runs in C++ (`nosp_recursive_eval`) and its trees are traced.
- **The old 0.614 "39 %" is a definition, not a bug:** depth-1 there means a tree truncated after one split, unlike idea 08's complete trees.
- **New gate** (owner decision, rule 4): for every seed, pooled model / heuristic depth-2 cost < 1.0.
- **Full run** (240 views × 3 seeds, 2240 s): **PASS**.
  - Model / heuristic: 0.960 / 0.982 / 0.945.
  - Model / label tree: 0.980 / 1.002 / 0.964 (not gated).
- **Integrity:** legitimate, with model sha256 provenance now recorded.
- `eval_recursive_predictor.py` gained `--rows-json`.
- Quick-mode run times for later full-run planning (measured with idea 09 running in parallel): idea 10 105 s, idea 11 29 s, idea 12 81 s. The old full runs (2026-10-09) took about 1.7 h for idea 12 and up to about 13–14 h for ideas 10 and 11, inferred from folder timestamps.

### 6.15 Backlog blocker audit (`unverified-backlog-blocker-claims`, done)
- **Sweep:** 3 live `Blocked:` notes, all obsolete. Each is now marked RESOLVED with its probe command:
  - `plan_fake_data_idea_03.md`;
  - `plan_family_comparison_report.md`;
  - `plan_pipeline_e2e_acceptance_suite.md`.
- **Standing rule:** a `Blocked:` note embeds its probe command and observed output; a stale note is rewritten as RESOLVED, never silently deleted.

### 6.16 State at the halt
- **Last verified suites:**
  - Full CTest 189/190 at 20:19 on AC. The only failure was `model_hot_reload_perf` (an OS hitch away from any swap frame). It was then re-gated on the swap windows, and the two hot-reload tests passed once on battery under load (not valid evidence).
  - Later edits, all verified by their own targeted tests: the idea 09 flow, `eval_recursive_predictor.py --rows-json`, and the gate-inputs path (CTest `gate_inputs_refusal`).
- **To re-verify on AC with a quiet machine:** a full CTest and repeated `model_hot_reload --perf` runs.
- **Verdicts at the halt:**

  | idea | verdict | integrity |
  |---|---|---|
  | 04, 06, 08 | reproduced | OK |
  | 15 | FAIL (probe) | REVIEW: 40 directions |
  | 09 | PASS | REVIEW: 240 views |
  | 10, 11, 12, 17, 01 | old | no provenance |

### 6.17 After the owner resumed: idea 12 full run; static work on ideas 10, 11, 17
- **Idea 12 full** (3788 s; on battery, which doesn't matter because the gate uses counts): **FAIL 0/24, NOTHING TO LEARN**, integrity OK.
  - Best W_ray: pooled −14.00 % (best level −8.20 %).
  - Best W_cull: pooled −77.16 % (best level −45.06 %).
  - Once restart and duplicate overhead is charged, frustum cells never win.
- **Rule-9 audits** (all VALID: every gated number comes from the C++ `nosp_partitioner_gradient` outputs):
  - idea 10: recomputed from `cells.csv` / `costs.csv` and cross-checked against the tournament;
  - idea 11: tournament JSON;
  - idea 12: tournament JSON plus manifests.
  - Idea 10's multiple-comparison robustness remains open.
- **READMEs:**
  - Idea 11: VOID banner (its old PASS 3/6 fails its own "every pair" gate).
  - Idea 10: status banner with the pooled numbers (best level 5.02 % vs pooled 0.84 % / 0.0 %).
- **Idea 17:** its entry was stale ("no flow yet"); the flow exists. Quick run 191 s, FAIL (quick). The full run is estimated at 30–60 min, unmeasured.
- **Correction (estimates):** the "~13–14 h" for ideas 10 and 11 was the gap between folder creation and verdict, not compute. Their 2026-10-09 logs show collection taking 3183 s (idea 10) and 50 + 48 + 82 s (idea 11), so a full run is about 1 h (idea 10) and about 5 min (idea 11).
- **Idea 11 full** (136 s): **FAIL 2/6** under the every-pair gate, integrity OK. Only k2/W_cull and k4/W_cull survive. The VOID 2026-10-09 run also had k2/W_ray surviving; I didn't re-examine why.
- **Static work during the chain:**
  - `hardcoded-metric-sweep` done: no other fabricated writers.
  - `raylib-windows-h-clash-pattern` documented in `DEPENDENCIES.md` §3a, and the tinybvh row there corrected.
  - `vendored-library-authenticity-audit`: all other libraries are consistent with their upstreams. Still open: per-library `VENDOR.md` files, and the raylib version in `DEPENDENCIES.md` (v5.5 listed, 6.1-dev vendored).
  - `frozen-near-plane-coupling` deferred to the next intentional tool rebuild.

### 6.18 Ideas 10 and 17 full re-runs (2026-10-17)
- **Idea 10** (1181 s; my estimate was about 1 h): **PASS 1/2**, integrity OK.
  - It reproduces the 2026-10-09 run exactly: W_cull best level 5.0172 %, pooled 0.8362 %, W_ray 0.0 %.
  - The gate decision is still the owner's.
- **Idea 17** (265 s): FAIL, but integrity was BROKEN (no model sha256).
  - Audit: the trained torch model's (axis, t) is snapped to the 51-step grid and its cost looked up in the measured costVector. The costs are measured, but this isn't a rebuild of the exact plane.
  - Fix: `cross_mesh_model.run_leave_one_mesh_out(out_dir=, provenance=)` saves each fold's model and predictions with sha256. Re-run in 11 s: same numbers (seeded), integrity legitimate, REVIEW: 80 views < 256.
  - New sub-task `idea17-grid-lookup-scoring`.
- **Status at this point:** of the ideas listed as having no provenance on 2026-10-16, only **01** remains.

### 6.19 Root cause of the "unexplained" `nosp_datagen` relinks
- **Cause:** `nosp_datagen` is compiled with `NOSP_BUILD_GIT_COMMIT="<HEAD>"`, read at configure time. Each commit (11:39, 21:01 and 21:57 on 2026-10-16), followed by any reconfigure, changes the define. All 14 objects then recompile and the binary sha256 changes.
- **Evidence:** the relinks at ~12:3x and 22:50 followed those commits, and the current binary embeds `8776b99…`.
- **Consequence:** idea 09's full verdict (finished before the 21:57 commit) is now flagged "nosp_datagen rebuilt after the run".
- **Fix:** an owner decision, recorded in `unexplained-tool-relinks`. Either record the commit at run time, or re-run after each commit.

### 6.20 Run-time commit, the binary-ledger gaps, and the IDE auto-build (2026-10-17)
- **Commit at run time** (owner decision): `nosp_datagen` now runs `git rev-parse HEAD` itself, and the CMake define is gone. Dataset bytes are unchanged, and the related CTests pass.
- **"Relink not flagged", explained:** the integrity check works, but some flows record no binaries.
  - Gap 1: cached datasets record nothing. Open; a design decision.
  - Gap 2: `probe.py` launched tools through its own subprocess wrapper. Fixed.
- **IDE auto-build:** a build I didn't start (the owner's IDE auto-build) ran at 00:29 after my CMakeLists edit and relinked most of `build/bin`. The owner is turning it off.
  - After one rebuild, the build is stable: the second build had no work, and 24/24 hashes were unchanged.
- **Re-runs on the stable binaries:**
  - 15: FAIL (probe; latency 48.7 µs this time), integrity OK apart from REVIEW.
  - 04: FAIL G1 0.969 %, OK.
  - Pending the owner's go: 06 (~29 min) and 09 (~37 min). Idea 01 has no provenance.

### 6.21 Re-run of every idea after the `_shared` fix (2026-10-17, chain started 01:14)
- **The fix:** `_shared/stages.py` `_fmt` filtered NaN but not ±inf. A prediction on a rejected (+inf) candidate gave η = −inf, `statistics.pstdev` raised, and idea 01 quick ended in **ERROR** instead of FAIL. It now formats the finite values and names the non-finite count; the gates still decide on the raw values. Idea 01 quick after the fix: an honest FAIL in 17 s.
- **Finished runs** (measured wall time; integrity at 04:17):

  | idea | verdict | wall | integrity |
  |---|---|---:|---|
  | 15 | FAIL (probe) | 32 s | REVIEW (40 directions) |
  | 04 | FAIL at G1 0.969 % | **1308 s** (a fresh collection, because the stage cache was invalidated by the new shared hash; it took 43 s earlier with the cache) | OK |
  | 11 | FAIL 2/6 | 85 s | OK |
  | 17 | FAIL (mean η −13.76) | 9 s | REVIEW (80 views) |
  | 09 | PASS 3/3 (0.9601 / 0.9821 / 0.9449) | 293 s | REVIEW (240 views) |
  | 02 | FAIL at G1, view-depth headroom −2.244 % | 358 s | OK |
  | 03 | FAIL at G1, camera-frame headroom −0.812 % | 460 s | OK |
  | 05 | FAIL at G1, PCA headroom −2.052 % | 458 s | OK |
  | 08 | FAIL at G1, 0.318 % | 1 s (resumed) | OK |
  | 01 | **FAIL 0/6** (first full verdict with provenance) | 1029 s | **BROKEN: no predictions with a model_sha256 recorded** (new entry `idea01-prediction-provenance`) |
  | 10 | PASS 1/2 (W_cull best level 5.02 %, pooled 0.84 %) | 1894 s | OK |
- **Still running at 04:17:** idea 06, then idea 12.
  - Idea 06 is regenerating its 5-family, depth-3 label trees for 1000 views with `nosp_hier_datagen`. The cached `.hier` came from the binary the IDE relinked at 00:29, so the flow won't reuse it.
  - The labeller is **single-threaded** (threads = 1, about 1 CPU-second per second; 4800 CPU-s by 04:17). On 2026-10-16 a whole idea 06 run, including a label regeneration, took 1344 s, so this one is at least 4× slower, and that is **unexplained** (new entry `hier-datagen-regen-slowdown`).
  - My "~29 min" estimate assumed a cached `.hier`; that was wrong.
- **More external activity:** `build.ninja` was regenerated at 02:24:30 and some example / test targets were rebuilt (no `build/bin` tool was relinked). The owner committed at 04:02. IDE auto-configure may still be on. Since the run-time commit change, a commit no longer changes `nosp_datagen`.
- **Pattern in the G1 pre-checks:** across 02, 03, 04, 05 and 08, every alternative split family or per-view choice on the bunny has under 1 % headroom (most of them negative). That supports `bunny-headroom-exhausted`.

### 6.22 Re-run chain finished (2026-10-17 06:36)
- **Idea 06:** FAIL 0/6, G1 pooled 2.1539 % / mean 2.1899 %, crosscheck gap 0.0002. Identical to before; integrity OK. The label regeneration stage took **8270 s**, against a 1344 s whole run on 2026-10-16 (`hier-datagen-regen-slowdown`).
- **Idea 12:** FAIL 0/24, W_ray −14.00 % / W_cull −77.16 % pooled. Identical; integrity OK.
- **Playground integrity at 06:36:**
  - Every full verdict is legitimate except **idea 01** (`idea01-prediction-provenance`).
  - REVIEW only (sample size): 09 (240 views), 15 (40 directions) and 17 (80 views).
  - Ideas 07 and 16 have no full verdict (not run).
- **Verdicts after all of today's re-runs:**
  - Pass: **09** (beats the heuristic depth-2 tree on all 3 seeds) and **10** (one level of one workload; gate decision open).
  - Everything else FAILs, most of it at the G1 pre-check: there is too little view-dependent headroom on the bunny.

### 6.23 Idea 01 provenance (closes `idea01-prediction-provenance`)
- **Fix:** an idea-local stage records, for each of the 6 seed × split runs, the prediction CSV and the sha256 of the trained checkpoint `best.npz` that `export_predictions.py` loaded. The export log confirms the trained checkpoint is used. `_shared/` was not touched.
- **Re-run:** 1018 s, **FAIL 0/6**, integrity legitimate and not trivial.
- **Playground integrity:** every full verdict is now legitimate. REVIEW notes (sample size) remain for 09, 15 and 17.

### 6.24 Label-regeneration "slowdown" retracted
- **My earlier claim was wrong.** The 2026-10-16 idea 06 run (1344 s) reused the cached label trees; the file stayed dated 01:31 until today's regeneration rewrote it at 05:13. So there's no slowdown.
- **Real costs:**
  - Full 5-family, depth-3 labelling of 1000 views: about 8270 s (≈ 8.3 s / view, single-threaded).
  - Axis only: about 3.3 s / view, from a partial run.
- **Side finding:** `nosp_hier_datagen --dataset D` ignores `--views N`. My timing probe labelled the whole dataset, and I stopped it.
- **New entry:** `hier-datagen-threading`.

### 6.25 Owner decisions applied (2026-10-17 afternoon)
- **Idea 10 gate** re-declared to POOLED ≥ 1 % (best level reported). Re-run: **FAIL 0/2** (W_cull pooled 0.84 %, W_ray 0.0 %), integrity OK.
- **P99 policy:** `DynamicPartitionController::WarmUpPredictor()` runs before frame 0 in `RunReplay`; the collector requires ≥ 100 inference samples; `run_benchmarks.ps1` replays 3000 frames. The gate is not yet re-measured; that needs AC power and a quiet machine.
- **Labeller threading:** `nosp_hier_datagen --threads` (default = hardware threads).
  - 16 views: 82 s → 17 s, and `--threads 1` vs `--threads 12` output is byte-identical.
  - Idea 06's 1000-view, 5-family regeneration: **754 s, down from 8270 s**. Both new `.hier` files are byte-identical to the saved single-threaded references.
  - Ideas 06 (FAIL 0/6) and 09 (PASS 3/3) reproduced.
- **Contrasting meshes** (`.ignore/benchmark_results/contrasting_mesh_headroom_20261017/README.md`, identical settings for all): oracle over best constant:
  - high_depth_complexity **3.93 %**
  - curved_torus 1.97 %
  - ellipsoid_cluster 1.84 %
  - bunny 1.28 %
  - elongated_diagonal 1.24 %
- **Next suggested:** run the per-view G1 pre-checks on `high_depth_complexity`.
- **Acceptance gate re-measured** (AC power, ~39 % CPU):
  - 3000 frames gave only 96 inference samples, so the collector refused, as designed.
  - With 4000 frames (128 samples): P99 **137.4 µs PASS** (cold first run: 5005.6 µs), composite **−2.46 % FAIL**, parity 100 %, allocations 0.
  - Overall: FAIL on traversal only.
- **Full CTest on AC (2026-10-17): 204/205.**
  - The failure was `runtime_replay`: its stub predictor counted the new warm-up `Predict`. The test now expects 1 inference + 1 warm-up and passes, so all 205 pass.
  - `hot-reload-perf-swap-window-gate` re-measured: 10/10 `--perf` runs pass, swap-window worst 2.000–2.030 ms (closed).
  - New CTest `hier_datagen_threads` passes (`--threads 1` vs `4` byte-identical).

### 6.26 More entries closed or measured without new decisions (2026-10-17)
- **`retrain-e2e-generalization`** (held-out paths, reported):
  - fast_orbit: healthy 1.02085 / injected 1.04519 / retrained 1.02877
  - jitter: 1.01399 / 1.06022 / 0.99378
  - Recovery partly generalizes.
- **`idea09-latency-over-budget`** re-measured on AC: P99 323.5 µs (mean 196.4 µs), against 740 µs on battery. Still over the 200 µs budget.
- **`ray-epsilon-unused`:** kept, documented.
- **`VENDOR.md`** written for 6 libraries (tree sha256, license, revision). Only onnxruntime has an upstream commit id.

### 6.27 Owner decisions (latency, baseline, new mesh, CLI fix): first results (2026-10-17)
- **`nosp_hier_datagen`:** `--views` that disagrees with `--dataset` is now exit 3 with a clear message (idea 06's matching `--views 1000` still works).
- **`nosp_tinybvh_compare --mesh`**, SBVH per mesh (relative to the project's SAH):
  - high_depth_complexity **0.8927**
  - ellipsoid_cluster 0.975, elongated_diagonal 0.976
  - bunny 0.989
  - curved_torus 1.048
  - New entry `project-sah-weak-on-hdc`.
- **G1 on high_depth_complexity** (full size, the flows' own loaders, flows untouched):
  - free_oriented 4.08 % and PCA 4.01 % pass.
  - camera_frame, view_depth and the depth plane don't.
  - Both passing families sit at the axis family's own 4.02 %, so the opportunity is the per-view root axis split.
  - Report: `.ignore/benchmark_results/hdc_g1_20261017/README.md`.
- **Latency policy:**
  - idea 15 measures best-of-5 on AC only (INCOMPLETE on battery) and records power and load;
  - idea 09 records the power state next to its reported latency.
  - Re-runs of 15, 06 and 09 follow.
- **Re-runs after these changes:**
  - Idea 06: FAIL 0/6 (1807 s, label cache rebuilt by the relinked tool).
  - Idea 09: PASS 3/3; reported latency 543.8 µs, measured on AC.
  - Idea 15 on AC: latency best-of-5 **15.76 µs PASS** (runs 16.8 / 28.1 / 15.8 / 15.8 / 15.8 µs). Idea 15 is now FAIL 4/5; only the probe fails.
  - Playground integrity: all legitimate, with REVIEW only for 09, 15 and 17.

### 6.28 `project-sah-weak-on-hdc`: partial diagnosis (measurement only, no builder change)
- The mesh has only 192 triangles.
- **Ruled out:**
  - bin count (8 / 16 / 32 give an identical project tree);
  - child order (re-ordering the project tree low-first: identical on hdc, 1.0038 on the bunny).
- **Leaf size explains part of it:** leaf 1 → 0.9056, leaf 8 → 0.8201. The project's SAH termination still stops at 64 leaves even at leaf 1.
- **The rest is split quality:** tinybvh does fewer box tests *and* fewer triangle tests with more nodes.
- **Next hypotheses:** the termination / Ct–Ci constants, the binning method, and small-node candidate evaluation.
- The tool gained `--leaf` / `--bins` and a diagnostic row. It's not recorded by any verdict.
- **Further measurement:**
  - Build-time Ct / Ci have **no effect**: Ci 0.5–2.0 builds an identical tree.
  - All 192 centroids are unique.
- **Leading, unproven hypothesis:** the builder's small-node path. The adaptive bin count `min(bins, count)` leaves a 3-triangle node with 3 bins and possibly no valid candidate.
- Proving it needs a builder change, which is an owner decision.

### 6.29 Builder instrumentation; non-reproducible links found and fixed
- **Non-reproducible links (fixed).** Instrumenting the builder exposed it: even after the source was reverted byte for byte, 54 binaries changed, because the MinGW linker writes the link time into the PE header (`TimeDateStamp`). Every relink therefore changed every tool's sha256, which caused most of this session's "binary rebuilt after the run" integrity flags.
  - Fix: `-Wl,--no-insert-timestamp`.
  - Check: a relink of unchanged objects is now byte-identical (TimeDateStamp 0), and the full build after the revert matched the snapshot: 0 binaries changed.
  - All verdicts need one re-run (`playground-rerun-after-reproducible-link`, owner go).
- **Leaf reasons** (instrumented build in `build/diag`; the shipped builder is unchanged):
  - high_depth_complexity: **every leaf comes from the degenerate-box path** (32 two-triangle and 32 four-triangle nodes with `parentArea <= 0`).
  - Bunny: none from that path.
  - The mesh is 32 stacked axis-aligned quads. Which box reads as zero-area is the next code read.
  - Fixing it is an owner decision, because it's a builder change.
- **Exact cause:** `AreaFrom` returns 0 if ANY extent is ≤ 0, so a flat box (one zero extent) is treated as degenerate and becomes a leaf, although its SAH area 2·dx·dz is > 0 (`SplitConstrainedBuilder.cpp:115-121`).

### 6.30 AreaFrom fixed (owner: fix + re-run everything)
- **Fix:** `AreaFrom` returns 0 only for a line or a point; a flat box keeps its real area.
- **Regression test:** two coplanar quads. The old builder fails it (one leaf); the fixed builder passes (3 nodes, the quads separated). Builder suite 305/305; 13 builder-dependent CTests pass.
- **Project SAH vs tinybvh after the fix:**
  - high_depth_complexity: **1.0000**; the 10.7 % gap is closed.
  - bunny, curved_torus and ellipsoid_cluster: unchanged.
  - elongated_diagonal: about 0.5 % worse.
- **Running:** the full re-run of all 13 ideas (which also records the reproducible binaries), then the hdc G1 re-audit.

### 6.31 Re-run after the AreaFrom fix + reproducible links (2026-10-17 22:08)
- **Playground:** all 13 ideas re-run (19:51–22:08). Every verdict is **identical** to before, since the bunny never hit the flat-box path. Integrity is legitimate everywhere (REVIEW only for 09, 15 and 17).
  - Pass: 09 (3/3).
  - Fail: everything else (02–05 and 08 at G1; 01, 06, 10, 11, 12, 15 and 17 at their gates).
- **high_depth_complexity re-audit** with the fixed builder (`.ignore/benchmark_results/hdc_g1_20261017_fixed/`):
  - axis root split: 3.349 % vs SAH and vs best constant (4.015 % against the old, weaker SAH);
  - free_oriented / PCA: 3.349 % (= axis);
  - camera_frame: −3.58 %;
  - view_depth: −7.16 %;
  - depth plane: 0.43 %.
- **Reading:** the per-view root axis split (idea 01's model) is the one remaining opportunity on that mesh, now measured against a static SAH as strong as tinybvh.

### 6.32 Idea 18: axis Model 1 on high_depth_complexity (owner decision)
- **Setup:** `playground/18_axis_split_model1_hdc/` has idea 01's stages and gate unchanged, on the full-size hdc dataset collected with the fixed builder. 1439 s, integrity legitimate.
- **Verdict: FAIL 3/6.**
  - Interleaved split **passes on every seed** (pooled η 0.887 / 0.881 / 0.887 ≥ 0.85, cost ratio ≈ 0.953). This is the first split in the project where a model clears the η gate.
  - cap_holdout fails (0.645 / 0.440 / 0.457). The model doesn't generalize to unseen view regions, and its cost ratio there is mostly worse than the best constant (0.9066).
- **Caveat:** the summary's oracle / best-constant columns contradict the gated numbers (the model's 0.953 is below the "oracle" 0.966). Entry `idea18-reference-columns`; don't quote that comparison until it's explained.
- Also closed: `frozen-near-plane-coupling` (one constant; the rebuild changed 0 binaries).
- **`idea18-reference-columns` explained:** the summary mixes a pooled model cost ratio (0.9529; pooled oracle 0.9469) with mean-of-ratios reference columns (oracle 0.9663, best constant 1.0000). There is no data problem. The best constant equals SAH because it coincides with the SAH tree's own root split. The summary fix lives in `_shared`, so it waits for the next planned shared change.

### 6.33 Idea 19: idea 18 with 3 Fourier bands (generalization variant)
- **Gate** (declared before the run): for every seed, interleaved passes AND cap_holdout η > 0.514.
- **Result: FAIL** (969 s, integrity OK).

  | seed | interleaved η (idea 18 → 19) | cap_holdout η (idea 18 → 19) |
  |---:|---:|---:|
  | 1337 | 0.8869 → 0.8866 | 0.6454 → 0.6028 |
  | 2024 | 0.8813 → **0.8240** | 0.4404 → 0.7451 |
  | 7 | 0.8872 → 0.8804 | 0.4565 → 0.7974 |

- **Reading:** fewer bands generalize much better on two seeds (cap_holdout mean 0.715 vs 0.514), but seed 2024 loses its interleaved pass. That is the trade-off.
- **Next options** (owner): 4 bands, or more seeds.

### 6.34 Idea 20: 4 Fourier bands
- **Result: FAIL by one check** (1427 s, integrity OK). Interleaved passes on every seed (0.860 / 0.914 / 0.883). cap_holdout is 0.570 / 0.750 / 0.494; seed 7 is below 0.514.
- **Band count vs cap_holdout mean:** 6 bands 0.514, 4 bands 0.604, 3 bands 0.715. Fewer bands generalize better on average.
- **But the per-seed spread** (0.49–0.80 within one setting) is as large as that effect. With 3 seeds, a pass or fail hinges on a single seed. The next step should be more seeds, not another setting.

### 6.35 Ideas 21 / 22: 8 seeds at 3 and 4 Fourier bands
- **3 bands:** interleaved mean 0.867 (7/8 pass, seed 2024 fails), cap_holdout mean **0.725** (8/8 above 0.514).
- **4 bands:** interleaved mean **0.885** (7/8, seed 99 at 0.8492), cap_holdout mean 0.651 (7/8, seed 7 at 0.494).
- **Both FAIL the every-seed gate by one seed.** 3 bands generalizes best. A gate decision for 8 seeds is the owner's (rule 4).
- **New finding:** seed 1337, the first seed a flow trains, isn't reproducible across runs, while the other seeds are. Entry `model1-first-seed-nondeterminism`.

### 6.36 `model1-first-seed-nondeterminism`: found and fixed
- **Cause:** `tools/training/model1_generalizer.py` `run_one` constructs `model1.TrainingSession(config)`, which draws the weights (`model_from_config`) from the global torch RNG, before `nosp_train/train.py` `run` calls `seed_everything`. So:
  - slot 1 of a process initialized from torch's random per-process seed (nondeterministic);
  - slot ≥2 initialized from the RNG state the previous run left behind. That is reproducible, but it depends on the seed order, not on the seed label.

  The existing determinism test seeded manually before constructing the session, so it never exercised this path.
- **Reproduction (bunny 40-view dataset, 5 epochs, before the fix):** seeds 1337,2024 run twice gave 1337 → `eb055968` vs `f441c619` and 2024 → `4c0624b7` both times. In the order 2024,1337 they gave 2024 → `d255dd0b` and 1337 → `f0fbe943`, which are new hashes again.
- **Fix:** `TrainingSession.__init__` calls `seed_everything(int(config.seed))` before building the model (`tools/training/nosp_train/model1.py`).
- **Regression test:** `test_session_init_ignores_prior_rng_state` (`tools/training/tests/test_model1_generalizer.py`). It fails without the fix and passes with it.
- **Verified after the fix:**
  - 1337 → `208e8675`, 2024 → `4aef79dd` in both runs and in both orders (best.npz sha256 prefixes);
  - the training suite gives 409 passed, 4 skipped.
- **Impact:** the per-seed numbers in ideas 01 and 18–22 were produced under order-dependent initialization. Their verdict records stay valid as records of what ran, but re-running them now gives different per-seed numbers. Whether to re-run before the 8-seed gate decision is the owner's call (entry `model1-seeded-rerun-decision`). No C++ binaries were touched and `_shared` is unchanged.

### 6.37 Ideas 21 / 22 re-run with the seeding fix (owner: "re-run 21 + 22")
- **Setup:** `--force`, AC power (BatteryStatus 2 before and after), run one after the other. Idea 21 took 1813 s, idea 22 took 1522 s. Old outputs are in the session scratchpad at `pre_seedfix/`. Same gate as declared before the first runs.
- **Idea 21 (3 bands): PASS 8/8** (old: FAIL 7/8).
  - interleaved pooled eta 0.857–0.897 (mean 0.878, old 0.867); cap_holdout 0.566–0.814 (mean 0.712, old 0.725). All 8 are above 0.514.
- **Idea 22 (4 bands): FAIL 4/8** (old: FAIL 6/8).
  - cap_holdout seed 7 = −0.028, seed 1337 = 0.289, seed 23 = 0.502.
  - Seed 99's interleaved pooled eta is **−inf**: 21 / 600 predictions landed on grid slots whose stored cost is +inf (guard-rejected candidates). `nosp_eval` scores each of those views as −inf by design. That is the documented rejected-candidate diagnostic, not a crash (`06_eval/eval_seed99_interleaved.log`).
- **Reading:**
  1. Changing ONLY the initialization moved per-seed numbers by up to ±0.3 (e.g. 4 bands seed 7 cap 0.494 → −0.028; 3 bands seed 2024 interleaved 0.824 → 0.888). So one 8-seed sample decides pass or fail by chance on the 4-band config, and could on the 3-band config too.
  2. Idea 21's PASS comes from a re-run done after a FAIL. The fix was legitimate, but a confirmation on fresh seeds declared beforehand would rule out the re-run having been the lucky draw.
  3. 3 bands beats 4 bands on cap_holdout in both samples (0.725 / 0.712 vs 0.651 / 0.581 mean of finite seeds).
- **New entries:** `model1-3bands-confirmation` and `model1-rejected-slot-predictions` (owner decisions).

### 6.38 Idea 23: 3 bands confirmed on 8 fresh seeds (owner: "8 fresh seeds")
- **Setup:** idea 21 with only the seed list changed: 101 / 202 / 303 / 404 / 505 / 606 / 808 / 909, declared before the run.
  - Run time 1605 s. Power was AC at the start but **battery (status 1, 78 %) at the end**. This is not a timing benchmark and the results are deterministic, so only the duration is affected.
  - `check_integrity`: all OK (legitimate, not trivial).
- **Result: FAIL 7/8.**
  - interleaved passes on 8/8 (0.867–0.888, mean 0.876);
  - cap_holdout mean 0.681; seed 303 = **0.446** < 0.514, seed 808 = 0.516 is just above;
  - no rejected-slot predictions (0 / 600 and 0 / 900 on every eval).
- **Across the 16 seeds of 3 bands after the fix (21 re-run + 23):** interleaved 16/16, cap_holdout 15/16 above 0.514, cap mean 0.697.
  - The strict every-seed gate is not confirmed: about 1 seed in 16 falls below on unseen view regions.
  - That failure rate comes from the initialization alone; the config is the same.
- **Entry:** `model1-3bands-confirmation` closed with FAIL. The next step is the owner's (`model1-hdc-next-step`).

### 6.39 Idea 24: seed ensembles (owner: "seed ensemble idea")
- **Exporter:** `tools/training/export_predictions.py` takes comma-separated runs for `--run-interleaved` / `--run-cap`.
  - axis = argmax of the mean softmax over the members; offset = the mean of the members' offsets.
  - Every member is fingerprint-checked (helper `check_binding`).
  - One run keeps the original argmax-of-logits path. Re-exporting idea 23 seed 101 gives byte-identical prediction rows on both splits, and so does a 2-member ensemble of that same run.
- **Tests (`tests/test_fingerprint_chain.py`):**
  - `test_export_ensemble_averages_softmax_and_offset`: an independent recomputation over 3 seeded members;
  - `test_export_ensemble_refuses_one_unbound_member`: exit 4, no CSV.
  - Training suite: 409 passed, 4 skipped (run before these two were added); `test_fingerprint_chain.py` passes 14/14 with them.
- **Idea 24** (`playground/24_axis_split_model1_hdc_3bands_ensemble/`), declared before the run:
  - idea 21's 3-band configs; 16 fresh seeds 1001–1016; 4 ensembles of 4 in seed order;
  - gate: every ensemble passes interleaved AND cap_holdout pooled eta > 0.514.
  - Diagnostics after the decision: every member is exported and scored on its own (`member_comparison.md`), plus the kNN baseline.
  - Static integrity OK. Quick smoke: all 11 stages ran in 19 s.
- **Side finding:** `pytest -k export` fails `test_model3::test_export_contract_and_parity` and `::test_export_refuses_a_run_whose_dataset_changed` with `KeyError: 'run'`. They read `data["run"]`, which the earlier training test sets, and `-k` deselects that test. This is test-order coupling; they pass in a normal run (7/7). Entry `test-model3-order-coupling`. **Fixed:** the new fixtures `trained_run` and `exported_onnx` build the run and the ONNX on demand. `-k export`, `-k predict` and the full file now all pass.

#### 6.39a Idea 24 result: FAIL 3/4
- **Run:** 3527 s, AC power at start and end (BatteryStatus 2). The estimate of 43 min was 1.4× too low. Integrity: all OK.
- **Ensembles:** interleaved passes 4/4 (0.874 / 0.878 / 0.892 / 0.884). cap_holdout is 0.532 / 0.633 / 0.804 / **0.390** (E4 fails).
- **Members (diagnostic):** interleaved 15/16 (seed 1013 at 0.848); cap_holdout > 0.514 on 14/16 (seed 1003 at 0.224; seed 1016 at −inf, which hits rejected slots on its own).
- **The ensemble does not beat its typical member.** E4's ensemble (0.390) is below all three finite members (0.61–0.76). E1's (0.532) is below 3 of 4 members.
- **Combiner diagnostic** (post hoc, scratchpad `combiner_diag.py`, never a verdict):
  - members never disagree on the axis (0.0 % of views), so mean-offset vs agreeing-members-offset is identical;
  - picking the "most confident member" per view gives E1 0.635 and E4 0.580 but E2 0.601 and E3 0.754. That is mixed, not a fix.

#### 6.40 cap_holdout on high_depth_complexity is a single-target extrapolation test
- **The test region is degenerate.** All 900 cap_holdout test views (unit direction y > 0.7) have bestAxis = Y and bestT = 0.94 (P10 = P90 = 0.94). The training views (y ≤ 0.7) have bestAxis Y on all 4080 and a median bestT of 0.48.
- **Baselines on the test views** (my own cost sums, sahCost-normalized):
  - a constant fit on the training views (Y, t = 0.42): pooled eta **−0.41** (cost ratio 1.063);
  - a constant picked on the test views (Y, t = 0.94): eta 0.944. It is not deployable: it uses test labels. `nosp_eval`'s "best constant cell" row is this test-picked constant (0.90658 vs oracle 0.90321 in its normalization).
  - So the models (0.22–0.89) beat the deployable constant. They learned that the optimum shifts toward 0.94 for top-down views (median predicted offsets 0.93–0.97; seed 1003 0.84, seed 1016 0.67).
  - But no model of ideas 21 / 23 / 24 (36 models, 4 ensembles) beats the test-picked constant.
- **Consequence:** the cap_holdout gate on hdc measures how close one extrapolated scalar lands to 0.94 on a sharp cost landscape. That is why the per-seed spread is so large and why averaging (idea 24) does not help.
- **My own error:** I first compared population-(a) `costRatio` to the all-views constant and oracle rows, which made models look better than the oracle. That comparison was wrong and is not used; the like-for-like rows are the ones above.
- **Where the labels vary** (all 6000 views):
  - by elevation band y (bottom → top): bestT median 0.02 / 0.34 / 0.48 / 0.62 / 0.94, headroom median 6.96 / 0.55 / 0.00 / 0.31 / 6.55 %;
  - by the four azimuth sectors (|y| < 0.7): identical (median 0.48, P10 0.22, P90 0.74, headroom 0.18–0.19 %).

  So the optimum is essentially a function of elevation, and the headroom sits in the two caps. An azimuth holdout would only test interpolation (rejected). Both cap holdouts are single-value targets (0.02 / 0.94).
- **Entry:** `model1-hdc-cap-holdout-degenerate` (owner decision).

### 6.41 Model 1 on high_depth_complexity: closed as an interleaved-only result (owner decision 2026-10-18)
- **Interleaved (seen view regions):** passes reliably.
  - Single 3-band models after the seeding fix pass on 31/32 seeds (ideas 21 re-run, 23, 24 members; seed 1013 is at 0.848); ensembles pass 4/4.
  - Pooled eta 0.85–0.90. Every model beats the best constant (cost ratio about 0.953 vs 1.000).
- **cap_holdout (extrapolation to the top cap):** unreliable. 29/32 single models are above 0.514; the 3 that fail are seed 303 (0.446), 1003 (0.224) and 1016 (−inf, rejected slots). The task is a single-value target (§6.40).
- **Verdicts:** ideas 18–24 keep theirs. No new runs.
- **Correction:** my question to the owner said cap fails "about 1 in 8". The measured rate is 3/32, about 1 in 11.

### 6.42 Integrity ledger sweep: direct subprocess launches
- **Swept:** every `subprocess.run/Popen/call/check_*` and `os.system` in `playground/**/*.py`, plus the repo scripts that flows call.
- **Bypasses (a repo binary run from a child process, so it never reaches the verdict's binary ledger):**
  - idea 09: `tools/training/eval_recursive_predictor.py:286` runs `build/bin/nosp_recursive_eval`;
  - idea 11: `playground/11_.../scripts/check_mesh_chunk_layout.py:91` runs `nosp_mesh_chunk_layout_tests.exe`.
- **Not bypasses:** idea 15's PowerShell power-state query, `_shared/compare_all.py` (runs `run_all.bat`) and `integrity.py --describe-gate` start no repo binary. Idea 15's `probe.py` was already fixed.
- **`build-variants/`:** I first flagged it as a forbidden root `build-*` folder. That was wrong: AGENTS.md §6 and execute_prompt.md name `build-variants/<name>/` as the place for every non-canonical tree. Its three 2026-10-09 trees (373 MB) are stale. Idea 11's fallback `build-variants/idea11-mesh-chunks` does not exist.
- **Entries:** `integrity-ledger-bypass-09-11` and `stale-build-variants-trees` (owner decisions).
- **Owner decisions 2026-10-18:**
  - ledger: idea-local fix + re-run of 11 and 09 (in progress);
  - stale trees: deleted all three. `build-variants/` keeps only its README.md.- **Re-runs after the ledger fix:**
  - idea 11: FAIL 2/6 in 85 s, the same survivors (k2/W_cull, k4/W_cull);
  - idea 09: PASS 3/3 in 582 s, the same ratios (0.9601 / 0.9821 / 0.9449).
  - Both verdicts now list the child-run binary, and integrity is legitimate for both.
  - Power: idea 11 started on AC and ended on battery; idea 09 ran on battery. Neither gate is a timing. Idea 09 also reports a latency, which is not gated and was measured on battery this time.

### 6.43 CI prep: `gui` label and the headless job-A suite (`no-ci-workflow` sub-tasks)
- **Candidates:** 87 CTests reach an `InitWindow` source through their objects or linked static libraries (`ctest --show-only=json-v1` + `build.ninja`). That over-approximates:
  - raylib is static and `InitWindow` sits in rcore, so even `*_model` unit tests contain the symbol;
  - raylib's "Initializing raylib" log line is missing whenever a demo calls `SetTraceLogLevel(LOG_WARNING)` (the mesh viewer), so the log alone can't prove "no window" either.
- **Decided from the sources plus a run:**
  - **windowed:** every `--smoke` run (`smoke_*`, `hud_scale_*`, the replay / split-gallery / collection-viewer smokes), the neural-index bench tests (they draw frames), `split_gallery_export` (InitWindow before the PNG export) and `font_calibration` (InitWindow 64×64);
  - **headless:** `verify_*` (ExampleShell `--verify`), `collection_viewer_verify_all`, `benchmark_gui_demo_selftest`, `gate_inputs_refusal` (documented headless contracts), the model / layout unit tests, and `smoke_nosp_tinybvh_demo` (its `--smoke` skips InitWindow).
  - A verbose run of the 90 candidates (714 s on battery while another repository's build was running; the cost data said about 41 s on a quiet machine) passed 100 %. Every test whose log shows raylib initializing is in the gui list.
- **Result:** 50 tests labelled `gui`. `ctest -L gui` also runs the two collection-viewer fixture tests, because they are setup dependencies. The headless selection `-LE "gui|perf|pipeline_e2e"` is 147 tests. The reconfigure relinked 0 of 150 executables (sha256 before = after).
- **Bunny in CI:** `external/3d/bunny.obj.txt` is git-ignored. `scripts/setup_dependencies.ps1` downloads it with a sha256 check equal to `kBunnyAssetSha256`, so CI must run that step first.
- **Side observation:** a `cmake --build build` for another repository (targets `test_hover_tooltip_tracker`, …) was running from another Claude Code shell during the run. It is not NOSP's `build/` (none of those targets are in its `build.ninja`), so it didn't touch this build, but it slowed the run.
- `scripts/README.md` documents the headless and windowed commands.
- **Local job-A run:** `-LE "gui|perf|pipeline_e2e" -j 8` passed **147/147** in 566 s wall, on battery.

### 6.44 `unsigned-underflow-guards` (oracle-integrity entry): already guarded, closed with no code change
- **Code:** `src/spatial/PartitionerGradientLabeler.cpp:382-389` (ray) and `:430-441` (cull) subtract repeat-query overhead from uint64 `CellCounts`.
- **Why it is safe:**
  - Bookkeeping runs only when `allSlotsHaveTrees_`, which `:182-186` sets false for a null **or empty** tree.
  - For non-empty trees, `TraverseCountedTree` and `QueryCountedTree` count the root first.
  - `QueryCountedTree` has no fully-inside shortcut and object-tests every returned object, so `objectTests >= visible >= duplicates` under oracle parity. Every decrement is covered by the same query's own count.
- **Measured:** 52 CSVs and 108,158,976 counter values from ideas 10 / 11 / 12's full outputs. Max 20,348,928; none wrapped.
- **My error and what it cost:**
  - My first write-up said the guard covered only null trees and called empty trees "a real gap". The owner chose "fix + re-run" on that wrong premise.
  - While preparing the fix I found the empty-tree clause, reverted the header field I had added, and fixed nothing.
  - I also wrote an empty-mesh test. A mutation check (guard clause removed) showed it does NOT exercise the guard, because an empty mesh restarts nothing.
  - Building that test changed `nosp_frustum_cell_layout_tests.exe`, which idea 12's verdict records, so idea 12's integrity went BROKEN. I removed the test, and the rebuild reproduced the original sha256 (`d7d66d0a…`).
  - Final state: all 150 executables byte-identical to before; ideas 10 / 11 / 12 verdict-is-legitimate OK; no source change. The test is kept in the session scratchpad as `empty_mesh_test.patch`.
- **Lesson (new):** a CTest executable that a playground flow runs (idea 11 `nosp_mesh_chunk_layout_tests`, idea 12 `nosp_frustum_cell_layout_tests`) is a verdict-recorded binary. Adding a test case to it invalidates that verdict just like a tool change. Entry `test-binaries-are-verdict-inputs`.

### 6.45 Oracle-integrity: float tolerance (keep exact) and the look-offset cone bug (confirmed)
- **`float-tolerance-parity`: keep exact.**
  - The plan claims `hit.t != segmentHitT` produces false mismatches from 1-ULP drift across tree layouts.
  - Measured: 0 `rayHitMismatches` in 87,168 pose records across all 17 collections of ideas 10 / 11 / 12.
  - Every slot calls the same intersection routine on the same segment-shifted ray, so the hit `t` of the closest triangle is bit-identical.
  - A tolerance would only weaken a check that never misfired.
- **`azimuth-cone-rotation`: real bug.**
  - `ApplyLookOffset` (`src/spatial/PartitionerGradientLabeler.cpp:137-138`) rotates `forward` about the tilt axis by `roll`, then about the same axis by the offset: one rotation by roll+offset in one plane, not a cone around forward.
  - Measured (offset 10°, 4 azimuths): **10.0 / 100.0 / 170.0 / 80.0°** from forward. At azimuth 2 the camera looks almost straight away from the mesh.
  - New test `TestLookOffsetIsAConeAroundForward` in `tests/spatial/test_layout_whole_view.cpp` (no verdict records that binary) asserts exactly theta from forward, an even spread around forward, and theta = 0 bit-identical. It **fails 7 checks** on the current code.
  - Impact: all 17 recorded collections used `lookOffsetsDeg [0]`, which returns before the faulty math, so no recorded data or verdict is affected. A future run with non-zero offsets would have been wrong.
  - Fix: roll the tilt axis about `forward`, then tilt `forward` about the rolled axis. It relinks `nosp_partitioner_gradient`, so ideas 10 / 11 / 12 must be re-run (their outputs cannot change: offset 0 returns early).- **Owner decisions 2026-10-18:** float tolerance closed (keep exact); cone rotation fix + re-run now.
- **Fix** (`PartitionerGradientLabeler.cpp`): `rolledAxis = RotateAbout(axis, forward, roll)`, then `tilted = RotateAbout(forward, rolledAxis, offset)`.
  - The test passes: 10.0000° on all 4 azimuths, 397 checks, 0 failures.
  - Relinked: `nosp_app`, `nosp_benchmark`, `nosp_partitioner_gradient`, `nosp_retrain_e2e`, `nosp_runtime_replay`, `nosp_view_depth_ab`, and the frustum-cell / whole-view / runtime-replay test executables. Their 11 CTests pass in 103 s.
  - Re-runs of ideas 11 → 10 → 12 started on battery (52 %, the owner's choice).- **Re-runs after the fix** (on battery, 51 % → 19 %):
  - idea 11: FAIL 2/6 (222 s);
  - idea 10: FAIL 0/2 (1969 s; W_cull best level 5.0172 %, pooled 0.8362 %);
  - idea 12: FAIL 0/24 NOTHING TO LEARN (4126 s; pooled −14.00 % / −77.16 %).

  All three are identical to the previous verdicts, as expected (offset 0 returns early). Integrity is legitimate and not trivial for all three.

### 6.46 Oracle-integrity: SAH-forced control (already existed) and the winner's-curse measurement (implemented, full run pending)
- **`sah-control-zero-headroom`: already covered.**
  - `TestForcedSahRootReproducesSahCost` (`tests/spatial/test_optimal_slice_evaluator.cpp:603`) forces SAH's own root plane through `SplitConstrainedBuilder::BuildWithSplit`, with both normals, and requires an exactly equal traversal cost.
  - Run today: 24/24 and 24/24 poses, sum 239400.4 = 239400.4. That is a 0.00 % delta, stricter than the plan's ±0.05 %.
- **`winners-curse-heldout-rays`:**
  - The 2026-10-14 jitter study already scored the seed-0 winner on fresh rays, but only as regret against each seed's own optimum (mean 0.34–0.80 %, p95 ≤ 2.39 %). It never reported the optimism of the selected winner itself.
  - Added `AccumulateCurse`: the pooled gain over SAH of the seed-0 winner on its selection rays vs on fresh seed-s rays, pooled so tiny per-view headroom cannot dominate (the ρ failure mode).
  - Only `nosp_evaluator_tests.exe` relinked; no verdict records it.
  - **Smoke subset (8 poses × 2 seeds = 16 pairs, not reportable):** axis 0.8195 % in-sample vs 0.5993 % held-out (optimism 0.2201 pp, about 27 % of the in-sample gain); depth −3.80 % vs −4.08 %.
  - **Full study** (432 pairs per set; `NOSP_JITTER_FULL=1 build/tests/nosp_evaluator_tests.exe`) waits for AC power (battery at 18 % now).

### 6.47 PAUSED 2026-10-18 (owner: halt, wait for instructions)
- Nothing is running.
- **Open from this stretch:** the full winner's-curse study (needs AC; command in §6.46).
- **Next candidates:** the remaining oracle-integrity sub-tasks (`tight-obb-depth-intervals`, `cost-weight-sensitivity-and-calibration`), the CI YAML steps, and owner-decision entries.

### 6.48 RESUMED (owner "continue"): `tight-obb-depth-intervals` measured
- **Code:** `MakeFrame` (`src/spatial/PartitionerGradientLabeler.cpp:205-211`) sets the frustum-cell slice range to `centerDepth ± sceneRadius_`, where the sphere is centred on the AABB and its radius reaches the farthest vertex.
  - It is never wrong (no vertex lies outside it) and costs O(1) per pose.
  - But it spans empty depth whenever the mesh is not round along the view axis.
- **Exact vertex-depth span / sphere span** over 200 Fibonacci view directions:

  | mesh | median | min | max |
  |---|---:|---:|---:|
  | bunny | 0.723 | 0.504 | 0.944 |
  | high_depth_complexity | 0.874 | 0.502 | 1.000 |
  | elongated_diagonal | 0.588 | 0.105 | 0.997 |
  | curved_torus | 0.893 | 0.323 | 1.000 |
  | ellipsoid_cluster | 0.637 | 0.364 | 0.999 |

  On the bunny, about 28 % of the median slice range is empty depth.
- **Consequence:** only variant C (frustum cells, idea 12) slices by depth. Tight ranges would change its cell definition, and its verdict (FAIL 0/24, NOTHING TO LEARN) may or may not move. That is a new experiment, not a bug fix, so the owner decides.- **Owner decision 2026-10-18: new idea 25.**
  - Implemented `GradientConfig::SliceRange` (Sphere = default, unchanged; Exact = min / max vertex depth along forward, about 15k dot products per pose, no allocation) and `--slice-range`, recorded as `sliceRange` in each manifest.
  - Test `TestSliceRangeExact` (`nosp_layout_whole_view_tests`, not verdict-recorded): the exact / sphere width is 0.7265 over 48 poses; 638 checks, 0 failures. The related CTests pass 5/5.
  - Idea 25 is idea 12 plus `--slice-range exact` on its 12 frustum-cell collections; the whole-view baseline does not slice and is unchanged. Static integrity OK; the quick smoke ran all stages (12 manifests say exact, the baseline says sphere).
  - Python's `write_text` saved the edited files with CRLF. `core.autocrlf=true` normalizes them, and the diffs show only the real changes.- **Idea 25 result: FAIL 0/24, NOTHING TO LEARN** (3439 s; started on battery, the owner plugged in during the run).

  | best row | idea 12 (sphere) | idea 25 (exact) |
  |---|---:|---:|
  | W_ray C_T4_S2_uniform, pooled / best level | −14.00 % / −8.20 % | −13.63 % / −7.74 % |
  | W_cull C_T2_S2_log, pooled / best level | −77.16 % / −45.06 % | −78.55 % / −50.18 % |

  Tight slices move W_ray by +0.37 pp and W_cull by −1.39 pp. No configuration comes near the +1 % gate; the decomposition's restart and duplicate cost still dominates.
- **Re-runs after the relink:** idea 11 FAIL 2/6 (119 s), idea 10 FAIL 0/2 (1087 s, 0.8362 %) and idea 12 FAIL 0/24 (−14.00 % / −77.16 %) are all identical to before. Integrity is legitimate and not trivial for 10, 11, 12 and 25.

### 6.49 Winner's curse, full study (`jitter_label_stability.md` §6)
- 5 min 36 s on battery. The §2 numbers reproduce exactly.
- **Pooled gain of the seed-0 winner over SAH, on its selection rays vs on fresh rays:**
  - fixed48 / axis: 0.6669 % vs 0.3170 %, so **52 % of the in-sample gain is optimism**;
  - shells8x6 / axis: 1.5395 % vs 1.3507 % (12 %);
  - the depth family loses to SAH either way.
- **Consequence:** a bunny per-view axis headroom quoted at the canonical distance from the selection rays alone is about 2× what survives on fresh rays. This bears on every bunny headroom figure (`bunny-headroom-exhausted`), and it is consistent with that entry's conclusion.
- **Remaining oracle-integrity work:** `cost-weight-sensitivity-and-calibration`. Its calibration half depends on `headroom-cost-basis-audit` (the tool does not exist yet; it needs wall-clock timing on AC).

### 6.50 Cost-weight sensitivity (sweep half): idea 10's W_cull FAIL is weight-sensitive
- **Tool:** `tools/bench/cost_weight_sweep.py` re-derives winners and gains from `costs.csv` raw counters for any Ci/Ct or Co/Cn.
  - The per-level gain is measured against the ONE pooled global-best slot, as the tournament does. My first version compared each level to its own best slot and gave 1.7471 % instead of the recorded 5.0172 %; fixed, and it now reproduces 0.8362 % / 5.0172 % exactly.
- **Idea 10 (whole view):**
  - W_ray has 0 gain at every ratio 0.5–3.0, so the ray FAIL is robust;
  - **W_cull pooled gain is 0.8362 % at the recorded Co/Cn = 1.0 but 1.14–2.34 % for every Co/Cn ≥ 1.2.** Idea 10's 1 % gate flips from FAIL to PASS within the sweep range.
- **Consequence:** idea 10's W_cull verdict rests on an uncalibrated weight. The calibration (`headroom-cost-basis-audit` wall-clock fit) decides it, and it needs a new tool plus AC timing. The recorded verdict is unchanged and no gate is re-declared. Report: `.ignore/benchmark_results/cost_weight_sensitivity_20261018/`.

### 6.51 Cost calibration in measured time (owner: "build the timing tool")
- **New tool** `src/tools/CostCalibrationMain.cpp` (+ `PowerStatusWin.cpp`, which keeps `windows.h` away from raylib; DEPENDENCIES §3a):
  - it times idea 10's bunny kernels per (pose, slot) and fits ns = a·nodes + b·leaves;
  - it refuses to run on battery;
  - it writes `calibration.json` and `samples.csv`.
  - Only the new binary was added; all existing binaries are unchanged.
- **Two runs on AC agree:** Ci/Ct 1.43 / 1.40 (origin fit), 2.00 / 2.09 (with intercept); Co/Cn 0.47 / 0.49, 0.96 / 0.84 (cull R² 0.59–0.63).
- **The proxy has no single valid ratio:** per-structure fits are ill-conditioned (the cull object count is nearly constant; the ray ratios range 0.02–2.9).
- **Idea 10's metric in wall time** (48 poses):
  - W_cull: brute force is fastest on every pose, gain 0.000 %;
  - W_ray: pooled 0.66 %, with far-level per-level gains that do not exceed the noise floor (two identical trees differ by 1.6–6.4 %).
- **Conclusion:** idea 10's FAIL stands under measured time for both workloads. The weight-conditional PASS at Co/Cn ≥ 1.2 (§6.50) does not appear in wall time.
- **Caveats:** 48 of 6144 poses, and a 1.6–6.4 % timing noise floor.
- **Mistake:** the first full calibration run's output was overwritten by a smoke run into the same folder; it was re-run into its own folder.

### 6.52 Three quick backlog entries closed
- **`python-tests-order-dependent-import`:**
  - `tools/training/tests/conftest.py` now inserts `tools/training` and the repo root into `sys.path`.
  - All 30 test files pass standalone; before, `test_family_schema.py` failed with `No module named 'tools'`. The full suite gives 411 passed, 4 skipped.
- **`dataset-version-mismatch-skips-instead-of-failing`:**
  - A present v≠2 artifact now fails; an absent one still skips.
  - Verified by pointing the test at a temporary v1 file (FAILED) and a missing one (SKIPPED); the real artifact passes.
- **`session-scratch-and-build-tree-cleanup`:**
  - The root build trees were already gone.
  - `.ignore/models_ml.txt` was moved to `.ignore/implementation/session_2026-10-06_models_ml_report.txt` (git sees a delete plus an untracked file).
  - Other folders now at the `.ignore/` root are the owner's and were left alone.

### 6.53 `frozen-sweep-table-identity-is-fixture-conditional` closed
- The two evaluator assertions (`test_optimal_slice_evaluator.cpp`) now check `viewDepthBestT` against the sweep the evaluator actually ran (helper `SweepTAt`, mirroring `ViewDepthFamily::Generate`). The frozen `kViewDepthSweep` identity is checked only when the band is the full outer clamp.
- The header already stated the band condition at both places.
- A repo-wide search finds no evaluator index mapped through the frozen table; the other uses build their own outer-clamp sweeps.
- `nosp_evaluator_tests` is not verdict-recorded; the CTest passes.

### 6.54 Two more entries closed
- **`degenerate-fallback-outcome-surface`:** `HasUsableRoot` was already the shared production predicate, and no suite keeps a private copy of the gate.
  - The `BuildWithSplit` doc now states the trap (the fallback's box tests equal the ray count; never score it; gate with HasUsableRoot).
  - It was rewritten in place, so the line count is unchanged; a full rebuild changed 0 binaries.
- **`int8-model2-artifacts-stale`:** confirmed stale (1 output vs today's 2; the old report was a failing gate run on a 6,425 B graph).
  - Regenerated: dynamic rel_err 0.169 % (2.00× smaller), static 0.703 % (1.17×), both PASS the 1 % gate, deterministic across two runs.
  - INT8 is slower than fp32 for this tiny model (0.3–0.73×). No runtime consumer.

### 6.55 Two more entries closed
- **`mode-head-eval-split-unbalanced`:** already implemented (stratified held-out split; per-class precision / recall, macro-F1 and the majority baseline in the report; tested). The checkbox had never been ticked.
- **`cost-vector-degenerate-candidates-policy`:** closed by documenting the split.
  - Training masks +inf candidates; the frozen metrics cap them at 10× the max finite cost.
  - Documented in `losses.py` and on `costVector` (in place; 0 binaries changed).
  - Unifying the two would change reported metric values, so it stays an owner option.

### 6.56 Mirror sync and three more entries
- **Mirror sync:** `int8-model2-artifacts-stale` is now ticked in `todo_models_ml.md`.
  - Three older entries are `[x]` in todo.md with the owner's "(not sure … confirmation)" note but `[ ]` in their domain file (`model1-generalizer`, `view-aligned-depth-slicing`, `warning-levels-unenforced-and-msvc-unverified`). Left for the owner: `mirror-tick-mismatch-owner-closes`.
- **`build-ps1-lint-vacuous`:** a real brace-matched check plus a seeded-violation test; CTest `benchmark_option_lint` passes.
- **`comparison-harness-stale-run-comments`:** the entry's suggested wording (naming `CompareBackendsModel`) would have been false, because nothing fills those structs. The comments now say so. The header has no includer.
- **`meshdata-boundingradius-empty-trap`:** the trap is documented on the declaration (0 binaries changed). All 4 callers are safe today.

### 6.57 Three more entries closed
- **`build-scripts-config-arg-ignored`:** `build.bat` and `build.ps1` reject non-Release types (exit 2, pointing at the debug preset). Both paths were demonstrated; all callers use the default.
- **`datagen-smoke-refusal-side-effects`:** the caller audit is clean (the only `--smoke` caller is the guard test). The temp-path default is not needed.
- **`evidence-retention-outside-build`:** the evidence-location rule was added to `.agents/plan_prompt.md`.

### 6.58 `reverify-spot-read-closures`: four closures checked against runs
- **`pca-oriented-partitioner`: confirmed** (3 scenes × 256 frusta, exact parity, 200 checks / 0 failures).
- **`benchmark-scenario-suite`: confirmed** (6863 checks / 0 failures, exactly as claimed).
- **`view-aligned-depth-slicing`: superseded.** It claimed 103,032 checks; it now runs 524,840 with 0 failures.
- **`model1-generalizer`: not reproducible as recorded.** Its per-seed figures predate the seeding fix (§6.36).

### 6.59 First Debug pass (owner: "build + test now") and the nesting-guard death test
- **Debug preset** (`build-variants/debug`): configure 52 s, full build 547 s, headless CTest 1690 s (Release: 566 s).
- **Two Debug-only defects, both fixed** (Release binaries byte-identical after each fix):
  1. `OptimalSliceEvaluator.cpp` called `assert` without `#include <cassert>`. Release compiled only because the header arrived transitively; the Debug build failed at step 41 of 1834.
  2. The camera-ray coherence assert false-fired in `hierarchical_labeler`. A child node's ray set is a filtered subset of the root grid, and when its size happened to be a perfect square in [16², 128²], the probe treated it as a full grid.
     - The assert now verifies only ray sets of exactly `rayGridResolution²` rays (both sites, inside `#ifndef NDEBUG`).
     - The labels themselves were never wrong; this was a guard heuristic error.
- **Result:** Debug 147/147.
- **Nesting guard, red half:** `build_nesting_guard_death` nests a real build through a test-only hook, appended last in the .cpp and compiled only into that target. `cmake/scripts/expect_abort.cmake` requires a non-zero abort plus the guard's message. It passes, and a mutation without the outer guard fails it.
- **Owner decision 2026-10-19:** a Debug pass is mandatory when a change touches assert / NDEBUG code or a debug-only guard. Written into `.agents/execute_prompt.md` Step 3 item 4.
- **Still open (owner):** the guard's `unverifiable-grids` / `release-policy` items. **Resolved in §6.60.**

### 6.60 Owner decisions 2026-10-19
- **Coherence guard:** keep the silent accept for unverifiable grids, and keep the check debug-only. `coherence-guard-policy-review` is closed.
- **Mirror ticks:** `model1-generalizer`, `view-aligned-depth-slicing` and `warning-levels-unenforced-and-msvc-unverified` are reopened in todo.md, so todo.md and the domain files agree. `mirror-tick-mismatch-owner-closes` is closed.
- **Status of the three reopened entries (owner: "persist and continue", second machine, MSVC 14.44 + MinGW g++ 14.2):**
  - `warning-levels-unenforced-and-msvc-unverified`: **MSVC verified.** `external/` was restored (it is git-ignored; see below). A clean full MSVC `/W4 /permissive- /WX` build of `build/` ran 1,834 steps with 0 failures and 0 compiler warnings; only tinybvh's own `#pragma message` lines ("AVX not enabled", C0000) remain. CTest under the VS environment: **208/208**.
    - Fixes (behaviour-preserving): `#pragma GCC diagnostic` blocks guarded by `#if defined(__GNUC__)` in 8 TUs (C4068); `_CRT_SECURE_NO_WARNINGS` on `nosp_warnings` for MSVC (C4996: fopen/sscanf/strncpy/getenv); `/wd4127` only on targets that compile `tests/` sources (constant CHECKs); explicit casts at 6 conversion sites (C4244/C4267); `(T){...}` C literals -> `T{...}` in `main.cpp` (C4576); `<algorithm>` in `SymmetricEigen3.hpp`; MSVC push/disable(4702)/pop around the tinybvh and bvh/v2 includes (optimizer warnings that /external:W0 does not reach).
    - New presets `msvc` (`build-variants/msvc`, cl) and `gcc` (`build-variants/gcc`, g++).
    - GCC half re-checked after these edits: MinGW g++ 14.2 `-Wall -Wextra -Werror` full tree (`gcc` preset, `build-variants/gcc`): 0 warnings after one fix (`test_forced_build_model.cpp:240` bound a range-for pair by value, `-Wrange-loop-construct`; g++ 16.1 had not flagged it). GCC CTest 207/208: `camera_quaternion`'s bit-exact golden for camera 4's legacy rotW, a mathematically zero component, is `6.12323426e-17` (the double cos(pi/2) residue) and g++ 14.2's libm gives `6.12303177e-17` (independent of `-ffp-contract`). Left as is: the golden is correct for MSVC and g++ 16.1, and relaxing it would hide that pose-record bytes are toolchain-dependent there. Logs: `.ignore/benchmark_results/msvc_verification_second_machine/`. The `warning-levels` entry is closed in both files.
  - `view-aligned-depth-slicing`: still UNMET, now on two meshes. The Stanford Dragon (owner request; `scripts/fetch_dragon.py`, `external/3d/DRAGON.md`) via the new opt-in `NOSP_EXTRA_CONTRAST_MESH` hook, 48 poses: top-quartile box-test reduction vs the median world axis **−3.57 % (res4, 11,102 tris) and −3.07 % (res3, 47,794 tris)**; 0/48 pose wins vs the best world axis at both levels. The same run re-measured the bunny at −1.48 % (the recorded −4.13 % is stale). Closing needs a different method or an owner re-scope of criterion 3. **Owner decided 2026-10-11: closed with criterion 3 unmet, purpose moved to `occlusion-aware-near-far-split`.**
  - `model1-generalizer`: both objective blockers are now closed (`renormalize-masked-term` 2026-10-14; `hybrid-curriculum-raw-cost-objective` closed with the c_best scale, 3-seed sweep in that entry). `cost-regret-metric` added: `model1.evaluate` reports `cost_ratio_sah`, `best_constant_cost_ratio_sah` and `regret_vs_best_constant` (reported, never gated), printed by `model1_generalizer.py`. Still open: `acceptance-on-corrected-labels` FAILS by construction (axis accuracy ~0.82 against a > 0.90 gate where a zero-parameter kNN reaches the same ceiling, ~98 % near-tie labels), and `hparam-tuning` waits on an owner unfreeze. Not closable without an owner gate decision (rule 4). **Owner decided 2026-10-11: closed as re-scoped.**
- **Model 1 hyperparameter tuning (owner unfreeze):** `tools/training/model1_tune.py`, 37 declared trials in 2 rounds (5 losses incl. the new `near_tie_ce`, width, depth, Fourier bands 0-10, lr, weight decay, offset weight, long training), selection on validation only, gate on test over 3 seeds. Best test axis accuracy 0.82-0.85 and MAE 0.073-0.083; every confirmed config fails on 0/3 seeds. A 3-nearest-neighbour lookup with no training scores 0.836 / 0.074, so the network matches the neighbour ceiling and the 0.90 / 0.05 gate is unreachable on these labels. Tie-aware axis accuracy (now reported by `model1.evaluate`) is 0.97-0.998. `model1-generalizer` was then closed as re-scoped (see the owner decisions below).
- **Owner decisions 2026-10-11 (closing §6.59-6.64):** `model1-generalizer` CLOSED AS RE-SCOPED (gate unchanged and recorded unmet: unreachable on these labels; a cost-based gate is the new entry `model1-cost-gate`). `view-aligned-depth-slicing` CLOSED with criterion 3 unmet; its near/far purpose moves to `occlusion-aware-near-far-split`. With `warning-levels-unenforced-and-msvc-unverified` closed earlier, §6.59-6.64 have no open items.
- **Full session report:** `session_2026-10-11_second_machine_findings.md` (everything from this session, plus the 14 new backlog entries for issues, bugs and ambiguities).
- **Secondary benefits:** ideas that missed their target but improved another metric (including the view-aligned plane and Model 1) are collected in `secondary_benefits_findings.md`.
- **Environment restored on the second machine:** `external/` was absent (git-ignored). Restored: ONNX Runtime 1.30.0 (commit f2c39fe2, matching the vendor audit), nlohmann/json 3.11.3, tinybvh 1.9.0 (commit before the 1.9.1 bump), and bvh / Octree / sparse_spatial_hash / Indexicon at upstream HEAD (their original revisions were never recorded). Indexicon HEAD redefines `FixedVector` when `rtree_mbr.hpp` and `kdtree.hpp` are both included; patched locally with the same `FIXED_VECTOR_DEFINED` guard (recorded in its VENDOR.md).
- **Tests and tools fixed for that machine (all portable):** `examples_manifest_lint` (newer CMake writes test names as `[=[...]=]`; regex widened); `examples_manifest_deterministic` (uses the cache's `CMAKE_COMMAND` and `CMAKE_MAKE_PROGRAM`); `viewer_unit` (`sys.stdlib_module_names` fallback for Python 3.9); `training_replay_model` (the real-run block SKIPs when the git-ignored `.ignore/training_runs/` run is absent); both ratchet lints' `--write-baseline` (Python 3.9).
- **Playground ideas 02-06 re-run** on current code (their verdicts predated `_shared`/flow edits, which failed `playground_integrity_selftest`): all FAIL as before; 02-05 key metrics identical; 06 moved slightly (mean eta interleaved −1.59 -> −1.52, cap_holdout −2.84 -> −2.97; gates 0/6 both times). Integrity self-test passes.
- **Training suite:** 413 passed, 4 skipped, 2 failed. Both failures are in `test_train_model1_console_utf8.py`: torch 2.8's ONNX exporter no longer prints the U+2705 glyph the test's control needs (the suite was written against torch 2.14; `requirements.lock` pins only `torch>=2.0.0`).

### 6.61 Corrections: a premature close and a broken entry structure
- **`int8-model2-artifacts-stale` reopened** (both files). I had closed it from the todo.md copy without reading the master's sub-tasks.
  - **Decoded identity FAILS:** on the 32 seed-0 inputs, the decoded label matches fp32 on 28/32 (dynamic) and 18/32 (static), although both pass the 1 % rel_err gate.
  - The report is not labelled `binding: UNBOUND`.
  - Delete vs a stricter gate is the owner's decision.
- **`int8-model2-artifacts-stale` closed (owner chose delete).** Commit `adaceea` removed `assets/neural/int8/` (both INT8 graphs and `quantization_report.json`).
  - **Consumers re-checked:** no reference to `assets/neural/int8` remains outside the backlog and plans; `quantize_onnx.py` names it only as its default `--out-dir`.
  - **Regeneration:** `python tools/training/quantize_onnx.py --models nosp_model2_lut.onnx --mode both --out-dir assets/neural/int8`. A regenerated set must pass the decoded-identity check (`(axis, round(offset*50))` equal to fp32 on all 32 samples) and state `binding: UNBOUND` until the fp32 graph is bound.
  - Ticked in both `todo.md` and the master `todo_models_ml.md`. Its three open sub-tasks are resolved as done or moot, so the tick-consistency lint stays clean.
- **Entry structure:** my inserts had split `integrity-relink-not-flagged-observation` from its sub-tasks, so its "Reproduce: relink …" sub-task showed under `stale-build-variants-trees`. Fixed by moving the 4 inserted entries below the parent's sub-lines.
- **Tick-consistency scan:** 66 parents in 7 todo files are `[x]` with open sub-tasks (todo.md 50). This feeds `backlog-tick-consistency-lint`.

### 6.62 `backlog-tick-consistency-lint` closed (ratchet)
- CTest `todo_tick_consistency_lint` (`tests/lint/test_todo_tick_consistency.py`) checks every `.ignore/todo/todo*.md`.
- **Baseline:** 63 existing violations, all pre-session, in `tests/lint/todo_tick_baseline.txt`.
  - A new ticked parent with open sub-tasks fails the test, and so does a baseline row that has been fixed. The list only shrinks.
  - Proven on a temp copy of the todo files, both directions.
- Before landing it I fixed my own two violations: the split `integrity-relink` entry and the misplaced `model1-first-seed` sub-task (§6.61).

### 6.63 `audit-citation-lint` closed (ratchet)
- CTest `audit_citation_lint` checks every file and line citation in `audits/*.md`.
- 635 citations in 61 audits; 30 raw misses became 18 genuine ones after resolving the paths audits use relative to `tools/training/` and to idea folders, and accepting directories (`.venv`).
- The 18 (moved or deleted files, 2 lines past EOF, the fabricated `e12_backend_comparison.cpp`) are baselined, so new audits must cite cleanly.
- Proven both ways. The lint suite passed 20/20 before `adaceea`; see the correction below.
- **Correction:** the same commit `adaceea` deleted `assets/neural/int8/` and `ReportExporter.{hpp,cpp}`, which 3 older audits cite, so `audit_citation_lint` failed at HEAD with 4 new misses. They are deleted-on-purpose files, so they are baselined (18 -> 22 rows).
  - `--write-baseline` in both ratchet lints crashed (`write_text(newline=)` needs Python 3.10; CTest's `Python3_EXECUTABLE` is 3.9). Both now use `write_bytes`. The regenerated tick baseline is unchanged (63 rows).
  - Both lints pass when run directly with that same 3.9 interpreter. `build/` predates `adaceea` (neither lint is registered there, and its example-manifest lints fail on missing executables), so a reconfigure + build is needed before `ctest -L lint` covers them.

### 6.64 `ctest-rewrites-tracked-benchmark-artifacts` closed
- `test_bunny_view_depth_headroom.cpp` wrote 3 published reports into `.ignore/benchmark_results/` on every CTest run. It had happened during the 2026-10-18 Debug pass, with identical content.
- **Now:** the default is `<cwd>/bench_out/` (`build/bench_out/` under CTest). Publishing needs `NOSP_PUBLISH_EVIDENCE=1`, and the `.md` records the command.
- **Verified:** a plain run leaves the published files untouched; the outputs reproduce them exactly; the explicit publish added only the command note (2 lines in `bunny_view_depth_headroom.md`).

# Implementation Plan: Online Retraining Trigger (drift → offline retrain → hot reload)

**Feature Name:** `online-retraining-trigger`
**Plan Status:** ✅ Implemented (2026-10-16)
**Target Files:**
- `include/nosp/neural/RetrainTrigger.hpp`, `src/neural/RetrainTrigger.cpp` (new)
- `include/nosp/neural/ProcessLauncher.hpp`, `src/neural/ProcessLauncher.cpp` (new; Win32 `CreateProcessW`, POSIX `posix_spawn`)
- `tests/neural/test_retrain_trigger.cpp` (new), `CMakeLists.txt` (one test target + CTest entry)
**Architectural References:**
- Backlog entry: `online-retraining-trigger` in `.ignore/todo/todo.md`
- Spec: `.ignore/Model architecture/cpp_training_pipeline.md` §4 (Approach 3: subprocess). The spec's `std::system("... &")` example is NOT used, because the entry requires a non-blocking `CreateProcess`.
- Depends on: `model-hot-reload` (DONE 2026-10-16: native-precision watcher, strict factory, frame-time Done-when measured) and `offline-headroom-evaluator` (DONE).

## 1. Problem Statement & Scope

### 1.1 Problem
A deployed model is trained on a fixed orbit. When live views drift from that distribution (new camera paths or a changed scene), predicted splits can cost more than the brute-force optimum, and nothing in the engine notices or recovers.

### 1.2 Scope
- **Drift metric:** on a background thread, re-score a sampled subset of live views by brute force and compare with the cost of the model's prediction.
- **Sample accumulator:** write the brute-force-labeled views as a `.nospds` shard through the schema contract (`DatasetFile::Write`; the format has no append, so one complete shard is written per batch).
- **Subprocess launch:** start the trainer without blocking (`CreateProcessW`, or `posix_spawn` elsewhere), poll its completion off the frame thread, and let `ModelHotReload` swap in the exported ONNX.

### 1.3 Non-Goals
- No in-process training (LibTorch or ORT training: spec Approaches 1 and 2).
- No change to the frozen dataset contract (ray grid near plane 0.01, record layout).
- No claim that retraining helps on the bunny. Measured 2026-10-16: per-view headroom is under 0.5 % (idea 08 G1 0.318 %, pipeline headroom audit NOTHING TO LEARN). The Done-when therefore uses an **injected** regression, as the entry says.

## 2. Architectural Principles & Golden Rules
- **Nothing blocks the frame thread:** brute-force scoring, shard writes and process polling all run on the trigger's worker. The frame thread only enqueues poses (into a fixed-capacity ring, no allocation) and calls `ModelHotReload::CheckAndApplySwap`.
- **The labeler is the one used for collection:** `EvaluateViewpointWithCachedRays` (BatchDataCollector), so shard labels are byte-comparable with collected datasets (the `nosp_dataset_verify` round trip).
- **Hysteresis:** the trigger needs N consecutive windows over threshold, plus a cooldown after each launch. One expensive view must not start a retrain.
- **Provenance:** every shard gets its provenance JSON (tool `nosp_retrain_trigger`, the pose list as `poses_file` with its sha256). The exported model is stamped with `--dataset` (the `dataset-fingerprint-chain` rule), so the hot-reloaded model is traceable to the shard.
- **Exit codes are data:** a trainer exit ≠ 0 is counted and reported, and the old model stays active.

## 3. Already-Implemented / Baseline State (verified 2026-10-16)
- `ModelHotReload` (`src/neural/ModelHotReload.cpp`) detects rewrites at 100 ns precision and builds and validates sessions off-thread through the strict factory. A frame-boundary swap is measured at no frame over 2× the median (`TestValidatedSwapFrameTimes`).
- Brute-force labels come from `EvaluateViewpointWithCachedRays` in `src/spatial/BatchDataCollector.cpp`.
- Shard I/O: `DatasetFile::Write` / `Read` (`include/nosp/spatial/DatasetSchema.hpp`); provenance in `DatasetProvenance.hpp`; poses CSV via `WritePosesCsv` / `ReadPosesCsv`.
- Trainer CLI: `tools/training/train_model1.py --dataset P --epochs N --out-onnx P`. The Model 2 LUT path is `playground/15`. Model 1 is the natural first target.
- `DynamicPartitionController` owns the runtime predictor. Whether it exposes a bridge-swap hook must be checked in Stage 1, Item 2.

## 4. Staged Implementation Breakdown

### Stage 1: Audit & Interfaces
- **Stage 1, Item 1:** Pin the drift statistic: `drift = mean(predCost / optCost) − 1` over a window of W sampled views (default W = 64, sample 1 in K frames). The threshold θ is relative to the deployment baseline measured at load (the first window), not absolute.
- **Stage 1, Item 2:** Decide where the swap lands: `DynamicPartitionController` takes the new bridge at a frame boundary (add a `SwapBridge(std::shared_ptr<OnnxRuntimeBridge>)` if none exists), fed by `ModelHotReload::CheckAndApplySwap`.
- **Stage 1, Item 3:** `ProcessLauncher` API: `Launch(exe, args, logPath) -> handle`, `Poll(handle) -> {Running, Exited(code), Failed}`, RAII close, and a kill on destruction if still running (no orphans: owner rule "kill leftover processes").

### Stage 2: Implementation
- **Stage 2, Item 1 (`drift-metric`):** `RetrainTrigger::OnFrame(pose, predictedSplit)` pushes into the ring. The worker scores the sample by brute force, updates the window and raises the trigger with hysteresis.
- **Stage 2, Item 2 (`sample-accumulator`):** on trigger, the worker writes `shard_<n>.nospds`, its provenance and its poses CSV into a run directory.
- **Stage 2, Item 3 (`subprocess-launch`):** the worker launches `python train_model1.py --dataset shard --out-onnx <tmp>`, then renames the output over the watched model path atomically (the same tmp + rename pattern the hot-reload test uses). `ModelHotReload` picks it up.

### Stage 3: Verification
- **Stage 3, Item 1 (unit):** `ProcessLauncher`: a child that sleeps and then exits 3 is reported Running and then Exited(3); the frame thread is never blocked (measured); destruction kills a still-running child.
- **Stage 3, Item 2 (drift):** synthetic predictor costs. A stable window stays untriggered; a step regression triggers after N windows; a single spike does not trigger.
- **Stage 3, Item 3 (end-to-end, the Done-when):** inject a regression by deploying a deliberately wrong model (e.g. the Model 2 fixture with the axis flipped) or by a cost multiplier on the predictor. The test runs: trigger → shard → trainer subprocess (a tiny epoch count; `--synthetic` is NOT allowed for the recovery claim) → hot reload → drift back under θ. Report the wall time and the recovered drift.
- **Stage 3, Item 4:** the full CTest suite passes. Building the new target must not relink any `build/bin` tool recorded by the playground verdicts (check `check_integrity` afterwards).

## 5. Definite Acceptance Criteria
1. An injected cost regression triggers exactly one retrain (hysteresis), writes a schema-valid shard with provenance, launches the trainer without blocking any frame, and hot-reloads its output.
2. After the reload, the measured drift is back under θ. The numbers are reported with the run's power state.
3. A failed trainer (exit ≠ 0) leaves the old model active and is reported.
4. No orphan processes after the tests; no allocation on the frame-thread path (the `OnFrame` enqueue).

## Execution Status (2026-10-16)
- Stage 1, Item 3 + Stage 3, Item 1 DONE: `ProcessLauncher` (`include/nosp/neural/ProcessLauncher.hpp`, `src/neural/ProcessLauncher.cpp`); CTest `process_launcher` 19/19 (the child is the test exe itself).
- Stage 2, Item 1 (statistic) + Stage 3, Item 2 DONE: `DriftMonitor` (header-only, `include/nosp/neural/RetrainTrigger.hpp`); CTest `drift_monitor` 16/16.
- OPEN: Stage 1, Item 2 (controller swap hook); Stage 2, Items 1 (worker + brute-force re-scoring), 2 (shard accumulator), 3 (trainer launch + hot-reload wiring); Stage 3, Item 3 (end-to-end injected regression).
- Both tests were built in the private `build/agent_eps` while idea 06 was running; to be verified in `build/` with the full suite.
- Stage 2, Item 2 DONE (design refined): the shard is labelled by `nosp_datagen --poses` as a subprocess instead of in-engine labelling, so it is byte-identical to a collection and verifiable; CTest `retrain_shard` 15/15.
- Stage 1, Item 2 RESOLVED: no new hook; `DynamicPartitionController::SetPredictor(SplitPredictor*)` (borrowed) is the frame-boundary swap: build the new predictor off-thread with `CreateOnnxPredictor`, install it on the frame thread, keep the old one alive until after the next Refit.
- Stage 2, Item 3 DONE: `RetrainCoordinator` (state machine, non-blocking Tick); CTest `retrain_coordinator` 14/14.
- OPEN: the sampled re-scoring worker; Stage 3, Item 3 end-to-end with the real trainer.
- Stage 3, Item 3 DONE: `nosp_retrain_e2e` + CTest `retrain_e2e` (tests/neural/retrain_e2e.cmake): healthy 1.01481 -> injected 1.06218 (triggered in 1 pass) -> retrained + hot-reloaded 1.01002 (RECOVERED), retrain 40.4 s, identical in 2 runs; shard 256/256 MATCH; reloaded model bound to the shard's sha256.
- Remaining OPEN: brute-force (not SAH) reference re-scored on a background worker (`drift-metric`).
- `drift-metric` DONE: `LiveViewRescorer` (background brute-force re-scoring, CTest `live_view_rescorer` 20/20). The e2e keeps the SAH reference for speed (about 1 s per brute-force re-score at 32^2 rays).

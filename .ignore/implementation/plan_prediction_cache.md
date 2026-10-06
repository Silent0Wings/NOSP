# Implementation Plan: Prediction Cache Wiring (Dirty-Check + Quantized Pose Memoization)

**Feature Name:** `prediction-cache`
**Plan Status:** 🟡 Planned
**Target Files:**
- `include/nosp/neural/PredictionCache.hpp`, `src/neural/PredictionCache.cpp` (implemented; contract expected to hold)
- `include/nosp/neural/DynamicPartitionController.hpp`, `src/neural/DynamicPartitionController.cpp` (wiring site)
- `include/nosp/render/TelemetryOverlayHUD.hpp`, `src/render/TelemetryOverlayHUD.cpp` (hit-rate display)
- `include/nosp/benchmark/MetricsCollector.hpp`, `src/benchmark/BenchmarkMain.cpp` (hit-rate counter)
- `tests/neural/test_prediction_cache.cpp`, `tests/neural/test_dynamic_partition_controller.cpp`
**Architectural References:**
- Backlog entry: `prediction-cache` in `.ignore/todo/todo.md`
- `.agents/AGENTS.md` §C++20 & Raylib Code Quality Standards — zero-allocation in per-frame update/query loops

## 1. Problem Statement & Scope

### 1.1 Problem
`DynamicPartitionController::Refit` runs the full encode → `SplitPredictor::Predict` → forced-root build sequence on every call, so a stationary camera keeps paying inference cost. A complete, unit-tested cache already exists — `PredictionCache` provides the camera dirty-check (`IsCameraDirty`, defaults 0.05·R position / 2.5° angle) and a fixed-capacity 128-slot open-addressing memo keyed on the quantized pose, plus `CacheTelemetry` with `GetHitRate()` — but a repository-wide grep shows nothing outside its own translation unit and its test consumes it. The cache's three sub-tasks (`camera-dirty-check`, `quantized-pose-memo`, `hit-rate-telemetry`) therefore reduce to wiring, exposure, and proof.

### 1.2 Scope
- Gate inference inside the controller's Refit path on the dirty-check and the memo lookup.
- Publish hit/miss counters through `ControllerStats`, the telemetry HUD, and the benchmark counters.
- Prove the Done-when with a counting stub predictor.

### 1.3 Non-Goals
- No change to the public `ShouldRefit` advisory contract or the SAH fallback failure policy of `Refit`.
- No new eviction policy beyond the existing fixed 128-slot table; no heap allocation added anywhere in the hot path.
- No ONNX Runtime or `PoseTensorEncoder` changes; no `interactive-app-shell` work.

## 2. Architectural Principles & Golden Rules
- **Zero-allocation hot path:** the cache is a `std::array` of 128 entries; `Lookup`/`Insert` must never allocate (AGENTS.md per-frame rule).
- **One gate, one owner:** the inference gate lives inside `DynamicPartitionController::Refit` so even unconditional callers (e.g. `src/neural/NeuralRuntimeDemo.cpp`) get skipping for free.
- **Failure policy preserved:** a cache miss falls through to the existing encode → predict → sanitize → SAH-fallback chain unchanged.
- **Telemetry counts are cheap:** counters are plain integers on `ControllerStats`; no formatting or allocation per frame.
- **Thresholds documented, not re-invented:** the cache's 0.05·R / 2.5° defaults are the entry's contract; `Config::maxPositionDelta` (0.25) and `Config::maxDirectionAngleDeg` (3.0) keep serving `ShouldRefit` — the relationship is documented, not merged.

## 3. Already-Implemented / Baseline State
- `include/nosp/neural/PredictionCache.hpp` exists: `QuantizationConfig` (positionVoxelSize 0.05, angularStepDeg 2.5), `CacheTelemetry` with `GetHitRate()`, `kCapacity = 128`, `ComputeHashKey`, `Lookup`, `Insert`, `IsCameraDirty`, `UpdateLastCamera`; `src/neural/PredictionCache.cpp` implements all of it.
- `tests/neural/test_prediction_cache.cpp` exercises hash/lookup/dirty-check behavior (own unit suite, green).
- `src/neural/DynamicPartitionController.cpp` performs `RunInferenceZeroAllocation` at lines 545 and 672; `ControllerStats` already carries `lastInferenceLatencyMs` and `rejectedPredictionCount`, but no cache fields.
- `DynamicPartitionController::ShouldRefit` (dirty advisory, `DynamicPartitionController.hpp:215`) exists but callers may invoke `Refit` directly; it does not gate inference.
- `include/nosp/neural/OnnxRuntimeBridge.hpp` exposes `GetInferenceCount()` — an independent way to observe inference totals.
- `src/render/TelemetryOverlayHUD.cpp` renders `neuralInferenceLatencyUs` but has no cache field; `MetricsCollector` records latency but no hit-rate counter.

## 4. Staged Implementation Breakdown

### Stage 1: Contract & Data Plumbing
- **Stage 1, Item 1:** Add a `PredictionCache` member to `DynamicPartitionController` (constructed with `sceneRadius` bound to `Config::bounds` radius so 0.05·R is scene-relative); document in the header how the cache gate relates to `ShouldRefit` (advisory refit gate vs. inference gate).
- **Stage 1, Item 2:** Extend `ControllerStats` with `cacheHits`, `cacheMisses`, `cacheSkippedPredictions` (plain counters, default 0), documented beside `lastInferenceLatencyMs`.
- **Stage 1, Item 3:** Record the baseline: current `Refit`-per-frame inference count on a static camera in `NeuralRuntimeDemo` (via `GetInferenceCount()`), for before/after comparison.

### Stage 2: Gating & Telemetry
- **Stage 2, Item 1 (`camera-dirty-check`):** At the top of `Refit`, consult `IsCameraDirty(camera)`; when the camera has not moved meaningfully and a valid tree exists, skip encode + predict entirely, count `cacheSkippedPredictions`, and return the previous Refit's neural/SAH status (tracked in a member) so callers observe no semantic change.
- **Stage 2, Item 2 (`quantized-pose-memo`):** On a dirty camera, first `Lookup` the quantized pose; a hit reuses the memoized `SpatialSplit` + confidence (no predictor call, count a hit), a miss runs the existing predict path and `Insert`s the sanitized result (count a miss). `UpdateLastCamera` runs on every accepted Refit.
- **Stage 2, Item 3 (`hit-rate-telemetry`):** Expose `ControllerStats` cache counters to the HUD — add a `predictionCacheHitRatePct` field to the HUD metrics struct and render it next to the inference line — and add a `PredictionCacheHitRate` counter in the benchmark fixtures (`src/benchmark/BenchmarkMain.cpp`) so it lands in the Google Benchmark JSON.
- **Stage 2, Item 4:** Surface the same counters through `NeuralRuntimeDemo`'s on-screen stats block (it already prints `lastInferenceLatencyMs`) as the manual smoke path.

### Stage 3: Verification
- **Stage 3, Item 1:** Unit test in `tests/neural/test_dynamic_partition_controller.cpp`: a counting stub `SplitPredictor` receives exactly one `Predict` call for the first `Refit`, and zero additional calls across 60 subsequent `Refit`s with an unchanged camera (static camera ⇒ 0 inferences per frame).
- **Stage 3, Item 2:** Threshold test: move the camera beyond 0.05·R / 2.5° between `Refit`s and assert a new `Predict` call and an incremented miss counter; extend `tests/neural/test_prediction_cache.cpp` to pin `GetHitRate()` arithmetic after mixed hit/miss sequences.
- **Stage 3, Item 3:** Allocation guard: the existing `TestZeroAllocRefit` in `tests/neural/test_dynamic_partition_controller.cpp` must still pass with the cache in the path (no heap use in `Lookup`/`Insert`).
- **Stage 3, Item 4:** Full CTest run green; benchmark JSON inspected to confirm the `PredictionCacheHitRate` counter is emitted.

## 5. Definite Acceptance Criteria
1. Static camera ⇒ 0 inferences per frame (entry Done-when): the counting stub's `Predict` call count stays constant across ≥ 60 `Refit`s with an unchanged camera, and `GetInferenceCount()` is unchanged across a static-camera demo run.
2. Camera motion beyond the cache thresholds produces a fresh prediction (miss counter increments; the split updates), and memoized revisits hit without predicting.
3. Cache hit rate is readable from `ControllerStats`, rendered by `TelemetryOverlayHUD`, and present as a benchmark JSON counter.
4. `TestZeroAllocRefit` still passes — `Refit` performs no heap allocation after construction.
5. `ShouldRefit` semantics, the SAH fallback policy, and all pre-existing suites remain unchanged and green.

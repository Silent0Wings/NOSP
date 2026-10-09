# Implementation Plan: Camera / Ray-Grid Coherence Tripwire for the Cached-Rays Overload

**Feature Name:** `camera-ray-grid-coherence-guard`
**Plan Status:** 🟢 Completed
**Target Files:**
- `src/spatial/OptimalSliceEvaluator.cpp` (fingerprint helper + debug guard in `EvaluateViewpointWithCachedRays`)
- `tests/spatial/test_optimal_slice_evaluator.cpp` (stale-camera test)
- `include/nosp/spatial/OptimalSliceEvaluator.hpp` (precondition doc, release-policy note)
**Architectural References:**
- Backlog entry: `camera-ray-grid-coherence-guard` in `.ignore/todo/todo.md` (line 783) and `.ignore/todo/todo_spatial_splitting.md` (line 381)
- Closed predecessor: `view-depth-pose-recovery-heuristic` (same files; plan `.ignore/implementation/plan_view_depth_pose_recovery_heuristic.md`)

---

## 1. Problem Statement & Scope

### 1.1 Problem
`EvaluateViewpointWithCachedRays` (defined at `src/spatial/OptimalSliceEvaluator.cpp:94`) now takes `const Camera3D& camera` as its second parameter and derives the view-depth interval from it, while the costs are computed from the passed `cachedRays`. The header documents the precondition "`camera` MUST be the pose that framed `cachedRays`" (`include/nosp/spatial/OptimalSliceEvaluator.hpp`, lines 155-161) but nothing enforces it. A stale camera paired with a reused ray buffer silently produces a wrong depth label — the old code comment called that "silently wrong geometry -- worse than no label at all". `BatchDataCollector` reuses one per-worker ray buffer across every claimed view (`src/spatial/BatchDataCollector.cpp`, "allocated ONCE, reused for every claimed view"), so the stale-camera path is a plausible future mistake with no tripwire today.

### 1.2 Scope
- A cheap coherence fingerprint over the cached grid that the framing camera's `GenerateRayGrid` reproduces within epsilon.
- A debug-only assert of the fingerprint inside `EvaluateViewpointWithCachedRays`, with a documented release-build policy.
- A test pairing camera A's rays with camera B that proves the guard fires.

### 1.3 Non-Goals
- No return to jitter-incorrect pose recovery from rays (explicitly deleted by `view-depth-pose-recovery-heuristic`) — the camera stays the sole source of truth.
- No change to depth-label behavior when the pair is coherent; no change to any current call site (all three — `BatchDataCollector`, `NeuralRuntimeDemo`, `OptimalSliceEvaluatorDemo` — pass the framing camera today).
- No performance-sensitive path work: the fingerprint runs only where the evaluator already runs; planning only.

## 2. Architectural Principles & Golden Rules
- **Cheap or nothing:** the fingerprint probes a fixed handful of rays (origins/directions), never the full grid, and allocates nothing per call.
- **Debug-loud, release-decided:** the guard asserts in developer builds; the release policy is an explicit recorded decision, not an accident.
- **Camera is the source of truth:** the check verifies camera↔rays coherence; it never re-derives a pose from the rays.
- **One epsilon, documented:** the tolerance for "same grid" is stated where the fingerprint is defined.
- **English only; reference hygiene:** cite only paths that exist.

## 3. Already-Implemented / Baseline State
- `include/nosp/spatial/OptimalSliceEvaluator.hpp:173-176` — the cached-ray overload's signature carries `const Camera3D& camera` and the documented (unenforced) framing precondition at lines 155-161.
- `src/spatial/OptimalSliceEvaluator.cpp:94-105` — the overload begins with only empty-input checks; no camera↔rays validation of any kind.
- `include/nosp/camera/ViewpointMetricProfiler.hpp:50` — `GenerateRayGrid(camera, resolution, aspectRatio, out)` is the deterministic producer the fingerprint must agree with; the convenience path at `src/spatial/OptimalSliceEvaluator.cpp:79-91` builds its grid through exactly this call.
- `tests/spatial/test_optimal_slice_evaluator.cpp` — the view-depth group already exists (`TestViewDepthSweepCoverage`, `TestViewDepthJitteredGridExactness` at line 369, `TestViewDepthFallbackContract` at line 412) and calls the cached-ray overload directly; registered as CTest `optimal_slice_evaluator` (`CMakeLists.txt:434`, target `nosp_evaluator_tests`).
- No coherence check, fingerprint, or debug assert exists in the evaluator today; the repo defines no `NOSP_ASSERT` macro (verified by search), so a plain `<cassert>` under `NDEBUG` is the available mechanism.

## 4. Staged Implementation Breakdown

### Stage 1: Coherence Fingerprint Contract
- **Stage 1, Item 1:** `coherence-fingerprint` — define a file-local helper in `src/spatial/OptimalSliceEvaluator.cpp` that samples a fixed probe set from `cachedRays` (e.g. first, middle, and last ray, plus one from each grid row corner — a handful of indices derived from `cachedRays.size()`), producing a compact value (origin + direction triples).
- **Stage 1, Item 2:** Recompute the same probe by regenerating the grid with `ViewpointMetricProfiler::GenerateRayGrid(camera, sqrt(size), aspectRatio, probe)` into reusable scratch (reserved once, `clear()` per call — zero-allocation rule) and compare component-wise within one documented epsilon; state the epsilon and its rationale (bit-exact regeneration is expected for an unjittered grid; epsilon covers float plumbing) next to the helper.

### Stage 2: Debug Guard and Release Policy
- **Stage 2, Item 1:** `debug-only-guard` — inside `EvaluateViewpointWithCachedRays`, after the empty-input checks, assert the fingerprint match behind `#ifndef NDEBUG` using `<cassert>`; failure output must name both the passed camera and the grid probe size so the diagnosis is immediate.
- **Stage 2, Item 2:** Decide and document the release-build policy on the overload's doc comment in `include/nosp/spatial/OptimalSliceEvaluator.hpp`: default decision is no-op in release (check is debug-only; cost of regenerating a full grid per call in release outweighs catching a programmer error there), with the rejected alternatives (always-assert, degrade-to-no-depth-label) named and their reasons recorded.

### Stage 3: Stale-Camera Test
- **Stage 3, Item 1:** `stale-camera-test` — expose the coherence decision as a small `[[nodiscard]]` predicate (the assert calls it, the test calls it) so the test can assert `false` without needing an assert-death harness; add `TestCameraRayGridCoherenceGuard` to `tests/spatial/test_optimal_slice_evaluator.cpp`: generate rays with camera A, pair them with a perturbed camera B (translated position and/or yaw), and assert the predicate rejects the pair; assert it accepts (A, A-rays) as the control.
- **Stage 3, Item 2:** Register the new test in the suite's `main` alongside the existing view-depth tests and run full ctest — every current call site passes the framing camera, so the guard stays silent in normal runs and all suites remain green.

## 5. Definite Acceptance Criteria
1. A mismatched (camera, rays) pair — camera A's rays with camera B — is caught in debug builds, demonstrated by `TestCameraRayGridCoherenceGuard` (`Done when` of the backlog entry).
2. The control case (framing camera with its own rays) passes the predicate at every jitter seed the suite already exercises.
3. The release-build policy is a recorded decision in `include/nosp/spatial/OptimalSliceEvaluator.hpp`.
4. The fingerprint allocates nothing per call and full ctest stays green with the guard in place for all existing call sites.

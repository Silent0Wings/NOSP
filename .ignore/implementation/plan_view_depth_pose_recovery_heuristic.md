# Implementation Plan — view-depth-pose-recovery-heuristic

- **Status:** 🟢 Completed
- **Backlog entry:** `.ignore/todo/todo_spatial_splitting.md` — `view-depth-pose-recovery-heuristic` (Difficulty: Medium, Effort: Medium)
- **Target files:** `src/spatial/OptimalSliceEvaluator.cpp`, `include/nosp/spatial/OptimalSliceEvaluator.hpp`
- **Language:** English for all comments, docs, assertions, and logs.

## 1. Problem

`OptimalSliceEvaluator::EvaluateViewpointWithCachedRays` currently reconstructs the camera
pose from the cached ray grid (`RecoverViewPose` in the .cpp anonymous namespace):

- camera position = intersection (closest approach) of the two opposite corner rays,
- view axis = direction sum of the two point-symmetric central pixels.

That recovery is exact **only** for `jitterSeed == 0`. Under sub-pixel jitter
(`ViewpointMetricProfiler::GenerateRayGrid` with `jitterSeed > 0`) the two central samples
move by up to a pixel, the recovered axis silently shifts by that fraction, and the whole
view-depth interval `[zNear, zFar]` shifts with it — no error is raised. The depth-family
labels (`viewDepthBestT`, `viewDepthBestDistance`) are then wrong by a sub-pixel fraction.

## 2. Contract Change (Stage 1 — `include/nosp/spatial/OptimalSliceEvaluator.hpp`)

Add the camera pose to the cached-ray overload. The exact new signature:

```cpp
[[nodiscard]] static EvaluationResult EvaluateViewpointWithCachedRays(
    std::span<const Triangle> tris,
    const Camera3D& camera,
    const BoundingBox& sceneBounds,
    std::span<const Ray> cachedRays,
    std::span<RayHit> scratchHits,
    std::span<std::uint32_t> scratchIndices,
    BuildArena& arena,
    const EvaluatorConfig& config = {});
```

Contract semantics to document on the overload:

1. `camera` MUST be the pose that framed `cachedRays` (the same `Camera3D` that was passed
   to `ViewpointMetricProfiler::GenerateRayGrid`). The rays remain the sole source of truth
   for **traversal measurement**; the camera is the sole source of truth for the **view-depth
   interval** (`ComputeViewDepthInterval(camera, sceneBounds)`).
2. The depth family derives `zNear`/`zFar` from the passed camera only, so the interval is
   exact for **every** `jitterSeed`, not just 0.
3. Behavior change (deliberate): the ray span's shape no longer gates the depth label. The
   former "non-square span => no depth label" fallback existed only because the recovery
   needed a square M x M grid to name central pixels. With the camera passed explicitly the
   depth family runs whenever `viewDepthSteps > 0` and the camera-derived interval is
   non-degenerate. `viewDepthValid == false` now means: empty input, family disabled,
   degenerate camera-derived interval, or every candidate rejected.
4. Update the `EvaluationResult::viewDepthValid` doc ("unusable cached ray grid" is no longer
   a no-label condition).

## 3. Implementation (Stage 2 — `src/spatial/OptimalSliceEvaluator.cpp` + callers)

1. Delete `RecoverViewPose` and its private helper `Dot3` (delete `Dot3` only if no other use
   remains in the translation unit; keep the zero-warning `/W4` guarantee).
2. Depth sweep block: replace the `RecoverViewPose` gate with
   `const ViewDepthInterval interval = ComputeViewDepthInterval(camera, sceneBounds);`
   guarded by `!interval.degenerate` exactly as before. Everything downstream (frozen
   `kViewDepthSweep` table, `ClampViewDepthT`, shared `scorePlane` scorer, first-minimum
   tie-break, headroom formula) is unchanged.
3. `EvaluateViewpoint` forwards its `camera` argument into the cached overload.
4. Update all call sites (all already hold the framing camera):
   - `src/spatial/BatchDataCollector.cpp` (~line 362): pass `pose.camera`.
   - `src/neural/NeuralRuntimeDemo.cpp` (~line 433): pass `poses[active].camera`.
   - `src/spatial/OptimalSliceEvaluatorDemo.cpp` (~line 611): pass `poses[active].camera`.
5. Zero new heap allocations on any path (nothing in the hot loop may change allocation
   behavior).

## 4. Tests (Stage 3 — `tests/spatial/test_optimal_slice_evaluator.cpp`)

1. All three `EvaluateViewpointWithCachedRays` call sites pass the framing camera.
2. `TestViewDepthSweepCoverage`: tighten `viewDepthBestDistance` agreement from `<= 1e-3f`
   to **exact bit equality** with `ComputeViewDepthInterval(camera, bounds).DepthAt(viewDepthBestT)`
   — the done-when criterion.
3. New test: jitter exactness. Generate the cached grid with `jitterSeed != 0` (e.g. 1 and
   0xC0FFEEu) and with 0; for every seed assert the reported distance is bit-exact against
   the camera-derived interval and `viewDepthValid` holds. Under the old recovery the
   jittered runs drift by a sub-pixel fraction, so this test is a true regression gate.
4. Rework `TestViewDepthUnusableRayGridFallsBack` to the new contract:
   - a non-square ray span now **does** yield depth labels (camera is authoritative) — assert
     exact agreement with the camera-derived interval;
   - the no-label fallback is a degenerate camera-derived interval (e.g. a planar scene at
     zero extent along the view axis, or a zero-extent bounds box): `viewDepthValid == false`,
     cost vector all +inf, defaults preserved;
   - `viewDepthSteps == 0` => empty vector (unchanged);
   - axis family remains intact in every case.

## 5. Acceptance ("Done when")

- [x] The view-depth family derives `zNear` and `zFar` from a passed camera pose.
- [x] The interval is exact for every jitter seed (bit-exact `viewDepthBestDistance` vs.
      `ComputeViewDepthInterval(camera, bounds).DepthAt(t)` at seeds 0 and nonzero).
- [x] The corner-ray-intersection and central-pixel-sum recovery is deleted with no
      remaining dependency.
- [x] Full CTest suite green (existing suites must not regress).

## 7. Verification Record

- Full suite: **55/55 CTest suites passed** (`ctest --test-dir build/integrate -C Release`,
  103.6 s), including `optimal_slice_evaluator`, `batch_data_collector`, and
  `view_aligned_depth_slicing`.
- `optimal_slice_evaluator`: `Checks: 421, Failures: 0`.
  `test_view_depth_sweep_coverage` reports distance delta `0.00e+00` (bit-exact);
  `test_view_depth_jittered_grid_exactness` passes bit-exact at jitter seeds 0, 1, 0xC0FFEE;
  `test_view_depth_fallback_contract` covers the new no-label conditions.
- `RecoverViewPose`/`Dot3` grep-verified absent from the translation unit.
- Follow-ups surfaced and filed in `.ignore/todo/todo_spatial_splitting.md` (mirrored in
  `todo.md`): `camera-ray-grid-coherence-guard`, `jitter-label-stability`.

## 6. Invariants & Constraints

- Zero mutating git commands. Inspection only.
- Zero-allocation query/evaluation hot paths preserved.
- C++20, `nosp::spatial` namespace, zero warnings under `/W4` / `-Wall -Wextra`.
- Backlog sync after verification: `.ignore/todo/todo_spatial_splitting.md` (entry +
  sub-tasks checked, status note appended). The entry is not mirrored in
  `.ignore/todo/todo.md` (verified 2026 — nothing to tick there).

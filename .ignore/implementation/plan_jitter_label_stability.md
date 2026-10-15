# Implementation Plan: Jitter Label Stability (Argmin Flip-Rate Under Sub-Pixel Ray-Grid Jitter)

**Feature Name:** `jitter-label-stability`
**Plan Status:** 🟢 Completed
**Target Files:**
- `tests/spatial/test_optimal_slice_evaluator.cpp` (flip-rate measurement routines)
- `CMakeLists.txt` (`nosp_evaluator_tests` link line gains `src/render/MeshAsset.cpp`, `src/camera/OrbitRig.cpp`)
- `src/spatial/BatchDataCollector.cpp` (one policy comment at the seed-0 `GenerateRayGrid` call)
- `.ignore/benchmark_results/` (new artifact `jitter_label_stability.md` recording the measurement and the label policy)
**Architectural References:**
- Backlog entry `jitter-label-stability`: `.ignore/todo/todo.md` (line 794), `.ignore/todo/todo_spatial_splitting.md` (line 392)
- Plan Prompt STEP 1 (staged plan format): `.agents/plan_prompt.md`

---

## 1. Problem Statement & Scope

### 1.1 Problem
`view-depth-pose-recovery-heuristic` made the depth INTERVAL exact for every jitter seed, but candidate COSTS are still measured over the sampled rays, so the argmin label (`viewDepthBestT`, the axis of `bestSplit`) can move between sub-pixel jitter seeds. Nothing measures how often: `TestViewDepthJitteredGridExactness` proves interval bit-exactness at seeds {0, 1, 0xC0FFEE} but asserts nothing about the label. Meanwhile dataset generation hard-codes the single unjittered grid (`GenerateRayGrid(..., 0)` in `BatchDataCollector::Collect`, echoed by the comment in `HierarchicalLabeler::LabelViewpoint`) — a policy no artifact records.

### 1.2 Goals
- A numeric argmin flip-rate figure over bunny dataset poses (poses x seeds), including the cost regret of the seed-0 label against the per-seed optimum.
- The `jitterSeed = 0` dataset policy recorded as a deliberate decision, not an accident.
- Documented implications of label noise for training labels and for the ">= 85% headroom recovery" goal.

### 1.3 Non-Goals
- No change to interval math, sweep construction, or the evaluator's cost-based selection rule — production behaviour is the reference.
- No dataset regeneration, no model retraining.
- Not `ray-grid-sensitivity` (grid resolution M): this entry varies sub-pixel jitter only.

### 1.4 Scoped Assumptions
- The measurement lives in the entry's named suite (`tests/spatial/test_optimal_slice_evaluator.cpp`); because no current suite pairs the evaluator label path with bunny poses, two extra TUs join its link line (Stage 2) instead of moving work into the headroom suite.
- "Bunny dataset poses" = a representative N-pose subset of the `camera::OrbitRig::Generate` ring `BatchDataCollector::Collect` uses (the full viewCount set is not rerunnable inside a unit test); N and K are named constants reported in the artifact.

## 2. Architectural Principles & Golden Rules
- **Measurement over mutation:** no production logic changes; only test code, one comment, docs, and a test link line.
- **Same path as production:** labels come from `OptimalSliceEvaluator::EvaluateViewpointWithCachedRays` fed by `ViewpointMetricProfiler::GenerateRayGrid` — the exact chain `BatchDataCollector::Collect` runs.
- **Deterministic figures:** fixed pose ring, fixed seed list; re-running the binary prints identical numbers.
- **Assert liveness, not magnitude:** tests CHECK a valid label per seed and non-negative regret within float tolerance; the flip-rate is reported, never gated.
- **Reference hygiene:** every path named in the artifact exists on disk.

## 3. Already-Implemented / Baseline State
- `tests/spatial/test_optimal_slice_evaluator.cpp` — `TestViewDepthJitteredGridExactness` (line 369) sweeps seeds {0, 1, 0xC0FFEE} for interval exactness only; synthetic `MakeVolumetricScene` geometry; no bunny loader, no pose ring, no flip-rate output anywhere in the suite.
- `CMakeLists.txt` (line 420) — `nosp_evaluator_tests` links evaluator, builder, mesh splitter, traversal kernel, view splitter and profiler TUs; it has neither `src/render/MeshAsset.cpp` nor `src/camera/OrbitRig.cpp`.
- `src/spatial/BatchDataCollector.cpp` (line 359) — `GenerateRayGrid(pose.camera, config.rayGrid, config.aspectRatio, rays, 0)` hard-codes seed 0 with no policy comment; poses come from `camera::OrbitRig::Generate` (line 278).
- `include/nosp/spatial/OptimalSliceEvaluator.hpp` — `EvaluationResult::viewDepthBestT` (line 65, ties resolve to the lowest slider), `viewDepthBestCost`, `bestSplit`; both families scored by `Ct*boxTests + Ci*triTests`.
- `.ignore/benchmark_results/` — criterion reports only; no jitter/label-stability artifact exists.

## 4. Staged Implementation Breakdown

### Stage 1: Synthetic-Scene Flip-Rate Harness
- **Stage 1, Item 1:** Add `TestArgminFlipRate` to `tests/spatial/test_optimal_slice_evaluator.cpp`: for each pose of a fixed camera ring around `MakeVolumetricScene` and each seed in a named constant list (seeds 0..7 plus 0xC0FFEE), build rays via `GenerateRayGrid(cam, cfg.rayGridResolution, aspect, rays, seed)` and label via `EvaluateViewpointWithCachedRays`, recording `viewDepthBestT`, the `bestSplit` axis, and `viewDepthBestCost`.
- **Stage 1, Item 2:** Compute the per-pair flip-rate: fraction of seed != 0 pairs where the axis differs from seed 0 or `viewDepthBestT` moves by more than one sweep step; compute regret = (cost of the seed-0 winner plane re-scored under the seed-s ray set) minus the per-seed optimum, as a percentage; print aggregates (pairs, axis flips, t flips, mean/max regret).
- **Stage 1, Item 3:** Gate only invariants: a valid label for every (pose, seed) and regret >= -1e-4 relative — never assert a flip-rate number (it is the measurement, not the contract).

### Stage 2: Bunny Dataset Poses
- **Stage 2, Item 1:** Add `src/render/MeshAsset.cpp` and `src/camera/OrbitRig.cpp` to the `nosp_evaluator_tests` target in `CMakeLists.txt` (link-line only).
- **Stage 2, Item 2:** Load `external/3d/bunny.obj.txt` via `nosp::render::LoadObjMesh`, generate the dataset pose ring with `camera::OrbitRig::Generate` over the bunny bounds, and run the Stage-1 sweep over N poses x K seeds (named constants, bounded runtime).
- **Stage 2, Item 3:** Print the bunny figure — flip-rates for `viewDepthBestT` and the axis label plus seed-0 regret stats — as the Done-when input.

### Stage 3: Documentation, Policy & Conditional Mitigation
- **Stage 3, Item 1:** Record the artifact (working title `jitter_label_stability.md`) in `.ignore/benchmark_results/`: pose/seed counts, flip-rate table, regret stats, and the `label-noise-note` — implications for training labels and for the ">= 85% headroom recovery" goal.
- **Stage 3, Item 2:** Record the `jitterSeed = 0` dataset policy in the artifact and add a one-line comment at the `GenerateRayGrid(..., 0)` call in `src/spatial/BatchDataCollector.cpp` citing it (single unjittered grid = deliberate decision).
- **Stage 3, Item 3:** `mitigation-evaluation`: if the measured rate is material (working threshold: any axis flip, or >5% of pairs with |delta t| > one sweep step), prototype a fixed multi-jitter average (average cost vectors across the K seeds before the argmin) or stratified seed-per-pose sampling and record the variance comparison; if immaterial, still record the numbers plus a "single-seed policy retained" verdict so the evaluation is documented either way.

## 5. Definite Acceptance Criteria
1. A flip-rate figure for bunny dataset poses (N poses x K seeds stated explicitly) with seed-0 regret stats exists in an artifact under `.ignore/benchmark_results/` (`Done when` of the entry).
2. The `jitterSeed = 0` policy is a recorded decision: named in the artifact and commented at the `BatchDataCollector` call site.
3. The artifact contains the `label-noise-note` (training-label implications, ">= 85% headroom recovery" goal) and the resolved `mitigation-evaluation` verdict with numbers.
4. `ctest -R optimal_slice_evaluator` passes headless, and two runs print identical figures (deterministic seeds).
5. Diff surface is exactly: `tests/spatial/test_optimal_slice_evaluator.cpp`, the `nosp_evaluator_tests` block of `CMakeLists.txt`, one comment in `src/spatial/BatchDataCollector.cpp`, and the new artifact — no evaluator/labeler logic change, English only.

---

**2026-10-14 status note:** Stage 2 (bunny via `LoadBunnyMesh` + `OrbitRig::Generate`) was first executed under `plan_jitter_label_stability_bunny_remeasure.md` on 2026-10-14; the 2026-10-08 figures in this plan's history were synthetic. Results: `.ignore/benchmark_results/jitter_label_stability.md`.

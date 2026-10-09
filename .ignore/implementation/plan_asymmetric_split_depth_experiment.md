# Implementation Plan: Asymmetric Split-Depth Experiment (near side vs far side)

**Feature Name:** `asymmetric-split-depth-experiment`
**Playground folder:** `playground/07_asymmetric_split_depth/`
**Plan Status:** 🔵 In Progress
**Type:** research experiment with a decision gate. It measures an idea before anything is adopted; it does not ship a runtime feature.
**Target Files:**
- `include/nosp/spatial/HierarchicalLabeler.hpp`, `src/spatial/HierarchicalLabeler.cpp` (per-side budget config)
- `include/nosp/spatial/SideBudgetBuilder.hpp`, `src/spatial/SideBudgetBuilder.cpp` (new: per-side SAH granularity build)
- `include/nosp/spatial/DepthBudgetSweep.hpp`, `src/spatial/DepthBudgetSweep.cpp` (new: sweep engine)
- `src/tools/DepthBudgetSweepMain.cpp` (new: `nosp_depth_budget_sweep` CLI), `CMakeLists.txt`
- `tests/spatial/test_side_budget_builder.cpp`, `tests/spatial/test_depth_budget_sweep.cpp` (new), `tests/spatial/test_hierarchical_labeler.cpp` (extended)
- Output: `.ignore/benchmark_results/depth_budget_sweep/` (CSV + report)

**Architectural References:**
- `.ignore/architectural_solution.md` §3.1 (ground-truth collector, viewpoint metric), §3.2 (split plane definition, centroid classification, child AABBs), §3.4 (fair comparison suite).
- `.ignore/design_intent.md` §1.2 ("non-unique optima are expected", fair comparison) and §1.3 (the root-only view-aligned measurement). This experiment extends the measurement below the root.

---

## 1. Problem Statement & Scope

### 1.1 Problem
User question (2026-10-06): *after finding the optimal split plane, should the region nearer the camera be refined to a different depth than the region behind the object?* For example, depth 1 near and depth 2 far, or the reverse.

Verified state of the code (read 2026-10-06, not assumed):
- **Main pipeline** (`OptimalSliceEvaluator`, dataset, audit, `DynamicPartitionController`): ONE forced root plane, then BOTH halves are subdivided by the same binned SAH to `leafSize = 4` / `maxDepth = 48` (`BuildConfig`). The treatment below the root is symmetric and view-independent.
- **`HierarchicalLabeler`:** greedy view-optimal planes to depth D ∈ [1, 3]. **One** budget per viewpoint, chosen from the root's screen footprint (< 6 % → 1, < 30 % → 2, else 3), applied to both sides alike. A branch stops early only incidentally: no penetrating rays, ≤ `minLeafTriangles`, or every candidate degenerate.
- Asymmetric per-side depth has never been implemented or measured. Per the user's standing rule, no claim is made about it until this experiment runs.

### 1.2 Two meanings of "depth", both swept
- **(A) View-optimized levels per side:** after the root plane, the near child gets `dNear` levels of greedy view-optimal planes and the far child gets `dFar` levels. Ordinary SAH continues below the last labelled level on each side.
- **(B) SAH granularity per side:** the root is the view-optimal plane, then each side is built by SAH with its own termination: `leafSize ∈ {1, 2, 4, 8, 16, 32}` and `maxDepth ∈ {4, 8, 16, 48}` per side, near and far independently.

**Near/far definition:** the near child is the one whose tight AABB has the smaller entry distance along the camera forward axis from the camera position (computed from the AABB corners). Ties go to the side containing the camera's projected centre ray hit.

### 1.3 Measured quantities (per view)
- `C` = Ct·boxTests + Ci·triTests on the view's ray grid (the frozen metric), for every budget combination.
- **Fairness controls:**
  - `planeCount` (forced view-optimal planes) for (A) and `nodeCount` / `leafCount` / tree memory for (B);
  - every comparison is reported both raw and **at equal budget**: same total plane count for (A), same total node count within ±2 % for (B);
  - build time per tree is recorded, since a cheaper traversal bought with a much more expensive rebuild is not a win at runtime.
- **Baselines on the same rays:** unconstrained SAH; root-only (today's family); the symmetric budget with the same total.

### 1.4 Sweep grid (exhaustive)
| dimension | values |
|---|---|
| (A) `dNear × dFar` | {0, 1, 2, 3}² = 16 |
| (B) `leafSizeNear × leafSizeFar` | {1, 2, 4, 8, 16, 32}² = 36 (maxDepth 48), plus `maxDepthNear × maxDepthFar` ∈ {4, 8, 16, 48}² = 16 (leafSize 4) |
| camera distance shells | 0.4×, 0.6×, 1×, 2×, 4×, 8× auto-fit (`multi-distance-orbit-sampling`; until it lands, `--radius` per shell, as in `radius_sweep/`) |
| directions | ≥ 256 Fibonacci + relaxation per shell (same set in every shell) |
| root family | axis (now); camera-frame, view-depth, PCA, free-oriented as `split-family-registry` delivers them; each listed as `unavailable: <entry>` until then, never substituted |
| meshes | bunny (required); `elongated_diagonal`, `high_depth_complexity` (required, to avoid a one-mesh conclusion) |

### 1.5 Non-Goals
- No runtime adoption, no model training (that is `depth-and-plane-predictor`, gated on this experiment).
- No change to the frozen dataset schema (results go to a separate CSV).

## 2. Architectural Principles & Golden Rules
1. **One scorer:** every tree is scored by `ViewpointMetricProfiler::ProfileViewpoint` on the same cached rays, the same path as `OptimalSliceEvaluator::scorePlane`.
2. **Child order follows the kernel's near-first contract** (`forced-root-child-order-bias`). The sweep asserts that the forced-SAH-root parity (24/24 exact) still holds before trusting any number.
3. **Equal-budget comparisons are mandatory.** A deeper tree that wins only because it has more planes is reported as such, never as an asymmetry win.
4. **Determinism:** fixed seeds, single-threaded per view, thread pool across views with an ordered writer; byte-identical CSV for any thread count.
5. **Namespaces:** `nosp::spatial` for the builder/sweep; the CLI has its own `main()` in `src/tools/` (outside the core glob).
6. **No allocation in the per-view loop** after warm-up (reused `BuildArena`, ray and hit buffers), as in `BatchDataCollector`.
7. **Decision by measurement only:** the report's verdict sentence is generated from its tables (as in `family-comparison-report`).

## 3. Already-Implemented / Baseline State
- `HierarchicalLabeler` (`include/nosp/spatial/HierarchicalLabeler.hpp`): `HierarchicalLabelerConfig{minDepth, maxDepth, minLeafTriangles, footprintSmallMax, footprintMediumMax, minTriangleRatio, evaluator}`; `LabelNode{depth, child[2], axis, t, cost, sahCost, rayCount, ...}`; termination rules at `src/spatial/HierarchicalLabeler.cpp:97-123`.
- `SplitConstrainedBuilder::BuildWithSplit` (forced root, SAH below), with the child-slot contract documented in its header.
- `BuildConfig{leafSize, binCount, maxDepth, traversalCost, intersectionCost}`: one config for the whole tree.
- Tests: `tests/spatial/test_hierarchical_labeler.cpp`, `test_split_constrained_builder.cpp`, `test_optimal_slice_evaluator.cpp` (`TestForcedSahRootReproducesSahCost`).
- Distance sweep precedent: `.ignore/benchmark_results/radius_sweep/RADIUS_SWEEP_REPORT.md`.

## 4. Staged Implementation Breakdown

### Stage 1: Header Contracts & Data Structures
- **Stage 1, Item 1:** `HierarchicalLabelerConfig` gains `std::uint32_t nearDepth = kUseFootprint`, `farDepth = kUseFootprint` (`kUseFootprint` = today's single footprint-derived budget, so default behaviour is bit-identical) and `bool sideBudgetFromCamera = true` (near/far as defined in §1.2).
- **Stage 1, Item 2:** `struct SideBuildConfig { BuildConfig nearCfg; BuildConfig farCfg; };` and
  ```cpp
  [[nodiscard]] FlatBVH BuildWithSplitSided(std::span<const Triangle> tris, const SplitPlane& root,
                                            const Camera3D& camera, const SideBuildConfig& cfg,
                                            BuildArena& arena, SideInfo* out = nullptr);
  struct SideInfo { std::uint32_t nearChildSlot; std::uint32_t nearCount, farCount;
                    std::uint32_t nearNodes, farNodes; };
  ```
- **Stage 1, Item 3:** `struct DepthBudgetRow { std::uint32_t viewId; float radiusScale; std::uint8_t mode /*A or B*/;
  std::uint16_t nearParam, farParam; std::uint32_t planeCount, nodeCount, leafCount; double cost, sahCost,
  rootOnlyCost, symmetricEqualBudgetCost; double buildMs; };` and `DepthBudgetSweep::Run(const SweepConfig&, std::span<const Triangle>, std::span<const camera::OrbitPose>) -> std::vector<DepthBudgetRow>`.

### Stage 2: Core Algorithm & Implementation
- **Stage 2, Item 1:** Per-side budget in `HierarchicalLabeler`: after the root split, classify each child as near/far (§1.2) and pass a separate remaining budget into each recursion.
- **Stage 2, Item 2:** `BuildWithSplitSided`: forced root as today, then `EmitSubtree` for the near child with `nearCfg` and for the far child with `farCfg` (the cascade reads its leafSize/maxDepth from the per-side config).
- **Stage 2, Item 3:** Sweep engine: per (mesh, shell, direction) generate the ray grid once; for mode A, label with every (dNear, dFar), build the final tree (labelled planes forced level by level, SAH below), and profile; for mode B, take the root view-optimal plane once and build every (near, far) granularity pair; compute the equal-budget symmetric reference for each row.
- **Stage 2, Item 4:** CLI `nosp_depth_budget_sweep --mesh ... --shells ... --directions N --mode A|B|both --out DIR` writes `rows.csv` and `report.md`, which contains:
  - (i) per shell × budget: mean C/C_SAH and the win rate vs SAH, root-only and symmetric-equal-budget;
  - (ii) heat maps of mean C/C_SAH over dNear × dFar per shell;
  - (iii) build-time cost;
  - (iv) a computed verdict.

### Stage 3: Verification, Parity & Benchmarking
- **Stage 3, Item 1:** `tests/spatial/test_side_budget_builder.cpp`, `tests/spatial/test_depth_budget_sweep.cpp`; register as CTest `side_budget_builder` and `depth_budget_sweep`.
- **Stage 3, Item 2:** allocation guard on the per-view loop (`NOSP_EXPECT_NO_ALLOC` after warm-up).
- **Stage 3, Item 3:** oracle parity: every tree produced (all budgets) returns the same closest hits as `BruteForceIndex` / brute-force ray casting on 4,096 rays per view. Budgets change cost, never correctness.
- **Stage 3, Item 4:** run the full grid on the three meshes and write `.ignore/benchmark_results/depth_budget_sweep/REPORT.md`.

#### Heightened Test Protocol
| HTP | Test | Exact assertion |
|---|---|---|
| G | `default_config_bit_identical` | `nearDepth = farDepth = kUseFootprint` → labeler output identical to today on 16 bunny poses × 3 shells |
| U | `near_far_classification` | hand-built two-box scene, camera on +X: the near child is the −X/+X box by construction for 6 camera directions; tie rule exercised |
| U | `budget_respected_each_side` | for every (dNear, dFar) ∈ {0..3}²: max labelled depth in the near subtree == dNear (or earlier termination with the logged reason), likewise far |
| U | `sided_builder_respects_side_cfg` | for every leafSize pair in the grid: every near leaf ≤ leafSizeNear prims, every far leaf ≤ leafSizeFar; depth caps respected |
| U | `symmetric_reduces_to_today` | (A) dNear = dFar = D equals the existing single-budget labeler with D; (B) equal configs equal `BuildWithSplit` byte-for-byte |
| G | `forced_root_parity_precondition` | the sweep refuses to run unless SAH's root forced through the builder reproduces SAH cost exactly on its first 8 views |
| G | `equal_budget_reference_present` | every row carries a symmetric-equal-budget cost; the report fails to generate if any is missing |
| G | `oracle_parity_all_budgets` | closest-hit results identical to brute force for every tree built in a 2-shell × 16-direction smoke grid |
| N | `invalid_budgets_rejected` | depth > 3, leafSize 0 or > 64, maxDepth 0 → rejected with a message |
| N | `degenerate_side_handled` | a root plane leaving one side < minLeafTriangles: that side becomes a leaf, recorded with a reason; no crash, no fabricated cost |
| D | `csv_thread_invariant` | 1 vs N threads → byte-identical `rows.csv` |
| I | `smoke_grid_bunny` | 2 shells × 16 directions × full (A) and (B) grids complete; the report has every section |
| E | `depth_budget_sweep/REPORT.md` | full grid on 3 meshes × 6 shells × ≥ 256 directions, with the exact command |

## 5. Definite Acceptance Criteria
- Every HTP row passes and `pipeline_e2e` passes on the closing commit.
- The full exhaustive grid has run on all three meshes and six distance shells, with the report committed under `.ignore/benchmark_results/depth_budget_sweep/`.
- **Decision gate (computed, not judged):** asymmetric budgets are declared useful **only if**, at equal plane/node budget, some asymmetric (dNear ≠ dFar) or (near ≠ far granularity) setting beats the best symmetric setting by ≥ 1 % mean C/C_SAH on ≥ 2 of 6 shells for at least the bunny **and** one contrasting mesh, with its build-time increase reported alongside. Otherwise the report records the negative result and the idea is closed. Either outcome unblocks `depth-and-plane-predictor`, with the measured best budgets as its label space.
- 0 compiler warnings in the touched targets (MinGW `-Wall -Wextra` as configured; MSVC `/W4` when that build is available).

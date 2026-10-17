# Implementation Plan: Scale-Aware Epsilons Unwired (Consume MakeScaleAwareEpsilons)

**Feature Name:** `scale-aware-epsilons-unwired`
**Plan Status:** 🟡 Planned
**Target Files:**
- `include/nosp/render/MeshAsset.hpp`, `src/render/MeshAsset.cpp` (the epsilon factory — contract unchanged)
- `src/camera/ViewpointMetricProfiler.cpp` (absolute near plane)
- `src/spatial/UniformGridIndex.cpp` (absolute thin-cell floor)
- `src/spatial/MeshSplitterDemo.cpp`, `src/spatial/OrientedSplitDemo.cpp`, `src/spatial/OptimalSliceEvaluatorDemo.cpp` (absolute scale floors)
- `include/nosp/spatial/OrientedTreeWrapper.hpp` (absolute inflation slack — audit)
- `tests/render/test_mesh_asset.cpp`, affected parity suites
**Architectural References:**
- Backlog entry: `scale-aware-epsilons-unwired` in `.ignore/todo/todo.md`

## 1. Problem Statement & Scope

### 1.1 Problem
`MakeScaleAwareEpsilons(boundingSphereRadius)` is implemented and unit-tested — it derives `nearPlane` (1% of R), `rayEpsilon` (1e-4 of R), `degenerateBoxExtent` (1e-6 of R), and `distanceEpsilon` (1e-5 of R) — but a repository-wide grep shows its only consumer is `tests/render/test_mesh_asset.cpp`. Meanwhile absolute constants persist in camera and traversal code: `src/camera/ViewpointMetricProfiler.cpp:185` hard-codes `kNearPlane = 0.01` (≈ 8× the bunny's scale-correct 0.00125, since bunny R ≈ 0.125), `src/spatial/UniformGridIndex.cpp:95` floors cells at `kMinCellSize = 1.0e-4f`, and three spatial demos hard-code `radius < 1e-4f` / `extent > 1e-6f` normalization guards. Tolerances tuned for unit-scale scenes are systematically wrong on the canonical mesh.

### 1.2 Scope
- Wire the camera near plane and any ray self-intersection epsilon found by the audit to scale-derived values (entry sub-task `wire-near-plane-and-ray-epsilons`).
- Replace absolute thin/degenerate-box thresholds with `degenerateBoxExtent` (entry sub-task `degenerate-box-threshold`).
- Prove consumption by tests/greps, not just by the factory's own unit test.

### 1.3 Non-Goals
- No changes to `MakeScaleAwareEpsilons` ratios (1e-2/1e-4/1e-6/1e-5 are the documented policy).
- No change to `src/spatial/TraversalKernel.cpp` epsilon policy — its `t >= 0` / `kTiny = 1e-8f` determinant rule (lines 41–44) is the frozen oracle-parity contract and must not be altered.
- No changes to `tests/` fixtures that intentionally build absolute-thin boxes; no `InstancedRendererDemo` near plane (outside the entry's `src/camera/` + `src/spatial/` target set — record as follow-up if Stage 1 flags it).

## 2. Architectural Principles & Golden Rules
- **One derivation, one factory:** every tolerance comes from `MakeScaleAwareEpsilons(R)`; no new magic ratios inline at call sites.
- **R comes from data:** the scene/mesh bounding sphere radius at hand (profiler scene bounds, grid scene bounds) — computed once at init/Build, never per frame (zero-allocation rule).
- **Scale-invariance is the goal:** for R = 1 scenes behavior must match today's constants (1% of 1 = 0.01); for bunny-scale scenes tolerances shrink proportionally.
- **Oracle parity is sacred:** any traversal-side change must keep 100% `BruteForceIndex` parity (identical predicate on both sides).
- **Audit before wiring:** the Stage 1 inventory is the source of truth for which sites exist; this plan names the confirmed ones and requires the sweep for the rest.

## 3. Already-Implemented / Baseline State
- `include/nosp/render/MeshAsset.hpp` (lines 178–190): `ScaleAwareEpsilons { radius, nearPlane, rayEpsilon, degenerateBoxExtent, distanceEpsilon }` + `MakeScaleAwareEpsilons`; `src/render/MeshAsset.cpp` (lines 35–42) names the ratios (`kNearPlaneRatio = 1.0e-2f`, `kRayEpsilonRatio = 1.0e-4f`, `kDegenerateBoxRatio = 1.0e-6f`, `kDistanceEpsilonRatio = 1.0e-5f`) and line 360 derives fields from a validated radius (unit fallback for non-finite/≤ 0).
- `tests/render/test_mesh_asset.cpp` (lines 171–186) pins linearity (2R ⇒ 2× epsilons) and the degenerate-input fallback — the entry's complaint: this test is the ONLY consumer.
- Confirmed absolute sites: `src/camera/ViewpointMetricProfiler.cpp` line 185 `constexpr double kNearPlane = 0.01` used at lines 228/230 for the ray-grid projection matrices; `src/spatial/UniformGridIndex.cpp` line 95 `kMinCellSize = 1.0e-4f` clamped at lines 169–170; demo floors `radius < 1e-4f` / `extent > 1e-6f` at `MeshSplitterDemo.cpp` (lines 152, 168), `OrientedSplitDemo.cpp` (lines 157, 383), `OptimalSliceEvaluatorDemo.cpp` (lines 216, 261); `include/nosp/spatial/OrientedTreeWrapper.hpp` line 104 `+ 1e-5f` inflation slack (documented as ulp-rounding — audit whether it qualifies).
- Ray self-intersection epsilon: no absolute offset site found so far in `src/camera/` or `src/spatial/` (traversal deliberately casts with `t >= 0`); `src/spatial/ViewpointMetricProfiler.cpp` line 220 uses a relative `nearDist * (1 + 1e-4f)` clip guard already.
- Scale context: `include/nosp/render/MeshAsset.hpp` line 165 documents bunny radius ≈ 0.1247 and that absolute epsilons tuned for unit scenes are wrong for it.

## 4. Staged Implementation Breakdown

### Stage 1: Epsilon Consumer Audit
- **Stage 1, Item 1:** Sweep `src/camera/` and `src/spatial/` for absolute tolerance constants (patterns: `kNearPlane`, `1e-4f`, `1e-6f`, `epsilon`, `kMinCellSize`, thin/degenerate comparisons) and produce the definitive wire-list, marking each site near-plane / ray-epsilon / degenerate-box; start from the confirmed sites listed above.
- **Stage 1, Item 2:** For each wire-list site, determine the available R: profiler scene bounds, grid scene bounds (computable from the min/max already gathered at `UniformGridIndex.cpp:164-167`), demo mesh radius (already computed for normalization).
- **Stage 1, Item 3:** Record explicitly if the audit finds **no** ray self-intersection offset site: the Done-when's "camera and traversal paths" are then satisfied by `nearPlane` (camera) and `degenerateBoxExtent` (traversal), with `rayEpsilon` documented as available for future shadow/self-intersection offsets — noted in this plan's Execution Status rather than wired into a site that does not exist.

### Stage 2: Wiring
- **Stage 2, Item 1 (`wire-near-plane-and-ray-epsilons`, near plane):** Replace `kNearPlane = 0.01` in `src/camera/ViewpointMetricProfiler.cpp` with `MakeScaleAwareEpsilons(sceneR).nearPlane`, computing `sceneR` once from the scene bounds the profiler already holds; keep `kFarPlane` (absolute far is correct — scale-independent for these scenes).
- **Stage 2, Item 2 (`wire-near-plane-and-ray-epsilons`, ray epsilon):** Wire `rayEpsilon` at every Stage 1 site that offsets a ray origin; if the audit found none, implement nothing here and record the finding (Stage 1, Item 3).
- **Stage 2, Item 3 (`degenerate-box-threshold`):** Replace `kMinCellSize = 1.0e-4f` in `src/spatial/UniformGridIndex.cpp` with a `degenerateBoxExtent`-derived floor computed from the scene bounds at `Build` entry (cached in the object, zero per-query cost); replace the three demos' `1e-4f`/`1e-6f` normalization floors with `degenerateBoxExtent` values derived from the mesh radius they already compute; handle `OrientedTreeWrapper.hpp:104` per the Stage 1 verdict (wire or leave with its documented ulp rationale — decision recorded).
- **Stage 2, Item 4:** Compute-once discipline: every `MakeScaleAwareEpsilons` call sits in Build/init paths, never inside `Query` or per-frame loops.

### Stage 3: Verification
- **Stage 3, Item 1 (consumption gate):** grep shows `MakeScaleAwareEpsilons` referenced from at least one `src/camera/` file and one `src/spatial/` file (the entry Done-when: read by camera and traversal code paths, not only by its own unit test).
- **Stage 3, Item 2 (parity + units):** Full CTest green — `tests/render/test_mesh_asset.cpp` unchanged; oracle-parity suites (`tests/spatial/test_baseline_static_partitioner.cpp` and the backend parity tests) still at 100% after the grid-floor change; evaluator/profiler suites green after the near-plane change.
- **Stage 3, Item 3 (scale sanity):** A unit or extended test asserting the profiler's near plane for a bunny-scale bound equals ≈ 0.00125 (1% of ≈ 0.125) while a unit-scale bound yields ≈ 0.01 — i.e., old behavior preserved at R = 1, corrected at bunny scale.

## 5. Definite Acceptance Criteria
1. The `kNearPlane = 0.01` absolute constant no longer exists in `src/camera/ViewpointMetricProfiler.cpp`; the ray-grid projection uses `MakeScaleAwareEpsilons(R).nearPlane`, verified numerically (≈ 0.00125 at bunny scale, ≈ 0.01 at unit scale).
2. At least one traversal-path site consumes `degenerateBoxExtent` — `UniformGridIndex`'s cell floor no longer uses the absolute `1.0e-4f` — and oracle parity stays at 100% in all parity suites.
3. `rayEpsilon` is consumed by every ray-origin-offset site the Stage 1 audit finds, or the audit's zero-finding is recorded in this plan's Execution Status (sub-task `wire-near-plane-and-ray-epsilons` resolved either way).
4. Full CTest green; zero new per-frame/per-query allocations (all derivations at Build/init).
5. The entry's Done-when holds: `MakeScaleAwareEpsilons` is referenced by camera and traversal code, not only by `tests/render/test_mesh_asset.cpp`.

## Execution Status (2026-10-16)

- Owner decision: freeze the collection ray grid near plane (0.01); wire the rest.
- Measurement (near = R/100, 240-view bunny set, scratch build dir): 61/240 records, 503/29040 cost entries change, max rel 0.26 %; 0 label changes; headroom max 0.09 pp.
- Factory moved header-inline to `include/nosp/render/ScaleAwareEpsilons.hpp` (raylib-free).
- Wired: UniformGridIndex cell floor (degenerateBoxExtent of the scene radius), NeuralIndexDemoScene near planes.
- Stage 1 Item 3: no ray-origin offset site exists; rayEpsilon documented as available, not wired.
- Demo floors cited in §3 are gone from those files; nothing to wire there.
- Verification: nosp_baseline_tests 186/186 incl. 3 new all-point parity scenes; nosp_datagen output byte-identical.

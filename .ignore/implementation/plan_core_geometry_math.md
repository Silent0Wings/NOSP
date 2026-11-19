# Implementation Plan: Core Geometry Math

**Feature Name:** `core-geometry-math`
**Plan Status:** 🟡 Planned
**Backlog entry:** `.ignore/todo/todo.md` (`core-geometry-math`, Difficulty: Medium, Effort: Medium, line ~611)
**Depends on:** `scripts-specialization-scaffolding` (open; plan `.ignore/implementation/plan_scripts_specialization_scaffolding.md`). The include layout for a new `nosp/math/` directory is decided there.
**Target Files:**
- `include/nosp/math/Geometry.hpp`, `src/math/Geometry.cpp` (new, per the entry)
- `tests/math/test_geometry.cpp` (new) and its CMake registration
- Migrated callers (Stage 2): `src/spatial/MeshSplitter.cpp`, `src/spatial/BinnedSAHSplitter.cpp`, `src/camera/ViewpointMetricProfiler.cpp`, `src/benchmark/Scenario.cpp`, `src/benchmark/SceneGenerator.cpp`, `include/nosp/spatial/TraversalKernel.hpp`, `include/nosp/spatial/CountedTree.hpp`
**Architectural References:**
- `.ignore/architectural_solution.md` (geometry and cost objective sections; read at implementation time)
- `.agents/AGENTS.md` C++20 and Raylib code-quality rules (zero allocation in per-frame query loops, RAII)

---

## 1. Problem Statement & Scope

### 1.1 Problem
The entry's goal is that every backend uses one implementation of each primitive, so metric differences cannot come from diverging math. The codebase already has the same primitives in several places, written by different modules:

| Primitive | Current copies (verified by read) |
|---|---|
| Box surface area | `nosp::spatial::MeshSplitter::SurfaceArea` (`src/spatial/MeshSplitter.cpp:312`, float result, computed in double); `SurfaceArea` inline in `src/spatial/BinnedSAHSplitter.cpp:64` (double result, comment says it must match MeshSplitter); `BoxSurfaceArea` in `src/camera/ViewpointMetricProfiler.cpp:178` (double) |
| Box overlap volume | `MeshSplitter::OverlapVolume` (`src/spatial/MeshSplitter.cpp:322`) |
| Arvo transformed AABB | `TransformAABB` in `src/benchmark/Scenario.cpp:14` and in `src/benchmark/SceneGenerator.cpp:54` (not yet checked for bit identity) |
| Ray vs AABB slab | `nosp::spatial::detail::SlabTestInv` (`include/nosp/spatial/TraversalKernel.hpp:94`), used by `TraversalKernel.hpp:141`, `CountedTree.hpp:168`, `HierarchicalLabeler` |
| Ray vs triangle (Möller–Trumbore) | `detail::TriIntersect` (`include/nosp/spatial/TraversalKernel.hpp:99`), used by `TraversalKernel.hpp:152` and `CountedTree.hpp:179` |
| Symmetric 3x3 eigen | `nosp::spatial::detail::SymmetricEigen3` (`include/nosp/spatial/SymmetricEigen3.hpp`, cyclic Jacobi, 8-sweep cap, shared by `PCAOrientedIndex` and `SplitFamily::ComputePcaFrame`) |
| Look-at quaternion | `BasisQuatFromLookAt` in `include/nosp/camera/CameraQuaternion.hpp:114` (scalar-first, w >= 0; frozen convention documented in its header) |
| Empty-box sentinel | `MakeEmptyBox` in `src/spatial/NOSPNeuralIndex.cpp:13` (anonymous namespace) |
| Plane signed distance | `FrustumPlane::SignedDistance` (`include/nosp/spatial/SpatialIndex.hpp:20`) |

The entry is therefore mostly a consolidation task, plus a few primitives that are missing (empty-box and union helpers as public API, a documented epsilon policy for Möller–Trumbore, and a covariance accumulator with degenerate-case tests).

### 1.2 Scope
- One header/source pair `nosp::math` that owns the primitives listed in the entry.
- Existing copies become thin forwarders or are removed, with no change to any measured output.
- Unit tests for the entry's edge cases; zero-allocation proof for every query-side function.

### 1.3 Non-Goals
- No change to traversal order, BVH layout, or any `Query()` contract (`SpatialIndex` set-exact parity stays as is).
- No new geometry features (no oriented-box intersection, no convex hulls).
- No edits to the todo entry checkboxes; the orchestrator links this plan.

---

## 2. Architectural Principles & Golden Rules
- **One definition per primitive.** A duplicate after Stage 2 is a defect, checked by grep (Stage 3, Item 12).
- **Numeric contract before code.** Each migrated primitive keeps its current precision and return type unless a decision in Section 6 says otherwise. Mixing float and double silently changes SAH costs and cache keys.
- **Header-only hot path.** Functions used per ray or per box are `inline`/`constexpr` in the header; `Geometry.cpp` holds only non-trivial code (the covariance accumulator and anything with a loop-carried state).
- **No heap allocation** in any function callable from `Query()`, traversal, or per-frame code (verified with `tests/NoAllocTestHarness.hpp`).

---

## 3. Verified Baseline
- `include/nosp/math/` and `src/math/` do not exist yet.
- `SymmetricEigen3` already satisfies the entry's "symmetric 3x3 eigen solver" sub-task with a scale-relative exit and a zero-matrix guard. Only its location and the degenerate-case tests are open.
- `SlabTestInv` documents IEEE-safe handling of parallel axes (`inf`, never NaN). The entry's "axis-parallel rays" test is therefore a regression test of existing behaviour, not new code.
- `TriIntersect` is double-sided and documents its return convention (`t >= 0` on hit, `-1` on miss). Its epsilon lives in `TraversalKernel.cpp`; this plan does not quote it, and Stage 1, Item 3 records it in the header.
- `BasisQuatFromLookAt` already implements the frozen convention and is pinned by goldens in the camera tests (`test_camera_quaternion`, as its header states). The entry's round-trip requirement (`||q1 - q2|| < 1e-6`) is what Stage 3 adds.

---

## 4. Staged Implementation Breakdown

### Stage 1: Header Contracts & Numeric Policy
- [ ] **Stage 1, Item 1:** Write `include/nosp/math/Geometry.hpp` with the signatures below (namespace `nosp::math`; `constexpr`/`noexcept` where legal; `std::span` for batches):
  - `BoundingBox EmptyBox() noexcept` (min = +inf, max = -inf), `bool IsEmpty(const BoundingBox&) noexcept`
  - `BoundingBox UnionBox(const BoundingBox&, const BoundingBox&) noexcept`, `BoundingBox ExpandByPoint(const BoundingBox&, Vector3) noexcept`
  - `float SurfaceArea(const BoundingBox&) noexcept`, `float Volume(const BoundingBox&) noexcept`, `float OverlapVolume(const BoundingBox&, const BoundingBox&) noexcept`
  - `BoundingBox TransformAABB(const BoundingBox& local, const Matrix& m) noexcept` (Arvo's method)
  - `struct SlabInterval { float tmin; float tmax; bool hit; }` and `SlabInterval RaySlab(Vector3 origin, Vector3 invDir, const BoundingBox&, float tMax) noexcept`, reusing the `SlabTestInv` semantics
  - `float RayTriangle(Vector3 origin, Vector3 dir, const Triangle&) noexcept` (returns `t >= 0` or `-1`), epsilon documented in the header
  - `struct Plane { Vector3 normal; float distance; }` with `SignedDistance`, plus `float NormalizedToWorldOffset(...)` / `WorldToNormalizedOffset(...)` for axis-aligned and oriented planes (the mapping's current home must be located at implementation time; it is not in this plan's read set)
  - `Covariance3x3(std::span<const Vector3> points, Vector3& centroid) noexcept` (accumulation in double; returns the 3x3 matrix)
- [ ] **Stage 1, Item 2:** Decide the layout with `scripts-specialization-scaffolding` (directory, include guard, namespace). Record the decision in Section 6.
- [ ] **Stage 1, Item 3:** Freeze the precision policy for each primitive (Section 6, Q1) and copy the current epsilon of `TriIntersect` into the header comment, so Stage 2 changes nothing numerically without a recorded decision.

### Stage 2: Implementation & Migration
- [ ] **Stage 2, Item 4 (`aabb-ops`):** Implement `EmptyBox`, `UnionBox`, `ExpandByPoint`, `SurfaceArea`, `Volume`, `OverlapVolume`, `TransformAABB` in `Geometry.hpp`. Turn `MeshSplitter::SurfaceArea` and `OverlapVolume` into forwarders. Replace `BinnedSAHSplitter.cpp:64` and `ViewpointMetricProfiler.cpp:178` with the shared function, keeping their current return type through a documented cast if Q1 says so. Replace the two `TransformAABB` copies.
- [ ] **Stage 2, Item 5 (`ray-aabb-slab`):** Implement `RaySlab` with a precomputed `invDir`. Keep `detail::SlabTestInv` as a forwarder so the traversal kernel stays inline and its timing does not change. Migrate callers only if Stage 3, Item 11 shows no regression.
- [ ] **Stage 2, Item 6 (`ray-triangle`):** Move the Möller–Trumbore body into `RayTriangle`; `detail::TriIntersect` forwards to it. The return convention and epsilon do not change.
- [ ] **Stage 2, Item 7 (`plane-ops`):** Add `math::Plane`. Make `FrustumPlane` an alias or a forwarder (it has the same layout today: `normal`, `distance`, `SignedDistance`). Add the normalized-to-world offset mapping for axis-aligned and oriented planes, using the existing mapping found at implementation time.
- [ ] **Stage 2, Item 8 (`quaternion-utils`):** Either re-export `BasisQuatFromLookAt` from `nosp/math/` or move it there (Q3). The canonicalisation (w >= 0) and the frozen convention stay bit-identical; `CameraQuaternion.hpp` keeps its public names.
- [ ] **Stage 2, Item 9 (`covariance-3x3`):** Add the centroid-covariance accumulator in `Geometry.cpp`. Point `SymmetricEigen3` at `nosp/math/` (move, not rewrite; `PCAOrientedIndex` and `ComputePcaFrame` keep their results). Document the degenerate-input behaviour (zero matrix, repeated eigenvalues, coplanar and colinear sets).

### Stage 3: Verification & Duplicate Removal
- [ ] **Stage 3, Item 10:** `tests/math/test_geometry.cpp`: box union/empty/overlap/area edge cases; slab hit, miss, and axis-parallel rays with an exact zero direction component (no NaN); triangle hit, miss, back-face, and near-epsilon; plane signed distance and offset mapping; quaternion round trip `||q1 - q2|| < 1e-6` and canonical w >= 0; covariance of a single point, identical points, a coplanar set, and a colinear set.
- [ ] **Stage 3, Item 11:** Zero-allocation check: each query-side function runs inside the `NoAllocTestHarness` scope with no allocations counted. Benchmark the migrated slab and triangle paths against the pre-migration numbers; any regression above noise blocks the forwarding change.
- [ ] **Stage 3, Item 12:** Duplicate audit: `grep` for the removed function bodies (`SurfaceArea`, `BoxSurfaceArea`, `TransformAABB`, `MakeEmptyBox`, the old Möller–Trumbore loop) must return only forwarders or nothing. Existing suites that exercise `MeshSplitter`, `BinnedSAHSplitter`, `ViewpointMetricProfiler`, `PCAOrientedIndex`, `SplitFamily` and the camera quaternion goldens must pass without changed expected values.

---

## 5. Definite Acceptance Criteria
1. `include/nosp/math/Geometry.hpp` exists, and every entry sub-task (`aabb-ops`, `ray-aabb-slab`, `ray-triangle`, `plane-ops`, `quaternion-utils`, `covariance-3x3`) maps to a named function in it or to a documented forwarder.
2. `tests/math/test_geometry.cpp` covers each edge case listed in Stage 3, Item 10, and passes.
3. Zero heap allocations in every query-side function (Stage 3, Item 11).
4. No migrated caller changes its numeric output: existing goldens and suites pass with unchanged expected values.
5. The duplicate audit in Stage 3, Item 12 finds no second definition of a listed primitive.
6. The `covariance-3x3` degenerate cases are asserted, not only documented.

---

## 6. Open Questions (for owner decision)

- **Q1 Precision and return type of box area.** Options:
  (a) float return, double internal (matches `MeshSplitter::SurfaceArea`; BinnedSAH and the metric profiler cast);
  (b) double return everywhere (changes SAH cost comparisons at the last bit);
  (c) two named functions, one per precision, with the shared body.
- **Q2 Empty-box and degenerate policy.** `SurfaceArea` returns 0 for an empty or inverted box (current `MeshSplitter` rule). Confirm this is the rule for all callers, including the metric profiler, which may rely on a different value.
- **Q3 Quaternion home.** Options: (a) keep `BasisQuatFromLookAt` in `nosp/camera/` and re-export from `nosp/math/`; (b) move it to `nosp/math/` and keep the camera names as aliases; (c) leave it alone and close the sub-task as satisfied by the camera module. The entry's wording allows any of these.
- **Q4 Sub-task `covariance-3x3` ownership.** The solver is already shared. Is the accumulator the only new work, or does the entry expect a second solver? This plan assumes the first.
- **Q5 Frustum type.** Should `FrustumPlane` become `math::Plane` (a breaking include change in `SpatialIndex.hpp`), or stay as a spatial alias?
- **Q6 Test directory.** `tests/math/` does not exist. Confirm the name and CMake registration pattern, or put the tests under `tests/spatial/`.

---

## 7. Execution Status
- Stage 1: not started.
- Stage 2: not started.
- Stage 3: not started.

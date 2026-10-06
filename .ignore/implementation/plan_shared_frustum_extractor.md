# Implementation Plan: Shared Frustum Extractor (Headless Gribb–Hartmann Module)

**Feature Name:** `shared-frustum-extractor`
**Plan Status:** 🟡 Planned
**Target Files:**
- `include/nosp/render/FrustumExtractor.hpp` (new header contract)
- `src/render/FrustumExtractor.cpp` (new implementation)
- Call sites to migrate: `src/render/InstancedRendererDemo.cpp`, `src/render/PartitionGizmoDemo.cpp`, `src/spatial/NOSPNeuralIndexDemo.cpp`, `src/spatial/OrientedSplitDemo.cpp`, `src/spatial/TinyBVHDemo.cpp`, `src/benchmark/BenchmarkGuiDemo.cpp`
- `CMakeLists.txt` (new CTest target only; the `.cpp` joins `NOSP_CORE_SOURCES` via the existing glob)
- `tests/render/test_frustum_extractor.cpp` (new test)
**Architectural References:**
- Backlog entry: `shared-frustum-extractor` in `.ignore/todo/todo.md` (line 242)
- `.ignore/architectural_solution.md` §3.5 — Camera Frustum Extraction + standardized AABB–frustum test shared across all backends
- `.agents/AGENTS.md` — "Fairness & Oracle Validation in Benchmarks": all spatial backends must use the exact same shared frustum extraction

---

## 1. Problem Statement & Scope

### 1.1 Problem
Gribb–Hartmann frustum extraction is hand-copied into at least six translation units — each demo/benchmark builds its own `FrustumFromCamera(Camera3D, ...)` from `GetCameraMatrix` + `MatrixPerspective` + row extraction. The copies drift (different near/far/aspect conventions), none is reusable from a headless Google Benchmark run by design, and the fairness rule in `.agents/AGENTS.md` (identical frustum for every backend) is only true by coincidence of duplicated code.

### 1.2 Scope
- One pure, headless module: `ComputeViewProjection` + plane extraction producing 6 normalized planes in the order Left, Right, Bottom, Top, Near, Far.
- Explicit matrix construction (`MatrixLookAt` + `MatrixPerspective`); never read `rlgl` or other GL state.
- Document that `nosp::spatial::Frustum::Intersects` (p-vertex) is conservative — acceptable because every backend shares it.
- Repoint the six duplicate call sites at the shared function; add the 10k-point clip-space agreement test.

### 1.3 Non-Goals
- No move of the `Frustum`/`FrustumPlane` types themselves (they live in `include/nosp/spatial/SpatialIndex.hpp`; relocating them is `scripts-specialization-scaffolding`'s `interface-header-split`).
- No change to the AABB–frustum intersection math, no renderer/GPU work, no benchmark re-runs beyond tests.
- Proceeds independently of the pending `core-geometry-math` Depends-on (scoped assumption: extraction needs only Raylib `Matrix` math, so it is not blocked).

## 2. Architectural Principles & Golden Rules
- **One implementation, every consumer:** baselines, benchmarks, profiler, renderer — one function, zero local copies.
- **Headless by construction:** pure matrix math; a frustum must be computable with no window and no GL context.
- **Explicit over implicit:** build view/projection from named Raylib primitives; never sample framework state.
- **Conservative and shared:** the p-vertex test stays acceptable precisely because all backends use the same frustum (fairness rule).

## 3. Already-Implemented / Baseline State
- `Frustum`/`FrustumPlane` exist in `include/nosp/spatial/SpatialIndex.hpp` (lines 12/21, `nosp::spatial`) with the conservative p-vertex `Intersects`.
- Six live duplicates verified: `InstancedRendererDemo.cpp:122` (documents the inward-normal convention: inside ⇒ `SignedDistance >= 0`), `PartitionGizmoDemo.cpp:51`, `NOSPNeuralIndexDemo.cpp:53`, `OrientedSplitDemo.cpp:60`, `TinyBVHDemo.cpp:40`, `BenchmarkGuiDemo.cpp:227`.
- Tests currently synthesize frusta locally (`tests/spatial/test_pca_oriented_index.cpp`, `test_oriented_tree_wrapper.cpp`, `test_baseline_static_partitioner.cpp`) — they prove the extraction is context-free already.
- `include/nosp/render/FrustumExtractor.hpp` and `src/render/FrustumExtractor.cpp` do not exist.
- `CMakeLists.txt` `file(GLOB_RECURSE NOSP_CORE_SOURCES ...)` excludes only `*Demo.cpp`, `*DatagenMain.cpp`, `*BenchmarkMain.cpp` — a new `src/render/FrustumExtractor.cpp` is picked up automatically; only the test target needs CMake registration.
- `include/nosp/spatial/ViewpointMetricProfiler.hpp` already documents Gribb–Hartmann frustum building in its contract comment — a consumer waiting for the shared module.

## 4. Staged Implementation Breakdown

### Stage 1: Header Contract
- **Stage 1, Item 1 (`matrix-builder`):** Declare in `include/nosp/render/FrustumExtractor.hpp`: `Matrix ComputeViewProjection(const Camera3D&, float aspect, float nearPlane, float farPlane)` — pure function composing `MatrixLookAt(position, target, up)` and `MatrixPerspective(fovy, aspect, near, far)` explicitly; documented headless-safe, no `rlgl` reads (`matrix-builder`).
- **Stage 1, Item 2 (`plane-extraction`):** Declare `Frustum ExtractFrustum(const Camera3D&, float aspect, float nearPlane, float farPlane)` (plus an overload taking the composed view-projection matrix) returning 6 normalized planes ordered Left, Right, Bottom, Top, Near, Far, with doc comments stating the inward-normal convention and conservative p-vertex semantics (`plane-extraction`).

### Stage 2: Core Algorithm & Migration
- **Stage 2, Item 1 (`plane-extraction`):** Implement Gribb–Hartmann row extraction against Raylib's column-major `Matrix` layout; reuse the existing normalization behavior (`1/len` with an epsilon floor) proven in `InstancedRendererDemo.cpp`; all six planes normalized (`plane-extraction`).
- **Stage 2, Item 2 (`orthographic-support`):** Handle `CAMERA_ORTHOGRAPHIC` correctly via the parallel-projection matrix, or reject it with an assertion — pick one, document the choice in the header (`orthographic-support`).
- **Stage 2, Item 3:** Replace the six local `FrustumFromCamera` copies with calls to the shared function and delete the duplicates; opportunistic-only migration for the three tests that synthesize frusta locally (scoped assumption: tests may keep local synthesis until touched, the fairness rule binds live backends, not test scaffolding).

### Stage 3: Verification
- **Stage 3, Item 1:** New `tests/render/test_frustum_extractor.cpp` registered in `CMakeLists.txt` with `add_test`: known inside/outside points (near/far/left/right corners) plus the entry's headline check — 10k random points, inside/outside classification from the extracted planes vs clip-space `|x|,|y|,|z| ≤ w` on the same view-projection matrix (`plane-extraction` verification).
- **Stage 3, Item 2:** Full `ctest --output-on-failure` stays green; build all demo/benchmark targets that migrated.
- **Stage 3, Item 3:** Deduplication proof: a grep for `FrustumFromCamera` finds only migrated call sites referencing the shared extractor (no remaining local row-extraction bodies).

## 5. Definite Acceptance Criteria
1. An inside/outside test on 10k random points agrees 100% with clip-space `|x|,|y|,|z| ≤ w` evaluation (its `Done when`).
2. Exactly one implementation of Gribb–Hartmann extraction exists in `src/`; the six demo/benchmark copies are deleted.
3. The extractor is provably headless: the test builds frustums with no window/GL context, and no `rlgl`/`GetCameraMatrix` state read appears in the module.
4. Planes are normalized and ordered Left, Right, Bottom, Top, Near, Far; orthographic handling is implemented or asserted, as documented.
5. All migrated targets build and the full CTest suite passes.

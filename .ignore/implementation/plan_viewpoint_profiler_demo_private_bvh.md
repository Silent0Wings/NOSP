# Implementation Plan: Viewpoint Profiler Demo Private BVH (Retire FlatBvhBuilder)

**Feature Name:** `viewpoint-profiler-demo-private-bvh`
**Plan Status:** 🟡 Planned
**Target Files:**
- `src/camera/ViewpointProfilerDemo.cpp`
- `CMakeLists.txt` (target `nosp_viewpoint_profiler_demo`)
- `src/spatial/SplitConstrainedBuilder.cpp`, `src/spatial/MeshSplitter.cpp`, `src/spatial/TraversalKernel.cpp` (link-line sources — no source changes expected)
**Architectural References:**
- Backlog entry: `viewpoint-profiler-demo-private-bvh` in `.ignore/todo/todo.md`

## 1. Problem Statement & Scope

### 1.1 Problem
`ViewpointProfilerDemo.cpp` carries a second, unverified BVH construction: a private `FlatBvhBuilder` (object-median split, leaf size 4) with `Emit`/`EmitForcedRoot` at lines 240–367, used at line 743 to score poses. Its own comments (lines 29, 240) admit the reason — the `nosp_viewpoint_profiler_demo` CMake target does not link the production `SplitConstrainedBuilder` — so the demo's trees can silently disagree with what the rest of the repo measures: median-split vs. binned SAH, "probably correct" because it honours the sibling-adjacent child layout, with nothing asserting it. The same pattern was just retired from `tests/spatial/test_view_aligned_splitter.cpp`.

### 1.2 Scope
- Link the production builder into `nosp_viewpoint_profiler_demo` and delete the private builder (entry sub-task `link-the-repo-builder`).
- Keep the conditional fallback sub-task `parity-if-it-must-stay` only if linking proves blocked; record the decision.

### 1.3 Non-Goals
- No changes to `SplitConstrainedBuilder` or `TraversalKernel` themselves.
- No demo feature changes (metrics, output format) beyond the tree-construction source.
- No test-suite changes unless the `parity-if-it-must-stay` branch is taken.

## 2. Architectural Principles & Golden Rules
- **One builder, one truth:** pose scoring uses `SplitConstrainedBuilder::BuildDefaultSAH` / `BuildWithSplit` — the exact construction every benchmark and test measures.
- **Mirror an existing link closure:** the working examples are `nosp_view_depth_tests` (`CMakeLists.txt:543-551`) and `nosp_neural_runtime_demo` (`CMakeLists.txt:752-763`); copy their source closure rather than inventing one.
- **Link line is part of the contract:** the demo's "frozen link line" comment dies with the private builder — comments must not justify divergence.
- **Build stays clean:** new sources are added under the target's existing guarded `if(EXISTS ...)` block; no new third-party dependencies.

## 3. Already-Implemented / Baseline State
- `src/camera/ViewpointProfilerDemo.cpp`: private `FlatBvhBuilder` struct at line 245, `EmitForcedRoot` at line 320, build call at line 743; explanatory comments at lines 29 and 240 stating the target does not link the production builder.
- `CMakeLists.txt:807-822`: `nosp_viewpoint_profiler_demo` compiles exactly `ViewpointProfilerDemo.cpp`, `OrbitRig.cpp`, `ViewpointMetricProfiler.cpp`, `TraversalKernel.cpp` — the production builder is absent.
- Closure evidence: `SplitConstrainedBuilder.cpp` includes `include/nosp/spatial/MeshSplitter.hpp` (ClassifyTriangles, SurfaceArea) — so the real closure beyond the entry's named pair is `SplitConstrainedBuilder.cpp` **plus** `MeshSplitter.cpp`; `TraversalKernel.cpp` is already in the target. `nosp_view_depth_tests` (lines 543–551) links `MeshSplitter.cpp` + `SplitConstrainedBuilder.cpp` + `TraversalKernel.cpp` and is green under CTest (`view_aligned_depth_slicing`).
- Production behavior is pinned by `tests/spatial/test_split_constrained_builder.cpp` and `tests/spatial/test_traversal_kernel.cpp` (both registered, green).
- `SplitConstrainedBuilder.cpp` compiles x86-64 SSE1 via `<immintrin.h>` with no extra link libraries (as used by the existing targets).

## 4. Staged Implementation Breakdown

### Stage 1: API Mapping & Link Design
- **Stage 1, Item 1:** Map every private-builder use in the demo (construct tree from triangles → pose-scoring ray queries) onto the production surface: `SplitConstrainedBuilder::BuildDefaultSAH` for the default tree, `BuildWithSplit` where a forced root was used, `TraversalKernel` query entry points (the same call shapes `tests/spatial/test_view_aligned_splitter.cpp` uses); list the exact replacement call sites (the struct at 245, `EmitForcedRoot` at 320, use at 743).
- **Stage 1, Item 2:** Decide the branch: default is `link-the-repo-builder`; invoke `parity-if-it-must-stay` only if linking fails for a concrete reason (e.g. an unresolvable symbol closure beyond MeshSplitter/SplitConstrainedBuilder/TraversalKernel) — record why in this plan's Execution Status.

### Stage 2: Link & Delete
- **Stage 2, Item 1 (`link-the-repo-builder`):** In `CMakeLists.txt`, add `src/spatial/SplitConstrainedBuilder.cpp` and `src/spatial/MeshSplitter.cpp` to the `nosp_viewpoint_profiler_demo` source list inside its existing `if(EXISTS ...)` block (`TraversalKernel.cpp` is already there).
- **Stage 2, Item 2:** In `src/camera/ViewpointProfilerDemo.cpp`, delete `FlatBvhBuilder`, `Emit`, `EmitForcedRoot`, the helper scaffolding they alone use, and the line 29/240 "cannot link" comments; route pose scoring through the production builder + `TraversalKernel`, preserving the demo's metrics and output format.
- **Stage 2, Item 3 (`parity-if-it-must-stay`, conditional):** Only if Stage 1 chose this branch: keep the local builder, add a seeded-mesh parity check (asserting identical ray hits — not identical trees) against `SplitConstrainedBuilder` in `tests/spatial/`, and reference it from the demo's header comment.

### Stage 3: Verification
- **Stage 3, Item 1 (grep gate):** `FlatBvhBuilder` and `EmitForcedRoot` match zero lines in `src/camera/ViewpointProfilerDemo.cpp` (or, on the parity branch, the builder is present *and* the parity test cites it).
- **Stage 3, Item 2:** Build `nosp_viewpoint_profiler_demo` and run it on a fixed input — pose scores print for the run and the executable exits 0 without crashing (the demo's scoring path exercises the newly linked builder).
- **Stage 3, Item 3:** Full CTest green (`test_split_constrained_builder`, `test_traversal_kernel`, `view_aligned_depth_slicing` prove the production builder is unaffected); configure with the new sources present on a clean build directory to prove the link line resolves.

## 5. Definite Acceptance Criteria
1. The demo contains no private BVH construction (entry Done-when, first half): grep finds zero `FlatBvhBuilder`/`Emit`/`EmitForcedRoot` definitions in `src/camera/ViewpointProfilerDemo.cpp`.
2. `nosp_viewpoint_profiler_demo` builds with `SplitConstrainedBuilder.cpp` + `MeshSplitter.cpp` + `TraversalKernel.cpp` linked and scores poses through the production binned-SAH builder; the run exits 0.
3. Alternative branch (only if taken): the local builder remains *and* its output is test-gated against `SplitConstrainedBuilder` with a seeded identical-ray-hits parity test (entry Done-when, second half) — the taken branch is recorded in this plan's Execution Status.
4. Full CTest green; no behavior change to the demo's reported metrics beyond tree-construction differences attributable to the production builder.

## Execution Status (2026-10-16)

- Branch taken: `link-the-repo-builder` (linking needed only MeshSplitter.cpp + SplitConstrainedBuilder.cpp).
- Stage 2 Items 1-2 done; Item 3 not needed.
- Smoke `--smoke 30` exits 0. Pixel parity vs the median-split build: 13,131 px differ, all in the HUD numbers, the cost-curve panel and one orbit sample (winning axis Y -> X); heat map, bunny, rays and coverage identical (closest hits unchanged). Root cause: binned SAH trees (primaryCost 8935 -> 7137 on the smoke frame).
- Open: V-L09 fresh in-window look.

# Implementation Plan: Bunny Loader Duplication in Demos (One Loader, No Silent Fallback)

**Feature Name:** `bunny-loader-duplication-in-demos`
**Plan Status:** 🟡 Planned
**Target Files:**
- `src/spatial/MeshSplitterDemo.cpp`, `src/spatial/OrientedSplitDemo.cpp`, `src/spatial/OptimalSliceEvaluatorDemo.cpp`
- `src/camera/OrbitRigDemo.cpp`, `src/camera/ViewpointProfilerDemo.cpp`
- `src/render/PartitionGizmoDemo.cpp`, `src/render/TelemetryHudDemo.cpp`
- `src/neural/NeuralRuntimeDemo.cpp`
- `include/nosp/render/MeshAsset.hpp`, `src/render/MeshAsset.cpp` (the shared loader)
- `CMakeLists.txt` (link the loader into the eight demo targets)
- `tests/render/test_mesh_asset.cpp`
**Architectural References:**
- Backlog entry: `bunny-loader-duplication-in-demos` in `.ignore/todo/todo.md`
- `.agents/AGENTS.md` §Directory Roles item 3 — canonical target mesh `external/3d/bunny.obj.txt` (`.txt` because `*.obj` is git-ignored), parse as OBJ directly; design intent `.ignore/design_intent.md`

## 1. Problem Statement & Scope

### 1.1 Problem
Eight demo executables each define a private `LoadBunnyOrSyntheticScene()`: an inline `sscanf` OBJ parser over three hardcoded relative paths (`external/3d/bunny.obj.txt`, `../...`, `../../...`) that silently falls back to `BuildSyntheticScene()` whenever the file is missing or parses empty. The shared loader `nosp::render::LoadBunnyMesh()` — walk-up path resolution (`ResolveAssetPath`), a `MeshLoadResult` with an explicit `ok` flag, and header documentation stating absence "should [be treated] as an error, not fall back to a synthetic mesh" — already exists and is used by tests and `nosp_datagen`, yet not one demo uses it. This duplication is exactly what let the false "no `.obj` asset" claim survive review: eight binaries were rendering a stand-in while the asset sat present the whole time.

### 1.2 Scope
- Replace all eight private copies with `nosp::render::LoadBunnyMesh()` (entry sub-task `migrate-demos-to-meshasset`).
- Replace the synthetic fallback with an explicit error path (entry sub-task `remove-silent-fallback`).
- Link the loader source into the eight demo targets in `CMakeLists.txt`.

### 1.3 Non-Goals
- No changes to `MeshAsset` loader semantics (already correct) or to `nosp_datagen`/tests that use it.
- No removal of synthetic fixtures in `tests/` (test fixtures are not demo loaders).
- No demo feature changes beyond mesh acquisition (normalization behavior is preserved, sourced from `MeshAsset` where applicable).

## 2. Architectural Principles & Golden Rules
- **One loader, one truth:** the asset named by a demo is the asset it renders; a missing asset is reported, never papered over.
- **Walk-up resolution only:** `ResolveAssetPath` (CTTest-safe, works from build-tree cwd) replaces the ad-hoc `../..` guesses.
- **Fail fast with a message:** missing/empty bunny ⇒ stderr message naming `external/3d/bunny.obj.txt` and non-zero exit — no different scene.
- **CMake guards, no bare includes:** loader sources added via the existing `EXISTS`-guarded pattern so configuration stays valid pre-migration.
- **Reference hygiene:** the eight exact files and the shared loader are the only paths touched.

## 3. Already-Implemented / Baseline State
- The eight private copies are confirmed at: `MeshSplitterDemo.cpp:107`, `OrientedSplitDemo.cpp:112`, `OptimalSliceEvaluatorDemo.cpp:171`, `NeuralRuntimeDemo.cpp:170`, `OrbitRigDemo.cpp:65`, `PartitionGizmoDemo.cpp:103`, `TelemetryHudDemo.cpp:123`, `ViewpointProfilerDemo.cpp:184` — each with its own OBJ parsing loop and `BuildSyntheticScene()` fallback (verified pattern in `MeshSplitterDemo.cpp:105-144`).
- Shared loader: `include/nosp/render/MeshAsset.hpp` line 143 `LoadBunnyMesh(startDir = {})` returning `MeshLoadResult { mesh, path, ok }` (lines 112–116); `src/render/MeshAsset.cpp` line 309 resolves via `ResolveBunnyAssetPath` (walk-up) then `LoadObjMesh` — `ok == false` when absent, no substitution.
- Loader already consumed by `tests/render/test_mesh_asset.cpp` and `tests/spatial/test_bunny_view_depth_headroom.cpp`; `nosp_datagen` already links `src/render/MeshAsset.cpp` through `NOSP_MESH_ASSET_SOURCES`.
- `CMakeLists.txt:1058-1061` defines `NOSP_MESH_ASSET_SOURCES` (guarded) but appends it only to `nosp_datagen` (line 1074); the variable is defined **after** the eight demo targets are declared, so the definition must be hoisted before the demo block (or each target gets its own guarded append).
- No demo currently includes `LoadBunnyMesh` (grep: zero consumers outside tests/datagen).

## 4. Staged Implementation Breakdown

### Stage 1: Inventory & Link Strategy
- **Stage 1, Item 1:** Table the eight demos: private loader line, synthetic-fallback function names (`BuildSyntheticScene` and any per-file variants), whether the fallback is used anywhere besides the loader, and how each demo normalizes the mesh today (center/scale), so migration preserves framing.
- **Stage 1, Item 2:** Decide the CMake mechanism: hoist the `NOSP_MESH_ASSET_SOURCES` definition above the first demo target and append it to all eight targets (preferred, single source), or add guarded `src/render/MeshAsset.cpp` lines per target; record the choice.

### Stage 2: Migration & Error Path
- **Stage 2, Item 1 (`migrate-demos-to-meshasset`):** In each of the eight demos, delete the private OBJ parser and replace `LoadBunnyOrSyntheticScene()` with a call to `nosp::render::LoadBunnyMesh()`, converting `MeshData` to the demo's triangle span using the demo's existing framing (or `MeshNormalization` from `MeshAsset.hpp` where equivalent), keeping rendering behavior identical when the asset is present.
- **Stage 2, Item 2 (`remove-silent-fallback`):** On `!result.ok` (or zero triangles): print an explicit message naming `external/3d/bunny.obj.txt` and exit non-zero — delete `BuildSyntheticScene()` from each demo (after confirming it has no other caller from Stage 1, Item 1).
- **Stage 2, Item 3:** Apply the Stage 1 CMake choice and configure + build all eight demo targets.

### Stage 3: Verification
- **Stage 3, Item 1 (grep gate):** `LoadBunnyOrSyntheticScene` matches zero files under `src/`; `BuildSyntheticScene` matches zero files under `src/` (entry Done-when: no demo defines its own OBJ parser or synthetic fallback).
- **Stage 3, Item 2 (positive path):** Launch a migrated demo from the build tree (CTest-style cwd) — it renders the canonical bunny, and its printed/observed triangle counts match `tests/render/test_mesh_asset.cpp`'s canonical geometry assertions; where a demo has `--smoke <frames>`, it exits 0.
- **Stage 3, Item 3 (negative path):** Add/extend a `tests/render/test_mesh_asset.cpp` case asserting `LoadBunnyMesh` with a bogus start directory returns `ok == false` with an empty mesh (no synthetic substitution at the shared loader), and manually confirm one demo's missing-asset message + non-zero exit; full CTest green.

## 5. Definite Acceptance Criteria
1. Grep over `src/` finds zero definitions of `LoadBunnyOrSyntheticScene` and zero synthetic-fallback builders in the eight demos (entry Done-when, first half).
2. All eight demo targets build via CMake and launch, rendering the canonical bunny from `external/3d/bunny.obj.txt` (verified against `tests/render/test_mesh_asset.cpp`'s expected geometry counts).
3. Removing/renaming the bunny asset makes a demo print a clear error naming `external/3d/bunny.obj.txt` and exit non-zero instead of rendering a different scene (entry Done-when, second half); the shared loader's `ok == false` contract is pinned by test.
4. Full CTest green; demo smoke runs (where supported) exit 0; no files outside the Target Files list change.

# Implementation Plan: Mesh Asset Pipeline (Headless CPU Mesh Loading)

**Feature Name:** `mesh-asset-pipeline`
**Plan Status:** 🟢 Completed — all five stages implemented and verified. `nosp_mesh_asset_tests` passes 62 checks; the full CTest suite is 38/38 green (36 baseline + `mesh_asset_pipeline` + `bunny_view_depth_headroom`), and the Python suite passes 121 with 3 skipped under `tools\training\.venv`. The entry's Done-when is checkable directly: `build\bin\nosp_datagen.exe --check-mesh` prints `vertices 2503`, `triangles 4968`, `rejectedFaces 0`, the AABB and `radius 0.124688`, creates no window, and exits 0.
**Target Files:**
- `include/nosp/render/MeshAsset.hpp` (New Header — contract frozen before implementation)
- `src/render/MeshAsset.cpp` (New Implementation)
- `include/nosp/render/MeshAssetSha256.hpp` / `tools/` helper (digest verification)
- `tests/render/test_mesh_asset.cpp` (New Unit & Asset-Pin Test)
- `scripts/setup_dependencies.ps1` (Asset acquisition + SHA-256 verification)
- `assets/models/` (Contrasting meshes + license note)
- `src/spatial/DatagenMain.cpp` (Headless load report — the entry's Done-when)
- `CMakeLists.txt` (Target registration)
**Architectural References:**
- Master Design Intent: [`.ignore/design_intent.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/design_intent.md) §3 ("Target Mesh: Stanford Bunny (Canonical Asset)"), §3.1 (handling notes)
- Backlog entry: [`.ignore/todo/todo.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/todo/todo.md) `mesh-asset-pipeline`
- Consumer blocked by this: `measure-view-depth-traversal-headroom` → closes acceptance criterion 3 of [`.ignore/implementation/plan_view_aligned_depth_slicing.md`](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_view_aligned_depth_slicing.md) §4

---

## 0. Why this plan exists (and a correction to the backlog)

The `view-aligned-depth-slicing` entry records its `>= 15%` traversal-reduction criterion as **not evaluable**, stating that "the Stanford Bunny it names is not loadable in this repo (no `.obj` asset)". **That statement is false and this plan's first act is to correct it.**

Verified on disk before writing any code:

| Claim | Measured value | Verdict |
|---|---|---|
| Asset exists | `external/3d/bunny.obj.txt`, 205,917 bytes | Present |
| SHA-256 prefix `e4bfe098950c61c4` | `e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c` | Exact match |
| 2,503 vertices / 4,968 triangles | 2,503 `v` records / 4,968 `f` records | Exact match |
| AABB extents 0.1552 × 0.1537 × 0.1204 | 0.155159 × 0.153686 × 0.120394 | Match within 1e-4 |
| AABB center (−0.0168, 0.1102, −0.0015) | (−0.016801, 0.110153, −0.001482) | Match within 1e-4 |
| `R = 0.1247` | 0.124688 | Match within 1e-4 |
| +Y up, y ∈ [0.0333, 0.1870] | y ∈ [0.033310, 0.186996] | Match |

What is *true* is narrower and different: **no test suite loads it.** Eight demo executables (`MeshSplitterDemo`, `OrientedSplitDemo`, `OptimalSliceEvaluatorDemo`, `NeuralRuntimeDemo`, `OrbitRigDemo`, `PartitionGizmoDemo`, `TelemetryHudDemo`, `ViewpointProfilerDemo`) each carry a private, duplicated `LoadBunnyOrSyntheticScene()` that falls back to a synthetic scene, and — because CTest runs suites with the working directory set to the build tree — no suite can reach the file. So the real defect is not a missing asset; it is a missing *pipeline*: one loader, reachable from a test, with no fallback that can silently substitute different geometry for the asset a criterion names.

## 1. Problem Statement & Scope

### 1.1 What breaks without this
Raylib's `LoadModel` dispatches on the file extension, so it rejects `bunny.obj.txt` outright, and it uploads to the GPU, so it requires `InitWindow`. Slicing, traversal and dataset generation need the opposite: positions on the CPU in a process with no window. Every consumer that needs the bunny therefore either reimplements an OBJ parser or silently substitutes a synthetic mesh — and a substituted mesh makes any "measured on the bunny" claim unfalsifiable.

### 1.2 Scope
In scope: extension-agnostic OBJ parsing, CPU triangle-soup extraction from both indexed and non-indexed `Mesh` layouts, build-tree-safe asset path resolution, scale-aware epsilons, a move-only RAII `ModelHandle`, optional unit-sphere normalization, reproducible asset acquisition, and the `nosp_datagen` headless load report.
Out of scope: GPU upload helpers, texture/material loading, `.gltf`/`.msh` parsers, and migrating the eight demos onto this loader (recorded as follow-up work; see §5).

## 2. Contract (frozen in `include/nosp/render/MeshAsset.hpp`)

The header is written and frozen BEFORE implementation, because two independent workstreams (the loader and the real-mesh benchmark) build against it concurrently.

- **Asset pin.** `kBunnyAssetRelativePath`, `kBunnyAssetSha256`, `kBunnyVertexCount = 2503`, `kBunnyTriangleCount = 4968`, `kBunnyBoundingRadius = 0.1247f`. The same digest is verified by `scripts/setup_dependencies.ps1` on download and by the load test on disk, so acquisition and verification cannot drift.
- **`ParseObjMesh(std::string_view) -> MeshData`.** Extension-agnostic by construction: the caller supplies bytes. Tolerates CRLF/LF, `#` comments, blank lines, leading whitespace, `v x y z` with extra components, and `v`, `v/vt`, `v//vn`, `v/vt/vn` face vertices; resolves negative relative indices; fan-triangulates polygons with more than three corners.
- **No silent drops.** `ObjParseStats` counts `malformedVertices`, `rejectedFaces` and `fanTriangulatedFaces` so every `f` record is accounted for. A load test that cannot see a dropped face is a load test that lies.
- **`MeshLoadResult { MeshData mesh; std::string path; bool ok; }`.** A file that parses to zero triangles is `ok` with an empty mesh, so "missing asset" and "asset with no geometry" stay distinguishable.
- **`ResolveAssetPath(relative, startDir = {})`.** Walks UP from the working directory until the relative path exists, so the same test passes by hand from the repository root and under CTest from the build tree. This is the specific mechanism that fixes "no suite can reach the bunny".
- **`MeshData`** holds `positions`, `triangles`, `stats`, `bounds`, plus `Center()` and `BoundingRadius()`.
- **`NormalizeToUnitSphere(MeshData&) -> MeshNormalization`.** Recentres on the bounds centre and scales the bounding-sphere radius to 1; returns the `{translation, scale}` actually applied, with `Apply`/`Invert`, so the mesh's original frame stays recoverable for a dataset manifest.
- **`MakeScaleAwareEpsilons(radius) -> ScaleAwareEpsilons`.** Derives `nearPlane`, `rayEpsilon`, `degenerateBoxExtent`, `distanceEpsilon` from `R`. A non-finite or non-positive radius yields the unit-scale fallback set, never zeros or NaNs.
- **`ExtractTriangles(const Mesh&)` / `MeshDataFromRaylibMesh(const Mesh&)`.** Handles `mesh.indices != nullptr` and the non-indexed layout; ignores trailing vertices that do not form a whole triangle rather than reading out of bounds.
- **`ModelHandle`.** Move-only; `UnloadModel` exactly once, and only for a model it owns. A default-constructed or released handle is inert, so the never-created-a-window path stays safe.

## 3. Staged Implementation Breakdown

### Stage 1 — Contract & Types (`include/nosp/render/MeshAsset.hpp`) — DONE
Header frozen as described in §2; compiles standalone (IWYU).

### Stage 2 — Implementation (`src/render/MeshAsset.cpp`)
- `obj-parser`: line-oriented parse with explicit index resolution and fan triangulation; every rejection counted.
- `path-resolution`: ancestor walk with `std::filesystem`.
- `normalization`: deterministic recentre + uniform scale; identity for an empty mesh.
- `scale-epsilons`: named ratio constants, fallback set for invalid radius.
- `triangle-extraction`: indexed and non-indexed `Mesh` layouts.
- `model-handle`: move semantics; `Release`/`Reset`; inert default state.

### Stage 3 — Asset acquisition (`scripts/setup_dependencies.ps1`, `assets/models/`)
- `bunny-download-and-verify`: download to `external/3d/bunny.obj.txt` when absent and verify SHA-256 `e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c`; a mismatch must fail loudly rather than leave a wrong mesh on disk.
- `contrasting-meshes`: two meshes with a real geometric contrast — an elongated/diagonal one (the case oriented splits should win) and a high-depth-complexity one — plus a licence note in `assets/models/README`.

### Stage 4 — Headless load path in `nosp_datagen` (entry Done-when)
`nosp_datagen` reports the loaded mesh's path, vertex count, triangle count and bounds and exits **before** any window or dataset work, so the Done-when — "loads the bunny and reports the triangle count and bounds with no window created" — is checkable by running it.

### Stage 5 — Verification (`tests/render/test_mesh_asset.cpp`)
- `asset-pin`: resolves and loads the real bunny; asserts exactly 2,503 vertices and 4,968 triangles, zero rejected faces, and AABB center/extents/R against `design_intent.md` §3 within 1e-6 (repo-documented figures) and 1e-4 (figures that are themselves rounded in the doc).
- `parser-robustness`: CRLF, comments, blank lines, `/vt/vn` face forms, negative indices, quad fan triangulation, out-of-range and malformed rejection counts, empty input.
- `path-resolution`: finds the asset from a nested directory and from the build tree; returns empty for a non-existent relative path; the CWD is restored.
- `normalization`: unit bounding-sphere radius after the transform, `Invert(Apply(v)) == v`, empty mesh identity.
- `scale-epsilons`: monotonic in `R`; invalid radii give the fallback set, all finite and positive.
- `triangle-extraction`: indexed and non-indexed layouts agree on the same geometry; trailing vertices ignored.
- `model-handle`: move construction/assignment transfer ownership exactly once; `Release` disarms; `Reset` is idempotent; a default handle unloads nothing. Asserted via an unload counter rather than by inspecting raylib internals.

## 4. Definite Acceptance Criteria

1. **Asset pin holds:** the real bunny loads to exactly 2,503 vertices / 4,968 triangles with zero rejected faces, and its AABB and radius match `design_intent.md` §3.
2. **Extension-agnostic:** `bunny.obj.txt` parses as OBJ; no code path consults the file extension.
3. **Headless:** every test in this plan passes in a process that never calls `InitWindow`. `nosp_datagen` reports the mesh with no window created.
4. **Build-tree safe:** the asset resolves under CTest from the build tree and by hand from the repository root.
5. **No silent substitution:** the load path reports failure rather than falling back to synthetic geometry, so a criterion measured "on the bunny" is falsifiable.
6. **Zero warnings** under the toolchain in use, and no regression in the existing suites.

## 5. Recorded follow-up (deliberately out of scope)

- Migrating the eight duplicated `LoadBunnyOrSyntheticScene()` demo copies onto `nosp::render::LoadBunnyMesh`.
- `.gltf` / `.msh` parsing; the asset pin currently covers OBJ only.

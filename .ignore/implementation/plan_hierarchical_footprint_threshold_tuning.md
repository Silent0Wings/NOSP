# Implementation Plan: Bunny-Orbit Footprint Measurement & Depth-Band Threshold Calibration

**Feature Name:** `hierarchical-footprint-threshold-tuning`
**Plan Status:** 🟢 Completed
**Target Files:**
- `include/nosp/spatial/HierarchicalLabeler.hpp` (`footprintSmallMax` / `footprintMediumMax` defaults + doc comment)
- `tests/spatial/test_hierarchical_labeler.cpp` (orbit measurement case + `TestClampDepth` boundary updates)
- `CMakeLists.txt` (supporting wiring: compile `src/render/MeshAsset.cpp` into `nosp_hierarchical_label_tests`)
**Architectural References:**
- Backlog entry: `hierarchical-footprint-threshold-tuning` — `.ignore/todo/todo.md` line 487, mirrored in `.ignore/todo/todo_spatial_splitting.md` line 106
- Resolved spec decision: `.ignore/todo/ambiguity/ambiguity_hierarchical_recursion.md` (qualitative mapping small/distant -> D=1, large/near -> D=3)

---

## 1. Problem Statement & Scope

### 1.1 Problem
The depth-clamp bands `footprintSmallMax = 0.06` / `footprintMediumMax = 0.30` are unvalidated defaults. The suite forces each band synthetically (thresholds pushed outside [0,1]) instead of exercising the real defaults, and the only real number ever measured is one synthetic scene at footprint 0.1641 (band D=2). Whether real bunny-orbit poses ever land in the D=1 or D=3 bands is unknown — yet the resolved spec's qualitative "small -> 1, large -> 3" behavior rides on these two floats.

### 1.2 Scope
- `measure-orbit-footprints`: record the footprint distribution across the real bunny orbit (48 poses, `rayGrid = 64`) under the current defaults.
- `band-calibration`: retune the two thresholds so near/far poses land in the intended D bands, OR document the measured distribution as the justification for keeping them.

### 1.3 Non-Goals
- No change to `ClampDepth` semantics (monotone, range-clamped, NaN-safe) or to the recursion/termination rules — only the two config defaults and their documentation.
- No change to the exporter, dataset formats, or flat pipeline.
- **Scoped assumption:** the entry names two files, but loading the real bunny inside the labeler suite requires one supporting line in `CMakeLists.txt` (`src/render/MeshAsset.cpp` into the existing `nosp_hierarchical_label_tests` target); the 48-pose enumeration is duplicated locally rather than linked from another suite.

## 2. Architectural Principles & Golden Rules
- **Config fields, not spec constants:** thresholds stay `HierarchicalLabelerConfig` fields; only their default values and comment change.
- **Measure before tuning:** no default moves without a recorded distribution from the real mesh and orbit.
- **Headless verification:** the measurement runs inside the CTest suite with no window (`ParseObjMesh` needs no `InitWindow`).
- **Determinism:** same mesh + same 48 poses + same grid -> byte-identical distribution across reruns.
- **Honest acceptance:** if the orbit cannot populate a band, that is documented — never faked with synthetic poses.

## 3. Already-Implemented / Baseline State
- `include/nosp/spatial/HierarchicalLabeler.hpp`: `footprintSmallMax = 0.06f`, `footprintMediumMax = 0.30f` with a comment declaring them CONFIG FIELDS assuming "the standard 45-degree orbit rig"; `ClampDepth(footprint, cfg)` documented as `fp < small -> minDepth`, `fp < medium -> minDepth + 1`, else `maxDepth`.
- `tests/spatial/test_hierarchical_labeler.cpp`: `CfgForcingDepth` pushes thresholds outside [0,1] so structural tests never exercise the defaults; `TestClampDepth` checks the default boundaries only with synthetic scalars (0.05 -> 1, 0.10 -> 2, 0.29 -> 2, 0.30 -> 3); `MakeGrid(camera, res = 64)` already produces the entry's 64x64 = 4096-ray grid via `ViewpointMetricProfiler::GenerateRayGrid`; scenes are all synthetic (`MakeScene`).
- `tests/spatial/test_bunny_view_depth_headroom.cpp`: proven pattern to copy — loads the bunny through `nosp/render/MeshAsset.hpp` (`kBunnyAssetRelativePath`, headless `ParseObjMesh`, no GPU) and enumerates a deterministic 48-pose orbit (equatorial/helical/polar x 16 in `GeneratePoses`), each looking at the AABB center.
- `CMakeLists.txt`: `nosp_hierarchical_label_tests` compiles the labeler/evaluator/splitter sources plus `src/camera/ViewpointMetricProfiler.cpp` and links raylib — it does NOT compile `src/render/MeshAsset.cpp` today (the headroom target does).
- No footprint distribution over real poses exists anywhere in the tree (grep-confirmed: the only recorded real footprint is 0.1641 on a synthetic scene).

## 4. Staged Implementation Breakdown

### Stage 1: Orbit Footprint Measurement
- **Stage 1, Item 1:** Add `src/render/MeshAsset.cpp` to the `nosp_hierarchical_label_tests` target in `CMakeLists.txt` (guarded by `EXISTS` like the headroom block) so the labeler suite can parse the bunny headless.
- **Stage 1, Item 2:** In `tests/spatial/test_hierarchical_labeler.cpp`, add `MeasureOrbitFootprints()`: load `external/3d/bunny.obj.txt` using the same path candidates and missing-asset handling as `test_bunny_view_depth_headroom.cpp`, fail with an actionable message if the asset is absent (`measure-orbit-footprints`).
- **Stage 1, Item 3:** Enumerate the 48-pose orbit (3 families x 16, same construction as the headroom suite's `GeneratePoses`), label each pose with the DEFAULT config through `LabelViewpointWithCachedRays` on a 64x64 grid, and record `(footprint, appliedDepth)` per pose (`measure-orbit-footprints`).
- **Stage 1, Item 4:** Print the distribution: min / median / max footprint, per-band counts under the current 0.06 / 0.30 defaults, and per-pose rows; `CHECK` every footprint in [0,1] and every `appliedDepth` in [1,3].

### Stage 2: Band Calibration
- **Stage 2, Item 1:** Classify the measured distribution against the spec mapping: does the near end reach the D=3 band (`max footprint >= footprintMediumMax`) and the far end reach the D=1 band (`min footprint < footprintSmallMax`)? Record the verdict.
- **Stage 2, Item 2 (branch A — intent unmet):** retune `footprintSmallMax` / `footprintMediumMax` defaults in `HierarchicalLabeler.hpp` so the intended near/far poses land in D=3 / D=1; rewrite the config comment to cite the measured distribution as the rationale (`band-calibration`).
- **Stage 2, Item 3 (branch B — intent met):** keep the defaults and record the measured distribution as the documented justification, to be written into the backlog entry's Status note at execution time (`band-calibration`).
- **Stage 2, Item 4:** Update `TestClampDepth`'s boundary assertions to the final chosen values (both branches: the comment in the hpp must state the numbers the test asserts).

### Stage 3: Verification
- **Stage 3, Item 1:** `ctest -R hierarchical_labeler` fully green — the pre-existing 4305 structural/determinism checks plus the new measurement case.
- **Stage 3, Item 2:** Run the suite twice; the printed distribution is identical (determinism contract of the cached-ray path).
- **Stage 3, Item 3:** Re-verify `ClampDepth` guards stay green: monotonicity, [1,3] range clamp, NaN/degenerate footprints, inverted-config sanity.

## 5. Definite Acceptance Criteria
1. The suite prints a 48-pose footprint distribution at `rayGrid = 64` (min / median / max + per-band counts) — the `measure-orbit-footprints` sub-task closed with recorded numbers.
2. `band-calibration` closes in exactly one documented branch: thresholds changed with the measurement as rationale and `TestClampDepth` asserting the new boundaries, OR thresholds unchanged with the distribution recorded as justification.
3. Spec mapping is evidenced: at least one measured pose falls in the D=1 band and one in the D=3 band under the final thresholds — or the recorded justification states precisely why this orbit cannot produce them (no synthetic substitutes).
4. `ctest -R hierarchical_labeler` is green on two consecutive runs with an identical printed distribution.
5. `ClampDepth` semantics are untouched: all monotonicity, clamping and NaN cases still pass unchanged.

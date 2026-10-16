# Implementation Plan: Collection-Flow Viewer (`nosp_collection_viewer`)

**Feature Name:** `collection-flow-viewer`
**Plan Status:** ✅ Done (2026-10-16)
**Backlog entry:** `.ignore/todo/todo.md` → *Real-Data Pipeline Runners & Architectural Remediation*, entry D14
**Depends on:** `bunny-ground-truth-dataset`, `split-family-registry` (family overlays); `bunny-loader-duplication-in-demos` (use `LoadBunnyMesh()`)
**Target Files:**
- `src/tools/CollectionViewer.cpp` (new executable), `CMakeLists.txt`
- `include/nosp/render/CollectionViewerModel.hpp`, `src/render/CollectionViewerModel.cpp` (new: the window-free model the viewer draws, and the unit of testability)
- `tests/render/test_collection_viewer_model.cpp` (new)

---

## 1. Problem Statement & Scope

### 1.1 Problem
The user cannot see how data is collected. The existing demos each show one piece (orbit in `nosp_orbit_demo`, one evaluation in `nosp_evaluator_demo`), and **none of them reads a dataset file**. So nobody can confirm visually that the records in `.nospds` correspond to what the camera at that pose sees, or that the collector used the bunny at all. That gap is how a synthetic dataset passed as M1.

### 1.2 Scope
One viewer with two modes, sharing the exact code path of the collector.

**Live mode** (`--mesh` default bunny, `--views N`, the same `OrbitParams` as the datagen, read from a provenance file if given):
- 3D panel:
  - the bunny (solid + wire);
  - all orbit poses as points (the relaxed layout), with the active pose highlighted and its frustum drawn;
  - a subsampled ray grid (every 8th ray, colored by hit/miss);
  - the active best plane (per enabled family, toggle 1–5) as a translucent quad clipped to the scene AABB;
  - the SAH root plane;
  - triangles colored by side (near/far, left/right).
- 2D panels:
  - the 3×51 axis cost strip (heatmap; `+inf` hatched; best cell outlined);
  - per-family best-cost bars vs the SAH line;
  - the view-depth slide curve (from `view-depth-camera-to-object-slide`), with the degenerate camera-side zone shaded;
  - pose info (index, azimuth/elevation, pose quaternion as stored).
- Controls: ←/→ step pose, `Space` auto-play (evaluating each pose), `F` cycle family, `R` toggle the ray grid, `S` screenshot to the run dir.

**Replay mode** (`--dataset X.nospds`): reads records + sidecars and draws the **stored** values. A **parity badge** per pose recomputes the record live with the same config and shows `MATCH` (bit-equal cost vector and labels) or `MISMATCH` with the first differing field. `--verify-all` runs the parity check over every record headless and exits non-zero on any mismatch. This is a full reproducibility audit of a dataset.

**Headless:** `--smoke` (init model, evaluate 2 poses, exit 0, no window); `--verify-all`.

### 1.3 Non-Goals
- No training or inference display (that is `runtime-inference-replay-runner`).

## 2. Golden Rules
1. **No private evaluation path.** The viewer calls `OptimalSliceEvaluator` / the family registry exactly as `BatchDataCollector` does. Factor a shared `EvaluatePoseForDataset(...)` used by both, so parity is structural, not coincidental.
2. **No synthetic fallback.** A missing mesh means an error screen plus exit 2.
3. **Pose identity.** A replay pose is reconstructed from `OrbitParams` in provenance plus `viewpointId`, and checked against the stored pose record (position ± 1e-6, quaternion ± 1e-6). A mismatch is shown, not ignored.
4. **The model (`CollectionViewerModel`) contains all logic**; the raylib layer only draws, which keeps everything testable without a window.

## 3. Baseline State (verified 2026-10-06)
- `OptimalSliceEvaluatorDemo.cpp` (557 lines around the bunny load) and `OrbitRigDemo.cpp` have drawing helpers (plane quads, orbit path) to reuse after `bunny-loader-duplication-in-demos` removes their private loaders.
- `ViewpointMetricProfiler::GenerateRayGrid` produces the exact rays the collector uses.
- `MakePoseRecord` (`BatchDataCollector.cpp:28-70`) is file-local; hoist it to a header so replay can verify poses.

## 4. Implementation Stages
1. Hoist `MakePoseRecord` + add `EvaluatePoseForDataset` shared with the collector (refactor; the collector output must stay byte-identical).
2. `CollectionViewerModel` (state, pose stepping, evaluation, parity check, panel data).
3. Raylib front end + controls.
4. Replay mode + `--verify-all`.
5. Register in CMake; add a `--smoke` CTest; add it to the orchestrator's `-Visual`.

## 5. Heightened Test Protocol
| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| G | `test_batch_data_collector.cpp :: collector_unchanged_after_hoist` | CRC of a 32-view bunny collection identical before and after the refactor |
| U | `test_collection_viewer_model.cpp :: live_eval_equals_collector_record` | for 8 poses: the model's live record `memcmp`-equals the collector's record for the same `viewpointId` |
| U | `... :: replay_pose_reconstruction` | the reconstructed pose matches the stored pose record within 1e-6 for all records of a 32-view file |
| U | `... :: panel_data_consistency` | the best-cell outline index == `argmin(costVector)` with the labeler's tie-break; the SAH line == `sahCost` |
| N | `... :: parity_detects_tampering` | flip one cost float in a copy of the dataset (and fix up its CRC) → `--verify-all` reports MISMATCH at that record and exits 1 |
| N | `... :: missing_mesh_exits_2` | no fallback geometry is drawn |
| N | `... :: provenance_mesh_mismatch` | a dataset whose provenance mesh sha ≠ the loaded mesh → refused with a message |
| D | `... :: verify_all_deterministic` | two `--verify-all` runs → identical output |
| V | `nosp_collection_viewer --smoke` (CTest) | exit 0, no window |
| I | `nosp_collection_viewer --dataset <32-view bunny> --verify-all` (CTest) | exit 0, all MATCH |
| E | screenshots of 4 poses in `.ignore/benchmark_results/collection_viewer/` | captured with `S`, referenced in the entry's evidence line |

## 6. Risks & Mitigations
- **Live evaluation latency on the bunny** (~172+ forced builds/pose). Show a progress indicator, evaluate on a worker thread, and cache per pose.

## 7. Verification Commands
```
ctest --test-dir build -C Release -R collection_viewer --output-on-failure
build\bin\nosp_collection_viewer.exe --dataset .ignore\benchmark_results\bunny_dataset_5000.nospds
build\bin\nosp_collection_viewer.exe --dataset .ignore\benchmark_results\bunny_dataset_5000.nospds --verify-all
```

## 8. Done When
- The user can step through every collected pose on the bunny and see the camera, the rays, the cost landscape, and the chosen planes for every family, and a headless `--verify-all` proves that the file matches a fresh live evaluation.

## Execution log 2026-10-16
- `viewer-model`: `CollectionViewerModel` (`include/nosp/spatial/CollectionViewer.hpp`); the verifier was split into `LoadDatasetForReplay` / `FirstDatasetRecordDifference` / `VerifyDatasetRecord` (its own tests unchanged, 33 checks pass); `MakeSplitFamilyAsCollected` hoisted into `SplitFamily` (used by nosp_pred_eval, nosp_family_compare and the viewer).
- `raylib-frontend` + `replay-and-verify-all`: `nosp_collection_viewer` (standalone tool, not inside E06: E06 keeps its live 8-pose cross-check). Screenshots reviewed.
- Tests: `collection_viewer` (50 checks), `collection_viewer_collect` / `_verify_all` / `_smoke` on a real 32-view fixture; orchestrator `--visual orbit|collect`.
- Finding: the record's bestT (grid t = i / steps) and the scored AxisFamily plane (t = i * (1 / steps)) differ by one ulp on 45 of 153 axis indices -> todo `axis-grid-t-label-ulp` (owner decision; not changed here).
- Corrected on the way: a first guess that the outlined-cell mismatch was the labeler's 1e-4 tie rule was wrong (the strict first minimum differs on 0 of 10 poses); the cause was the one-ulp t difference above.

# Implementation Plan: Split Gallery Viewer (`nosp_split_gallery`)

**Feature Name:** `split-gallery-viewer`
**Plan Status:** 🟡 Planned
**Backlog entry:** `.ignore/todo/todo.md` → *Real-Data Pipeline Runners & Architectural Remediation*, entry D15
**Depends on:** `split-family-registry`; shows families 2–4, the slide curve and hierarchical trees as they land (each panel is disabled with a visible "family not available" label until its entry closes)
**Target Files:**
- `src/tools/SplitGallery.cpp` (new executable), `CMakeLists.txt`
- `include/nosp/render/SplitGalleryModel.hpp`, `src/render/SplitGalleryModel.cpp` (new: window-free model)
- `tests/render/test_split_gallery_model.cpp` (new)
- Retire `nosp_oriented_split_demo` into this viewer once parity is shown (its `oriented-split-demo-rebuilds-index-every-frame` defect disappears with it)

---

## 1. Problem Statement & Scope

### 1.1 Problem
The user wants to "see the system split the 3D model in many ways and many orientations". Today the views are fragmented: `nosp_slice_demo` (axis cut), `nosp_oriented_split_demo` (oriented, but it rebuilds every frame), `nosp_partition_gizmo_demo` (gizmo), and `nosp_neural_index_demo` (500 random boxes, not the bunny). No single place compares orientations side by side on the bunny for the same view.

### 1.2 Scope
- **Small-multiples grid** (2×3 or 3×3) for one camera pose. Each tile is a family:
  1. axis-best;
  2. view-depth-best, with a slider;
  3. camera-frame-best (right/up/forward sub-tile toggle);
  4. free-oriented-best;
  5. PCA-best;
  6. hierarchical depth-3 tree (mixed families; nodes drawn as nested child AABBs colored by level);
  7. SAH root, for reference.
- Each tile shows the bunny from the **active camera**, with triangles colored by side, the plane quad, the left/right counts, and the cost vs SAH as a signed % badge (green if it beats SAH, red otherwise).
- **Focus mode** (click a tile): full-screen orbitable 3D view, with
  - a **candidate scrubber**: slide through that family's candidates (offsets and normals) and see the plane move and the cost update live (from the dataset sidecar if present, otherwise evaluated live);
  - the **forward-slide panel**: drag the view-depth plane from the camera position to the far side of the bunny, with the cost curve beneath and the degenerate camera-side zone shaded (data from `ProfileViewDepthSlide`).
- **Ranking bar**: families sorted by best cost for this pose; ties within 0.1% are grouped.
- Pose navigation is shared with the collection viewer (←/→ through the orbit, or `--pose K`).
- Headless `--smoke` and `--export-png <dir>` (render all tiles for N poses to PNG; used as visual evidence).

### 1.3 Non-Goals
- No dataset writing.

## 2. Golden Rules
1. **The numbers shown are the labeler's numbers.** Tile costs come from the same scorer and family registry (or from the dataset sidecar, verified to match on the displayed pose).
2. **Unavailable families are shown as unavailable**, never substituted with another family's plane.
3. **The bunny only** (or an explicit `--mesh`); no synthetic geometry.

## 3. Baseline State (verified 2026-10-06)
- Plane-quad drawing exists in several demos (e.g. `DrawPlaneQuad` in `NeuralRuntimeDemo.cpp:503-510`). Hoist one implementation into `include/nosp/render/` and delete the copies.
- `HierarchicalLabel` nodes carry their bounds (`HierarchicalLabeler.hpp:94-128`).

## 4. Implementation Stages
1. Hoist the shared draw helpers (plane quad clipped to the AABB, side-colored mesh, child boxes).
2. `SplitGalleryModel`: per-pose family results, scrubber state, the slide profile, the ranking.
3. Raylib grid + focus mode + scrubber + slide panel.
4. `--export-png`, `--smoke`; CTest; orchestrator `-Visual compare-families`.

## 5. Heightened Test Protocol
| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| U | `test_split_gallery_model.cpp :: tile_costs_equal_registry` | for 8 bunny poses, each tile's cost == the family registry's best cost (bit-equal) |
| U | `... :: ranking_sorted_with_ties` | ranking ascending; families within 0.1% share a rank |
| U | `... :: plane_quad_on_plane` | every quad vertex satisfies \|n·x − d\| < 1e-5·R and lies within the scene AABB ± eps |
| U | `... :: side_coloring_matches_classifier` | per-triangle colors equal `MeshSplitter::ClassifyTriangles` sides for each tile's plane |
| U | `... :: scrubber_index_maps_to_candidate` | scrubber index k → the plane equals the family's `Generate` output[k] |
| U | `... :: slide_panel_degenerate_zone` | the shaded zone equals the profile's `CameraSideEmpty` stations |
| N | `... :: unavailable_family_tile` | registry without family 3 → tile state `Unavailable` and no plane drawn |
| N | `... :: sidecar_mismatch_flagged` | a sidecar cost differing from the live recompute on the displayed pose → the tile shows a MISMATCH badge |
| D | `... :: export_png_deterministic_data` | `--export-png` writes the same per-tile JSON metadata (costs, planes) on rerun (pixel equality not required) |
| V | `nosp_split_gallery --smoke` (CTest) | exit 0, no window |
| E | `.ignore/benchmark_results/split_gallery/` PNGs for 6 poses | referenced in the entry evidence |

## 6. Risks & Mitigations
- **Live evaluation of the free-oriented family (600 builds) in the UI.** Prefer the sidecar; evaluate live only on demand, with a progress bar.

## 7. Verification Commands
```
ctest --test-dir build -C Release -R split_gallery --output-on-failure
build\bin\nosp_split_gallery.exe --dataset .ignore\benchmark_results\bunny_dataset_5000.nospds --pose 0
```

## 8. Done When
- For any orbit pose, the user sees the bunny cut by every family side by side, can scrub candidates and slide the forward plane, and the shown costs are provably the labeler's.

## Execution log 2026-10-16
- `nosp_split_gallery` (standalone dataset replay; E07 stays the live registry gallery): render-texture tiles per family, ranking bar, focus with a candidate scrubber (`CollectionViewerModel::CandidatesOf`), view_depth camera_to_far slide on the scrubber, `--export-png` + per-tile JSON, `--smoke`.
- Tests: `collection_viewer` (scrubber lists hold every tile's best bit for bit; `RankFamilyBests` ties stable, unavailable last), `split_gallery_export` (metadata byte-identical across two exports), `split_gallery_smoke`; orchestrator `--visual compare-families`.
- HTP E: `.ignore/benchmark_results/split_gallery/` (6 poses, idea-04 full dataset).
- Open: depth-3 tree tile, SAH-root tile, retiring `nosp_oriented_split_demo`, legacy helper copies (`demo-scenedraw-helper-migration`).
- 2026-10-16 (later): focus scrubber labels each unscoreable candidate with the scorer's own reason; `--focus S` and `--smoke-shot PNG` added.
- 2026-10-16 (later): SAH-root tile (root subtrees + child boxes; the SAH root is a centroid-bin partition, not a stored plane); captions on two lines.
- 2026-10-16 (later): depth-3 label-tree tile via `--hier` (resolved as nosp_pred_eval tree mode; view 123 of idea 06: tile cost == audit cost exactly).

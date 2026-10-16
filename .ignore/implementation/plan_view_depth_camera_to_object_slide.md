# Implementation Plan: Forward-Axis Plane Slide from Camera to Object (full-range, dense, visualized)

**Feature Name:** `view-depth-camera-to-object-slide`
**Playground folder:** `playground/02_view_depth_shift/`
**Plan Status:** ✅ Done (2026-10-16)
**Backlog entry:** `.ignore/todo/todo.md` → *Real-Data Pipeline Runners & Architectural Remediation*, entry C8
**Family id:** 1 (`view_depth`): extends the existing family; it does not add a new id
**Depends on:** `split-family-registry`
**Target Files:**
- `include/nosp/spatial/ViewAlignedSplitter.hpp`, `src/spatial/ViewAlignedSplitter.cpp` (new `ViewDepthSlideProfile`)
- `src/spatial/families/ViewDepthFamily.cpp` (dense mode)
- `tests/spatial/test_view_depth_slide.cpp` (new)

---

## 1. Problem Statement & Scope

### 1.1 Problem
The user wants to "slide the plane along the forward vector between the object and the camera position to see which sliding value is optimal". Today the view-depth family:
- sweeps only **19** candidates (`kDefaultViewDepthSteps`, `ViewAlignedSplitter.hpp:39`),
- inside a **geometry-derived band** (`ComputeViewDepthBand`) within t ∈ [0.05, 0.95] of the AABB-projected interval [zNear, zFar] (`ViewDepthInterval`, `ViewAlignedSplitter.hpp:123-137`),
- so the stretch from the **camera to zNear** is never represented, and the label (`viewDepthBestT`) is a slider relative to the object, not a distance from the camera.

Planes between the camera and the object are one-sided by construction: every triangle is on the far side, the split is degenerate, and `BuildWithSplit` falls back to a single leaf. That is the correct physics. But it should be **shown and measured**, not hidden, so the user can confirm visually that the optimum lies inside the object's depth range and why.

### 1.2 Scope
- `ViewDepthSlideProfile ProfileViewDepthSlide(camera, tris, bounds, rays, cfg)` returns, for **S = 64** stations uniformly spaced in **camera distance** from `d = nearPlane` to `d = zFar`:
  - `distance`, `tObject` (= (d − zNear)/depthExtent; negative in front of the object), `leftCount`, `rightCount`, `degenerate` flag (+ reason: `CameraSideEmpty` / `FarSideEmpty` / `Guard5pct`), and `cost` (`+inf` when degenerate);
  - summary: `bestDistance`, `bestTObject`, `bestCost`, `sahCost`, `firstValidDistance`, `lastValidDistance`.
- Dense mode in the family: `--view-depth-steps 64 --view-depth-range camera_to_far` records the 64-station profile in `.nospfam` (params = {distance, tObject, leftFrac, 0}). The default 19-step band mode stays the default for bit-identity with existing labels.
- The profile is the data source of the slider panel in `collection-flow-viewer` and `split-gallery-viewer`.

### 1.3 Non-Goals
- No change to the frozen 19-step default or `kViewDepthSweep`. Existing labels stay bit-identical.
- No claim that view-depth wins. `design_intent.md` §1.3 already records −5.52% on the bunny; this entry makes the full curve visible and re-measures it on the bunny dataset.

## 2. Golden Rules
1. **Degenerate stations are reported with a reason, never dropped.** The camera-to-object stretch must appear in the curve as an explicit "one-sided" zone.
2. **The station grid is in world distance**, so "sliding from the camera" is literal and comparable across poses at the same orbit radius.
3. **Same scorer, same 5% guard.**

## 3. Baseline State (verified 2026-10-06)
- `ComputeViewDepthInterval`, `ComputeViewDepthBand`, `BuildViewDepthSplit`, `ViewDepthInterval::DepthAt` (`ViewAlignedSplitter.cpp:62-78`).
- `EvaluationResult::viewDepthDegenerateCount` already counts one-sided candidates.
- Bunny measurement: band ceiling mean t ≈ 0.69 (`todo.md`, `criterion-measures-non-production-depth-sweep`).

## 4. Implementation Stages
1. `ProfileViewDepthSlide` (pure; reuses `BuildViewDepthSplit` with a distance → t conversion; classification through `MeshSplitter`; scoring through the shared scorer callback).
2. Dense mode in `ViewDepthFamily`; CLI flags; provenance records the mode.
3. A CSV export helper `WriteSlideProfileCsv` for the viewers and the report.

## 5. Heightened Test Protocol
| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| U | `test_view_depth_slide.cpp :: stations_monotone_in_distance` | 64 stations, strictly increasing distance from the near plane to zFar |
| U | `... :: camera_side_zone_is_degenerate` | every station with distance < (min centroid depth) has reason `CameraSideEmpty` and cost `+inf` |
| U | `... :: left_count_monotone` | leftCount (near side) is non-decreasing with distance |
| U | `... :: band_stations_match_legacy` | dense stations falling exactly on legacy sweep t values score bit-identically to the 19-step family |
| G | `... :: best_is_inside_object_depth` | on the bunny (48 poses), `bestDistance ∈ [firstValidDistance, lastValidDistance]` always |
| G | `... :: no_single_leaf_scored` | no finite station corresponds to a single-leaf tree (uses the shared `HasUsableRoot` predicate; see `usable-root-gate-duplicated-across-suites`) |
| N | `... :: degenerate_camera_profile` | position == target → profile `valid == false`, all reasons set, no NaN |
| D | `... :: deterministic` | bit-identical profiles on rerun |
| I | `... :: dense_mode_in_collector` | a 16-view dense collection writes 64-wide family-1 vectors; the Python reader loads them |
| E | `.ignore/benchmark_results/view_depth_slide_bunny.md` | per-pose curve summary on the bunny: the best tObject distribution, the share of degenerate stations, and the best vs SAH |

## 6. Risks & Mitigations
- **Cost.** 64 forced builds per view in dense mode, so it is opt-in.

## 7. Verification Commands
```
ctest --test-dir build -C Release -R view_depth_slide --output-on-failure
```

## 8. Done When
- The full camera-to-object slide curve exists per pose, with degenerate zones labeled, in the dataset (dense mode), in the viewers, and in the bunny report.

## Execution log 2026-10-15
- Stage 2 (dense mode in `ViewDepthFamily`, CLI flags, provenance token) is implemented. Stage 1 (`ProfileViewDepthSlide` with explicit reasons) and Stage 3 (`WriteSlideProfileCsv`) are open.
- First station 0.01 = raylib's near cull distance (the plan said "nearPlane"; Camera3D has none).
- HTP: U (monotone, camera-side degenerate, leftFrac monotone), G (48/48 inside the object depth), N, D, I (16/16) all pass in `view_depth_slide`. `band_stations_match_legacy` was replaced by "band default unchanged" (dense stations rarely land exactly on legacy t). `no_single_leaf_scored` is open.
- E report: `.ignore/benchmark_results/view_depth_slide_bunny.md`.

## Execution log 2026-10-16
- Stage 1: `ProfileViewDepthSlide` in a new `ViewDepthSlideProfile.hpp/.cpp` (not in `ViewAlignedSplitter`: it needs the scorer, `OptimalSliceEvaluator::ScoreFixedPlane`, which sits above the splitter). The stations are generated by `ViewDepthFamily(steps, CameraToFar)` so profile and dense family describe the same planes; the reason is `MeshSplitter::ValidateSplit`'s verdict on the station's counts (the scorer's own guard). Added reason `DegenerateCamera` for an undefined view axis (plan N: profile invalid, all reasons set).
- Stage 3: `SlideProfileCsvHeader` / `SlideProfileCsvRows` / `WriteSlideProfileCsv`.
- HTP added to `view_depth_slide` (3266 checks, 0 failures): profile costs bit-identical to `EvaluateFamilies` on 24 bunny poses x 64 stations; reasons consistent with counts (scored 379 / camera_side_empty 938 / far_side_empty 114 / guard_5pct 105); best == family best 24/24 and inside [firstValid, lastValid]; `no_single_leaf_scored`: 0 (HasUsableRoot on every scored station's forced tree); degenerate camera -> invalid, 64/64 degenerate_camera; CSV round trip 128 rows, 0 mismatches.
- Open: the viewers (`collection-flow-viewer`, `split-gallery-viewer`).
- 2026-10-16 (later): viewers. `nosp_collection_viewer` draws the slide curve per pose; `nosp_split_gallery --focus` on view_depth turns the candidate scrubber into the slide, with each station's guard verdict as a label ("camera side empty" / "far side empty" / "under the 5 % guard") and coloured markers. `CollectionViewerModel::CandidatesOf` carries the counts and `ValidateSplit` reasons; `collection_viewer` S checks the labels against the stored costs (finite <=> scoreable) on 10 x 64 stations and that the camera-side zone is a prefix (391 camera-side, 45 far-side, 45 guard stations). Done-when met.

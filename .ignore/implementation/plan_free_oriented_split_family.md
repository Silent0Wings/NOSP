# Implementation Plan: Free-Oriented Split Family (icosphere normals × offsets)

**Feature Name:** `free-oriented-split-family`
**Playground folder:** `playground/04_free_oriented_split_family/`
**Plan Status:** ✅ Done (2026-10-16)
**Backlog entry:** `.ignore/todo/todo.md` → *Real-Data Pipeline Runners & Architectural Remediation*, entry C9
**Family id:** 3 (`free_oriented`)
**Depends on:** `split-family-registry`
**Feeds:** `view-conditioned-parameter-predictor` → `oriented-label-generation` (this entry *is* that sub-task's label generator; tick it when this closes)
**Target Files:**
- `src/spatial/families/FreeOrientedFamily.cpp`, `include/nosp/spatial/families/FreeOrientedFamily.hpp` (new)
- `include/nosp/spatial/Icosphere.hpp`, `src/spatial/Icosphere.cpp` (new: deterministic normal set)
- `tests/spatial/test_free_oriented_family.cpp` (new)

---

## 1. Problem Statement & Scope

### 1.1 Problem
"Many splits, many orientations" needs a family that is not tied to world axes or to the camera. Without it, the comparison report cannot say whether the best plane is world-aligned, camera-aligned, or neither. `view-conditioned-parameter-predictor` already specifies "an icosphere subdivision of the hemisphere × offsets → (n*, d*) labels", but nothing generates them.

### 1.2 Scope
- **Normals:** icosphere subdivision level L = 1 has 42 vertices. Fold antipodes (n ≡ −n for a splitting plane, since only the side labels swap) to get **21 unique hemisphere normals**, with a canonical sign (first nonzero component > 0). Configurable L ∈ {0, 1, 2} → {6, 21, 81} normals.
- **Offsets:** per normal, project centroids, sweep **K = 25** uniform t ∈ [0.02, 0.98] of the centroid range. Default candidates = 21 × 25 = **525**.
- `params = {nx, ny, nz, d}`, plus `normalIndex, offsetIndex` derivable from the candidate index.
- Record the **angle between the best free normal and (a) the nearest world axis, (b) the camera forward, (c) the camera right/up, (d) the PCA axes**. These four angles are what lets the report classify the "true" best orientation.

### 1.3 Non-Goals
- No continuous optimization of n (gradient-free refine) in this entry. If the comparison shows free-oriented wins, add a refine entry then.

## 2. Golden Rules
1. **The normal set is deterministic and frozen per level.** Generate it from the icosahedron's exact construction, sort it lexicographically after canonicalization, and test it against a stored golden list.
2. **Sign-symmetric deduplication.** No two normals in the set may satisfy |n_i · n_j| > 1 − 1e-6.
3. **The world axes must be in the set** at L ≥ 1 (they are not icosphere vertices). Append ±X/±Y/±Z canonicalized (3 normals → 24 total at L = 1). The family is then a strict superset of the axis family's directions, so "free beats axis" can never be an artifact of missing axes.

## 3. Baseline State (verified 2026-10-06)
- `SplitPlane::Oriented`, oriented `BuildWithSplit`: present and tested.
- No icosphere utility exists in `src/` (grep `icosphere|Icosa`: none).

## 4. Implementation Stages
1. `Icosphere::HemisphereNormals(level)` with canonicalization, axis augmentation, and sorting.
2. `FreeOrientedFamily::Generate` (centroid projection per normal; offsets; planes).
3. Angle diagnostics written into the family result (the extra params block in `.nospfam`, `bestDiagnostics[4]`).
4. Register as id 3; CLI `--families ...,free_oriented --free-level 1`.

## 5. Heightened Test Protocol
| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| U | `test_free_oriented_family.cpp :: normal_count_per_level` | L0 → 6+3 dedup = 6 (the axes are already there), L1 → 24, L2 → 84 (after axis augmentation and dedup); unit length ± 1e-6 |
| U | `... :: no_antipodal_duplicates` | max |n_i·n_j| for i≠j < 1 − 1e-6 |
| U | `... :: golden_normal_list_L1` | `memcmp` against a frozen 24-normal table |
| G | `... :: axis_directions_present` | (1,0,0), (0,1,0), (0,0,1) are in the set exactly |
| G | `... :: superset_of_axis_family_on_axes` | for an axis normal and an offset that coincides with an axis-family offset (same world d), the costs are bit-identical to family 0 |
| U | `... :: diagnostics_angles_in_range` | the four angles ∈ [0°, 90°] |
| N | `... :: degenerate_normals_for_flat_mesh` | a planar test mesh (all z = 0) → normals ⟂ the plane produce all-degenerate offsets, counted, no NaN |
| D | `... :: deterministic` | bit-identical costs on rerun and across thread counts |
| I | `... :: family_in_collector` | 16-view bunny collection writes 600-wide family-3 vectors (24 × 25) |
| E | family comparison report row `free_oriented` + the angle histograms | |

## 6. Risks & Mitigations
- **Cost.** 600 forced builds/view at L1 is about 3.5× today's total. Mitigation: `--free-level 0` for quick runs; L1 for the canonical comparison; run in the background with checkpointing.

## 7. Verification Commands
```
ctest --test-dir build -C Release -R free_oriented --output-on-failure
```

## 8. Done When
- Free-oriented labels exist on the bunny with angle diagnostics, and `view-conditioned-parameter-predictor` → `oriented-label-generation` is ticked with a pointer here.

## Execution log 2026-10-16 (angle diagnostics)
- The angles are not written to `.nospfam` (pure function of bestParams[0], the regenerated camera and the mesh). `ComputeFreeOrientedAngleStats` + `FormatFamilyAngleMarkdown` (`src/spatial/FamilyAngleReport.cpp`), exposed as `nosp_family_compare --mesh MESH` (sha256 checked against the provenance).
- HTP `E` angle histograms: CTest `family_angle_report` (83 checks, 0 failures) recomputes every view through a fresh `EvaluateFamilies` and matches bit-for-bit.
- Bunny, 6000 views (idea-04 full dataset): world axis on 5429 (90.5 %), the other 571 at 30-40 deg; mean 57.17 deg to forward, 36.57 to right/up, 40.49 to PCA (0 within 5 deg). Report: `.ignore/benchmark_results/free_oriented_angles_bunny.md`.
- Closed 2026-10-16: `oriented-label-generation` ticked with a pointer to the 6000-view bunny labels; every sub-task done; HTP G(a) stays a pinned finding.

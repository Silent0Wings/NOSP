# Implementation Plan: Partitioner Gradient — Variant C, Frustum Cells (screen tile × view-depth slice picks its own structure)

**Feature Name:** `partitioner-gradient-frustum-cells`
**Playground folder:** `playground/12_partitioner_gradient_frustum_cells/`
**Plan Status:** 🟢 Completed
**Parent:** `partitioner-gradient` ([plan_partitioner_gradient.md](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_partitioner_gradient.md)). Shared contracts live there.
**Competes with:** variant A (`partitioner-gradient-whole-view`), variant B (`partitioner-gradient-mesh-chunks`).
**Backlog entry:** `.ignore/todo/todo.md` → section J; mirrored in `todo_spatial_splitting.md`.
**Target Files:** `include/nosp/spatial/FrustumCellLayout.hpp`, `src/spatial/FrustumCellLayout.cpp`, `tests/spatial/test_frustum_cell_layout.cpp`
**Architectural References:** `architectural_solution.md` §3.1 (M × M ray grid), §3.5 (Gribb-Hartmann frustum, shared exact AABB-frustum test); `design_intent.md` §1.2.

---

## 1. Problem Statement & Scope
**Cell = a frustum cell of the current view**: the screen is cut into T × T tiles and the view depth into S slices. Each (tile, slice) cell queries the bunny with its own structure. All cells share **one** global bucket of n structures over the whole bunny, built once, so memory = n structures (as in A), while the choice can still vary across the screen and with distance from the camera.

- Slices span `[nearT, farT]` = the bunny bounding sphere's entry and exit distance along the view axis. Spacing is a sweep: {uniform, log}. T ∈ {2, 4}, S ∈ {2, 3, 4}; each combination is a separate dataset; the tournament uses the best (T, S, spacing) for C and reports all.
- Cells are view-relative, so a cell id means "the same place on screen at the same relative depth" in every view. The model needs no extra input.
- **Layout overhead:** W_ray: each slice restarts traversal from the structure's root for its segment (repeat node tests are counted, charged to C). W_cull: an object overlapping several cells is tested in each of them (counted), then deduplicated in the union.
- **Non-goals:** no per-pixel cells; no adaptive slicing; no change to frustum extraction.

## 2. Golden Rules
Inherited. In addition:
1. **Separability, tested.** Tiles are independent (a ray belongs to exactly one tile). Within a tile, slices are traversed front to back and the ray stops at the slice of its first hit. Whether a ray reaches slice s depends only on geometry, so per-cell costs are independent of the other cells' slots.
2. **Culling correctness is checked two ways.** (a) Per-cell parity: each cell's visible set == BruteForce on that cell's sub-frustum (gated, 100%). (b) Union vs full frustum: the union of cells is compared with BruteForce on the full frustum. The plane-based AABB test is conservative, so the two sets can differ at cell borders. The difference (extra and missing objects) is **measured and reported**. Any object that BruteForce on the full frustum returns but the union misses is listed; if such misses exist, W_cull for C is marked `conservative-test mismatch` in the tournament and not ranked until resolved (Risk §6).

## 3. Baseline State (verified 2026-10-06)
The shared frustum extraction exists (Gribb-Hartmann; `Frustum` in `include/nosp/spatial/SpatialIndex.hpp`). No sub-frustum builder exists. The ray grid comes from `ViewpointMetricProfiler::GenerateRayGrid`; each ray's pixel gives its tile directly.

## 4. Staged Implementation Breakdown
### Stage 1: Header Contracts
- **Stage 1, Item 1:**
```cpp
enum class SliceSpacing : std::uint8_t { Uniform, Log };
struct FrustumCellConfig { std::uint32_t tiles = 2; std::uint32_t slices = 2; SliceSpacing spacing = SliceSpacing::Uniform; };
class FrustumCellLayout final : public GradientCellLayout {
public:
    explicit FrustumCellLayout(const FrustumCellConfig&);
    [[nodiscard]] std::uint32_t CellOf(std::uint32_t tileX, std::uint32_t tileY, std::uint32_t slice) const noexcept;
    [[nodiscard]] float SliceBoundary(const LayoutFrame&, std::uint32_t s) const noexcept;   // s = 0..S
    // GradientCellLayout overrides: CellCount == T*T*S; DomainCount == 1; ViewDependentCells == true
};
```
The ray → tile mapping needs the ray's pixel; `Ray` gets no new field. `SegmentRay` receives the tile through `LayoutFrame`'s per-ray index (the ray grid is row-major M × M, so tile = (i·T/M, j·T/M)).

### Stage 2: Core Algorithm
- **Stage 2, Item 1:** slice boundaries `t_s` (uniform: `nearT + s·(farT − nearT)/S`; log: geometric between `max(nearT, ε·R)` and `farT`). `SegmentRay` emits S segments `[t_s, t_{s+1}]` for the ray's tile, clipped to `[tMin, tMax]`.
- **Stage 2, Item 2:** `CellFrusta`: each tile's 4 side planes are built from the camera basis and the tile's NDC rectangle (the same Gribb-Hartmann convention as the full frustum, applied to a sub-rectangle of the projection); slice near/far planes are perpendicular to the view axis at `t_s`, `t_{s+1}`. Plane normalization identical to the shared extractor.
- **Stage 2, Item 3:** union dedup with the parent's `CullScratch::stamp`/`epoch` (no allocation).
- **Stage 2, Item 4:** collection for every (T, S, spacing), both workloads; per-cell gradient maps as a T × T × S small multiple per level.

### Stage 3: Verification
| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| U | `test_frustum_cell_layout.cpp :: cell_indexing` | `CellOf` is a bijection onto 0..T²S−1 |
| U | `... :: slice_boundaries` | uniform and log boundaries match closed forms; monotone; `t_0 = nearT`, `t_S = farT` |
| U | `... :: subfrustum_tiling` | for T = 1, S = 1 the cell frustum equals the shared full frustum (plane-by-plane, 1e-6); for T = 2, sample points inside the full frustum fall in exactly one tile frustum |
| G | `... :: ray_parity` | closest hit per ray, segments traversed front to back with any slot assignment (32 random assignments), == BruteForce on 48 poses |
| G | `... :: per_cell_cull_parity` | each cell's visible set == BruteForce on that sub-frustum, 100% |
| E/G | `... :: union_vs_full_frustum` | extra / missing object counts vs full-frustum BruteForce, reported per pose; missing objects listed |
| G | `... :: separability_exhaustive` | T = 2, S = 2 (8 cells), n = 3: sum of per-cell argmins == min over 3⁸ assignments, both workloads |
| U | `... :: overhead_counted` | repeated root tests per slice and duplicate object tests are counted and appear in the overhead fields |
| U | `... :: no_alloc` | `NOSP_EXPECT_NO_ALLOC` around `SegmentRay`, `CellFrusta` and the union |
| E | parent `REPORT.md`, column C | net oracle gain per (T, S, spacing), per level, pooled |

## 5. Acceptance Criteria
- All gated rows pass; ray parity 100%; per-cell cull parity 100%; separability exhaustive; union-vs-full difference reported; 0 warnings `/W4 /WX`.
- Complete tournament rows for every (T, S, spacing) and both workloads (W_cull flagged if the union misses objects). Keep or drop is decided by the parent's Gate 1 rules.

## 6. Risks & Mitigations
- **Conservative AABB test at cell borders** can make the union differ from the full-frustum result. Measured and listed. If misses occur, the mitigation is to query each cell with the full frustum's planes added to the cell's planes (cell ∩ full), re-checked with the same test. That fix is a separately named rule, not a silent change.
- **Per-slice restarts may cost more than any structure choice saves.** Charged to C, so the tournament sees it.

## 7. Implementation Record (2026-10-09)

### Stage 1 — Header contracts
- [x] `FrustumCellConfig`, `SliceSpacing`, `FrustumCellLayout : GradientCellLayout` (`include/nosp/spatial/FrustumCellLayout.hpp`): `CellOf` + inverses, `SliceBoundary`, `TileOfRay`; `CellCount == T²S`, `DomainCount == 1`, `ViewDependentCells == true`.
- [x] `LayoutFrame` carries `sliceNear` / `sliceFar` (bounding-sphere entry/exit VIEW DEPTH, clamped to the frustum's near/far) and `sceneRadius`; the unused `rayIndex` / `rayGridResolution` fields were removed. The ray's tile comes from projecting its direction onto the projection window (the same rectangle the tile frusta are cut from), so the ray and culling workloads cut the view identically.
- [x] `GradientCellLayout::ChargesRepeatQueriesAsOverhead()` (default false; C: true) and the allocation-free union helpers `BeginCellUnion` / `AddToCellUnion` (own `CullScratch` stamp/epoch, never the kernel's).

### Stage 2 — Core algorithm
- [x] Item 1: slice boundaries (uniform; log from `max(sliceNear, 0.05·R)`); `SegmentRay` cuts the ray where it crosses the slice PLANES (view depth), first segment from `nearT`, last to `farT`, an exact partition of the ray.
- [x] Item 2: `CellFrusta` — interior tile planes built like the shared extractor's on the tile's sub-rectangle; the outermost planes are copied from `frame.full`, so T = S = 1 is the full frustum and the cells partition it.
- [x] Item 3: union dedup in the labeler with a dedicated `CullScratch`. Overhead bookkeeping: one root test per ray-segment restart and per cell query after the first, and one object test per duplicate visible object, are moved from every slot's count to the cell's overhead (net cost unchanged, gross excludes them). The layout's own `CountOverhead` adds nothing (it performs no test).
- [x] Shared-labeler fixes required by the parent plan (Stage 2 Item 3): W_ray traverses segments front to back, clamps `tMax` to the closest hit and stops at the slice of the first hit; `CountOverhead(ray)` per ray (was once per pose with a probe); pose-level layout overhead booked once (was added to every cell). Variant A output verified byte-identical (`--smoke` records.bin and costs.csv, old vs new binary, 1 and 8 threads).
- [x] Item 4: collection for every (T, S, spacing): `nosp_partitioner_gradient --variant frustum-cells --tiles T --slices S --spacing uniform|log [--threads N]`; per-pose `union_vs_full.csv`; T × T × S majority-winner maps per level (`cell_maps.md` in the flow's decision stage).
- [x] Tournament global best from a whole-view baseline over the same poses and bucket (`--baseline DIR`, refused on any pose/bucket/mesh mismatch): the plan's §1.3 definition (one structure, whole bunny, no layout overhead). Without it the baseline would carry C's own restart work.

### Stage 3 — Verification (`nosp_frustum_cell_layout_tests`, CTest `frustum_cell_layout`): 444,400 checks, 0 failures
- [x] `cell_indexing` — bijection for T ∈ {1..4} × S ∈ {1..4}; clamping.
- [x] `slice_boundaries` — closed forms (uniform, log, log floor), monotone, `t_0 = sliceNear`, `t_S = sliceFar`, degenerate range.
- [x] `subfrustum_tiling` — T = S = 1 equals the shared frustum plane by plane (1e-6); 28,790 sample points in exactly one cell (T=2 S=1, T=2 S=2, T=4 S=3 log); every ray-segment midpoint lies in its own cell frustum (18,432/18,432).
- [x] `ray_parity` — 196,608 composed hits (48 poses × 64 rays × 32 random assignments × 2 configs) == brute force.
- [x] `per_cell_cull_parity` — 100% for all 12 configs, every slot, 48 poses.
- [x] `union_vs_full_frustum` — all 12 configs × 48 poses: extra 0, missing 0; labeler diagnostics equal an independent recomputation.
- [x] `separability_exhaustive` — T=2 S=2 (8 cells), n=3: 52,488 joint assignments (4 poses × 2 workloads × 3⁸) simulated directly; simulated cost == sum of per-cell table entries in every case, so Σ argmin == joint min.
- [x] `overhead_counted` — restarts and duplicates equal independent counts, sit in the overhead fields per cell, and per-slot net totals equal the raw kernel totals.
- [x] `no_alloc` — `NOSP_EXPECT_NO_ALLOC` around `SegmentRay`, `CellFrusta`, `CountOverhead`, the union helpers and `LabelPose`.
- [x] Regressions: `layout_whole_view` (384/0), `mesh_chunk_layout` (317,446/0).

### Acceptance — Gate 1 rows (full run, 2026-10-09)
- [x] Complete tournament rows for all 12 (T, S, spacing) × both workloads (24/24, pooled + 6 levels each), 6144 poses, 64² rays, global best from a whole-view baseline over the same poses and bucket. Playground `12_partitioner_gradient_frustum_cells`: verdict **FAIL (exit 4)**.
- [x] Result: NOTHING TO LEARN for every pair. Best W_ray: T4 S2 uniform, pooled −14.0 % (best level −8.2 %). Best W_cull: T2 S2 log, pooled −77.2 % (best level −45.1 %). Gross is also negative everywhere, so per-cell re-querying costs more than per-cell choice saves, even before the booked overhead.
- [x] Union vs full frustum: 0 missing / 0 extra over 12 × 6144 poses; no W_cull row flagged. Risk §6 ("restarts may cost more than any choice saves") is confirmed by measurement.
- Parent Gate 1 consequence: variant C is NOTHING TO LEARN under both workloads and is dropped from Model 4 training (parent rule 1).

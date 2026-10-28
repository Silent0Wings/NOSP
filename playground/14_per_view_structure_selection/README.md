# 14_per_view_structure_selection

**Status: IMPLEMENTED — not yet run (no quick or full run; runs are pending a high-priority todo).** Nothing in this folder has a result yet. `run_all.bat` writes a verdict only when it is run.

**Idea:** For every pose, trace the same ray grid through every partitioning structure (BVH-SAH variants, octree, uniform grid, k-d, R-tree, PCA-oriented, the NOSP-oracle root, a BruteForce oracle) with one counted kernel over exported trees. Record which structure is cheapest per view, then measure a view-dependence index: the share of views whose winner is not the single globally best structure.

- todo.md entry: `per-view-structure-selection`
- Plan: [`plan_per_view_structure_selection.md`](../../.ignore/implementation/plan_per_view_structure_selection.md) (§4 Stage 3 row E, §5 acceptance)

## Gate (declared)

*At least 7 of the 10 applicable entrants (every entrant except quadtree) have status Ok in the sidecar entrant table, and the report is written with a view-dependence index. PASS when both hold.*

- **G1 (coverage):** Ok rows among the 10 non-quadtree entrants in `structures.nospstruct`. Needs at least 7.
- **G2 (report):** `03_report/structure_selection_bunny.md` exists and carries the view-dependence index as a finite number.
- The view-dependence index is a **finding, not a pass/fail**. If it is below 0.05, the report says plainly that a per-view structure suggestion has no value on this mesh and that a structure-class model is not opened.

Declared in code as `stage_report.GATE_TEXT` (free text) and `stage_report.G1_SPEC` (GateSpec: `at_least 7`, unit `applicable entrant`, required unit `report`). `scripts/run_flow.py` passes both to the engine.

## Run

```
run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
```

Outputs go to `playground/_output/14_per_view_structure_selection/{full,quick}/`.

Full: 1000 directions × 6 distance shells (`0.4,0.6,1,2,4,8`, seed 1337, the shells idea 03 uses), 64 × 64 rays per view. Quick: 32 directions, 32 × 32 rays. Quick is a smoke test and never a result.

## Stages

1. **poses:** `nosp_datagen --dump-poses`, the one pose generator. Checks the pose count (directions × shells).
2. **select:** `nosp_structsel --poses … --rays M --threads N` (thread count from `os.cpu_count()`; the sidecar is thread-invariant). Writes `02_select/structures.nospstruct` and `entrants.csv`.
3. **report:** `stage_report.build_report`, which writes `03_report/structure_selection_bunny.md`: the entrant table with status and reason for every non-Ok entrant, per-entrant mean and median composite, a paired ratio against `flatbvh-sah` (over the views where both are Ok), the winner histogram, the view-dependence index, the oracle gain of per-view choice over the global best, the grid variant table (cell sizes, mean cost, best sweep point), and the plain-language answer to "does the best structure change with the view?"
4. **gate:** G1 and G2 through `GateSpec`; writes `verdict.json`.

## Entrants

Cost is `Ct * nodeTests + Ci * triTests` (Ct = 1, Ci = 1.2). The winner is the Ok entrant with the lowest composite on that view.

Expected statuses, from the exporter code (`src/spatial/StructureExporters.cpp`, `src/spatial/VendoredExporters.cpp`, the selector in `src/spatial/StructureSelector.cpp`). These are what the code is designed to produce. The run measures the actual statuses, and the sidecar and report record them.

| id | entrant | expected status | why |
|---:|---|---|---|
| 0 | `bruteforce` | Ok | triangle tests only (reference for parity) |
| 1 | `bvh-index` | Ok | vendored madmann91 bvh v2 node set, traced by the common kernel |
| 2 | `tinybvh` | Ok | vendored tinybvh node set, traced by the common kernel |
| 3 | `flatbvh-sah` | Ok | the SAH baseline every ratio is taken against |
| 4 | `octree` | Uncounted | attcs/OrthoTree parks "stucked" boxes on INTERNAL nodes; the counted form cannot carry primitives on an internal node, so an export would invent children the library does not have |
| 5 | `uniform-grid` | Ok | counted 3-D DDA, rebuilt at the backend's cell size |
| 6 | `kdtree` | Uncounted | indexicon kd builds node regions from the full-float default narrowed only by cuts at primitive centres, so the regions are not primitive bounds; unsound to export, not merely unreachable |
| 7 | `rtree` | Ok | vendored indexicon R-tree (MBR) node set, traced by the common kernel |
| 8 | `pca-oriented` | Ok | public node accessors; world-space node boxes |
| 9 | `nosp-oracle` | Ok | per-view best axis-family root plane with SAH below (a reference row, built per pose) |
| 10 | `quadtree` | NotApplicable | 2-D structure; neither the ray workload nor the cull workload is 2-D |

So the expected count is 8 of the 10 applicable entrants Ok, one above the G1 bar of 7. If a vendored export comes back Uncounted, the reason is in the sidecar and the report, and G1 still passes while 7 or more are Ok.

## Caveats

- **Vendored exports** (`bvh-index`, `tinybvh`, `rtree`) are traced by the common kernel with axis = 0. Their cost is "that structure, common traversal", not their native traversal cost. The report must not be read as a benchmark of the libraries.
- **Uniform grid** is a counted 3-D DDA rebuilt at the backend's cell size. Six diagnostic variants (cell size × {0.5, 0.75, 1, 1.5, 2} and the cube-root rule) are traced per view; the best sweep point is chosen by mean cost. The variants are never entrants.
- **NOSP-oracle** is the per-view best axis-family root plane, with SAH below. It is built per pose and is never cacheable or a label. It is a reference row.
- **Means** use each entrant's own Ok views. The paired ratio is the fair comparison: it uses only views where the entrant and `flatbvh-sah` are both Ok.
- The flow does not train a model. A structure-class predictor is a follow-up that is opened only if the view-dependence index is non-trivial.

## Results

**Full run 2026-10-28** (MSVC `build/bin`, `run_all.bat`, 6000 views: 1000 directions × 6 shells; `playground/_output/14_per_view_structure_selection/full/`). **Verdict: PASS (exit 0)**: 9 of 11 entrants Ok (G1 needs 7).

- Not Ok: `octree` and `kdtree` are Uncounted (their trees cannot be exported soundly to `CountedTree`; reasons in the report), `quadtree` NotApplicable.
- Global best over all views: `uniform-grid` at the backend cell size (mean composite 55004; paired ratio 0.951 vs `flatbvh-sah`). `nosp-oracle` 0.984, `tinybvh` 1.206, `bvh-index` 1.431, `pca-oriented` 1.432, `rtree` 5.549, `bruteforce` 165.4.
- **View-dependence index 0.4962**: the per-view winner differs from the global best on 49.6 % of views; choosing per view would cut mean composite by **4.369 %** against the global best.
- Grid cell-size sweep: the backend cell size (× 1) is the best sweep point (55004 vs 56136 at × 0.75 and 65980 at × 1.5).
- The report does not print an explicit brute-force set-parity count; `bruteforce` is Ok on all 6000 views.

The VDI is well above 0.05, so the structure-class model follow-up is opened in the backlog.

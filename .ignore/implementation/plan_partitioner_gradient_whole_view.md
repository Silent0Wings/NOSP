# Implementation Plan: Partitioner Gradient — Variant A, Whole View (one structure per camera pose × depth level)

**Feature Name:** `partitioner-gradient-whole-view`
**Playground folder:** `playground/10_partitioner_gradient_whole_view/`
**Plan Status:** 🟢 Completed (variant A implemented through Gate 1; rows complete for both workloads)
**Parent:** `partitioner-gradient` ([plan_partitioner_gradient.md](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_partitioner_gradient.md)). All shared contracts (bucket, kernels, `.nospgrad`, tournament, Model 4, controller) live there; this file defines only the cell layout and its tests.
**Competes with:** `partitioner-gradient-mesh-chunks` (B), `partitioner-gradient-frustum-cells` (C) in the parent's Gate 1 tournament.
**Backlog entry:** `.ignore/todo/todo.md` → section J; mirrored in `todo_spatial_splitting.md`.
**Target Files:** `include/nosp/spatial/GradientCellLayout.hpp`, `src/spatial/GradientCellLayout.cpp` (`WholeViewLayout`), `tests/spatial/test_layout_whole_view.cpp`
**Architectural References:** `architectural_solution.md` §3.1, §3.4; `design_intent.md` §1.2; `plan_per_view_structure_selection.md` (this variant is its per-view result extended over depth levels and look offsets).

---

## 1. Problem Statement & Scope
**Cell = the whole view.** For each (camera position, orientation, depth level), one structure from the bucket is used for the whole bunny. This is the user's literal input/label contract: `[pose, orientation, depth level] → x_0V`. Runtime: one active slot; a switch replaces the structure for the entire mesh.

- Domains: 1 (whole bunny). Cells: 1. View-dependent cells: no. Layout overhead: 0.
- Strength: simplest; no dispatch overhead; memory = n structures.
- Weakness: one choice for the whole mesh. If different parts of the bunny prefer different structures, the gain is averaged away. B and C exist to test exactly that.
- **Non-goals:** no per-region choice; no new kernel.

## 2. Golden Rules
Inherited from the parent. In addition, variant A must reproduce `per-view-structure-selection` exactly for W_ray (bit-equal costs), so the two entries can never disagree about which structure wins a view.

## 3. Baseline State (verified 2026-10-06)
No layout code exists. `StructureSelector` (planned, `per-view-structure-selection`) computes the same W_ray quantity for one radius. Nothing computes W_cull per structure.

## 4. Staged Implementation Breakdown
### Stage 1: Header Contracts
- [x] **Stage 1, Item 1:** `class WholeViewLayout final : public GradientCellLayout` — `CellCount() == 1`, `DomainCount() == 1`, `DomainOf(0) == 0`, `ViewDependentCells() == false`; `SegmentRay` emits one segment `[ray.tMin, ray.tMax]` for cell 0; `CellFrusta` emits the full frustum for cell 0; both `CountOverhead` overloads add nothing.
  - Delivered in `include/nosp/spatial/GradientCellLayout.hpp` + `src/spatial/GradientCellLayout.cpp`. The ray parameter range lives on `LayoutFrame` (`nearT`/`farT`) because raylib's `Ray` carries no range, and the counted kernel takes it as defaulted arguments; with the frame's default full range the kernel follows `TraverseRay`'s exact float path.

### Stage 2: Core Algorithm
- [x] **Stage 2, Item 1:** collection `nosp_partitioner_gradient --variant whole-view --workload both` over the parent's pose set (6 levels × directions × look offsets).
  - Delivered: `src/tools/PartitionerGradientMain.cpp`. Run at 6 levels × 512 directions (3,072 poses) × 32² rays; both workloads counted in the same pass. Direction count is 512 rather than 1,024 because the `bruteforce` entrant's counted cost is `rays × 4,968` triangle tests and dominates the run (170 s at 512; the parity properties depend on the pose set, not on its density).
- [x] **Stage 2, Item 2:** gradient maps per depth level — this variant's maps are the closest to the user's sketch: one winner per pose cell per level.
  - Delivered: `playground/10_partitioner_gradient_whole_view/scripts/plot_partitioner_gradient.py` (`gradient_d<L>.png`, `margin_d<L>.png`, `gradient_d<L>.txt`).

### Stage 3: Verification
| HTP | Test (file :: name) | Exact assertion | Result |
|---|---|---|---|
| U | `test_layout_whole_view.cpp :: trivial_layout` | 1 cell, 1 domain, one full segment per ray, full frustum, zero overhead | PASS |
| G | `... :: equals_structure_selector` | W_ray costs bit-equal `StructureSelector::Evaluate` on 48 bunny poses at the 1× shell | PASS — 48 poses × 2 shared entrants, 0 mismatches |
| G | `... :: equals_plain_query` | W_cull: visible set and counts equal a direct `QueryCountedTree` on the full frustum, for every slot | PASS — 192 slot-queries, 0 count and 0 visible-set mismatches |
| U | `... :: separability_trivial` | with one cell, the per-cell argmin equals the joint optimum (sanity case of the parent's exhaustive test) | PASS — 96 comparisons, 0 mismatches |
| G | `... :: ray_hit_parity` (added) | every slot's closest hit equals a 4,968-triangle brute-force scan | PASS — 49,152 hit comparisons, 0 mismatches |
| E | parent `REPORT.md`, column A | net oracle gain per level and pooled, both workloads | DELIVERED — see §6 |

## 5. Acceptance Criteria
- [x] All rows pass; parent parity and determinism rules hold; 0 warnings under `-Wall -Wextra -Werror`.
- [x] The variant enters the tournament with complete rows for both workloads. Keep/drop is decided only by the parent's computed Gate 1 rules.

## 6. Outcome (measured, 2026-10-07)

Gate 1 completed with **rows for both workloads**. Global best = the single structure with the lowest total cost over the whole dataset, per workload (the status quo every variant must beat). Primary run = the idea's own flow `full` mode: 6,144 poses (6 shells × 1,024 directions) × 64² rays, 100,663,296 ray traces × 4 slots, 3,182.8 s.

| workload | global-best slot | pooled net oracle gain | view-dependence index | flat share | best depth level | rule 1 |
|---|---|---:|---:|---:|---:|---|
| W_ray | 1 (`flatbvh-sah-leaf4`) | **0.000000 %** | 0.000000 | 1.000000 | 0.000000 % on all 6 | **NOTHING TO LEARN** |
| W_cull | 0 (`bruteforce`) | **0.836207 %** | 0.104329 | 0.899089 | 5.017240 % (level 0) | KEPT |

A 512-direction × 32² cross-check agrees on every pooled figure to within a few hundredths of a percent (W_cull 0.838139 %, level 0 5.028835 %), so the verdict does not depend on sampling density.

**Recommendation (workload):** `W_cull`. Variant A is kept for `W_cull` and is not trained for `W_ray`. The idea's flow returns PASS (exit 0) and its independent recomputation of the Gate 1 rules matches the C++ tournament on all 32 compared pairs (max |difference| 4.6e-07).

Two results are worth stating plainly rather than burying:

1. **Whole-view switching buys exactly nothing for ray traversal.** At the plan's own scale the gain is 0.000000 % on **every** depth level, the view-dependence index is 0.000000 and the flat share is 1.000000: all 6,144 poses across the whole sphere, at every distance, choose the same structure. This is the same verdict `per-view-structure-selection` anticipated for its own view-dependence index, reached independently: with these structures, one cached structure is as good as the per-view optimum on the bunny.
2. **For culling, the oracle is a linear scan at five of six depth levels.** `bruteforce` has the lowest total culling cost at levels 1–5 because a fully-covered frustum tests every object anyway, so a hierarchy only adds node tests on top of the same object tests. The BVH wins only at the closest shell (level 0, 5.017 %), where part of the mesh falls outside the view. Variant A's entire culling gain therefore comes from one depth level out of six.

Both readings are consequences of the counted cost rules, not of a tuning choice; the raw counts are stored, so the weight ratios can be swept without recollecting. See `.ignore/benchmark_results/partitioner_gradient/REPORT.md` for the commands, the bucket table with every exclusion reason, and the per-level rows.

**Not implemented in this stage** (declared, not silently absent): Model 4 training, `StructureSwitchController`, `GradientSwitchIndex`, the scripted-path oracle switch rate (needs `runtime-inference-replay-runner`), the orientation ablation and weight-ratio sweeps, and the `.nospgrad` container framing (the same raw counts ship in `records.bin` with a CRC32).



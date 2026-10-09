# Implementation Plan: Partitioner Gradient — Variant A, Whole View (one structure per camera pose × depth level)

**Feature Name:** `partitioner-gradient-whole-view`
**Playground folder:** `playground/10_partitioner_gradient_whole_view/`
**Plan Status:** 🟡 Planned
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
- **Stage 1, Item 1:** `class WholeViewLayout final : public GradientCellLayout` — `CellCount() == 1`, `DomainCount() == 1`, `DomainOf(0) == 0`, `ViewDependentCells() == false`; `SegmentRay` emits one segment `[ray.tMin, ray.tMax]` for cell 0; `CellFrusta` emits the full frustum for cell 0; both `CountOverhead` overloads add nothing.

### Stage 2: Core Algorithm
- **Stage 2, Item 1:** collection `nosp_partitioner_gradient --variant whole-view --workload both` over the parent's pose set (6 levels × 1,024 directions × look offsets).
- **Stage 2, Item 2:** gradient maps per depth level (parent Stage 2, Item 4) — this variant's maps are the closest to the user's sketch: one winner per pose cell per level.

### Stage 3: Verification
| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| U | `test_layout_whole_view.cpp :: trivial_layout` | 1 cell, 1 domain, one full segment per ray, full frustum, zero overhead |
| G | `... :: equals_structure_selector` | W_ray costs bit-equal `StructureSelector::Evaluate` on 48 bunny poses at the 1× shell |
| G | `... :: equals_plain_query` | W_cull: visible set and counts equal a direct `QueryCountedTree` on the full frustum, for every slot |
| U | `... :: separability_trivial` | with one cell, the per-cell argmin equals the joint optimum (sanity case of the parent's exhaustive test) |
| E | parent `REPORT.md`, column A | net oracle gain per level and pooled, both workloads |

## 5. Acceptance Criteria
- All rows pass; parent parity and determinism rules hold; 0 warnings `/W4 /WX`.
- The variant enters the tournament with complete rows for both workloads. Keeping or dropping it is decided only by the parent's computed Gate 1 rules.

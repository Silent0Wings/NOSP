# Implementation Plan: Multi-Level (Depth 1–3) Labels with Mixed Families

**Feature Name:** `multi-level-mixed-family-labels`
**Playground folder:** `playground/06_multi_level_mixed_family_labels/`
**Plan Status:** 🟡 Planned
**Backlog entry:** `.ignore/todo/todo.md` → *Real-Data Pipeline Runners & Architectural Remediation*, entry C11
**Depends on:** `split-family-registry`, `hierarchical-collector-integration` (existing open entry), `hierarchical-dataset-python-reader` (existing open entry)
**Target Files:**
- `include/nosp/spatial/HierarchicalLabeler.hpp`, `src/spatial/HierarchicalLabeler.cpp` (per-node family selection)
- `src/spatial/HierarchicalDatasetExporter.cpp` (record the family id + params per node)
- `tests/spatial/test_hierarchical_labeler.cpp`, `tests/spatial/test_hierarchical_dataset_exporter.cpp`

---

## 1. Problem Statement & Scope

### 1.1 Problem
Every result so far is about **one root split**, and below the root, `BuildWithSplit` recurses with ordinary SAH (`SplitConstrainedBuilder.hpp:51-53,83-84`). `design_intent.md` §1.3 records that "root identity is largely washed out by SAH recursion" (bunny candidate spread 41% vs ≤ 6% family gap). If view-dependence matters, it is likely to show **below the root**, which is untested:
- `HierarchicalLabeler` builds greedy depth 1–3 trees (`HierarchicalLabeler.hpp:3-36`) but **disables the view-depth family everywhere** (`:22-36`) and knows only the axis family;
- nothing in the collector emits hierarchical records (`hierarchical-collector-integration` is open).

### 1.2 Scope
- `HierarchicalLabelerConfig::families` (a list of registry ids, default `{axis}` for bit-identity with today's labels).
- At each internal node, the greedy step evaluates **every enabled family** on that node's triangle subset and rays, and picks the min-cost candidate across families. The node records `{familyId, candidateIndex, params[4], cost, perFamilyBestCost[]}`.
- Export: `NOSPHIE` v2 adds `familyId` + `params[4]` + `perFamilyBestCost[5]` per node. Bump the version; the v1 reader rejects v2 with a clear message.
- Report: per depth level, family win counts (feeds `family-comparison-report`).

### 1.3 Non-Goals
- No global (non-greedy) tree optimization.
- No training on hierarchical labels (that is `recursive-node-wise-predictor` downstream).

## 2. Golden Rules
1. **Default config is bit-identical** to today's labeler output (families = {axis}).
2. **Each node is scored on the full ray set** with the same cost definition. A node's cost is the cost of the whole tree with that node's split forced, so per-node choices are comparable to the root-only result.
3. **Degenerate nodes stop recursion and are recorded**, never silently replaced by a leaf whose cost is counted as a win.

## 3. Baseline State (verified 2026-10-06)
- `LabelNode` / `HierarchicalLabel` (`HierarchicalLabeler.hpp:94-128`); max depth 3; footprint-based depth clamp.
- `HierarchicalDatasetExporter` + tests exist (`nosp_hier_export_tests`).

## 4. Implementation Stages
1. Thread `SplitFamilyRegistry` + the enabled ids through the labeler config.
2. Per-node family loop; record per-family bests.
3. `NOSPHIE` v2 writer/reader + Python mirror (coordinate with `hierarchical-dataset-python-reader`).
4. Collector integration via `hierarchical-collector-integration` with `--hier-families`.

## 5. Heightened Test Protocol
| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| G | `test_hierarchical_labeler.cpp :: default_families_bit_identical` | families = {axis} → output identical to the pre-change labeler on 16 bunny poses |
| U | `... :: node_picks_min_across_families` | a hand-built scene where camera_frame wins at the root but axis wins at depth 1 → recorded family ids {2, 0, …} |
| U | `... :: per_family_best_recorded` | `perFamilyBestCost[k]` equals the independent single-family run's node best |
| U | `... :: depth_cap_respected` | no node with depth > 3 |
| N | `... :: degenerate_node_stops` | a node with < 2 triangles or all-degenerate candidates → leaf with a `degenerate` flag, and its cost is not counted as an improvement |
| N | `test_hierarchical_dataset_exporter.cpp :: v1_reader_rejects_v2` | clear error message |
| D | `... :: thread_invariant` | 1 vs N threads → identical `.hier` bytes |
| I | `... :: bunny_depth3_all_families` | 16 bunny views, all 5 families: every tree has ≥ 1 internal node; the family-win table is produced |
| E | `.ignore/benchmark_results/hierarchical_family_wins_bunny.md` | per-level family win counts + mean cost vs root-only best vs SAH |

## 6. Risks & Mitigations
- **Cost explosion.** At depth 3 with all families, up to 7 internal nodes × ~1,000 candidates. Mitigation: per-node family subsets via config; the canonical run uses axis + camera_frame + pca at depth ≥ 1, with free_oriented at the root only. Record the choice in provenance.

## 7. Verification Commands
```
ctest --test-dir build -C Release -R hierarch --output-on-failure
```

## 8. Done When
- Hierarchical labels with per-node family choice exist on the bunny, and the per-level family-win report exists.

## Execution log 2026-10-15
- Owner decisions: node-local cost (golden rule 1 kept, rule 2 not adopted), all 5 families at every node, node-local PCA frame.
- Stages 1-3 implemented (config families, per-node loop, NOSPHIE v2 + Python mirror); `nosp_hier_datagen --families` writes v2. Stage 4 (collector `--hier-families`) is open.
- HTP: G (bit-identical default) pass; U first-minimum per node and per-family bests == independent runs pass; U depth cap pass; N v1 refuses v2 content pass; D reruns identical pass; I win table produced (quick data). Open: thread invariance, the degenerate-node flag.
- E: `.ignore/benchmark_results/hierarchical_family_wins_bunny.md`.

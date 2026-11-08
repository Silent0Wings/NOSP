# Implementation Plan: Per-View Structure Selection (which partitioning algorithm is best for this view)

**Feature Name:** `per-view-structure-selection`
**Playground folder:** `playground/14_per_view_structure_selection/`
**Plan Status:** 🟢 Implemented 2026-10-16 (built + unit-tested; NOT run — full run pending the `run-playground-14` todo). Decisions taken while implementing: the NOSP-oracle row is a measured REFERENCE, never a winner (not cacheable); the uniform grid is a multi-cell ray-tracing grid at the backend's cell size traced by a counted DDA (not the sparse-hash layout); vendored exports are traced by the common kernel (axis 0), never reported as native traversal cost; octree and kdtree stay Uncounted.
**Backlog entry:** `.ignore/todo/todo.md` → *Real-Data Pipeline Runners & Architectural Remediation*, section C (entry `per-view-structure-selection`); mirrored in `.ignore/todo/todo_spatial_splitting.md`
**Category name in `nosp_collect`:** `structures` (alias `algorithms`); see `plan_collection_campaign_runner.md`
**Depends on:** `split-family-registry` (the NOSP-oracle entrant reuses the best family plane); `bunny-ground-truth-dataset` (provenance)
**Target Files:**
- `include/nosp/spatial/CountedTree.hpp`, `src/spatial/CountedTree.cpp` (new: n-ary counted tree + shared counted kernel)
- `include/nosp/spatial/StructureExporters.hpp`, `src/spatial/StructureExporters.cpp` (new: one exporter per backend)
- `include/nosp/spatial/GridDdaTraversal.hpp`, `src/spatial/GridDdaTraversal.cpp` (new: counted 3D-DDA for the uniform grid)
- `include/nosp/spatial/StructureSelector.hpp`, `src/spatial/StructureSelector.cpp` (new: per-view scoring + winner)
- `include/nosp/spatial/StructureDatasetSchema.hpp`, `src/spatial/StructureDatasetFile.cpp` (new `.nospstruct` sidecar)
- `src/spatial/BatchDataCollector.cpp` (write the sidecar when the category is active)
- `tools/training/nosp_struct_schema.py`, `tools/training/tests/test_struct_schema.py` (new)
- `tests/spatial/test_counted_tree.cpp`, `tests/spatial/test_structure_selector.cpp` (new)

**Architectural References:** `architectural_solution.md` §3.1 (ray-grid traversal metric, cost objective), §3.4 (comparison suite: BruteForce oracle, grid, octree, BVH, NOSP); `.agents/AGENTS.md` (fairness: same intersection math for every backend, oracle parity); `design_intent.md` §1.2 (fair comparison).

---

## 1. Problem Statement & Scope

### 1.1 Problem
The user wants to "split by many spatial partitioning algorithms and suggest which one is optimal for that view". Today:
- The per-view labels choose a **root plane** under one builder (SAH below the root). They never compare *different structures*.
- The comparison suite (`ComparisonHarness`) runs every backend, but only as **frustum queries** with **wall-clock timing**. `SpatialIndex::Query` exposes no traversal counters, so there is no reproducible per-view "which structure is cheapest" number.
- Most backends wrap third-party internals (`madmann91/bvh`, `tinybvh`, `orthotree`, `sparse_spatial_hash`, indexicon kd/quad/R-tree), which the shared `TraverseRay` kernel cannot see.

### 1.2 Decision (user, 2026-10-06): deterministic counts decide "best"
Each backend is traversed by the **same M×M ray grid** (the one the plane labels use) through **one shared counted kernel**, and the winner is the lowest composite cost `Ct·nodeTests + Ci·triTests` (`CompositeTraversalCost`, `TraversalKernel.hpp:64`). Latency is optional and diagnostic only (`--timing-repeats`, campaign plan §1.3).

### 1.3 Scope
- **Entrants:** BruteForce (oracle, no tree), `BVHIndex` (madmann91 SAH), `TinyBVHIndex`, `BinnedSAHSplitter`-built `FlatBVH` (today's label baseline "SAH"), `OctreeIndex` (orthotree), `UniformGridIndex` (sparse hash), `IndexiconKDTreeIndex`, `IndexiconRTreeMBRIndex`, `PCAOrientedIndex`, and **NOSP-oracle** (that view's best family plane as the root, SAH below it, via `SplitConstrainedBuilder`). `IndexiconQuadtreeIndex` is 2-D and is listed as `not_applicable`.
- **Mechanism:** every hierarchical backend is **exported** to a common n-ary `CountedTree` (node AABB, child range, primitive range) and traversed by one kernel. The uniform grid is traversed by a counted 3D-DDA (one cell visit = one node test, per-ray mailboxing so a triangle is tested at most once per ray). BruteForce counts `triTests = triangles` per ray and 0 node tests.
- **Build once, trace per view.** Every entrant except NOSP-oracle is view-independent, so it is built once per mesh and cached. Only the trace varies per pose. NOSP-oracle is built per pose.
- **Output:** a `.nospstruct` sidecar per mesh (per pose, per entrant: nodeTests, triTests, composite, plus the winner and its margin over the runner-up) and a summary that answers the question the user actually asked: **does the best structure change with the view at all?**

### 1.4 Non-Goals
- No model that predicts the structure class. That is a follow-up, worth doing only if the view-dependence index (Stage 3) is non-trivial.
- No frustum-culling (instance) workload. That is `neural-index-real-predictor` → `instance-culling-labeler`. This entry measures triangle ray traversal, the same workload as the plane labels.
- No silent exclusion. A backend whose internals cannot be exported is reported as `uncounted` with a reason. It is never scored by a substitute.

---

## 2. Architectural Principles & Golden Rules
1. **One kernel.** No entrant counts its own tests. Exporters only translate structure. The `TraverseCountedTree` kernel is the only code that increments counters (static check, like `single_scorer_enforced`).
2. **Exported tree equals the backend.** An exported tree must answer every ray of the grid with the same closest hit as BruteForce (oracle parity) **and** must contain exactly the backend's node boxes and leaf primitive sets (structural parity against the backend's own node dump).
3. **Kernel parity with the label kernel.** A `FlatBVH` exported to a `CountedTree` must give **bit-identical** hits and box/tri counts to `TraverseRay<true>` on the bunny. This ties the new kernel to the existing labels.
4. **Equal build inputs.** All entrants are built from the same per-triangle AABB list in the same order. Leaf-size and depth settings come from one `PartitionConfig` where a backend accepts them; the effective per-backend config is recorded in provenance.
5. **Zero allocation per trace.** The traversal stack and the mailbox array are per-worker scratch, sized at build time. `NOSP_EXPECT_NO_ALLOC` wraps the per-pose trace of every entrant.
6. **Namespace:** `nosp::spatial`.

---

## 3. Baseline State (verified 2026-10-06)
- `TraverseRay<Count>` over `FlatBVH` (binary `BvhNode`, 32 bytes) with near-first order and tmax shrink; `RayHit::{boxTests, triTests}`; `TraversalStats`; `CompositeTraversalCost` (`include/nosp/spatial/TraversalKernel.hpp:22-140`).
- Backends and their third-party internals: `OctreeIndex.cpp` (`orthotree/octree.h`), `UniformGridIndex.cpp` (`spatial/sparse_spatial_hash.hpp`), `BVHIndex.cpp` (`bvh/v2/binned_sah_builder.h`), `TinyBVHIndex.cpp` (`tinybvh/tiny_bvh.h`), `IndexiconAdapters.cpp` (`kdtree.hpp`, `quadtree.hpp`, `rtree_mbr.hpp`), `PCAOrientedIndex.cpp` (own `Node` array, read-only accessor), `BruteForceIndex.cpp`.
- `MetricsCollector::TraversalCounters {nodeTests, primitiveTests}` exists but no backend fills it.
- `ComparisonHarness` measures wall-clock frustum queries; "only the counts are pinned" refers to visible counts, not traversal effort (`ComparisonHarness.hpp:35-37`).
- `SplitConstrainedBuilder::BuildWithSplit` builds the NOSP-oracle tree.

---

## 4. Staged Implementation Breakdown

### Stage 1: Header Contracts & Data Structures

**Stage 1, Item 1: `CountedTree`**
```cpp
namespace nosp::spatial {
struct CountedNode {
    BoundingBox   box;
    std::uint32_t firstChild = 0;  // index into nodes (children contiguous)
    std::uint16_t childCount = 0;  // 0 = leaf
    std::uint16_t pad = 0;
    std::uint32_t firstPrim  = 0;  // index into primIndices (leaves only)
    std::uint32_t primCount  = 0;
};
struct CountedTree {
    std::vector<CountedNode>   nodes;        // nodes[0] = root
    std::vector<std::uint32_t> primIndices;  // caller-space triangle ids
    std::uint16_t maxChildren = 0;           // 2 (BVH/kd), 8 (octree), M (R-tree)
    std::uint32_t maxDepth    = 0;           // sizes the traversal stack
};
struct CountedScratch {                      // per worker, sized once
    std::vector<std::uint32_t> stack;
    std::vector<std::pair<float, std::uint32_t>> childOrder; // ≤ maxChildren, near-first sort
};
template <bool Count>
[[nodiscard]] RayHit TraverseCountedTree(const CountedTree&, std::span<const Triangle>,
                                         Ray, CountedScratch&, TraversalStats*) noexcept;
}
```
Node-test rule: every child box tested with the slab test counts as 1 node test (identical to `TraverseRay`, which counts the box of each popped node). Children are visited near-first by slab entry `t`, with the same tmax shrink.

**Stage 1, Item 2: Grid DDA**
```cpp
struct CountedGrid { BoundingBox bounds; std::array<std::uint32_t,3> dims; Vector3 cell;
                     std::vector<std::uint32_t> cellStart, cellPrims; };  // CSR
struct GridScratch { std::vector<std::uint32_t> mailbox; std::uint32_t rayStamp = 0; };
template <bool Count>
[[nodiscard]] RayHit TraverseCountedGrid(const CountedGrid&, std::span<const Triangle>,
                                         Ray, GridScratch&, TraversalStats*) noexcept;
```
One visited cell = 1 node test. Early exit when the next cell's entry `t` exceeds the closest hit.

**Stage 1, Item 3: Exporters**
```cpp
enum class ExportStatus : std::uint8_t { Ok, Uncounted, NotApplicable };
struct ExportResult { ExportStatus status; std::string reason; };
ExportResult ExportFlatBvh(const FlatBVH&, CountedTree&);
ExportResult ExportBvhIndex(const BVHIndex&, CountedTree&);          // madmann91 nodes
ExportResult ExportTinyBvh(const TinyBVHIndex&, CountedTree&);
ExportResult ExportOctree(const OctreeIndex&, CountedTree&);         // orthotree node map
ExportResult ExportUniformGrid(const UniformGridIndex&, CountedGrid&);
ExportResult ExportKdTree(const IndexiconKDTreeIndex&, CountedTree&);
ExportResult ExportRTree(const IndexiconRTreeMBRIndex&, CountedTree&);
ExportResult ExportPcaOriented(const PCAOrientedIndex&, CountedTree&); // oriented: see Item 4
```
Each backend gains, at most, one read-only accessor to its internal state (e.g. `const bvh::v2::Bvh<...>& Native() const`). No behaviour change.

**Stage 1, Item 4: Oriented entrants.** `PCAOrientedIndex` stores boxes in a rotated frame. Its export carries a frame, and the kernel transforms the ray into that frame once per ray (counts unaffected). The NOSP-oracle tree is an ordinary `FlatBVH` from `BuildWithSplit` and uses `ExportFlatBvh`.

**Stage 1, Item 5: Selector + sidecar**
```cpp
struct EntrantId { std::uint16_t id; std::string_view name; };  // frozen ids 0..10
struct EntrantCost { std::uint64_t nodeTests, triTests; double composite; ExportStatus status; };
struct StructureViewResult {
    std::array<EntrantCost, kEntrantCount> costs;
    std::uint16_t winner; float marginPct;   // winner vs runner-up, composite
    std::uint32_t tieMask;                   // entrants within 0.1% of the winner
};
class StructureSelector {
public:
    void BuildViewIndependent(std::span<const Triangle>, const PartitionConfig&); // once per mesh
    StructureViewResult Evaluate(std::span<const Ray> rays, const SplitPlane* nospRoot,
                                 StructureScratch&) const;                       // per pose
};
```
Sidecar `.nospstruct`: magic `NOSPSTRC`, version 1, entrant table {id, name, status, configString}, then per view: `costs` + winner + margin + tieMask. CRC32, ordered writer, same checkpoint discipline as `.nospds`.

### Stage 2: Core Algorithm & Implementation
1. **Stage 2, Item 1:** `TraverseCountedTree` + `ExportFlatBvh`, then the bit-identity gate against `TraverseRay<true>` before any other exporter is written.
2. **Stage 2, Item 2:** exporters, in feasibility order: PCAOriented (own code), madmann91 BVH, tinybvh, orthotree, indexicon kd / R-tree. For each one, first add the structural dump and its parity test, then the export. If a library's internals cannot be reached without patching the vendored copy, mark it `Uncounted` with that reason. **Do not patch `external/`.**
3. **Stage 2, Item 3:** `CountedGrid` built from `UniformGridIndex`'s cell map (or, if the hash is opaque, rebuilt with the same cell size and bounds, proven equal by a cell-membership parity test), then the counted DDA.
4. **Stage 2, Item 4:** `StructureSelector`: build all view-independent entrants once; per pose, trace the shared ray grid through each; the NOSP-oracle entrant takes the best family plane from the same unit of work (campaign plan §1.4); winner = composite argmin with ties within 0.1%.
5. **Stage 2, Item 5:** sidecar writer in `BatchDataCollector` (only when `structures` is active), provenance records the entrant table and configs; Python reader with an `itemsize` assert.

### Stage 3: Verification, Parity & Benchmarking
CTest targets `nosp_counted_tree_tests`, `nosp_structure_selector_tests`.

| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| G | `test_counted_tree.cpp :: flatbvh_export_bit_identical` | bunny SAH `FlatBVH`, 48 poses × 64² rays: hit `t`, `prim`, `boxTests`, `triTests` equal to `TraverseRay<true>` for every ray |
| U | `... :: nary_near_first_order` | hand-built 4-child node: children are tested in ascending entry `t`; counts match a hand count |
| U | `... :: grid_dda_counts_fixture` | 4×4×4 grid, axis-aligned ray: exactly 4 cell visits; a triangle spanning 3 cells tested once (mailbox) |
| G | `test_structure_selector.cpp :: oracle_parity_all_entrants` | every `Ok` entrant: closest hit per ray equals BruteForce (prim equal or same `t` within 1e-6) on the bunny, 48 poses — 100% |
| G | `... :: structural_parity_per_backend` | exported node boxes and leaf prim sets equal the backend's own node dump (sorted compare) |
| G | `... :: single_kernel_enforced` | static check: no `++.*Tests` outside `TraversalKernel`, `CountedTree.cpp`, `GridDdaTraversal.cpp` |
| U | `... :: bruteforce_counts` | BruteForce: nodeTests 0, triTests = rays × triangles |
| U | `... :: winner_is_argmin_with_ties` | winner == composite argmin; `tieMask` marks exactly the entrants within 0.1% |
| N | `... :: uncounted_backend_reported` | an entrant forced to `Uncounted` never wins and appears in the sidecar with its reason |
| N | `test_struct_schema.py :: rejects_unknown_entrant` / `rejects_crc_mismatch` | raises |
| D | `... :: thread_invariant_sidecar` | 1 vs 8 threads → identical `.nospstruct` bytes |
| U | `... :: trace_no_alloc` | `NOSP_EXPECT_NO_ALLOC` around one pose's `Evaluate` after warm-up |
| I | `... :: bunny_32_views` | 32-view bunny collection with `--categories axis,structures` → sidecar valid, ≥ 7 entrants `Ok` |
| E | `.ignore/benchmark_results/structure_selection_bunny.md` | per-entrant mean/median composite cost vs SAH; per-pose winner histogram; **view-dependence index** = share of poses whose winner differs from the single globally best entrant, and the oracle gain of per-view choice over that global best; the 3-mesh version once the campaign runner lands |

---

## 5. Definite Acceptance Criteria
- 100% oracle parity for every `Ok` entrant on 48 bunny poses; `FlatBVH` export bit-identical to the label kernel.
- At least 7 of the 10 applicable entrants export as `Ok`; every other entrant has a stated reason.
- Sidecar byte-identical across thread counts; `NOSP_EXPECT_NO_ALLOC` passes; 0 warnings under MSVC `/W4 /WX`.
- The evidence artifact states the view-dependence index. **If it is ~0 (one structure wins at every view), the report says so plainly:** per-view structure suggestion then has no value on that mesh, and a structure-class model is not opened.

## 6. Risks & Mitigations
- **Opaque third-party internals.** Some libraries may not expose nodes. Mitigation: `Uncounted` with a reason, never a reimplementation passed off as the library.
- **Unequal leaf sizes bias the result.** Mitigation: one `PartitionConfig`, per-backend effective config recorded, and an equal-leaf-size table in the evidence artifact.
- **Grid cost depends heavily on cell size.** Mitigation: report the grid at three cell sizes (the backend default, √n-per-axis, and the best of a 5-point sweep), labeled separately so the grid is not handicapped by one arbitrary setting.

## 7. Verification Commands
```
cmake --build build --config Release --target nosp_counted_tree_tests nosp_structure_selector_tests
ctest --test-dir build -C Release -R "counted_tree|structure_selector" --output-on-failure
build\bin\Release\nosp_collect.exe --out .ignore\benchmark_results\struct_bunny --meshes bunny --categories axis,structures --views 32 --rays 32
tools\training\.venv\Scripts\python -m pytest tools/training/tests/test_struct_schema.py -q
```

## Re-run 2026-11-07 (passing-ideas review)

Re-run in full (`run_all.bat --force`) after the shared fixes S1-S3 of `.ignore/review/passing_ideas_2026-11-07.md` (exporter near-first hints, the nosp-oracle row status, and global best never nosp-oracle). Gate, thresholds and view counts unchanged. Log: `.ignore/review/reruns_2026-11-07/14_per_view_structure_selection.log`; old verdict: `.ignore/review/old_verdicts_2026-11-07/14_per_view_structure_selection.verdict.json`.

| | verdict | detail |
|---|---|---|
| old | PASS 9/11 | VDI 0.4962, oracle gain 4.369 % (ungated) |
| new | PASS 9/11 | VDI 0.3955, oracle gain 5.693 % (ungated); tinybvh wins 60.45 % of views, uniform-grid 35.48 % |

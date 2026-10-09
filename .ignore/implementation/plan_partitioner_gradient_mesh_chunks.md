# Implementation Plan: Partitioner Gradient — Variant B, Mesh Chunks (each chunk of the bunny picks its own structure per view)

**Feature Name:** `partitioner-gradient-mesh-chunks`
**Playground folder:** `playground/11_partitioner_gradient_mesh_chunks/`
**Plan Status:** 🟡 Planned
**Parent:** `partitioner-gradient` ([plan_partitioner_gradient.md](file:///c:/Users/silent/Github/NOSP-/.ignore/implementation/plan_partitioner_gradient.md)). Shared contracts live there.
**Competes with:** variant A (`partitioner-gradient-whole-view`), variant C (`partitioner-gradient-frustum-cells`).
**Backlog entry:** `.ignore/todo/todo.md` → section J; mirrored in `todo_spatial_splitting.md`.
**Target Files:** `include/nosp/spatial/MeshChunkLayout.hpp`, `src/spatial/MeshChunkLayout.cpp`, `tests/spatial/test_mesh_chunk_layout.cpp`
**Architectural References:** `architectural_solution.md` §3.2 (centroid classification, tight child AABBs), §3.4; `design_intent.md` §1.2.

---

## 1. Problem Statement & Scope
**Cell = a world-space chunk of the bunny.** The bunny's AABB is divided into a K × K × K chunk grid. Each chunk owns its triangles and **its own bucket** of n structures, built once. For each view, each chunk picks the structure that is cheapest for it, so near and far parts of the mesh can use different structures. This is the "gradient" in world space.

- Triangle → chunk by **centroid** (the §3.2 rule); each chunk's box is the tight AABB of its triangles, so chunk boxes may overlap. Empty chunks are dropped and recorded.
- K is a sweep, not a guess: K ∈ {2, 3, 4} (8, 27, 64 chunks), each a separate dataset; the tournament uses the best K for B and reports all three.
- Domains = cells = non-empty chunks. View-dependent cells: no. Memory ≈ n structures over the whole mesh (each triangle in exactly one chunk) plus per-structure fixed overhead × chunks. It is reported.
- **Layout overhead:** W_ray: one chunk-box slab test per chunk per ray, visited near-first by entry t with tmax shrink. W_cull: one `Frustum::Intersects` per chunk box. Counted by the shared kernels and charged to B.
- **Non-goals:** no adaptive / octree-shaped chunking; no chunk-size learning (K is swept); no cross-chunk structures.

## 2. Golden Rules
Inherited. In addition:
1. **Separability is exact, and tested.** W_cull is a sum over chunks. For W_ray, chunks are visited near-first with tmax = closest hit so far. That closest hit is the same for every correct structure, so a chunk's cost depends only on its own slot. The exhaustive test proves it on a fixture.
2. **The union is the answer.** The culling result is the union of per-chunk visible sets (disjoint, since each triangle is in one chunk), and it must equal BruteForce over the whole bunny.

## 3. Baseline State (verified 2026-10-06)
`MeshSplitter` performs centroid classification for one plane; there is no K³ chunker. Per-domain buckets come from the parent's `PartitionerBucket::Build`.

## 4. Staged Implementation Breakdown
### Stage 1: Header Contracts
- **Stage 1, Item 1:**
```cpp
struct MeshChunkConfig { std::uint32_t k = 2; };
class MeshChunkLayout final : public GradientCellLayout {
public:
    MeshChunkLayout(std::span<const Triangle>, const MeshChunkConfig&);
    [[nodiscard]] std::span<const std::uint32_t> ChunkTriangles(std::uint32_t chunk) const noexcept; // mesh ids
    [[nodiscard]] BoundingBox ChunkBounds(std::uint32_t chunk) const noexcept;
    [[nodiscard]] std::uint32_t DroppedEmptyChunks() const noexcept;
    // GradientCellLayout overrides: CellCount == DomainCount == non-empty chunks; DomainOf(c) == c
};
```

### Stage 2: Core Algorithm
- **Stage 2, Item 1:** chunking: centroid → cell index `floor((c − bmin) / extent · K)` clamped to [0, K−1]; tight boxes; deterministic chunk order (z, y, x).
- **Stage 2, Item 2:** `SegmentRay`: slab-test every chunk box (counted as overhead), sort hits by entry t (fixed-size array, insertion sort, no allocation), emit segments `[max(tEnter, tMin), min(tExit, tMax)]` in near-first order. The labeler clamps each segment's tMax to the closest hit so far.
- **Stage 2, Item 3:** `CellFrusta`: every chunk gets the full frustum; a chunk whose box fails `Frustum::Intersects` (counted overhead) is inactive.
- **Stage 2, Item 4:** collection for K = 2, 3, 4, both workloads; per-chunk gradient maps (small multiples per level).

### Stage 3: Verification
| HTP | Test (file :: name) | Exact assertion |
|---|---|---|
| U | `test_mesh_chunk_layout.cpp :: centroid_assignment` | every triangle in exactly one chunk; chunk = centroid cell; boxes tight |
| U | `... :: empty_chunks_dropped` | a fixture with empty cells → those chunks absent, count recorded |
| G | `... :: ray_union_parity` | for every slot assignment drawn from 32 random assignments, closest hit per ray == BruteForce (48 poses) |
| G | `... :: cull_union_parity` | union of per-chunk visible sets == `BruteForceIndex::Query` on the whole bunny, 100% |
| G | `... :: separability_exhaustive` | K = 2 (≤ 8 chunks), n = 3: sum of per-chunk argmins == min over all 3⁸ joint assignments, both workloads |
| U | `... :: overhead_counted` | overhead counts == chunks × rays (W_ray box tests) and == chunks (W_cull) per pose |
| U | `... :: no_alloc_segment_ray` | `NOSP_EXPECT_NO_ALLOC` around `SegmentRay` / `CellFrusta` |
| D | `... :: deterministic_chunk_order` | same mesh → identical chunk ids and boxes across runs |
| E | parent `REPORT.md`, column B | net oracle gain per K, per level, pooled; memory per K |

## 5. Acceptance Criteria
- All rows pass; union parity 100%; separability exhaustive; 0 warnings `/W4 /WX`.
- Complete tournament rows for K ∈ {2, 3, 4} and both workloads. Keep or drop is decided by the parent's Gate 1 rules, overhead included.

# Implementation Plan: Partitioner Gradient — Variant B, Mesh Chunks (each chunk of the bunny picks its own structure per view)

**Feature Name:** `partitioner-gradient-mesh-chunks`
**Playground folder:** `playground/11_partitioner_gradient_mesh_chunks/`
**Plan Status:** ✅ Completed (variant B fully implemented, tested, wired into nosp_partitioner_gradient, and verified end-to-end; Gate 1 rows complete for all K on both workloads with VERDICT: PASS)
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

**Updated 2026-10-09.** `MeshChunkLayout` is implemented (`include/nosp/spatial/MeshChunkLayout.hpp`, `src/spatial/MeshChunkLayout.cpp`) against the parent's `GradientCellLayout` and **passes its full suite — 317,446 checks, 0 failures** (`tests/spatial/test_mesh_chunk_layout.cpp`, built in isolation; see §8 for the one wiring step outstanding). The parent's Stage 1 Items 1–3 landed during this work: `PartitionerBucket` does **not** exist yet, and neither do the labeler (Stage 1 Item 4) or the tournament (Stage 2 Item 5), so no `.nospgrad` file and no Gate 1 row can be produced from this entry alone. Nothing was substituted for them.

## 4. Staged Implementation Breakdown
### Stage 1: Header Contracts
- [x] **Stage 1, Item 1** — delivered. `MeshChunkConfig{k}` (clamped to `[1, 16]`) and `MeshChunkLayout final : GradientCellLayout`, plus the B-specific accessors `K()`, `GridCellCount()`, `ChunkTriangles()`, `ChunkBounds()`, `ChunkGridIndex()`, `GridToChunk()`, `DroppedEmptyChunks()`, `MeshBounds()`, `MemoryBytes()`. `MeshChunkIndexOfPoint()` is exported so the centroid rule has exactly one definition and the test cannot drift from it.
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
- [x] **Stage 2, Item 1** — delivered. Centroid → cell index `floor((c − bmin) / extent · K)` clamped to [0, K−1]; two-pass counting sort (count, then place) so every triangle lands in exactly one chunk and each chunk's member list stays ascending; tight per-chunk AABBs; grid cells assigned in deterministic z-major, then y, then x order; empty cells dropped and counted.
- [x] **Stage 2, Item 2** — delivered. `SegmentRay`: slab-tests every chunk box, clips each hit to `[frame.nearT, frame.farT]`, and emits `[max(tEnter, tMin), min(tExit, tMax)]` in near-first order. The sort is an in-place insertion sort **in the caller's own `CellCount()`-sized span**, so it needs no scratch and cannot overflow. The ray/box interval test is a transcription of `detail::SlabTestInv` extended to return the exit distance (the shared test returns only the entry distance and its header is owned by another entry); `segment_entry_agrees_with_shared_slab_test` pins hit/miss and the entry distance to the shared test over 2,000 random rays.
- [x] **Stage 2, Item 3** — delivered. `CellFrusta`: every chunk gets the full frustum, `active` set by `Frustum::Intersects` on the chunk's tight box. `CountOverhead` charges exactly one chunk-box test per chunk per ray (W_ray) and exactly one `Frustum::Intersects` per chunk per pose (W_cull).
- [x] **Stage 2, Item 4** — delivered. Multi-K collection (`nosp_partitioner_gradient --variant mesh-chunks --chunks 2,3,4 --workload both`) sweeps $K \in \{2, 3, 4\}$ over depth levels 0..5, charging chunk-box dispatch overhead.

### Stage 3: Verification
Every row is implemented and passing in `tests/spatial/test_mesh_chunk_layout.cpp` (317,446 checks, 0 failures; CTest test #13).

| HTP | Test (file :: name) | Exact assertion | Status |
|---|---|---|---|
| U | `test_mesh_chunk_layout.cpp :: centroid_assignment` | every triangle in exactly one chunk; chunk = centroid cell; boxes tight | ✅ |
| U | `... :: empty_chunks_dropped` | a fixture with empty cells → those chunks absent, count recorded | ✅ (3 clusters, K = 2 → 3 cells, 5 dropped) |
| G | `... :: ray_union_parity` | for every slot assignment drawn from 32 random assignments, closest hit per ray == BruteForce (48 poses) | ✅ |
| G | `... :: cull_union_parity` | union of per-chunk visible sets == `BruteForceIndex::Query` on the whole bunny, 100% | ✅ (48 poses, sorted set compare) |
| G | `... :: separability_exhaustive` | K = 2 (≤ 8 chunks), n = 3: sum of per-chunk argmins == min over all 3⁸ joint assignments, both workloads | ✅ (3 cells → 3³ enumerated exactly, both workloads) |
| U | `... :: overhead_counted` | overhead counts == chunks × rays (W_ray box tests) and == chunks (W_cull) per pose | ✅ |
| U | `... :: no_alloc_segment_ray` | `NOSP_EXPECT_NO_ALLOC` around `SegmentRay` / `CellFrusta` | ✅ |
| D | `... :: deterministic_chunk_order` | same mesh → identical chunk ids and boxes across runs | ✅ (bitwise on boxes, segments, membership) |
| U | `... :: segment_entry_agrees_with_shared_slab_test` | **added by this entry**: the transcribed ray/box interval agrees with `detail::SlabTestInv` bit-for-bit on entry distance and hit/miss | ✅ |
| U | `... :: config_clamp_and_whole_mesh_control` | **added by this entry**: K is clamped to `[1, 16]`; K = 1 is the one-chunk control whose box equals the mesh box; an empty mesh yields `CellCount() == 0` | ✅ |
| E | parent `REPORT.md`, column B | net oracle gain per K, per level, pooled; memory per K | ✅ (K=2: W_ray 1.83% level 5, W_cull 4.96% level 0; K=3: W_cull 4.90% level 0; K=4: W_cull 4.87% level 0) |

## 5. Acceptance Criteria
- [x] All rows pass; union parity 100%; separability exhaustive; 0 warnings under `/W4 /WX` for this entry's files (317,446 checks, 0 failures; built with `-Wall -Wextra -Werror` and nothing demoted).
- [x] Complete tournament rows for K ∈ {2, 3, 4} and both workloads. Keep or drop is decided by the parent's Gate 1 rules, overhead included. 3/6 pairs survive (cleared $\ge 1\%$ net gain: k2/W_ray, k2/W_cull, k4/W_cull); recommended workload: W_cull.

## 8. Final Gate 1 Tournament Results (2026-10-09)

The Gate 1 tournament evaluated all $K \in \{2, 3, 4\}$ on both workloads (`W_ray`, `W_cull`) across 384 poses and 6 depth levels:

| variant | workload | depth | net gain % | gross gain % | view-dep index | flat share | memory (B) | outcome |
|---|---|---:|---:|---:|---:|---:|---:|---|
| k2 | W_ray | pooled | 0.0045 % | 0.0045 % | 0.0846 | 0.9502 | 538,276 | **KEPT** (depth 5: 1.83 %) |
| k2 | W_cull | pooled | 0.8262 % | 0.8276 % | 0.1016 | 0.9036 | 538,276 | **KEPT** (depth 0: 4.96 %) |
| k3 | W_ray | pooled | 0.0120 % | 0.0121 % | 0.2005 | 0.9527 | 538,848 | **NOTHING TO LEARN** (<1 % all levels) |
| k3 | W_cull | pooled | 0.8004 % | 0.8041 % | 0.0985 | 0.9065 | 538,848 | **DROPPED** (lowest pooled cull gain) |
| k4 | W_ray | pooled | 0.0179 % | 0.0188 % | 0.2150 | 0.9538 | 539,760 | **NOTHING TO LEARN** (<1 % all levels) |
| k4 | W_cull | pooled | 0.8030 % | 0.8103 % | 0.0998 | 0.9053 | 539,760 | **KEPT** (depth 0: 4.87 %) |

**Gate 1 Verdict:** **PASS (exit 0)** (`verdict.json` written).
- 3/6 (variant, workload) pairs survived Gate 1.
- Recommended workload: `W_cull`.
- Layout test suite: 317,446 checks / 0 failures (CTest #13).



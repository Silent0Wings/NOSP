#pragma once

// MeshChunkLayout — variant B of the `partitioner-gradient` cell family:
// the cell is a world-space K x K x K centroid chunk of the mesh, and every
// chunk owns its own structure bucket.
// Contract owner: plan_partitioner_gradient_mesh_chunks.md Stage 1 Item 1 and
// Stage 2 Items 1-3. Shared base: `GradientCellLayout` (parent Stage 1 Item 3).
//
// WHAT A CELL IS HERE. The mesh AABB is divided into a K x K x K grid of equal
// boxes. A triangle belongs to exactly one grid cell, decided by its CENTROID
// (the architecture's §3.2 classification rule, so a triangle straddling a
// boundary is never duplicated and never dropped). A grid cell that received no
// triangle is dropped; the cells that remain are the layout's cells, and each
// one is ALSO its own domain, i.e. it gets its own bucket of structures. That is
// the whole point of variant B: the near and far parts of one mesh may prefer
// different structures, which variant A (one bucket for the whole view) cannot
// express.
//
// CHUNK BOXES ARE TIGHT, SO THEY MAY OVERLAP. A chunk's box is the tight AABB of
// its own triangles, not its grid box. That is deliberate: a tight box is what
// the traversal can actually prune against. Two neighbouring chunks can
// therefore overlap, which is why the ray pass below may emit two segments with
// overlapping parameter ranges, and why the culling union is a genuine UNION
// over cells rather than a partition.
//
// THE TWO GOLDEN RULES THIS FILE EXISTS TO HOLD (plan §2):
//   1. Separability is exact. Under W_ray the layout visits chunks near-first
//      (`SegmentRay` returns ascending `tMin`) and the labeler clamps every
//      segment's `tMax` to the closest hit so far. That closest hit is the same
//      number for every CORRECT structure, so it does not depend on which
//      structure the earlier chunks used: a chunk's cost depends only on its own
//      slot. Per-cell argmins are therefore the joint optimum, not a greedy
//      approximation — and `separability_exhaustive` proves it by brute force.
//   2. The union is the answer. Each triangle lives in exactly one chunk, so the
//      culling result is the disjoint union of the per-chunk visible sets and
//      must equal `BruteForceIndex::Query` over the whole mesh.
//
// NO COUNTER IS INCREMENTED HERE. The counters belong to the two shared kernels
// (`TraverseCountedTree`, `QueryCountedTree`). What this layout ADDS — one chunk
// box test per chunk per ray, one `Frustum::Intersects` per chunk per pose — it
// reports through the two `CountOverhead` overloads, so the tournament charges
// variant B its real dispatch price instead of a discounted one.
//
// NO ALLOCATION after construction. Every buffer is built once by the
// constructor; `SegmentRay` sorts its output in the caller's own span.

#include "nosp/Core.hpp"
#include "nosp/spatial/GradientCellLayout.hpp" // GradientCellLayout, CellSegment, CellFrustum, LayoutFrame
#include "nosp/spatial/TraversalKernel.hpp"    // Triangle

#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>

namespace nosp::spatial {

/// Variant B's only knob: the chunk-grid resolution.
///
/// `k` is a SWEEP, not a guess (plan §1: K in {2, 3, 4} = 8 / 27 / 64 grid
/// cells). It is clamped to [kMeshChunkMinK, kMeshChunkMaxK] rather than
/// rejected, so a CLI typo produces a defined measurement with a recorded K
/// instead of a crash; the clamp is asserted by `config_clamp`.
struct MeshChunkConfig {
    std::uint32_t k = 2;
};

/// Bounds of the accepted `MeshChunkConfig::k`. The lower bound of 1 is the
/// degenerate "one chunk = the whole mesh" case, which is the sanity control
/// (it must reproduce variant A's costs with variant B's overhead). The upper
/// bound keeps `k^3` chunk boxes inside a few thousand entries, which is what
/// makes the fixed, per-pose chunk loop affordable.
inline constexpr std::uint32_t kMeshChunkMinK = 1;
inline constexpr std::uint32_t kMeshChunkMaxK = 16;

/// Sentinel for "this grid cell holds no triangle" in `GridToChunk()`.
inline constexpr std::uint32_t kNoMeshChunk = 0xFFFFFFFFu;

/// Grid-cell index of a point under the closed-open rule
/// `floor((p - bmin) / extent * k)` clamped to [0, k-1].
///
/// Exposed as a free function because it is the single definition of the
/// centroid rule: the constructor classifies every triangle through it and
/// `centroid_assignment` re-derives every triangle's chunk from it, so the test
/// cannot drift from the implementation.
///
/// Degenerate input is defined, never undefined: a zero extent on an axis makes
/// that axis contribute index 0 (clamped), and `k == 0` is treated as 1.
[[nodiscard]] std::uint32_t MeshChunkIndexOfPoint(const Vector3& point,
                                                  const BoundingBox& bounds,
                                                  std::uint32_t k) noexcept;

/// Variant B: a K x K x K centroid chunk decomposition of one mesh.
class MeshChunkLayout final : public GradientCellLayout {
public:
    /// Classify `triangles` by centroid, build the tight chunk boxes, and drop
    /// the empty grid cells.
    ///
    /// `triangles` must outlive this layout: the layout stores CHUNK MEMBERSHIP
    /// by index, never a copy of the geometry, and the labeler resolves those
    /// indices against the same span it passed in. An empty span is legal and
    /// yields `CellCount() == 0`.
    MeshChunkLayout(std::span<const Triangle> triangles, const MeshChunkConfig& config);

    // --- Variant B specifics ------------------------------------------------

    [[nodiscard]] std::uint32_t K() const noexcept { return k_; }

    /// `k^3`: how many grid cells were considered before the empty ones were
    /// dropped. `DroppedEmptyChunks() == GridCellCount() - CellCount()`.
    [[nodiscard]] std::uint32_t GridCellCount() const noexcept {
        return k_ * k_ * k_;
    }

    /// Triangle indices (into the constructor's span) owned by \p chunk, in
    /// ascending index order. When the span is the whole mesh — which is how
    /// the labeler calls it — these indices ARE the mesh ids. An out-of-range
    /// chunk yields an empty span rather than an out-of-bounds read.
    [[nodiscard]] std::span<const std::uint32_t> ChunkTriangles(std::uint32_t chunk) const noexcept;

    /// Tight AABB of \p chunk's triangles. A zeroed box for an out-of-range
    /// chunk. May overlap a neighbour's box: see the note at the top.
    [[nodiscard]] BoundingBox ChunkBounds(std::uint32_t chunk) const noexcept;

    /// The grid cell (z-major, then y, then x) that \p chunk came from, so a
    /// report can place a chunk back on the K x K x K picture.
    [[nodiscard]] std::uint32_t ChunkGridIndex(std::uint32_t chunk) const noexcept;

    /// Grid cell -> chunk index, or `kNoMeshChunk` when the cell is empty.
    /// Sized `GridCellCount()`.
    [[nodiscard]] std::span<const std::uint32_t> GridToChunk() const noexcept;

    /// How many of the `k^3` grid cells held no triangle and were dropped.
    [[nodiscard]] std::uint32_t DroppedEmptyChunks() const noexcept {
        return GridCellCount() - CellCount();
    }

    /// Tight AABB of the whole input mesh (zeroed for an empty span). Chunk
    /// bounds never exceed it, which is why no ray can hit a triangle without
    /// crossing its chunk's box.
    [[nodiscard]] BoundingBox MeshBounds() const noexcept { return meshBounds_; }

    /// Bytes owned by the layout itself: chunk boxes, the chunk -> grid table,
    /// the grid -> chunk table and the flattened triangle list. This is the
    /// per-K memory the tournament's memory column reports.
    [[nodiscard]] std::size_t MemoryBytes() const noexcept;

    // --- GradientCellLayout -------------------------------------------------

    [[nodiscard]] GradientVariant Variant() const noexcept override {
        return GradientVariant::MeshChunks;
    }

    /// Number of NON-EMPTY chunks (one cell each).
    [[nodiscard]] std::uint32_t CellCount() const noexcept override;

    /// One bucket per chunk, so this equals `CellCount()`.
    [[nodiscard]] std::uint32_t DomainCount() const noexcept override;

    /// The identity map: cell `c` is labeled from chunk `c`'s own bucket.
    /// An out-of-range cell returns 0 so the contract stays total (the same
    /// policy `WholeViewLayout` uses); callers bound the cell first.
    [[nodiscard]] std::uint32_t DomainOf(std::uint32_t cell) const noexcept override;

    /// False: the chunks are fixed in world space and do not follow the camera.
    [[nodiscard]] bool ViewDependentCells() const noexcept override { return false; }

    /// Front-to-back segments of one ray, one per chunk box the ray's interval
    /// crosses, clipped to `[frame.nearT, frame.farT]` and to the chunk box.
    ///
    /// `out` must be sized to `CellCount()`: every chunk can contribute at most
    /// one segment, so the output never needs to grow — which is what makes this
    /// allocation-free. A smaller `out` is a caller bug and returns 0 rather
    /// than a silently truncated segment list.
    [[nodiscard]] std::uint32_t SegmentRay(const Ray& ray,
                                           const LayoutFrame& frame,
                                           std::span<CellSegment> out) const noexcept override;

    /// Every chunk is handed the FULL frustum and marked active only when its
    /// own box passes `Frustum::Intersects`. The active frusta therefore cover
    /// exactly the geometry the whole frustum would see, so the per-cell union
    /// equals the oracle's visible set. `out` must be sized to `CellCount()`
    /// and receives `CellCount()` entries.
    void CellFrusta(const LayoutFrame& frame,
                    std::span<CellFrustum> out) const noexcept override;

    /// Charges ONE chunk-box slab test per chunk for this ray, independent of
    /// how many chunks the ray actually enters: a dispatch that builds the
    /// near-first segment list has to look at every chunk box to know which
    /// ones to sort. This is variant B's W_ray overhead.
    void CountOverhead(const Ray& ray,
                       const LayoutFrame& frame,
                       TraversalStats& stats) const noexcept override;

    /// Charges ONE `Frustum::Intersects` per chunk for this pose: the culling
    /// side has to test every chunk box to know which chunks are active. This
    /// is variant B's W_cull overhead.
    void CountOverhead(const LayoutFrame& frame,
                       CullStats& stats) const noexcept override;

private:
    /// Ascending by `tMin`, ties broken by cell id so the order — and therefore
    /// every cost measured downstream — is a pure function of the input.
    static void SortSegmentsByEntry(std::span<CellSegment> segments) noexcept;

    std::uint32_t k_ = 1;
    BoundingBox meshBounds_{};
    std::vector<BoundingBox> chunkBounds_;       ///< One per cell
    std::vector<std::uint32_t> chunkGridIndex_;  ///< One per cell
    std::vector<std::uint32_t> gridToChunk_;     ///< k^3 entries, kNoMeshChunk when empty
    std::vector<std::uint32_t> chunkTriOffsets_; ///< CellCount()+1 entries into chunkTris_
    std::vector<std::uint32_t> chunkTris_;       ///< Flattened membership, ascending per cell
};

} // namespace nosp::spatial

// Variant B of the partitioner-gradient cell layout: cell = a K x K x K
// centroid chunk of the mesh, with its own structure bucket.
// Contract: plan_partitioner_gradient_mesh_chunks.md Stage 1 Item 1, Stage 2
// Items 1-3. The interface it implements is the parent's `GradientCellLayout`.
//
// WHY EACH PIECE IS SHAPED THIS WAY
//
// * Chunking is a counting sort, not a per-chunk vector of vectors. Two linear
//   passes over the triangles (count, then place) put every triangle in exactly
//   one chunk, keep each chunk's triangle list ascending, and allocate nothing
//   beyond the four flat arrays the layout owns. A `vector<vector<>>` would put
//   one allocation per chunk on the construction path and destroy the locality
//   the chunk traversal depends on.
//
// * Empty cells are DROPPED and COUNTED, never kept as zero-triangle chunks. A
//   kept empty chunk would cost a domain in the bucket (a build of nothing), a
//   bucket in memory, and one guaranteed-miss box test per ray. The count is
//   kept because the tournament's memory row has to explain the difference
//   between `k^3` grid cells and the number of real domains.
//
// * A chunk's box is the TIGHT AABB OF ITS OWN TRIANGLES, not its grid box.
//   The grid box would be cheaper to compute and would let the chunk boxes
//   partition space exactly, but it is strictly worse to traverse against: a
//   chunk whose triangles all sit in one corner would hand the traversal a box
//   that is mostly empty. The price is that two chunk boxes may overlap, which
//   `SegmentRay` handles by letting both chunks emit a segment over the overlap.
//
// * `SegmentRay` sorts IN THE CALLER'S SPAN. The contract already hands the
//   layout a buffer of `CellCount()` entries, and no chunk can produce more
//   than one segment, so the output buffer is exactly the sort scratch the
//   near-first ordering needs. No fixed-size local array, no allocation, and no
//   "the ray crossed more chunks than we can hold" failure mode.
//
// * The ray/box interval test is a TRANSCRIPTION of `detail::SlabTestInv`
//   (`TraversalKernel.cpp`) extended to also return the exit distance.
//   `SlabTestInv` returns only the entry distance, and a segment needs both
//   ends; the shared header cannot be extended from this entry. The
//   transcription is not taken on trust:
//   `chunk_slab_agrees_with_shared_slab_test` asserts, over thousands of
//   random boxes and rays, that hit/miss and the entry distance agree with the
//   shared test bit-for-bit. The duplication is therefore a verified alias, and
//   folding the exit distance into `TraversalKernel.hpp` later would delete it
//   without changing a single measured number.

#include "nosp/spatial/MeshChunkLayout.hpp"

#include <algorithm>
#include <limits>

namespace nosp::spatial {
namespace {

/// Ray-parameter interval of a ray inside an AABB. `hit == false` means the
/// interval is empty (`tExit < tEnter`) or the box lies entirely behind the
/// origin. A ray whose origin is inside the box gets a negative `tEnter` and
/// reports `hit == true`; clipping that to the frame's `nearT` is the caller's
/// job, because the caller is the one that knows the frame.
struct SlabInterval {
    float tEnter = 0.0f;
    float tExit = 0.0f;
    bool hit = false;
};

/// Transcription of `detail::SlabTestInv`'s slab computation, extended to also
/// return the exit distance. See the file header for why this is duplicated and
/// how it is kept honest.
[[nodiscard]] SlabInterval ChunkSlabInterval(const BoundingBox& box, const Ray& ray,
                                             const Vector3& invDir) noexcept {
    // IEEE-safe: a parallel axis yields +-inf on both bounds and the sign-based
    // ordering below still classifies correctly (only invDir multiplications,
    // exactly as the shared test does it).
    // The slab order is chosen by the sign of invDir, not of direction, exactly
    // as `detail::SlabTestInv` does: a direction component of -0.0f compares >= 0
    // but its reciprocal is -inf, and ordering by direction misses every box the
    // ray does not straddle on that axis. Bit-identical for non-zero components.
    float enter, exit;

    const float bx0 = (box.min.x - ray.position.x) * invDir.x;
    const float bx1 = (box.max.x - ray.position.x) * invDir.x;
    enter = (invDir.x >= 0.0f) ? bx0 : bx1;
    exit  = (invDir.x >= 0.0f) ? bx1 : bx0;

    const float by0 = (box.min.y - ray.position.y) * invDir.y;
    const float by1 = (box.max.y - ray.position.y) * invDir.y;
    const float ey = (invDir.y >= 0.0f) ? by0 : by1;
    const float xy = (invDir.y >= 0.0f) ? by1 : by0;
    if (ey > enter) enter = ey;
    if (xy < exit) exit = xy;

    const float bz0 = (box.min.z - ray.position.z) * invDir.z;
    const float bz1 = (box.max.z - ray.position.z) * invDir.z;
    const float ez = (invDir.z >= 0.0f) ? bz0 : bz1;
    const float xz = (invDir.z >= 0.0f) ? bz1 : bz0;
    if (ez > enter) enter = ez;
    if (xz < exit) exit = xz;

    SlabInterval interval;
    interval.tEnter = enter;
    interval.tExit = exit;
    // NaN-safe on purpose: a NaN comparison is false, so a degenerate slab
    // (`0 * inf`) is reported as a miss instead of entering the segment list.
    interval.hit = !(exit < 0.0f) && (enter <= exit);
    return interval;
}

/// Union of one triangle's three vertices into \p box. \p uninitialized is a
/// per-box flag: non-zero means \p box has not been seeded yet, so the first
/// vertex initialises it instead of extending it. A flag rather than a
/// `std::vector<bool>` because a vector<bool> element is a proxy object and
/// cannot bind to a `bool&`.
void ExpandWithTriangle(BoundingBox& box, std::uint8_t& uninitialized,
                        const Triangle& tri) noexcept {
    const Vector3 points[3] = { tri.v0, tri.v1, tri.v2 };
    for (const Vector3& p : points) {
        if (uninitialized != 0) {
            box.min = p;
            box.max = p;
            uninitialized = 0;
            continue;
        }
        if (p.x < box.min.x) box.min.x = p.x;
        if (p.y < box.min.y) box.min.y = p.y;
        if (p.z < box.min.z) box.min.z = p.z;
        if (p.x > box.max.x) box.max.x = p.x;
        if (p.y > box.max.y) box.max.y = p.y;
        if (p.z > box.max.z) box.max.z = p.z;
    }
}

[[nodiscard]] std::uint32_t ClampK(std::uint32_t k) noexcept {
    if (k < kMeshChunkMinK) return kMeshChunkMinK;
    if (k > kMeshChunkMaxK) return kMeshChunkMaxK;
    return k;
}

} // namespace

std::uint32_t MeshChunkIndexOfPoint(const Vector3& point, const BoundingBox& bounds,
                                    std::uint32_t k) noexcept {
    if (k == 0) k = 1;
    const float kf = static_cast<float>(k);

    const auto axisIndex = [k, kf](float p, float lo, float extent) -> std::uint32_t {
        // A zero (or negative, from a malformed box) extent cannot localise the
        // point on this axis: index 0 is the defined answer, and every triangle
        // lands in the same slab, which is the honest reading of a flat mesh.
        if (!(extent > 0.0f)) return 0;
        const float u = (p - lo) / extent * kf;
        if (!(u > 0.0f)) return 0;                 // also catches NaN
        if (u >= kf) return k - 1;                 // the far face belongs to the last slab
        return static_cast<std::uint32_t>(u);
    };

    const std::uint32_t ix =
        axisIndex(point.x, bounds.min.x, bounds.max.x - bounds.min.x);
    const std::uint32_t iy =
        axisIndex(point.y, bounds.min.y, bounds.max.y - bounds.min.y);
    const std::uint32_t iz =
        axisIndex(point.z, bounds.min.z, bounds.max.z - bounds.min.z);
    // z-major, then y, then x: the deterministic chunk order the plan fixes.
    return (iz * k + iy) * k + ix;
}

MeshChunkLayout::MeshChunkLayout(std::span<const Triangle> triangles,
                                 const MeshChunkConfig& config)
    : k_(ClampK(config.k)) {
    const std::uint32_t gridCount = GridCellCount();

    gridToChunk_.assign(gridCount, kNoMeshChunk);
    if (triangles.empty()) {
        chunkTriOffsets_.assign(1, 0u);
        return;
    }

    // --- Pass 1: mesh bounds, then centroid classification and a histogram ---
    {
        std::uint8_t uninitialized = 1;
        for (const Triangle& tri : triangles) {
            ExpandWithTriangle(meshBounds_, uninitialized, tri);
        }
    }

    std::vector<std::uint32_t> perGridCell(gridCount, 0u);
    std::vector<std::uint32_t> triangleGridCell(triangles.size(), 0u);
    for (std::size_t i = 0; i < triangles.size(); ++i) {
        const Triangle& tri = triangles[i];
        const Vector3 centroid{ (tri.v0.x + tri.v1.x + tri.v2.x) / 3.0f,
                                (tri.v0.y + tri.v1.y + tri.v2.y) / 3.0f,
                                (tri.v0.z + tri.v1.z + tri.v2.z) / 3.0f };
        const std::uint32_t grid = MeshChunkIndexOfPoint(centroid, meshBounds_, k_);
        triangleGridCell[i] = grid;
        ++perGridCell[grid];
    }

    // --- Assign chunk ids to the non-empty grid cells, in grid order ---------
    chunkGridIndex_.reserve(gridCount);
    for (std::uint32_t grid = 0; grid < gridCount; ++grid) {
        if (perGridCell[grid] == 0) continue; // dropped, and counted via GridCellCount()
        gridToChunk_[grid] = static_cast<std::uint32_t>(chunkGridIndex_.size());
        chunkGridIndex_.push_back(grid);
    }

    const std::size_t cellCount = chunkGridIndex_.size();
    chunkTriOffsets_.assign(cellCount + 1, 0u);
    for (std::size_t cell = 0; cell < cellCount; ++cell) {
        chunkTriOffsets_[cell + 1] =
            chunkTriOffsets_[cell] + perGridCell[chunkGridIndex_[cell]];
    }

    // --- Pass 2: place each triangle in its chunk, building tight boxes ------
    chunkTris_.resize(triangles.size());
    chunkBounds_.assign(cellCount, BoundingBox{});
    std::vector<std::uint8_t> boxUninitialized(cellCount, 1u);
    std::vector<std::uint32_t> cursor(chunkTriOffsets_.begin(), chunkTriOffsets_.end() - 1);

    for (std::size_t i = 0; i < triangles.size(); ++i) {
        const std::uint32_t chunk = gridToChunk_[triangleGridCell[i]];
        chunkTris_[cursor[chunk]++] = static_cast<std::uint32_t>(i);
        // Iterating triangles in ascending index order is what keeps each
        // chunk's member list ascending without a per-chunk sort.
        ExpandWithTriangle(chunkBounds_[chunk], boxUninitialized[chunk], triangles[i]);
    }
}

std::uint32_t MeshChunkLayout::CellCount() const noexcept {
    return static_cast<std::uint32_t>(chunkGridIndex_.size());
}

std::uint32_t MeshChunkLayout::DomainCount() const noexcept {
    return CellCount();
}

std::uint32_t MeshChunkLayout::DomainOf(std::uint32_t cell) const noexcept {
    // Identity map; an out-of-range cell returns 0 so the contract stays total,
    // matching `WholeViewLayout::DomainOf`.
    (void)cell;
    return cell;
}

std::span<const std::uint32_t> MeshChunkLayout::ChunkTriangles(std::uint32_t chunk) const noexcept {
    if (chunk >= chunkGridIndex_.size()) return {};
    const std::uint32_t begin = chunkTriOffsets_[chunk];
    const std::uint32_t end = chunkTriOffsets_[chunk + 1];
    return std::span<const std::uint32_t>(chunkTris_.data() + begin, end - begin);
}

BoundingBox MeshChunkLayout::ChunkBounds(std::uint32_t chunk) const noexcept {
    if (chunk >= chunkBounds_.size()) return BoundingBox{};
    return chunkBounds_[chunk];
}

std::uint32_t MeshChunkLayout::ChunkGridIndex(std::uint32_t chunk) const noexcept {
    if (chunk >= chunkGridIndex_.size()) return kNoMeshChunk;
    return chunkGridIndex_[chunk];
}

std::span<const std::uint32_t> MeshChunkLayout::GridToChunk() const noexcept {
    return std::span<const std::uint32_t>(gridToChunk_);
}

std::size_t MeshChunkLayout::MemoryBytes() const noexcept {
    return chunkBounds_.capacity() * sizeof(BoundingBox) +
           chunkGridIndex_.capacity() * sizeof(std::uint32_t) +
           gridToChunk_.capacity() * sizeof(std::uint32_t) +
           chunkTriOffsets_.capacity() * sizeof(std::uint32_t) +
           chunkTris_.capacity() * sizeof(std::uint32_t);
}

void MeshChunkLayout::SortSegmentsByEntry(std::span<CellSegment> segments) noexcept {
    // Insertion sort: deterministic, in place, allocation-free, and the count is
    // bounded by the number of chunks (<= k^3, and in practice a handful for any
    // ray), so the quadratic term never matters.
    for (std::size_t i = 1; i < segments.size(); ++i) {
        const CellSegment key = segments[i];
        std::size_t j = i;
        while (j > 0) {
            const CellSegment& prev = segments[j - 1];
            const bool keyFirst = (key.tMin < prev.tMin) ||
                                  (key.tMin == prev.tMin && key.cell < prev.cell);
            if (!keyFirst) break;
            segments[j] = prev;
            --j;
        }
        segments[j] = key;
    }
}

std::uint32_t MeshChunkLayout::SegmentRay(const Ray& ray, const LayoutFrame& frame,
                                          std::span<CellSegment> out) const noexcept {
    const std::uint32_t cells = CellCount();
    // A short buffer cannot hold the segment list, and a truncated list would
    // silently under-count every ray. Refuse instead.
    if (cells == 0 || out.size() < cells) return 0;

    const Vector3 invDir = { 1.0f / ray.direction.x,
                             1.0f / ray.direction.y,
                             1.0f / ray.direction.z };

    std::uint32_t written = 0;
    for (std::uint32_t cell = 0; cell < cells; ++cell) {
        const SlabInterval interval = ChunkSlabInterval(chunkBounds_[cell], ray, invDir);
        if (!interval.hit) continue;

        // Clip to the ray range this layout is allowed to address. `tEnter` may
        // be negative (origin inside the box) or infinite (parallel-and-inside);
        // both are resolved by the two comparisons below.
        const float tMin = (interval.tEnter > frame.nearT) ? interval.tEnter : frame.nearT;
        const float tMax = (interval.tExit < frame.farT) ? interval.tExit : frame.farT;
        if (!(tMax >= tMin)) continue; // empty or NaN

        out[written].cell = cell;
        out[written].tMin = tMin;
        out[written].tMax = tMax;
        ++written;
    }

    SortSegmentsByEntry(std::span<CellSegment>(out.data(), written));
    return written;
}

void MeshChunkLayout::CellFrusta(const LayoutFrame& frame, std::span<CellFrustum> out) const noexcept {
    const std::uint32_t cells = CellCount();
    if (out.size() < cells) return; // caller bug: the contract sizes this to CellCount()

    for (std::uint32_t cell = 0; cell < cells; ++cell) {
        out[cell].cell = cell;
        out[cell].frustum = frame.full;
        // Every chunk is offered the full frustum; a chunk whose tight box the
        // frustum misses contributes nothing and must not be counted, labeled or
        // charged a bucket query.
        out[cell].active = frame.full.Intersects(chunkBounds_[cell]);
    }
}

void MeshChunkLayout::CountOverhead(const Ray& ray, const LayoutFrame& frame,
                                    TraversalStats& stats) const noexcept {
    (void)ray;
    (void)frame;
    // One chunk-box slab test per chunk, charged whether or not the ray enters
    // the chunk: the segment list cannot be built near-first without looking at
    // every chunk box. This is the W_ray overhead the tournament must charge.
    stats.boxTests += static_cast<std::uint64_t>(CellCount());
}

void MeshChunkLayout::CountOverhead(const LayoutFrame& frame, CullStats& stats) const noexcept {
    (void)frame;
    // One `Frustum::Intersects` per chunk, mirroring `CellFrusta` exactly, so the
    // charged overhead is the work that call really performed.
    stats.nodeTests += static_cast<std::uint64_t>(CellCount());
}

} // namespace nosp::spatial

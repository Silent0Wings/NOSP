#pragma once

// FrustumCellLayout — variant C of the partitioner-gradient cell family:
// the screen is cut into T x T tiles and the view depth into S slices.
// Contract owner: plan_partitioner_gradient_frustum_cells.md Stage 1 Item 1 and
// Stage 2 Items 1-3. Shared base: `GradientCellLayout` (parent Stage 1 Item 3).
//
// WHAT A CELL IS HERE. A cell is a (tile, slice) piece of the CURRENT view
// frustum. Tiles are equal rectangles of the projection window (the same
// rectangle the shared extractor uses for the whole frustum, cut T x T). Slices
// are slabs perpendicular to the view axis whose boundaries lie between the
// mesh bounding sphere's entry and exit depth along that axis (`frame.sliceNear`
// / `frame.sliceFar`), spaced uniformly or geometrically. Cells are view
// relative: a cell id always means "the same place on screen at the same
// relative depth", so a model needs no extra input to address them.
//
// ONE GEOMETRY FOR BOTH WORKLOADS. The ray side and the culling side cut the
// view at the SAME surfaces:
//   * a ray's tile is the tile its direction projects into (the same
//     rectangle test the tile frusta are built from), and
//   * a ray's slice boundaries are the parameters at which it crosses the
//     slice planes `dot(p - eye, forward) = t_s` — view depth, not distance
//     along the ray, so an off-axis ray changes slice exactly where the slab
//     frusta say it does.
// The first slice starts at the full frustum's near plane (ray: `frame.nearT`)
// and the last one ends at its far plane (ray: `frame.farT`). The mesh lies
// inside its bounding sphere, so nothing exists outside [sliceNear, sliceFar];
// extending the outer slices just makes the cells an exact partition of the
// full frustum (and of every ray), which is what the parity gates need.
//
// OVERHEAD CONTRACT. Every cell queries the SAME global bucket, so the price of
// the decomposition is repeated work INSIDE the shared kernels, not extra work
// outside them:
//   * W_ray: a ray that crosses into a later slice restarts traversal at the
//     root for that segment (repeat root tests);
//   * W_cull: every cell query after the first re-tests the root, and an object
//     visible in several cells is object-tested in each of them, then
//     deduplicated in the union (duplicate object tests).
// Those tests are counted by the kernels like any other test. Because
// `ChargesRepeatQueriesAsOverhead()` is true, the labeler books the
// slot-independent part of them (one root test per restart, one object test
// per duplicate visible object) in the per-cell OVERHEAD fields instead of the
// slot fields. Net cost is unchanged by that bookkeeping; the overhead fields
// then show exactly what the decomposition costs, and the tournament's gross
// row shows the gain as if it were free. The two `CountOverhead` overloads add
// nothing: this layout does no box or object test of its own.
//
// ZERO HEAP ALLOCATIONS after construction: SegmentRay and CellFrusta write
// into caller storage only.

#include "nosp/Core.hpp"
#include "nosp/spatial/CountedFrustumQuery.hpp" // CullStats
#include "nosp/spatial/GradientCellLayout.hpp"  // GradientCellLayout, CellSegment, CellFrustum, LayoutFrame
#include "nosp/spatial/SpatialIndex.hpp"        // Frustum, FrustumPlane
#include "nosp/spatial/TraversalKernel.hpp"     // TraversalStats, Ray

#include <cstdint>
#include <span>

namespace nosp::spatial {

/// Depth slice spacing scheme along the view forward axis.
enum class SliceSpacing : std::uint8_t {
    Uniform = 0,
    Log = 1
};

inline constexpr std::uint32_t kFrustumCellMinTiles = 1;
inline constexpr std::uint32_t kFrustumCellMaxTiles = 8;
inline constexpr std::uint32_t kFrustumCellMinSlices = 1;
inline constexpr std::uint32_t kFrustumCellMaxSlices = 8;

/// Log spacing starts no closer than this fraction of the scene radius, so a
/// camera inside or touching the bounding sphere (sliceNear at the near plane)
/// does not produce slices a few micrometres thick. Recorded in the manifest.
inline constexpr float kLogSliceEpsilon = 0.05f;

/// Configuration parameters for FrustumCellLayout. Out-of-range values are
/// clamped (documented and tested), never rejected.
struct FrustumCellConfig {
    std::uint32_t tiles = 2;   ///< T in {2, 4} (1 = whole-screen control)
    std::uint32_t slices = 2;  ///< S in {2, 3, 4} (1 = whole-depth control)
    SliceSpacing spacing = SliceSpacing::Uniform;
};

class FrustumCellLayout final : public GradientCellLayout {
public:
    explicit FrustumCellLayout(const FrustumCellConfig& config = {});

    [[nodiscard]] const FrustumCellConfig& Config() const noexcept { return config_; }

    /// Bijection (tileX, tileY, slice) -> [0, T*T*S). Tile-major, slice fastest.
    /// tileX counts left to right, tileY TOP to bottom (screen convention).
    /// Out-of-range arguments are clamped to the last tile/slice.
    [[nodiscard]] std::uint32_t CellOf(std::uint32_t tileX,
                                       std::uint32_t tileY,
                                       std::uint32_t slice) const noexcept;

    /// Inverses of CellOf.
    [[nodiscard]] std::uint32_t TileXOf(std::uint32_t cell) const noexcept;
    [[nodiscard]] std::uint32_t TileYOf(std::uint32_t cell) const noexcept;
    [[nodiscard]] std::uint32_t SliceOf(std::uint32_t cell) const noexcept;

    /// Nominal view-depth boundary t_s for s in [0, S]:
    ///   t_0 = frame.sliceNear, t_S = frame.sliceFar;
    ///   uniform: t_s = sliceNear + s (sliceFar - sliceNear) / S;
    ///   log:     t_s = b (sliceFar / b)^(s / S), b = max(sliceNear, kLogSliceEpsilon * sceneRadius)
    ///            (falls back to uniform when b >= sliceFar).
    /// Monotone non-decreasing in s. A degenerate range (sliceFar <= sliceNear)
    /// makes every interior boundary equal sliceNear.
    [[nodiscard]] float SliceBoundary(const LayoutFrame& frame, std::uint32_t s) const noexcept;

    /// The tile a ray from the camera falls into, by projecting its direction
    /// onto the projection window (the rectangle the tile frusta are cut from).
    /// A ray that does not point forward is assigned tile (0, 0).
    void TileOfRay(const Ray& ray, const LayoutFrame& frame,
                   std::uint32_t& tileX, std::uint32_t& tileY) const noexcept;

    // GradientCellLayout overrides:
    [[nodiscard]] GradientVariant Variant() const noexcept override {
        return GradientVariant::FrustumCells;
    }

    [[nodiscard]] std::uint32_t CellCount() const noexcept override {
        return config_.tiles * config_.tiles * config_.slices;
    }

    [[nodiscard]] std::uint32_t DomainCount() const noexcept override { return 1; }

    [[nodiscard]] std::uint32_t DomainOf(std::uint32_t cell) const noexcept override {
        (void)cell;
        return 0; // One global bucket over the whole mesh (variant C)
    }

    [[nodiscard]] bool ViewDependentCells() const noexcept override { return true; }

    /// True: cells share one bucket, so restarts and duplicates are booked as
    /// overhead by the labeler (see the overhead contract above).
    [[nodiscard]] bool ChargesRepeatQueriesAsOverhead() const noexcept override { return true; }

    /// Emits up to S front-to-back segments for the ray's tile, one per slice,
    /// that partition `[frame.nearT, frame.farT]` exactly (empty slices are
    /// skipped). `out` must hold at least S entries, otherwise 0 is returned.
    [[nodiscard]] std::uint32_t SegmentRay(const Ray& ray,
                                           const LayoutFrame& frame,
                                           std::span<CellSegment> out) const noexcept override;

    /// Builds the T*T*S sub-frusta, written at index `cell`. Side planes use
    /// the shared extractor's construction on the tile's sub-rectangle; slab
    /// planes are perpendicular to the view axis at t_s. The outermost planes
    /// are copied from `frame.full`, so T = S = 1 reproduces it exactly and the
    /// cells partition it. A zero-thickness interior slab is marked inactive;
    /// a degenerate camera marks every cell inactive.
    void CellFrusta(const LayoutFrame& frame,
                    std::span<CellFrustum> out) const noexcept override;

    /// No-ops: this layout performs no test of its own (see the contract).
    void CountOverhead(const Ray& ray,
                       const LayoutFrame& frame,
                       TraversalStats& stats) const noexcept override;
    void CountOverhead(const LayoutFrame& frame,
                       CullStats& stats) const noexcept override;

private:
    FrustumCellConfig config_;
};

} // namespace nosp::spatial

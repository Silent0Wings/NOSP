#pragma once

#include "nosp/Core.hpp"
#include "nosp/spatial/TraversalKernel.hpp" // Triangle (deferred to core-geometry-math)

#include <cstdint>
#include <span>

namespace nosp::spatial {

/// Why a candidate split was rejected (degenerate-split-guard).
enum class SplitReject : std::uint8_t {
    None = 0,
    EmptyParent,     ///< No triangles at all
    LeftEmpty,       ///< h >= 0 side has zero triangles
    RightEmpty,      ///< h < 0 side has zero triangles
    LeftTooSmall,    ///< h >= 0 side below minTriangleRatio
    RightTooSmall,   ///< h < 0 side below minTriangleRatio
};

/// Splitting plane n.x - d = 0 (arch section 3.2).
/// Axis-aligned planes use n in {(1,0,0),(0,1,0),(0,0,1)}; the oriented
/// overload accepts any unit normal (children stay axis-aligned SAH later).
struct SplitPlane {
    Vector3 normal{ 1.0f, 0.0f, 0.0f };
    float d = 0.0f;

    /// Axis-aligned plane at normalized offset t in [0, 1]:
    /// d = b_min,axis + t * (b_max,axis - b_min,axis).
    [[nodiscard]] static SplitPlane AxisAligned(int axis, const BoundingBox& box, float t);

    /// Oriented overload: n.x - d form with an arbitrary unit normal.
    ///
    /// AUTHORITATIVE SIGN CONVENTION:
    /// For view-aligned splits, n = -viewForward.
    /// Signed distance h(x) = n·x - d = d_split - z(x), where:
    ///   z(x) = viewForward · (x - cameraPos) is the world depth.
    ///   h >= 0 is the NEAR (camera-facing) side.
    ///   h < 0  is the FAR side.
    ///
    /// This convention ensures "left" (h >= 0) is always NEAR and "right" (h < 0)
    /// is always FAR in SplitStats and MeshSplitter routines.
    [[nodiscard]] static SplitPlane Oriented(const Vector3& n, float d);

    /// Signed distance h = n.x - d (>= 0 -> child 1, < 0 -> child 2).
    [[nodiscard]] float SignedDistance(const Vector3& x) const;
};

/// Result of classifying + bounding one candidate split.
/// No allocation anywhere in the split pipeline: callers own the index buffer.
struct SplitStats {
    BoundingBox leftBox{};   ///< Tight box of h >= 0 side (zeroed if empty)
    BoundingBox rightBox{};  ///< Tight box of h < 0 side (zeroed if empty)
    float leftArea = 0.0f;   ///< Child surface areas (for SAH scoring)
    float rightArea = 0.0f;
    float overlapVolume = 0.0f; ///< Intersection volume of the two child boxes
    std::uint32_t leftCount = 0;
    std::uint32_t rightCount = 0;
};

class MeshSplitter {
public:
    /// Default minimum child fraction (5%, per tracker degenerate-split-guard).
    static constexpr float kDefaultMinTriangleRatio = 0.05f;

    // --- Stage 1: classification -----------------------------------------

    /// In-place index permutation (a la std::partition, no allocation):
    /// on return \p indices is [left | right], where left = h >= 0 triangles
    /// and right = h < 0 triangles. Order WITHIN each side follows
    /// std::partition: deterministic for identical inputs, but NOT stable
    /// (stable_partition may allocate; determinism > order preservation here).
    /// \p leftCount receives the left partition size.
    /// NaN distances classify right (NaN >= 0 is false).
    static void ClassifyTriangles(const SplitPlane& plane,
                                  std::span<const Triangle> tris,
                                  std::span<std::uint32_t> indices,
                                  std::uint32_t& leftCount);

    // --- Stage 2: child bounds -------------------------------------------

    /// Tight child AABBs from the classified vertex sets, child surface
    /// areas, and box overlap volume. Empty side -> zeroed box, zero area.
    static SplitStats ComputeStats(std::span<const Triangle> tris,
                                   std::span<const std::uint32_t> indices,
                                   std::uint32_t leftCount);

    /// Degenerate-split-guard: rejects splits leaving either child below
    /// \p minRatio of the total. Returns SplitReject::None when acceptable.
    [[nodiscard]] static SplitReject ValidateSplit(std::uint32_t leftCount,
                                                   std::uint32_t rightCount,
                                                   float minRatio = kDefaultMinTriangleRatio);

    // --- Stage 2 (stretch): exact polygon clipping ------------------------

    /// Sutherland-Hodgman clipping of one triangle against the plane.
    /// Writes up to 3 output triangles (a quad side fan-triangulates) and
    /// returns how many were written:
    ///   1 -> triangle untouched (all one side; \p out[0] == input)
    ///   2 or 3 -> straddler split into pieces on the correct sides
    ///   0 -> triangle entirely on the h < 0 side is NOT dropped; see .cpp
    ///        (it is returned as 1 piece). 0 is reserved for degenerate input.
    /// Area is conserved: sum(piece areas) == input area (within epsilon).
    static int ClipTriangle(const Triangle& tri, const SplitPlane& plane, Triangle out[3]);

    // --- Convenience ------------------------------------------------------

    /// Surface area of an AABB (0 for a degenerate/empty box).
    [[nodiscard]] static float SurfaceArea(const BoundingBox& box);

    /// Intersection volume of two AABBs (0 when disjoint).
    [[nodiscard]] static float OverlapVolume(const BoundingBox& a, const BoundingBox& b);
};

} // namespace nosp::spatial

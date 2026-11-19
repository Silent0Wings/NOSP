#pragma once

// NearFarSplitScore — per-unit visibility statistics and the render-near-only
// scores S / P / J for a near/far partition of a mesh.
// Contract owner: plan_occlusion_aware_near_far_split.md Stage 1 Item 2 and §4
// (definitions), reused unchanged by plan_svm_curved_occlusion_split.md §4.1.
//
// DEFINITIONS (exact, per view):
//   pixels(t)   pixels whose front-most triangle is t (from ONE full ID buffer)
//   covered     sum of pixels(t) over all t
//   T_F         frustum survivors (triangle AABB intersects the shared frustum)
//   T_FF        front-facing survivors: T_F with n_t . (eye - c_t) > 0
//               (n_t from the winding-repaired triangle)
//   S (= S_ff)  |T_FF ∩ far| / |T_FF|
//   S_all       |T_F ∩ far| / |T_F|
//   P           sum of pixels(t) over far / covered (exactly the pixels that
//               change when only the near part is drawn with a z-test)
//   J           [area(visible ∩ near) + area(occluded ∩ far)] / area(T_F),
//               visible = T_F with pixels > 0, occluded = T_F with pixels == 0
//   R_balance   (area(near)/area(all) - 0.5)^2 over all triangles
//   R_cut       area of triangles the plane intersects / area(all) (plane only)
// Deviation from the parent plan: `visObjectivePx` is dropped. With pixel
// weights it reduces to 1 - P, so it carries no extra information.
//
// A partition is given either as a plane (centroid h >= 0 -> near, arch §3.2)
// or as an explicit near mask, so curved surfaces and cluster units score
// through the same code. Zero allocation everywhere.

#include "nosp/Core.hpp"
#include "nosp/spatial/MeshSplitter.hpp"       // SplitPlane
#include "nosp/spatial/SpatialIndex.hpp"       // Frustum
#include "nosp/spatial/TraversalKernel.hpp"    // Triangle
#include "nosp/spatial/VisibilityIdBuffer.hpp" // IdBufferView

#include <cstdint>
#include <span>

namespace nosp::spatial {

/// Per-unit (triangle or cluster) statistics of one view.
struct TriangleViewStats {
    float centroidDepth = 0.0f;    ///< view-space depth of the centroid (along forward)
    float area = 0.0f;             ///< world-space area
    std::uint32_t pixels = 0;      ///< ID-buffer pixels owned
    bool frustumSurvivor = false;  ///< in T_F
    bool frontFacing = false;      ///< in T_FF (implies frustumSurvivor)
};

struct NearFarScore {
    float skipped = 0.0f;          ///< S = S_ff
    float skippedAll = 0.0f;       ///< S_all
    float pixelLoss = 0.0f;        ///< P
    float visObjective = 0.0f;     ///< J
    float balancePenalty = 0.0f;   ///< R_balance
    float cutAreaFraction = 0.0f;  ///< R_cut (0 for mask partitions)
    std::uint32_t nearCount = 0;
    std::uint32_t farCount = 0;
    std::uint64_t coveredPixels = 0;
    std::uint64_t lostPixels = 0;
    bool degenerate = false;       ///< no covered pixel or empty T_FF
};

class NearFarSplitScore {
public:
    /// One pass over the ID buffer plus one pass over the triangles. `tris`
    /// must be the winding-repaired set the buffer was rendered from; `out`
    /// must be tris.size() long. Zero allocation.
    static void Gather(std::span<const Triangle> tris, const IdBufferView& buffer,
                       const Frustum& frustum, const ViewFrame& frame,
                       std::span<TriangleViewStats> out) noexcept;

    /// Score an explicit partition: near[u] != 0 -> unit u is drawn. Stats and
    /// mask have the same length (triangles or clusters).
    [[nodiscard]] static NearFarScore EvaluateMask(std::span<const TriangleViewStats> stats,
                                                   std::span<const std::uint8_t> near) noexcept;

    /// Score a key threshold: unit u is near iff key[u] >= tau.
    [[nodiscard]] static NearFarScore EvaluateKey(std::span<const TriangleViewStats> stats,
                                                  std::span<const float> key,
                                                  float tau) noexcept;

    /// Score a plane by centroid classification (h >= 0 -> near), including R_cut.
    [[nodiscard]] static NearFarScore EvaluatePlane(std::span<const Triangle> tris,
                                                    std::span<const TriangleViewStats> stats,
                                                    const SplitPlane& plane) noexcept;
};

} // namespace nosp::spatial

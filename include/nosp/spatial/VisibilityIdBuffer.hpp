#pragma once

// VisibilityIdBuffer — headless z-buffered triangle-ID rasterizer.
// Contract owner: plan_occlusion_aware_near_far_split.md Stage 1 Item 1 (idea 19
// Phase I), built under plan_svm_curved_occlusion_split.md U0 (that plan §7
// "Dependency risk").
//
// WHAT IT PRODUCES. For every pixel centre of an R x R image, the index of the
// nearest triangle covering it (kNoTriangle when none) and that triangle's
// view-space depth (distance along the camera forward axis). No back-face
// culling: the z-test alone picks the front-most surface, so a mesh with an
// untrusted winding still renders correctly.
//
// RASTER RULES (exact, so a brute-force ray cast can be compared pixel by pixel):
//   * Pixel (px, py) samples NDC ((px + 0.5) / R * 2 - 1, 1 - (py + 0.5) / R * 2)
//     with +x = ViewFrame::right and +y = ViewFrame::up.
//   * Triangles are clipped to the near AND far planes in view space before
//     projection (a fixed 8-vertex scratch, at most 3 output triangles).
//   * Edge functions in double, top-left fill rule (a pixel centre exactly on a
//     shared edge belongs to exactly one of the two triangles).
//   * Depth is perspective-correct: 1/z is interpolated linearly in screen space.
//   * Ties at equal depth go to the smaller triangle index.
//
// NO ALLOCATION: `ids` and `depth` are caller-owned and every scratch is on the
// stack. The frame comes from ViewpointMetricProfiler::RecoverViewFrame.

#include "nosp/Core.hpp"
#include "nosp/spatial/SpatialIndex.hpp"            // Frustum
#include "nosp/spatial/TraversalKernel.hpp"         // Triangle
#include "nosp/spatial/ViewpointMetricProfiler.hpp" // ViewFrame

#include <cstddef>
#include <cstdint>
#include <span>

namespace nosp::spatial {

/// Empty pixel marker in IdBufferView::ids.
inline constexpr std::uint32_t kNoTriangle = 0xFFFFFFFFu;

struct IdBufferConfig {
    std::uint32_t resolution = 512; ///< R; the image is R x R (square aspect)
};

/// Caller-owned output of one render: R*R ids and R*R depths, row-major,
/// row 0 at the top of the image.
struct IdBufferView {
    std::span<std::uint32_t> ids;
    std::span<float> depth;
    std::uint32_t resolution = 0;
};

class VisibilityIdBuffer {
public:
    /// R*R for the config (the size both spans must have at least).
    [[nodiscard]] static std::size_t RequiredPixels(const IdBufferConfig& cfg) noexcept;

    /// Render every triangle. Returns false (buffers cleared to kNoTriangle /
    /// +inf) for an invalid frame or short spans. Zero allocation.
    [[nodiscard]] static bool Render(std::span<const Triangle> tris, const ViewFrame& frame,
                                     const IdBufferConfig& cfg, IdBufferView out) noexcept;

    /// Same, rendering only triangles with include[t] != 0 (render-M+-only
    /// check). `include` must be tris.size() long. Ids stay ORIGINAL indices.
    [[nodiscard]] static bool Render(std::span<const Triangle> tris,
                                     std::span<const std::uint8_t> include,
                                     const ViewFrame& frame, const IdBufferConfig& cfg,
                                     IdBufferView out) noexcept;

    /// Frustum overload: recovers the frame with RecoverViewFrame first.
    [[nodiscard]] static bool Render(std::span<const Triangle> tris, const Frustum& frustum,
                                     const IdBufferConfig& cfg, IdBufferView out) noexcept;

    /// Square-image frame: RecoverViewFrame can report tanHalfH != tanHalfV for
    /// a non-square frustum; the raster always uses the frame's own tangents.
    /// Helper that builds a ViewFrame directly from eye/target/up/fovy (deg)
    /// with aspect 1, for callers that hold a camera rather than a frustum.
    [[nodiscard]] static ViewFrame MakeFrame(Vector3 eye, Vector3 target, Vector3 up,
                                             float fovyDeg, float nearDist,
                                             float farDist) noexcept;
};

} // namespace nosp::spatial

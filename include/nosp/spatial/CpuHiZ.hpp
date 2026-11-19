#pragma once

// CpuHiZ — headless CPU reference Hi-Z (hierarchical max-depth) pyramid for the
// lossless two-pass occlusion culling of `svm-curved-occlusion-split` idea U3.
// Contract owner: plan_svm_curved_occlusion_split.md Stage 1 Item 7, Stage 3 Item 11.
//
// WHAT IT ANSWERS. After pass 1 has drawn the occluders, `MayBeVisible(box)`
// says whether any part of the box could still win a pixel. It returns false
// ONLY when that is impossible:
//   - every pixel centre the box can cover already holds a pass-1 surface that
//     is strictly nearer than the nearest point of the box, or
//   - the box covers no pixel centre at all (pixel-centre sampling, the same
//     rule the ID buffer uses), or lies entirely outside the screen.
// Any doubt (a corner at or behind the eye plane, NaN input, no pyramid) answers
// true. A false negative would be a lost pixel; a false positive only costs a
// draw. The property test in tests/spatial/test_cpu_hiz.cpp checks the first
// never happens against the exact ID buffer.
//
// DEPTH CONVENTION. Depth is the view-space distance along `ViewFrame::forward`
// (the ID buffer's convention, idea 19 Stage 1 Item 1). Pixel (px, py) samples
// its centre: sx = 2 (px + 0.5) / R - 1 along `right`, and sy along `up` with
// row 0 at the top (`rowZeroIsTop`, default) or the bottom. Uncovered pixels may
// hold +inf or any value at or beyond the far plane; NaN is treated as +inf.
//
// NO ALLOCATION. The pyramid lives in a caller-owned span sized by
// `RequiredFloats`. `Build` and both queries never allocate; the object only
// keeps a non-owning view, so the span must outlive the queries.

#include "nosp/Core.hpp"
#include "nosp/spatial/ViewpointMetricProfiler.hpp" // ViewFrame

#include <array>
#include <cstddef>
#include <cstdint>
#include <span>

namespace nosp::spatial {

/// Pixel-grid convention of the depth buffer handed to `CpuHiZ::Build`.
struct HiZGrid {
    std::uint32_t resolution = 0; ///< Square R x R buffer
    bool rowZeroIsTop = true;     ///< Row 0 = +up edge of the screen
};

/// Per-query diagnostics (optional): what the conservative test looked at.
struct HiZProbe {
    std::uint32_t level = 0;      ///< Pyramid level the texels came from
    std::uint32_t texelsRead = 0; ///< Texels compared against the box depth
    float boxNearDepth = 0.0f;    ///< Nearest view depth of the box
    float occluderDepth = 0.0f;   ///< Max pass-1 depth over the footprint
};

class CpuHiZ {
public:
    /// Hard cap on pyramid levels (R up to 2^15).
    static constexpr std::uint32_t kMaxLevels = 16;

    /// Relative slack on the depth comparison: a box is rejected only when its
    /// nearest depth exceeds the occluder depth by more than this fraction, so
    /// float rounding in the rasterizer's interpolated depth cannot turn a tie
    /// into a lost pixel.
    static constexpr float kRelativeDepthSlack = 1e-5f;

    /// Number of levels for an R x R base (level k has ceil(R / 2^k) texels per side).
    [[nodiscard]] static std::uint32_t LevelCount(std::uint32_t resolution) noexcept;

    /// Total floats for all levels of an R x R pyramid.
    [[nodiscard]] static std::size_t RequiredFloats(std::uint32_t resolution) noexcept;

    /// Build the pyramid from `depth` (R*R, row-major) into `levels`
    /// (>= RequiredFloats). Returns false, leaving the object empty (every
    /// query then answers true), when the frame is invalid, R is 0 or too
    /// large, or a span is too short. Zero allocation.
    [[nodiscard]] bool Build(std::span<const float> depth, const ViewFrame& frame,
                             const HiZGrid& grid, std::span<float> levels) noexcept;

    /// Conservative visibility of an AABB against the pyramid (coarse level
    /// chosen so at most 3 x 3 texels are read). Zero allocation.
    [[nodiscard]] bool MayBeVisible(const BoundingBox& box, HiZProbe* probe = nullptr) const noexcept;

    /// Same test against level 0 only (every pixel centre in the footprint):
    /// the tightest answer the rect-plus-near-depth test can give. Used by the
    /// oracle arm and by tests; O(footprint pixels).
    [[nodiscard]] bool MayBeVisibleExact(const BoundingBox& box, HiZProbe* probe = nullptr) const noexcept;

    [[nodiscard]] bool Ready() const noexcept { return ready_; }
    [[nodiscard]] std::uint32_t Levels() const noexcept { return levelCount_; }
    [[nodiscard]] std::uint32_t Resolution() const noexcept { return grid_.resolution; }

    /// Texel value of level `level` (texels clamp to the level edge). +inf when
    /// not ready.
    [[nodiscard]] float Texel(std::uint32_t level, std::uint32_t x, std::uint32_t y) const noexcept;

private:
    struct Footprint {
        bool behindEye = false;   ///< A corner at/behind the eye plane: unknown
        bool empty = false;       ///< Covers no pixel centre
        std::uint32_t x0 = 0, x1 = 0, y0 = 0, y1 = 0; ///< Inclusive pixel range (level 0)
        float nearDepth = 0.0f;
    };

    [[nodiscard]] Footprint Project(const BoundingBox& box) const noexcept;
    [[nodiscard]] bool Decide(const Footprint& fp, std::uint32_t level, HiZProbe* probe) const noexcept;

    std::span<float> levels_{};
    std::array<std::size_t, kMaxLevels> offset_{};
    std::array<std::uint32_t, kMaxLevels> side_{};
    std::uint32_t levelCount_ = 0;
    ViewFrame frame_{};
    HiZGrid grid_{};
    bool ready_ = false;
};

} // namespace nosp::spatial

#pragma once

// Headless CPU reference rasterizer for Gaussian splats with work counters
// (backlog entry `gaussian-splat-view-culling`, plan
// .ignore/implementation/plan_gaussian_splat_view_culling.md Stage 1 Item 2,
// Stage 2 Items 2-4).
//
// WHY THIS EXISTS. The gates of NOSP-GS are COUNTED work (splats after the
// frustum, tile keys = sort size, blend operations), never wall clock, and the
// image tolerance compares a culled render against the unculled render of the
// same view. Both need a renderer whose every step is visible and testable:
//   frustum cull (shared FrustumExtractor planes, exact BruteForceIndex parity)
//   -> depth cutoff -> EWA projection -> 16x16 tile keys -> (tile, depth) sort
//   -> front-to-back alpha compositing with the T < 1e-4 early stop.
//
// CONVENTIONS (plain row-major C++ math; no GLSL column-major constructors).
//   View basis: forward f = normalize(target - position), right r =
//   normalize(f x up), true up u = r x f. View coordinates of a world point p:
//   x = dot(p - pos, r), y = dot(p - pos, u), z = dot(p - pos, f) (z > 0 in front).
//   Pixels: fy = (H / 2) / tan(fovy / 2), fx = fy; screen u = W/2 + fx * x / z,
//   v = H/2 - fy * y / z (v grows downward); pixel (px, py) samples its centre
//   (px + 0.5, py + 0.5). Image row 0 is the top row.
//   Projection: Sigma' = J W Sigma W^T J^T + 0.3 I2, with W rows (r, u, f) and
//   J the Jacobian of (x, y, z) -> (u, v) at the splat mean.
//   Alpha: min(0.99, o * exp(-0.5 d^T Conic d)), skipped when < 1/255.
//
// ZERO ALLOCATION. Init() reserves every buffer; Render() never allocates
// (checked by NOSP_EXPECT_NO_ALLOC). Exceeding maxTileKeys makes Render()
// return false with a cleared (all-zero) image: an error, never a resize.

#include "nosp/Core.hpp"
#include "nosp/render/SplatCloud.hpp"

#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>

namespace nosp::render {

/// Screen tile edge in pixels (binning granularity, as in Kerbl et al. 2023).
inline constexpr int kSplatTileSize = 16;
/// Grid-cutoff resolution (kSplatGridDim x kSplatGridDim screen cells).
inline constexpr int kSplatGridDim = 8;
inline constexpr std::size_t kSplatGridCells = std::size_t(kSplatGridDim) * kSplatGridDim;
/// Low-pass dilation added to the 2D covariance diagonal (px^2).
inline constexpr float kSplatLowPass = 0.3f;
/// Blend skip threshold and saturation threshold.
inline constexpr float kSplatMinAlpha = 1.0f / 255.0f;
inline constexpr float kSplatMaxAlpha = 0.99f;
inline constexpr float kSplatSaturationT = 1e-4f;

/// Counted work for one Render() call.
struct SplatRenderCounters {
    std::uint32_t splatsInput = 0;        ///< cloud.Size()
    std::uint32_t splatsAfterFrustum = 0; ///< Survived the frustum (and near) test
    std::uint32_t splatsAfterCutoff = 0;  ///< Survived the depth cutoff and were projected
    std::uint64_t tileKeys = 0;           ///< Sum of tiles covered = sort size
    std::uint64_t blendOps = 0;           ///< Per-pixel alpha evaluations with alpha >= 1/255
    std::uint32_t pixelsSaturated = 0;    ///< Pixels that reached T < 1e-4

    friend bool operator==(const SplatRenderCounters&, const SplatRenderCounters&) = default;
};

/// One view: camera, image size, and the frustum's near/far distances.
/// nearDist doubles as the near-rejection depth: a splat whose mean has view
/// z < nearDist is dropped (plan Stage 2 Item 2; set it from the scene radius,
/// e.g. 0.01 * R, never an absolute constant).
struct SplatView {
    Camera3D cam{};
    int width = 256;
    int height = 256;
    float nearDist = 0.001f;
    float farDist = 100.0f;
};

/// The depth-cutoff control (oracle or predicted). Depths are absolute view
/// depths (same units as SplatViewZNear). +INFINITY culls nothing.
struct DepthCutoff {
    enum class Kind : std::uint8_t { None, Scalar, Grid8x8 };
    Kind kind = Kind::None;
    float scalar = INFINITY;
    std::array<float, kSplatGridCells> grid{}; ///< Row-major, row 0 = top of the image

    [[nodiscard]] static DepthCutoff MakeNone() noexcept { return DepthCutoff{}; }
    [[nodiscard]] static DepthCutoff MakeScalar(float z) noexcept;
    /// Every cell set to \p z.
    [[nodiscard]] static DepthCutoff MakeGridUniform(float z) noexcept;
};

/// Headless reference rasterizer. Not thread-safe; one instance per thread.
class SplatRasterizerRef {
public:
    /// Reserve every buffer: per-splat scratch for \p maxSplats splats, an image
    /// of up to \p maxW x \p maxH, and \p maxTileKeys sort keys.
    void Init(std::size_t maxSplats, int maxW, int maxH, std::size_t maxTileKeys);

    /// Render \p cloud for \p view under \p cutoff into the internal RGB float
    /// image (background black, colours premultiplied: C = sum c * alpha * T).
    ///
    /// Cutoff application (plan Stage 2 Item 4), after the frustum test:
    ///   Scalar : drop splat i when SplatViewZNear(i) > cutoff.scalar, BEFORE projection.
    ///   Grid8x8: project the splat's 3-sigma screen rectangle, find the grid
    ///            cells it overlaps (clamped to the image), and drop it when
    ///            SplatViewZNear(i) > max of those cells' cutoffs.
    ///
    /// Returns false (image cleared, counters filled up to the overflow point)
    /// when the cloud exceeds maxSplats, the view exceeds maxW x maxH, or the
    /// tile keys would exceed maxTileKeys. Never allocates.
    [[nodiscard]] bool Render(const SplatCloud& cloud, const SplatView& view,
                              const DepthCutoff& cutoff, SplatRenderCounters& out);

    /// width * height * 3 floats of the last Render.
    [[nodiscard]] std::span<const float> Image() const noexcept;
    [[nodiscard]] int Width() const noexcept { return width_; }
    [[nodiscard]] int Height() const noexcept { return height_; }

    /// Per-splat max over pixels of alpha_i * T_i from the last Render (indexed
    /// by splat id, cloud.Size() entries; 0 for splats that were not drawn).
    [[nodiscard]] std::span<const float> MaxContribution() const noexcept;

    /// Ids of the splats that survived the frustum + near test in the last
    /// Render, ascending. The frustum-parity test compares this to
    /// BruteForceIndex::QuerySorted over SplatAabb boxes.
    [[nodiscard]] std::span<const std::uint32_t> FrustumSurvivors() const noexcept;

    /// SplatViewZNear of each entry of FrustumSurvivors(), same order.
    [[nodiscard]] std::span<const float> SurvivorZNear() const noexcept;

private:
    std::size_t maxSplats_ = 0;
    std::size_t maxTileKeys_ = 0;
    int maxW_ = 0, maxH_ = 0;
    int width_ = 0, height_ = 0;
    std::size_t splatCount_ = 0;    // cloud.Size() of the last Render (MaxContribution length)
    std::size_t survivorCount_ = 0; // FrustumSurvivors / SurvivorZNear length

    std::vector<float> image_;            // maxW * maxH * 3
    std::vector<float> transmittance_;    // maxW * maxH
    std::vector<float> maxContribution_;  // maxSplats
    std::vector<std::uint32_t> survivors_;// maxSplats (size = count of last render)
    std::vector<float> survivorZNear_;    // maxSplats
    // Projected splats (after cutoff), indexed by projection slot.
    std::vector<std::uint32_t> projId_;   // splat id
    std::vector<float> projU_, projV_;    // screen centre (pixels)
    std::vector<float> projConic_;        // 3 floats per slot (a, b, c) of Sigma'^-1
    std::vector<float> projDepth_;        // view z of the mean (sort key)
    std::vector<std::uint64_t> keys_;     // (tileId << 32) | orderedDepthBits
    std::vector<std::uint32_t> keySlot_;  // projection slot of each key (sorted with keys_)
    std::vector<std::uint64_t> sortScratch_;   // radix / merge scratch, maxTileKeys
    std::vector<std::uint32_t> slotScratch_;   // maxTileKeys
    std::vector<std::uint32_t> tileRange_;     // per tile: [begin, end) pairs
};

namespace detail {
/// The shipped EWA projection of splat i for view (no cutoff, no frustum test): screen centre (u, v) and Sigma' = J W Sigma W^T J^T + kSplatLowPass*I as (a, b, c). Returns false when the mean is not in front (z <= 0). Exposed for the projection-convention test only.
[[nodiscard]] bool ProjectSplatCov2D(const SplatCloud& cloud, std::size_t i, const SplatView& view,
                                     float& u, float& v, float& a, float& b, float& c) noexcept;
} // namespace detail

/// PSNR in dB of \p a against \p b (equal sizes, peak value 1.0, MSE over every
/// float). +INFINITY when the images are identical; NaN when the sizes differ
/// or are empty. Writers that need a finite number clamp it (kSplatPsnrCapDb).
[[nodiscard]] double Psnr(std::span<const float> a, std::span<const float> b) noexcept;

/// Finite stand-in for an infinite PSNR in CSV/JSON output.
inline constexpr double kSplatPsnrCapDb = 200.0;

} // namespace nosp::render

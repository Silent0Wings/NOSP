#pragma once

// Idea 219 (constant splat cutoff on real captured scenes): a TIMED COPY of the engine's CPU reference rasterizer.
//
// This file is a copy of idea 215's timed copy (playground/215_constant_splat_cutoff_timed/cpp/src/x215_raster.*),
// extended. Idea 215's files are not edited. The copy follows nosp::render::SplatRasterizerRef::Render line by line
// (same arithmetic, same order, same counters), so with the default stop level its image and counters equal the
// engine's exactly (the tool checks this on every judged view for every arm the engine can draw).
//
// Changes against idea 215's copy (plan_219 section 4.1):
//   1. The depth interval of a constant cut comes from the camera's distance d to the scene's look-at point and the
//      scene's robust radius R: the cut depth is (d - R) + t x 2R (CutDepth). It runs inside the timed frame.
//   2. The pixel stop level is a parameter (CutSpec::stopT). The default is the engine's 0.0001.
//   3. The transmittance buffer can be read out (Transmittance()).
//   4. A cut at an absolute view depth (Kind::AbsDepth) exists for untimed helpers (the camera guard).
//
// Parts of one frame (PartTimes, nanoseconds):
//   0 -> 1  clearing the buffers, frustum test (3-sigma box against the shared planes, near rejection), and the
//           per-splat near depth (SplatViewZNear; skipped by NoneLean)
//   1 -> 2  cutoff (the cut depth once per frame, the per-splat test), projection, tile key emit
//   2 -> 3  radix sort of the keys by (tile, depth), then the tile ranges
//   3 -> 4  front-to-back blend per pixel with the early stop
//
// ZERO ALLOCATION IN RenderFrame(): Init() reserves every buffer. A key overflow returns false, never a resize.

#include "nosp/render/SplatCloud.hpp"
#include "nosp/render/SplatRasterizerRef.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <span>
#include <vector>

namespace x219 {

/// Five clock reads of one frame in nanoseconds (see the header comment for the parts).
struct PartTimes {
    std::array<std::uint64_t, 5> t{};
};

/// How the frame's depth cutoff is built. None is the full sort as the engine runs it. NoneLean is the full sort
/// without the per-splat SplatViewZNear call (same image). Inf removes nothing (the control of the cutoff code
/// path). Scalar turns the constant t into a view depth with CutDepth inside the timed frame. AbsDepth cuts at a given
/// view depth (untimed helpers only).
struct CutSpec {
    enum class Kind : std::uint8_t { None, NoneLean, Inf, Scalar, AbsDepth };
    Kind kind = Kind::None;
    float t = 0.0f;                 ///< Scalar: the constant; +infinity removes nothing
    ::Vector3 lookAt{ 0.0f, 0.0f, 0.0f }; ///< Scalar: the scene's look-at point
    float robustRadius = 0.0f;      ///< Scalar: the scene's robust radius R
    float absDepth = std::numeric_limits<float>::infinity(); ///< AbsDepth: the view depth of the cut
    float stopT = nosp::render::kSplatSaturationT; ///< A pixel stops when its transmittance falls below this
};

/// The view depth of the constant t for a camera: (d - R) + t x 2R, with d the camera's distance to \p lookAt.
/// One function for the timed frame and for the engine's parity render, so both get the same float.
[[nodiscard]] float CutDepth(const ::Camera3D& cam, ::Vector3 lookAt, float robustRadius, float t) noexcept;

/// Timed copy of SplatRasterizerRef. Not thread-safe; one instance per thread.
class TimedRaster {
public:
    void Init(std::size_t maxSplats, int maxW, int maxH, std::size_t maxTileKeys);

    /// Render \p cloud for \p view under \p cut. \p times, when not null, receives the five clock reads. Returns false
    /// (image cleared) when the cloud, the view or the tile keys exceed the reserved sizes, as the engine does.
    [[nodiscard]] bool RenderFrame(const nosp::render::SplatCloud& cloud, const nosp::render::SplatView& view,
                                   const CutSpec& cut, nosp::render::SplatRenderCounters& out, PartTimes* times);

    /// width * height * 3 floats of the last frame.
    [[nodiscard]] std::span<const float> Image() const noexcept;

    /// width * height floats of the last frame: what is left of the light per pixel (1 = nothing drawn).
    [[nodiscard]] std::span<const float> Transmittance() const noexcept;

private:
    std::size_t maxSplats_ = 0;
    std::size_t maxTileKeys_ = 0;
    int maxW_ = 0, maxH_ = 0;
    int width_ = 0, height_ = 0;
    std::size_t splatCount_ = 0;
    std::size_t survivorCount_ = 0;

    std::vector<float> image_;
    std::vector<float> transmittance_;
    std::vector<float> maxContribution_;
    std::vector<std::uint32_t> survivors_;
    std::vector<float> survivorZNear_;
    std::vector<std::uint32_t> projId_;
    std::vector<float> projU_, projV_;
    std::vector<float> projConic_;
    std::vector<float> projDepth_;
    std::vector<std::uint64_t> keys_;
    std::vector<std::uint32_t> keySlot_;
    std::vector<std::uint64_t> sortScratch_;
    std::vector<std::uint32_t> slotScratch_;
    std::vector<std::uint32_t> tileRange_;
};

/// Nanoseconds of a steady-clock read (the only clock the timed frame uses).
[[nodiscard]] std::uint64_t NowNs() noexcept;

} // namespace x219

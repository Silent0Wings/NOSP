#pragma once

// Idea 215 (constant splat cutoff, timed): a TIMED COPY of the engine's CPU reference rasterizer.
//
// The copy follows nosp::render::SplatRasterizerRef::Render line by line (same arithmetic, same order, same
// counters), so its image and counters must equal the engine's exactly (the tool checks this on every view and arm).
// The only additions are five steady-clock reads per render, one before the depth cutoff is turned into a view depth
// and four between the parts of the frame, and the cutoff step itself, which runs inside the timed frame: for a
// Scalar cutoff the view's depth interval (ComputeViewDepthInterval) and the denormalize both run in part 1 -> 2.
// The NoneLean kind is the full sort without the per-splat SplatViewZNear call (only a cutoff reads that value); its
// image and counters equal the None kind's.
//
// Parts of one frame (PartTimes, nanoseconds):
//   0 -> 1  clearing the buffers, frustum test (3-sigma box against the shared planes, near rejection), and the
//           per-splat near depth (SplatViewZNear; skipped by NoneLean)
//   1 -> 2  cutoff (depth interval and denormalize once per frame, the per-splat test), projection, tile key emit
//   2 -> 3  radix sort of the keys by (tile, depth), then the tile ranges
//   3 -> 4  front-to-back blend per pixel with the early stop
// The clock reads cost is measured by the tool and written to the output (overhead_ns).
//
// ZERO ALLOCATION IN RenderFrame(): Init() reserves every buffer.

#include "nosp/render/SplatCloud.hpp"
#include "nosp/render/SplatRasterizerRef.hpp"
#include "nosp/spatial/SplatCutoffOracle.hpp"
#include "nosp/spatial/ViewAlignedSplitter.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>

namespace x215 {

/// Five clock reads of one frame in nanoseconds (see the header comment for the parts).
struct PartTimes {
    std::array<std::uint64_t, 5> t{};
};

/// How the frame's depth cutoff is built. None is the full sort as the engine runs it. NoneLean is the full sort
/// without the per-splat SplatViewZNear call (same image). Inf removes nothing (the control of the cutoff code path).
/// Scalar computes the view's depth interval from the camera and the cloud bounds and denormalizes the normalized
/// value t against it, both inside the timed frame.
struct CutSpec {
    enum class Kind : std::uint8_t { None, NoneLean, Inf, Scalar };
    Kind kind = Kind::None;
    float t = 0.0f;      ///< Normalized cutoff in [0, 1] (already clipped by the caller); Scalar only
};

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

} // namespace x215

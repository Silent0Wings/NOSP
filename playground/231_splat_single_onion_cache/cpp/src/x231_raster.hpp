#pragma once

// Idea 231 (splats behind one multi-dimensional onion cache, a variant of idea 230): a TIMED COPY of the engine's CPU
// reference rasterizer. This file is a copy of idea 230's x230_raster.hpp (playground/230_splat_cells_view_stop/
// cpp/src), in namespace x231, extended as plan_231 section 3.5 says. Idea 230's and idea 219's files are not edited.
//
// Changes against idea 230's copy:
//   1. The decision of a frame comes from one of two places. The four onion arms (ArmKind::Onion, OnionCold, OnionNet,
//      NoLayers) call x231::OnionDecide, which does one cache lookup per frame for the cell mask and the stop level.
//      Every other arm calls x231::Decide, as in idea 230.
//   2. The route of the onion decision (FrameInfo::route), its probe count and its model time are reported in FrameInfo.
//   3. The splats are in cell order (x231::Cells, reordered once at load). A cell whose mask bit is clear is skipped as
//      a whole range before projection and sort.
//   4. The pixel stop level is chosen per view (Decision::stopT) instead of a constant.
//   5. RenderLadder is the untimed truth pass: one blend per pixel gives the full picture and the picture at every
//      ladder level, and the largest contribution of each splat before a pixel reaches the first ladder level.
//   6. The constant depth cut of idea 219 is removed, except the absolute cut (CutSpec::absDepth, idea 219's
//      Kind::AbsDepth), which only the view guard of the tool uses. With the default (+infinity) no splat is dropped
//      and no per-splat near depth is computed.
//
// Parts of one frame (PartTimes, nanoseconds):
//   0 -> 1  decide: the frustum planes, then the onion lookup (onion arms) or x231::Decide (other arms)
//   1 -> 2  clear the buffers, frustum loop (3-sigma box against the planes, near rejection, cell skip)
//   2 -> 3  projection and tile key emit
//   3 -> 4  radix sort of the keys by (tile, depth), then the tile ranges
//   4 -> 5  front-to-back blend per pixel with the early stop
//
// ZERO ALLOCATION IN RenderFrame(): Init() reserves every buffer. A key overflow returns false, never a resize.

#include "x231_cells.hpp"
#include "x231_onion.hpp"
#include "x231_policy.hpp"

#include "nosp/render/SplatCloud.hpp"
#include "nosp/render/SplatRasterizerRef.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <span>
#include <vector>

namespace x231 {

/// Six clock reads of one frame in nanoseconds (see the header comment for the parts).
struct PartTimes {
    std::array<std::uint64_t, 6> t{};
};

/// The pixel stop level of a frame: a pixel stops when its transmittance falls below stopT (the engine's 0.0001 by
/// default). For the arms with a policy or an onion table, the decision sets the level and this value is not used.
struct CutSpec {
    float stopT = nosp::render::kSplatSaturationT;
    /// Absolute view-depth cut (idea 219's Kind::AbsDepth, used by the tool's view guard only). A splat whose near depth
    /// (SplatViewZNear) is greater than absDepth is dropped before projection. +infinity drops nothing.
    float absDepth = std::numeric_limits<float>::infinity();
};

/// Everything one timed frame needs to know about its arm: the arm, its stop level (cut.stopT), the policy, the oracle,
/// the cells, the orbit frame and the view id. Fixed arms need only the arm kind and cut.stopT. The onion arms also need
/// the onion runtime (onion) and the cells and orbit frame; forceRoute is the quality pass route (-1 for none).
struct FrameArm {
    CutSpec cut;
    ArmKind kind = ArmKind::Fixed;
    const Policy* policy = nullptr;
    const Oracle* oracle = nullptr;
    const Cells* cells = nullptr;
    const OrbitFrame* frame = nullptr;
    long long viewId = 0;
    OnionRuntime* onion = nullptr;
    int forceRoute = -1;
};

/// What the decision of the last frame was (reported, never part of the timed arithmetic).
struct FrameInfo {
    int hit = -1;
    int rung = -1;
    std::uint32_t cellsKept = 0;
    std::uint32_t splatsWalked = 0;
    /// The onion route of the last frame (x231::Route as an int; -1 when no onion decision was made).
    int route = -1;
    /// Number of view probes the onion decision used on a miss (0 when no model ran).
    int probes = 0;
    /// Nanoseconds the onion model took on a miss (0 when no model ran).
    std::uint64_t modelNs = 0;
};

/// Timed copy of SplatRasterizerRef. Not thread-safe; one instance per thread.
class TimedRaster {
public:
    /// Reserves every buffer: \p maxSplats splats, \p maxW x \p maxH pixels, \p maxTileKeys keys, \p ladderRungs rungs.
    void Init(std::size_t maxSplats, int maxW, int maxH, std::size_t maxTileKeys, std::size_t ladderRungs);

    /// Render \p cloud for \p view under \p arm. \p times, when not null, receives the six clock reads; \p info, when not
    /// null, receives the decision. Returns false (image cleared) when the cloud, the view, the tile keys or the arm's
    /// inputs are missing or too large, as the engine does.
    [[nodiscard]] bool RenderFrame(const nosp::render::SplatCloud& cloud, const nosp::render::SplatView& view,
                                   const FrameArm& arm, nosp::render::SplatRenderCounters& out, PartTimes* times,
                                   FrameInfo* info);

    /// Untimed truth pass at stop level 0.0001 with one picture per ladder level. \p ladder is ascending and holds
    /// 1 to ladderRungs values. Image() is the full picture; LadderImage(r) the picture at ladder[r].
    [[nodiscard]] bool RenderLadder(const nosp::render::SplatCloud& cloud, const nosp::render::SplatView& view,
                                    std::span<const float> ladder, nosp::render::SplatRenderCounters& out);

    /// width * height * 3 floats of the last frame.
    [[nodiscard]] std::span<const float> Image() const noexcept;

    /// width * height floats of the last frame: what is left of the light per pixel (1 = nothing drawn).
    [[nodiscard]] std::span<const float> Transmittance() const noexcept;

    /// width * height * 3 floats of the picture at ladder rung \p rung of the last RenderLadder (empty when out of range).
    [[nodiscard]] std::span<const float> LadderImage(std::size_t rung) const noexcept;

    /// One value per splat (in cloud order): the largest contribution the splat made to a pixel before that pixel
    /// reached the first ladder level (ladder[0]). Filled by RenderLadder only.
    [[nodiscard]] std::span<const float> MaxContribution() const noexcept;

private:
    /// Clear the buffers, run the frustum loop (all splats, or the splats of the kept cells), project and emit the
    /// tile keys, radix sort them and build the tile ranges. Returns false on a key overflow (image cleared).
    /// absDepth is CutSpec::absDepth; with +infinity the cut is off.
    [[nodiscard]] bool PrepareAndSort(const nosp::render::SplatCloud& cloud, const nosp::render::SplatView& view,
                                      const nosp::math::Frustum& fr, const Cells* cells, const std::uint64_t* keep,
                                      float absDepth, nosp::render::SplatRenderCounters& out, PartTimes* times,
                                      std::uint32_t& walked);

    std::size_t maxSplats_ = 0;
    std::size_t maxTileKeys_ = 0;
    std::size_t maxPixels_ = 0;
    std::size_t ladderRungs_ = 0;
    std::size_t ladderCount_ = 0;
    int maxW_ = 0, maxH_ = 0;
    int width_ = 0, height_ = 0;
    std::size_t splatCount_ = 0;

    Decision decision_{};

    std::vector<float> image_;
    std::vector<float> transmittance_;
    std::vector<float> maxContribution_;
    std::vector<float> ladderImage_;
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
    std::uint64_t* sortedKeys_ = nullptr;
    std::uint32_t* sortedSlot_ = nullptr;
};

/// Nanoseconds of a steady-clock read (the only clock the timed frame uses).
[[nodiscard]] std::uint64_t NowNs() noexcept;

} // namespace x231

#pragma once

// Idea 230 (splat cells and a per-view stop level on top of winner 220): a TIMED COPY of the engine's CPU reference
// rasterizer. This file is a copy of idea 219's x219_raster.hpp (playground/219_constant_splat_cutoff_real_scenes/
// cpp/src), in namespace x233, extended as plan_230 sections 2.2 and 3.5 say. Idea 219's files are not edited.
//
// Changes against idea 219's copy:
//   1. The splats are in cell order (x233::Cells, reordered once at load). A decision per view (x233::Decide) gives a
//      4096-bit cell mask; a cell whose bit is clear is skipped as a whole range before projection and sort.
//   2. The pixel stop level is chosen per view (Decision::stopT, from the policy) instead of a constant.
//   3. RenderLadder is the untimed truth pass: one blend per pixel gives the full picture and the picture at every
//      ladder level, and the largest contribution of each splat before a pixel reaches the first ladder level.
//   4. The constant depth cut of idea 219 is removed, except the absolute cut (CutSpec::absDepth, idea 219's
//      Kind::AbsDepth), which only the view guard of the tool uses. With the default (+infinity) no splat is dropped
//      and no per-splat near depth is computed.
//
// Parts of one frame (PartTimes, nanoseconds):
//   0 -> 1  decide: the frustum planes, then x233::Decide (cache or model, the mask)
//   1 -> 2  clear the buffers, frustum loop (3-sigma box against the planes, near rejection, cell skip)
//   2 -> 3  projection and tile key emit
//   3 -> 4  radix sort of the keys by (tile, depth), then the tile ranges
//   4 -> 5  front-to-back blend per pixel with the early stop
//
// ZERO ALLOCATION IN RenderFrame(): Init() reserves every buffer. A key overflow returns false, never a resize.
//
// Idea 233 (plan_233_235 sections 3.2 and 3.3), on top of this copy of idea 230:
//   5. ArmKind::Knobs: the cell mask is the exact frustum mask, the pixel stop level and the tile cap come from the knob
//      row of the view (x233::KnobTable): per screen region a stop level, and a cap share of each tile's sorted list.
//      The per-key loop is the same code for every arm; a tile has its own stop level and its own end.
//   6. PrepareAndSort takes a prefix share: the splats of a kept cell are cut to their first share (cells sorted by
//      contribution, x233 section 3.4).
//   7. RenderKnobTruth: the untimed truth pass of one view at one prefix share, with the error and the iteration count
//      of every (T rung, cap rung) pair per screen region.

#include "x233_cells.hpp"
#include "x233_knobs.hpp"
#include "x233_policy.hpp"

#include "nosp/render/SplatCloud.hpp"
#include "nosp/render/SplatRasterizerRef.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <span>
#include <vector>

namespace x233 {

/// Six clock reads of one frame in nanoseconds (see the header comment for the parts).
struct PartTimes {
    std::array<std::uint64_t, 6> t{};
};

/// The pixel stop level of a frame: a pixel stops when its transmittance falls below stopT (the engine's 0.0001 by
/// default). For the arms with a policy, Decide sets the level and this value is not used.
struct CutSpec {
    float stopT = nosp::render::kSplatSaturationT;
    /// Absolute view-depth cut (idea 219's Kind::AbsDepth, used by the tool's view guard only). A splat whose near depth
    /// (SplatViewZNear) is greater than absDepth is dropped before projection. +infinity drops nothing.
    float absDepth = std::numeric_limits<float>::infinity();
};

/// Everything one timed frame needs to know about its arm: the arm, its stop level (cut.stopT), the policy, the oracle,
/// the cells, the orbit frame and the view id. Fixed arms need only the arm kind and cut.stopT.
struct FrameArm {
    CutSpec cut;
    ArmKind kind = ArmKind::Fixed;
    const Policy* policy = nullptr;
    const Oracle* oracle = nullptr;
    const Cells* cells = nullptr;
    const OrbitFrame* frame = nullptr;
    long long viewId = 0;
    /// Knob table of ArmKind::Knobs (idea 233); unused by the other arms.
    const KnobTable* knobs = nullptr;
};

/// Inputs of RenderKnobTruth (idea 233).
struct KnobTruthSpec {
    std::span<const float> ladder;     ///< T ladder, ascending, 1 to 8 values (rung 0 = tightest).
    std::span<const float> capLadder;  ///< Cap shares, ascending, 1 to kMaxCapRungs values, last value >= 1.0.
    float prefixFrac = 1.0f;           ///< Prefix share of the cells, in (0, 1].
    int regionTiles = 8;               ///< Tiles per region side, 1 to 64.
    bool colourLinear = false;         ///< True: display-encode a colour before it is compared (the tool's Shown()).
};

/// What the decision of the last frame was (reported, never part of the timed arithmetic).
struct FrameInfo {
    int hit = -1;
    int rung = -1;
    std::uint32_t cellsKept = 0;
    std::uint32_t splatsWalked = 0;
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

    /// Untimed truth pass of one view at one prefix share (idea 233, plan section 3.3). Cells are the exact frustum cells
    /// of \p cells (FrustumCells), splats per cell cut by spec.prefixFrac, the stop level is the engine's. \p refShown is
    /// the SHOWN full picture (width * height * 3 values). \p se and \p iters hold regions * T * C values each, index
    /// ((region * T) + t) * C + c with T = spec.ladder.size() and C = spec.capLadder.size(); both are zeroed here.
    /// se receives the squared error of the shown picture of each (t, c) pair per region, iters the walked keys per
    /// region. Also writes the full picture of this pass (Image, Transmittance) and sets out and \p walked.
    [[nodiscard]] bool RenderKnobTruth(const nosp::render::SplatCloud& cloud, const nosp::render::SplatView& view,
                                       const Cells& cells, const KnobTruthSpec& spec, std::span<const float> refShown,
                                       std::span<double> se, std::span<double> iters,
                                       nosp::render::SplatRenderCounters& out, std::uint32_t& walked);

    /// width * height * 3 floats of the picture at ladder rung \p rung of the last RenderLadder (empty when out of range).
    [[nodiscard]] std::span<const float> LadderImage(std::size_t rung) const noexcept;

    /// One value per splat (in cloud order): the largest contribution the splat made to a pixel before that pixel
    /// reached the first ladder level (ladder[0]). Filled by RenderLadder only.
    [[nodiscard]] std::span<const float> MaxContribution() const noexcept;

private:
    /// Clear the buffers, run the frustum loop (all splats, or the splats of the kept cells), project and emit the
    /// tile keys, radix sort them and build the tile ranges. Returns false on a key overflow (image cleared).
    /// absDepth is CutSpec::absDepth; with +infinity the cut is off. prefixFrac (cells only): each kept cell keeps its
    /// first PrefixLength(cell size, prefixFrac) splats; 1.0 keeps all of them.
    [[nodiscard]] bool PrepareAndSort(const nosp::render::SplatCloud& cloud, const nosp::render::SplatView& view,
                                      const nosp::math::Frustum& fr, const Cells* cells, const std::uint64_t* keep,
                                      float prefixFrac, float absDepth, nosp::render::SplatRenderCounters& out,
                                      PartTimes* times, std::uint32_t& walked);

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

} // namespace x233

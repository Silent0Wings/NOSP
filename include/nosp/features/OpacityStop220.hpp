#pragma once

// Idea 220 (the opacity stop on real captured scenes): the CPU core of the app, with no window and no drawing code.
//
// What it does: it loads one .ksplat scene (the GaussianSplats3D format, read as idea 219's reader does) and renders one
// view on the CPU into a caller's RGBA8 buffer. A pixel stops blending once its remaining light (its transmittance) falls
// below the stop level: a splat that makes the transmittance fall below the level is still blended, and the pixel takes no
// further splat. The level 1e-4 (nosp::render::kSplatSaturationT) is the engine's own and is the record's baseline "full"
// arm. The record's gated arm is 0.03 (a pixel stops at 97 % opaque). The other levels of the record are 0.01, 0.02, 0.05
// and 0.10.
//
// Record (read only): winning_ideas/220_opacity_stop_real_scenes/ (its README, configs/opacity_stop.json, GRADUATION.md).
// The renderer is idea 219's timed copy of the engine's CPU reference rasterizer,
// playground/219_constant_splat_cutoff_real_scenes/cpp/src/x219_raster.cpp, and its reader is x219_ksplat.cpp. Both are
// ported into OpacityStop220.cpp with the same arithmetic, the same frustum (nosp::render::MakeFrustumFromCamera), the same
// 3-sigma box test, the same EWA projection, 16 x 16 tiles, the same (tile, depth) radix sort and the same front-to-back
// blend. The depth cutoff of idea 219 is not in this core: idea 220 has no depth cut.
//
// Threads: ONE thread, as the record. Not thread-safe; one instance per thread.
//
// Allocation: Load reserves every buffer. RenderView never allocates, and it never reads a file.
//
// Raylib: the engine's splat types (nosp::render::SplatCloud, SplatView) and its frustum use raylib's plain data structs
// (Vector3, Camera3D, BoundingBox). This core calls no raylib function, and it has no window or drawing code.
//
// Demo reduction: LoadOptions::maxSplats > 0 keeps only the first N splats of the file, in file order. The record uses every
// splat. The bounds, the robust radius and the far distance are computed on the kept splats.
//
// Memory: the sort keys take 24 bytes per key (a 64-bit key and a slot, twice). The default maxTileKeys of 40,000,000
// reserves about 960 MB. A smaller maxTileKeys gives the same picture when the view fits, and RenderView fails (with an
// error) when a view needs more keys.

#include "nosp/Core.hpp"
#include "nosp/math/Frustum.hpp"
#include "nosp/render/SplatCloud.hpp"

#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::features {

/// Settings of one scene load. Every field has the record's value unless the caller says otherwise.
struct OpacityStopLoadOptions {
    std::string scenePath;                ///< repo-relative .ksplat path (ResolveAssetPath), e.g. external/splat_scenes/markkellogg/bonsai/bonsai.ksplat
    ::Vector3 lookAt{ 0.0f, 0.0f, 0.0f }; ///< the scene's look-at point (configs/opacity_stop.json, "look_at")
    ::Vector3 demoPos{ 0.0f, 0.0f, 0.0f };///< the demo camera position (configs/opacity_stop.json, "position")
    float nearFrac = 0.02f;               ///< near distance as a share of the demo camera's distance to the look-at point (record: 0.02)
    std::size_t maxSplats = 0;            ///< 0 = every splat; N > 0 keeps the first N splats of the file (demo reduction)
    int maxWidth = 512;                   ///< largest view width the buffers are sized for (record: 512)
    int maxHeight = 512;                  ///< largest view height the buffers are sized for (record: 512)
    std::size_t maxTileKeys = 40000000;   ///< sort key capacity (record: 40,000,000)
};

/// Counted work of one rendered view. The counters follow idea 219's tool, plus skippedByStop (the one new count).
struct OpacityStopCounters {
    std::uint32_t splatsInput = 0;          ///< splats in the loaded scene (after any demo reduction)
    std::uint32_t splatsAfterFrustum = 0;   ///< splats whose 3-sigma box meets the frustum and whose mean is beyond the near distance
    std::uint32_t splatsAfterProjection = 0;///< splats that projected to a finite screen position
    std::uint64_t tileKeys = 0;             ///< tile keys emitted (the sort size)
    std::uint64_t pixelBlends = 0;          ///< per-pixel blends done (a splat over one pixel, alpha at least 1/255)
    std::uint64_t skippedByStop = 0;        ///< tile-list entries a pixel did not reach because it had stopped
    std::uint32_t pixelsStopped = 0;        ///< pixels that reached the stop level before the end of their tile list
};

/// Milliseconds of one rendered view, by part. The parts are the record's: setup (clearing, frustum, near test), projection
/// and key emit, the radix sort, and the blend. totalMs is the sum of the four parts.
struct OpacityStopFrameMs {
    double setupMs = 0.0;                   ///< clearing, frustum test, near test
    double projectEmitMs = 0.0;             ///< EWA projection and tile key emit
    double sortMs = 0.0;                    ///< radix sort of the keys by (tile, depth), then the tile ranges
    double blendMs = 0.0;                   ///< front-to-back blend with the stop
    double totalMs = 0.0;                   ///< the four parts
};

/// One scene, loaded once, rendered view by view. The default constructor holds nothing until Load.
class OpacityStop220 {
public:
    OpacityStop220() = default; ///< Holds no scene until Load.
    ~OpacityStop220() = default; ///< Frees every buffer.
    OpacityStop220(const OpacityStop220&) = delete;
    OpacityStop220& operator=(const OpacityStop220&) = delete;

    /// Reads the scene file and the buffers for views up to maxWidth x maxHeight. Returns false with \p error set on a missing
    /// file, a file that fails the format checks, or settings that cannot be used.
    [[nodiscard]] bool Load(const OpacityStopLoadOptions& options, std::string& error);

    /// Frees the scene and every buffer.
    void Unload();

    /// True after a successful Load.
    [[nodiscard]] bool Loaded() const noexcept { return loaded_; }

    /// Number of splats held (after any demo reduction).
    [[nodiscard]] std::size_t Splats() const noexcept { return cloud_.Size(); }

    /// The robust radius: the distance from the look-at point that holds 95 % of the opacity-weighted splats.
    [[nodiscard]] float RobustRadius() const noexcept { return robustRadius_; }
    /// The centre of the loaded scene's bounding box (zero before a Load).
    [[nodiscard]] ::Vector3 BoundsCentre() const noexcept {
        return ::Vector3{ 0.5f * (cloud_.bounds.min.x + cloud_.bounds.max.x), 0.5f * (cloud_.bounds.min.y + cloud_.bounds.max.y),
                          0.5f * (cloud_.bounds.min.z + cloud_.bounds.max.z) };
    }

    /// The near clip distance of every view (nearFrac times the demo distance).
    [[nodiscard]] float NearDistance() const noexcept { return nearDist_; }

    /// The far clip distance of every view (the record's formula on the scene bounds).
    [[nodiscard]] float FarDistance() const noexcept { return farDist_; }

    /// Renders one view with the stop level \p stopLevel (0 < stopLevel < 1; the record's full arm is 1e-4) into \p rgba, which
    /// holds width x height x 4 bytes (RGBA8, row 0 at the top). Colours are the stored display values, clamped to [0, 1]; alpha is
    /// 255 everywhere; a pixel no splat reaches is black. Returns false with \p error set when the view is larger than the
    /// buffers, \p rgba is too small, the frustum is degenerate, or the sort keys overflow.
    [[nodiscard]] bool RenderView(const ::Camera3D& camera, int width, int height, float stopLevel,
                                  std::span<std::uint8_t> rgba, OpacityStopCounters& counters,
                                  OpacityStopFrameMs& ms, std::string& error);

    /// The loaded scene, writable, for a cell builder that reorders the splats (features 231 and 232). Reorder only: the
    /// number of splats must stay the same, and it must be done before the first RenderView.
    [[nodiscard]] render::SplatCloud& MutableCloud() noexcept { return cloud_; }
    /// The view frustum RenderView uses for \p camera and a width x height picture (the scene's near and far distances).
    [[nodiscard]] nosp::math::Frustum ViewFrustum(const ::Camera3D& camera, int width, int height) const noexcept;
    /// Limits the next RenderView calls to the splats of the kept cells: cell c is the splat range
    /// [cellStart[c], cellStart[c + 1]) and is kept when bit c of \p keep is set (cellCount + 1 starts, cellCount bits).
    /// The arrays must stay alive; a null \p cellStart or \p keep clears the limit (every splat is tested, as the record's
    /// winner 220). Features 231 and 232 use it; feature 220 never sets it.
    void SetCellFilter(const std::uint32_t* cellStart, std::uint32_t cellCount, const std::uint64_t* keep) noexcept {
        cellStart_ = (cellStart != nullptr && keep != nullptr) ? cellStart : nullptr;
        cellKeep_ = cellStart_ != nullptr ? keep : nullptr;
        cellCount_ = cellStart_ != nullptr ? cellCount : 0;
    }

private:
    bool loaded_ = false;
    const std::uint32_t* cellStart_ = nullptr;       ///< cell filter: splat range starts (null = no filter)
    const std::uint64_t* cellKeep_ = nullptr;        ///< cell filter: one bit per cell
    std::uint32_t cellCount_ = 0;                    ///< cell filter: number of cells
    render::SplatCloud cloud_;                       ///< the scene (covariances and bounds computed)
    float robustRadius_ = 0.0f;
    float nearDist_ = 0.0f;
    float farDist_ = 0.0f;
    int maxW_ = 0;
    int maxH_ = 0;
    std::size_t maxTileKeys_ = 0;

    // Per-frame scratch, sized in Load and reused (never resized in RenderView).
    std::vector<std::uint32_t> survivors_;   ///< splat ids that passed the frustum and near tests
    std::vector<std::uint32_t> projId_;      ///< per projected splat: its id
    std::vector<float> projU_;               ///< per projected splat: screen x
    std::vector<float> projV_;               ///< per projected splat: screen y
    std::vector<float> projConic_;           ///< per projected splat: the inverse 2D covariance (3 floats)
    std::vector<float> projDepth_;           ///< per projected splat: view depth
    std::vector<std::uint64_t> keys_;        ///< tile keys (tile << 32 | ordered depth)
    std::vector<std::uint32_t> keySlot_;     ///< projected slot of each key
    std::vector<std::uint64_t> sortScratch_; ///< radix sort scratch (keys)
    std::vector<std::uint32_t> slotScratch_; ///< radix sort scratch (slots)
    std::vector<std::uint32_t> tileRange_;   ///< per tile: first and one-past-last key
};

} // namespace nosp::features

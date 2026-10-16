#pragma once

// Per-view oracle depth cutoff for Gaussian splats, two families (scalar and
// 8x8 screen grid) (backlog entry `gaussian-splat-view-culling`, plan
// .ignore/implementation/plan_gaussian_splat_view_culling.md Stage 1 Item 3,
// Stage 2 Item 5).
//
// WHY THIS EXISTS. Gate G1 asks how much work the BEST cutoff can remove while
// keeping the image within tolerance. If the oracle cannot remove much, no
// predictor can, and the idea ends with a measured FAIL before any training.
// The unculled render of the same view is the reference image.
//
// SEARCH (deterministic, conservative):
//   Stations: the quantiles k / S (k = 0 .. S-1) of zNear over the frustum
//   survivors (sorted ascending, index floor(k * n / S)), visited from far
//   (k = S-1) to near (k = 0). The scalar oracle is the nearest station such
//   that it AND every farther station pass PSNR >= floor: the sweep stops at the
//   first failure. When even the farthest station fails, the oracle is
//   "no cut" (+INFINITY, counters equal the full render).
//   Grid: every cell starts at the scalar oracle; cells are visited row-major
//   and each is tightened greedily over the stations nearer than its current
//   value while the WHOLE-image PSNR stays >= floor (stop at the first failure
//   for that cell). The grid therefore never removes fewer splats or keys than
//   the scalar family on the same view.
//
// Offline only: allocates its own scratch per call; never used per frame.

#include "nosp/render/SplatCloud.hpp"
#include "nosp/render/SplatRasterizerRef.hpp"

#include <cstdint>
#include <vector>

namespace nosp::spatial {

struct SplatOracleParams {
    float psnrFloorDb = 40.0f;
    int scalarStations = 64; ///< S, >= 1
    bool runGrid = true;     ///< false skips the (expensive) grid family
};

/// One scalar station of the sweep (recorded so training can use a cost-aware
/// loss over near-ties, design_intent.md section 1.2).
struct SplatStationRecord {
    float z = 0.0f;          ///< Absolute view-depth cutoff
    double psnrDb = 0.0;     ///< vs the full render (+INFINITY when identical)
    render::SplatRenderCounters counters{};
};

struct SplatOracleResult {
    bool ok = false;                       ///< false: a Render() failed (key overflow) or the view is degenerate
    render::DepthCutoff scalar{};          ///< Kind::Scalar (scalar = +INFINITY when no cut passes)
    render::DepthCutoff grid{};            ///< Kind::Grid8x8 (all cells = scalar when !runGrid)
    render::SplatRenderCounters full{}, atScalar{}, atGrid{};
    double psnrScalar = 0.0, psnrGrid = 0.0;
    float zMin = 0.0f, zMax = 0.0f;        ///< ComputeViewDepthInterval(cam, cloud.bounds)
    std::vector<SplatStationRecord> stations; ///< Visited stations, far to near
    /// True when the bisected grid failed the final whole-image check (the
    /// per-cell monotonicity assumption broke) and was replaced by the scalar.
    bool gridFellBackToScalar = false;
};

/// Run the oracle for one view. Uses \p raster (already Init-ed large enough)
/// for every render; its image after the call is unspecified.
[[nodiscard]] SplatOracleResult FindOracleCutoffs(render::SplatRasterizerRef& raster,
                                                  const render::SplatCloud& cloud,
                                                  const render::SplatView& view,
                                                  const SplatOracleParams& params);

/// Normalised cutoff t = (z - zMin) / (zMax - zMin), clamped to [0, 1]; +INFINITY
/// maps to 1. Returns 1 when zMax <= zMin.
[[nodiscard]] float NormalizeCutoff(float z, float zMin, float zMax) noexcept;

/// Inverse of NormalizeCutoff: zMin + t * (zMax - zMin); t >= 1 maps to +INFINITY
/// (no cut), so a predictor saying "keep everything" culls nothing.
[[nodiscard]] float DenormalizeCutoff(float t, float zMin, float zMax) noexcept;

} // namespace nosp::spatial

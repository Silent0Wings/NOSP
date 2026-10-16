// Per-view oracle depth cutoff for Gaussian splats (backlog entry
// `gaussian-splat-view-culling`, plan .ignore/implementation/plan_gaussian_splat_view_culling.md
// Stage 1 Item 3, Stage 2 Item 5). Search order and semantics: see
// include/nosp/spatial/SplatCutoffOracle.hpp (frozen).
//
// Implementation rules that go beyond the header's SEARCH comment:
//
// 1. Covered cells. A grid cell is COVERED when at least one pixel of the FULL
//    (unculled) reference image inside it has a non-zero rgb sum. Uncovered
//    cells are never rendered: they are set to the scalar oracle value (not
//    +INFINITY), so a splat whose rectangle touches an uncovered cell is culled
//    exactly when the scalar family would cull it. This keeps grid >= scalar.
//
// 2. Grid tightening by bisection. For each covered cell, in row-major order,
//    the candidates are the stations strictly nearer than the cell's current
//    value, far to near. ASSUMPTION (monotonicity): with every other cell fixed,
//    the whole-image PSNR is non-increasing as this cell's cutoff decreases, so
//    the passing candidates form a prefix. The nearest passing candidate is
//    found by bisection (about log2(S) + 1 renders per covered cell). Every
//    accepted value was itself rendered as a passing state.
//
// 3. Fallback. The monotonicity assumption is not guaranteed across cells, so
//    the final grid is rendered and checked. If its PSNR is below the floor,
//    the result falls back to the scalar cutoff in every cell (grid = uniform
//    scalar, atGrid = atScalar, psnrGrid = psnrScalar) and
//    SplatOracleResult::gridFellBackToScalar is set.
//
// 4. Denormalize is conservative: DenormalizeCutoff(Normalize(z)) >= z, so a
//    replayed cutoff never drops a splat that the stored z would keep. It steps
//    upward by at most a few ULPs to the top of the float plateau that maps to t.
//
// Offline only: allocates its own reference image and station lists per call.

#include "nosp/spatial/SplatCutoffOracle.hpp"

#include "nosp/spatial/ViewAlignedSplitter.hpp" // ComputeViewDepthInterval

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <span>
#include <vector>

namespace nosp::spatial {
namespace {

constexpr float kInf = std::numeric_limits<float>::infinity();

/// Upper bound on the ULP steps DenormalizeCutoff takes (plateau walk).
constexpr int kDenormalizeUlpSteps = 8;

/// Grid cutoff with every cell at \p z (kind set explicitly, never relying on the factory).
render::DepthCutoff MakeGridCutoff(float z) {
    render::DepthCutoff c = render::DepthCutoff::MakeGridUniform(z);
    c.kind = render::DepthCutoff::Kind::Grid8x8;
    c.scalar = z;
    return c;
}

/// Render \p cutoff and score it against \p reference. False when Render() fails.
bool RenderScored(render::SplatRasterizerRef& raster, const render::SplatCloud& cloud,
                  const render::SplatView& view, const render::DepthCutoff& cutoff,
                  std::span<const float> reference, render::SplatRenderCounters& counters,
                  double& psnrDb) {
    if (!raster.Render(cloud, view, cutoff, counters)) {
        return false;
    }
    psnrDb = render::Psnr(raster.Image(), reference);
    return true;
}

/// Station of rank k (0 .. S-1): sorted[floor(k * n / S)] over the ascending zNear list.
float StationZ(const std::vector<float>& sorted, std::size_t k, std::size_t stations) {
    const std::size_t n = sorted.size();
    return sorted[(k * n) / stations];
}

/// Covered[c] for row-major cell c: some pixel of \p reference inside the cell has rgb sum > 0.
/// Cell (cy, cx) spans x in [cx*W/8, (cx+1)*W/8) and y in [cy*H/8, (cy+1)*H/8), row 0 = top.
std::vector<bool> CoveredCells(std::span<const float> reference, int width, int height) {
    constexpr int dim = render::kSplatGridDim;
    std::vector<bool> covered(render::kSplatGridCells, false);
    for (int cy = 0; cy < dim; ++cy) {
        for (int cx = 0; cx < dim; ++cx) {
            const int x0 = cx * width / dim;
            const int x1 = (cx + 1) * width / dim;
            const int y0 = cy * height / dim;
            const int y1 = (cy + 1) * height / dim;
            bool any = false;
            for (int y = y0; y < y1 && !any; ++y) {
                for (int x = x0; x < x1 && !any; ++x) {
                    const std::size_t p = (static_cast<std::size_t>(y) * static_cast<std::size_t>(width) +
                                           static_cast<std::size_t>(x)) * 3;
                    any = (reference[p] + reference[p + 1] + reference[p + 2]) > 0.0f;
                }
            }
            covered[static_cast<std::size_t>(cy * dim + cx)] = any;
        }
    }
    return covered;
}

} // namespace

SplatOracleResult FindOracleCutoffs(render::SplatRasterizerRef& raster,
                                    const render::SplatCloud& cloud,
                                    const render::SplatView& view,
                                    const SplatOracleParams& params) {
    SplatOracleResult out;

    // Same frame as SplatViewZNear: both are dot(p - camPos, forward) with the
    // camera position of view.cam, so the cutoffs and the depth interval agree.
    const ViewDepthInterval interval = ComputeViewDepthInterval(view.cam, cloud.bounds);
    out.zMin = interval.zNear;
    out.zMax = interval.zFar;
    if (interval.degenerate || params.scalarStations < 1) {
        return out; // ok stays false
    }
    const std::size_t stationCount = static_cast<std::size_t>(params.scalarStations);

    // Full (unculled) reference render.
    render::SplatRenderCounters full{};
    if (!raster.Render(cloud, view, render::DepthCutoff::MakeNone(), full)) {
        return out;
    }
    out.full = full;
    const std::span<const float> image = raster.Image();
    const std::vector<float> reference(image.begin(), image.end());

    const std::span<const float> survivorZ = raster.SurvivorZNear();
    if (survivorZ.empty()) {
        out.ok = true;
        out.scalar = render::DepthCutoff::MakeScalar(kInf);
        out.grid = MakeGridCutoff(kInf);
        out.atScalar = full;
        out.atGrid = full;
        out.psnrScalar = kInf;
        out.psnrGrid = kInf;
        return out;
    }

    // Copy before any further Render(): the span aliases rasterizer storage.
    std::vector<float> sorted(survivorZ.begin(), survivorZ.end());
    std::sort(sorted.begin(), sorted.end());

    // Scalar sweep, far (k = S-1) to near (k = 0). Stops at the first failure;
    // the failing station is still recorded (it is a visited station).
    float oracleZ = kInf;
    render::SplatRenderCounters atScalar = full;
    double psnrScalar = kInf;
    out.stations.reserve(stationCount);
    for (std::size_t j = 0; j < stationCount; ++j) {
        const std::size_t k = stationCount - 1 - j;
        const float z = StationZ(sorted, k, stationCount);

        render::SplatRenderCounters counters{};
        double psnr = 0.0;
        if (!RenderScored(raster, cloud, view, render::DepthCutoff::MakeScalar(z), reference,
                          counters, psnr)) {
            return out;
        }
        SplatStationRecord rec;
        rec.z = z;
        rec.psnrDb = psnr;
        rec.counters = counters;
        out.stations.push_back(rec);

        if (!(psnr >= params.psnrFloorDb)) {
            break;
        }
        oracleZ = z;
        atScalar = counters;
        psnrScalar = psnr;
    }
    out.scalar = render::DepthCutoff::MakeScalar(oracleZ);
    out.atScalar = atScalar;
    out.psnrScalar = psnrScalar;

    if (!params.runGrid) {
        out.grid = MakeGridCutoff(oracleZ);
        out.atGrid = atScalar;
        out.psnrGrid = psnrScalar;
        out.ok = true;
        return out;
    }

    // Grid family. Every station (not only the visited ones) is a candidate,
    // since a single cell may pass at a nearer cutoff than the whole image does.
    // stationZ is far to near, i.e. descending in z.
    std::vector<float> stationZ;
    stationZ.reserve(stationCount);
    for (std::size_t j = 0; j < stationCount; ++j) {
        stationZ.push_back(StationZ(sorted, stationCount - 1 - j, stationCount));
    }

    const std::vector<bool> covered = CoveredCells(reference, view.width, view.height);
    render::DepthCutoff grid = MakeGridCutoff(oracleZ); // uncovered cells keep this value
    for (std::size_t cell = 0; cell < render::kSplatGridCells; ++cell) {
        if (!covered[cell]) {
            continue; // no render: this cell sees no pixel of the reference
        }
        // Candidates: stations strictly nearer than the cell's current value.
        std::size_t first = 0;
        while (first < stationCount && !(stationZ[first] < grid.grid[cell])) {
            ++first;
        }
        const std::size_t candidates = stationCount - first;

        // Bisection for the last passing candidate. Invariant: indices below lo
        // pass and indices at or above hi fail (under the monotonicity assumption).
        std::size_t lo = 0;
        std::size_t hi = candidates;
        while (lo < hi) {
            const std::size_t mid = lo + (hi - lo) / 2;
            const float previous = grid.grid[cell];
            grid.grid[cell] = stationZ[first + mid];

            render::SplatRenderCounters counters{};
            double psnr = 0.0;
            const bool rendered = RenderScored(raster, cloud, view, grid, reference, counters, psnr);
            grid.grid[cell] = previous; // probe only; the accepted value is set below
            if (!rendered) {
                return out;
            }
            if (psnr >= params.psnrFloorDb) {
                lo = mid + 1;
            } else {
                hi = mid;
            }
        }
        if (lo > 0) {
            grid.grid[cell] = stationZ[first + lo - 1]; // this exact state was rendered and passed
        }
    }

    // Final render of the accepted grid for the reported counters and PSNR.
    render::SplatRenderCounters atGrid{};
    double psnrGrid = 0.0;
    if (!RenderScored(raster, cloud, view, grid, reference, atGrid, psnrGrid)) {
        return out;
    }
    if (!(psnrGrid >= params.psnrFloorDb)) {
        // The monotonicity assumption broke across cells: fall back to the scalar.
        out.gridFellBackToScalar = true;
        grid = MakeGridCutoff(oracleZ);
        atGrid = atScalar;
        psnrGrid = psnrScalar;
    }
    out.grid = grid;
    out.atGrid = atGrid;
    out.psnrGrid = psnrGrid;
    out.ok = true;
    return out;
}

float NormalizeCutoff(float z, float zMin, float zMax) noexcept {
    if (!(zMax > zMin) || !std::isfinite(zMin) || !std::isfinite(zMax)) {
        return 1.0f;
    }
    if (std::isnan(z) || z == kInf) {
        return 1.0f; // +inf is "no cut"; NaN keeps everything (conservative)
    }
    const float t = (z - zMin) / (zMax - zMin);
    return std::clamp(t, 0.0f, 1.0f);
}

float DenormalizeCutoff(float t, float zMin, float zMax) noexcept {
    if (!(zMax > zMin) || !std::isfinite(zMin) || !std::isfinite(zMax)) {
        return kInf; // a degenerate depth interval supports no cut
    }
    if (std::isnan(t) || t >= 1.0f) {
        return kInf;
    }
    if (t <= 0.0f) {
        return zMin;
    }
    // Start from the affine inverse, then walk to the TOP of the float plateau
    // that normalises to t, so the result is never below the z that produced t.
    float z = zMin + t * (zMax - zMin);
    for (int s = 0; s < kDenormalizeUlpSteps && NormalizeCutoff(z, zMin, zMax) < t; ++s) {
        z = std::nextafter(z, kInf);
    }
    for (int s = 0; s < kDenormalizeUlpSteps &&
                    NormalizeCutoff(std::nextafter(z, kInf), zMin, zMax) == t; ++s) {
        z = std::nextafter(z, kInf);
    }
    return z;
}

} // namespace nosp::spatial

// Tests for nosp::spatial::FindOracleCutoffs, NormalizeCutoff and
// DenormalizeCutoff (plan .ignore/implementation/plan_gaussian_splat_view_culling.md
// Stage 3, "Cutoff safety", "Oracle monotonicity", "Grid >= scalar", "Oracle
// determinism"). Self-contained harness. Skips with exit 0 when the bunny asset
// is missing.

#include "nosp/spatial/SplatCutoffOracle.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/SplatCloud.hpp"
#include "nosp/render/SplatRasterizerRef.hpp"

#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <limits>
#include <random>
#include <vector>

using namespace nosp;
using namespace nosp::spatial;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                              \
    do {                                                                         \
        ++g_checks;                                                              \
        if (!(cond)) {                                                           \
            ++g_failures;                                                        \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
        }                                                                        \
    } while (0)

constexpr std::size_t kTargetSplats = 5000;
constexpr int kRes = 96;
constexpr int kStations = 16;
constexpr int kViews = 4;
constexpr double kFloorDb = 40.0;
constexpr std::size_t kMaxTileKeys = std::size_t(1) << 20;

constexpr float kInf = std::numeric_limits<float>::infinity();

struct Fixture {
    render::SplatCloud cloud;
    float radius = 0.0f;
    std::vector<render::SplatView> views;
};

/// False only when the canonical bunny asset cannot be loaded (caller skips).
bool BuildFixture(Fixture& f) {
    const render::MeshLoadResult mesh = render::LoadBunnyMesh();
    if (!mesh.ok || mesh.mesh.Empty()) {
        return false;
    }
    f.radius = mesh.mesh.BoundingRadius();

    render::MeshSplatParams params;
    params.splatsPerUnitArea = render::DensityForSplatCount(mesh.mesh, kTargetSplats);
    f.cloud = render::BuildSplatsFromMesh(mesh.mesh, params);

    camera::OrbitParams orbit;
    orbit.count = kViews;
    const std::vector<camera::OrbitPose> poses = camera::OrbitRig::Generate(f.cloud.bounds, orbit);
    CHECK(poses.size() == static_cast<std::size_t>(kViews));
    for (const camera::OrbitPose& pose : poses) {
        render::SplatView view;
        view.cam = pose.camera;
        view.width = kRes;
        view.height = kRes;
        view.nearDist = 0.01f * f.radius;
        view.farDist = 100.0f * f.radius;
        f.views.push_back(view);
    }
    return true;
}

/// Bitwise equality of two floats (distinguishes -0/+0 and compares infinities).
bool BitsEqual(float a, float b) {
    return std::memcmp(&a, &b, sizeof(float)) == 0;
}

bool BitsEqualD(double a, double b) {
    return std::memcmp(&a, &b, sizeof(double)) == 0;
}

bool SameCutoff(const render::DepthCutoff& a, const render::DepthCutoff& b) {
    if (a.kind != b.kind || !BitsEqual(a.scalar, b.scalar)) {
        return false;
    }
    for (std::size_t i = 0; i < render::kSplatGridCells; ++i) {
        if (!BitsEqual(a.grid[i], b.grid[i])) {
            return false;
        }
    }
    return true;
}

bool SameResult(const SplatOracleResult& a, const SplatOracleResult& b) {
    if (a.ok != b.ok || !BitsEqual(a.zMin, b.zMin) || !BitsEqual(a.zMax, b.zMax)) {
        return false;
    }
    if (!SameCutoff(a.scalar, b.scalar) || !SameCutoff(a.grid, b.grid)) {
        return false;
    }
    if (!(a.full == b.full) || !(a.atScalar == b.atScalar) || !(a.atGrid == b.atGrid)) {
        return false;
    }
    if (!BitsEqualD(a.psnrScalar, b.psnrScalar) || !BitsEqualD(a.psnrGrid, b.psnrGrid)) {
        return false;
    }
    if (a.stations.size() != b.stations.size()) {
        return false;
    }
    for (std::size_t i = 0; i < a.stations.size(); ++i) {
        const SplatStationRecord& sa = a.stations[i];
        const SplatStationRecord& sb = b.stations[i];
        if (!BitsEqual(sa.z, sb.z) || !BitsEqualD(sa.psnrDb, sb.psnrDb) || !(sa.counters == sb.counters)) {
            return false;
        }
    }
    return true;
}

SplatOracleParams MakeParams(bool runGrid) {
    SplatOracleParams p;
    p.psnrFloorDb = static_cast<float>(kFloorDb);
    p.scalarStations = kStations;
    p.runGrid = runGrid;
    return p;
}

// ---------------------------------------------------------------------------
// 1. Cutoff safety: Kind::None and MakeScalar(+inf) are bit-identical.
// ---------------------------------------------------------------------------
void TestCutoffSafety(const Fixture& f) {
    render::SplatRasterizerRef raster;
    raster.Init(f.cloud.Size(), kRes, kRes, kMaxTileKeys);

    render::SplatRenderCounters countersNone{};
    CHECK(raster.Render(f.cloud, f.views[0], render::DepthCutoff::MakeNone(), countersNone));
    const std::vector<float> imageNone(raster.Image().begin(), raster.Image().end());

    render::SplatRenderCounters countersInf{};
    CHECK(raster.Render(f.cloud, f.views[0], render::DepthCutoff::MakeScalar(kInf), countersInf));
    const std::vector<float> imageInf(raster.Image().begin(), raster.Image().end());

    CHECK(imageNone.size() == imageInf.size());
    CHECK(!imageNone.empty());
    CHECK(imageNone.size() == imageInf.size() &&
          std::memcmp(imageNone.data(), imageInf.data(), imageNone.size() * sizeof(float)) == 0);
    CHECK(countersNone == countersInf);
}

// ---------------------------------------------------------------------------
// 2. Oracle monotonicity: the returned scalar passes, and every farther
//    recorded station passes too.
// ---------------------------------------------------------------------------
void TestOracleMonotonicity(const std::vector<SplatOracleResult>& results) {
    for (const SplatOracleResult& r : results) {
        CHECK(r.ok);
        if (!r.ok) {
            continue;
        }
        const float oracle = r.scalar.scalar;
        if (std::isfinite(oracle)) {
            CHECK(r.psnrScalar >= kFloorDb);
        }
        for (const SplatStationRecord& rec : r.stations) {
            if (rec.z > oracle) {
                CHECK(rec.psnrDb >= kFloorDb);
            }
        }
    }
}

// ---------------------------------------------------------------------------
// 3. Grid contains scalar: the grid never removes fewer keys or splats.
// ---------------------------------------------------------------------------
void TestGridContainsScalar(const std::vector<SplatOracleResult>& results) {
    for (const SplatOracleResult& r : results) {
        CHECK(r.ok);
        if (!r.ok) {
            continue;
        }
        CHECK(r.atGrid.tileKeys <= r.atScalar.tileKeys);
        CHECK(r.atGrid.splatsAfterCutoff <= r.atScalar.splatsAfterCutoff);
        CHECK(r.psnrGrid >= kFloorDb);
        // Every cell is at or nearer than the scalar, which is what makes the
        // max-over-covered-cells rule keep the grid a superset of the scalar.
        for (const float cell : r.grid.grid) {
            CHECK(cell <= r.scalar.scalar);
        }
    }
}

// ---------------------------------------------------------------------------
// 4. Determinism: a second run on the same view is identical.
// ---------------------------------------------------------------------------
void TestDeterminism(const Fixture& f, const SplatOracleResult& first) {
    render::SplatRasterizerRef raster;
    raster.Init(f.cloud.Size(), kRes, kRes, kMaxTileKeys);
    const SplatOracleResult again = FindOracleCutoffs(raster, f.cloud, f.views[0], MakeParams(true));
    CHECK(again.ok);
    CHECK(SameResult(first, again));
}

// ---------------------------------------------------------------------------
// 5. Normalize / Denormalize round trip and edge cases.
// ---------------------------------------------------------------------------
void TestNormalizeRoundTrip() {
    const float zMin = -2.0f;
    const float zMax = 6.0f;
    CHECK(NormalizeCutoff(zMin, zMin, zMax) == 0.0f);
    CHECK(NormalizeCutoff(zMax, zMin, zMax) == 1.0f);
    CHECK(std::abs(NormalizeCutoff(2.0f, zMin, zMax) - 0.5f) < 1e-6f);
    CHECK(NormalizeCutoff(zMin - 10.0f, zMin, zMax) == 0.0f); // clamped low
    CHECK(NormalizeCutoff(zMax + 10.0f, zMin, zMax) == 1.0f); // clamped high
    CHECK(NormalizeCutoff(kInf, zMin, zMax) == 1.0f);

    CHECK(BitsEqual(DenormalizeCutoff(0.0f, zMin, zMax), zMin));
    CHECK(std::abs(DenormalizeCutoff(0.5f, zMin, zMax) - 2.0f) < 1e-6f);
    CHECK(DenormalizeCutoff(1.0f, zMin, zMax) == kInf);   // no cut
    CHECK(DenormalizeCutoff(1.5f, zMin, zMax) == kInf);   // no cut

    for (const float t : { 0.0f, 0.1f, 0.37f, 0.5f, 0.99f }) {
        const float back = NormalizeCutoff(DenormalizeCutoff(t, zMin, zMax), zMin, zMax);
        CHECK(std::abs(back - t) < 1e-6f);
    }
    for (const float z : { -1.5f, 0.0f, 3.25f, 5.9f }) {
        const float back = DenormalizeCutoff(NormalizeCutoff(z, zMin, zMax), zMin, zMax);
        CHECK(std::abs(back - z) < 1e-4f);
    }
}

// The replayed cutoff must never fall below the z that normalised to t, so a
// stored z is never replayed as a cut that drops its own splat.
void TestDenormalizeConservative() {
    std::mt19937 rng(20261016u);
    const float ranges[][2] = { { -2.0f, 6.0f }, { 0.0f, 0.125f }, { -0.5f, 0.5f }, { 3.0f, 3.001f } };
    for (const auto& range : ranges) {
        const float zMin = range[0];
        const float zMax = range[1];
        std::uniform_real_distribution<float> dist(zMin, zMax);
        for (int i = 0; i < 10000; ++i) {
            const float z = dist(rng);
            const float t = NormalizeCutoff(z, zMin, zMax);
            CHECK(DenormalizeCutoff(t, zMin, zMax) >= z);
        }
    }
}

void TestNormalizeDegenerate() {
    CHECK(NormalizeCutoff(0.3f, 1.0f, 1.0f) == 1.0f); // zMax == zMin
    CHECK(NormalizeCutoff(0.3f, 2.0f, 1.0f) == 1.0f); // zMax < zMin
    CHECK(DenormalizeCutoff(0.5f, 1.0f, 1.0f) == kInf);
    CHECK(DenormalizeCutoff(0.5f, 2.0f, 1.0f) == kInf);
    CHECK(DenormalizeCutoff(0.0f, 2.0f, 1.0f) == kInf);
}

// ---------------------------------------------------------------------------
// 6. Headroom sanity (report only, never fails).
// ---------------------------------------------------------------------------
void ReportHeadroom(const std::vector<SplatOracleResult>& results) {
    double scalarSum = 0.0;
    double gridSum = 0.0;
    int counted = 0;
    for (const SplatOracleResult& r : results) {
        if (!r.ok || r.full.tileKeys == 0) {
            continue;
        }
        const double full = static_cast<double>(r.full.tileKeys);
        scalarSum += 1.0 - static_cast<double>(r.atScalar.tileKeys) / full;
        gridSum += 1.0 - static_cast<double>(r.atGrid.tileKeys) / full;
        ++counted;
    }
    if (counted == 0) {
        std::printf("headroom: no views with tile keys to report\n");
        return;
    }
    std::printf("headroom (mean tile-key fraction removed over %d views): scalar %.3f, grid %.3f\n",
                counted, scalarSum / counted, gridSum / counted);
}

} // namespace

int main() {
    Fixture fixture;
    if (!BuildFixture(fixture)) {
        std::printf("SKIP: canonical bunny asset not found (%s)\n", render::kBunnyAssetRelativePath);
        return 0;
    }
    std::printf("splats=%zu radius=%.4f views=%zu res=%d stations=%d\n", fixture.cloud.Size(),
                static_cast<double>(fixture.radius), fixture.views.size(), kRes, kStations);

    TestCutoffSafety(fixture);

    render::SplatRasterizerRef raster;
    raster.Init(fixture.cloud.Size(), kRes, kRes, kMaxTileKeys);
    std::vector<SplatOracleResult> results;
    for (const render::SplatView& view : fixture.views) {
        results.push_back(FindOracleCutoffs(raster, fixture.cloud, view, MakeParams(true)));
    }

    TestOracleMonotonicity(results);
    TestGridContainsScalar(results);
    TestDeterminism(fixture, results.front());
    TestNormalizeRoundTrip();
    TestDenormalizeConservative();
    TestNormalizeDegenerate();
    ReportHeadroom(results);
    int gridFallbacks = 0;
    for (const SplatOracleResult& r : results) {
        gridFallbacks += r.gridFellBackToScalar ? 1 : 0;
    }
    std::printf("grid fallbacks to scalar: %d\n", gridFallbacks);

    std::printf("%d/%d checks passed\n", g_checks - g_failures, g_checks);
    return g_failures == 0 ? 0 : 1;
}

// Tests for tools/bench/pca_baseline_core.hpp (backlog `baseline-rows`).
// Synthetic data only: the row's statistics against HeadroomAudit's own, and the
// plane's two defining properties.

#include "pca_baseline_core.hpp"

#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/HeadroomAudit.hpp"

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <limits>
#include <vector>

using namespace nosp::spatial;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                 \
    do {                                                                            \
        ++g_checks;                                                                 \
        if (!(cond)) {                                                              \
            ++g_failures;                                                           \
            std::printf("  FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);           \
        }                                                                           \
    } while (false)

float Rand(std::uint32_t& s) {
    s = s * 1664525u + 1013904223u;
    return static_cast<float>(s >> 8) / 16777216.0f;
}

} // namespace

int main() {
    // The row's statistics equal the audit's for the same ratios.
    {
        std::uint32_t s = 7u;
        std::vector<DatasetRecord> recs(101);
        for (DatasetRecord& r : recs) {
            r.sahCost = 100.0f;
            r.costVector[5] = 90.0f + 20.0f * Rand(s);
        }
        recs[3].costVector[5] = std::numeric_limits<float>::infinity();
        std::vector<double> ratios;
        for (const DatasetRecord& r : recs) ratios.push_back(double(r.costVector[5]) / double(r.sahCost));
        const RatioStats ours = nosp::bench::SummarizeRatios(ratios);
        const RatioStats theirs = CellRatioStats(recs, 5u);
        CHECK(ours.n == theirs.n);
        CHECK(ours.nonFinite == theirs.nonFinite);
        CHECK(std::fabs(ours.mean - theirs.mean) < 1e-12);
        CHECK(std::fabs(ours.median - theirs.median) < 1e-12);
        CHECK(std::fabs(ours.p10 - theirs.p10) < 1e-12);
        CHECK(std::fabs(ours.p90 - theirs.p90) < 1e-12);
        CHECK(std::fabs(ours.beatsSahPct - theirs.beatsSahPct) < 1e-12);
        CHECK(std::fabs(ours.beatsSahBy1PctPct - theirs.beatsSahBy1PctPct) < 1e-12);
    }

    // A rod along (1, 1, 0): the plane's normal follows it and it halves the centroids.
    {
        std::uint32_t s = 11u;
        std::vector<Triangle> rod;
        for (int i = 0; i < 1001; ++i) {
            const float u = (Rand(s) - 0.5f) * 10.0f;
            const Vector3 c{ u + (Rand(s) - 0.5f) * 0.1f, u + (Rand(s) - 0.5f) * 0.1f, (Rand(s) - 0.5f) * 0.1f };
            rod.push_back(Triangle{ c, Vector3{ c.x + 0.01f, c.y, c.z }, Vector3{ c.x, c.y + 0.01f, c.z } });
        }
        SplitPlane plane{};
        CHECK(nosp::bench::PcaMedianPlane(rod, plane));
        const float along = (plane.normal.x + plane.normal.y) / std::sqrt(2.0f);
        CHECK(std::fabs(along) > 0.999f);
        int above = 0;
        for (const Triangle& t : rod) {
            const Vector3 c{ (t.v0.x + t.v1.x + t.v2.x) / 3.0f, (t.v0.y + t.v1.y + t.v2.y) / 3.0f, (t.v0.z + t.v1.z + t.v2.z) / 3.0f };
            if (plane.SignedDistance(c) > 0.0f) ++above;
        }
        CHECK(above >= 495 && above <= 505);
    }

    // No geometry: no plane, and no invented row.
    {
        SplitPlane plane{};
        CHECK(!nosp::bench::PcaMedianPlane({}, plane));
        const RatioStats none = nosp::bench::SummarizeRatios({});
        CHECK(none.n == 0u);
    }

    std::printf("pca_baseline_row: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}

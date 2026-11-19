// Tests for tools/bench/occ_axis_core.hpp (backlog `view-aligned-occlusion-measurement`).
// Hand-built per-triangle statistics, so the expected S_ff and P are known exactly.

#include "occ_axis_core.hpp"

#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <vector>

using namespace nosp::spatial;
using nosp::bench::BestWorldAxis;
using nosp::bench::kWorldDirections;
using nosp::bench::WorldAxisCuts;
using nosp::bench::WorldAxisKey;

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

Triangle TriAt(float x, float y, float z) {
    return Triangle{ Vector3{ x - 0.1f, y, z }, Vector3{ x + 0.1f, y, z }, Vector3{ x, y, z } };
}

} // namespace

int main() {
    // Ten triangles in a row along Z. A camera on +Z looks down -Z, so depth runs against
    // +Z. The nearest four own every pixel; the far six are hidden but front-facing.
    constexpr std::size_t kCount = 10u;
    std::vector<Triangle> tris;
    std::vector<TriangleViewStats> stats(kCount);
    constexpr float kCamZ = 20.0f;
    for (std::size_t i = 0; i < kCount; ++i) {
        const float z = static_cast<float>(i);
        tris.push_back(TriAt(0.0f, 0.0f, z));
        stats[i].centroidDepth = kCamZ - z;
        stats[i].area = 1.0f;
        stats[i].pixels = i >= 6u ? 25u : 0u;
        stats[i].frustumSurvivor = true;
        stats[i].frontFacing = true;
    }

    // Keys read the right coordinate with the right sign.
    CHECK(WorldAxisKey(TriAt(3.0f, 0.0f, 0.0f), 0u) == 3.0f);
    CHECK(WorldAxisKey(TriAt(3.0f, 0.0f, 0.0f), 1u) == -3.0f);
    CHECK(WorldAxisKey(TriAt(0.0f, 4.0f, 0.0f), 2u) == 4.0f);
    CHECK(WorldAxisKey(TriAt(0.0f, 0.0f, 5.0f), 5u) == -5.0f);

    std::vector<float> keys(kCount);
    std::vector<std::uint32_t> scratch(kCount);
    const float budget = 0.0025f;

    const KeyCut depth = OcclusionSplitOracle::ExactDepthCut(stats, budget, keys, scratch);
    const auto axes = WorldAxisCuts(tris, stats, budget, keys, scratch);

    // Looking straight down Z, the +Z cut orders triangles as the camera does: both cuts
    // keep the four that own pixels and skip the hidden six, losing nothing.
    CHECK(depth.feasible);
    CHECK(std::fabs(depth.score.skipped - 0.6f) < 1e-6f);
    CHECK(depth.score.pixelLoss == 0.0f);
    CHECK(axes[4].feasible);
    CHECK(axes[4].score.skipped == depth.score.skipped);
    CHECK(axes[4].score.pixelLoss == depth.score.pixelLoss);

    // -Z keeps the wrong end first, so it cannot skip anything within budget.
    CHECK(axes[5].score.skipped == 0.0f || !axes[5].feasible);

    // X and Y do not separate this row, since all keys tie: no cut can split them.
    CHECK(axes[0].score.skipped == 0.0f || !axes[0].feasible);

    // The picker takes the largest feasible S_ff.
    CHECK(BestWorldAxis(axes) == 4u);

    // Nothing feasible: the picker says so instead of inventing an axis.
    std::array<KeyCut, kWorldDirections> none{};
    CHECK(BestWorldAxis(none) == kWorldDirections);

    // A direction that disagrees with the camera loses to the view-aligned cut. Same
    // pixels, but the row now runs along X and the view still looks down Z, with pixels
    // owned at scattered X, so an X cut has to keep everything to stay within budget.
    {
        std::vector<Triangle> row;
        std::vector<TriangleViewStats> s(kCount);
        for (std::size_t i = 0; i < kCount; ++i) {
            row.push_back(TriAt(static_cast<float>((i * 7u) % kCount), 0.0f, 0.0f));
            s[i] = stats[i];
        }
        const KeyCut d = OcclusionSplitOracle::ExactDepthCut(s, budget, keys, scratch);
        const auto a = WorldAxisCuts(row, s, budget, keys, scratch);
        const std::size_t best = BestWorldAxis(a);
        const float bestS = best < kWorldDirections ? a[best].score.skipped : 0.0f;
        CHECK(d.score.skipped > bestS);
    }

    std::printf("occ_axis_compare: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}

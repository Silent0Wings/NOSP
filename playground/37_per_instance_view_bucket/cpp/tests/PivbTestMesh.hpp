#pragma once
// Per-Instance View Bucket (idea 37): shared test fixtures. Tests only; nothing here reaches a flow or a report.
#include "nosp/pivb/SharedBucket.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/StructureExporters.hpp"

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <vector>

namespace nosp::pivb::testing {

/// An off-centre, lumpy, closed sphere: (stacks - 1) * slices * 2 triangles, the pole rings as single fans.
inline std::vector<spatial::Triangle> MakeLumpySphere(std::uint32_t stacks = 12, std::uint32_t slices = 16,
                                                      Vector3 offset = {0.3f, -0.2f, 0.1f}) {
    constexpr float kPi = 3.14159265358979f;
    const auto point = [&](std::uint32_t i, std::uint32_t j) {
        const float theta = kPi * float(i) / float(stacks);
        const float phi = 2.0f * kPi * float(j % slices) / float(slices);
        const float r = 1.0f + 0.25f * std::sin(3.0f * theta) * std::cos(2.0f * phi);
        return Vector3{offset.x + r * std::sin(theta) * std::cos(phi), offset.y + 1.4f * r * std::cos(theta),
                       offset.z + 0.7f * r * std::sin(theta) * std::sin(phi)};
    };
    std::vector<spatial::Triangle> tris;
    for (std::uint32_t i = 0; i < stacks; ++i) {
        for (std::uint32_t j = 0; j < slices; ++j) {
            const Vector3 a = point(i, j), b = point(i, j + 1), c = point(i + 1, j), d = point(i + 1, j + 1);
            if (i != 0) tris.push_back({a, b, c});
            if (i + 1 != stacks) tris.push_back({b, d, c});
        }
    }
    return tris;
}

/// A small, fast search: idea 34's smoke candidates, a 16-ray-per-axis grid and few table directions.
inline BucketBuildConfig SmallBuildConfig() {
    BucketBuildConfig cfg;
    cfg.gridM = 16;
    cfg.viewDirections = 8;
    cfg.relaxSteps = 10;
    cfg.search = QuickSearchSpace();
    cfg.searchName = "quick";
    cfg.meshSha256 = "test";
    cfg.parityRayStride = 4;
    return cfg;
}

/// Only the local data and the static tree: for the two-level tests that do not need the search.
inline bool MakeStaticOnlyBucket(std::span<const spatial::Triangle> tris, SharedBucket& b) {
    b = SharedBucket{};
    b.localTris.assign(tris.begin(), tris.end());
    spatial::ComputeTriangleBounds(tris, b.localTriBoxes);
    constexpr float inf = 1e30f;
    b.localBounds = BoundingBox{{inf, inf, inf}, {-inf, -inf, -inf}};
    for (const BoundingBox& t : b.localTriBoxes) {
        b.localBounds.min = Vector3Min(b.localBounds.min, t.min);
        b.localBounds.max = Vector3Max(b.localBounds.max, t.max);
    }
    b.localCentre = Vector3Scale(Vector3Add(b.localBounds.min, b.localBounds.max), 0.5f);
    b.axes = MakeDodecahedronAxes();
    spatial::BuildArena arena;
    spatial::FlatBVH flat;
    spatial::SplitConstrainedBuilder::BuildDefaultSAH(tris, spatial::BuildConfig{}, arena, flat);
    return spatial::ExportFlatBvh(flat, b.staticTree).ok();
}

} // namespace nosp::pivb::testing

#define PIVB_TEST_PREAMBLE                                                                          \
    static int g_checks = 0, g_fail = 0;
#define CHECK(c)                                                                                    \
    do {                                                                                            \
        ++g_checks;                                                                                 \
        if (!(c)) { ++g_fail; std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); }   \
    } while (0)

// k-means Bucket Gate (idea 35), Stage 3 Item 1: kbg_gate_features.
#include "nosp/dsb/SceneDescriptor.hpp"
#include "nosp/kbg/GateFeatures.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"

#include <cmath>
#include <cstdio>
#include <vector>

using namespace nosp;
using namespace nosp::dsb;
using namespace nosp::kbg;

namespace {

int g_checks = 0, g_fail = 0;
#define CHECK(c)                                                                                \
    do {                                                                                        \
        ++g_checks;                                                                             \
        if (!(c)) { ++g_fail; std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } \
    } while (0)

// Axis-aligned box [0,sx]x[0,sy]x[0,sz], 12 outward-wound triangles (same construction as idea 34's test).
void AddQuad(std::vector<spatial::Triangle>& t, Vector3 a, Vector3 b, Vector3 c, Vector3 d) {
    t.push_back({a, b, c});
    t.push_back({a, c, d});
}

DsbScene BoxScene(float sx, float sy, float sz) {
    DsbScene s;
    const Vector3 p000{0, 0, 0}, p100{sx, 0, 0}, p110{sx, sy, 0}, p010{0, sy, 0};
    const Vector3 p001{0, 0, sz}, p101{sx, 0, sz}, p111{sx, sy, sz}, p011{0, sy, sz};
    AddQuad(s.tris, p100, p110, p111, p101);   // +X
    AddQuad(s.tris, p000, p001, p011, p010);   // -X
    AddQuad(s.tris, p010, p011, p111, p110);   // +Y
    AddQuad(s.tris, p000, p100, p101, p001);   // -Y
    AddQuad(s.tris, p001, p101, p111, p011);   // +Z
    AddQuad(s.tris, p000, p010, p110, p100);   // -Z
    s.instanceBounds.push_back(BoundingBox{{0, 0, 0}, {sx, sy, sz}});
    s.triInstance.assign(s.tris.size(), 0);
    s.bounds = s.instanceBounds[0];
    return s;
}

spatial::FlatBVH Tree(const DsbScene& s) {
    spatial::BuildConfig cfg{};
    spatial::BuildArena arena;
    return spatial::SplitConstrainedBuilder::BuildDefaultSAH(s.tris, cfg, arena);
}

} // namespace

int main() {
    // Feature indices against a hand-built descriptor: slot i holds i + 0.25 for i < 24 and 1000 + i for the
    // dropped reserved and one-hot slots 24..34, so any leak of those slots would show as a value >= 500.
    {
        SceneDescriptor d{};
        for (std::size_t i = 0; i < d.size(); ++i) d[i] = static_cast<float>(i) + 0.25f;
        for (std::size_t i = 24; i < 35; ++i) d[i] = 1000.0f + static_cast<float>(i);

        const GateFeatures f = ExtractFeatures(d);
        CHECK(f.size() == 24);
        for (std::size_t i = 0; i < kGateFeatureDims; ++i) CHECK(f[i] == static_cast<double>(d[i]));
        for (double v : f) CHECK(v < 500.0);

        SceneDescriptor e = d;
        for (std::size_t i = 24; i < 35; ++i) e[i] = -7.0f;
        CHECK(ExtractFeatures(e) == f);
    }

    // Scaler on known values: dim 0 {1,3} -> mean 2, std 1; dim 1 {0,6} -> mean 3, std 3; dim 2 constant 5.
    {
        std::vector<GateFeatures> rows(2);
        rows[0][0] = 1.0; rows[1][0] = 3.0;
        rows[0][1] = 0.0; rows[1][1] = 6.0;
        rows[0][2] = 5.0; rows[1][2] = 5.0;

        const FeatureScaler s = FitScaler(rows);
        CHECK(std::fabs(s.mean[0] - 2.0) < 1e-12);
        CHECK(std::fabs(s.invStd[0] - 1.0) < 1e-12);
        CHECK(std::fabs(s.mean[1] - 3.0) < 1e-12);
        CHECK(std::fabs(s.invStd[1] - 1.0 / 3.0) < 1e-12);
        CHECK(std::fabs(s.mean[2] - 5.0) < 1e-12);
        CHECK(s.invStd[2] == 0.0);
        CHECK(s.invStd[5] == 0.0);   // all-zero dimension is also zero-variance

        GateFeatures f0 = rows[0];
        GateFeatures f1 = rows[1];
        s.Apply(f0);
        s.Apply(f1);
        CHECK(std::fabs(f0[0] + 1.0) < 1e-12);
        CHECK(std::fabs(f1[0] - 1.0) < 1e-12);
        CHECK(std::fabs(f0[1] + 1.0) < 1e-12);
        CHECK(std::fabs(f1[1] - 1.0) < 1e-12);

        // A zero-variance dimension contributes 0 after Apply, whatever the raw value.
        CHECK(f0[2] == 0.0 && f1[2] == 0.0);
        GateFeatures g{};
        g[2] = 123.0;
        s.Apply(g);
        CHECK(g[2] == 0.0);
    }

    // Empty input: all zeros.
    {
        const FeatureScaler e = FitScaler(std::span<const GateFeatures>{});
        CHECK(e.mean[0] == 0.0 && e.invStd[0] == 0.0);
        CHECK(e.mean[kGateFeatureDims - 1] == 0.0 && e.invStd[kGateFeatureDims - 1] == 0.0);
    }

    // Real scene: reserved slots 24..28 of dsb::ComputeSceneDescriptor are 0 for every face, and the features are
    // the descriptor's own 0..23.
    {
        const DsbScene box = BoxScene(1, 2, 3);
        const spatial::FlatBVH tree = Tree(box);
        for (std::uint8_t face = 0; face < 6; ++face) {
            SceneDescriptor d{};
            std::string err;
            CHECK(ComputeSceneDescriptor(box, tree, face, d, err));
            for (std::size_t k = 24; k <= 28; ++k) CHECK(d[k] == 0.0f);
            const GateFeatures f = ExtractFeatures(d);
            for (std::size_t i = 0; i < kGateFeatureDims; ++i) CHECK(f[i] == static_cast<double>(d[i]));
        }
    }

    if (g_fail) {
        std::printf("test_gate_features: %d of %d checks FAILED\n", g_fail, g_checks);
        return 1;
    }
    std::printf("test_gate_features: all %d checks passed\n", g_checks);
    return 0;
}

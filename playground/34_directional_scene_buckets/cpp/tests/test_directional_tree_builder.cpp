// Idea 34 Stage 3 Item 1: dsb_directional_tree_builder tests.
#include "nosp/dsb/DirectionalBuildParams.hpp"
#include "nosp/dsb/DirectionalTreeBuilder.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/spatial/CountedFrustumQuery.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/StructureExporters.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <vector>

using namespace nosp;
using namespace nosp::dsb;

namespace {
int g_fails = 0;
#define CHECK(c) do { if (!(c)) { std::printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #c); ++g_fails; } } while (0)

struct Lcg {
    std::uint64_t s;
    float next() {
        s = s * 6364136223846793005ull + 1442695040888963407ull;
        return float((s >> 40) & 0xFFFFFF) / float(0x1000000);
    }
};

std::vector<spatial::Triangle> MakeMesh(std::size_t n, std::uint64_t seed) {
    Lcg r{seed};
    std::vector<spatial::Triangle> t;
    for (std::size_t i = 0; i < n; ++i) {
        const Vector3 c{r.next() * 10.f - 5.f, r.next() * 10.f - 5.f, r.next() * 10.f - 5.f};
        auto o = [&] { return Vector3{(r.next() - .5f) * .6f, (r.next() - .5f) * .6f, (r.next() - .5f) * .6f}; };
        const Vector3 a = o(), b = o(), d = o();
        t.push_back({{c.x + a.x, c.y + a.y, c.z + a.z}, {c.x + b.x, c.y + b.y, c.z + b.z},
                     {c.x + d.x, c.y + d.y, c.z + d.z}});
    }
    return t;
}

std::vector<Ray> MakeRays(std::size_t n, std::uint64_t seed) {
    Lcg r{seed};
    std::vector<Ray> rays;
    for (std::size_t i = 0; i < n; ++i) {
        Ray ray{};
        ray.position = {-12.f, (r.next() - .5f) * 10.f, (r.next() - .5f) * 10.f};
        Vector3 d{1.f, (r.next() - .5f) * .5f, (r.next() - .5f) * .5f};
        const float l = std::sqrt(d.x * d.x + d.y * d.y + d.z * d.z);
        ray.direction = {d.x / l, d.y / l, d.z / l};
        rays.push_back(ray);
    }
    return rays;
}

bool SameNodes(const spatial::FlatBVH& a, const spatial::FlatBVH& b) {
    if (a.nodes.size() != b.nodes.size() || a.primIndices != b.primIndices) return false;
    return a.nodes.empty() ||
           std::memcmp(a.nodes.data(), b.nodes.data(), a.nodes.size() * sizeof(spatial::BvhNode)) == 0;
}

void CheckOnce(const spatial::FlatBVH& t, std::size_t n) {
    std::vector<int> seen(n, 0);
    for (auto i : t.primIndices) {
        CHECK(i < n);
        if (i < n) ++seen[i];
    }
    CHECK(t.primIndices.size() == n);
    for (int s : seen) CHECK(s == 1);
}

void CheckParity(const spatial::FlatBVH& t, std::span<const spatial::Triangle> tris, std::span<const Ray> rays) {
    for (std::size_t i = 0; i < rays.size(); i += 3) {
        const spatial::RayHit h = spatial::TraverseRay<false>(t, tris, rays[i], nullptr);
        float best = -1.f;
        for (const auto& tr : tris) {
            const float v = spatial::detail::TriIntersect(tr, rays[i]);
            if (v >= 0.f && (best < 0.f || v < best)) best = v;
        }
        CHECK(h.t == best);
    }
}

void TestSahAlpha0() {
    const auto tris = MakeMesh(700, 1);
    const auto rays = MakeRays(300, 2);
    const spatial::BuildConfig base;   // leaf 4
    spatial::BuildArena arena, arena2;
    spatial::FlatBVH got, ref;
    std::string err;
    const DirectionalBuildParams p;    // Sah, alpha 0, leaf idx 1 (= 4)
    CHECK(DirectionalTreeBuilder::Build(tris, rays, p, base, arena, got, err));
    spatial::SplitConstrainedBuilder::BuildDefaultSAH(tris, base, arena2, ref);
    CHECK(SameNodes(got, ref));
    CHECK(!got.nodes.empty());
    spatial::FlatBVH noRays;   // alpha 0 is ray independent
    CHECK(DirectionalTreeBuilder::Build(tris, {}, p, base, arena, noRays, err));
    CHECK(SameNodes(noRays, ref));
}

void TestForcedRoot() {
    const auto tris = MakeMesh(900, 3);
    const auto rays = MakeRays(400, 4);
    const spatial::BuildConfig base;
    spatial::BuildArena arena;
    std::vector<BoundingBox> bb;
    spatial::ComputeTriangleBounds(tris, bb);
    BoundingBox tight{{1e9f, 1e9f, 1e9f}, {-1e9f, -1e9f, -1e9f}};
    for (auto& b : bb) {
        tight.min = {std::min(tight.min.x, b.min.x), std::min(tight.min.y, b.min.y), std::min(tight.min.z, b.min.z)};
        tight.max = {std::max(tight.max.x, b.max.x), std::max(tight.max.y, b.max.y), std::max(tight.max.z, b.max.z)};
    }
    for (RootMode m : {RootMode::ForceX, RootMode::ForceY, RootMode::ForceZ}) {
        for (float t : {0.3f, 0.5f, 0.7f}) {
            for (std::uint8_t a : {std::uint8_t{0}, std::uint8_t{2}, std::uint8_t{4}}) {
                const DirectionalBuildParams p{m, t, a, 1};
                spatial::FlatBVH out;
                std::string err;
                DirectionalBuildStats st;
                CHECK(DirectionalTreeBuilder::Build(tris, rays, p, base, arena, out, err, &st));
                CHECK(!st.forcedRootRefused);
                CHECK(st.leftTris + st.rightTris == tris.size());
                CHECK(spatial::HasUsableRoot(out));
                CHECK(out.nodes[0].axis == int(m) - 1);
                CHECK(out.nodes[0].leftOrFirst == 1);
                CheckOnce(out, tris.size());
                spatial::CountedTree ct;
                CHECK(spatial::ExportFlatBvh(out, ct).ok());
                CHECK(spatial::ValidateCountedTree(ct, tris.size()));
                CheckParity(out, tris, rays);
                // Root plane respected: the left subtree's prims are exactly the h < 0 triangles.
                const spatial::SplitPlane pl = RootPlane(p, tight);
                std::size_t lower = 0;
                for (auto& tr : tris) lower += (pl.SignedDistance(tr.v0) + pl.SignedDistance(tr.v1) +
                                                    pl.SignedDistance(tr.v2)) /* centroid h * 3 */ < 0.f;
                CHECK(lower == st.leftTris);
                for (std::size_t i = 0; i < st.leftTris; ++i) {
                    const auto& tr = tris[out.primIndices[i]];
                    CHECK(pl.SignedDistance(tr.v0) + pl.SignedDistance(tr.v1) + pl.SignedDistance(tr.v2) < 0.f);
                }
            }
        }
    }
}

void TestGuardRefusal() {
    const auto tris = MakeMesh(400, 5);
    const auto rays = MakeRays(50, 6);
    // Collapse nearly everything to x ~ -5; keep 8 anchors at x = 5 so the box still spans [-5, 5].
    std::vector<spatial::Triangle> skew = tris;
    for (std::size_t i = 0; i < skew.size(); ++i) {
        const bool anchor = (i % 50 == 0);
        for (Vector3* v : {&skew[i].v0, &skew[i].v1, &skew[i].v2}) v->x = anchor ? 5.f : -5.f + 0.01f * (v->x + 5.f);
    }
    spatial::BuildArena arena;
    spatial::FlatBVH out;
    std::string err;
    DirectionalBuildStats st;
    const DirectionalBuildParams p{RootMode::ForceX, 0.9f, 0, 1};
    CHECK(!DirectionalTreeBuilder::Build(skew, rays, p, spatial::BuildConfig{}, arena, out, err, &st));
    CHECK(st.forcedRootRefused);
    CHECK(out.nodes.empty());
    CHECK(!err.empty());
    const DirectionalBuildParams q{RootMode::ForceX, 0.5f, 0, 1};   // balanced cloud, accepted
    CHECK(DirectionalTreeBuilder::Build(tris, rays, q, spatial::BuildConfig{}, arena, out, err, &st));
    CHECK(!st.forcedRootRefused);
}

void TestPathAlphaLeafAndDeterminism() {
    const auto tris = MakeMesh(600, 7);
    const auto rays = MakeRays(300, 8);
    spatial::BuildArena arena;
    for (std::uint8_t a = 0; a < 5; ++a) {
        for (std::uint8_t l = 0; l < 3; ++l) {
            const DirectionalBuildParams p{RootMode::Sah, 0.5f, a, l};
            spatial::FlatBVH out;
            std::string err;
            CHECK(DirectionalTreeBuilder::Build(tris, rays, p, spatial::BuildConfig{}, arena, out, err));
            CheckOnce(out, tris.size());
            CheckParity(out, tris, rays);
        }
    }
    const DirectionalBuildParams p{RootMode::ForceY, 0.4f, 3, 2};
    spatial::FlatBVH a, b;
    std::string err;
    CHECK(DirectionalTreeBuilder::Build(tris, rays, p, spatial::BuildConfig{}, arena, a, err));
    CHECK(DirectionalTreeBuilder::Build(tris, rays, p, spatial::BuildConfig{}, arena, b, err));
    CHECK(SameNodes(a, b));
    // Bad indices are refused, not clamped.
    const DirectionalBuildParams bad{RootMode::Sah, 0.5f, 9, 1};
    CHECK(!DirectionalTreeBuilder::Build(tris, rays, bad, spatial::BuildConfig{}, arena, a, err));
}

void TestCulledSetParity() {
    const auto tris = MakeMesh(800, 9);
    const auto rays = MakeRays(100, 10);
    spatial::BuildArena arena;
    const DirectionalBuildParams p{RootMode::ForceZ, 0.5f, 2, 1};
    spatial::FlatBVH tree;
    std::string err;
    CHECK(DirectionalTreeBuilder::Build(tris, rays, p, spatial::BuildConfig{}, arena, tree, err));
    spatial::CountedTree ct;
    CHECK(spatial::ExportFlatBvh(tree, ct).ok());
    std::vector<BoundingBox> boxes;
    spatial::ComputeTriangleBounds(tris, boxes);
    spatial::BruteForceIndex bf;
    bf.Build(boxes);
    spatial::CullScratch cs;
    cs.Reserve(ct, boxes.size());
    std::vector<std::uint32_t> vis(boxes.size());
    int nonEmpty = 0;
    for (int k = 0; k < 12; ++k) {
        Camera3D cam{};
        const float ang = 0.5f * float(k);
        cam.position = {18.f * std::cos(ang), 3.f * float(k % 4) - 4.f, 18.f * std::sin(ang)};
        cam.target = {0, 0, 0};
        cam.up = {0, 1, 0};
        cam.fovy = 50.f;
        cam.projection = CAMERA_PERSPECTIVE;
        const math::Frustum f = render::MakeFrustumFromCamera(cam, 1.0f, 0.1f, 60.f);
        std::uint32_t n = 0;
        spatial::QueryCountedTree<true>(ct, boxes, f, cs, vis, n);
        std::vector<std::size_t> want;
        bf.Query(f, want);
        std::sort(want.begin(), want.end());
        CHECK(want.size() == n);
        for (std::size_t i = 0; i < want.size() && i < n; ++i) CHECK(want[i] == vis[i]);
        if (n > 0) ++nonEmpty;
    }
    CHECK(nonEmpty > 0);
}
} // namespace

int main() {
    TestSahAlpha0();
    TestForcedRoot();
    TestGuardRefusal();
    TestPathAlphaLeafAndDeterminism();
    TestCulledSetParity();
    std::printf(g_fails ? "directional_tree_builder: %d FAILURES\n" : "directional_tree_builder: OK\n", g_fails);
    return g_fails ? 1 : 0;
}

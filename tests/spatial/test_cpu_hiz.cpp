// test_cpu_hiz — CpuHiZ conservative occlusion test (plan_svm_curved_occlusion_split.md
// Stage 3 Item 11).
//
// The load-bearing property: MayBeVisible NEVER rejects a box that owns a visible
// pixel in the exact full-mesh ID buffer, when the pyramid is built from any
// subset of the mesh (the pass-1 occluders). Checked at cluster AND triangle
// granularity on the bunny, dragon_res4 and a synthetic stacked-plates scene,
// 64 orbit poses each, against a test-local exact reference raster (pixel-centre
// sampling, depth = exact ray/plane distance along forward, ties -> smaller id).
// The reference is local on purpose: this suite pins CpuHiZ's own pixel and depth
// convention independently of the VisibilityIdBuffer implementation.

#include "nosp/spatial/CpuHiZ.hpp"
#include "nosp/spatial/ViewpointMetricProfiler.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/TraversalKernel.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/MeshAsset.hpp"

#include "../NoAllocTestHarness.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <limits>
#include <numeric>
#include <string>
#include <vector>

using namespace nosp;
using namespace nosp::spatial;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                     \
    do {                                                                                \
        ++g_checks;                                                                     \
        if (!(cond)) {                                                                  \
            ++g_failures;                                                               \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);        \
        }                                                                               \
    } while (0)

constexpr float kInf = std::numeric_limits<float>::infinity();
constexpr std::uint32_t kNone = 0xFFFFFFFFu;

double Dot(Vector3 a, Vector3 b) { return double(a.x) * b.x + double(a.y) * b.y + double(a.z) * b.z; }
Vector3 Sub(Vector3 a, Vector3 b) { return { a.x - b.x, a.y - b.y, a.z - b.z }; }

// Exact reference raster with CpuHiZ's convention. Returns the number of included
// triangles that cross the eye plane (unsupported; the poses below must give 0).
std::uint32_t ReferenceRaster(std::span<const Triangle> tris, std::span<const std::uint8_t> include,
                              const ViewFrame& f, std::uint32_t r, bool rowTop,
                              std::vector<std::uint32_t>& ids, std::vector<float>& depth) {
    ids.assign(std::size_t(r) * r, kNone);
    depth.assign(std::size_t(r) * r, kInf);
    std::uint32_t unsupported = 0;
    for (std::uint32_t t = 0; t < tris.size(); ++t) {
        if (!include.empty() && include[t] == 0) continue;
        const Vector3 vs[3] = { tris[t].v0, tris[t].v1, tris[t].v2 };
        double px[3], py[3];
        bool ok = true;
        for (int k = 0; k < 3; ++k) {
            const Vector3 v = Sub(vs[k], f.eye);
            const double z = Dot(v, f.forward);
            if (!(z > f.nearDist)) { ok = false; break; }
            const double sx = Dot(v, f.right) / (z * f.tanHalfH);
            const double sy = Dot(v, f.up) / (z * f.tanHalfV);
            px[k] = (sx + 1.0) * 0.5 * r - 0.5;
            py[k] = rowTop ? (1.0 - sy) * 0.5 * r - 0.5 : (sy + 1.0) * 0.5 * r - 0.5;
        }
        if (!ok) { ++unsupported; continue; }
        const Vector3 e1 = Sub(tris[t].v1, tris[t].v0), e2 = Sub(tris[t].v2, tris[t].v0);
        const Vector3 n{ e1.y * e2.z - e1.z * e2.y, e1.z * e2.x - e1.x * e2.z, e1.x * e2.y - e1.y * e2.x };
        const double nv0 = Dot(n, Sub(tris[t].v0, f.eye));
        const int x0 = std::max(0, int(std::ceil(std::min({ px[0], px[1], px[2] }))));
        const int x1 = std::min(int(r) - 1, int(std::floor(std::max({ px[0], px[1], px[2] }))));
        const int y0 = std::max(0, int(std::ceil(std::min({ py[0], py[1], py[2] }))));
        const int y1 = std::min(int(r) - 1, int(std::floor(std::max({ py[0], py[1], py[2] }))));
        for (int y = y0; y <= y1; ++y) {
            for (int x = x0; x <= x1; ++x) {
                double e[3];
                for (int k = 0; k < 3; ++k) {
                    const int a = k, b = (k + 1) % 3;
                    e[k] = (px[b] - px[a]) * (y - py[a]) - (py[b] - py[a]) * (x - px[a]);
                }
                const bool inside = (e[0] >= 0 && e[1] >= 0 && e[2] >= 0) || (e[0] <= 0 && e[1] <= 0 && e[2] <= 0);
                if (!inside) continue;
                const double sx = 2.0 * (x + 0.5) / r - 1.0;
                const double syRaw = 2.0 * (y + 0.5) / r - 1.0;
                const double sy = rowTop ? -syRaw : syRaw;
                const Vector3 d{ float(f.forward.x + sx * f.tanHalfH * f.right.x + sy * f.tanHalfV * f.up.x),
                                 float(f.forward.y + sx * f.tanHalfH * f.right.y + sy * f.tanHalfV * f.up.y),
                                 float(f.forward.z + sx * f.tanHalfH * f.right.z + sy * f.tanHalfV * f.up.z) };
                const double nd = Dot(n, d);
                if (std::fabs(nd) < 1e-30) continue;
                const double zv = (nv0 / nd) * Dot(d, f.forward); // ray eye + s d, s = n.(v0-eye)/(n.d)
                const std::size_t p = std::size_t(y) * r + std::size_t(x);
                const float z = float(zv);
                if (z < depth[p] || (z == depth[p] && t < ids[p])) {
                    depth[p] = z;
                    ids[p] = t;
                }
            }
        }
    }
    return unsupported;
}

BoundingBox TriBox(const Triangle& t) {
    return { { std::min({ t.v0.x, t.v1.x, t.v2.x }), std::min({ t.v0.y, t.v1.y, t.v2.y }), std::min({ t.v0.z, t.v1.z, t.v2.z }) },
             { std::max({ t.v0.x, t.v1.x, t.v2.x }), std::max({ t.v0.y, t.v1.y, t.v2.y }), std::max({ t.v0.z, t.v1.z, t.v2.z }) } };
}

BoundingBox Union(BoundingBox a, const BoundingBox& b) {
    a.min = { std::min(a.min.x, b.min.x), std::min(a.min.y, b.min.y), std::min(a.min.z, b.min.z) };
    a.max = { std::max(a.max.x, b.max.x), std::max(a.max.y, b.max.y), std::max(a.max.z, b.max.z) };
    return a;
}

ViewFrame FrameFor(const Camera3D& cam, float nearDist, float farDist) {
    const Frustum fr = render::MakeFrustumFromCamera(cam, 1.0f, nearDist, farDist);
    ViewFrame f;
    const bool ok = ViewpointMetricProfiler::RecoverViewFrame(fr, f);
    CHECK(ok);
    return f;
}

// --------------------------------------------------------------------------
// Hand-built scenes with known answers.
// --------------------------------------------------------------------------
void TestHandBuilt() {
    Camera3D cam{};
    cam.position = { 0, 0, 0 };
    cam.target = { 0, 0, -1 };
    cam.up = { 0, 1, 0 };
    cam.fovy = 60.0f;
    cam.projection = CAMERA_PERSPECTIVE;
    const ViewFrame f = FrameFor(cam, 0.1f, 100.0f);
    const std::uint32_t r = 32;

    CHECK(CpuHiZ::LevelCount(1) == 1 && CpuHiZ::RequiredFloats(1) == 1);
    CHECK(CpuHiZ::LevelCount(5) == 4 && CpuHiZ::RequiredFloats(5) == 25 + 9 + 4 + 1);
    CHECK(CpuHiZ::LevelCount(32) == 6);

    // Full-screen wall at view depth 5 (a quad far wider than the frustum).
    const std::vector<Triangle> wall = { { { -50, -50, -5 }, { 50, -50, -5 }, { 50, 50, -5 } },
                                         { { -50, -50, -5 }, { 50, 50, -5 }, { -50, 50, -5 } } };
    std::vector<std::uint32_t> ids;
    std::vector<float> depth;
    CHECK(ReferenceRaster(wall, {}, f, r, true, ids, depth) == 0);
    CHECK(std::all_of(ids.begin(), ids.end(), [](std::uint32_t i) { return i != kNone; }));

    CpuHiZ unbuilt;
    CHECK(unbuilt.MayBeVisible({ { -1, -1, -9 }, { 1, 1, -8 } }));

    std::vector<float> levels(CpuHiZ::RequiredFloats(r));
    CpuHiZ hiz;
    CHECK(hiz.Build(depth, f, { r, true }, levels));
    CHECK(hiz.Levels() == 6);
    CHECK(hiz.Texel(hiz.Levels() - 1, 0, 0) == hiz.Texel(0, 7, 9)); // uniform wall
    CHECK(!hiz.MayBeVisible({ { -0.5f, -0.5f, -7 }, { 0.5f, 0.5f, -6 } }));       // behind the wall
    CHECK(hiz.MayBeVisible({ { -0.5f, -0.5f, -4.5f }, { 0.5f, 0.5f, -4 } }));     // in front
    CHECK(hiz.MayBeVisible({ { -0.5f, -0.5f, -6 }, { 0.5f, 0.5f, -4.9f } }));     // straddles
    CHECK(hiz.MayBeVisible({ { -1, -1, -1 }, { 1, 1, 1 } }));                     // contains the eye
    CHECK(!hiz.MayBeVisible({ { 40, 40, -7 }, { 41, 41, -6 } }));                 // off-screen
    CHECK(!hiz.MayBeVisibleExact({ { -0.5f, -0.5f, -7 }, { 0.5f, 0.5f, -6 } }));
    // A wall-coincident box is NOT rejected (strict comparison + slack).
    CHECK(hiz.MayBeVisible({ { -0.5f, -0.5f, -5 }, { 0.5f, 0.5f, -5 } }));

    // Half-screen wall (left half only): a box spanning both halves must survive,
    // a box confined to the left half behind it must not.
    const std::vector<Triangle> half = { { { -50, -50, -5 }, { 0, -50, -5 }, { 0, 50, -5 } },
                                         { { -50, -50, -5 }, { 0, 50, -5 }, { -50, 50, -5 } } };
    CHECK(ReferenceRaster(half, {}, f, r, true, ids, depth) == 0);
    CHECK(hiz.Build(depth, f, { r, true }, levels));
    CHECK(hiz.MayBeVisible({ { -1, -0.5f, -8 }, { 1, 0.5f, -7 } }));
    CHECK(!hiz.MayBeVisibleExact({ { -2, -0.5f, -8 }, { -1, 0.5f, -7 } }));

    // NaN depth is treated as uncovered.
    std::fill(depth.begin(), depth.end(), std::numeric_limits<float>::quiet_NaN());
    CHECK(hiz.Build(depth, f, { r, true }, levels));
    CHECK(hiz.MayBeVisible({ { -0.5f, -0.5f, -7 }, { 0.5f, 0.5f, -6 } }));

    // Short spans / invalid frame refuse to build (and queries stay conservative).
    std::vector<float> tiny(3);
    CHECK(!hiz.Build(depth, f, { r, true }, tiny));
    CHECK(hiz.MayBeVisible({ { -0.5f, -0.5f, -7 }, { 0.5f, 0.5f, -6 } }));
    ViewFrame bad;
    CHECK(!hiz.Build(depth, bad, { r, true }, levels));

    // Zero allocation on the hot paths.
    CHECK(ReferenceRaster(wall, {}, f, r, true, ids, depth) == 0);
    nosp::test::WarmUpAllocator();
    bool built = false, vis = true;
    NOSP_EXPECT_NO_ALLOC({ built = hiz.Build(depth, f, { r, true }, levels); });
    NOSP_EXPECT_NO_ALLOC({ vis = hiz.MayBeVisible({ { -0.5f, -0.5f, -7 }, { 0.5f, 0.5f, -6 } }); });
    NOSP_EXPECT_NO_ALLOC({ vis = vis || hiz.MayBeVisibleExact({ { -0.5f, -0.5f, -7 }, { 0.5f, 0.5f, -6 } }); });
    CHECK(built && !vis);
    std::printf("A: hand-built scenes (wall, half wall, NaN, refusals, no-alloc) done\n");
}

// --------------------------------------------------------------------------
// Property test on real meshes.
// --------------------------------------------------------------------------
std::uint32_t Morton3(std::uint32_t x, std::uint32_t y, std::uint32_t z) {
    auto spread = [](std::uint32_t v) {
        v &= 0x3FF;
        v = (v | (v << 16)) & 0x030000FF;
        v = (v | (v << 8)) & 0x0300F00F;
        v = (v | (v << 4)) & 0x030C30C3;
        v = (v | (v << 2)) & 0x09249249;
        return v;
    };
    return spread(x) | (spread(y) << 1) | (spread(z) << 2);
}

struct TestClusters {
    std::vector<std::uint32_t> clusterOf;   // per triangle
    std::vector<BoundingBox> box;           // per cluster
    std::vector<Vector3> centroid;          // per cluster
};

TestClusters MakeClusters(std::span<const Triangle> tris, BoundingBox bounds) {
    std::vector<std::uint32_t> order(tris.size());
    std::iota(order.begin(), order.end(), 0u);
    std::vector<std::uint32_t> key(tris.size());
    const Vector3 ext = Sub(bounds.max, bounds.min);
    for (std::size_t t = 0; t < tris.size(); ++t) {
        const Vector3 c{ (tris[t].v0.x + tris[t].v1.x + tris[t].v2.x) / 3, (tris[t].v0.y + tris[t].v1.y + tris[t].v2.y) / 3,
                         (tris[t].v0.z + tris[t].v1.z + tris[t].v2.z) / 3 };
        auto q = [](float v, float lo, float e) { return std::uint32_t(std::clamp((v - lo) / std::max(e, 1e-12f), 0.0f, 1.0f) * 1023.0f); };
        key[t] = Morton3(q(c.x, bounds.min.x, ext.x), q(c.y, bounds.min.y, ext.y), q(c.z, bounds.min.z, ext.z));
    }
    std::stable_sort(order.begin(), order.end(), [&](std::uint32_t a, std::uint32_t b) { return key[a] < key[b]; });
    TestClusters out;
    out.clusterOf.resize(tris.size());
    for (std::size_t i = 0; i < order.size(); ++i) {
        const std::uint32_t c = std::uint32_t(i / 64);
        const BoundingBox b = TriBox(tris[order[i]]);
        if (c == out.box.size()) out.box.push_back(b); else out.box[c] = Union(out.box[c], b);
        out.clusterOf[order[i]] = c;
    }
    for (const auto& b : out.box) out.centroid.push_back({ (b.min.x + b.max.x) / 2, (b.min.y + b.max.y) / 2, (b.min.z + b.max.z) / 2 });
    return out;
}

std::vector<Triangle> StackedPlates() {
    std::vector<Triangle> tris;
    for (int k = 0; k < 6; ++k) {
        const float y = -0.5f + 0.2f * k;
        const int n = 12;
        for (int i = 0; i < n; ++i) {
            for (int j = 0; j < n; ++j) {
                const float x0 = -1 + 2.0f * i / n, x1 = -1 + 2.0f * (i + 1) / n;
                const float z0 = -1 + 2.0f * j / n, z1 = -1 + 2.0f * (j + 1) / n;
                tris.push_back({ { x0, y, z0 }, { x1, y, z0 }, { x1, y, z1 } });
                tris.push_back({ { x0, y, z0 }, { x1, y, z1 }, { x0, y, z1 } });
            }
        }
    }
    return tris;
}

struct PropertyTally {
    std::uint64_t testedClusters = 0, visibleClusters = 0, falseRejectClusters = 0, rejectedClusters = 0;
    std::uint64_t testedTris = 0, falseRejectTris = 0, rejectedTris = 0;
    std::uint64_t exactLooserThanCoarse = 0, unsupported = 0;
};

void PropertyOnMesh(const char* name, const std::vector<Triangle>& tris, std::uint32_t r, PropertyTally& tally) {
    BoundingBox bounds = TriBox(tris[0]);
    for (const auto& t : tris) bounds = Union(bounds, TriBox(t));
    const TestClusters cl = MakeClusters(tris, bounds);
    camera::OrbitParams op;
    op.count = 64;
    const auto poses = camera::OrbitRig::Generate(bounds, op);
    CHECK(poses.size() == 64);

    std::vector<std::uint32_t> idsFull, ids1;
    std::vector<float> depthFull, depth1;
    std::vector<float> levels(CpuHiZ::RequiredFloats(r));
    std::vector<std::uint8_t> include(tris.size());
    std::vector<std::uint8_t> clusterVisible(cl.box.size()), triVisible(tris.size()), inO(cl.box.size());
    std::vector<std::uint32_t> clusterOrder(cl.box.size());
    CpuHiZ hiz;
    std::uint64_t rng = 0x9E3779B97F4A7C15ull;

    for (std::size_t pi = 0; pi < poses.size(); ++pi) {
        const ViewFrame f = FrameFor(poses[pi].camera, 1e-3f, 1e4f);
        const bool rowTop = (pi % 2) == 0; // exercise both row conventions
        tally.unsupported += ReferenceRaster(tris, {}, f, r, rowTop, idsFull, depthFull);
        std::fill(clusterVisible.begin(), clusterVisible.end(), 0);
        std::fill(triVisible.begin(), triVisible.end(), 0);
        for (std::uint32_t id : idsFull) {
            if (id == kNone) continue;
            triVisible[id] = 1;
            clusterVisible[cl.clusterOf[id]] = 1;
        }
        // Two occluder subsets per pose: the nearest 30 % of clusters, and a random 30 %.
        for (int variant = 0; variant < 2; ++variant) {
            std::iota(clusterOrder.begin(), clusterOrder.end(), 0u);
            if (variant == 0) {
                std::sort(clusterOrder.begin(), clusterOrder.end(), [&](std::uint32_t a, std::uint32_t b) {
                    return Dot(Sub(cl.centroid[a], f.eye), f.forward) < Dot(Sub(cl.centroid[b], f.eye), f.forward);
                });
            } else {
                for (std::size_t i = clusterOrder.size(); i > 1; --i) {
                    rng ^= rng << 13; rng ^= rng >> 7; rng ^= rng << 17;
                    std::swap(clusterOrder[i - 1], clusterOrder[rng % i]);
                }
            }
            std::fill(inO.begin(), inO.end(), 0);
            for (std::size_t i = 0; i < (clusterOrder.size() * 3) / 10 + 1 && i < clusterOrder.size(); ++i) inO[clusterOrder[i]] = 1;
            for (std::size_t t = 0; t < tris.size(); ++t) include[t] = inO[cl.clusterOf[t]];
            tally.unsupported += ReferenceRaster(tris, include, f, r, rowTop, ids1, depth1);
            CHECK(hiz.Build(depth1, f, { r, rowTop }, levels));
            for (std::size_t c = 0; c < cl.box.size(); ++c) {
                if (inO[c]) continue;
                ++tally.testedClusters;
                const bool coarse = hiz.MayBeVisible(cl.box[c]);
                const bool exact = hiz.MayBeVisibleExact(cl.box[c]);
                if (!coarse) ++tally.rejectedClusters;
                if (!coarse && exact) ++tally.exactLooserThanCoarse;
                if (clusterVisible[c]) {
                    ++tally.visibleClusters;
                    if (!coarse || !exact) {
                        ++tally.falseRejectClusters;
                        if (tally.falseRejectClusters <= 5)
                            std::fprintf(stderr, "FALSE REJECT %s pose %zu cluster %zu (coarse %d exact %d)\n", name, pi, c, int(coarse), int(exact));
                    }
                }
            }
            for (std::size_t t = 0; t < tris.size(); ++t) {
                if (include[t]) continue;
                ++tally.testedTris;
                const bool coarse = hiz.MayBeVisible(TriBox(tris[t]));
                if (!coarse) ++tally.rejectedTris;
                if (triVisible[t] && (!coarse || !hiz.MayBeVisibleExact(TriBox(tris[t])))) ++tally.falseRejectTris;
            }
        }
    }
    std::printf("B: %-16s %zu tris, %zu clusters, R=%u: tested clusters %llu (visible %llu, rejected %llu, FALSE rejects %llu); "
                "tested tris %llu (rejected %llu, FALSE rejects %llu)\n",
                name, tris.size(), cl.box.size(), r, (unsigned long long)tally.testedClusters, (unsigned long long)tally.visibleClusters,
                (unsigned long long)tally.rejectedClusters, (unsigned long long)tally.falseRejectClusters, (unsigned long long)tally.testedTris,
                (unsigned long long)tally.rejectedTris, (unsigned long long)tally.falseRejectTris);
}

void TestProperty() {
    struct Item { const char* name; std::vector<Triangle> tris; };
    std::vector<Item> meshes;
    const render::MeshLoadResult bunny = render::LoadBunnyMesh();
    CHECK(bunny.ok);
    if (bunny.ok) meshes.push_back({ "bunny", bunny.mesh.triangles });
    const std::string dragonPath = render::ResolveAssetPath("external/3d/dragon_res4.obj.txt");
    if (dragonPath.empty()) {
        std::printf("B: SKIP dragon_res4 (asset absent; run scripts/fetch_dragon.py)\n");
    } else {
        const render::MeshLoadResult dragon = render::LoadObjMesh(dragonPath);
        CHECK(dragon.ok && dragon.mesh.triangles.size() == 11102);
        if (dragon.ok) meshes.push_back({ "dragon_res4", dragon.mesh.triangles });
    }
    meshes.push_back({ "stacked_plates", StackedPlates() });

    for (const auto& m : meshes) {
        PropertyTally tally;
        PropertyOnMesh(m.name, m.tris, 64, tally);
        CHECK(tally.unsupported == 0);
        CHECK(tally.falseRejectClusters == 0);
        CHECK(tally.falseRejectTris == 0);
        CHECK(tally.exactLooserThanCoarse == 0); // the exact level never keeps what the coarse one rejects
        CHECK(tally.visibleClusters > 0);
        CHECK(tally.rejectedClusters > 0);       // non-trivial: the test does reject something
    }
    // Second resolution on the bunny only (cost).
    if (!meshes.empty()) {
        PropertyTally tally;
        PropertyOnMesh("bunny@128", meshes[0].tris, 128, tally);
        CHECK(tally.falseRejectClusters == 0 && tally.falseRejectTris == 0 && tally.rejectedClusters > 0);
    }
}

} // namespace

int main() {
    TestHandBuilt();
    TestProperty();
    const int allocFailures = nosp::test::GetFailureCount();
    CHECK(allocFailures == 0);
    std::printf("cpu_hiz: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}

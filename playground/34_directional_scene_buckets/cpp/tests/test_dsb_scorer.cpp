// Idea 34 Stage 3 Item 1: dsb_scorer tests.
#include "NoAllocTestHarness.hpp"
#include "nosp/dsb/DirectionalTreeBuilder.hpp"
#include "nosp/dsb/DsbScorer.hpp"
#include "nosp/render/FrustumExtractor.hpp"

#include <cmath>
#include <cstdio>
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

FaceWorkload MakeWorkload(std::uint32_t poses, std::uint32_t rpp, std::uint64_t seed) {
    FaceWorkload w;
    w.face = 0;
    w.raysPerPose = rpp;
    Lcg r{seed};
    for (std::uint32_t p = 0; p < poses; ++p) {
        camera::OrbitPose pose{};
        pose.index = int(p);
        const float ang = 0.4f * float(p);
        pose.position = {18.f * std::cos(ang), 2.f * float(p % 3), 18.f * std::sin(ang)};
        pose.target = {0, 0, 0};
        pose.up = {0, 1, 0};
        pose.camera.position = pose.position;
        pose.camera.target = pose.target;
        pose.camera.up = pose.up;
        pose.camera.fovy = 50.f;
        pose.camera.projection = CAMERA_PERSPECTIVE;
        w.poses.push_back(pose);
        w.frusta.push_back(render::MakeFrustumFromCamera(pose.camera, 1.0f, 0.1f, 60.f));
        for (std::uint32_t i = 0; i < rpp; ++i) {
            Vector3 d{(r.next() - .5f) * .6f - pose.position.x / 18.f, (r.next() - .5f) * .6f - pose.position.y / 18.f,
                      (r.next() - .5f) * .6f - pose.position.z / 18.f};
            const float l = std::sqrt(d.x * d.x + d.y * d.y + d.z * d.z);
            Ray ray{};
            ray.position = pose.position;
            ray.direction = {d.x / l, d.y / l, d.z / l};
            w.rays.push_back(ray);
        }
    }
    return w;
}
} // namespace

int main() {
    const auto tris = MakeMesh(700, 21);
    const FaceWorkload w = MakeWorkload(6, 64, 22);
    spatial::BuildArena arena;
    spatial::FlatBVH tree;
    std::string err;
    CHECK(DirectionalTreeBuilder::Build(tris, w.rays, DirectionalBuildParams{RootMode::ForceX, 0.5f, 2, 1},
                                        spatial::BuildConfig{}, arena, tree, err));

    DsbScratch scratch;
    const FaceScore s = ScoreFace(tree, tris, w, scratch);

    // Direct recomputation through the engine counters.
    std::uint64_t box = 0, tri = 0;
    double comp = 0;
    for (std::size_t i = 0; i < w.poses.size(); ++i) {
        const auto ts = spatial::TraceRaySet(tree, tris, w.PoseRays(i));
        box += ts.boxTests;
        tri += ts.triTests;
        comp += spatial::CompositeTraversalCost(ts);
    }
    CHECK(s.ok && s.poses == 6);
    CHECK(s.boxTests == box && s.triTests == tri);
    CHECK(s.rayComposite == comp / 6.0);

    spatial::CountedTree ct;
    CHECK(spatial::ExportFlatBvh(tree, ct).ok());
    std::vector<BoundingBox> boxes;
    spatial::ComputeTriangleBounds(tris, boxes);
    spatial::CullScratch cs;
    cs.Reserve(ct, boxes.size());
    std::vector<std::uint32_t> vis(boxes.size());
    std::uint64_t nt = 0, ot = 0;
    for (const auto& f : w.frusta) {
        spatial::CullStats st;
        std::uint32_t n = 0;
        spatial::QueryCountedTree<true>(ct, boxes, f, cs, vis, n, &st);
        nt += st.nodeTests;
        ot += st.objectTests;
    }
    CHECK(s.nodeTests == nt && s.objectTests == ot);
    CHECK(s.cullTests == double(nt + ot) / 6.0);
    CHECK(s.boxTests > 0 && s.nodeTests > 0);

    // Determinism and warm-call allocation.
    FaceScore s2;
    nosp::test::WarmUpAllocator();
    nosp::test::ResetAllocCounters();
    NOSP_EXPECT_NO_ALLOC(s2 = ScoreFace(tree, tris, w, scratch));
    CHECK(s2.boxTests == s.boxTests && s2.triTests == s.triTests && s2.rayComposite == s.rayComposite);
    CHECK(s2.cullTests == s.cullTests && s2.nodeTests == s.nodeTests && s2.objectTests == s.objectTests);

    DsbScratch fresh;   // a fresh scratch gives the same numbers
    const FaceScore s3 = ScoreFace(tree, tris, w, fresh);
    CHECK(s3.rayComposite == s.rayComposite && s3.cullTests == s.cullTests);

    const FaceWorkload empty;   // empty workload -> zeros
    const FaceScore z = ScoreFace(tree, tris, empty, scratch);
    CHECK(!z.ok && z.poses == 0 && std::isnan(z.rayComposite) && std::isnan(z.cullTests));

    // Short workloads are refused, not averaged over the full pose count.
    {
        FaceWorkload shortRays = w;
        shortRays.rays.resize(5 * 64);                    // 5 of 6 poses of rays
        const FaceScore a = ScoreFace(tree, tris, shortRays, scratch);
        CHECK(!a.ok && std::isnan(a.rayComposite) && std::isnan(a.cullTests));
        FaceWorkload shortFrusta = w;
        shortFrusta.frusta.pop_back();
        const FaceScore b = ScoreFace(tree, tris, shortFrusta, scratch);
        CHECK(!b.ok && std::isnan(b.rayComposite));
        FaceWorkload noRpp = w;
        noRpp.raysPerPose = 0;
        CHECK(!ScoreFace(tree, tris, noRpp, scratch).ok);
        spatial::FlatBVH emptyTree;
        CHECK(!ScoreFace(emptyTree, tris, w, scratch).ok);
        CHECK(ScoreFace(tree, tris, w, scratch).ok);       // scratch still usable after refusals
    }

    g_fails += nosp::test::GetFailureCount();
    std::printf(g_fails ? "dsb_scorer: %d FAILURES\n" : "dsb_scorer: OK\n", g_fails);
    return g_fails ? 1 : 0;
}

// Per-Instance View Bucket (idea 37), Stage 3 Item 1: the counted two-level ray walk.
#include "NoAllocTestHarness.hpp"
#include "PivbTestMesh.hpp"
#include "nosp/benchmark/SceneGenerator.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/math/Geometry.hpp"
#include "nosp/pivb/PivbScene.hpp"
#include "nosp/pivb/SharedBucket.hpp"
#include "nosp/pivb/TwoLevelTrace.hpp"
#include "nosp/pivb/VariantSelector.hpp"
#include "nosp/pivb/ViewWorkload.hpp"

#include <cmath>
#include <cstdio>
#include <cstring>
#include <random>
#include <string>
#include <vector>

using namespace nosp;
using namespace nosp::pivb;

PIVB_TEST_PREAMBLE

namespace {

benchmark::SceneInstance Place(float s, Vector3 t, const BoundingBox& local) {
    const Matrix m = MatrixMultiply(MatrixScale(s, s, s), MatrixTranslate(t.x, t.y, t.z));
    return benchmark::SceneInstance{m, math::TransformAABB(local, m)};
}

std::vector<Ray> RaysAt(const BoundingBox& bounds, Vector3 dir, float radius, std::uint32_t gridM) {
    std::vector<Ray> rays;
    camera::ViewpointMetricProfiler::GenerateRayGrid(MakeLookAtCamera(BoxCentre(bounds), dir, radius), gridM, 1.0f, rays, 0);
    return rays;
}

bool BitEqual(float a, float b) {
    return std::memcmp(&a, &b, sizeof(float)) == 0;
}

bool CloseHit(float t, float oracle) {
    if (t < 0.0f || oracle < 0.0f) return t < 0.0f && oracle < 0.0f;
    return std::fabs(t - oracle) <= 1e-5f * std::fmax(1.0f, oracle);
}

} // namespace

int main() {
    const std::vector<spatial::Triangle> tris = testing::MakeLumpySphere();
    const BucketBuildConfig cfg = testing::SmallBuildConfig();
    std::string err;
    SharedBucket bucket;
    BucketBuildReport report;
    CHECK(BuildBucket(tris, cfg, bucket, report, err));

    // ---- one identity instance: bit-identical local counts, t and prim on the same tree ----
    {
        InstanceRef inst;
        CHECK(MakeInstanceRef(Place(1.0f, {0, 0, 0}, bucket.localBounds), bucket, inst, err));
        inst.activeVariant = 5;
        const std::vector<InstanceRef> one{inst};
        TopLevel top;
        CHECK(BuildTopLevel(one, top, err));
        CHECK(top.tree.nodes.size() == 1);
        TwoLevelScratch scratch;
        scratch.Reserve(top, bucket);
        CHECK(scratch.IsReservedFor(top, bucket));
        const std::vector<Ray> rays = RaysAt(bucket.localBounds, Vector3Normalize({1.0f, 0.4f, 0.2f}), 6.0f, 32);
        std::size_t entered = 0, hits = 0;
        for (const Ray& r : rays) {
            // The direction is normalized on the way in; the kernel gets that same local ray.
            const Ray local = ToLocalRay(one[0], r);
            CHECK(Vector3Length(Vector3Subtract(local.position, r.position)) < 1e-4f);
            CHECK(Vector3Length(Vector3Subtract(local.direction, r.direction)) < 1e-5f);
            TwoLevelStats s;
            const TwoLevelHit h = TraceTwoLevel(top, one, r, RayVariantRule::InstanceActive, scratch, s);
            const spatial::RayHit direct = spatial::TraverseCountedTree<true>(bucket.variants[5], bucket.localTris, local, scratch.local);
            CHECK(s.topNodeTests == 1);
            if (s.localBoxTests == 0) {
                // The top root box is the instance box, so the walk stops there. The local tree's root box is tighter
                // than or equal to it, so the direct kernel also spends one root test and misses.
                CHECK(s.instanceBoxTests == 0);
                CHECK(direct.boxTests == 1);
                CHECK(direct.t < 0.0f);
                CHECK(h.t < 0.0f);
                continue;
            }
            ++entered;
            CHECK(s.instanceBoxTests == 1);
            CHECK(s.localBoxTests == direct.boxTests);
            CHECK(s.triTests == direct.triTests);
            CHECK(BitEqual(h.t, direct.t));
            if (direct.t >= 0.0f) {
                ++hits;
                CHECK(h.prim == direct.prim);
                CHECK(h.instance == 0);
            }
        }
        CHECK(entered > 100);
        CHECK(hits > 50);
    }

    // ---- mixed variants, static and per-ray rules all equal world-space brute force on a random scene ----
    {
        PivbSceneSpec spec;
        spec.id = "T";
        spec.distribution = benchmark::SceneDistribution::UNIFORM_BOX;
        spec.instanceCount = 24;
        spec.layoutSeed = 99;
        spec.extentInMeshRadii = 4.0f;
        std::vector<InstanceRef> inst;
        CHECK(MakeSceneInstances(spec, bucket, inst, err));
        CHECK(inst.size() == 24);
        AssignRandomFixed(inst, 7);

        TopLevel top;
        CHECK(BuildTopLevel(inst, top, err));
        std::vector<std::uint8_t> covered(inst.size(), 0);
        for (const std::uint32_t id : top.tree.primIndices) covered[id] = 1;
        for (const std::uint8_t c : covered) CHECK(c == 1);
        TwoLevelScratch scratch;
        scratch.Reserve(top, bucket);

        const BoundingBox bounds = SceneBounds(inst);
        const std::vector<Ray> rays = RaysAt(bounds, Vector3Normalize({0.6f, 0.5f, -0.7f}), PathRadius(bounds), 16);
        const RayVariantRule rules[3] = {RayVariantRule::InstanceActive, RayVariantRule::StaticTree, RayVariantRule::PerRay};
        std::size_t hits = 0;
        std::array<std::uint64_t, 3> costs{};
        bool countsDiffer = false;
        for (const Ray& r : rays) {
            const TwoLevelHit oracle = BruteForceTwoLevel(inst, r);
            if (oracle.t >= 0.0f) ++hits;
            std::array<std::uint64_t, 3> rayCost{};
            for (int rule = 0; rule < 3; ++rule) {
                TwoLevelStats s;
                const TwoLevelHit h = TraceTwoLevel(top, inst, r, rules[rule], scratch, s);
                CHECK(CloseHit(h.t, oracle.t));
                if (oracle.t >= 0.0f && h.t >= 0.0f) CHECK(h.instance == oracle.instance);
                rayCost[std::size_t(rule)] = s.localBoxTests + s.triTests;
                costs[std::size_t(rule)] += rayCost[std::size_t(rule)];
            }
            if (rayCost[0] != rayCost[1]) countsDiffer = true;
        }
        CHECK(hits > 8);
        CHECK(countsDiffer);   // differing counts allowed, and the rules do reach different trees

        // The oracle sees hits on world-space triangles too: the conversion is right, not merely self-consistent.
        std::size_t worldChecked = 0;
        for (const Ray& r : rays) {
            float best = -1.0f;
            for (const InstanceRef& i : inst) {
                for (const spatial::Triangle& t : bucket.localTris) {
                    const spatial::Triangle w{Vector3Transform(t.v0, i.transform), Vector3Transform(t.v1, i.transform),
                                              Vector3Transform(t.v2, i.transform)};
                    const float tw = spatial::detail::TriIntersect(w, r);
                    if (tw >= 0.0f && (best < 0.0f || tw < best)) best = tw;
                }
            }
            const TwoLevelHit oracle = BruteForceTwoLevel(inst, r);
            if (best >= 0.0f && oracle.t >= 0.0f) {
                ++worldChecked;
                CHECK(std::fabs(best - oracle.t) < 1e-3f * std::fmax(1.0f, best));
            }
        }
        CHECK(worldChecked > 8);

        // ---- zero allocation ----
        nosp::test::WarmUpAllocator();
        nosp::test::ResetAllocCounters();
        TwoLevelStats total;
        const auto frame = [&] {
            for (const Ray& r : rays) (void)TraceTwoLevel(top, inst, r, RayVariantRule::InstanceActive, scratch, total);
            for (const Ray& r : rays) (void)TraceTwoLevel(top, inst, r, RayVariantRule::PerRay, scratch, total);
            for (const Ray& r : rays) (void)TraceTwoLevel(top, inst, r, RayVariantRule::StaticTree, scratch, total);
        };
        NOSP_EXPECT_NO_ALLOC(frame());
        CHECK(nosp::test::GetFailureCount() == 0);
        CHECK(total.topNodeTests > 0);
    }

    // ---- a closer instance prunes a farther one through tLocalMax ----
    {
        // Overlapping boxes, so the far instance is entered, and id 0 (the closer one) is tested first in the one leaf.
        InstanceRef nearInst, farInst;
        CHECK(MakeInstanceRef(Place(1.0f, {-0.6f, 0.0f, 0.0f}, bucket.localBounds), bucket, nearInst, err));
        CHECK(MakeInstanceRef(Place(1.0f, {0.6f, 0.0f, 0.0f}, bucket.localBounds), bucket, farInst, err));
        nearInst.activeVariant = farInst.activeVariant = 0;
        const std::vector<InstanceRef> both{nearInst, farInst};
        const std::vector<InstanceRef> onlyNear{nearInst}, onlyFar{farInst};
        TopLevel topBoth, topNear, topFar;
        CHECK(BuildTopLevel(both, topBoth, err));
        CHECK(BuildTopLevel(onlyNear, topNear, err));
        CHECK(BuildTopLevel(onlyFar, topFar, err));
        CHECK(topBoth.tree.nodes.size() == 1);
        TwoLevelScratch sBoth, sNear, sFar;
        sBoth.Reserve(topBoth, bucket);
        sNear.Reserve(topNear, bucket);
        sFar.Reserve(topFar, bucket);
        Ray r{};
        r.position = {-20.0f, bucket.localCentre.y, bucket.localCentre.z};
        r.direction = {1.0f, 0.0f, 0.0f};
        TwoLevelStats a, n, f;
        const TwoLevelHit hit = TraceTwoLevel(topBoth, both, r, RayVariantRule::InstanceActive, sBoth, a);
        const TwoLevelHit hitNear = TraceTwoLevel(topNear, onlyNear, r, RayVariantRule::InstanceActive, sNear, n);
        const TwoLevelHit hitFar = TraceTwoLevel(topFar, onlyFar, r, RayVariantRule::InstanceActive, sFar, f);
        CHECK(hit.t >= 0.0f);
        CHECK(hit.instance == 0);
        CHECK(BitEqual(hit.t, hitNear.t));
        CHECK(hitFar.t > hitNear.t);
        CHECK(a.localBoxTests + a.triTests < n.localBoxTests + n.triTests + f.localBoxTests + f.triTests);
    }

    // ---- scale: world t is local t times scale, and it matches the transformed geometry ----
    {
        InstanceRef inst;
        CHECK(MakeInstanceRef(Place(2.0f, {5.0f, 1.0f, -3.0f}, bucket.localBounds), bucket, inst, err));
        inst.activeVariant = 1;
        const std::vector<InstanceRef> one{inst};
        TopLevel top;
        CHECK(BuildTopLevel(one, top, err));
        TwoLevelScratch scratch;
        scratch.Reserve(top, bucket);
        const Vector3 aim = Vector3Transform(bucket.localCentre, inst.transform);
        Ray r{};
        r.position = {aim.x, aim.y, aim.z - 40.0f};
        r.direction = {0.0f, 0.0f, 1.0f};
        TwoLevelStats s;
        const TwoLevelHit h = TraceTwoLevel(top, one, r, RayVariantRule::InstanceActive, scratch, s);
        CHECK(h.t >= 0.0f);
        const spatial::Triangle& t = bucket.localTris[h.prim];
        const spatial::Triangle world{Vector3Transform(t.v0, inst.transform), Vector3Transform(t.v1, inst.transform),
                                      Vector3Transform(t.v2, inst.transform)};
        const float tw = spatial::detail::TriIntersect(world, r);
        CHECK(std::fabs(tw - h.t) < 1e-3f);
    }

    // ---- the top-level walk counts exactly as TraverseCountedTree does ----
    {
        // One triangle per instance, integer translations: TraverseCountedTree over the top tree with the world triangles
        // visits the same nodes (boxTests) and the same leaf entries (triTests) as the two-level walk.
        const std::vector<spatial::Triangle> single{{{0.0f, 0.0f, 0.0f}, {1.0f, 0.0f, 0.0f}, {0.0f, 1.0f, 0.25f}}};
        SharedBucket small;
        CHECK(testing::MakeStaticOnlyBucket(single, small));
        std::vector<InstanceRef> inst;
        std::vector<spatial::Triangle> world;
        for (int x = 0; x < 8; ++x) {
            for (int y = 0; y < 8; ++y) {
                const Vector3 t{float(3 * x), float(3 * y), float((x * 5 + y * 3) % 7)};
                InstanceRef ref;
                CHECK(MakeInstanceRef(Place(1.0f, t, small.localBounds), small, ref, err));
                inst.push_back(ref);
                world.push_back({Vector3Add(single[0].v0, t), Vector3Add(single[0].v1, t), Vector3Add(single[0].v2, t)});
            }
        }
        TopLevel top;
        CHECK(BuildTopLevel(inst, top, err));
        CHECK(top.tree.nodes.size() > 1);
        for (const spatial::CountedNode& n : top.tree.nodes) {
            if (n.childCount == 0) CHECK(n.primCount > 0);
            else CHECK(n.childCount == 2);
        }
        // Each node's box bounds its leaves' instance boxes (spot check at the root).
        for (const BoundingBox& b : top.instanceBoxes) {
            CHECK(b.min.x >= top.tree.nodes[0].box.min.x && b.max.x <= top.tree.nodes[0].box.max.x);
        }
        TwoLevelScratch scratch;
        scratch.Reserve(top, small);
        spatial::CountedScratch direct;
        direct.Reserve(top.tree);

        std::mt19937_64 rng(5);
        const auto u = [&] { return float(double(rng() >> 11) * (1.0 / 9007199254740992.0)); };
        std::size_t hits = 0;
        for (int i = 0; i < 4000; ++i) {
            Ray r{};
            r.position = {u() * 60.0f - 18.0f, u() * 60.0f - 18.0f, -30.0f};
            const Vector3 target{u() * 24.0f, u() * 24.0f, u() * 7.0f};
            r.direction = Vector3Normalize(Vector3Subtract(target, r.position));
            TwoLevelStats s;
            const TwoLevelHit h = TraceTwoLevel(top, inst, r, RayVariantRule::StaticTree, scratch, s);
            const spatial::RayHit d = spatial::TraverseCountedTree<true>(top.tree, world, r, direct);
            CHECK(s.topNodeTests == d.boxTests);
            CHECK(s.instanceBoxTests == d.triTests);
            CHECK((h.t >= 0.0f) == (d.t >= 0.0f));
            if (d.t >= 0.0f) {
                ++hits;
                CHECK(h.instance == d.prim);
                CHECK(std::fabs(h.t - d.t) < 1e-3f);
            }
        }
        CHECK(hits > 50);
    }

    // ---- refusal ----
    {
        TopLevel top;
        err.clear();
        CHECK(!BuildTopLevel({}, top, err));
        CHECK(!err.empty());
    }

    std::printf("pivb_two_level_trace: %d checks, %d failures\n", g_checks, g_fail);
    return g_fail ? 1 : 0;
}

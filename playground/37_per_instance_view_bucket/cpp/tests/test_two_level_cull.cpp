// Per-Instance View Bucket (idea 37), Stage 3 Item 1: the local frustum and two-level culling.
#include "NoAllocTestHarness.hpp"
#include "PivbTestMesh.hpp"
#include "nosp/benchmark/SceneGenerator.hpp"
#include "nosp/dsb/FaceWorkload.hpp"
#include "nosp/pivb/PivbScene.hpp"
#include "nosp/pivb/SharedBucket.hpp"
#include "nosp/pivb/TwoLevelTrace.hpp"
#include "nosp/pivb/VariantSelector.hpp"
#include "nosp/pivb/ViewWorkload.hpp"
#include "nosp/spatial/SpatialIndex.hpp"

#include <cmath>
#include <cstdio>
#include <random>
#include <string>
#include <vector>

using namespace nosp;
using namespace nosp::pivb;

PIVB_TEST_PREAMBLE

int main() {
    const std::vector<spatial::Triangle> tris = testing::MakeLumpySphere();
    const BucketBuildConfig cfg = testing::SmallBuildConfig();
    std::string err;
    SharedBucket bucket;
    BucketBuildReport report;
    CHECK(BuildBucket(tris, cfg, bucket, report, err));

    PivbSceneSpec spec;
    spec.id = "T";
    spec.distribution = benchmark::SceneDistribution::GAUSSIAN_CLUSTER;
    spec.instanceCount = 40;
    spec.layoutSeed = 11;
    spec.extentInMeshRadii = 5.0f;
    std::vector<InstanceRef> inst;
    CHECK(MakeSceneInstances(spec, bucket, inst, err));
    AssignRandomFixed(inst, 3);
    TopLevel top;
    CHECK(BuildTopLevel(inst, top, err));
    TwoLevelScratch scratch;
    scratch.Reserve(top, bucket);
    CHECK(scratch.IsReservedFor(top, bucket));

    const BoundingBox bounds = SceneBounds(inst);
    const float radius = PathRadius(bounds);
    const float diag = Vector3Length(Vector3Subtract(bounds.max, bounds.min));
    const dsb::PoseSetConfig cullView;
    std::vector<math::Frustum> frusta;
    std::mt19937_64 rng(21);
    const auto u = [&] { return float(double(rng() >> 11) * (1.0 / 9007199254740992.0)); };
    for (std::uint32_t i = 0; i < 12; ++i) {
        const Vector3 dir = Vector3Normalize({u() * 2.0f - 1.0f, u() * 2.0f - 1.0f, u() * 2.0f - 1.0f});
        frusta.push_back(dsb::MakeCullFrustum(MakeLookAtCamera(BoxCentre(bounds), dir, radius), i, 0.5f * diag, radius + diag, cullView));
    }

    // ---- LocalFrustum: the local signed distance is the world one over the scale, on random points ----
    for (const InstanceRef& i : inst) {
        const math::Frustum local = LocalFrustum(frusta[0], i);
        for (int p = 0; p < 6; ++p) {
            CHECK(std::fabs(Vector3Length(local.planes[p].normal) - Vector3Length(frusta[0].planes[p].normal)) < 1e-4f);
            for (int k = 0; k < 8; ++k) {
                const Vector3 xLocal{u() * 4.0f - 2.0f, u() * 4.0f - 2.0f, u() * 4.0f - 2.0f};
                const Vector3 xWorld = Vector3Transform(xLocal, i.transform);
                const float world = frusta[0].planes[p].SignedDistance(xWorld);
                const float mine = local.planes[p].SignedDistance(xLocal);
                CHECK(std::fabs(world / i.scale - mine) < 2e-3f * std::fmax(1.0f, std::fabs(world / i.scale)));
            }
        }
    }

    // ---- per-instance visible set vs BruteForceIndex, for every tree of the bucket ----
    spatial::BruteForceIndex triOracle, instanceOracle;
    triOracle.Build(bucket.localTriBoxes);
    instanceOracle.Build(top.instanceBoxes);
    std::vector<std::size_t> expected;
    std::size_t visibleInstanceTotal = 0, visibleTriTotal = 0;
    bool countsDiffer = false;
    for (const math::Frustum& fr : frusta) {
        std::array<std::uint64_t, 2> cost{};
        for (int useStatic = 0; useStatic < 2; ++useStatic) {
            spatial::CullStats topStats, localStats;
            CullTwoLevel(top, inst, fr, useStatic == 1, scratch, topStats, localStats);
            cost[std::size_t(useStatic)] = localStats.nodeTests + localStats.objectTests;

            expected.clear();
            instanceOracle.Query(fr, expected);
            CHECK(expected.size() == topStats.visible);
            for (std::size_t i = 0; i < expected.size() && i < topStats.visible; ++i) {
                CHECK(expected[i] == scratch.visibleInstances[i]);
            }
            visibleInstanceTotal += expected.size();
            const std::vector<std::size_t> visibleIds = expected;
            std::uint64_t oracleTris = 0;
            for (const std::size_t id : visibleIds) {
                std::uint32_t count = 0;
                CullOneInstance(inst[id], fr, useStatic == 1, scratch, count, nullptr);
                expected.clear();
                triOracle.Query(LocalFrustum(fr, inst[id]), expected);
                CHECK(expected.size() == count);
                for (std::size_t i = 0; i < expected.size() && i < count; ++i) CHECK(expected[i] == scratch.visibleLocal[i]);
                oracleTris += expected.size();
            }
            CHECK(oracleTris == localStats.visible);   // the summed second level matches
            visibleTriTotal += oracleTris;
        }
        if (cost[0] != cost[1]) countsDiffer = true;
    }
    CHECK(visibleInstanceTotal > 0);
    CHECK(visibleTriTotal > 0);
    CHECK(countsDiffer);

    // The world culled set of whole instances is what the local queries start from: a far-away frustum sees nothing.
    {
        const Vector3 away{1000.0f, 1000.0f, 1000.0f};
        const math::Frustum fr = dsb::MakeCullFrustum(MakeLookAtCamera(away, {1.0f, 0.0f, 0.0f}, 1.0f), 0, 1.0f, 2.0f, cullView);
        spatial::CullStats t, l;
        CullTwoLevel(top, inst, fr, false, scratch, t, l);
        CHECK(t.visible == 0);
        CHECK(l.visible == 0);
        CHECK(l.nodeTests == 0);
    }

    // ---- zero allocation ----
    {
        nosp::test::WarmUpAllocator();
        nosp::test::ResetAllocCounters();
        spatial::CullStats t, l;
        const auto frame = [&] {
            for (const math::Frustum& fr : frusta) {
                CullTwoLevel(top, inst, fr, false, scratch, t, l);
                CullTwoLevel(top, inst, fr, true, scratch, t, l);
            }
        };
        NOSP_EXPECT_NO_ALLOC(frame());
        CHECK(nosp::test::GetFailureCount() == 0);
    }

    std::printf("pivb_two_level_cull: %d checks, %d failures\n", g_checks, g_fail);
    return g_fail ? 1 : 0;
}

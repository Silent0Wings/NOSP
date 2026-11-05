// Tests for tools/bench/greedy_joint_core.hpp (backlog `greedy-vs-joint-check`).
//
// The tool's search is only exhaustive if the child decomposition is an identity, so
// the central test compares it with the literal triple loop on a small scene and a
// coarse grid. Synthetic deterministic meshes only; nothing here is a benchmark.

#include "greedy_joint_core.hpp"

#include "nosp/camera/OrbitRig.hpp"

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <vector>

using namespace nosp::spatial;
using nosp::bench::EvaluateView;
using nosp::bench::GreedyDepth2Label;
using nosp::bench::GreedyJointView;
using nosp::bench::LiteralJointCost;
using nosp::bench::MakePlane;
using nosp::bench::TreePricer;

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

/// Three separated blobs, so a good root and good children differ by view.
std::vector<Triangle> MakeScene(std::uint32_t count) {
    std::vector<Triangle> out;
    out.reserve(count);
    std::uint32_t s = 4242u;
    for (std::uint32_t i = 0; i < count; ++i) {
        const float cx = (i % 3u == 0u) ? -1.0f : ((i % 3u == 1u) ? 1.0f : 0.2f);
        const float cy = (i % 3u == 2u) ? 1.2f : 0.0f;
        const Vector3 c{ cx + (Rand(s) - 0.5f) * 0.8f, cy + (Rand(s) - 0.5f) * 0.8f, (Rand(s) - 0.5f) * 0.8f };
        const auto corner = [&]() {
            return Vector3{ c.x + (Rand(s) - 0.5f) * 0.1f, c.y + (Rand(s) - 0.5f) * 0.1f, c.z + (Rand(s) - 0.5f) * 0.1f };
        };
        const Vector3 v0 = corner();
        const Vector3 v1 = corner();
        const Vector3 v2 = corner();
        out.push_back(Triangle{ v0, v1, v2 });
    }
    return out;
}

} // namespace

int main() {
    const std::vector<Triangle> scene = MakeScene(400u);
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(scene);
    nosp::camera::OrbitParams orbit{};
    orbit.count = 6;
    const std::vector<nosp::camera::OrbitPose> poses = nosp::camera::OrbitRig::Generate(bounds, orbit);

    EvaluatorConfig eval{};
    eval.stepCount = 4u; // 15 candidates: 15 * 16 * 16 literal trees per view
    eval.rayGridResolution = 24u;
    eval.viewDepthSteps = 0u;

    int strictGaps = 0;
    double maxObservedGap = 0.0;
    for (const auto& pose : poses) {
        std::vector<Ray> rays;
        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(pose.camera, eval.rayGridResolution, eval.aspectRatio, rays, 0u);

        const GreedyJointView v = EvaluateView(scene, pose.camera, bounds, rays, eval);
        CHECK(v.valid);
        CHECK(v.rootsSearched > 0u);

        // The search must equal the literal triple loop.
        const HierarchicalLabel label = GreedyDepth2Label(scene, pose.camera, bounds, rays, eval);
        const double literal = LiteralJointCost(scene, rays, label.nodes[0].costVector, eval);
        CHECK(std::fabs(literal - v.jointCost) < 1e-9);
        CHECK(v.decompositionError < 1e-9);

        // The joint search contains the greedy tree.
        CHECK(v.jointCost <= v.greedyCost + 1e-9);
        CHECK(v.GapPct() >= -1e-9);

        // Rebuilding the reported trees reproduces the reported costs.
        TreePricer pricer(scene, rays, eval);
        CHECK(pricer.Cost(MakePlane(v.jointAxis[0], v.jointT[0]), MakePlane(v.jointAxis[1], v.jointT[1]),
                          MakePlane(v.jointAxis[2], v.jointT[2])) == v.jointCost);
        CHECK(pricer.Cost(MakePlane(v.greedyAxis[0], v.greedyT[0]), MakePlane(v.greedyAxis[1], v.greedyT[1]),
                          MakePlane(v.greedyAxis[2], v.greedyT[2])) == v.greedyCost);

        // Bit-identical rerun.
        const GreedyJointView again = EvaluateView(scene, pose.camera, bounds, rays, eval);
        CHECK(again.jointCost == v.jointCost);
        CHECK(again.greedyCost == v.greedyCost);

        if (v.GapPct() > 0.0) ++strictGaps;
        maxObservedGap = std::fmax(maxObservedGap, v.GapPct());
    }
    // The fixture must exercise a real gap, or the comparison above proves little.
    CHECK(strictGaps > 0);

    // Empty scene: no crash and no invented result.
    {
        std::vector<Ray> rays;
        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(poses[0].camera, eval.rayGridResolution, eval.aspectRatio, rays, 0u);
        const GreedyJointView empty = EvaluateView({}, poses[0].camera, bounds, rays, eval);
        CHECK(!empty.valid);
    }

    std::printf("greedy_joint_check: %d checks, %d failures (views with a gap %d, max gap %.3f %%)\n",
                g_checks, g_failures, strictGaps, maxObservedGap);
    return g_failures == 0 ? 0 : 1;
}

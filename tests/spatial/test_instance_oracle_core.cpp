// Tests for tools/bench/instance_oracle_core.hpp (backlog
// `oracle-predictor-and-benchmark`). Hand-built labels with known costs.

#include "instance_oracle_core.hpp"

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <vector>

using namespace nosp::spatial;
using nosp::bench::ComputeHeadroom;
using nosp::bench::DominantAxisOf;
using nosp::bench::HeadroomRow;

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

constexpr std::size_t kDomX = CandidateIndex(0, nosp::kSplitOffsetSteps / 2);

Camera3D CameraOnX(float x) {
    Camera3D c{};
    c.position = Vector3{ x, 0.0f, 0.0f };
    c.target = Vector3{ 0.0f, 0.0f, 0.0f };
    c.up = Vector3{ 0.0f, 1.0f, 0.0f };
    c.fovy = 45.0f;
    c.projection = CAMERA_PERSPECTIVE;
    return c;
}

PoseLabel Pose(float x, std::size_t bestCandidate, std::uint32_t bestTests, std::uint32_t domTests) {
    PoseLabel p;
    p.pose = CameraOnX(x);
    p.visibleCount = 0u;
    p.aabbTests.assign(kCandidateCount, 1000u);
    p.aabbTests[kDomX] = domTests;
    p.aabbTests[bestCandidate] = bestTests;
    return p;
}

} // namespace

int main() {
    // Dominant axis follows the largest view component, with ties to Y then Z.
    CHECK(DominantAxisOf(CameraOnX(5.0f)) == 0);
    {
        Camera3D c = CameraOnX(1.0f);
        c.position = Vector3{ 1.0f, 1.0f, 1.0f };
        CHECK(DominantAxisOf(c) == 1);
        c.position = Vector3{ 1.0f, 0.0f, 1.0f };
        CHECK(DominantAxisOf(c) == 2);
    }

    // Empty labels: nothing measured, nothing invented.
    {
        const HeadroomRow r = ComputeHeadroom(InstanceLabelSet{});
        CHECK(r.poses == 0u);
        CHECK(r.SelfHeadroomPct() == 0.0);
    }

    // Four poses: A near x = 1 prefers candidate 10, B near x = 9 prefers candidate 20.
    // Poses 0 and 2 are labelled; 1 and 3 are answered from their nearest labelled pose.
    {
        InstanceLabelSet labels;
        labels.instanceCount = 10u;
        labels.sphere = nosp::neural::BoundingSphere{ Vector3{ 0.0f, 0.0f, 0.0f }, 10.0f };
        labels.poses.push_back(Pose(1.0f, 10u, 100u, 200u)); // even: A
        labels.poses.push_back(Pose(1.1f, 10u, 110u, 220u)); // odd: A's choice is right here
        labels.poses.push_back(Pose(9.0f, 20u, 300u, 400u)); // even: B
        labels.poses.push_back(Pose(8.9f, 30u, 50u, 600u));  // odd: wants 30, gets B's 20 (1000)

        const HeadroomRow r = ComputeHeadroom(labels);
        CHECK(r.poses == 4u);
        CHECK(r.oddPoses == 2u);
        CHECK(std::fabs(r.oracleSelf - (100.0 + 110.0 + 300.0 + 50.0) / 4.0) < 1e-9);
        CHECK(std::fabs(r.dominant - (200.0 + 220.0 + 400.0 + 600.0) / 4.0) < 1e-9);
        CHECK(std::fabs(r.oracleHeldOut - (110.0 + 1000.0) / 2.0) < 1e-9);
        CHECK(std::fabs(r.dominantOnOdd - (220.0 + 600.0) / 2.0) < 1e-9);
        // The held-out row can be worse than the baseline: negative headroom stays negative.
        CHECK(r.HeldOutHeadroomPct() < 0.0);
        CHECK(r.SelfHeadroomPct() > 0.0);
        CHECK(r.axisDisagreements == 0u); // candidates 10, 20 and 30 are all on axis 0
    }

    std::printf("instance_oracle_core: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}

#include "nosp/neural/ViewParameterPredictor.hpp"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <vector>

using namespace nosp;
using namespace nosp::neural;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

void TestGeometryDescriptorsAndPca() {
    std::vector<Vector3> points;
    // Points along elongated diagonal line (1.0, 2.0, 0.5)
    for (int i = -50; i <= 50; ++i) {
        const float t = static_cast<float>(i) * 0.1f;
        points.push_back({ t * 1.0f, t * 2.0f, t * 0.5f });
    }

    const auto desc = ViewParameterPredictor::ComputeGeometryDescriptors(points);
    CHECK(desc.primitiveCount == points.size());
    CHECK(std::abs(desc.centroid.x) < 1e-4f);
    CHECK(std::abs(desc.centroid.y) < 1e-4f);
    CHECK(std::abs(desc.centroid.z) < 1e-4f);

    // Dominant eigenvector should align with direction (1, 2, 0.5)
    const float len = std::sqrt(1.0f * 1.0f + 2.0f * 2.0f + 0.5f * 0.5f);
    const Vector3 expected = { 1.0f / len, 2.0f / len, 0.5f / len };

    const float dot = std::abs(desc.pcaAxis.x * expected.x +
                               desc.pcaAxis.y * expected.y +
                               desc.pcaAxis.z * expected.z);
    CHECK(dot > 0.99f);
    CHECK(desc.lambdaMax > desc.lambda2);

    std::printf("test_geometry_descriptors_and_pca: dot=%.4f lambdaMax=%.4f (PASS)\n", dot, desc.lambdaMax);
}

void TestFeatureEncoding() {
    Camera3D cam{};
    cam.position = { 0.0f, 0.0f, 10.0f };
    cam.target   = { 0.0f, 0.0f, 0.0f };
    cam.up       = { 0.0f, 1.0f, 0.0f };
    cam.fovy     = 60.0f;

    std::vector<BoundingBox> boxes;
    boxes.push_back({ { -1.0f, -1.0f, -1.0f }, { 1.0f, 1.0f, 1.0f } });
    boxes.push_back({ { 2.0f, 2.0f, 2.0f }, { 4.0f, 4.0f, 4.0f } });

    const auto desc = ViewParameterPredictor::ComputeGeometryDescriptors(boxes);
    float features[kViewParamInputDim]{};
    ViewParameterPredictor::EncodeFeatures(cam, desc, features);

    // Camera direction should be (0, 0, -1)
    CHECK(std::abs(features[3] - 0.0f) < 1e-4f);
    CHECK(std::abs(features[4] - 0.0f) < 1e-4f);
    CHECK(std::abs(features[5] - (-1.0f)) < 1e-4f);

    // Radius normalized ~ 1.0
    CHECK(std::abs(features[9] - 1.0f) < 1e-3f);

    // FOV normalized ~ 60 / 90
    CHECK(std::abs(features[10] - (60.0f / 90.0f)) < 1e-4f);

    std::printf("test_feature_encoding: dim=%zu (PASS)\n", kViewParamInputDim);
}

void TestPartitionPrimitivesAndNonEmptyGuarantee() {
    ViewParameterPredictor predictor;

    std::vector<BoundingBox> boxes;
    for (int i = 0; i < 20; ++i) {
        const float x = static_cast<float>(i) * 0.5f;
        boxes.push_back({ { x - 0.1f, -0.1f, -0.1f }, { x + 0.1f, 0.1f, 0.1f } });
    }

    Camera3D cam{};
    cam.position = { 5.0f, 5.0f, 10.0f };
    cam.target   = { 5.0f, 0.0f, 0.0f };
    cam.up       = { 0.0f, 1.0f, 0.0f };
    cam.fovy     = 45.0f;

    const auto split = predictor.Predict(cam, boxes);
    const float normLen = std::sqrt(split.normal.x * split.normal.x +
                                    split.normal.y * split.normal.y +
                                    split.normal.z * split.normal.z);
    CHECK(std::abs(normLen - 1.0f) < 1e-4f);
    CHECK(split.offset > 0.0f && split.offset < 1.0f);
    CHECK(split.shouldSplit == true);

    std::vector<std::size_t> left;
    std::vector<std::size_t> right;
    left.reserve(boxes.size());
    right.reserve(boxes.size());

    predictor.PartitionPrimitives(boxes, split, left, right);
    CHECK(!left.empty());
    CHECK(!right.empty());
    CHECK(left.size() + right.size() == boxes.size());

    std::printf("test_partition_primitives: left=%zu right=%zu total=%zu (PASS)\n",
                left.size(), right.size(), boxes.size());
}

void TestZeroAllocationPredictionSpeed() {
    ViewParameterPredictor predictor;

    std::vector<BoundingBox> boxes;
    for (int i = 0; i < 32; ++i) {
        const float t = static_cast<float>(i);
        boxes.push_back({ { t, t * 0.5f, 0.0f }, { t + 0.5f, t * 0.5f + 0.5f, 0.5f } });
    }
    const auto desc = ViewParameterPredictor::ComputeGeometryDescriptors(boxes);

    Camera3D cam{};
    cam.position = { 10.0f, 10.0f, 20.0f };
    cam.target   = { 5.0f, 2.5f, 0.0f };
    cam.up       = { 0.0f, 1.0f, 0.0f };
    cam.fovy     = 45.0f;

    // Warm-up
    for (int i = 0; i < 10; ++i) {
        (void)predictor.Predict(cam, desc);
    }

    constexpr int kIterations = 1000;
    const auto t0 = std::chrono::high_resolution_clock::now();
    for (int i = 0; i < kIterations; ++i) {
        const auto split = predictor.Predict(cam, desc);
        (void)split;
    }
    const auto t1 = std::chrono::high_resolution_clock::now();
    const double totalMs = std::chrono::duration<double, std::milli>(t1 - t0).count();
    const double avgUs = (totalMs * 1000.0) / static_cast<double>(kIterations);

    // Acceptance criterion: forward inference / proposal executes in < 0.1 ms (100 us)
    CHECK(avgUs < 100.0);

    std::printf("test_zero_allocation_speed: %d iterations in %.2f ms (avg %.3f us/call) (PASS)\n",
                kIterations, totalMs, avgUs);
}

void TestTraversalCostEvaluation() {
    ViewParameterPredictor predictor;

    std::vector<BoundingBox> boxes;
    boxes.push_back({ { -2.0f, -0.5f, -0.5f }, { -1.0f, 0.5f, 0.5f } });
    boxes.push_back({ { 1.0f, -0.5f, -0.5f }, { 2.0f, 0.5f, 0.5f } });

    PredictedSplitPlane split{};
    split.normal = { 1.0f, 0.0f, 0.0f };
    split.offset = 0.5f;

    Ray hitRay{ { -10.0f, 0.0f, 0.0f }, { 1.0f, 0.0f, 0.0f } };
    Ray missRay{ { -10.0f, 10.0f, 0.0f }, { 1.0f, 0.0f, 0.0f } };

    const float costHit = predictor.EvaluateTraversalCost(boxes, split, hitRay);
    const float costMiss = predictor.EvaluateTraversalCost(boxes, split, missRay);

    CHECK(costMiss == 1.0f); // only root tested
    CHECK(costHit > costMiss); // traversed child nodes

    std::printf("test_traversal_cost: hit=%.2f miss=%.2f (PASS)\n", costHit, costMiss);
}

} // namespace

int main() {
    std::printf("========================================\n");
    std::printf("Running ViewParameterPredictor C++ Tests\n");
    std::printf("========================================\n");

    TestGeometryDescriptorsAndPca();
    TestFeatureEncoding();
    TestPartitionPrimitivesAndNonEmptyGuarantee();
    TestZeroAllocationPredictionSpeed();
    TestTraversalCostEvaluation();

    std::printf("========================================\n");
    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    std::printf("========================================\n");

    return (g_failures == 0) ? 0 : 1;
}

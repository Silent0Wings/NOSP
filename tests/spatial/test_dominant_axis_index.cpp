// DominantAxisIndex: the named dominant-axis baseline. It must reproduce the
// split that NOSPNeuralIndex::SetView chose before the predictor became
// mandatory (the rule is copied below as the golden), and its visible sets must
// equal BruteForceIndex's.

#include "nosp/spatial/DominantAxisIndex.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/spatial/SpatialIndex.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <random>
#include <type_traits>
#include <vector>

using nosp::neural::SplitPrediction;
using nosp::spatial::BruteForceIndex;
using nosp::spatial::DominantAxisIndex;
using nosp::spatial::DominantAxisPredictor;
using nosp::spatial::Frustum;
using nosp::spatial::NOSPNeuralIndex;

// The baseline is a concrete class: no copies, because its predictor is a
// member that the base points at.
static_assert(!std::is_copy_constructible_v<DominantAxisIndex>, "DominantAxisIndex must not be copyable");
static_assert(!std::is_copy_assignable_v<DominantAxisIndex>, "DominantAxisIndex must not be copy-assignable");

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

/// The pre-change SetView rule, verbatim in effect: the axis of the largest
/// absolute view-direction component, ties to Y then Z, and offset 0.5.
int LegacyDominantAxis(const Camera3D& camera) {
    const Vector3 fwd = {
        camera.target.x - camera.position.x,
        camera.target.y - camera.position.y,
        camera.target.z - camera.position.z
    };
    const float ax = std::fabs(fwd.x);
    const float ay = std::fabs(fwd.y);
    const float az = std::fabs(fwd.z);

    int dominantAxis = 0;
    if (ay >= ax && ay >= az) {
        dominantAxis = 1;
    } else if (az >= ax && az >= ay) {
        dominantAxis = 2;
    }
    return dominantAxis;
}

float Component(const Vector3& v, int axis) {
    return axis == 0 ? v.x : (axis == 1 ? v.y : v.z);
}

Camera3D OrbitCamera(float angleRadians, float radius, float height) {
    Camera3D cam{};
    cam.position = Vector3{ radius * std::cos(angleRadians), height, radius * std::sin(angleRadians) };
    cam.target = Vector3{ 0.0f, 0.0f, 0.0f };
    cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    cam.projection = CAMERA_PERSPECTIVE;
    return cam;
}

Camera3D LookCamera(Vector3 position, Vector3 target) {
    Camera3D cam{};
    cam.position = position;
    cam.target = target;
    cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    cam.projection = CAMERA_PERSPECTIVE;
    return cam;
}

std::vector<BoundingBox> GenerateScene(std::size_t count, std::uint32_t seed) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> posDist(-40.0f, 40.0f);
    std::uniform_real_distribution<float> sizeDist(0.5f, 3.0f);

    std::vector<BoundingBox> boxes(count);
    for (std::size_t i = 0; i < count; ++i) {
        const float cx = posDist(rng);
        const float cy = posDist(rng);
        const float cz = posDist(rng);
        const float sx = sizeDist(rng);
        const float sy = sizeDist(rng);
        const float sz = sizeDist(rng);
        boxes[i] = BoundingBox{ Vector3{ cx - sx, cy - sy, cz - sz }, Vector3{ cx + sx, cy + sy, cz + sz } };
    }
    return boxes;
}

bool SameSet(std::vector<std::size_t> a, std::vector<std::size_t> b) {
    std::sort(a.begin(), a.end());
    std::sort(b.begin(), b.end());
    return a == b;
}

/// G: over 64 orbit poses the baseline's axis, offset and sub-volume membership
/// match the legacy rule, and its visible set matches BruteForceIndex.
void TestIdenticalToLegacySetView() {
    constexpr int kPoses = 64;
    constexpr float kRadius = 60.0f;
    constexpr float kHeight = 15.0f;
    constexpr float kAspect = 16.0f / 9.0f;
    constexpr float kNear = 0.1f;
    constexpr float kFar = 500.0f;
    const float kTwoPi = 6.28318530717959f;

    const auto boxes = GenerateScene(400, 77);
    BruteForceIndex oracle;
    oracle.Build(boxes);
    DominantAxisIndex index;
    index.Build(boxes);

    // Scene extent along each axis, as the sub-volume rule uses it.
    BoundingBox scene{ boxes[0].min, boxes[0].max };
    for (const auto& b : boxes) {
        scene.min = Vector3{ std::min(scene.min.x, b.min.x), std::min(scene.min.y, b.min.y), std::min(scene.min.z, b.min.z) };
        scene.max = Vector3{ std::max(scene.max.x, b.max.x), std::max(scene.max.y, b.max.y), std::max(scene.max.z, b.max.z) };
    }

    std::vector<std::size_t> oracleVisible;
    std::vector<std::size_t> indexVisible;
    bool sawPartial = false;

    for (int i = 0; i < kPoses; ++i) {
        const float angle = kTwoPi * static_cast<float>(i) / static_cast<float>(kPoses);
        const Camera3D cam = OrbitCamera(angle, kRadius, kHeight);

        index.SetView(cam);
        const int axis = LegacyDominantAxis(cam);
        CHECK(index.GetActiveSplit().axis == axis);
        CHECK(index.GetActiveSplit().offset == 0.5f);

        // Membership rule of the sub-volumes: left if the box reaches down to the
        // plane, right if it reaches up to it.
        const float lo = Component(scene.min, axis);
        const float hi = Component(scene.max, axis);
        const float coord = lo + 0.5f * (hi - lo);
        std::size_t left = 0;
        std::size_t right = 0;
        for (const auto& b : boxes) {
            if (Component(b.min, axis) <= coord) ++left;
            if (Component(b.max, axis) >= coord) ++right;
        }
        CHECK(index.GetLeftCount() == left);
        CHECK(index.GetRightCount() == right);

        const Frustum frustum = nosp::render::MakeFrustumFromCamera(cam, kAspect, kNear, kFar);
        oracleVisible.clear();
        indexVisible.clear();
        oracle.Query(frustum, oracleVisible);
        index.Query(frustum, indexVisible);
        if (!oracleVisible.empty() && oracleVisible.size() < boxes.size()) sawPartial = true;
        CHECK(SameSet(indexVisible, oracleVisible));
    }

    CHECK(sawPartial);
    CHECK(index.GetTelemetry().inferenceCalls == static_cast<std::uint64_t>(kPoses));
    CHECK(index.GetTelemetry().rejectedPredictions == 0);
}

/// G: the predictor on its own answers the legacy axis, offset 0.5, valid.
void TestPredictorAnswersLegacyRule() {
    std::array<float, nosp::neural::PoseTensorEncoder::kBaseFeatureDim> features{};
    DominantAxisPredictor predictor;
    for (int i = 0; i < 32; ++i) {
        const float angle = 0.2f * static_cast<float>(i);
        const Camera3D cam = OrbitCamera(angle, 50.0f, 5.0f * static_cast<float>(i % 7) - 15.0f);
        predictor.SetCamera(cam);
        SplitPrediction out{};
        CHECK(predictor.Predict(features, out));
        CHECK(out.valid);
        CHECK(out.axis == LegacyDominantAxis(cam));
        CHECK(out.offset == 0.5f);
    }
    CHECK(std::strcmp(predictor.Name(), "DominantAxis") == 0);
}

/// G: the tie-breaking order (Y before Z before X, degenerate view -> Y).
void TestTieBreakingMatchesLegacy() {
    struct Case {
        Vector3 position;
        Vector3 target;
        int expect;
    };
    const Case cases[] = {
        { { 0.0f, 0.0f, 0.0f }, { 1.0f, 1.0f, 0.0f }, 1 },    // |x| == |y|: Y
        { { 0.0f, 0.0f, 0.0f }, { 0.0f, 1.0f, 1.0f }, 1 },    // |y| == |z|: Y
        { { 0.0f, 0.0f, 0.0f }, { 1.0f, 0.0f, 1.0f }, 2 },    // |x| == |z|: Z
        { { 0.0f, 0.0f, 0.0f }, { 0.0f, 0.0f, 0.0f }, 1 },    // degenerate: all ties, Y
        { { 0.0f, 0.0f, 0.0f }, { -3.0f, 2.0f, -5.0f }, 2 },  // Z dominant
    };

    const std::vector<BoundingBox> boxes = {
        BoundingBox{ { -1.0f, -1.0f, -1.0f }, { 1.0f, 1.0f, 1.0f } },
        BoundingBox{ { 4.0f, 4.0f, 4.0f }, { 6.0f, 6.0f, 6.0f } },
    };
    for (const Case& c : cases) {
        const Camera3D cam = LookCamera(c.position, c.target);
        CHECK(LegacyDominantAxis(cam) == c.expect);

        DominantAxisIndex index;
        index.Build(boxes);
        index.SetView(cam);
        CHECK(index.GetActiveSplit().axis == c.expect);
    }
}

/// The baseline is a real NOSPNeuralIndex (so the harness's dynamic_cast and the
/// repartition telemetry still apply) and reports its own name.
void TestIsNOSPNeuralIndexWithOwnName() {
    DominantAxisIndex index;
    const nosp::spatial::SpatialIndex* base = &index;
    CHECK(dynamic_cast<const NOSPNeuralIndex*>(base) != nullptr);
    CHECK(std::strcmp(index.Name(), "DominantAxisIndex") == 0);
    CHECK(std::strcmp(base->Name(), "DominantAxisIndex") == 0);
}

} // namespace

int main() {
    std::printf("Running dominant-axis index unit tests...\n");

    TestIdenticalToLegacySetView();
    TestPredictorAnswersLegacyRule();
    TestTieBreakingMatchesLegacy();
    TestIsNOSPNeuralIndexWithOwnName();

    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}

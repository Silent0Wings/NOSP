// OracleSplitPredictor and NOSPOracleIndex: the oracle answers a SetView with the
// label argmin of the nearest labelled pose. Checks: on a labelled pose the split is
// the label argmin (and the live recount agrees: no candidate is cheaper); a nearby
// camera maps to its neighbour; refusals; the index's visible sets equal
// BruteForceIndex's for the oracle, the dominant-axis baseline and a fixed predictor;
// a foreign instance set is refused at Build.

#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/spatial/DominantAxisIndex.hpp"
#include "nosp/spatial/InstanceCullingLabeler.hpp"
#include "nosp/spatial/NOSPNeuralIndex.hpp"
#include "nosp/spatial/OracleSplitPredictor.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/neural/PoseTensorEncoder.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <memory>
#include <span>
#include <random>
#include <stdexcept>
#include <type_traits>
#include <vector>

using nosp::math::Frustum;
using nosp::neural::PoseTensorEncoder;
using nosp::neural::SplitPrediction;
using nosp::spatial::BruteForceIndex;
using nosp::spatial::CandidateAxis;
using nosp::spatial::CandidateCount;
using nosp::spatial::CandidateOffset;
using nosp::spatial::CandidateOffsetIndex;
using nosp::spatial::CountCandidate;
using nosp::spatial::DominantAxisIndex;
using nosp::spatial::InstanceLabelSet;
using nosp::spatial::LabelFrustum;
using nosp::spatial::LabelInstanceCulling;
using nosp::spatial::NOSPNeuralIndex;
using nosp::spatial::NOSPOracleIndex;
using nosp::spatial::OracleSplitPredictor;
using nosp::SpatialSplit;

static_assert(!std::is_copy_constructible_v<NOSPOracleIndex>, "NOSPOracleIndex must not be copyable");
static_assert(!std::is_copy_assignable_v<NOSPOracleIndex>, "NOSPOracleIndex must not be copy-assignable");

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

constexpr float kAspect = 16.0f / 9.0f;
constexpr float kNear = 0.1f;
constexpr float kFar = 500.0f;

std::vector<BoundingBox> SeededScene(std::size_t count, std::uint32_t seed, float extent) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> posDist(-extent, extent);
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

Camera3D OrbitCamera(float angleRadians, float radius, float height) {
    Camera3D cam{};
    cam.position = Vector3{ radius * std::cos(angleRadians), height, radius * std::sin(angleRadians) };
    cam.target = Vector3{ 0.0f, 0.0f, 0.0f };
    cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    cam.projection = CAMERA_PERSPECTIVE;
    return cam;
}

std::vector<Camera3D> OrbitPoses(int count, float radius, float height) {
    std::vector<Camera3D> poses;
    for (int i = 0; i < count; ++i) {
        poses.push_back(OrbitCamera(6.28318530718f * float(i) / float(count), radius, height));
    }
    return poses;
}

/// Argmin of a labelled pose, written out here (first minimum wins).
std::size_t LabelArgmin(const nosp::spatial::PoseLabel& label) {
    std::size_t best = 0;
    std::uint64_t bestCost = static_cast<std::uint64_t>(label.aabbTests[0]) + label.visibleCount;
    for (std::size_t c = 1; c < label.aabbTests.size(); ++c) {
        const std::uint64_t cost = static_cast<std::uint64_t>(label.aabbTests[c]) + label.visibleCount;
        if (cost < bestCost) {
            bestCost = cost;
            best = c;
        }
    }
    return best;
}

std::vector<std::size_t> SortedQuery(const nosp::spatial::SpatialIndex& index, const Frustum& frustum) {
    std::vector<std::size_t> out;
    index.Query(frustum, out);
    std::sort(out.begin(), out.end());
    return out;
}

/// Feature vector of \p camera in the labels' sphere (what SetView encodes).
std::array<float, PoseTensorEncoder::kBaseFeatureDim> FeaturesOf(const Camera3D& camera, const InstanceLabelSet& labels) {
    return PoseTensorEncoder::EncodeBase(camera, labels.sphere);
}

// Fixed-answer predictor for the parity check (a predictor the index does not know about).
class FixedPredictor final : public nosp::neural::SplitPredictor {
public:
    bool Predict(std::span<const float> /*features*/, SplitPrediction& out) override {
        out.axis = 2;
        out.offset = 0.3f;
        out.valid = true;
        return true;
    }
    [[nodiscard]] const char* Name() const noexcept override { return "Fixed"; }
};

// ---------------------------------------------------------------------------

/// U: on each labelled pose the predictor answers the label argmin, the nearest
/// labelled pose is the pose itself, and the live recount agrees (no candidate is cheaper).
void TestAnswersLabelArgminOnLabelledPoses() {
    const std::vector<BoundingBox> boxes = SeededScene(150, 1234u, 20.0f);
    const std::vector<Camera3D> poses = OrbitPoses(5, 60.0f, 15.0f);
    auto labels = std::make_shared<InstanceLabelSet>(LabelInstanceCulling(boxes, poses, LabelFrustum{ kAspect, kNear, kFar }));

    OracleSplitPredictor oracle(labels);
    CHECK(oracle.Ready());
    CHECK(oracle.LabelledPoseCount() == poses.size());
    CHECK(std::strcmp(oracle.Name(), "NOSPOracle") == 0);

    for (std::size_t p = 0; p < poses.size(); ++p) {
        const std::array<float, PoseTensorEncoder::kBaseFeatureDim> features = FeaturesOf(poses[p], *labels);
        SplitPrediction out{};
        CHECK(oracle.Predict(features, out));
        CHECK(out.valid);

        const std::size_t argmin = LabelArgmin(labels->poses[p]);
        CHECK(out.axis == CandidateAxis(argmin));
        CHECK(out.offset == CandidateOffset(CandidateOffsetIndex(argmin)));
        CHECK(oracle.LastNearestPose() == p);
        CHECK(oracle.LastNearestDistanceSq() == 0.0f);
        CHECK(oracle.ArgminCandidateOf(p) == argmin);

        // Live check, independent of the stored labels: the chosen split is no more
        // expensive than any other candidate for this camera.
        const Frustum frustum = nosp::render::MakeFrustumFromCamera(poses[p], kAspect, kNear, kFar);
        const BoundingBox scene = nosp::spatial::SceneBoundsOf(boxes);
        const CandidateCount chosen = CountCandidate(boxes, scene, SpatialSplit{ out.axis, out.offset }, frustum);
        const std::uint64_t chosenCost = static_cast<std::uint64_t>(chosen.aabbTests) + chosen.returned;
        for (std::size_t c = 0; c < nosp::spatial::kCandidateCount; ++c) {
            const CandidateCount other = CountCandidate(boxes, scene,
                SpatialSplit{ CandidateAxis(c), CandidateOffset(CandidateOffsetIndex(c)) }, frustum);
            CHECK(chosenCost <= static_cast<std::uint64_t>(other.aabbTests) + other.returned);
        }
    }
}

/// U: a camera a little away from a labelled pose gets that pose's answer (nearest neighbour).
void TestNearestNeighbourForUnlabelledCamera() {
    const std::vector<BoundingBox> boxes = SeededScene(150, 77u, 20.0f);
    const std::vector<Camera3D> poses = OrbitPoses(6, 60.0f, 15.0f);
    auto labels = std::make_shared<InstanceLabelSet>(LabelInstanceCulling(boxes, poses, LabelFrustum{ kAspect, kNear, kFar }));
    OracleSplitPredictor oracle(labels);

    for (std::size_t p = 0; p < poses.size(); ++p) {
        Camera3D nudged = poses[p];
        nudged.position.x += 1.0e-3f;
        SplitPrediction out{};
        CHECK(oracle.Predict(FeaturesOf(nudged, *labels), out));
        CHECK(oracle.LastNearestPose() == p);
        CHECK(out.axis == CandidateAxis(LabelArgmin(labels->poses[p])));
        CHECK(oracle.LastNearestDistanceSq() > 0.0f);
    }
}

/// N: no labels, a wrong feature length or non-finite features are refused without output.
void TestRefusals() {
    OracleSplitPredictor empty(nullptr);
    CHECK(!empty.Ready());
    SplitPrediction out{};
    const std::array<float, PoseTensorEncoder::kBaseFeatureDim> zeros{};
    CHECK(!empty.Predict(zeros, out));
    CHECK(!out.valid);

    const std::vector<BoundingBox> boxes = SeededScene(60, 3u, 10.0f);
    auto labels = std::make_shared<InstanceLabelSet>(
        LabelInstanceCulling(boxes, OrbitPoses(3, 40.0f, 8.0f), LabelFrustum{ kAspect, kNear, kFar }));
    OracleSplitPredictor oracle(labels);

    const std::array<float, PoseTensorEncoder::kFourierFeatureDim> wrongSize{};
    SplitPrediction shortOut{};
    CHECK(!oracle.Predict(std::span<const float>(wrongSize.data(), wrongSize.size()), shortOut));
    CHECK(!shortOut.valid);

    std::array<float, PoseTensorEncoder::kBaseFeatureDim> nan{};
    nan.fill(std::nanf(""));
    SplitPrediction nanOut{};
    CHECK(!oracle.Predict(nan, nanOut));
    CHECK(!nanOut.valid);
}

/// U: NOSPOracleIndex drives NOSPNeuralIndex through the oracle: SetView applies the
/// label argmin on every labelled pose, no answer is rejected, and the visible sets
/// equal BruteForceIndex's for every pose.
void TestOracleIndexParity() {
    const std::vector<BoundingBox> boxes = SeededScene(1000, 20261006u, 20.0f);
    const std::vector<Camera3D> poses = OrbitPoses(64, 60.0f, 15.0f);
    auto labels = std::make_shared<InstanceLabelSet>(LabelInstanceCulling(boxes, poses, LabelFrustum{ kAspect, kNear, kFar }));

    BruteForceIndex truth;
    truth.Build(boxes);
    NOSPOracleIndex index(labels);
    index.Build(boxes);
    CHECK(std::strcmp(index.Name(), "NOSPOracle") == 0);

    for (std::size_t p = 0; p < poses.size(); ++p) {
        index.SetView(poses[p]);
        const SpatialSplit split = index.GetActiveSplit();
        const std::size_t argmin = LabelArgmin(labels->poses[p]);
        CHECK(split.axis == CandidateAxis(argmin));
        CHECK(split.offset == CandidateOffset(CandidateOffsetIndex(argmin)));

        const Frustum frustum = nosp::render::MakeFrustumFromCamera(poses[p], kAspect, kNear, kFar);
        CHECK(SortedQuery(index, frustum) == SortedQuery(truth, frustum));
    }
    CHECK(index.GetTelemetry().rejectedPredictions == 0);
    CHECK(index.GetTelemetry().inferenceCalls == poses.size());
}

/// N: the oracle index refuses a foreign instance set and a missing label set at Build.
void TestBuildRefusesForeignScene() {
    const std::vector<BoundingBox> boxes = SeededScene(80, 5u, 10.0f);
    const std::vector<BoundingBox> other = SeededScene(80, 6u, 10.0f);
    auto labels = std::make_shared<InstanceLabelSet>(
        LabelInstanceCulling(boxes, OrbitPoses(3, 40.0f, 8.0f), LabelFrustum{ kAspect, kNear, kFar }));

    bool threw = false;
    NOSPOracleIndex mismatched(labels);
    try {
        mismatched.Build(other);
    } catch (const std::invalid_argument&) {
        threw = true;
    }
    CHECK(threw);

    bool threwNull = false;
    NOSPOracleIndex unlabelled(nullptr);
    try {
        unlabelled.Build(boxes);
    } catch (const std::invalid_argument&) {
        threwNull = true;
    }
    CHECK(threwNull);

    NOSPOracleIndex matching(labels);
    bool threwMatch = false;
    try {
        matching.Build(boxes);
    } catch (const std::invalid_argument&) {
        threwMatch = true;
    }
    CHECK(!threwMatch);
}

/// P: the oracle, the dominant-axis baseline and a fixed predictor all give the
/// BruteForce visible set for 64 poses over 1k instances (the plan's G check).
void TestParityAllPredictors() {
    const std::vector<BoundingBox> boxes = SeededScene(1000, 4711u, 20.0f);
    const std::vector<Camera3D> poses = OrbitPoses(64, 60.0f, 15.0f);
    auto labels = std::make_shared<InstanceLabelSet>(LabelInstanceCulling(boxes, poses, LabelFrustum{ kAspect, kNear, kFar }));

    BruteForceIndex truth;
    truth.Build(boxes);
    NOSPOracleIndex oracle(labels);
    oracle.Build(boxes);
    DominantAxisIndex dominant;
    dominant.Build(boxes);
    FixedPredictor fixedPredictor;
    NOSPNeuralIndex fixedIndex(&fixedPredictor);
    fixedIndex.Build(boxes);

    for (const Camera3D& pose : poses) {
        const Frustum frustum = nosp::render::MakeFrustumFromCamera(pose, kAspect, kNear, kFar);
        const std::vector<std::size_t> expected = SortedQuery(truth, frustum);

        oracle.SetView(pose);
        dominant.SetView(pose);
        fixedIndex.SetView(pose);
        CHECK(SortedQuery(oracle, frustum) == expected);
        CHECK(SortedQuery(dominant, frustum) == expected);
        CHECK(SortedQuery(fixedIndex, frustum) == expected);
    }
}

} // namespace

int main() {
    std::printf("Running oracle split predictor tests...\n");

    TestAnswersLabelArgminOnLabelledPoses();
    TestNearestNeighbourForUnlabelledCamera();
    TestRefusals();
    TestOracleIndexParity();
    TestBuildRefusesForeignScene();
    TestParityAllPredictors();

    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}

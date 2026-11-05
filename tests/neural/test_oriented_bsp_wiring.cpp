// oriented-bsp-builder Stage 2: the proposer path of OrientedBSPBuilder, the
// ViewParameterPredictor wiring and the DynamicPartitionController sink.
//
//   T1 the proposer is asked once per node that may split, with that node's primitives.
//   T2 every proposal is sanitized: a hostile proposer still yields a valid tree, equal
//      to the array path given the same answers, and Update() does not ask again.
//   T3 predictor wiring (analytic PCA mode, no model file): valid tree, the predicted
//      split is used, deterministic, oracle parity, no allocation after Reserve.
//   T4 controller sink: OFF by default and byte-identical when off AND when on, since
//      it only builds beside the FlatBVH; when on it builds per neural refit, not for SAH.

#include "nosp/neural/DynamicPartitionController.hpp"
#include "nosp/neural/OrientedBSPWiring.hpp"
#include "nosp/neural/ViewParameterPredictor.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/spatial/OrientedBSPBuilder.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "../NoAllocTestHarness.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <limits>
#include <random>
#include <span>
#include <utility>
#include <vector>

using nosp::neural::DynamicPartitionController;
using nosp::neural::ModelSource;
using nosp::neural::OrientedBSPController;
using nosp::neural::PredictedSplitPlane;
using nosp::neural::SplitPrediction;
using nosp::neural::SplitPredictor;
using nosp::neural::ToOrientedParams;
using nosp::neural::ViewParameterPredictor;
using nosp::neural::ViewParameterPredictorConfig;
using nosp::neural::ViewPredictorProposer;
using nosp::spatial::BruteForceIndex;
using nosp::spatial::OrientedBSPBuilder;
using nosp::spatial::OrientedBSPNode;
using nosp::spatial::OrientedBuildMode;
using nosp::spatial::OrientedBuildReport;
using nosp::spatial::OrientedSplitParams;
using nosp::spatial::OrientedSplitProposer;
using nosp::spatial::Triangle;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                              \
    do {                                                                         \
        ++g_checks;                                                              \
        if (!(cond)) {                                                           \
            ++g_failures;                                                        \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
        }                                                                        \
    } while (0)

std::vector<BoundingBox> MakeBoxes(std::size_t n, std::uint32_t seed) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> pos(-10.0f, 10.0f);
    std::uniform_real_distribution<float> half(0.05f, 0.5f);
    std::vector<BoundingBox> boxes;
    boxes.reserve(n);
    for (std::size_t i = 0; i < n; ++i) {
        const float x = pos(rng), y = pos(rng), z = pos(rng), h = half(rng);
        boxes.push_back(BoundingBox{ { x - h, y - h, z - h }, { x + h, y + h, z + h } });
    }
    return boxes;
}

Camera3D MakeCamera() {
    Camera3D cam{};
    cam.position = { 20.0f, 8.0f, 15.0f };
    cam.target = { 0.0f, 0.0f, 0.0f };
    cam.up = { 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    cam.projection = CAMERA_PERSPECTIVE;
    return cam;
}

/// Leaves hold every primitive once, and every internal node has two children.
bool TreeIsValid(const OrientedBSPBuilder& tree, std::size_t primitiveCount) {
    if (!tree.Report().valid || tree.PrimIndices().size() != primitiveCount) return false;
    std::vector<std::uint8_t> seen(primitiveCount, 0);
    std::size_t covered = 0;
    for (const OrientedBSPNode& node : tree.Nodes()) {
        if (node.count == 0) {
            if (node.childOrFirst + 1u >= tree.Nodes().size()) return false;
            continue;
        }
        for (std::uint32_t k = 0; k < node.count; ++k) {
            const std::uint32_t id = tree.PrimIndices()[node.childOrFirst + k];
            if (id >= primitiveCount || seen[id] != 0) return false;
            seen[id] = 1;
            ++covered;
        }
    }
    return covered == primitiveCount;
}

/// Records what it is asked, and answers from a fixed list.
class RecordingProposer final : public OrientedSplitProposer {
public:
    explicit RecordingProposer(std::vector<OrientedSplitParams> answers) : answers_(std::move(answers)) {}

    OrientedSplitParams Propose(std::uint32_t nodeId, std::span<const std::uint32_t> primIds,
                                const BoundingBox& nodeBox) noexcept override {
        (void)nodeBox;
        ++calls;
        if (nodeId < askedSize.size()) askedSize[nodeId] = primIds.size();
        return nodeId < answers_.size() ? answers_[nodeId] : OrientedSplitParams{};
    }

    std::vector<std::size_t> askedSize = std::vector<std::size_t>(4096, 0);
    int calls = 0;

private:
    std::vector<OrientedSplitParams> answers_;
};

void TestProposerSeesEachNodesPrimitives() {
    const std::vector<BoundingBox> boxes = MakeBoxes(256, 11);
    RecordingProposer proposer({});
    OrientedBSPBuilder builder;
    const OrientedBuildReport report = builder.Build(boxes, proposer);
    CHECK(TreeIsValid(builder, boxes.size()));
    CHECK(proposer.askedSize[0] == boxes.size());
    // Asked only for nodes that may split: internal nodes, never a bucket leaf.
    std::size_t internal = 0;
    for (const OrientedBSPNode& node : builder.Nodes()) internal += node.count == 0 ? 1 : 0;
    CHECK(static_cast<std::size_t>(proposer.calls) == internal + report.stopLeaves);
    CHECK(proposer.calls > 1);
    // The size a node was asked about is the number of primitives below it.
    for (std::size_t id = 0; id < builder.Nodes().size(); ++id) {
        const OrientedBSPNode& node = builder.Nodes()[id];
        if (node.count == 0) {
            const std::size_t left = proposer.askedSize[node.childOrFirst];
            const std::size_t right = proposer.askedSize[node.childOrFirst + 1];
            if (left != 0 && right != 0) CHECK(left + right == proposer.askedSize[id]);
        }
    }
}

void TestHostileProposerAndUpdate() {
    const float nan = std::numeric_limits<float>::quiet_NaN();
    const float inf = std::numeric_limits<float>::infinity();
    std::vector<OrientedSplitParams> hostile;
    std::mt19937 rng(7);
    std::uniform_real_distribution<float> unit(-1.0f, 1.0f);
    for (int i = 0; i < 1024; ++i) {
        OrientedSplitParams p;
        switch (i % 5) {
            case 0: p.normal = { nan, 1.0f, 0.0f }; p.offset = nan; p.splitProbability = 1.0f; break;
            case 1: p.normal = { 0.0f, 0.0f, 0.0f }; p.offset = inf; p.splitProbability = 0.9f; break;
            case 2: p.normal = { unit(rng), unit(rng), unit(rng) }; p.offset = 7.0f; p.splitProbability = 2.0f; break;
            case 3: p.normal = { unit(rng), unit(rng), unit(rng) }; p.offset = 0.5f; p.splitProbability = 0.8f; break;
            default: p.normal = { 1.0f, 0.0f, 0.0f }; p.offset = -3.0f; p.splitProbability = 0.7f; break;
        }
        hostile.push_back(p);
    }
    std::vector<BoundingBox> boxes = MakeBoxes(300, 23);

    RecordingProposer proposer(hostile);
    OrientedBSPBuilder viaProposer;
    const OrientedBuildReport report = viaProposer.Build(boxes, proposer);
    CHECK(TreeIsValid(viaProposer, boxes.size()));
    CHECK(report.normalFallbacks > 0);
    CHECK(report.predictedSplits > 0);

    // Same answers through the params array: the same tree, so the two paths agree.
    OrientedBSPBuilder viaArray;
    (void)viaArray.Build(boxes, hostile);
    CHECK(viaArray.Report().predictedSplits == report.predictedSplits);
    CHECK(viaArray.Report().nodeCount == report.nodeCount);
    CHECK(std::equal(viaArray.PrimIndices().begin(), viaArray.PrimIndices().end(),
                     viaProposer.PrimIndices().begin(), viaProposer.PrimIndices().end()));

    // Update rebuilds from the stored answers and does not ask again.
    const int callsBefore = proposer.calls;
    boxes[3] = BoundingBox{ { 50.0f, 50.0f, 50.0f }, { 51.0f, 51.0f, 51.0f } };
    viaProposer.Update(3, boxes[3]);
    CHECK(proposer.calls == callsBefore);
    CHECK(TreeIsValid(viaProposer, boxes.size()));

    // Modes and empty input behave as on the array path.
    RecordingProposer unused({});
    OrientedBSPBuilder bsp;
    CHECK(!bsp.Build(boxes, unused, OrientedBuildMode::Bsp).valid);
    CHECK(bsp.Nodes().empty());
    CHECK(unused.calls == 0);
    OrientedBSPBuilder empty;
    CHECK(empty.Build(std::span<const BoundingBox>{}, unused).valid);
    CHECK(empty.Nodes().empty() && unused.calls == 0);
}

void TestPredictorWiring() {
    PredictedSplitPlane plane;
    plane.normal = { 0.0f, 1.0f, 0.0f };
    plane.offset = 0.25f;
    plane.splitProbability = 0.75f;
    const OrientedSplitParams params = ToOrientedParams(plane);
    CHECK(params.normal.y == 1.0f && params.offset == 0.25f && params.splitProbability == 0.75f);

    const std::vector<BoundingBox> boxes = MakeBoxes(600, 31);
    ViewParameterPredictorConfig cfg;
    cfg.useDirectPcaFallback = true;
    const ViewParameterPredictor predictor(cfg);
    CHECK(predictor.IsInitialized());

    const Camera3D camera = MakeCamera();
    ViewPredictorProposer proposer(predictor, camera, boxes);
    OrientedBSPBuilder builder;
    const OrientedBuildReport report = builder.Build(boxes, proposer);
    CHECK(TreeIsValid(builder, boxes.size()));
    CHECK(report.predictedSplits > 0);
    CHECK(proposer.FailedPredictions() == 0);

    // Deterministic: a second run gives the same primitive order.
    ViewPredictorProposer again(predictor, camera, boxes);
    OrientedBSPBuilder twin;
    (void)twin.Build(boxes, again);
    CHECK(std::equal(builder.PrimIndices().begin(), builder.PrimIndices().end(), twin.PrimIndices().begin(),
                     twin.PrimIndices().end()));

    // Oracle parity through the SpatialIndex contract.
    BruteForceIndex oracle;
    oracle.Build(boxes);
    std::mt19937 rng(41);
    std::uniform_real_distribution<float> pos(-15.0f, 15.0f);
    int mismatches = 0;
    std::size_t visibleTotal = 0;
    for (int i = 0; i < 48; ++i) {
        Camera3D view = camera;
        view.position = { pos(rng), pos(rng), pos(rng) };
        view.target = { pos(rng), pos(rng), pos(rng) };
        const nosp::spatial::Frustum frustum = nosp::render::MakeFrustumFromCamera(view, 1.5f, 0.1f, 60.0f);
        if (nosp::render::IsDegenerateFrustum(frustum)) continue;
        std::vector<std::size_t> got, want;
        builder.QuerySorted(frustum, got);
        oracle.QuerySorted(frustum, want);
        visibleTotal += want.size();
        if (got != want) ++mismatches;
    }
    CHECK(mismatches == 0);
    CHECK(visibleTotal > 0);

    // No allocation in Build once everything is reserved (the analytic path).
    ViewPredictorProposer warm(predictor, camera, boxes);
    warm.Reserve(boxes.size());
    OrientedBSPBuilder reserved;
    reserved.Reserve(boxes.size());
    NOSP_EXPECT_NO_ALLOC((void)reserved.Build(boxes, warm));
}

class FixedPredictor final : public SplitPredictor {
public:
    bool Predict(std::span<const float>, SplitPrediction& out) override {
        out.axis = axis;
        out.offset = 0.5f;
        out.valid = true;
        return true;
    }
    [[nodiscard]] const char* Name() const noexcept override { return "fixed"; }
    int axis = 0;
};

std::vector<Triangle> MakeTriangles(const std::vector<BoundingBox>& boxes) {
    std::vector<Triangle> tris;
    tris.reserve(boxes.size());
    for (const BoundingBox& b : boxes) {
        Triangle t{};
        t.v0 = b.min;
        t.v1 = { b.max.x, b.min.y, b.min.z };
        t.v2 = { b.min.x, b.max.y, b.max.z };
        tris.push_back(t);
    }
    return tris;
}

bool SameTreeBytes(const nosp::spatial::FlatBVH& a, const nosp::spatial::FlatBVH& b) {
    return a.nodes.size() == b.nodes.size() && a.primIndices == b.primIndices &&
           std::memcmp(a.nodes.data(), b.nodes.data(), a.nodes.size() * sizeof(a.nodes[0])) == 0;
}

void TestControllerSink() {
    const std::vector<Triangle> tris = MakeTriangles(MakeBoxes(400, 53));
    const Camera3D camera = MakeCamera();

    FixedPredictor predictor;
    DynamicPartitionController off;
    off.SetPredictor(&predictor);
    DynamicPartitionController on;
    on.SetPredictor(&predictor);
    OrientedBSPController sink;
    sink.Reserve(tris.size());
    on.SetAcceptedSplitSink(&sink);

    for (int axis = 0; axis < 3; ++axis) {
        predictor.axis = axis;
        off.InvalidateRefit();
        on.InvalidateRefit();
        CHECK(off.Refit(tris, camera));
        CHECK(on.Refit(tris, camera));
        // The FlatBVH, the published split and the counters ignore the sink.
        CHECK(SameTreeBytes(off.CurrentTree(), on.CurrentTree()));
        CHECK(off.LastSplit().d == on.LastSplit().d);
        CHECK(off.Stats().neuralRefitCount == on.Stats().neuralRefitCount);
        CHECK(off.Stats().sahFallbackCount == on.Stats().sahFallbackCount);
        CHECK(off.Stats().refitCount == on.Stats().refitCount);

        // One oriented build per neural refit, rooted on the accepted plane.
        CHECK(sink.BuildCount() == static_cast<std::uint64_t>(axis + 1));
        CHECK(sink.FailedBuildCount() == 0);
        CHECK(TreeIsValid(sink.Tree(), tris.size()));
        CHECK(sink.Tree().Report().predictedSplits == 1);
        const OrientedBSPNode& root = sink.Tree().Nodes()[0];
        CHECK(root.axis == axis);
        CHECK(std::fabs(root.plane.offset - on.LastSplit().d) < 1e-3f);
    }

    // A SAH refit is not an accepted split: nothing is built.
    on.SetModelSource(ModelSource::BaselineSAH);
    on.InvalidateRefit();
    CHECK(!on.Refit(tris, camera));
    CHECK(sink.BuildCount() == 3);

    // No allocation in the sink once reserved.
    OrientedBSPController warm;
    warm.Reserve(tris.size());
    NOSP_EXPECT_NO_ALLOC(warm.OnAcceptedSplit(tris, 1, 0.5f));
    CHECK(warm.BuildCount() == 1);
}

} // namespace

int main() {
    std::printf("Running oriented-bsp-builder Stage 2 wiring tests...\n");
    std::fflush(nullptr); // warm stdio before any allocation-counting test

    TestProposerSeesEachNodesPrimitives();
    TestHostileProposerAndUpdate();
    TestPredictorWiring();
    TestControllerSink();

    const int harnessFailures = nosp::test::GetFailureCount();
    const int failures = g_failures + harnessFailures;
    std::printf("%d checks, %d failures (harness allocation violations: %d)\n", g_checks, failures, harnessFailures);
    return failures == 0 ? 0 : 1;
}

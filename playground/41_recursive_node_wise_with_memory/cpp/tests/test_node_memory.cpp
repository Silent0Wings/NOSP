// Tests for nosp::x41 (playground idea 41): the annotation walk against x38::WalkTree, labels on
// a node against the labeler from the root, and the measured node cost. The fixture is a small
// deterministic triangle soup and one camera.

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitFamily.hpp"
#include "nosp/x38/TreeWalk.hpp"
#include "nosp/x39/DeepTree.hpp"
#include "nosp/x41/NodeMemory.hpp"

#include <array>
#include <cstdint>
#include <cstdio>
#include <random>
#include <vector>

using namespace nosp;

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

using TreeNodes = std::array<spatial::FamilyTreeNode, spatial::kFamilyTreeInternalNodes>;
using TreeSpan = std::span<const spatial::FamilyTreeNode, spatial::kFamilyTreeInternalNodes>;

constexpr float kMinRatio = 0.05f;
constexpr std::uint32_t kGrid = 16;

std::vector<spatial::Triangle> Soup(std::uint32_t count) {
    std::mt19937 rng(41u);
    std::uniform_real_distribution<float> at(-1.0f, 1.0f);
    std::uniform_real_distribution<float> size(-0.05f, 0.05f);
    std::vector<spatial::Triangle> out(count);
    for (spatial::Triangle& tri : out) {
        const Vector3 c{ at(rng), at(rng), at(rng) };
        tri.v0 = { c.x + size(rng), c.y + size(rng), c.z + size(rng) };
        tri.v1 = { c.x + size(rng), c.y + size(rng), c.z + size(rng) };
        tri.v2 = { c.x + size(rng), c.y + size(rng), c.z + size(rng) };
    }
    return out;
}

Camera3D TestCamera() {
    Camera3D camera{};
    camera.position = { 3.0f, 1.0f, 2.0f };
    camera.target = { 0.0f, 0.0f, 0.0f };
    camera.up = { 0.0f, 1.0f, 0.0f };
    camera.fovy = 45.0f;
    camera.projection = CAMERA_PERSPECTIVE;
    return camera;
}

std::vector<Ray> Rays(const Camera3D& camera) {
    std::vector<Ray> rays;
    camera::ViewpointMetricProfiler::GenerateRayGrid(camera, kGrid, 1.0f, rays, 0);
    return rays;
}

spatial::FamilyTreeNode Axis(int axis, float t) {
    return spatial::FamilyTreeNode{ true, spatial::kFamilyIdAxis, { float(axis), t, 0.0f, 0.0f } };
}

spatial::EvaluatorConfig Evaluator() {
    spatial::EvaluatorConfig cfg{};
    cfg.rayGridResolution = kGrid;
    cfg.aspectRatio = 1.0f;
    return cfg;
}

spatial::HierarchicalLabelerConfig Labeler() {
    spatial::HierarchicalLabelerConfig cfg{};
    cfg.evaluator = Evaluator();
    cfg.minTriangleRatio = kMinRatio;
    return cfg;
}

x41::Annotations Annotate(const std::vector<spatial::Triangle>& tris, const Camera3D& camera, const std::vector<Ray>& rays,
                          const TreeNodes& nodes, const x41::AnnotateRequest& request) {
    return x41::AnnotateTree(tris, camera, rays, TreeSpan(nodes), kMinRatio, Labeler(), Evaluator(), request);
}

void TestWalkMatchesX38() {
    const auto tris = Soup(800);
    const Camera3D camera = TestCamera();
    const std::vector<Ray> rays = Rays(camera);
    TreeNodes nodes{};
    nodes[0] = Axis(0, 0.5f);
    nodes[1] = Axis(1, 0.4f);
    nodes[2] = Axis(2, 0.0f); // one-sided: refused, so no children
    nodes[3] = Axis(2, 0.6f);
    const x38::SceneFrame frame(tris);
    const auto walk = x38::WalkTree(frame, camera, rays, TreeSpan(nodes), kMinRatio);
    const auto notes = Annotate(tris, camera, rays, nodes, {});
    std::uint32_t reached = 0;
    for (const x41::NodeAnnotation& n : notes) reached += n.reached ? 1u : 0u;
    CHECK(reached == walk.size());
    bool sawRefused = false;
    for (const x38::WalkNode& n : walk) {
        CHECK(notes[n.slot].reached);
        CHECK(notes[n.slot].triCount == n.triCount);
        CHECK(notes[n.slot].rayCount == n.rayCount);
        CHECK(notes[n.slot].refused == n.refused);
        sawRefused = sawRefused || n.refused;
    }
    CHECK(sawRefused);
}

void TestLabelsLevelByLevelAreTheLabelersTree() {
    const auto tris = Soup(1500);
    const Camera3D camera = TestCamera();
    const std::vector<Ray> rays = Rays(camera);
    const spatial::HierarchicalLabelerConfig labeler = Labeler();
    const x39::DeepNodes deep = x39::LabelDeepAxisTree(tris, camera, spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris), rays, 3u, labeler);

    TreeNodes built{};
    for (std::int32_t depth = 0; depth < 3; ++depth) {
        x41::AnnotateRequest request;
        request.labelDepth = depth;
        const auto notes = Annotate(tris, camera, rays, built, request);
        for (std::uint32_t heap = 0; heap < spatial::kFamilyTreeInternalNodes; ++heap) {
            if (!notes[heap].reached || notes[heap].labelAxis == x41::kLabelNotAsked) continue;
            if (notes[heap].labelAxis != x41::kLabelNoSplit) built[heap] = Axis(notes[heap].labelAxis, notes[heap].labelT);
        }
    }
    std::uint32_t splits = 0;
    for (std::uint32_t heap = 0; heap < spatial::kFamilyTreeInternalNodes; ++heap) {
        CHECK(built[heap].present == deep[heap].present);
        if (!built[heap].present) continue;
        ++splits;
        CHECK(built[heap].params[0] == deep[heap].params[0]);
        CHECK(built[heap].params[1] == deep[heap].params[1]);
    }
    CHECK(splits >= 3u); // the fixture must exercise more than the root
}

void TestOnlyTheAskedDepthIsAnnotated() {
    const auto tris = Soup(800);
    const Camera3D camera = TestCamera();
    const std::vector<Ray> rays = Rays(camera);
    TreeNodes nodes{};
    nodes[0] = Axis(0, 0.5f);
    x41::AnnotateRequest request;
    request.labelDepth = 1;
    request.measureDepth = 0;
    const auto notes = Annotate(tris, camera, rays, nodes, request);
    CHECK(notes[0].labelAxis == x41::kLabelNotAsked); // it has a row, so it is not up for a label
    CHECK(notes[0].appliedCost >= 0.0f && notes[0].referenceCost >= 0.0f);
    CHECK(notes[1].labelAxis != x41::kLabelNotAsked && notes[2].labelAxis != x41::kLabelNotAsked);
    CHECK(notes[1].appliedCost < 0.0f && notes[2].appliedCost < 0.0f);
    const auto none = Annotate(tris, camera, rays, nodes, {});
    for (const x41::NodeAnnotation& n : none) {
        CHECK(n.labelAxis == x41::kLabelNotAsked);
        CHECK(n.appliedCost < 0.0f && n.referenceCost < 0.0f);
    }
}

void TestMeasuredCost() {
    const auto tris = Soup(1500);
    const Camera3D camera = TestCamera();
    const std::vector<Ray> rays = Rays(camera);

    x41::AnnotateRequest asked;
    asked.labelDepth = 0;
    const auto root = Annotate(tris, camera, rays, TreeNodes{}, asked);
    CHECK(root[0].labelAxis >= 0);

    x41::AnnotateRequest measure;
    measure.measureDepth = 0;
    TreeNodes labelled{};
    labelled[0] = Axis(root[0].labelAxis, root[0].labelT);
    const auto atLabel = Annotate(tris, camera, rays, labelled, measure);
    CHECK(atLabel[0].appliedCost > 0.0f);
    CHECK(atLabel[0].appliedCost == atLabel[0].referenceCost); // the same plane, traced twice

    // The reference is the sweep's winner, and the sweep holds this plane, so it cannot lose to it.
    TreeNodes offLabel{};
    offLabel[0] = Axis((root[0].labelAxis + 1) % 3, 0.5f);
    const auto atOther = Annotate(tris, camera, rays, offLabel, measure);
    CHECK(atOther[0].appliedCost > 0.0f);
    CHECK(atOther[0].referenceCost == atLabel[0].referenceCost);
    CHECK(atOther[0].appliedCost >= atOther[0].referenceCost);

    // A refused row has no applied split to measure.
    TreeNodes refused{};
    refused[0] = Axis(0, 0.0f);
    const auto atRefused = Annotate(tris, camera, rays, refused, measure);
    CHECK(atRefused[0].refused);
    CHECK(atRefused[0].appliedCost < 0.0f);
}

} // namespace

int main() {
    TestWalkMatchesX38();
    TestLabelsLevelByLevelAreTheLabelersTree();
    TestOnlyTheAskedDepthIsAnnotated();
    TestMeasuredCost();
    std::printf("x41 node memory: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}

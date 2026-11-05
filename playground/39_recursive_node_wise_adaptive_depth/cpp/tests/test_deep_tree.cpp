// Tests for nosp::x39 (playground idea 39): the deeper resolver against the engine's own on
// trees both can hold, labels against the labeler, the walk's depth and the masked table.
// The fixture is a small deterministic triangle soup and one camera.

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitFamily.hpp"
#include "nosp/x39/DeepTree.hpp"

#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <random>
#include <utility>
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

using PlaneSpan = std::span<const spatial::SplitConstrainedBuilder::PlaneNode>;

std::vector<spatial::Triangle> Soup(std::uint32_t count) {
    std::mt19937 rng(39u);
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

std::vector<Ray> Rays(const Camera3D& camera, std::uint32_t grid) {
    std::vector<Ray> rays;
    camera::ViewpointMetricProfiler::GenerateRayGrid(camera, grid, 1.0f, rays, 0);
    return rays;
}

spatial::FamilyTreeNode Axis(int axis, float t) {
    return spatial::FamilyTreeNode{ true, spatial::kFamilyIdAxis, { float(axis), t, 0.0f, 0.0f } };
}

float Cost(std::span<const spatial::Triangle> tris, PlaneSpan planes, const std::vector<Ray>& rays, const spatial::EvaluatorConfig& cfg) {
    std::vector<spatial::RayHit> hits(rays.size());
    spatial::BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));
    return spatial::OptimalSliceEvaluator::ScoreTree(tris, planes, rays, hits, arena, cfg);
}

void TestResolverMatchesTheEngineOnSharedTrees() {
    const auto tris = Soup(800);
    const Camera3D camera = TestCamera();
    x39::DeepNodes deep{};
    std::array<spatial::FamilyTreeNode, spatial::kFamilyTreeInternalNodes> shallow{};
    const std::array<spatial::FamilyTreeNode, 7> planes{ Axis(0, 0.5f), Axis(1, 0.4f), Axis(2, 0.6f), Axis(2, 0.5f),
                                                         Axis(0, 0.3f), Axis(1, 0.7f), Axis(0, 0.5f) };
    for (std::size_t i = 0; i < planes.size(); ++i) deep[i] = shallow[i] = planes[i];

    const auto engine = spatial::ResolveFamilyTree(tris, camera, std::span<const spatial::FamilyTreeNode, 7>(shallow), 0.05f);
    const auto mine = x39::ResolveDeepTree(tris, camera, x39::DeepSpan(deep), 0.05f);
    CHECK(engine.forcedNodes == 7u && mine.forcedNodes == 7u);
    CHECK(engine.refusedNodes == 0u && mine.refusedNodes == 0u);
    for (std::size_t s = 0; s < spatial::kFamilyTreeSlots; ++s) {
        CHECK(engine.builder[s].present == mine.builder[s].present);
        CHECK(engine.builder[s].d == mine.builder[s].d);
        CHECK(engine.builder[s].normal.x == mine.builder[s].normal.x);
        CHECK(engine.builder[s].normal.y == mine.builder[s].normal.y);
        CHECK(engine.builder[s].normal.z == mine.builder[s].normal.z);
    }
}

void TestLevelFourForcesAndMasksBack() {
    const auto tris = Soup(2000);
    const Camera3D camera = TestCamera();
    const std::vector<Ray> rays = Rays(camera, 16);
    spatial::EvaluatorConfig cfg{};
    cfg.rayGridResolution = 16;

    x39::DeepNodes nodes{};
    for (const std::uint32_t h : { 0u, 1u, 3u, 7u }) nodes[h] = Axis(int(h % 3u), 0.5f); // a spine four levels deep
    const auto tree = x39::ResolveDeepTree(tris, camera, x39::DeepSpan(nodes), 0.05f);
    CHECK(tree.forcedNodes == 4u);
    CHECK(tree.builderSlot[7] != x39::kNoSlot && tree.builderSlot[7] < x39::kDeepNodes);
    CHECK(tree.builderSlot[2] == x39::kNoSlot);
    CHECK(x39::PresentMask(x39::DeepSpan(nodes)) == 0b10001011u);

    // The fully kept mask is the table. Dropping the deepest node is the three-node tree
    // resolved from scratch: masking changes nothing else.
    const auto full = x39::MaskedBuilder(tree, 0b10001011u);
    for (std::uint32_t s = 0; s < x39::kDeepNodes; ++s) CHECK(full[s].present == tree.builder[s].present);
    const float fullCost = Cost(tris, full, rays, cfg);
    CHECK(fullCost == Cost(tris, tree.builder, rays, cfg));

    x39::DeepNodes shorter = nodes;
    shorter[7] = spatial::FamilyTreeNode{};
    const auto rebuilt = x39::ResolveDeepTree(tris, camera, x39::DeepSpan(shorter), 0.05f);
    const float shorterCost = Cost(tris, x39::MaskedBuilder(tree, 0b00001011u), rays, cfg);
    CHECK(shorterCost == Cost(tris, rebuilt.builder, rays, cfg));
    CHECK(shorterCost != fullCost); // the node on level four really changes the build

    // An empty mask is the SAH tree.
    CHECK(Cost(tris, x39::MaskedBuilder(tree, 0u), rays, cfg) == Cost(tris, PlaneSpan{}, rays, cfg));

    x39::DeepNodes orphan{};
    orphan[0] = Axis(0, 0.5f);
    orphan[3] = Axis(1, 0.5f); // its parent, node 1, is absent
    CHECK(x39::PresentMask(x39::DeepSpan(orphan)) == 1u);
}

void TestRefusedNodeStaysSah() {
    const auto tris = Soup(400);
    const Camera3D camera = TestCamera();
    x39::DeepNodes nodes{};
    nodes[0] = spatial::FamilyTreeNode{ true, spatial::kFamilyIdAxis, { -1.0f, 0.0f, 0.0f, 0.0f } }; // the no-split row
    const auto tree = x39::ResolveDeepTree(tris, camera, x39::DeepSpan(nodes), 0.05f);
    CHECK(tree.forcedNodes == 0u && tree.refusedNodes == 1u);
    for (const auto& p : tree.builder) CHECK(!p.Active());
}

void TestLabelsMatchTheLabelerAndGoDeeper() {
    const auto tris = Soup(3000);
    const Camera3D camera = TestCamera();
    const std::vector<Ray> rays = Rays(camera, 16);
    const BoundingBox bounds = spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);
    spatial::HierarchicalLabelerConfig cfg{};
    cfg.evaluator.rayGridResolution = 16;

    const x39::DeepNodes deep = x39::LabelDeepAxisTree(tris, camera, bounds, rays, 4u, cfg);
    CHECK((x39::PresentMask(x39::DeepSpan(deep)) >> 7u) != 0u); // something on level four

    // The engine's three-level tree, node by node through the heap index.
    cfg.minDepth = 3u;
    cfg.maxDepth = 3u;
    const spatial::HierarchicalLabel label = spatial::HierarchicalLabeler::LabelViewpointWithCachedRays(tris, camera, bounds, rays, cfg);
    CHECK(label.valid);
    std::vector<std::pair<std::uint32_t, std::uint32_t>> stack{ { 0u, 0u } };
    std::uint32_t compared = 0;
    while (!stack.empty()) {
        const auto [li, hi] = stack.back();
        stack.pop_back();
        const spatial::LabelNode& n = label.nodes[li];
        if (n.isLeaf) {
            if (hi < 7u) CHECK(!deep[hi].present);
            continue;
        }
        CHECK(deep[hi].present);
        CHECK(deep[hi].params[0] == float(n.axis));
        CHECK(deep[hi].params[1] == n.t);
        ++compared;
        stack.push_back({ n.child[0], 2u * hi + 1u });
        stack.push_back({ n.child[1], 2u * hi + 2u });
    }
    CHECK(compared > 0u);
}

void TestWalkReachesLevelFourAndKeepsEveryTriangle() {
    const auto tris = Soup(2000);
    const Camera3D camera = TestCamera();
    const std::vector<Ray> rays = Rays(camera, 16);
    const x38::SceneFrame frame{ std::span<const spatial::Triangle>(tris) };
    x39::DeepNodes nodes{};
    for (const std::uint32_t h : { 0u, 1u, 3u, 7u }) nodes[h] = Axis(int(h % 3u), 0.5f);
    const auto walk = x39::WalkDeepTree(frame, camera, rays, x39::DeepSpan(nodes), 0.05f);
    CHECK(walk.size() == 9u); // four splits: 2 * 4 + 1 nodes
    std::uint32_t deepest = 0;
    std::uint64_t leafTris = 0;
    for (std::size_t i = 0; i < walk.size(); ++i) {
        CHECK(walk[i].parentRow < static_cast<std::int32_t>(i));
        CHECK(!walk[i].refused);
        deepest = std::max(deepest, walk[i].depth);
        if (!(walk[i].slot < x39::kDeepNodes && nodes[walk[i].slot].present)) leafTris += walk[i].triCount;
    }
    CHECK(deepest == 4u);
    CHECK(leafTris == tris.size());
}

void TestWalkMatchesX38OnSharedTrees() {
    const auto tris = Soup(1000);
    const Camera3D camera = TestCamera();
    const std::vector<Ray> rays = Rays(camera, 16);
    const x38::SceneFrame frame{ std::span<const spatial::Triangle>(tris) };
    x39::DeepNodes deep{};
    std::array<spatial::FamilyTreeNode, spatial::kFamilyTreeInternalNodes> shallow{};
    deep[0] = shallow[0] = Axis(0, 0.5f);
    deep[1] = shallow[1] = Axis(1, 0.4f);
    deep[2] = shallow[2] = Axis(2, 0.6f);
    deep[4] = shallow[4] = Axis(0, 0.3f);
    const auto mine = x39::WalkDeepTree(frame, camera, rays, x39::DeepSpan(deep), 0.05f);
    const auto theirs = x38::WalkTree(frame, camera, rays, std::span<const spatial::FamilyTreeNode, 7>(shallow), 0.05f);
    CHECK(mine.size() == theirs.size());
    for (std::size_t i = 0; i < mine.size() && i < theirs.size(); ++i) {
        CHECK(mine[i].slot == theirs[i].slot);
        CHECK(mine[i].parentRow == theirs[i].parentRow);
        CHECK(mine[i].triCount == theirs[i].triCount);
        CHECK(mine[i].rayCount == theirs[i].rayCount);
        CHECK(mine[i].features == theirs[i].features);
        CHECK(mine[i].camera == theirs[i].camera);
    }
}

} // namespace

int main() {
    TestResolverMatchesTheEngineOnSharedTrees();
    TestLevelFourForcesAndMasksBack();
    TestRefusedNodeStaysSah();
    TestLabelsMatchTheLabelerAndGoDeeper();
    TestWalkReachesLevelFourAndKeepsEveryTriangle();
    TestWalkMatchesX38OnSharedTrees();
    std::printf("x39 deep tree: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}

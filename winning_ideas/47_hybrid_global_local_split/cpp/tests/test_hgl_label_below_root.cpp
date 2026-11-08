// Tests for nosp::spatial::hgl (playground idea 47): labels below one fixed root. The fixture is
// a small deterministic triangle soup and a ring of cameras.

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/hgl/LabelBelowRoot.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/PredictionEvaluator.hpp"
#include "nosp/x38/TreeWalk.hpp"

#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <random>
#include <vector>

using namespace nosp;
using spatial::hgl::FixedRoot;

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

using TreeSpan = std::span<const spatial::FamilyTreeNode, spatial::kFamilyTreeInternalNodes>;

constexpr FixedRoot kRoot{ 0u, 0.5f };

std::vector<spatial::Triangle> Soup(std::uint32_t count) {
    std::mt19937 rng(47u);
    std::uniform_real_distribution<float> pos(-2.0f, 2.0f);
    std::uniform_real_distribution<float> edge(-0.08f, 0.08f);
    std::vector<spatial::Triangle> tris(count);
    for (spatial::Triangle& t : tris) {
        const Vector3 c{ pos(rng) + 5.0f, pos(rng) * 0.6f - 1.0f, pos(rng) * 0.3f + 2.0f };
        t.v0 = { c.x + edge(rng), c.y + edge(rng), c.z + edge(rng) };
        t.v1 = { c.x + edge(rng), c.y + edge(rng), c.z + edge(rng) };
        t.v2 = { c.x + edge(rng), c.y + edge(rng), c.z + edge(rng) };
    }
    return tris;
}

std::vector<camera::OrbitPose> Poses(std::uint32_t count) {
    std::vector<camera::OrbitPose> poses(count);
    for (std::uint32_t i = 0; i < count; ++i) {
        const float angle = 6.2831853f * static_cast<float>(i) / static_cast<float>(count);
        Camera3D& camera = poses[i].camera;
        camera.position = { 5.0f + 7.0f * std::cos(angle), 2.5f, 2.0f + 7.0f * std::sin(angle) };
        camera.target = { 5.0f, -1.0f, 2.0f };
        camera.up = { 0.0f, 1.0f, 0.0f };
        camera.fovy = 45.0f;
        camera.projection = CAMERA_PERSPECTIVE;
    }
    return poses;
}

std::vector<Ray> Grid(const Camera3D& camera, std::uint32_t m) {
    std::vector<Ray> rays;
    camera::ViewpointMetricProfiler::GenerateRayGrid(camera, m, 1.0f, rays, 0);
    return rays;
}

spatial::HierarchicalLabelerConfig Config(std::uint32_t m, std::uint32_t depth = 3u) {
    spatial::HierarchicalLabelerConfig cfg{};
    cfg.minDepth = depth;
    cfg.maxDepth = depth;
    cfg.evaluator.rayGridResolution = m;
    cfg.evaluator.aspectRatio = 1.0f;
    return cfg;
}

/// Preorder with valid links, the depth one below the parent, and every split's triangles
/// divided between its children: nothing lost or duplicated at any level.
void CheckStructure(const spatial::HierarchicalLabel& label, std::uint32_t meshTriangles) {
    CHECK(!label.nodes.empty());
    CHECK(label.nodes[0].parent == spatial::kInvalidLabelNode);
    CHECK(label.nodes[0].depth == 0u);
    std::uint64_t leafTriangles = 0;
    for (std::uint32_t i = 0; i < label.nodes.size(); ++i) {
        const spatial::LabelNode& n = label.nodes[i];
        if (n.isLeaf) {
            CHECK(n.axis == -1);
            leafTriangles += n.triCount;
            continue;
        }
        CHECK(n.axis >= 0 && n.axis <= 2);
        CHECK(n.costVector.size() == 153u);
        CHECK(std::isfinite(n.cost));
        for (const std::uint32_t c : n.child) {
            CHECK(c > i && c < label.nodes.size());
            CHECK(label.nodes[c].parent == i);
            CHECK(label.nodes[c].depth == n.depth + 1u);
        }
        CHECK(label.nodes[n.child[0]].triCount + label.nodes[n.child[1]].triCount == n.triCount);
    }
    CHECK(leafTriangles == meshTriangles);
}

void TestCandidateIndex() {
    CHECK(spatial::hgl::RootCandidateIndex({ 0u, 0.0f }, 50u) == 0u);
    CHECK(spatial::hgl::RootCandidateIndex({ 0u, 1.0f }, 50u) == 50u);
    CHECK(spatial::hgl::RootCandidateIndex({ 1u, 0.0f }, 50u) == 51u);
    CHECK(spatial::hgl::RootCandidateIndex({ 2u, 1.0f }, 50u) == 152u);
    CHECK(spatial::hgl::RootCandidateIndex({ 0u, 25.0f / 50.0f }, 50u) == 25u);
    CHECK(!spatial::hgl::RootCandidateIndex({ 0u, 0.501f }, 50u));
    CHECK(!spatial::hgl::RootCandidateIndex({ 3u, 0.5f }, 50u));
    CHECK(!spatial::hgl::RootCandidateIndex({ 0u, 0.5f }, 0u));
}

void TestRootIsTheSameOnEveryView(std::span<const spatial::Triangle> tris) {
    const std::vector<camera::OrbitPose> poses = Poses(5);
    const spatial::hgl::HierDataset views = spatial::hgl::LabelBelowRoot(tris, kRoot, poses, Config(16), 2u);
    CHECK(views.size() == poses.size());
    const BoundingBox bounds = spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);
    bool someChildDiffers = false;
    for (std::size_t v = 0; v < views.size(); ++v) {
        const spatial::HierarchicalLabel& label = views[v].label;
        CHECK(label.valid);
        CHECK(views[v].pose.viewpointId == v);
        CheckStructure(label, static_cast<std::uint32_t>(tris.size()));
        const spatial::LabelNode& root = label.nodes[0];
        CHECK(root.axis == kRoot.axis);
        CHECK(root.t == kRoot.t);
        CHECK(!root.isLeaf);
        CHECK(root.triCount == tris.size());
        CHECK(std::memcmp(&root.bounds, &bounds, sizeof(BoundingBox)) == 0);

        // The children's triangles follow from the root alone, so every view shares them.
        const spatial::LabelNode& first = views[0].label.nodes[0];
        CHECK(label.nodes[root.child[0]].triCount == views[0].label.nodes[first.child[0]].triCount);
        CHECK(label.nodes[root.child[1]].triCount == views[0].label.nodes[first.child[1]].triCount);

        // Below the root the view still chooses: otherwise the fixture proves nothing.
        const spatial::LabelNode& child = label.nodes[root.child[0]];
        const spatial::LabelNode& child0 = views[0].label.nodes[first.child[0]];
        someChildDiffers = someChildDiffers || child.axis != child0.axis || child.t != child0.t;
    }
    CHECK(someChildDiffers);

    // The thread count changes nothing.
    const spatial::hgl::HierDataset serial = spatial::hgl::LabelBelowRoot(tris, kRoot, poses, Config(16), 1u);
    CHECK(serial.size() == views.size());
    for (std::size_t v = 0; v < views.size() && v < serial.size(); ++v) {
        CHECK(serial[v].label.nodes.size() == views[v].label.nodes.size());
        for (std::size_t n = 0; n < views[v].label.nodes.size() && n < serial[v].label.nodes.size(); ++n) {
            CHECK(serial[v].label.nodes[n].axis == views[v].label.nodes[n].axis);
            CHECK(serial[v].label.nodes[n].t == views[v].label.nodes[n].t);
            CHECK(serial[v].label.nodes[n].cost == views[v].label.nodes[n].cost);
        }
    }
}

void TestRootCostIsTheSweepsCost(std::span<const spatial::Triangle> tris, const Camera3D& camera, std::span<const Ray> rays) {
    const BoundingBox bounds = spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const spatial::HierarchicalLabel label = spatial::hgl::LabelViewBelowRoot(tris, bounds, kRoot, camera, rays, Config(16));
    CHECK(label.valid);

    spatial::BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));
    std::vector<spatial::RayHit> hits(rays.size());
    std::vector<std::uint32_t> indices(tris.size());
    spatial::EvaluatorConfig eval = Config(16).evaluator;
    eval.viewDepthSteps = 0;
    eval.minTriangleRatio = Config(16).minTriangleRatio;
    const spatial::EvaluationResult sweep =
        spatial::OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(tris, camera, bounds, rays, hits, indices, arena, eval);
    CHECK(label.nodes[0].cost == sweep.costVector[25]); // x, t = 0.5
    CHECK(label.nodes[0].sahCost == sweep.sahCost);
    CHECK(label.nodes[0].costVector[25] == sweep.costVector[25]);
}

/// Each root child's subtree is the labeler's own tree on that child, moved down one level.
void TestSubtreesAreTheLabelersOwn(std::span<const spatial::Triangle> tris, const Camera3D& camera, std::span<const Ray> rays) {
    const BoundingBox bounds = spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const spatial::HierarchicalLabel label = spatial::hgl::LabelViewBelowRoot(tris, bounds, kRoot, camera, rays, Config(16));
    CHECK(label.valid);

    const spatial::SplitPlane plane = spatial::SplitPlane::AxisAligned(kRoot.axis, bounds, kRoot.t);
    std::vector<std::uint32_t> order(tris.size());
    for (std::uint32_t i = 0; i < order.size(); ++i) order[i] = i;
    std::uint32_t left = 0;
    spatial::MeshSplitter::ClassifyTriangles(plane, tris, order, left);
    const spatial::SplitStats stats = spatial::MeshSplitter::ComputeStats(tris, order, left);

    for (std::uint32_t side = 0; side < 2u; ++side) {
        std::vector<spatial::Triangle> childTris;
        for (std::size_t i = 0; i < order.size(); ++i) {
            if ((i < left) == (side == 0u)) childTris.push_back(tris[order[i]]);
        }
        const BoundingBox& box = side == 0u ? stats.leftBox : stats.rightBox;
        std::vector<Ray> childRays;
        for (const std::uint32_t idx : spatial::HierarchicalLabeler::FilterRaysToBox(rays, box)) childRays.push_back(rays[idx]);
        const spatial::HierarchicalLabel own =
            spatial::HierarchicalLabeler::LabelViewpointWithCachedRays(childTris, camera, box, childRays, Config(16, 2u));
        const std::uint32_t base = label.nodes[0].child[side];
        for (std::uint32_t n = 0; n < own.nodes.size(); ++n) {
            const spatial::LabelNode& a = own.nodes[n];
            const spatial::LabelNode& b = label.nodes[base + n];
            CHECK(a.axis == b.axis);
            CHECK(a.t == b.t);
            CHECK(a.isLeaf == b.isLeaf);
            CHECK(a.triCount == b.triCount);
            CHECK(a.rayCount == b.rayCount);
            CHECK(a.cost == b.cost);
            CHECK(a.depth + 1u == b.depth);
        }
    }
}

void TestLeafRules(std::span<const spatial::Triangle> tris, const Camera3D& camera, std::span<const Ray> rays) {
    const BoundingBox bounds = spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);
    // Depth 1: the root and two leaves, with the rays of each leaf counted.
    const spatial::HierarchicalLabel one = spatial::hgl::LabelViewBelowRoot(tris, bounds, kRoot, camera, rays, Config(16, 1u));
    CHECK(one.valid);
    CHECK(one.appliedDepth == 1u);
    CHECK(one.nodes.size() == 3u);
    CheckStructure(one, static_cast<std::uint32_t>(tris.size()));
    CHECK(one.nodes[1].isLeaf && one.nodes[2].isLeaf);
    CHECK(one.nodes[1].rayCount == spatial::HierarchicalLabeler::FilterRaysToBox(rays, one.nodes[1].bounds).size());

    // A child no ray reaches is a leaf that keeps its triangles, as in the labeler (rule 3): one
    // ray from beyond the +x face, aimed along +x, so it enters nothing.
    const Ray away{ { bounds.max.x + 40.0f, 0.0f, 2.0f }, { 1.0f, 0.0f, 0.0f } };
    const spatial::HierarchicalLabel none = spatial::hgl::LabelViewBelowRoot(tris, bounds, kRoot, camera, std::span<const Ray>(&away, 1u), Config(16));
    CHECK(none.valid);
    CHECK(none.nodes.size() == 3u);
    CheckStructure(none, static_cast<std::uint32_t>(tris.size()));
    CHECK(none.nodes[1].isLeaf && none.nodes[1].rayCount == 0u);
    CHECK(none.nodes[2].isLeaf && none.nodes[2].rayCount == 0u);
}

void TestRefusals(std::span<const spatial::Triangle> tris, const Camera3D& camera, std::span<const Ray> rays) {
    const BoundingBox bounds = spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const auto invalid = [](const spatial::HierarchicalLabel& label) { return !label.valid && label.nodes.empty(); };
    CHECK(invalid(spatial::hgl::LabelViewBelowRoot(tris, bounds, { 0u, 0.0f }, camera, rays, Config(16))));  // all on one side
    CHECK(invalid(spatial::hgl::LabelViewBelowRoot(tris, bounds, { 0u, 0.501f }, camera, rays, Config(16)))); // off the grid
    CHECK(invalid(spatial::hgl::LabelViewBelowRoot(tris, bounds, { 3u, 0.5f }, camera, rays, Config(16))));
    CHECK(invalid(spatial::hgl::LabelViewBelowRoot({}, bounds, kRoot, camera, rays, Config(16))));
    CHECK(invalid(spatial::hgl::LabelViewBelowRoot(tris, bounds, kRoot, camera, {}, Config(16))));
    spatial::HierarchicalLabelerConfig mixed = Config(16);
    mixed.families = { "pca" };
    CHECK(invalid(spatial::hgl::LabelViewBelowRoot(tris, bounds, kRoot, camera, rays, mixed)));
    spatial::HierarchicalLabelerConfig sided = Config(16);
    sided.nearDepth = 1u;
    sided.farDepth = 1u;
    CHECK(invalid(spatial::hgl::LabelViewBelowRoot(tris, bounds, kRoot, camera, rays, sided)));
}

/// The resolver nosp_pred_eval scores with reproduces the tree, and that tree traces the same
/// closest hits as a loop over all triangles. BruteForceIndex (the plan's oracle) answers frustum
/// queries over boxes and has no ray API, so the oracle here is that loop, as in idea 38.
void TestTraceParityAndFile(std::span<const spatial::Triangle> tris, const std::vector<camera::OrbitPose>& poses) {
    const spatial::HierarchicalLabelerConfig cfg = Config(16);
    spatial::hgl::HierDataset views = spatial::hgl::LabelBelowRoot(tris, kRoot, poses, cfg, 2u);
    spatial::BuildConfig build{};
    build.minTriangleRatio = cfg.minTriangleRatio;
    spatial::BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));
    std::uint64_t hits = 0;
    for (std::size_t v = 0; v < views.size(); ++v) {
        std::array<spatial::FamilyTreeNode, spatial::kFamilyTreeInternalNodes> nodes{};
        CHECK(spatial::LabelTreeToFamilyTree(views[v].label, nodes));
        const spatial::ResolvedFamilyTree resolved =
            spatial::ResolveFamilyTree(tris, poses[v].camera, TreeSpan(nodes), cfg.minTriangleRatio);
        CHECK(resolved.refusedNodes == 0u);
        const std::vector<Ray> rays = Grid(poses[v].camera, 16);
        const x38::TraceParity parity = x38::CheckTraceParity(tris, resolved.builder, rays, 1u, build, arena);
        CHECK(parity.rays == rays.size());
        CHECK(parity.mismatches == 0u);
        hits += parity.hits;
    }
    CHECK(hits > 0u); // a sample that hit nothing checked nothing

    // The strict reader accepts the file, and it holds what was written.
    const std::filesystem::path path = std::filesystem::temp_directory_path() / "hgl_label_below_root_test.hier";
    std::string err;
    CHECK(spatial::HierarchicalDatasetFile::Write(path, views, 1.0f, 1.2f, &err));
    spatial::HierarchicalDatasetHeader header{};
    spatial::hgl::HierDataset back;
    CHECK(spatial::HierarchicalDatasetFile::Read(path, header, back, &err));
    CHECK(back.size() == views.size());
    for (std::size_t v = 0; v < back.size() && v < views.size(); ++v) {
        CHECK(back[v].label.nodes.size() == views[v].label.nodes.size());
        CHECK(back[v].label.nodes[0].axis == kRoot.axis);
        CHECK(back[v].label.nodes[0].t == kRoot.t);
    }
    std::error_code ec;
    std::filesystem::remove(path, ec);
}

} // namespace

int main() {
    const std::vector<spatial::Triangle> tris = Soup(600);
    const std::vector<camera::OrbitPose> poses = Poses(5);
    const Camera3D& camera = poses[0].camera;
    const std::vector<Ray> rays = Grid(camera, 16);

    TestCandidateIndex();
    TestRootIsTheSameOnEveryView(tris);
    TestRootCostIsTheSweepsCost(tris, camera, rays);
    TestSubtreesAreTheLabelersOwn(tris, camera, rays);
    TestLeafRules(tris, camera, rays);
    TestRefusals(tris, camera, rays);
    TestTraceParityAndFile(tris, poses);

    std::printf("hgl_label_below_root: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}

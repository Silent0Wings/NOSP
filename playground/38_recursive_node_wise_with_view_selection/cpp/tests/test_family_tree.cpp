// Tests for nosp::x38 (playground idea 38): single-family label trees, the tree walk and
// the ray parity check. The fixture is a small deterministic triangle soup and one camera.

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/spatial/HierarchicalDatasetExporter.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitFamily.hpp"
#include "nosp/x38/FamilyLabeler.hpp"
#include "nosp/x38/TreeWalk.hpp"

#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <random>
#include <string>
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

using TreeSpan = std::span<const spatial::FamilyTreeNode, spatial::kFamilyTreeInternalNodes>;

std::vector<spatial::Triangle> Soup(std::uint32_t count) {
    std::mt19937 rng(38u);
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

Camera3D LookAtSoup() {
    Camera3D camera{};
    camera.position = { 5.0f, 2.5f, 9.0f };
    camera.target = { 5.0f, -1.0f, 2.0f };
    camera.up = { 0.0f, 1.0f, 0.0f };
    camera.fovy = 45.0f;
    camera.projection = CAMERA_PERSPECTIVE;
    return camera;
}

std::vector<Ray> Grid(const Camera3D& camera, std::uint32_t m) {
    std::vector<Ray> rays;
    camera::ViewpointMetricProfiler::GenerateRayGrid(camera, m, 1.0f, rays, 0);
    return rays;
}

spatial::HierarchicalLabelerConfig Config(std::uint32_t m) {
    spatial::HierarchicalLabelerConfig cfg{};
    cfg.minDepth = 3;
    cfg.maxDepth = 3;
    cfg.evaluator.rayGridResolution = m;
    cfg.evaluator.aspectRatio = 1.0f;
    return cfg;
}

void TestSingleFamilyTrees(std::span<const spatial::Triangle> tris, const Camera3D& camera, std::span<const Ray> rays) {
    const BoundingBox bounds = spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const std::array<std::pair<const char*, std::uint16_t>, 3> families{ { { "camera_frame", spatial::kFamilyIdCameraFrame },
                                                                           { "pca", spatial::kFamilyIdPca },
                                                                           { "view_depth", spatial::kFamilyIdViewDepth } } };
    for (const auto& [name, id] : families) {
        const spatial::HierarchicalLabel label = x38::LabelSingleFamily(tris, camera, bounds, rays, name, Config(16));
        CHECK(label.valid);
        CHECK(label.appliedDepth == 3u);
        CHECK(label.nodes.size() > 1u);
        std::uint32_t internal = 0;
        for (const spatial::LabelNode& n : label.nodes) {
            if (n.isLeaf) {
                CHECK(n.axis == -1);
                CHECK(n.familyId == 0u); // a leaf carries no family
                CHECK(n.costVector.empty());
                continue;
            }
            ++internal;
            CHECK(n.familyId == id); // the point of the labeler: no node of any other family
            CHECK(n.axis == spatial::SplitConstrainedBuilder::kOrientedAxis);
            CHECK(n.costVector.size() == 153u);
            CHECK(std::isfinite(n.cost));
            CHECK(n.child[0] != spatial::kInvalidLabelNode && n.child[1] != spatial::kInvalidLabelNode);
            CHECK(label.nodes[n.child[0]].triCount + label.nodes[n.child[1]].triCount == n.triCount);
        }
        CHECK(internal > 0u);

        // nosp_pred_eval refuses a label tree its resolver cannot reproduce; so does this.
        std::array<spatial::FamilyTreeNode, spatial::kFamilyTreeInternalNodes> nodes{};
        CHECK(spatial::LabelTreeToFamilyTree(label, nodes));
        const spatial::ResolvedFamilyTree resolved = spatial::ResolveFamilyTree(tris, camera, TreeSpan(nodes), Config(16).minTriangleRatio);
        CHECK(resolved.refusedNodes == 0u);
        CHECK(resolved.forcedNodes == internal);

        // The walk reports the labeler's own tree: same counts at the same heap slots.
        const x38::SceneFrame frame(tris);
        const std::vector<x38::WalkNode> walk = x38::WalkTree(frame, camera, rays, TreeSpan(nodes), Config(16).minTriangleRatio);
        CHECK(walk.size() == label.nodes.size());
        std::array<std::uint32_t, 15> slotOf{};
        slotOf.fill(0xFFFFFFFFu);
        slotOf[0] = 0u;
        for (std::size_t li = 0; li < label.nodes.size(); ++li) {
            const spatial::LabelNode& n = label.nodes[li];
            if (n.isLeaf) continue;
            for (std::uint32_t c = 0; c < 2u; ++c) {
                std::uint32_t slot = 0xFFFFFFFFu;
                for (std::uint32_t s = 0; s < 15u; ++s) {
                    if (slotOf[s] == std::uint32_t(li)) slot = s;
                }
                CHECK(slot != 0xFFFFFFFFu);
                slotOf[2u * slot + 1u + c] = n.child[c];
            }
        }
        for (const x38::WalkNode& w : walk) {
            CHECK(!w.refused);
            CHECK(w.slot < 15u);
            CHECK(slotOf[w.slot] != 0xFFFFFFFFu);
            const spatial::LabelNode& n = label.nodes[slotOf[w.slot]];
            CHECK(w.triCount == n.triCount);
            CHECK(w.rayCount == n.rayCount);
            CHECK(w.depth == n.depth);
        }

        // Identical inputs, identical trees.
        const spatial::HierarchicalLabel again = x38::LabelSingleFamily(tris, camera, bounds, rays, name, Config(16));
        CHECK(again.nodes.size() == label.nodes.size());
        for (std::size_t n = 0; n < label.nodes.size() && n < again.nodes.size(); ++n) {
            CHECK(std::memcmp(label.nodes[n].params.data(), again.nodes[n].params.data(), sizeof(float) * 4u) == 0);
        }
    }

    // Refused names: the axis family's labels are nosp_hier_datagen's, and no fallback exists.
    CHECK(!x38::LabelSingleFamily(tris, camera, bounds, rays, "axis", Config(16)).valid);
    CHECK(!x38::LabelSingleFamily(tris, camera, bounds, rays, "no_such_family", Config(16)).valid);
    CHECK(!x38::LabelSingleFamily({}, camera, bounds, rays, "pca", Config(16)).valid);
}

void TestWrittenFileIsReadable(std::span<const spatial::Triangle> tris, const Camera3D& camera, std::span<const Ray> rays) {
    const BoundingBox bounds = spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);
    std::vector<spatial::HierarchicalExportView> views(1);
    views[0].label = x38::LabelSingleFamily(tris, camera, bounds, rays, "pca", Config(16));
    views[0].pose.rotW = 1.0f;
    const std::filesystem::path path = std::filesystem::temp_directory_path() / "x38_family_tree_test.hier";
    std::string err;
    CHECK(spatial::HierarchicalDatasetFile::Write(path, views, 1.0f, 1.2f, &err, spatial::kHierDatasetVersionV2));
    spatial::HierarchicalDatasetHeader header{};
    std::vector<spatial::HierarchicalExportView> back;
    CHECK(spatial::HierarchicalDatasetFile::Read(path, header, back, &err));
    CHECK(back.size() == 1u);
    if (back.size() == 1u) {
        CHECK(back[0].label.nodes.size() == views[0].label.nodes.size());
        CHECK(back[0].label.nodes[0].familyId == spatial::kFamilyIdPca);
    }
    std::error_code ec;
    std::filesystem::remove(path, ec);
}

void TestWalk(std::span<const spatial::Triangle> tris, const Camera3D& camera, std::span<const Ray> rays) {
    const x38::SceneFrame frame(tris);
    const float ratio = Config(16).minTriangleRatio;

    // No rows: the root alone, handed every ray.
    std::array<spatial::FamilyTreeNode, spatial::kFamilyTreeInternalNodes> nodes{};
    std::vector<x38::WalkNode> walk = x38::WalkTree(frame, camera, rays, TreeSpan(nodes), ratio);
    CHECK(walk.size() == 1u);
    CHECK(walk[0].slot == 0u && walk[0].parentRow == -1 && walk[0].depth == 0u);
    CHECK(walk[0].triCount == tris.size());
    CHECK(walk[0].rayCount == rays.size());
    CHECK(walk[0].features[22] == 1.0f); // every ray / every ray
    CHECK(std::fabs(walk[0].features[23] - 1.0f) < 1e-5f); // the root's box is the scene's
    CHECK(walk[0].features[20] == 0.0f);
    CHECK(walk[0].camera[11] > 0.0f && walk[0].camera[11] <= 1.0f); // the footprint

    // A split at the root: children follow it, with lanes that divide the parent's.
    nodes[0] = spatial::FamilyTreeNode{ true, spatial::kFamilyIdAxis, { 0.0f, 0.5f, 0.0f, 0.0f } };
    walk = x38::WalkTree(frame, camera, rays, TreeSpan(nodes), ratio);
    CHECK(walk.size() == 3u);
    CHECK(walk[1].slot == 1u && walk[2].slot == 2u);
    CHECK(walk[1].parentRow == 0 && walk[2].parentRow == 0);
    CHECK(walk[1].depth == 1u);
    CHECK(walk[1].triCount + walk[2].triCount == tris.size());
    CHECK(walk[1].features[20] == 0.25f); // depth / kMaxDepth
    CHECK(walk[1].features[23] < 1.0f);
    CHECK(walk[0].camera == walk[1].camera); // the camera lanes do not depend on the node

    // Refused nodes: no plane (the no-split row), one-sided, unknown normal, an absent subtree.
    for (const std::array<float, 4>& params : { std::array<float, 4>{ -1.0f, 0.0f, 0.0f, 0.0f },
                                                std::array<float, 4>{ 0.0f, 2.0f, 0.0f, 0.0f },
                                                std::array<float, 4>{ 7.0f, 0.5f, 0.0f, 0.0f } }) {
        nodes = {};
        nodes[0] = spatial::FamilyTreeNode{ true, spatial::kFamilyIdAxis, params };
        walk = x38::WalkTree(frame, camera, rays, TreeSpan(nodes), ratio);
        CHECK(walk.size() == 1u);
        CHECK(walk[0].refused);
        const spatial::ResolvedFamilyTree resolved = spatial::ResolveFamilyTree(tris, camera, TreeSpan(nodes), ratio);
        CHECK(resolved.refusedNodes == 1u); // the scorer refuses the same node
    }
}

void TestTraceParity(std::span<const spatial::Triangle> tris, const Camera3D& camera, std::span<const Ray> rays) {
    const BoundingBox bounds = spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);
    spatial::BuildConfig build{};
    build.minTriangleRatio = Config(16).minTriangleRatio;
    spatial::BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));

    for (const char* name : { "camera_frame", "pca", "view_depth" }) {
        const spatial::HierarchicalLabel label = x38::LabelSingleFamily(tris, camera, bounds, rays, name, Config(16));
        std::array<spatial::FamilyTreeNode, spatial::kFamilyTreeInternalNodes> nodes{};
        CHECK(spatial::LabelTreeToFamilyTree(label, nodes));
        const spatial::ResolvedFamilyTree tree = spatial::ResolveFamilyTree(tris, camera, TreeSpan(nodes), build.minTriangleRatio);
        const x38::TraceParity parity = x38::CheckTraceParity(tris, tree.builder, rays, 1u, build, arena);
        CHECK(parity.rays == rays.size());
        CHECK(parity.hits > 0u); // the fixture is looked at: the check is not vacuous
        CHECK(parity.mismatches == 0u);
    }

    // An all-inactive table is the plain SAH tree, and a stride reduces the sample.
    const spatial::ResolvedFamilyTree none{};
    const x38::TraceParity sparse = x38::CheckTraceParity(tris, none.builder, rays, 4u, build, arena);
    CHECK(sparse.rays == (rays.size() + 3u) / 4u);
    CHECK(sparse.mismatches == 0u);
    const x38::TraceParity zero = x38::CheckTraceParity(tris, none.builder, rays, 0u, build, arena);
    CHECK(zero.rays == rays.size());
}

} // namespace

int main() {
    const std::vector<spatial::Triangle> tris = Soup(600);
    const Camera3D camera = LookAtSoup();
    const std::vector<Ray> rays = Grid(camera, 16);

    TestSingleFamilyTrees(tris, camera, rays);
    TestWrittenFileIsReadable(tris, camera, rays);
    TestWalk(tris, camera, rays);
    TestTraceParity(tris, camera, rays);

    std::printf("x38_family_tree: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}

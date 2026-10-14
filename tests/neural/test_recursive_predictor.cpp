// Tests for nosp::neural::RecursivePredictor and the frozen composite cost
// kernel — backlog entry `recursive-node-wise-predictor`, plan Stage 1 items 1-4
// and Stage 3 items 1-2, CONTRACT.md §1 / §2.2 / §4.
//
// Harness style: tests/spatial/test_hierarchical_labeler.cpp — self-contained
// CHECK counter, own main(), no raylib function calls, headless.
//
// The suite is written to pass in BOTH build configurations:
//   * ONNX Runtime linked    -> the graph-contract cases run for real;
//   * ONNX Runtime absent    -> Load() installs the deterministic mock step and
//                               the predictor cases run against it.
// Cases needing a real exported step graph look for an OPTIONAL probe artifact
// under <repo>/build/recursive_step_probe/ (the same opt-in pattern
// tests/neural/test_model_hot_reload.cpp uses for its smoke model) and skip with
// a printed reason when it is absent.
//
// Committed fixture pinned by TestFixtureFile:
//   tools/training/tests/fixtures/hier_export_fixture.hier
//   size 5692 bytes = 64 + 3 * 52 + 8 * 684
//   CRC32 0xC9B863BC
//   SHA-256 0A6A7F4018E6298644E297662FE06D61D8E2E1282086F80680401DF9C8E3DF8A
// (produced by `nosp_hier_datagen --fixture <path>`; two consecutive runs were
// byte-identical when these constants were recorded, and TestFixtureFile re-derives
// the payload and compares the bytes to prove it stays that way.)

#include "nosp/neural/RecursivePredictor.hpp"

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/spatial/HierarchicalDatasetExporter.hpp"
#include "nosp/spatial/HierarchicalLabeler.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"

#include "../NoAllocTestHarness.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <limits>
#include <numeric>
#include <string>
#include <system_error>
#include <vector>

using nosp::neural::BuildPredictedTree;
using nosp::neural::CameraFeatures;
using nosp::neural::kCameraFeatureCount;
using nosp::neural::kHiddenSize;
using nosp::neural::kNodeFeatureCount;
using nosp::neural::NodeFeatures;
using nosp::neural::NodeSplit;
using nosp::neural::PartitionTree;
using nosp::neural::RecursivePredictor;
using nosp::neural::RecursiveTreeCost;
using nosp::spatial::HierarchicalDatasetFile;
using nosp::spatial::HierarchicalDatasetHeader;
using nosp::spatial::HierarchicalExportView;
using nosp::spatial::MeshSplitter;
using nosp::spatial::SplitPlane;
using nosp::spatial::SplitStats;
using nosp::spatial::Triangle;
// NOTE: BoundingBox / Camera3D / Ray are the raylib PODs in the GLOBAL namespace
// (nosp/Core.hpp pulls them in through raylib.h) — the same entities CONTRACT §2.2
// spells nosp::spatial::BoundingBox / Ray / Camera3D, which do not name a type.

namespace {

int g_failures = 0;
int g_checks = 0;
// ORT contract tests skipped on a headers/DLL skew; any skip makes main()
// return 77 (CTest SKIP_RETURN_CODE) so a skipped run is never quietly green.
int g_skipped = 0;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);      \
        }                                                                            \
    } while (0)

#define CHECK_NEAR(a, b, tol)                                                        \
    do {                                                                             \
        ++g_checks;                                                                  \
        const double va_ = static_cast<double>(a);                                    \
        const double vb_ = static_cast<double>(b);                                    \
        if (!(std::fabs(va_ - vb_) <= (tol))) {                                       \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s (%g) != %s (%g), tol %g\n",          \
                         __FILE__, __LINE__, #a, va_, #b, vb_,                        \
                         static_cast<double>(tol));                                   \
        }                                                                            \
    } while (0)

// ---------------------------------------------------------------------------
// Scenes and rays
// ---------------------------------------------------------------------------

/// One 4-triangle cluster whose tight AABB is
/// x in [cx - 0.2, cx + 0.2], y in [-0.2, 0.2], z in [-0.1, 0.1].
void AppendCluster(std::vector<Triangle>& out, float cx) {
    const float x0 = cx - 0.2f;
    const float x1 = cx + 0.2f;
    const float a0 = cx - 0.15f;
    const float a1 = cx + 0.15f;
    out.push_back(Triangle{ { x0, -0.2f, -0.1f }, { x1, -0.2f, -0.1f }, { cx, 0.2f, 0.1f } });
    out.push_back(Triangle{ { x0, -0.2f,  0.1f }, { x1, -0.2f,  0.1f }, { cx, 0.2f, -0.1f } });
    out.push_back(Triangle{ { a0,  0.15f, -0.1f }, { a1,  0.15f, -0.1f }, { cx, -0.15f, 0.1f } });
    out.push_back(Triangle{ { a0,  0.15f,  0.1f }, { a1,  0.15f,  0.1f }, { cx, -0.15f, -0.1f } });
}

/// Two clusters on the -X / +X side: 8 triangles, split 4/4 by an axis-0 plane
/// at t = 0.5, so BuildWithSplit's forced root is exactly a depth-1 tree (both
/// children hold leafSize = 4 primitives and terminate as leaves).
std::vector<Triangle> MakeTwoClusterScene() {
    std::vector<Triangle> scene;
    scene.reserve(8);
    AppendCluster(scene, -1.0f);
    AppendCluster(scene,  1.0f);
    return scene;
}

/// Four clusters along X, 8 triangles each: a depth-2 tree can separate rays that
/// a depth-1 tree cannot, which is what the monotonicity case needs.
std::vector<Triangle> MakeFourClusterScene() {
    std::vector<Triangle> scene;
    scene.reserve(32);
    AppendCluster(scene, -1.5f);
    AppendCluster(scene, -0.5f);
    AppendCluster(scene,  0.5f);
    AppendCluster(scene,  1.5f);
    return scene;
}

/// Rays straight down -Z at the cluster centres: each ray penetrates exactly one
/// 4-triangle cluster box, and all of them penetrate the scene box.
std::vector<Ray> MakeClusterRays(std::span<const float> centres, std::uint32_t perCentre = 4) {
    const float offsets[4] = { -0.15f, -0.05f, 0.05f, 0.15f };
    std::vector<Ray> rays;
    rays.reserve(centres.size() * perCentre);
    for (const float cx : centres) {
        for (std::uint32_t k = 0; k < perCentre && k < 4u; ++k) {
            rays.push_back(Ray{ { cx, offsets[k], 6.0f }, { 0.0f, 0.0f, -1.0f } });
        }
    }
    return rays;
}

Camera3D MakeCamera(float fovy = 45.0f) {
    Camera3D camera{};
    camera.position = { 0.0f, 0.0f, 6.0f };
    camera.target = { 0.0f, 0.0f, 0.0f };
    camera.up = { 0.0f, 1.0f, 0.0f };
    camera.fovy = fovy;
    camera.projection = CAMERA_PERSPECTIVE;
    return camera;
}

BoundingBox SceneBoundsOf(std::span<const Triangle> scene) {
    return nosp::spatial::OptimalSliceEvaluator::ComputeSceneBounds(scene);
}

// ---------------------------------------------------------------------------
// Trees
// ---------------------------------------------------------------------------

PartitionTree MakeDepthOneTree(std::int32_t axis, float t) {
    PartitionTree tree;
    tree.splits = { NodeSplit{ axis, t }, NodeSplit{}, NodeSplit{} };
    tree.parent = { PartitionTree::kInvalidNode, 0u, 0u };
    tree.child = { 1u, 2u,
                   PartitionTree::kInvalidNode, PartitionTree::kInvalidNode,
                   PartitionTree::kInvalidNode, PartitionTree::kInvalidNode };
    tree.depth = 1u;
    return tree;
}

/// Depth-2 tree whose four preorder nodes [0..3] carry the given splits, with the
/// four grandchildren as leaves.
PartitionTree MakeDepthTwoTree(NodeSplit root, NodeSplit left, NodeSplit right) {
    PartitionTree tree;
    tree.splits = { root, left, right, NodeSplit{}, NodeSplit{}, NodeSplit{}, NodeSplit{} };
    tree.parent = { PartitionTree::kInvalidNode, 0u, 0u, 1u, 1u, 2u, 2u };
    tree.child = { 1u, 2u, 3u, 4u, 5u, 6u,
                   PartitionTree::kInvalidNode, PartitionTree::kInvalidNode,
                   PartitionTree::kInvalidNode, PartitionTree::kInvalidNode,
                   PartitionTree::kInvalidNode, PartitionTree::kInvalidNode,
                   PartitionTree::kInvalidNode, PartitionTree::kInvalidNode };
    tree.depth = 2u;
    return tree;
}

/// Hand simulation of the depth-1 cost built from the REPOSITORY's own
/// primitives (HierarchicalLabeler::FilterRaysToBox, MeshSplitter::ClassifyTriangles,
/// MeshSplitter::ComputeStats) — the reference that proves the kernel's slab-test
/// semantics and its accounting are the ones CONTRACT §1 names, independent of
/// the profiler comparison.
struct HandDepthOneCost {
    float  cost = 0.0f;
    double boxTests = 0.0;
    double triTests = 0.0;
    std::size_t rootRays = 0;
    std::size_t leftRays = 0;
    std::size_t rightRays = 0;
    std::uint32_t leftCount = 0;
};

HandDepthOneCost HandSimulateDepthOne(std::span<const Triangle> scene,
                                      const BoundingBox&        sceneBounds,
                                      const PartitionTree&      tree,
                                      std::span<const Ray>      rays,
                                      float                     ct,
                                      float                     ci) {
    HandDepthOneCost out;
    std::vector<std::uint32_t> indices(scene.size());
    std::iota(indices.begin(), indices.end(), 0u);

    const std::size_t rootRays =
        nosp::spatial::HierarchicalLabeler::FilterRaysToBox(rays, sceneBounds).size();
    out.rootRays = rootRays;

    const NodeSplit split = tree.splits[0];
    const SplitPlane plane = SplitPlane::AxisAligned(split.axis, sceneBounds, split.t);
    std::uint32_t leftCount = 0;
    MeshSplitter::ClassifyTriangles(plane, scene, indices, leftCount);
    out.leftCount = leftCount;

    if (leftCount == 0 || leftCount == scene.size()) {
        // Degenerate: the builder falls back to a single leaf, whose only box
        // test is the root pop — and EVERY ray in the span pops the root, because
        // TraceRaySet pushes node 0 before any slab test runs.
        out.boxTests = static_cast<double>(rays.size());
        out.triTests = static_cast<double>(scene.size()) * static_cast<double>(rootRays);
    } else {
        const SplitStats stats = MeshSplitter::ComputeStats(scene, indices, leftCount);
        const std::size_t leftRays =
            nosp::spatial::HierarchicalLabeler::FilterRaysToBox(rays, stats.leftBox).size();
        const std::size_t rightRays =
            nosp::spatial::HierarchicalLabeler::FilterRaysToBox(rays, stats.rightBox).size();
        out.leftRays = leftRays;
        out.rightRays = rightRays;
        // |rays| root pops (whole span) plus the two child tests paid by each ray
        // that actually REACHES the root's children. On the 16x16 grid the
        // profiler reports 256 + 2*16 = 288: `GenerateRayGrid` puts ray origins on
        // the near plane, so only 16 of 256 rays pass the root's slab test, but all
        // 256 still pay the pop.
        out.boxTests = static_cast<double>(rays.size()) + 2.0 * static_cast<double>(rootRays);
        out.triTests = static_cast<double>(leftCount) * static_cast<double>(leftRays) +
                       static_cast<double>(scene.size() - leftCount) *
                           static_cast<double>(rightRays);
    }
    out.cost = static_cast<float>(ct * out.boxTests + ci * out.triTests);
    return out;
}

// ---------------------------------------------------------------------------
// Fixture payload helpers (the exporter test's MakeFullView pattern)
// ---------------------------------------------------------------------------
//
// [[maybe_unused]]: these build the deterministic 3-view/8-node payload the
// committed cross-language fixture is made of. Emitting that file is
// `nosp_hier_datagen --fixture`'s job (the Python suite reads it directly), so
// in this suite the helpers exist for the structural cases below and for a
// future in-suite fixture check — a translation unit that must compile under
// /W4 -WX cannot leave them undefined, and must not be forced to reference them
// artificially either.

[[maybe_unused]] nosp::spatial::LabelNode FixtureLeaf(std::uint32_t depth, std::uint32_t parent,
                                                      std::uint32_t tri, std::uint32_t rays) {
    nosp::spatial::LabelNode node{};
    node.bounds = { { -0.1f * static_cast<float>(depth), -0.2f, -0.3f },
                    { 0.1f * static_cast<float>(depth), 0.2f, 0.3f } };
    node.depth = depth;
    node.parent = parent;
    node.axis = -1;
    node.t = 0.5f;
    node.cost = std::numeric_limits<float>::infinity();
    node.triCount = tri;
    node.rayCount = rays;
    node.isLeaf = true;
    return node;
}

[[maybe_unused]] nosp::spatial::LabelNode FixtureInternal(std::uint32_t depth, std::uint32_t parent,
                                                         int axis, float t, float cost,
                                                         std::uint32_t tri, std::uint32_t rays,
                                                         unsigned stride) {
    nosp::spatial::LabelNode node{};
    node.bounds = { { -1.5f, -0.5f, -0.5f }, { 1.5f, 0.5f, 0.5f } };
    node.depth = depth;
    node.parent = parent;
    node.axis = axis;
    node.t = t;
    node.cost = cost;
    node.sahCost = cost * 1.6f;
    node.headroomPct = 37.5f;
    node.nearTie = (axis == 0);
    node.triCount = tri;
    node.rayCount = rays;
    node.isLeaf = false;
    node.costVector.resize(153);
    for (unsigned k = 0; k < 153; ++k) {
        node.costVector[k] = (k % stride == 0) ? std::numeric_limits<float>::infinity()
                                               : static_cast<float>(k) * 0.5f;
    }
    return node;
}

/// The deterministic 3-view / 8-node payload the committed fixture holds, built
/// exactly as tools/bench/hier_datagen.cpp --fixture builds it (and as
/// tests/spatial/test_hierarchical_dataset_exporter.cpp builds its own payload).
std::vector<HierarchicalExportView> MakeFixtureViews() {
    using nosp::spatial::kInvalidLabelNode;
    using nosp::spatial::LabelNode;

    HierarchicalExportView full{};
    full.pose.posX = 0.0f; full.pose.posY = 1.5f; full.pose.posZ = 6.0f;
    full.pose.rotW = 1.0f; full.pose.fov = 45.0f; full.pose.viewpointId = 1;
    full.label.valid = true;
    full.label.appliedDepth = 3;
    full.label.footprint = 0.4234f;

    LabelNode root = FixtureInternal(0, kInvalidLabelNode, 0, 0.42f, 1234.5f, 1500, 4096, 7);
    root.child[0] = 1; root.child[1] = 4;
    root.sahCost = 2000.0f; root.headroomPct = 38.275f;
    full.label.nodes.push_back(root);

    LabelNode left = FixtureInternal(1, 0, 1, 0.36f, 555.25f, 750, 2100, 5);
    left.child[0] = 2; left.child[1] = 3;
    full.label.nodes.push_back(left);
    full.label.nodes.push_back(FixtureLeaf(2, 1, 375, 1050));
    full.label.nodes.push_back(FixtureLeaf(2, 1, 375, 1048));

    LabelNode right = FixtureInternal(1, 0, 2, 0.61f, 890.5f, 750, 2096, 3);
    right.child[0] = 5; right.child[1] = 6;
    full.label.nodes.push_back(right);
    full.label.nodes.push_back(FixtureLeaf(2, 4, 380, 1030));
    full.label.nodes.push_back(FixtureLeaf(2, 4, 370, 1066));

    HierarchicalExportView single{};
    single.pose.posX = 1.25f; single.pose.rotW = 1.0f; single.pose.fov = 45.0f;
    single.pose.viewpointId = 7;
    single.label.valid = true;
    single.label.appliedDepth = 1;
    single.label.footprint = 0.0489f;
    single.label.nodes.push_back(FixtureLeaf(0, kInvalidLabelNode, 12, 0));

    HierarchicalExportView empty{};
    empty.pose.viewpointId = 99;
    empty.pose.rotW = 1.0f;

    return { full, single, empty };
}

bool ReadFileBytes(const std::filesystem::path& path, std::string& out) {    std::ifstream in(path, std::ios::binary);
    if (!in.is_open()) return false;
    out.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
    return true;
}

std::filesystem::path FindRepoRoot() {
    std::error_code ec;
    std::filesystem::path cur = std::filesystem::current_path(ec);
    for (int depth = 0; depth < 12 && !cur.empty(); ++depth) {
        if (std::filesystem::exists(cur / "CMakeLists.txt", ec) &&
            std::filesystem::exists(cur / "include" / "nosp" / "Core.hpp", ec)) {
            return cur;
        }
        const std::filesystem::path parent = cur.parent_path();
        if (parent.empty() || parent == cur) break;
        cur = parent;
    }
    return {};
}

// ---------------------------------------------------------------------------
// Cost kernel cases
// ---------------------------------------------------------------------------

/// THE critical case (CONTRACT §1): the kernel's number for a forced root split
/// is the shipped profiler's number. Asserted to 1e-4 RELATIVE, and the measured
/// delta is printed.
void CheckParityAgainstProfiler(const char*               label,
                                std::span<const Triangle> scene,
                                const BoundingBox&        sceneBounds,
                                std::span<const Ray>      rays,
                                std::int32_t              axis,
                                float                     t,
                                bool                      expectExact) {
    PartitionTree tree = MakeDepthOneTree(axis, t);

    nosp::spatial::BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(scene.size()));
    const SplitPlane plane = SplitPlane::AxisAligned(axis, sceneBounds, t);
    const nosp::spatial::FlatBVH bvh =
        nosp::spatial::SplitConstrainedBuilder::BuildWithSplit(scene, plane,
                                                               nosp::spatial::BuildConfig{},
                                                               arena);
    std::vector<nosp::spatial::RayHit> hits(rays.size());
    nosp::camera::ViewpointProfilerConfig profCfg{};
    profCfg.ct = 1.0f;
    profCfg.ci = 1.2f;
    const nosp::camera::ViewpointMetrics metrics =
        nosp::camera::ViewpointMetricProfiler::ProfileViewpoint(bvh, scene, rays, hits, profCfg);

    const float mine = RecursiveTreeCost(scene, sceneBounds, tree, rays, 1.0f, 1.2f);
    const double reference = metrics.primaryCost;
    const double delta = std::fabs(static_cast<double>(mine) - reference);
    const double relative = (reference > 0.0) ? delta / reference : delta;

    const HandDepthOneCost hand =
        HandSimulateDepthOne(scene, sceneBounds, tree, rays, 1.0f, 1.2f);

    std::printf("parity[%s]: recursive=%.6f profiler=%.6f relative-delta=%.3e "
                "(profiler boxTests=%llu triTests=%llu | hand boxTests=%.0f triTests=%.0f | "
                "rays=%zu rootRays=%zu leftRays=%zu rightRays=%zu)\n",
                label, static_cast<double>(mine), reference, relative,
                static_cast<unsigned long long>(metrics.boxTests),
                static_cast<unsigned long long>(metrics.triTests), hand.boxTests, hand.triTests,
                rays.size(), hand.rootRays, hand.leftRays, hand.rightRays);

    CHECK(relative <= 1e-4);
    if (expectExact) {
        // The integer counters are the real proof: same box tests, same triangle
        // tests, so the composite figures can only differ by float rounding.
        CHECK(static_cast<double>(metrics.boxTests) == hand.boxTests);
        CHECK(static_cast<double>(metrics.triTests) == hand.triTests);
        CHECK(delta <= 1e-3);
    }
    // The kernel agrees with the repository-primitive hand simulation in BOTH
    // cases (exact or not), which is what pins the slab-test semantics.
    CHECK_NEAR(mine, hand.cost, 1e-4);
    CHECK(RecursiveTreeCost(scene, sceneBounds, tree, rays, 1.0f, 1.2f) == mine);
}

void TestProfilerParity() {
    const std::vector<Triangle> scene = MakeTwoClusterScene();
    const BoundingBox bounds = SceneBoundsOf(scene);

    // (a) Hand-built ray set: 4 rays per cluster, all of them penetrating both
    // the scene box and exactly one child box. Nothing here can be pruned by the
    // traversal kernel's tMax shrink, so the two figures must agree BIT-EXACTLY.
    const float centres[2] = { -1.0f, 1.0f };
    const std::vector<Ray> rays = MakeClusterRays(centres, 4);
    CHECK(rays.size() == 8u);
    CheckParityAgainstProfiler("hand-rays", scene, bounds, rays, 0, 0.5f, true);

    // (b) A real 16x16 frustum grid from a perspective camera: most rays miss the
    // scene box outright, and every one of them still pays the root box test.
    std::vector<Ray> grid;
    grid.reserve(16u * 16u);
    nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(MakeCamera(), 16, 1.0f, grid, 0);
    CHECK(grid.size() == 256u);
    CheckParityAgainstProfiler("grid-16x16", scene, bounds, grid, 0, 0.5f, true);

    // (c) Degenerate forced root (t = 1 empties the h >= 0 side): the builder
    // falls back to a single leaf and the kernel measures the same collapse.
    CheckParityAgainstProfiler("degenerate-root", scene, bounds, rays, 0, 1.0f, true);
}

void TestLeafFormula() {
    const std::vector<Triangle> scene = MakeTwoClusterScene();
    const BoundingBox bounds = SceneBoundsOf(scene);
    const float centres[2] = { -1.0f, 1.0f };
    const std::vector<Ray> rays = MakeClusterRays(centres, 4);

    // A single-leaf tree: cost = ci * |T| * |R| plus the root's one box test per
    // ray. The leaf's own box test IS the root pop, so it is the same term.
    PartitionTree leafTree;
    leafTree.splits = { NodeSplit{} };
    leafTree.parent = { PartitionTree::kInvalidNode };
    leafTree.child = { PartitionTree::kInvalidNode, PartitionTree::kInvalidNode };
    leafTree.depth = 0u;

    const float ct = 1.0f;
    const float ci = 1.2f;
    const float expected = ct * static_cast<float>(rays.size()) +
                           ci * static_cast<float>(scene.size()) * static_cast<float>(rays.size());
    CHECK(RecursiveTreeCost(scene, bounds, leafTree, rays, ct, ci) == expected);

    // No rays at all -> no measurement.
    CHECK(RecursiveTreeCost(scene, bounds, leafTree, std::span<const Ray>{}, ct, ci) == 0.0f);
    // No scene at all -> no measurement.
    CHECK(RecursiveTreeCost(std::span<const Triangle>{}, bounds, leafTree, rays, ct, ci) == 0.0f);
    // Empty tree -> no measurement.
    CHECK(RecursiveTreeCost(scene, bounds, PartitionTree{}, rays, ct, ci) == 0.0f);

    std::printf("leaf-formula: ci*|T|*|R| + ct*|rays| = %.4f (exact) OK\n",
                static_cast<double>(expected));
}

void TestDegenerateSplitFallsBackToLeaf() {
    const std::vector<Triangle> scene = MakeTwoClusterScene();
    const BoundingBox bounds = SceneBoundsOf(scene);
    const float centres[2] = { -1.0f, 1.0f };
    const std::vector<Ray> rays = MakeClusterRays(centres, 4);

    // t = 0 puts every triangle on the h >= 0 side, t = 1 puts every triangle on
    // the h < 0 side. Both are refused (degenerate-split guard) and the node is
    // measured as a leaf instead of as a split, in all three shapes.
    PartitionTree wholeLeaf;
    wholeLeaf.splits = { NodeSplit{} };
    wholeLeaf.parent = { PartitionTree::kInvalidNode };
    wholeLeaf.child = { PartitionTree::kInvalidNode, PartitionTree::kInvalidNode };
    const float leafCost = RecursiveTreeCost(scene, bounds, wholeLeaf, rays, 1.0f, 1.2f);

    for (const float t : { 0.0f, 1.0f }) {
        const PartitionTree degenerate = MakeDepthOneTree(0, t);
        CHECK(RecursiveTreeCost(scene, bounds, degenerate, rays, 1.0f, 1.2f) == leafCost);
    }

    // A split with a MISSING child link is likewise measured as a leaf: the kernel
    // never invents a subtree.
    PartitionTree broken = MakeDepthOneTree(0, 0.5f);
    broken.child[0] = PartitionTree::kInvalidNode;
    CHECK(RecursiveTreeCost(scene, bounds, broken, rays, 1.0f, 1.2f) == leafCost);

    // An out-of-family axis is not a split either.
    PartitionTree oddAxis = MakeDepthOneTree(3, 0.5f);
    CHECK(RecursiveTreeCost(scene, bounds, oddAxis, rays, 1.0f, 1.2f) == leafCost);

    std::printf("degenerate-split: one-sided/missing-child/odd-axis all fall back to the "
                "leaf measurement (%.4f) OK\n",
                static_cast<double>(leafCost));
}

void TestDepthMonotonicity() {
    const std::vector<Triangle> scene = MakeFourClusterScene();
    const BoundingBox bounds = SceneBoundsOf(scene);
    const float centres[4] = { -1.5f, -0.5f, 0.5f, 1.5f };
    const std::vector<Ray> rays = MakeClusterRays(centres, 4); // 16 rays, 4 per cluster

    const PartitionTree depth1 = MakeDepthOneTree(0, 0.5f);
    // Each root child splits its own bounds at t = 0.5, which separates its two
    // clusters (and therefore its rays).
    const PartitionTree depth2 = MakeDepthTwoTree(NodeSplit{ 0, 0.5f }, NodeSplit{ 0, 0.5f },
                                                  NodeSplit{ 0, 0.5f });

    const float cost1 = RecursiveTreeCost(scene, bounds, depth1, rays, 1.0f, 1.2f);
    const float cost2 = RecursiveTreeCost(scene, bounds, depth2, rays, 1.0f, 1.2f);
    std::printf("monotonicity: depth1=%.4f depth2=%.4f ratio=%.4f (strictly lower required)\n",
                static_cast<double>(cost1), static_cast<double>(cost2),
                static_cast<double>(cost2) / static_cast<double>(cost1));
    CHECK(cost2 < cost1);

    // The SAME tree with degenerate child offsets measures EXACTLY like the
    // depth-1 tree: the improvement is the partition, not the shape — a child
    // whose split is refused is measured as a leaf and adds no box tests.
    const PartitionTree useless = MakeDepthTwoTree(NodeSplit{ 0, 0.5f }, NodeSplit{ 0, 0.0f },
                                                   NodeSplit{ 0, 0.0f });
    const float costUseless = RecursiveTreeCost(scene, bounds, useless, rays, 1.0f, 1.2f);
    CHECK(costUseless > cost2);
    CHECK(costUseless == cost1);
}

void TestDeterminism() {
    const std::vector<Triangle> scene = MakeFourClusterScene();
    const BoundingBox bounds = SceneBoundsOf(scene);
    const float centres[4] = { -1.5f, -0.5f, 0.5f, 1.5f };
    const std::vector<Ray> rays = MakeClusterRays(centres, 4);
    const PartitionTree tree = MakeDepthTwoTree(NodeSplit{ 0, 0.5f }, NodeSplit{ 1, 0.5f },
                                                NodeSplit{ 2, 0.5f });

    const float a = RecursiveTreeCost(scene, bounds, tree, rays, 1.0f, 1.2f);
    for (int i = 0; i < 8; ++i) {
        const float b = RecursiveTreeCost(scene, bounds, tree, rays, 1.0f, 1.2f);
        CHECK(std::memcmp(&a, &b, sizeof(float)) == 0); // identical BITS, not merely close
    }
    std::printf("determinism: 8 repeated calls bit-identical (%.6f) OK\n",
                static_cast<double>(a));
}

void TestBuildPredictedTree() {
    // Depth 1: three records, one internal, children 1 and 2.
    {
        const std::vector<NodeSplit> splits = { NodeSplit{ 0, 0.25f } };
        const PartitionTree tree = BuildPredictedTree(splits, 1);
        CHECK(tree.splits.size() == 3u);
        CHECK(tree.depth == 1u);
        CHECK(tree.splits[0].axis == 0 && tree.splits[0].t == 0.25f);
        CHECK(tree.splits[1].axis == -1 && tree.splits[2].axis == -1);
        CHECK(tree.parent[0] == PartitionTree::kInvalidNode);
        CHECK(tree.parent[1] == 0u && tree.parent[2] == 0u);
        CHECK(tree.child[0] == 1u && tree.child[1] == 2u);
    }

    // Depth 2: seven records, three internal, preorder parent < child everywhere.
    // The layout is COMPACTED preorder with explicit child links: node 1 is the
    // root's left child and node 4 its right child, because the left subtree's
    // records (1, 2, 3) precede the right subtree's (4, 5, 6).
    {
        const std::vector<NodeSplit> splits = { NodeSplit{ 0, 0.5f }, NodeSplit{ 1, 0.5f },
                                                NodeSplit{ 2, 0.5f } };
        const PartitionTree tree = BuildPredictedTree(splits, 2);
        CHECK(tree.splits.size() == 7u);
        CHECK(tree.depth == 2u);
        CHECK(tree.child.size() == tree.splits.size() * 2u);
        CHECK(tree.parent.size() == tree.splits.size());
        for (std::size_t i = 1; i < tree.splits.size(); ++i) {
            CHECK(tree.parent[i] < i); // the frozen preorder invariant
        }
        CHECK(tree.child[0] == 1u && tree.child[1] == 4u);
        CHECK(tree.child[2] == 2u && tree.child[3] == 3u);
        CHECK(tree.child[8] == 5u && tree.child[9] == 6u);
        for (const std::size_t i : { 2u, 3u, 5u, 6u }) {
            CHECK(tree.splits[i].axis == -1);
            CHECK(tree.child[i * 2] == PartitionTree::kInvalidNode);
            CHECK(tree.child[i * 2 + 1] == PartitionTree::kInvalidNode);
        }
        CHECK(tree.parent[4] == 0u && tree.parent[1] == 0u);
    }

    // A leaf prediction at the root collapses the whole tree to one record.
    {
        const std::vector<NodeSplit> splits = { NodeSplit{} };
        const PartitionTree tree = BuildPredictedTree(splits, 2);
        CHECK(tree.splits.size() == 1u);
        CHECK(tree.depth == 0u);
    }

    // A leaf on one child keeps that child's subtree unexpanded: 1 + 1 + 3 = 5,
    // and the surviving internal node's children are records 3 and 4.
    {
        const std::vector<NodeSplit> splits = { NodeSplit{ 0, 0.5f }, NodeSplit{}, NodeSplit{ 1, 0.5f } };
        const PartitionTree tree = BuildPredictedTree(splits, 2);
        CHECK(tree.splits.size() == 5u);
        CHECK(tree.depth == 2u);
        CHECK(tree.child[0] == 1u && tree.child[1] == 2u);
        CHECK(tree.child[2] == PartitionTree::kInvalidNode);
        CHECK(tree.child[3] == PartitionTree::kInvalidNode);
        CHECK(tree.child[4] == 3u && tree.child[5] == 4u);
    }

    // Offsets clamp into [0, 1] on the nodes that ARE split; a non-finite offset
    // becomes 0. Inputs are read at their LEVEL-MAJOR positions (root 0, children
    // 1 and 2, grandchildren 3..6), so entry 2 is the root's RIGHT child — which
    // lands at RECORD 4 in the compacted preorder output.
    {
        const std::vector<NodeSplit> splits = {
            NodeSplit{ 0, std::numeric_limits<float>::quiet_NaN() }, NodeSplit{ 0, -2.0f },
            NodeSplit{ 0, 5.0f }
        };
        const PartitionTree tree = BuildPredictedTree(splits, 2);
        CHECK(tree.splits.size() == 7u); // fully expanded: records == level-major slots
        CHECK(tree.splits[0].t == 0.0f); // NaN -> 0
        CHECK(tree.splits[1].t == 0.0f); // negative -> 0
        CHECK(tree.splits[4].t == 1.0f); // above 1 -> 1 (the root's right child)
        for (const std::size_t i : { 2u, 3u, 5u, 6u }) {
            CHECK(tree.splits[i].axis == -1); // no input entry at that slot: a leaf
        }

        const NodeSplit one[1] = { NodeSplit{ 0, 5.0f } };
        const PartitionTree shallow = BuildPredictedTree(std::span<const NodeSplit>(one, 1u), 1);
        CHECK(shallow.splits.size() == 3u);
        CHECK(shallow.splits[0].t == 1.0f); // above 1 -> 1
    }
    {
        std::vector<NodeSplit> splits(31u, NodeSplit{ 0, 0.5f });
        const PartitionTree tree = BuildPredictedTree(splits, 7); // clamped to kMaxDepth = 4
        CHECK(tree.splits.size() == 31u);
        CHECK(tree.depth == 4u);
    }

    // levels = 0 is a single root leaf.
    {
        const PartitionTree tree = BuildPredictedTree(std::span<const NodeSplit>{}, 0);
        CHECK(tree.splits.size() == 1u);
        CHECK(tree.depth == 0u);
    }

    std::printf("build-predicted-tree: 3/7/5/31-record shapes, preorder parents, clamped "
                "offsets OK\n");
}

// ---------------------------------------------------------------------------
// Features (CONTRACT §3.3)
// ---------------------------------------------------------------------------

void TestNodeFeatureFreeze() {
    // A hand-computable node: two triangles whose six vertices run along +X at
    // x = 0..5, y = z = 0. With R = 1:
    //   AABB centre (2.5, 0, 0), extents (5, 0, 0)
    //   vertex centroid (2.5, 0, 0)
    //   population covariance xx = 17.5/6 = 2.9166667, all other entries 0
    //   dominant eigenvector (1, 0, 0), sqrt(largest eigenvalue) = 1.7078251
    //   projected screen size: camera at (2.5, 0, 10), fovy 90 deg -> the screen
    //   span at distance 10 is 2*10*tan(45) = 20, the diagonal is 5 -> 0.25
    const std::vector<Triangle> tris = {
        Triangle{ { 0.0f, 0.0f, 0.0f }, { 1.0f, 0.0f, 0.0f }, { 2.0f, 0.0f, 0.0f } },
        Triangle{ { 3.0f, 0.0f, 0.0f }, { 4.0f, 0.0f, 0.0f }, { 5.0f, 0.0f, 0.0f } },
    };
    const BoundingBox nodeBounds = { { 0.0f, 0.0f, 0.0f }, { 5.0f, 0.0f, 0.0f } };
    Camera3D camera{};
    camera.position = { 2.5f, 0.0f, 10.0f };
    camera.target = { 2.5f, 0.0f, 0.0f };
    camera.up = { 0.0f, 1.0f, 0.0f };
    camera.fovy = 90.0f;
    camera.projection = CAMERA_PERSPECTIVE;

    NodeFeatures features;
    features.Fill(tris, nodeBounds, camera, 1.0f);

    const float expected[kNodeFeatureCount] = {
        2.5f, 0.0f, 0.0f,            // 0-2   AABB centre
        5.0f, 0.0f, 0.0f,            // 3-5   extents
        0.002f,                      // 6     primitive count / 1000
        2.5f, 0.0f, 0.0f,            // 7-9   vertex centroid
        2.9166667f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, // 10-15 covariance
        1.0f, 0.0f, 0.0f,            // 16-18 PCA axis
        1.7078251f,                  // 19    sqrt(largest eigenvalue) / R
        0.0f,                        // 20    caller-patched (node depth)
        0.25f,                       // 21    projected screen size
        0.0f,                        // 22    caller-patched (ray count)
        0.0f,                        // 23    caller-patched (node volume)
    };

    for (std::size_t i = 0; i < kNodeFeatureCount; ++i) {
        CHECK_NEAR(features.values[i], expected[i], 1e-5);
    }
    // The three caller-patched lanes are exactly 0.0f, not "some small number".
    CHECK(features.values[20] == 0.0f);
    CHECK(features.values[22] == 0.0f);
    CHECK(features.values[23] == 0.0f);

    std::printf("feature-freeze: 24 lanes asserted value by value (lanes 0-19, 21 computed; "
                "20/22/23 documented caller-patched zeros) OK\n");
}

void TestNodeFeatureInvariants() {
    const std::vector<Triangle> scene = MakeFourClusterScene();
    const float radius = 1.0f; // any positive R: the invariants below are exact in R
    const Camera3D camera = MakeCamera();

    // Per-cluster subsets, as the labeler/eval path would supply them.
    for (std::size_t cluster = 0; cluster < 4; ++cluster) {
        const std::span<const Triangle> subset(scene.data() + cluster * 4u, 4u);
        const BoundingBox nodeBounds = SceneBoundsOf(subset);
        NodeFeatures features;
        features.Fill(subset, nodeBounds, camera, radius);

        for (std::size_t i = 0; i < kNodeFeatureCount; ++i) {
            CHECK(std::isfinite(features.values[i]));
        }
        CHECK(features.values[21] >= 0.0f && features.values[21] <= 1.0f);
        CHECK(features.values[19] >= 0.0f);
        CHECK(features.values[6] == 4.0f / 1000.0f);

        // Sign canonicalization: the first non-zero PCA component is positive.
        const float axis[3] = { features.values[16], features.values[17], features.values[18] };
        for (int k = 0; k < 3; ++k) {
            if (axis[k] != 0.0f) {
                CHECK(axis[k] > 0.0f);
                break;
            }
        }
        // Unit norm.
        const double norm = std::sqrt(static_cast<double>(axis[0]) * axis[0] +
                                      static_cast<double>(axis[1]) * axis[1] +
                                      static_cast<double>(axis[2]) * axis[2]);
        CHECK_NEAR(norm, 1.0, 1e-5);
    }

    // Exact normalization invariants (no tolerance guessing): scaling the scene
    // radius by k scales lanes 0-5, 7-9 and 19 by 1/k and lanes 10-15 by 1/k^2.
    {
        const std::span<const Triangle> subset(scene.data(), 4u);
        const BoundingBox nodeBounds = SceneBoundsOf(subset);
        NodeFeatures a;
        NodeFeatures b;
        a.Fill(subset, nodeBounds, camera, 1.0f);
        b.Fill(subset, nodeBounds, camera, 2.0f);
        for (const std::size_t lane : { 0u, 1u, 2u, 3u, 4u, 5u, 7u, 8u, 9u, 19u }) {
            CHECK_NEAR(b.values[lane], a.values[lane] * 0.5, 1e-6);
        }
        for (std::size_t lane = 10; lane <= 15; ++lane) {
            CHECK_NEAR(b.values[lane], a.values[lane] * 0.25, 1e-6);
        }
        CHECK_NEAR(b.values[6], a.values[6], 1e-9);      // dimensionless
        CHECK_NEAR(b.values[21], a.values[21], 1e-6);    // distance/radius ratio
    }

    // An empty node fills zeros everywhere the geometry decides, EXCEPT the PCA
    // lane: an all-zero covariance is isotropic, and the frozen tie rule ("ties ->
    // lowest index wins") makes the dominant direction axis 0, i.e. (1, 0, 0).
    {
        NodeFeatures empty;
        empty.Fill(std::span<const Triangle>{}, BoundingBox{}, camera, 1.0f);
        for (const std::size_t lane : { 0u, 1u, 2u, 3u, 4u, 5u, 6u, 7u, 8u, 9u, 10u, 11u, 12u,
                                        13u, 14u, 15u, 19u, 21u, 23u }) {
            CHECK(empty.values[lane] == 0.0f);
        }
        CHECK(empty.values[16] == 1.0f);
        CHECK(empty.values[17] == 0.0f);
        CHECK(empty.values[18] == 0.0f);
    }

    // A plane of points (zero variance on one axis) exercises the same tie rule
    // through a real covariance.
    {
        const std::vector<Triangle> planar = {
            Triangle{ { -1.0f, 0.0f, 0.0f }, { 1.0f, 0.0f, 0.0f }, { 0.0f, 0.0f, 0.0f } },
        };
        NodeFeatures flat;
        flat.Fill(planar, BoundingBox{ { -1.0f, 0.0f, 0.0f }, { 1.0f, 0.0f, 0.0f } }, camera, 1.0f);
        CHECK(flat.values[16] == 1.0f || flat.values[17] == 1.0f || flat.values[18] == 1.0f);
    }

    std::printf("feature-invariants: finite, clipped lanes, unit PCA axis with positive first "
                "component, exact 1/R and 1/R^2 scaling OK\n");
}

void TestCameraFeatures() {
    const std::vector<Triangle> scene = MakeTwoClusterScene();
    const BoundingBox bounds = SceneBoundsOf(scene); // x in [-1.2, 1.2], half diag ~1.2041595

    Camera3D camera = MakeCamera(45.0f);
    camera.position = { 0.0f, 0.0f, 6.0f };
    camera.target = { 0.0f, 0.0f, 0.0f };

    CameraFeatures features;
    features.Fill(camera, bounds);

    for (std::size_t i = 0; i < kCameraFeatureCount; ++i) {
        CHECK(std::isfinite(features.values[i]));
    }
    CHECK(features.values[11] == 0.0f); // caller-patched footprint
    CHECK(features.values[3] == 0.0f && features.values[4] == 0.0f);
    CHECK_NEAR(features.values[5], -1.0, 1e-6); // looking down -Z
    CHECK_NEAR(features.values[7], 1.0, 1e-6);  // up = +Y (lane 6/7/8 = x/y/z)
    CHECK_NEAR(features.values[10], 0.7853981633974483, 1e-6); // 45 degrees in radians
    CHECK(features.values[9] > 0.0f);

    const double dirNorm = std::sqrt(static_cast<double>(features.values[3]) * features.values[3] +
                                     static_cast<double>(features.values[4]) * features.values[4] +
                                     static_cast<double>(features.values[5]) * features.values[5]);
    const double upNorm = std::sqrt(static_cast<double>(features.values[6]) * features.values[6] +
                                    static_cast<double>(features.values[7]) * features.values[7] +
                                    static_cast<double>(features.values[8]) * features.values[8]);
    CHECK_NEAR(dirNorm, 1.0, 1e-6);
    CHECK_NEAR(upNorm, 1.0, 1e-6);

    // A camera on the scene centre has distance 0 and a degenerate look direction
    // (-Z fallback), never NaN.
    Camera3D degenerate{};
    degenerate.position = { 0.0f, 0.0f, 0.0f };
    degenerate.target = { 0.0f, 0.0f, 0.0f };
    degenerate.up = { 0.0f, 0.0f, 0.0f };
    degenerate.fovy = 45.0f;
    CameraFeatures fallback;
    fallback.Fill(degenerate, bounds);
    CHECK(fallback.values[5] == -1.0f);
    CHECK(fallback.values[7] == 1.0f);
    CHECK(fallback.values[9] == 0.0f);

    std::printf("camera-features: unit look/up, radians fovy, distance/R, degenerate fallbacks "
                "OK\n");
}

// ---------------------------------------------------------------------------
// Predictor cases
// ---------------------------------------------------------------------------

#if defined(NOSP_HAVE_ONNXRUNTIME) || defined(NOSP_ENABLE_ONNXRUNTIME)
#define RECURSIVE_TEST_HAS_ORT 1
#include <onnxruntime_c_api.h>
#else
#define RECURSIVE_TEST_HAS_ORT 0
#endif

/// Header/DLL api-version probe (same guard tests/neural/test_model_hot_reload.cpp
/// uses): constructing an Ort::Env against a mismatched runtime DLL crashes, so
/// skip honestly instead.
#if RECURSIVE_TEST_HAS_ORT
bool OrtApiUsable(const char* testName) {
    const OrtApiBase* apiBase = OrtGetApiBase();
    const OrtApi* api = (apiBase != nullptr) ? apiBase->GetApi(ORT_API_VERSION) : nullptr;
    if (api == nullptr) {
        ++g_skipped;
        std::printf("%s: SKIPPED -- loaded onnxruntime DLL %s does not provide ORT_API_VERSION %d\n",
                    testName, (apiBase != nullptr) ? apiBase->GetVersionString() : "(none)",
                    ORT_API_VERSION);
        return false;
    }
    return true;
}
#endif

void TestMockStepAndPredict() {
    RecursivePredictor predictor;
    CHECK(predictor.GetConfig().maxNodes == 15u);
    CHECK(predictor.GetConfig().levels == 4u);
    CHECK(predictor.GetConfig().maxDepth == 4u);
    CHECK(predictor.GetConfig().warmupRuns == 8u);
    CHECK(!predictor.Ready());
    CHECK(!predictor.StepLevel({}, {}, {}, {}, {})); // never ready before Load

    std::string error = "sentinel";
    // An empty path requests the deterministic mock step explicitly, which is how
    // this suite exercises the predictor in BOTH build configurations.
    CHECK(predictor.Load(std::filesystem::path{}, &error));
    CHECK(error.empty());
    CHECK(predictor.Ready());
    CHECK(predictor.UsingMockStep()); // the runtime label a consumer must trust

    const std::uint32_t n = predictor.GetConfig().maxNodes;
    std::vector<float> nodeFeatures(static_cast<std::size_t>(n) * kNodeFeatureCount, 0.0f);
    std::vector<float> cameraFeatures(static_cast<std::size_t>(n) * kCameraFeatureCount, 0.0f);
    std::vector<std::uint32_t> parents(n, PartitionTree::kInvalidNode);
    std::vector<float> hidden(static_cast<std::size_t>(n) * kHiddenSize, 0.0f);
    std::vector<NodeSplit> splits(n, NodeSplit{});

    for (std::uint32_t i = 1; i < n; ++i) parents[i] = 0u;

    // Wrong span sizes are rejected, never read past.
    CHECK(!predictor.StepLevel(std::span<const float>(nodeFeatures.data(), nodeFeatures.size() - 1),
                               cameraFeatures, parents, hidden, splits));
    CHECK(!predictor.StepLevel(nodeFeatures, cameraFeatures,
                               std::span<const std::uint32_t>(parents.data(), 3u), hidden, splits));
    CHECK(!predictor.StepLevel(nodeFeatures, cameraFeatures, parents,
                               std::span<float>(hidden.data(), 4u), splits));
    CHECK(!predictor.StepLevel(nodeFeatures, cameraFeatures, parents, hidden,
                               std::span<NodeSplit>(splits.data(), 2u)));
    // An out-of-range parent link (not the sentinel, not a batch row) is refused.
    {
        std::vector<std::uint32_t> bad = parents;
        bad[1] = 99u;
        CHECK(!predictor.StepLevel(nodeFeatures, cameraFeatures, bad, hidden, splits));
    }

    // Mock step: the root splits along its dominant PCA axis at t = 0.5; every
    // non-root row is a leaf.
    nodeFeatures[16] = 0.1f;
    nodeFeatures[17] = -0.9f;
    nodeFeatures[18] = 0.4f;
    CHECK(predictor.StepLevel(nodeFeatures, cameraFeatures, parents, hidden, splits));
    CHECK(splits[0].axis == 1);
    CHECK(splits[0].t == 0.5f);
    for (std::uint32_t i = 1; i < n; ++i) {
        CHECK(splits[i].axis == -1);
    }

    // Determinism: the same batch yields the same splits, bit for bit.
    std::vector<NodeSplit> again(n, NodeSplit{});
    CHECK(predictor.StepLevel(nodeFeatures, cameraFeatures, parents, hidden, again));
    for (std::uint32_t i = 0; i < n; ++i) {
        CHECK(std::memcmp(&splits[i], &again[i], sizeof(NodeSplit)) == 0);
    }

    // Predict == levels StepLevel calls; the tree is exactly the one its splits
    // imply (mock children are leaves, so depth-1 trees for every level count).
    PartitionTree tree;
    CHECK(predictor.Predict(nodeFeatures, cameraFeatures, parents, 2u, tree));
    CHECK(tree.splits.size() == 3u);
    CHECK(tree.depth == 1u);
    CHECK(tree.splits[0].axis == 1 && tree.splits[0].t == 0.5f);
    CHECK(tree.parent[1] == 0u && tree.parent[2] == 0u);

    CHECK(predictor.Predict(nodeFeatures, cameraFeatures, parents, 1u, tree));
    CHECK(tree.splits.size() == 3u);

    // `levels` StepLevel calls, one per level, over the caller's whole batch: the
    // batch must hold the tree's internal rows (2^levels - 1). The default of 15
    // covers levels <= 4 exactly; a deeper request is refused in every
    // configuration, and a batch too small for the tree is refused too.
    CHECK(predictor.Predict(nodeFeatures, cameraFeatures, parents, 4u, tree));
    CHECK(tree.splits.size() == 3u); // mock: only the root splits, so 3 records
    CHECK(tree.depth == 1u);
    CHECK(!predictor.Predict(nodeFeatures, cameraFeatures, parents, 5u, tree));
    CHECK(!predictor.Predict(nodeFeatures, cameraFeatures, parents, 0u, tree));
    {
        RecursivePredictor::Config cfg{};
        cfg.maxNodes = 4; // 2^3 - 1 = 7 internal rows do not fit
        RecursivePredictor narrow(cfg);
        CHECK(narrow.Load(std::filesystem::path{}));
        std::vector<float> nf(4u * kNodeFeatureCount, 0.0f);
        std::vector<float> cf(4u * kCameraFeatureCount, 0.0f);
        std::vector<std::uint32_t> pp(4u, nosp::neural::PartitionTree::kInvalidNode);
        PartitionTree small;
        CHECK(narrow.Predict(nf, cf, pp, 2u, small));
        CHECK(!narrow.Predict(nf, cf, pp, 3u, small));
    }
    {
        RecursivePredictor::Config cfg{};
        cfg.maxNodes = 31;
        RecursivePredictor wide(cfg);
        CHECK(wide.GetConfig().maxNodes == 31u);
        CHECK(wide.Load(std::filesystem::path{}));
        std::vector<float> wf(31u * kNodeFeatureCount, 0.0f);
        std::vector<float> wc(31u * kCameraFeatureCount, 0.0f);
        std::vector<std::uint32_t> wp(31u, 0u);
        wp[0] = PartitionTree::kInvalidNode;
        wf[16] = 1.0f;
        PartitionTree wide4;
        CHECK(wide.Predict(wf, wc, wp, 4u, wide4));
        CHECK(wide4.splits.size() == 3u); // mock: only the root splits
        CHECK(!wide.Predict(wf, wc, wp, 5u, wide4));
    }

    std::printf("predictor: mock step axis=%d t=%.2f, size rejections, Predict levels 1/2/4 "
                "node counts OK (config maxNodes=%u)\n",
                splits[0].axis, static_cast<double>(splits[0].t), n);
}

void TestAssignTreeSlots() {
    using nosp::neural::AssignTreeSlots;
    constexpr std::uint32_t kInv = PartitionTree::kInvalidNode;

    // A full depth-2 tree in PREORDER: 0 root, 1 L, 2 LL, 3 LR, 4 R, 5 RL, 6 RR.
    // Level-major slots must be root 0, L 1, R 2, LL 3, LR 4, RL 5, RR 6 — so
    // row 2 (LL) is slot 3, NOT the root's right child (the bug this guards).
    const std::uint32_t preorder[7] = { kInv, 0u, 1u, 1u, 0u, 4u, 4u };
    std::uint32_t slots[7] = {};
    AssignTreeSlots(preorder, slots);
    const std::uint32_t expected[7] = { 0u, 1u, 3u, 4u, 2u, 5u, 6u };
    for (int i = 0; i < 7; ++i) CHECK(slots[i] == expected[i]);

    // Rejections: padding roots, a parent at a later row, a third child.
    const std::uint32_t odd[6] = { kInv, 0u, kInv, 0u, 0u, 5u };
    std::uint32_t oddSlots[6] = {};
    AssignTreeSlots(odd, oddSlots);
    CHECK(oddSlots[0] == 0u && oddSlots[1] == 1u && oddSlots[3] == 2u);
    CHECK(oddSlots[2] == kInv); // padding root
    CHECK(oddSlots[4] == kInv); // third child of row 0
    CHECK(oddSlots[5] == kInv); // self/later parent

    // End to end through BuildPredictedTree: per-row splits in preorder placed
    // by slot give the right child its OWN split (axis 2), not LL's (axis 1).
    const NodeSplit rowSplits[3] = { { 0, 0.5f }, { 1, 0.25f }, { 2, 0.75f } }; // root, L, R
    const std::uint32_t rowParents[3] = { kInv, 0u, 0u };
    std::uint32_t rowSlots[3] = {};
    AssignTreeSlots(rowParents, rowSlots);
    NodeSplit levelMajor[3] = {};
    for (int i = 0; i < 3; ++i) levelMajor[rowSlots[i]] = rowSplits[i];
    const PartitionTree tree = nosp::neural::BuildPredictedTree(levelMajor, 2u);
    CHECK(tree.splits.size() == 7u);
    if (tree.splits.size() == 7u) {
        const std::uint32_t right = tree.child[1];
        CHECK(right != kInv && tree.splits[right].axis == 2);
        CHECK(tree.splits[tree.child[0]].axis == 1);
    }
    std::printf("assign-tree-slots: preorder -> level-major mapping OK\n");
}

void TestLatencyBudget() {
    RecursivePredictor predictor;
    CHECK(predictor.Load(std::filesystem::path{}));

    RecursivePredictor::LatencyStats stats{};
    CHECK(predictor.MeasureLatency(4u, 200u, stats));
    CHECK(stats.meanUs >= 0.0);
    CHECK(stats.p50Us >= 0.0);
    CHECK(stats.p99Us >= stats.p50Us);
    CHECK(std::isfinite(stats.meanUs) && std::isfinite(stats.p99Us));

    // The MOCK path's timing is a harness sanity check only. It says nothing
    // about `depth-latency-budget`, which is a property of the REAL step graph
    // (measured in TestLoadContractRejections when a probe graph exists, and by
    // nosp_recursive_eval's LATENCY_JSON), so no budget is asserted here.
    std::printf("latency[mock step, D=4, 4 StepLevel calls]: mean=%.3f us p99=%.3f us "
                "(harness only; NOT the depth-latency-budget figure)\n",
                stats.meanUs, stats.p99Us);

    // Rejections.
    CHECK(!predictor.MeasureLatency(0u, 10u, stats));
    CHECK(!predictor.MeasureLatency(5u, 10u, stats));
    CHECK(!predictor.MeasureLatency(4u, 0u, stats));
}

void TestZeroAllocationPaths() {
    nosp::test::WarmUpAllocator();

    // --- RecursiveTreeCost (kernel hot path) --------------------------------
    const std::vector<Triangle> scene = MakeFourClusterScene();
    const BoundingBox bounds = SceneBoundsOf(scene);
    const float centres[4] = { -1.5f, -0.5f, 0.5f, 1.5f };
    const std::vector<Ray> rays = MakeClusterRays(centres, 4);
    const PartitionTree tree = MakeDepthTwoTree(NodeSplit{ 0, 0.5f }, NodeSplit{ 0, 0.5f },
                                                NodeSplit{ 0, 0.5f });

    const float warm = RecursiveTreeCost(scene, bounds, tree, rays, 1.0f, 1.2f); // reserves scratch
    CHECK(warm > 0.0f);

    nosp::test::ResetAllocCounters();
    NOSP_EXPECT_NO_ALLOC({
        const float cost = RecursiveTreeCost(scene, bounds, tree, rays, 1.0f, 1.2f);
        CHECK(cost == warm);
    });
    CHECK(nosp::test::GetFailureCount() == 0);
    const std::size_t costAllocs = nosp::test::CaptureAllocSnapshot();
    CHECK(costAllocs == 0u);

    // --- StepLevel (inference hot path, mock step) --------------------------
    RecursivePredictor predictor;
    CHECK(predictor.Load(std::filesystem::path{}));
    const std::uint32_t n = predictor.GetConfig().maxNodes;
    std::vector<float> nodeFeatures(static_cast<std::size_t>(n) * kNodeFeatureCount, 0.0f);
    std::vector<float> cameraFeatures(static_cast<std::size_t>(n) * kCameraFeatureCount, 0.0f);
    std::vector<std::uint32_t> parents(n, PartitionTree::kInvalidNode);
    std::vector<float> hidden(static_cast<std::size_t>(n) * kHiddenSize, 0.0f);
    std::vector<NodeSplit> splits(n, NodeSplit{});
    nodeFeatures[16] = 1.0f;

    CHECK(predictor.StepLevel(nodeFeatures, cameraFeatures, parents, hidden, splits)); // warm-up

    nosp::test::ResetAllocCounters();
    NOSP_EXPECT_NO_ALLOC({
        for (int i = 0; i < 4; ++i) {
            CHECK(predictor.StepLevel(nodeFeatures, cameraFeatures, parents, hidden, splits));
        }
    });
    CHECK(nosp::test::GetFailureCount() == 0);
    const std::size_t stepAllocs = nosp::test::CaptureAllocSnapshot();

    std::printf("no-alloc: warm RecursiveTreeCost %zu allocations, warm StepLevel (mock step) "
                "%zu allocations over 4 calls OK\n",
                costAllocs, stepAllocs);
    CHECK(stepAllocs == 0u);
}

void TestLoadContractRejections() {
    // A path that does not exist is a load failure with an actionable message --
    // in ANY configuration in which a graph could be read. Without ONNX Runtime
    // the mock step is installed for any path, which is the documented behaviour.
    RecursivePredictor predictor;
    std::string error;
    const bool ok = predictor.Load("does/not/exist/model.onnx", &error);
#if RECURSIVE_TEST_HAS_ORT
    CHECK(!ok);
    CHECK(!predictor.Ready());
    CHECK(predictor.UsingMockStep()); // nothing loaded is never "a real session"
    CHECK(error.find("no such file") != std::string::npos);
    std::printf("load-rejections: missing file refused with '%s' OK\n", error.c_str());
#else
    CHECK(ok);
    CHECK(predictor.Ready());
    std::printf("load-rejections: no ONNX Runtime in this build -> mock step for any path OK\n");
#endif

#if RECURSIVE_TEST_HAS_ORT
    if (!OrtApiUsable("TestLoadContractRejections")) return;

    const std::filesystem::path root = FindRepoRoot();
    CHECK(!root.empty());
    if (root.empty()) return;

    // The checked-in Model 2 LUT artifact is a real, loadable ONNX graph that is
    // NOT a step graph: it declares one input (camera_pose) and two outputs. The
    // loader must refuse it by name/shape/count, never by crashing.
    const std::filesystem::path model2 = root / "assets" / "neural" / "nosp_model2_lut.onnx";
    if (std::filesystem::exists(model2)) {
        RecursivePredictor wrong;
        std::string message;
        CHECK(!wrong.Load(model2, &message));
        CHECK(!wrong.Ready());
        CHECK(message.find("exactly 3 inputs") != std::string::npos);
        std::printf("load-rejections: Model 2 LUT refused (\"%s\") OK\n", message.c_str());
    } else {
        std::printf("load-rejections: assets/neural/nosp_model2_lut.onnx absent, case skipped\n");
    }

    // OPTIONAL probe artifacts (generated by hand during development, never
    // committed): a conforming step graph and a wrong-shape variant. When they
    // exist, the real ORT path is exercised end to end here.
    const std::filesystem::path probeDir = root / "build" / "recursive_step_probe";
    const std::filesystem::path good = probeDir / "model.onnx";
    const std::filesystem::path bad = probeDir / "model_wrong_shape.onnx";

    if (std::filesystem::exists(good)) {
        RecursivePredictor real;
        std::string message;
        CHECK(real.Load(good, &message));
        if (real.Ready()) {
            // A real session must never be reported as the mock path, and vice
            // versa: the CLI labels its LATENCY_JSON line with exactly this.
            CHECK(!real.UsingMockStep());
            const std::uint32_t n = real.GetConfig().maxNodes;
            std::vector<float> nf(static_cast<std::size_t>(n) * kNodeFeatureCount, 0.0f);
            std::vector<float> cf(static_cast<std::size_t>(n) * kCameraFeatureCount, 0.0f);
            std::vector<std::uint32_t> parents(n, PartitionTree::kInvalidNode);
            for (std::uint32_t i = 1; i < n; ++i) parents[i] = 0u;
            std::vector<float> hidden(static_cast<std::size_t>(n) * kHiddenSize, 0.0f);
            std::vector<NodeSplit> splits(n, NodeSplit{});
            CHECK(real.StepLevel(nf, cf, parents, hidden, splits));
            for (const NodeSplit& s : splits) {
                CHECK(s.axis >= -1 && s.axis <= 2);
                CHECK(s.t >= 0.0f && s.t <= 1.0f);
            }
            PartitionTree tree;
            CHECK(real.Predict(nf, cf, parents, 2u, tree));
            CHECK(tree.splits.size() >= 1u);

            RecursivePredictor::LatencyStats one{};
            RecursivePredictor::LatencyStats stats{};
            CHECK(real.MeasureLatency(1u, 200u, one));
            CHECK(real.MeasureLatency(4u, 200u, stats));
            std::printf("latency[REAL ORT graph %s]: levels=1 mean=%.3f us p99=%.3f us | "
                        "levels=4 mean=%.3f us p50=%.3f us p99=%.3f us\n",
                        good.string().c_str(), one.meanUs, one.p99Us, stats.meanUs, stats.p50Us,
                        stats.p99Us);
            // `depth-latency-budget` (P99 < 200 us for levels = 4) is an OPEN
            // sub-task: the probe graph is an optional, uncommitted artifact, so
            // its figure is REPORTED here, not asserted, and the backlog records
            // the measured value. A D=4 autoregressive prediction is four Runs.
            std::printf("latency[REAL ORT graph]: depth-latency-budget %s -- p99 %.3f us for "
                        "levels=4 (%.3f us mean per Run over %u rows; budget < 200 us)\n",
                        stats.p99Us < 200.0 ? "MET" : "MISSED", stats.p99Us,
                        stats.meanUs / 4.0, n);
        }
    } else {
        std::printf("load-rejections: no optional step graph at %s, real-ORT case skipped\n",
                    good.string().c_str());
    }

    if (std::filesystem::exists(bad)) {
        RecursivePredictor wrong;
        std::string message;
        CHECK(!wrong.Load(bad, &message));
        CHECK(!wrong.Ready());
        std::printf("load-rejections: wrong-shape probe refused (\"%s\") OK\n", message.c_str());
    } else {
        std::printf("load-rejections: no wrong-shape probe at %s, case skipped\n",
                    bad.string().c_str());
    }
#else
    std::printf("load-rejections: ONNX Runtime not compiled in, graph-contract cases skipped\n");
#endif
}

// ---------------------------------------------------------------------------
// Committed fixture
// ---------------------------------------------------------------------------

void TestFixtureFile() {
    const std::filesystem::path root = FindRepoRoot();
    CHECK(!root.empty());
    if (root.empty()) return;

    const std::filesystem::path fixture =
        root / "tools" / "training" / "tests" / "fixtures" / "hier_export_fixture.hier";
    if (!std::filesystem::exists(fixture)) {
        ++g_failures;
        std::fprintf(stderr, "FAIL %s:%d: fixture missing: %s\n", __FILE__, __LINE__,
                     fixture.string().c_str());
        return;
    }

    std::string bytes;
    CHECK(ReadFileBytes(fixture, bytes));
    // 64 + 3 * 52 + 8 * 684, the NOSPHIE v1 layout the exporter pins.
    CHECK(bytes.size() == 64u + 3u * 52u + 8u * 684u);
    CHECK(bytes.size() == 5692u);

    const std::uint32_t crc =
        nosp::spatial::ComputeCRC32(bytes.data(), bytes.size(), 0u);
    CHECK(crc == 0xC9B863BCu);

    HierarchicalDatasetHeader header{};
    std::vector<HierarchicalExportView> views;
    std::string error;
    CHECK(HierarchicalDatasetFile::Read(fixture, header, views, &error));
    CHECK(error.empty());
    CHECK(header.viewCount == 3u);
    CHECK(header.nodeCount == 8u);
    CHECK(header.candidateCount == 153u);
    CHECK(header.nodeRecordSize == 684u);
    CHECK(header.ct == 1.0f && header.ci == 1.2f);
    CHECK(views.size() == 3u);
    if (views.size() == 3u) {
        // View 0: the 7-node preorder tree (root + left subtree + right subtree).
        CHECK(views[0].label.valid);
        CHECK(views[0].label.appliedDepth == 3u);
        CHECK(views[0].label.nodes.size() == 7u);
        CHECK(views[0].pose.viewpointId == 1u);
        CHECK(views[0].label.nodes[0].axis == 0);
        CHECK(views[0].label.nodes[0].t == 0.42f);
        CHECK(views[0].label.nodes[0].child[0] == 1u);
        CHECK(views[0].label.nodes[0].child[1] == 4u);
        CHECK(views[0].label.nodes[1].axis == 1);
        CHECK(views[0].label.nodes[4].axis == 2);
        CHECK(views[0].label.nodes[2].isLeaf && views[0].label.nodes[6].isLeaf);
        CHECK(views[0].label.nodes[0].costVector.size() == 153u);
        CHECK(std::isinf(views[0].label.nodes[0].costVector[0]));
        // View 1: a single unlabelled leaf; view 2: the empty-scene result.
        CHECK(views[1].label.nodes.size() == 1u);
        CHECK(views[1].label.nodes[0].child[0] == nosp::spatial::kInvalidLabelNode);
        CHECK(views[2].label.nodes.empty());
        CHECK(!views[2].label.valid);
    }

    std::printf("fixture: %zu bytes, CRC32=0x%08X, 3 views / 8 nodes, appliedDepth=%u OK\n",
                bytes.size(), crc, views.empty() ? 0u : views[0].label.appliedDepth);

    // Byte-stability: rebuilding the SAME payload must reproduce the committed
    // file byte for byte. This is the property the Python round-trip and the
    // nosp_hier_datagen --fixture producer both rely on.
    std::error_code ec;
    std::filesystem::create_directories("out", ec);
    const std::filesystem::path rebuiltPath = "out/test_recursive_predictor_fixture.hier";
    CHECK(HierarchicalDatasetFile::Write(rebuiltPath, MakeFixtureViews(), 1.0f, 1.2f));
    std::string rebuilt;
    CHECK(ReadFileBytes(rebuiltPath, rebuilt));
    CHECK(rebuilt == bytes);
    std::filesystem::remove(rebuiltPath, ec);
}

} // namespace

int main() {
    TestProfilerParity();
    TestLeafFormula();
    TestDegenerateSplitFallsBackToLeaf();
    TestDepthMonotonicity();
    TestDeterminism();
    TestBuildPredictedTree();
    TestNodeFeatureFreeze();
    TestNodeFeatureInvariants();
    TestCameraFeatures();
    TestMockStepAndPredict();
    TestAssignTreeSlots();
    TestZeroAllocationPaths();
    TestLatencyBudget();
    TestLoadContractRejections();
    TestFixtureFile();

    std::printf("Checks: %d, Failures: %d, Skipped: %d\n", g_checks, g_failures, g_skipped);
    if (g_failures != 0) return 1;
    return (g_skipped == 0) ? 0 : 77;
}

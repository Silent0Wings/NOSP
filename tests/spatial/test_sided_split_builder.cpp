// Tests for nosp::spatial::SidedSplitBuilder (asymmetric-split-depth-experiment,
// plan Stage 3 / HTP G, U, N, I) and the per-side labeller budgets it relies on.
//
// Self-contained harness in the style of test_split_constrained_builder.cpp
// (CHECK macro, own main(), PASS/FAIL). Synthetic deterministic meshes only: the
// asset pipeline is not needed. Nothing here is a benchmark; the full grid is a run.
//
// Groups:
//   G  symmetric sided build == BuildWithSplit / BuildWithSplitTree, bit for bit
//   U  near/far side budgets respected (leaves, labelled depths, far independence)
//   N  invalid configs / budgets rejected; degenerate root falls back
//   I  traversal parity vs brute force on asymmetric trees; far-share counters
//      equal TraceRaySet's counters and show the occluded far side on a constructed scene

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/spatial/HierarchicalLabeler.hpp"
#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SidedSplitBuilder.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

namespace {

using nosp::spatial::BuildArena;
using nosp::spatial::BuildConfig;
using nosp::spatial::FlatBVH;
using nosp::spatial::HierarchicalLabel;
using nosp::spatial::HierarchicalLabeler;
using nosp::spatial::HierarchicalLabelerConfig;
using nosp::spatial::SideBuildConfig;
using nosp::spatial::SideInfo;
using nosp::spatial::SidedSplitBuilder;
using nosp::spatial::SplitConstrainedBuilder;
using nosp::spatial::SplitPlane;
using nosp::spatial::Triangle;
using PlaneNode = SplitConstrainedBuilder::PlaneNode;

int g_checks = 0;
int g_failures = 0;

#define CHECK(cond)                                                                 \
    do {                                                                            \
        ++g_checks;                                                                 \
        if (!(cond)) {                                                              \
            ++g_failures;                                                           \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);    \
        }                                                                           \
    } while (0)

/// Deterministic LCG (no <random> distribution differences across toolchains).
struct Lcg {
    std::uint64_t s;
    float next01() {
        s = s * 6364136223846793005ULL + 1442695040888963407ULL;
        return static_cast<float>((s >> 11) * (1.0 / 9007199254740992.0));
    }
    float range(float lo, float hi) { return lo + (hi - lo) * next01(); }
};

/// Triangles spread through (-2,-1,-2)..(2,1,2) with +-0.12 vertex jitter.
std::vector<Triangle> MakeScene(std::size_t count, std::uint64_t seed) {
    Lcg rng{ seed };
    std::vector<Triangle> tris;
    tris.reserve(count);
    for (std::size_t i = 0; i < count; ++i) {
        const float cx = rng.range(-2.0f, 2.0f);
        const float cy = rng.range(-1.0f, 1.0f);
        const float cz = rng.range(-2.0f, 2.0f);
        auto jit = [&rng]() { return rng.range(-0.12f, 0.12f); };
        Triangle t{};
        t.v0 = { cx + jit(), cy + jit(), cz + jit() };
        t.v1 = { cx + jit(), cy + jit(), cz + jit() };
        t.v2 = { cx + jit(), cy + jit(), cz + jit() };
        tris.push_back(t);
    }
    return tris;
}

Camera3D MakeCamera(float x, float y, float z) {
    Camera3D cam{};
    cam.position = { x, y, z };
    cam.target = { 0.0f, 0.0f, 0.0f };
    cam.up = { 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    cam.projection = CAMERA_PERSPECTIVE;
    return cam;
}

std::vector<Ray> GridRays(const Camera3D& cam, std::uint32_t res) {
    std::vector<Ray> rays;
    nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(cam, res, 1.0f, rays, 0u);
    return rays;
}

/// Root box of a scene: the depth-0 TightBox the builders use for their root.
::BoundingBox RootBox(std::span<const Triangle> tris, BuildArena& arena) {
    BuildConfig probe{};
    probe.maxDepth = 0;
    return SplitConstrainedBuilder::BuildDefaultSAH(tris, probe, arena).nodes[0].box;
}

bool SameTree(const FlatBVH& a, const FlatBVH& b) {
    if (a.nodes.size() != b.nodes.size() || a.primIndices != b.primIndices) return false;
    return a.nodes.empty() ||
           std::memcmp(a.nodes.data(), b.nodes.data(),
                       a.nodes.size() * sizeof(nosp::spatial::BvhNode)) == 0;
}

/// Structural serialization of the subtree at \p idx: boxes, counts, axes and the
/// primitive ids of every leaf, in DFS order. Independent of node numbering.
void Serialize(const FlatBVH& b, std::uint32_t idx, std::vector<float>& out) {
    const nosp::spatial::BvhNode& n = b.nodes[idx];
    out.push_back(n.box.min.x);
    out.push_back(n.box.min.y);
    out.push_back(n.box.min.z);
    out.push_back(n.box.max.x);
    out.push_back(n.box.max.y);
    out.push_back(n.box.max.z);
    out.push_back(static_cast<float>(n.count));
    out.push_back(static_cast<float>(n.axis));
    if (n.count > 0) {
        for (std::uint32_t k = 0; k < n.count; ++k) {
            out.push_back(static_cast<float>(b.primIndices[n.leftOrFirst + k]));
        }
    } else {
        Serialize(b, n.leftOrFirst, out);
        Serialize(b, n.leftOrFirst + 1u, out);
    }
}

/// Leaves (count, and the primitive count) under subtree \p idx.
void CollectLeafCounts(const FlatBVH& b, std::uint32_t idx, std::vector<std::uint32_t>& counts) {
    const nosp::spatial::BvhNode& n = b.nodes[idx];
    if (n.count > 0) {
        counts.push_back(n.count);
        return;
    }
    CollectLeafCounts(b, n.leftOrFirst, counts);
    CollectLeafCounts(b, n.leftOrFirst + 1u, counts);
}

std::uint32_t CountNodesUnder(const FlatBVH& b, std::uint32_t idx) {
    const nosp::spatial::BvhNode& n = b.nodes[idx];
    if (n.count > 0) return 1u;
    return 1u + CountNodesUnder(b, n.leftOrFirst) + CountNodesUnder(b, n.leftOrFirst + 1u);
}

/// Labelled-node depths under a label subtree; the maximum seen.
std::uint32_t MaxLabelledDepth(const HierarchicalLabel& label, std::uint32_t idx) {
    const nosp::spatial::LabelNode& n = label.nodes[idx];
    std::uint32_t best = n.isLeaf ? 0u : n.depth;
    if (n.child[0] != nosp::spatial::kInvalidLabelNode && n.child[1] != nosp::spatial::kInvalidLabelNode) {
        const std::uint32_t d0 = MaxLabelledDepth(label, n.child[0]);
        const std::uint32_t d1 = MaxLabelledDepth(label, n.child[1]);
        best = std::max(best, std::max(d0, d1));
    }
    return best;
}

// ---------------------------------------------------------------------------
// G: symmetric sided build reproduces the existing builders bit for bit.
// ---------------------------------------------------------------------------
void TestSymmetricEqualsBuildWithSplit() {
    const std::vector<Triangle> tris = MakeScene(900, 11u);
    BuildArena arena;
    const ::BoundingBox box = RootBox(tris, arena);
    const SplitPlane roots[] = { SplitPlane::AxisAligned(1, box, 0.4f),
                                 SplitPlane::AxisAligned(0, box, 0.6f) };
    const BuildConfig cfgs[] = { BuildConfig{ 4, 16, 48, 1.0f, 1.2f }, BuildConfig{ 2, 8, 3, 1.0f, 1.2f } };
    for (const SplitPlane& root : roots) {
        for (const BuildConfig& cfg : cfgs) {
            const FlatBVH expected = SplitConstrainedBuilder::BuildWithSplit(tris, root, cfg, arena);
            SideInfo info{};
            const FlatBVH sided = SidedSplitBuilder::BuildWithSplitSided(
                tris, root, MakeCamera(0.0f, 0.0f, -6.0f), SideBuildConfig{ cfg, cfg }, {}, arena, &info);
            CHECK(SameTree(expected, sided));
            CHECK(info.nearChildSlot == 1u || info.nearChildSlot == 2u);
            CHECK(!info.degenerateRoot);
            CHECK(info.leftCount + info.rightCount == tris.size());
        }
    }
}

// G: with a labelled plane table, sided(equal cfgs) == BuildWithSplitTree with the
// root supplied as table[0]. Exercises the re-indexing of side subtables.
void TestSymmetricPlanesEqualBuildWithSplitTree() {
    const std::vector<Triangle> tris = MakeScene(900, 23u);
    BuildArena arena;
    const ::BoundingBox box = RootBox(tris, arena);
    const BuildConfig cfg{ 4, 16, 48, 1.0f, 1.2f };

    std::vector<PlaneNode> table(15);
    table[0] = PlaneNode{ 1, 0.4f, true, {}, 0.0f };
    table[1] = PlaneNode{ 0, 0.5f, true, {}, 0.0f };
    table[2] = PlaneNode{ 2, 0.5f, true, {}, 0.0f };
    table[3] = PlaneNode{ 1, 0.3f, true, {}, 0.0f };
    table[6] = PlaneNode{ 0, 0.7f, true, {}, 0.0f };

    const FlatBVH expected = SplitConstrainedBuilder::BuildWithSplitTree(tris, table, cfg, arena);

    std::vector<PlaneNode> sideTable = table;
    sideTable[0] = PlaneNode{};
    const SplitPlane root = SplitPlane::AxisAligned(1, box, 0.4f);
    const FlatBVH sided = SidedSplitBuilder::BuildWithSplitSided(
        tris, root, MakeCamera(0.0f, 0.0f, -6.0f), SideBuildConfig{ cfg, cfg }, sideTable, arena);
    CHECK(SameTree(expected, sided));
}

// ---------------------------------------------------------------------------
// U: per-side budgets.
// ---------------------------------------------------------------------------
// U: dNear = 0 (near child budget maxDepth 1) makes the near side a single leaf.
void TestNearBudgetOneMakesNearSideLeaf() {
    const std::vector<Triangle> tris = MakeScene(800, 31u);
    BuildArena arena;
    const ::BoundingBox box = RootBox(tris, arena);
    const SplitPlane root = SplitPlane::AxisAligned(2, box, 0.5f);
    const auto cam = MakeCamera(0.0f, 0.0f, -6.0f);

    BuildConfig nearCfg{ 4, 16, 1, 1.0f, 1.2f }; // maxDepth 1: the near child sits at depth 1 and cannot split
    BuildConfig farCfg{ 4, 16, 48, 1.0f, 1.2f };
    SideInfo info{};
    const FlatBVH bvh = SidedSplitBuilder::BuildWithSplitSided(
        tris, root, cam, SideBuildConfig{ nearCfg, farCfg }, {}, arena, &info);
    CHECK(!info.degenerateRoot);
    const std::uint32_t nearCount = info.nearIsLeft ? info.leftCount : info.rightCount;
    const std::uint32_t farCount = info.nearIsLeft ? info.rightCount : info.leftCount;
    const nosp::spatial::BvhNode& nearNode = bvh.nodes[info.nearChildSlot];
    CHECK(nearNode.count == nearCount); // one leaf holding the whole near side
    const std::uint32_t farSlot = info.nearChildSlot == 1u ? 2u : 1u;
    CHECK(bvh.nodes[farSlot].count == 0u); // far side is split further
    CHECK(CountNodesUnder(bvh, farSlot) > 1u);
    CHECK(farCount > 0u);
}

// U: each side's leaves are independent of the other side's budget. Changing the near
// leafSize leaves the far subtree structurally identical, and vice versa.
void TestSideBudgetsAreIndependent() {
    const std::vector<Triangle> tris = MakeScene(1000, 41u);
    BuildArena arena;
    const ::BoundingBox box = RootBox(tris, arena);
    const SplitPlane root = SplitPlane::AxisAligned(0, box, 0.5f);
    const auto cam = MakeCamera(-6.0f, 0.5f, 0.0f);

    const BuildConfig small{ 2, 16, 48, 1.0f, 1.2f };
    const BuildConfig large{ 16, 16, 48, 1.0f, 1.2f };
    SideInfo infoA{};
    const FlatBVH a = SidedSplitBuilder::BuildWithSplitSided(
        tris, root, cam, SideBuildConfig{ small, large }, {}, arena, &infoA);
    SideInfo infoB{};
    const FlatBVH b = SidedSplitBuilder::BuildWithSplitSided(
        tris, root, cam, SideBuildConfig{ large, large }, {}, arena, &infoB);
    CHECK(infoA.nearChildSlot == infoB.nearChildSlot);
    const std::uint32_t farSlot = infoA.nearChildSlot == 1u ? 2u : 1u;
    std::vector<float> fa;
    std::vector<float> fb;
    Serialize(a, farSlot, fa);
    Serialize(b, farSlot, fb);
    CHECK(fa == fb); // far side unchanged by the near budget

    std::vector<std::uint32_t> nearSmall;
    std::vector<std::uint32_t> nearLarge;
    CollectLeafCounts(a, infoA.nearChildSlot, nearSmall);
    CollectLeafCounts(b, infoB.nearChildSlot, nearLarge);
    CHECK(nearSmall.size() >= nearLarge.size()); // a finer budget never yields fewer leaves here
}

// U: labelled levels per side (labeller, plan 1.2 (A)): every labelled node on the near
// side sits at depth <= nearDepth, every labelled node on the far side at <= farDepth,
// for all sixteen (nearDepth, farDepth) pairs; the root is always labelled.
void TestLabelerPerSideBudgetRespected() {
    const std::vector<Triangle> tris = MakeScene(700, 53u);
    const auto cam = MakeCamera(0.0f, 0.0f, -6.0f);
    const auto rays = GridRays(cam, 16);
    const ::BoundingBox bounds = nosp::spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);

    for (std::uint32_t a = 0; a <= 3; ++a) {
        for (std::uint32_t b = 0; b <= 3; ++b) {
            HierarchicalLabelerConfig lcfg;
            lcfg.nearDepth = a;
            lcfg.farDepth = b;
            const HierarchicalLabel label =
                HierarchicalLabeler::LabelViewpointWithCachedRays(tris, cam, bounds, rays, lcfg);
            CHECK(label.valid);
            if (!label.valid) continue;
            CHECK(!label.nodes[0].isLeaf);
            const std::uint32_t c0 = label.nodes[0].child[0];
            const std::uint32_t c1 = label.nodes[0].child[1];
            const bool c0Near = nosp::spatial::NearIsFirst(label.nodes[c0].bounds, label.nodes[c1].bounds, cam);
            const std::uint32_t nearChild = c0Near ? c0 : c1;
            const std::uint32_t farChild = c0Near ? c1 : c0;
            CHECK(MaxLabelledDepth(label, nearChild) <= a || label.nodes[nearChild].isLeaf);
            CHECK(MaxLabelledDepth(label, farChild) <= b || label.nodes[farChild].isLeaf);
            if (a == 0) CHECK(label.nodes[nearChild].isLeaf);
            if (b == 0) CHECK(label.nodes[farChild].isLeaf);
        }
    }
}

// U: the plane table handed to the sided builder mirrors the label's lower / upper slots.
void TestPlaneTableMirrorsLabel() {
    const std::vector<Triangle> tris = MakeScene(700, 61u);
    const auto cam = MakeCamera(0.0f, 0.0f, -6.0f);
    const auto rays = GridRays(cam, 16);
    const ::BoundingBox bounds = nosp::spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);
    HierarchicalLabelerConfig lcfg;
    lcfg.nearDepth = 2;
    lcfg.farDepth = 2;
    const HierarchicalLabel label =
        HierarchicalLabeler::LabelViewpointWithCachedRays(tris, cam, bounds, rays, lcfg);
    CHECK(label.valid && !label.nodes.empty() && !label.nodes[0].isLeaf);
    if (!label.valid || label.nodes.empty()) return;

    const std::vector<PlaneNode> table = SidedSplitBuilder::PlaneTableFromLabel(label);
    CHECK(table.size() == SidedSplitBuilder::kPlaneTableSize);
    CHECK(!table[0].present);
    const auto& root = label.nodes[0];
    const auto& lower = label.nodes[root.child[1]]; // h < 0 side -> heap 1
    const auto& upper = label.nodes[root.child[0]]; // h >= 0 side -> heap 2
    CHECK(table[1].present == !lower.isLeaf);
    CHECK(table[2].present == !upper.isLeaf);
    if (!lower.isLeaf) {
        CHECK(table[1].axis == lower.axis);
        CHECK(table[1].t == lower.t);
    }
    if (!upper.isLeaf) {
        CHECK(table[2].axis == upper.axis);
        CHECK(table[2].t == upper.t);
    }
}

// ---------------------------------------------------------------------------
// N: validation and degenerate inputs.
// ---------------------------------------------------------------------------
void TestInvalidConfigsRejected() {
    std::string err;
    SideBuildConfig ok{ BuildConfig{ 4, 16, 48, 1.0f, 1.2f }, BuildConfig{ 4, 16, 48, 1.0f, 1.2f } };
    CHECK(SidedSplitBuilder::ValidateSideConfig(ok, err));

    SideBuildConfig bad = ok;
    bad.nearCfg.leafSize = 0;
    CHECK(!SidedSplitBuilder::ValidateSideConfig(bad, err));
    bad = ok;
    bad.farCfg.leafSize = 65;
    CHECK(!SidedSplitBuilder::ValidateSideConfig(bad, err));
    bad = ok;
    bad.nearCfg.maxDepth = 0;
    CHECK(!SidedSplitBuilder::ValidateSideConfig(bad, err));
    bad = ok;
    bad.farCfg.maxDepth = 64;
    CHECK(!SidedSplitBuilder::ValidateSideConfig(bad, err));
    bad = ok;
    bad.nearCfg.binCount = 1;
    CHECK(!SidedSplitBuilder::ValidateSideConfig(bad, err));
    CHECK(!err.empty());

    // Per-side labeller budgets: both or neither, each within [0, 3].
    HierarchicalLabelerConfig lcfg;
    CHECK(HierarchicalLabeler::ValidateSideBudgets(lcfg, err));
    lcfg.nearDepth = 2;
    CHECK(!HierarchicalLabeler::ValidateSideBudgets(lcfg, err));
    lcfg.farDepth = 4;
    CHECK(!HierarchicalLabeler::ValidateSideBudgets(lcfg, err));
    lcfg.farDepth = 3;
    CHECK(HierarchicalLabeler::ValidateSideBudgets(lcfg, err));

    const std::vector<Triangle> tris = MakeScene(200, 71u);
    const auto cam = MakeCamera(0.0f, 0.0f, -6.0f);
    const auto rays = GridRays(cam, 16);
    const ::BoundingBox bounds = nosp::spatial::OptimalSliceEvaluator::ComputeSceneBounds(tris);
    HierarchicalLabelerConfig invalid;
    invalid.nearDepth = 4; // above kHierMaxDepth
    invalid.farDepth = 1;
    CHECK(!HierarchicalLabeler::LabelViewpointWithCachedRays(tris, cam, bounds, rays, invalid).valid);
}

// N: a root plane leaving one side empty falls back to BuildWithSplit's single leaf and
// is flagged; never a usable candidate.
void TestDegenerateRootFallsBack() {
    const std::vector<Triangle> tris = MakeScene(300, 83u);
    BuildArena arena;
    const SplitPlane root = SplitPlane::Oriented(Vector3{ 0.0f, 1.0f, 0.0f }, 1.0e6f); // every centroid on one side
    SideInfo info{};
    const FlatBVH bvh = SidedSplitBuilder::BuildWithSplitSided(
        tris, root, MakeCamera(0.0f, 0.0f, -6.0f),
        SideBuildConfig{ BuildConfig{}, BuildConfig{} }, {}, arena, &info);
    CHECK(info.degenerateRoot);
    CHECK(!nosp::spatial::HasUsableRoot(bvh));
    CHECK(bvh.nodes.size() == 1u);
}

// ---------------------------------------------------------------------------
// I: traversal parity and far-share counters.
// ---------------------------------------------------------------------------
// I: closest hits of an asymmetric sided tree (planes on both sides, different leaf
// sizes and depth caps) equal brute force on every ray.
void TestTraversalParityAsymmetric() {
    const std::vector<Triangle> tris = MakeScene(600, 97u);
    BuildArena arena;
    const ::BoundingBox box = RootBox(tris, arena);

    std::vector<PlaneNode> table(15);
    table[1] = PlaneNode{ 0, 0.5f, true, {}, 0.0f };
    table[2] = PlaneNode{ 2, 0.4f, true, {}, 0.0f };
    table[3] = PlaneNode{ 1, 0.3f, true, {}, 0.0f };
    table[4] = PlaneNode{ 2, 0.6f, true, {}, 0.0f };
    const SplitPlane root = SplitPlane::AxisAligned(1, box, 0.45f);
    SideBuildConfig cfg{ BuildConfig{ 2, 16, 3, 1.0f, 1.2f }, BuildConfig{ 8, 16, 6, 1.0f, 1.2f } };
    SideInfo info{};
    const FlatBVH bvh = SidedSplitBuilder::BuildWithSplitSided(
        tris, root, MakeCamera(3.0f, 1.0f, -5.0f), cfg, table, arena, &info);
    CHECK(nosp::spatial::HasUsableRoot(bvh));

    std::vector<Ray> rays = GridRays(MakeCamera(0.0f, 0.0f, -6.0f), 16);
    const std::vector<Ray> rays2 = GridRays(MakeCamera(-4.0f, 2.0f, 4.0f), 16);
    rays.insert(rays.end(), rays2.begin(), rays2.end());

    std::size_t mismatches = 0;
    for (const Ray& ray : rays) {
        const nosp::spatial::RayHit hit = nosp::spatial::TraverseRay<false>(bvh, tris, ray, nullptr);
        float brute = -1.0f;
        for (const Triangle& t : tris) {
            const float h = nosp::spatial::detail::TriIntersect(t, ray);
            if (h >= 0.0f && (brute < 0.0f || h < brute)) brute = h;
        }
        const bool bothMiss = hit.t < 0.0f && brute < 0.0f;
        const bool sameT = hit.t >= 0.0f && brute >= 0.0f &&
                           std::fabs(hit.t - brute) <= 1e-5f * std::fmax(1.0f, brute);
        if (!bothMiss && !sameT) ++mismatches;
    }
    CHECK(mismatches == 0u);
}

// I: the far-share counters are a faithful split of TraceRaySet's counters.
void TestFarShareSumsMatchTraceRaySet() {
    const std::vector<Triangle> tris = MakeScene(500, 101u);
    BuildArena arena;
    const SplitPlane root = SplitPlane::AxisAligned(0, RootBox(tris, arena), 0.5f);
    const auto cam = MakeCamera(0.0f, 0.0f, -6.0f);
    const FlatBVH bvh = SidedSplitBuilder::BuildWithSplitSided(
        tris, root, cam, SideBuildConfig{ BuildConfig{}, BuildConfig{ 4, 16, 8, 1.0f, 1.2f } }, {}, arena);
    const auto rays = GridRays(cam, 32);
    const nosp::spatial::TraversalStats total = nosp::spatial::TraceRaySet(bvh, tris, rays);
    const nosp::spatial::FarShareStats fs = SidedSplitBuilder::MeasureFarShare(bvh, tris, rays, cam);
    CHECK(fs.boxRoot + fs.boxNear + fs.boxFar == total.boxTests);
    CHECK(fs.triNear + fs.triFar == total.triTests);
    CHECK(fs.boxRoot == rays.size()); // one root box test per ray
    CHECK(fs.farShare >= 0.0 && fs.farShare <= 1.0);
}

// I: constructed scene. A full-frustum quad at z = 0 hides the far group at z in [4, 5]
// behind it. Every ray hits the quad, so the far root child is tested once per ray and
// pruned: zero far triangle tests, far share well below the near side's.
void TestFarShareConstructedOccludedScene() {
    std::vector<Triangle> tris;
    Triangle q0{};
    q0.v0 = { -10.0f, -10.0f, 0.0f };
    q0.v1 = { 10.0f, -10.0f, 0.0f };
    q0.v2 = { 10.0f, 10.0f, 0.0f };
    Triangle q1{};
    q1.v0 = { -10.0f, -10.0f, 0.0f };
    q1.v1 = { 10.0f, 10.0f, 0.0f };
    q1.v2 = { -10.0f, 10.0f, 0.0f };
    tris.push_back(q0);
    tris.push_back(q1);
    Lcg rng{ 7u };
    for (int i = 0; i < 50; ++i) {
        Triangle t{};
        const float cx = rng.range(-3.0f, 3.0f);
        const float cy = rng.range(-3.0f, 3.0f);
        t.v0 = { cx, cy, 5.0f }; // touches z = 5 so the scene's z-extent is [0, 5]
        t.v1 = { cx + 0.3f, cy, rng.range(4.0f, 5.0f) };
        t.v2 = { cx, cy + 0.3f, rng.range(4.0f, 5.0f) };
        tris.push_back(t);
    }

    BuildArena arena;
    const SplitPlane root = SplitPlane::AxisAligned(2, RootBox(tris, arena), 0.5f); // z = 2.5
    const Camera3D frontal = MakeCamera(0.0f, 0.0f, -5.0f);
    SideInfo info{};
    const FlatBVH bvh = SidedSplitBuilder::BuildWithSplitSided(
        tris, root, frontal, SideBuildConfig{ BuildConfig{}, BuildConfig{} }, {}, arena, &info);
    CHECK(info.nearIsLeft); // quad (z = 0) is the lower and nearer side
    const auto rays = GridRays(frontal, 16);
    const nosp::spatial::FarShareStats fs = SidedSplitBuilder::MeasureFarShare(bvh, tris, rays, frontal);
    CHECK(fs.nearIsLeft);
    CHECK(fs.boxFar == rays.size()); // far root child tested once per ray, then pruned
    CHECK(fs.triFar == 0u);
    CHECK(fs.farShare < 0.25);
    CHECK(fs.nearCost > fs.farCost);
}

// ---------------------------------------------------------------------------
} // namespace

int main() {
    std::printf("[sided_split_builder] G: symmetric parity\n");
    TestSymmetricEqualsBuildWithSplit();
    TestSymmetricPlanesEqualBuildWithSplitTree();

    std::printf("[sided_split_builder] U: per-side budgets\n");
    TestNearBudgetOneMakesNearSideLeaf();
    TestSideBudgetsAreIndependent();
    TestLabelerPerSideBudgetRespected();
    TestPlaneTableMirrorsLabel();

    std::printf("[sided_split_builder] N: validation and degenerate roots\n");
    TestInvalidConfigsRejected();
    TestDegenerateRootFallsBack();

    std::printf("[sided_split_builder] I: parity and far share\n");
    TestTraversalParityAsymmetric();
    TestFarShareSumsMatchTraceRaySet();
    TestFarShareConstructedOccludedScene();

    if (g_failures == 0) {
        std::printf("PASS: %d checks\n", g_checks);
        return 0;
    }
    std::printf("FAIL: %d of %d checks\n", g_failures, g_checks);
    return 1;
}

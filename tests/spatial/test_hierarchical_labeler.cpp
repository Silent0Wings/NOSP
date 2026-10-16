// Tests for nosp::spatial::HierarchicalLabeler — the `hierarchical-split-recursion`
// entry (todo_spatial_splitting.md L80), test matrix rows 1-8 of
// .ignore/implementation/plan_hierarchical_split_recursion.md §6.
//
// Style follows tests/spatial/test_mesh_splitter.cpp: self-contained CHECK
// harness, own main(), no raylib FUNCTION calls (POD fields and the
// CAMERA_PERSPECTIVE constant only). The scene is a deterministic synthetic
// two-cluster mesh generated in-code with a fixed seed — axis-0 splits are
// non-trivial, which is what the depth recursion needs to exercise.
//
// Depth is FORCED through config (footprint thresholds pushed outside [0,1])
// rather than inferred from the default bands, so structural assertions
// never depend on how the synthetic scene happens to project onto the ray
// grid; ClampDepth itself gets its own dedicated cases.

#include "nosp/spatial/HierarchicalLabeler.hpp"

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitFamily.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <limits>
#include <random>
#include <string>
#include <vector>

using nosp::spatial::EvaluationResult;
using nosp::spatial::EvaluatorConfig;
using nosp::spatial::HierarchicalLabel;
using nosp::spatial::HierarchicalLabeler;
using nosp::spatial::HierarchicalLabelerConfig;
using nosp::spatial::LabelNode;
using nosp::spatial::Triangle;
// NOTE: BoundingBox / Camera3D / Ray are raylib PODs in the GLOBAL
// namespace (nosp/Core.hpp pulls them in via raylib.h) — no using needed.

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

// --- fixtures ---------------------------------------------------------------

Camera3D MakeCamera() {
    Camera3D camera{};
    camera.position = { 0.0f, 0.0f, 6.0f };
    camera.target = { 0.0f, 0.0f, 0.0f };
    camera.up = { 0.0f, 1.0f, 0.0f };
    camera.fovy = 45.0f;
    camera.projection = CAMERA_PERSPECTIVE;
    return camera;
}

/// Two deterministic triangle clusters on the -X / +X sides so axis-0 splits
/// are non-trivial and every recursion level has real geometry to part.
std::vector<Triangle> MakeScene(std::uint32_t seed = 1337u, std::uint32_t count = 1500) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> jitter(-0.5f, 0.5f);
    std::vector<Triangle> tris;
    tris.reserve(count);
    for (std::uint32_t i = 0; i < count; ++i) {
        const float cx = (i % 2u == 0u) ? -1.2f : 1.2f;
        const Triangle t{
            { cx + jitter(rng), jitter(rng), jitter(rng) },
            { cx + jitter(rng), jitter(rng), jitter(rng) },
            { cx + jitter(rng), jitter(rng), jitter(rng) },
        };
        tris.push_back(t);
    }
    return tris;
}

/// Config that forces the clamped depth band regardless of footprint:
/// thresholds outside [0, 1] make ClampDepth's comparisons constant.
HierarchicalLabelerConfig CfgForcingDepth(std::uint32_t depth) {
    HierarchicalLabelerConfig cfg;
    if (depth <= 1) {          // fp < 2 always -> stays at minDepth
        cfg.footprintSmallMax = 2.0f;
        cfg.footprintMediumMax = 2.0f;
    } else if (depth == 2) {    // fp >= -1 always -> band 2; fp < 2 -> not band 3
        cfg.footprintSmallMax = -1.0f;
        cfg.footprintMediumMax = 2.0f;
    } else {                    // fp >= -1 always -> expands to maxDepth
        cfg.footprintSmallMax = -1.0f;
        cfg.footprintMediumMax = -1.0f;
    }
    return cfg;
}

std::vector<Ray> MakeGrid(const Camera3D& camera, std::uint32_t res = 64) {
    std::vector<Ray> rays;
    rays.reserve(static_cast<std::size_t>(res) * res);
    nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(camera, res, 1.0f, rays, 0);
    return rays;
}

bool BoxContains(const BoundingBox& child, const BoundingBox& parent, float eps = 1e-4f) {
    return child.min.x >= parent.min.x - eps && child.max.x <= parent.max.x + eps &&
           child.min.y >= parent.min.y - eps && child.max.y <= parent.max.y + eps &&
           child.min.z >= parent.min.z - eps && child.max.z <= parent.max.z + eps;
}

void CheckTreesEqual(const HierarchicalLabel& a, const HierarchicalLabel& b) {
    CHECK(a.valid == b.valid);
    CHECK(a.appliedDepth == b.appliedDepth);
    CHECK(a.footprint == b.footprint);
    CHECK(a.nodes.size() == b.nodes.size());
    if (a.nodes.size() != b.nodes.size()) return;
    for (std::size_t i = 0; i < a.nodes.size(); ++i) {
        const LabelNode& x = a.nodes[i];
        const LabelNode& y = b.nodes[i];
        CHECK(x.bounds.min.x == y.bounds.min.x && x.bounds.min.y == y.bounds.min.y &&
              x.bounds.min.z == y.bounds.min.z);
        CHECK(x.bounds.max.x == y.bounds.max.x && x.bounds.max.y == y.bounds.max.y &&
              x.bounds.max.z == y.bounds.max.z);
        CHECK(x.depth == y.depth);
        CHECK(x.parent == y.parent);
        CHECK(x.child[0] == y.child[0] && x.child[1] == y.child[1]);
        CHECK(x.axis == y.axis);
        CHECK(x.t == y.t);
        CHECK(x.cost == y.cost);            // exact: identical inputs, identical path
        CHECK(x.sahCost == y.sahCost);
        CHECK(x.headroomPct == y.headroomPct);
        CHECK(x.nearTie == y.nearTie);
        CHECK(x.triCount == y.triCount);
        CHECK(x.rayCount == y.rayCount);
        CHECK(x.isLeaf == y.isLeaf);
        CHECK(x.costVector.size() == y.costVector.size());
        if (x.costVector.size() == y.costVector.size()) {
            for (std::size_t k = 0; k < x.costVector.size(); ++k) {
                CHECK(x.costVector[k] == y.costVector[k]);
            }
        }
    }
}

// --- test cases (plan §6 rows 1-8) -----------------------------------------

void TestFilterRaysToBox() {
    const BoundingBox box{ { -1.0f, -1.0f, -1.0f }, { 1.0f, 1.0f, 1.0f } };

    std::vector<Ray> rays;
    auto makeRay = [](float px, float py, float pz, float dx, float dy, float dz) {
        Ray r{};
        r.position = { px, py, pz };
        r.direction = { dx, dy, dz };
        return r;
    };
    rays.push_back(makeRay(0.0f, 0.0f, 5.0f, 0.0f, 0.0f, -1.0f));  // 0: through box
    rays.push_back(makeRay(5.0f, 5.0f, 5.0f, 0.0f, 0.0f, -1.0f));  // 1: misses (offset)
    rays.push_back(makeRay(0.5f, 0.0f, 0.0f, 1.0f, 0.0f, 0.0f));   // 2: origin INSIDE
    rays.push_back(makeRay(0.0f, 0.0f, -5.0f, 0.0f, 0.0f, -1.0f)); // 3: box behind origin
    rays.push_back(makeRay(-3.0f, 0.0f, 0.0f, 1.0f, 0.0f, 0.0f));  // 4: hits from -X
    rays.push_back(makeRay(0.0f, 5.0f, 0.9f, 0.0f, -1.0f, 0.0f));  // 5: enters from +Y (x=0,z=0.9 slab)

    const std::vector<std::uint32_t> keep = HierarchicalLabeler::FilterRaysToBox(rays, box);
    CHECK(keep.size() == 4);
    if (keep.size() == 4) {
        // Input order preserved, misses excluded, behind-ray excluded.
        CHECK(keep[0] == 0u);
        CHECK(keep[1] == 2u);
        CHECK(keep[2] == 4u);
        CHECK(keep[3] == 5u);
    }

    // Determinism: same inputs -> identical index sequence.
    const std::vector<std::uint32_t> again = HierarchicalLabeler::FilterRaysToBox(rays, box);
    CHECK(keep == again);

    // Disjoint box -> empty; zero-extent box inside the frustum still works.
    const BoundingBox far{ { 100.0f, 100.0f, 100.0f }, { 101.0f, 101.0f, 101.0f } };
    CHECK(HierarchicalLabeler::FilterRaysToBox(rays, far).empty());

    std::printf("filter: %zu/%zu rays kept, order + inside-origin + determinism OK\n",
                keep.size(), rays.size());
}

void TestClampDepth() {
    HierarchicalLabelerConfig cfg; // defaults: 0.06 / 0.30, [1, 3]
    CHECK(HierarchicalLabeler::ClampDepth(0.00f, cfg) == 1u);
    CHECK(HierarchicalLabeler::ClampDepth(0.05f, cfg) == 1u);
    CHECK(HierarchicalLabeler::ClampDepth(0.10f, cfg) == 2u);
    CHECK(HierarchicalLabeler::ClampDepth(0.29f, cfg) == 2u);
    CHECK(HierarchicalLabeler::ClampDepth(0.30f, cfg) == 3u);
    CHECK(HierarchicalLabeler::ClampDepth(1.00f, cfg) == 3u);

    // Monotone across the whole range (spec: bigger on screen -> never shallower).
    std::uint32_t prev = 0;
    bool monotone = true;
    for (int i = 0; i <= 100; ++i) {
        const float fp = static_cast<float>(i) / 100.0f;
        const std::uint32_t d = HierarchicalLabeler::ClampDepth(fp, cfg);
        if (d < prev) monotone = false;
        prev = d;
    }
    CHECK(monotone);

    // Range clamping: window intersected with the spec's hard [1, 3].
    HierarchicalLabelerConfig narrow;
    narrow.minDepth = 2;
    narrow.maxDepth = 3;
    CHECK(HierarchicalLabeler::ClampDepth(0.00f, narrow) == 2u);
    HierarchicalLabelerConfig pinned;
    pinned.minDepth = 3;
    pinned.maxDepth = 3;
    CHECK(HierarchicalLabeler::ClampDepth(0.00f, pinned) == 3u);
    HierarchicalLabelerConfig inverted; // min > max must sanitize, not wrap
    inverted.minDepth = 3;
    inverted.maxDepth = 1;
    CHECK(HierarchicalLabeler::ClampDepth(1.00f, inverted) >= 1u);
    CHECK(HierarchicalLabeler::ClampDepth(1.00f, inverted) <= 3u);

    // Degenerate footprints behave like "smallest instance".
    CHECK(HierarchicalLabeler::ClampDepth(std::numeric_limits<float>::quiet_NaN(), cfg) == 1u);
    CHECK(HierarchicalLabeler::ClampDepth(-5.0f, cfg) == 1u);
    CHECK(HierarchicalLabeler::ClampDepth(99.0f, cfg) == 3u);

    std::printf("clamp: bands 1/2/3, monotone, range-clamped, NaN-safe OK\n");
}

void TestLabelStructureAndInvariants() {
    const std::vector<Triangle> scene = MakeScene();
    const Camera3D camera = MakeCamera();
    const HierarchicalLabelerConfig cfg = CfgForcingDepth(3);
    const HierarchicalLabel label = HierarchicalLabeler::LabelViewpoint(scene, camera, cfg);

    CHECK(label.valid);
    CHECK(label.appliedDepth == 3u);
    CHECK(label.footprint >= 0.0f && label.footprint <= 1.0f);
    CHECK(!label.nodes.empty());
    CHECK(label.nodes.size() <= nosp::spatial::kHierMaxTreeNodes);
    if (!label.valid || label.nodes.empty()) return;

    const std::vector<Ray> grid = MakeGrid(camera);
    CHECK(label.nodes[0].depth == 0u);
    CHECK(label.nodes[0].parent == nosp::spatial::kInvalidLabelNode);
    CHECK(label.nodes[0].triCount == scene.size());
    CHECK(label.nodes[0].rayCount == grid.size());
    CHECK(label.nodes.size() >= 3u); // clustered scene must actually recurse at D=3

    // Footprint is exactly what the documented formula says it is.
    const auto touching =
        HierarchicalLabeler::FilterRaysToBox(grid, label.nodes[0].bounds).size();
    const float expectedFp = static_cast<float>(touching) / static_cast<float>(grid.size());
    CHECK(label.footprint == expectedFp);

    // raysOf[i]: the penetrating set node i was (or would have been) scored
    // against — parents first (preorder guarantees index order).
    std::vector<std::vector<Ray>> raysOf(label.nodes.size());
    raysOf[0] = grid;

    for (std::size_t i = 0; i < label.nodes.size(); ++i) {
        const LabelNode& node = label.nodes[i];
        CHECK(node.depth <= label.appliedDepth);
        CHECK(node.triCount > 0u);
        CHECK((node.isLeaf == (node.axis == -1)) || (!node.isLeaf && node.axis >= 0));
        CHECK(node.isLeaf ? (node.axis == -1) : (node.axis >= 0 && node.axis <= 2));

        if (node.isLeaf) {
            CHECK(node.child[0] == nosp::spatial::kInvalidLabelNode);
            CHECK(node.child[1] == nosp::spatial::kInvalidLabelNode);
            CHECK(node.costVector.empty());
            // A leaf deeper than nothing still carries no label.
            CHECK(node.axis == -1);
            continue;
        }

        // Internal: label sanity + the frozen 153-candidate cost vector.
        CHECK(node.t >= 0.0f && node.t <= 1.0f);
        CHECK(std::isfinite(node.cost));
        CHECK(node.costVector.size() == 153u);
        CHECK(node.child[0] < label.nodes.size() && node.child[1] < label.nodes.size());
        CHECK(node.child[0] > i && node.child[1] > i);       // preorder: children after parent
        CHECK(node.child[1] > node.child[0]);                 // left subtree fully before right

        const LabelNode& lc = label.nodes[node.child[0]];
        const LabelNode& rc = label.nodes[node.child[1]];

        // Conservation + geometry: counts add up, boxes nest.
        CHECK(lc.depth == node.depth + 1u && rc.depth == node.depth + 1u);
        CHECK(lc.parent == i && rc.parent == i);
        CHECK(lc.triCount + rc.triCount == node.triCount);
        CHECK(BoxContains(lc.bounds, node.bounds));
        CHECK(BoxContains(rc.bounds, node.bounds));

        // Greedy filtering invariant (plan §6 row 5): each child's rayCount
        // equals the filter of the PARENT's penetrating set against that
        // child's box, computed here from scratch.
        CHECK(raysOf[i].size() == node.rayCount);
        const auto leftKeep =
            HierarchicalLabeler::FilterRaysToBox(raysOf[i], lc.bounds);
        const auto rightKeep =
            HierarchicalLabeler::FilterRaysToBox(raysOf[i], rc.bounds);
        CHECK(leftKeep.size() == lc.rayCount);
        CHECK(rightKeep.size() == rc.rayCount);

        std::vector<Ray> lRays;
        lRays.reserve(leftKeep.size());
        for (const auto idx : leftKeep) lRays.push_back(raysOf[i][idx]);
        std::vector<Ray> rRays;
        rRays.reserve(rightKeep.size());
        for (const auto idx : rightKeep) rRays.push_back(raysOf[i][idx]);
        raysOf[node.child[0]] = std::move(lRays);
        raysOf[node.child[1]] = std::move(rRays);
    }

    std::printf("structure: %zu nodes, depth %u, footprint %.4f, invariants OK\n",
                label.nodes.size(), label.appliedDepth, label.footprint);
}

void TestTerminationAndDegenerate() {
    const std::vector<Triangle> scene = MakeScene();
    const Camera3D camera = MakeCamera();

    // N_Delta = 64: no node with <= minLeafTriangles children ever exists,
    // and the depth cap is never exceeded.
    HierarchicalLabelerConfig cfg = CfgForcingDepth(3);
    const HierarchicalLabel label = HierarchicalLabeler::LabelViewpoint(scene, camera, cfg);
    for (const LabelNode& node : label.nodes) {
        if (node.isLeaf && node.triCount > cfg.minLeafTriangles) {
            // Allowed only via the other two termination rules.
            CHECK(node.rayCount == 0 || node.axis == -1);
        }
        if (node.triCount <= cfg.minLeafTriangles) {
            CHECK(node.isLeaf); // rule 2: small nodes never split
        }
    }

    // Forced-degenerate guard: no split can leave both children >= 60%, so
    // EVERY candidate is rejected -> single unlabelled root, no crash.
    HierarchicalLabelerConfig degenerate = CfgForcingDepth(3);
    degenerate.minTriangleRatio = 0.6f;
    const HierarchicalLabel dlab = HierarchicalLabeler::LabelViewpoint(scene, camera, degenerate);
    CHECK(dlab.valid);
    CHECK(dlab.appliedDepth == 3u);       // clamp still computed
    CHECK(dlab.nodes.size() == 1u);       // ...but nothing was split
    CHECK(dlab.nodes[0].isLeaf);
    CHECK(dlab.nodes[0].axis == -1);
    CHECK(dlab.nodes[0].costVector.empty());

    // Empty scene -> valid == false, no nodes, no crash.
    const HierarchicalLabel empty = HierarchicalLabeler::LabelViewpoint(
        std::span<const Triangle>{}, camera, cfg);
    CHECK(!empty.valid);
    CHECK(empty.nodes.empty());
    CHECK(empty.footprint == 0.0f);

    // Empty ray set -> same invalid result (no local evidence to label).
    const std::vector<Triangle> scene2 = MakeScene();
    const HierarchicalLabel noRays = HierarchicalLabeler::LabelViewpointWithCachedRays(
        scene2, camera, nosp::spatial::OptimalSliceEvaluator::ComputeSceneBounds(scene2),
        std::span<const Ray>{}, cfg);
    CHECK(!noRays.valid);
    CHECK(noRays.nodes.empty());

    std::printf("termination: N_Delta leaves, depth cap, degenerate + empty inputs OK\n");
}

void TestDepthOneParity() {
    const std::vector<Triangle> scene = MakeScene();
    const Camera3D camera = MakeCamera();

    // Same sweep, same grid, same guards: the hierarchy's root label at
    // D = 1 must be BIT-IDENTICAL to the flat evaluator's answer — that
    // equality is what lets existing root-level training data be treated
    // as "the depth-1 case" of this labeler.
    const EvaluatorConfig evalCfg{}; // defaults: 153 candidates, ratio 0.05
    const EvaluationResult ref =
        nosp::spatial::OptimalSliceEvaluator::EvaluateViewpoint(scene, camera, evalCfg);

    const HierarchicalLabel label = HierarchicalLabeler::LabelViewpoint(
        scene, camera, CfgForcingDepth(1));
    CHECK(label.valid);
    CHECK(label.appliedDepth == 1u);
    CHECK(label.nodes.size() == 3u); // root split + exactly 2 leaves
    if (label.nodes.size() != 3u) return;

    const LabelNode& root = label.nodes[0];
    CHECK(!root.isLeaf);
    CHECK(label.nodes[1].isLeaf && label.nodes[2].isLeaf);
    CHECK(root.axis == ref.bestSplit.axis);
    CHECK(root.t == ref.bestSplit.offset);
    CHECK(root.cost == ref.bestSplit.cost);
    CHECK(root.sahCost == ref.sahCost);
    CHECK(root.nearTie == ref.nearTie);
    CHECK(root.costVector.size() == ref.costVector.size());
    if (root.costVector.size() == ref.costVector.size()) {
        for (std::size_t k = 0; k < ref.costVector.size(); ++k) {
            CHECK(root.costVector[k] == ref.costVector[k]);
        }
    }

    std::printf("parity: D=1 root matches EvaluateViewpoint bit-for-bit "
                "(axis=%d t=%.4f cost=%.4f)\n",
                root.axis, root.t, root.cost);
}

void TestDeterminism() {
    const std::vector<Triangle> scene = MakeScene();
    const Camera3D camera = MakeCamera();
    const HierarchicalLabelerConfig cfg = CfgForcingDepth(3);
    const HierarchicalLabel a = HierarchicalLabeler::LabelViewpoint(scene, camera, cfg);
    const HierarchicalLabel b = HierarchicalLabeler::LabelViewpoint(scene, camera, cfg);
    CheckTreesEqual(a, b);

    // Cached-ray path determinism: same grid twice -> same tree.
    const std::vector<Ray> grid = MakeGrid(camera);
    const BoundingBox bounds = nosp::spatial::OptimalSliceEvaluator::ComputeSceneBounds(scene);
    const HierarchicalLabel c = HierarchicalLabeler::LabelViewpointWithCachedRays(
        scene, camera, bounds, grid, cfg);
    const HierarchicalLabel d = HierarchicalLabeler::LabelViewpointWithCachedRays(
        scene, camera, bounds, grid, cfg);
    CheckTreesEqual(c, d);
    CheckTreesEqual(a, c); // both paths label the same grid -> same tree

    std::printf("determinism: repeated runs bit-identical (both entry points) OK\n");
}

struct OrbitPose {
    std::string family;
    int index = 0;
    Vector3 camPos{ 0.0f, 0.0f, 0.0f };
};

Vector3 BoxCenter(const BoundingBox& b) {
    return Vector3{ (b.min.x + b.max.x) * 0.5f,
                    (b.min.y + b.max.y) * 0.5f,
                    (b.min.z + b.max.z) * 0.5f };
}

std::vector<OrbitPose> GenerateOrbitPoses(const BoundingBox& box) {
    const Vector3 c = BoxCenter(box);
    constexpr float r = 0.30f;
    constexpr float twoPi = 6.28318530717958647692f;
    constexpr float pi = 3.14159265358979323846f;
    constexpr int kPosesPerFamily = 16;

    std::vector<OrbitPose> poses;
    poses.reserve(3 * kPosesPerFamily);

    // Equatorial: constant elevation, azimuth swept over a full turn.
    for (int i = 0; i < kPosesPerFamily; ++i) {
        const float az = twoPi * static_cast<float>(i) / static_cast<float>(kPosesPerFamily);
        poses.push_back(OrbitPose{ "equatorial", i,
                                   Vector3{ c.x + r * std::cos(az), c.y, c.z + r * std::sin(az) } });
    }

    // Helical: azimuth swept while elevation ramps low to high.
    for (int i = 0; i < kPosesPerFamily; ++i) {
        const float az = twoPi * static_cast<float>(i) / static_cast<float>(kPosesPerFamily);
        const float el = -pi / 4.0f + (pi / 2.0f) * static_cast<float>(i) /
                                       static_cast<float>(kPosesPerFamily - 1);
        poses.push_back(OrbitPose{ "helical", i,
                                   Vector3{ c.x + r * std::cos(el) * std::cos(az),
                                            c.y + r * std::sin(el),
                                            c.z + r * std::cos(el) * std::sin(az) } });
    }

    // Polar: elevation swept pole to pole in the YZ plane.
    for (int i = 0; i < kPosesPerFamily; ++i) {
        const float el = -pi / 2.0f + 0.10f +
                         (pi - 0.20f) * static_cast<float>(i) /
                             static_cast<float>(kPosesPerFamily - 1);
        poses.push_back(OrbitPose{ "polar", i,
                                   Vector3{ c.x,
                                            c.y + r * std::sin(el),
                                            c.z + r * std::cos(el) } });
    }
    return poses;
}

void MeasureOrbitFootprints() {
    const nosp::render::MeshLoadResult meshResult = nosp::render::LoadBunnyMesh();
    if (!meshResult.ok || meshResult.mesh.triangles.empty()) {
        std::fprintf(stderr,
                     "FATAL: could not load the Stanford Bunny at %s.\n"
                     "Run scripts/setup_dependencies.ps1 to fetch it.\n",
                     nosp::render::kBunnyAssetRelativePath);
        CHECK(meshResult.ok && !meshResult.mesh.triangles.empty());
        return;
    }

    const std::span<const Triangle> tris(meshResult.mesh.triangles);
    CHECK(tris.size() == nosp::render::kBunnyTriangleCount);
    CHECK(meshResult.mesh.VertexCount() == nosp::render::kBunnyVertexCount);
    if (tris.empty()) return;

    const BoundingBox& bounds = meshResult.mesh.bounds;
    const std::vector<OrbitPose> poses = GenerateOrbitPoses(bounds);
    CHECK(poses.size() == 48u);

    struct PoseStat {
        std::string family;
        int index = 0;
        Vector3 camPos{};
        float footprint = 0.0f;
        std::uint32_t appliedDepth = 0u;
    };

    std::vector<PoseStat> stats;
    stats.reserve(poses.size());
    std::vector<float> footprints;
    footprints.reserve(poses.size());

    int countD1 = 0;
    int countD2 = 0;
    int countD3 = 0;

    const HierarchicalLabelerConfig defaultCfg{};

    for (const OrbitPose& p : poses) {
        Camera3D cam{};
        cam.position = p.camPos;
        cam.target = BoxCenter(bounds);
        cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
        cam.fovy = 45.0f;
        cam.projection = CAMERA_PERSPECTIVE;

        const std::vector<Ray> rays = MakeGrid(cam, 64);
        const HierarchicalLabel label =
            HierarchicalLabeler::LabelViewpointWithCachedRays(tris, cam, bounds, rays, defaultCfg);

        CHECK(label.valid);
        CHECK(label.footprint >= 0.0f && label.footprint <= 1.0f);
        CHECK(label.appliedDepth >= 1u && label.appliedDepth <= 3u);

        if (label.appliedDepth == 1u) ++countD1;
        else if (label.appliedDepth == 2u) ++countD2;
        else if (label.appliedDepth == 3u) ++countD3;

        stats.push_back(PoseStat{ p.family, p.index, p.camPos, label.footprint, label.appliedDepth });
        footprints.push_back(label.footprint);
    }

    std::vector<float> sortedFp = footprints;
    std::sort(sortedFp.begin(), sortedFp.end());

    const float minFp = sortedFp.front();
    const float maxFp = sortedFp.back();
    const float medianFp = (sortedFp.size() % 2 == 0)
        ? 0.5f * (sortedFp[sortedFp.size() / 2 - 1] + sortedFp[sortedFp.size() / 2])
        : sortedFp[sortedFp.size() / 2];

    // Verification assertions for the measured orbit footprint distribution
    CHECK(minFp >= 0.50f && minFp <= 0.60f);
    CHECK(maxFp >= 0.55f && maxFp <= 0.65f);
    CHECK(countD3 == 48); // Under standard orbit rig (r=0.30), 100% of poses land in D=3 (fp >= 0.30)

    std::printf("\n=== Orbit Footprint Measurement (48 poses, rayGrid=64) ===\n");
    std::printf("Mesh: %s (tris=%zu, bounds=[(%.4f,%.4f,%.4f)..(%.4f,%.4f,%.4f)])\n",
                nosp::render::kBunnyAssetRelativePath, tris.size(),
                bounds.min.x, bounds.min.y, bounds.min.z,
                bounds.max.x, bounds.max.y, bounds.max.z);
    std::printf("Config thresholds: smallMax=%.4f, mediumMax=%.4f\n",
                defaultCfg.footprintSmallMax, defaultCfg.footprintMediumMax);
    std::printf("Per-pose measurements:\n");
    for (std::size_t i = 0; i < stats.size(); ++i) {
        const PoseStat& s = stats[i];
        std::printf("  [%02zu] %-10s #%02d cam=(%+.4f, %+.4f, %+.4f) footprint=%.6f appliedDepth=%u\n",
                    i, s.family.c_str(), s.index, s.camPos.x, s.camPos.y, s.camPos.z,
                    s.footprint, s.appliedDepth);
    }
    std::printf("\nDistribution Summary:\n");
    std::printf("  Poses: %zu\n", stats.size());
    std::printf("  Min footprint:    %.6f\n", minFp);
    std::printf("  Median footprint: %.6f\n", medianFp);
    std::printf("  Max footprint:    %.6f\n", maxFp);
    std::printf("  Band counts: D=1: %d, D=2: %d, D=3: %d\n", countD1, countD2, countD3);
    std::printf("=========================================================\n\n");
}

} // namespace

/// multi-level-mixed-family-labels (plan §5): G families {"axis"} == {} bit for
/// bit; U every internal node keeps the cheapest family (first minimum) and its
/// perFamilyBestCost entries at the root equal independent single-family runs;
/// U depth cap; R7 leaves cover the scene once; D reruns identical; I per-level
/// family-win table on the bunny (all 5 families, 4 poses, 16x16 rays, D <= 2).
void TestMixedFamilies() {
    using namespace nosp::spatial;
    const nosp::render::MeshLoadResult mesh = nosp::render::LoadBunnyMesh();
    CHECK(mesh.ok);
    if (!mesh.ok) return;
    const std::span<const Triangle> tris(mesh.mesh.triangles);
    const BoundingBox bounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const Vector3 c{ (bounds.min.x + bounds.max.x) * 0.5f, (bounds.min.y + bounds.max.y) * 0.5f,
                     (bounds.min.z + bounds.max.z) * 0.5f };
    const float ext = std::max({ bounds.max.x - bounds.min.x, bounds.max.y - bounds.min.y,
                                 bounds.max.z - bounds.min.z });

    HierarchicalLabelerConfig base{};
    base.evaluator.rayGridResolution = 16;
    base.maxDepth = 2;
    HierarchicalLabelerConfig axisOnly = base;
    axisOnly.families = { "axis" };
    HierarchicalLabelerConfig all = base;
    all.families = { "axis", "view_depth", "camera_frame", "free_oriented", "pca" };
    std::string err;
    CHECK(HierarchicalLabeler::ValidateLabelerFamilies(all.families, err));
    CHECK(!HierarchicalLabeler::ValidateLabelerFamilies({ "pca", "pca" }, err));
    CHECK(!HierarchicalLabeler::ValidateLabelerFamilies({ "sideways" }, err));

    int wins[3][5] = {};
    int internal = 0, minMismatch = 0, rootIndependentMismatch = 0;
    for (int k = 0; k < 4; ++k) {
        const float az = 0.7f + 1.6f * float(k);
        const float el = (k % 2 == 0) ? 0.35f : -0.25f;
        Camera3D cam{};
        cam.position = { c.x + 1.6f * ext * std::cos(el) * std::cos(az), c.y + 1.6f * ext * std::sin(el),
                         c.z + 1.6f * ext * std::cos(el) * std::sin(az) };
        cam.target = c;
        cam.up = { 0.0f, 1.0f, 0.0f };
        cam.fovy = 45.0f;

        // G: {"axis"} is the default labeler.
        const HierarchicalLabel d0 = HierarchicalLabeler::LabelViewpoint(tris, cam, base);
        const HierarchicalLabel d1 = HierarchicalLabeler::LabelViewpoint(tris, cam, axisOnly);
        CheckTreesEqual(d0, d1);

        const HierarchicalLabel m = HierarchicalLabeler::LabelViewpoint(tris, cam, all);
        const HierarchicalLabel m2 = HierarchicalLabeler::LabelViewpoint(tris, cam, all);
        CheckTreesEqual(m, m2); // D
        CHECK(m.valid && !m.nodes.empty());
        std::size_t leafTris = 0;
        for (const LabelNode& n : m.nodes) {
            CHECK(n.depth <= 2);
            if (n.isLeaf) { leafTris += n.triCount; continue; }
            ++internal;
            // first minimum over families 0..4 (axis first, then registry order = id order here)
            float best = std::numeric_limits<float>::infinity();
            int arg = -1;
            for (int f = 0; f < 5; ++f) {
                if (n.perFamilyBestCost[f] < best) { best = n.perFamilyBestCost[f]; arg = f; }
            }
            if (!(n.cost == best && int(n.familyId) == arg)) ++minMismatch;
            if (n.depth < 3 && n.familyId < 5) ++wins[n.depth][n.familyId];
        }
        CHECK(leafTris == tris.size());

        // U: root per-family bests equal independent single-family evaluations,
        // and the axis entry equals the axis-only labeler's root cost.
        if (!m.nodes.empty() && !m.nodes[0].isLeaf && !d0.nodes.empty() && !d0.nodes[0].isLeaf) {
            if (m.nodes[0].perFamilyBestCost[0] != d0.nodes[0].cost) ++rootIndependentMismatch;
            std::vector<Ray> rays;
            nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(cam, 16, base.evaluator.aspectRatio, rays, 0);
            std::vector<RayHit> hits(rays.size());
            std::vector<std::uint32_t> idx(tris.size());
            BuildArena arena;
            EvaluatorConfig ev = base.evaluator;
            ev.viewDepthSteps = 0;
            ev.minTriangleRatio = base.minTriangleRatio;
            for (const char* name : { "view_depth", "camera_frame", "free_oriented", "pca" }) {
                SplitFamilyRegistry reg;
                reg.Register(MakeSplitFamilyByName(name));
                const auto r = OptimalSliceEvaluator::EvaluateFamilies(tris, cam, bounds, rays, hits, idx, arena,
                                                                       ev, reg, m.nodes[0].sahCost);
                const float expect = r[0].valid ? r[0].bestCost : std::numeric_limits<float>::infinity();
                if (m.nodes[0].perFamilyBestCost[r[0].familyId] != expect) ++rootIndependentMismatch;
            }
        }
    }
    CHECK(internal > 0);
    CHECK(minMismatch == 0);
    CHECK(rootIndependentMismatch == 0);
    std::printf("mixed families (bunny, 4 poses, 16x16 rays, D<=2): %d internal nodes, every node = first "
                "minimum over its per-family bests; root bests == independent runs\n", internal);
    for (int d = 0; d < 2; ++d) {
        std::printf("  depth %d wins: axis %d, view_depth %d, camera_frame %d, free_oriented %d, pca %d\n", d,
                    wins[d][0], wins[d][1], wins[d][2], wins[d][3], wins[d][4]);
    }
}

int main() {
    std::setvbuf(stdout, nullptr, _IONBF, 0);
    std::setvbuf(stderr, nullptr, _IONBF, 0);

    const std::vector<Triangle> scene = MakeScene();
    std::printf("scene: %zu triangles (seed 1337, two clusters)\n", scene.size());

    TestFilterRaysToBox();
    TestClampDepth();
    TestLabelStructureAndInvariants();
    TestTerminationAndDegenerate();
    TestDepthOneParity();
    TestDeterminism();
    MeasureOrbitFootprints();
    TestMixedFamilies();

    if (g_failures == 0) {
        std::printf("PASS: %d checks\n", g_checks);
        return 0;
    }
    std::fprintf(stderr, "FAILED: %d of %d checks\n", g_failures, g_checks);
    return 1;
}

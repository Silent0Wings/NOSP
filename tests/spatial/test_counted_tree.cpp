// Verification suite for the counted ray-traversal kernel and the structure
// exporters (plan_per_view_structure_selection.md Stage 1 Items 1 and 3;
// plan_partitioner_gradient.md Stage 1 Item 2).
//
// WHAT THIS FILE GATES
//
//   * `flatbvh_export_bit_identical` — THE headline gate. A `FlatBVH` exported
//     to the common counted form and traversed by `TraverseCountedTree<true>`
//     must agree with `TraverseRay<true>` on the ORIGINAL `FlatBVH` for EVERY
//     ray: identical `t` (bitwise), `prim`, `boxTests` and `triTests`. The
//     trace covers 48 camera poses x 64 x 64 rays = 196,608 rays. This is the
//     reason the gradient work's per-view ray costs may be called bit-equal to
//     the existing per-view labels instead of merely close.
//   * `nary_near_first_order` — a >2-child node is visited near-child-first.
//   * `bruteforce_counts` — the oracle's counted cost, by the kernel's own rule.
//   * `segment_range` — the `[tMin, tMax]` contract, including that a hit is
//     reported in the CALLER's ray parameter space.
//   * `validation_rejects_broken_trees` — `ValidateCountedTree` accepts the real
//     exported trees and rejects each structural break it claims to catch.
//   * `no_alloc_per_trace` — the query path allocates nothing, gated by the
//     allocation harness rather than asserted in prose.
//
// RUNTIME BUDGET. Release build, whole suite: a few seconds. The parity gate
// dominates (196,608 rays x 2 traversals) and the brute-force count adds
// 1,024 x 4,968 triangle tests; both were sized to stay far inside the suite's
// budget and neither required grid was reduced. Every test prints its totals so
// a future regression that changes the workload is visible in the log, not
// silent.
//
// STYLE. Same as tests/spatial/test_traversal_kernel.cpp: a plain `CHECK`
// macro counting into `g_failures`, `main` returning non-zero when anything
// failed. No new framework.

#include "../NoAllocTestHarness.hpp"

#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/StructureExporters.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <bit>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <span>
#include <string>
#include <utility>
#include <vector>

using nosp::spatial::BuildArena;
using nosp::spatial::BuildConfig;
using nosp::spatial::BuildCountedBruteForce;
using nosp::spatial::BuildCountedEntrant;
using nosp::spatial::ComputeTriangleBounds;
using nosp::spatial::CountedNode;
using nosp::spatial::CountedScratch;
using nosp::spatial::CountedTree;
using nosp::spatial::EntrantId;
using nosp::spatial::ExportFlatBvh;
using nosp::spatial::ExportInputs;
using nosp::spatial::ExportResult;
using nosp::spatial::FlatBVH;
using nosp::spatial::RayHit;
using nosp::spatial::SplitConstrainedBuilder;
using nosp::spatial::TraversalStats;
using nosp::spatial::TraverseCountedTree;
using nosp::spatial::TraverseRay;
using nosp::spatial::Triangle;
using nosp::spatial::ValidateCountedTree;

namespace {

// ---------------------------------------------------------------------------
// Test plumbing (mirrors tests/spatial/test_traversal_kernel.cpp)
// ---------------------------------------------------------------------------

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

// ---------------------------------------------------------------------------
// Small deterministic helpers
// ---------------------------------------------------------------------------

/// Bitwise float equality. The export parity contract is EXACT, so a tolerant
/// comparison here would hide the one thing this suite exists to catch.
[[nodiscard]] bool BitEqual(float a, float b) noexcept {
    return std::bit_cast<std::uint32_t>(a) == std::bit_cast<std::uint32_t>(b);
}

/// Full per-ray parity: every field `RayHit` carries must match bitwise /
/// exactly, not just the winning `t`.
[[nodiscard]] bool HitsEqual(const RayHit& a, const RayHit& b) noexcept {
    return BitEqual(a.t, b.t) && a.prim == b.prim && a.boxTests == b.boxTests &&
           a.triTests == b.triTests;
}

[[nodiscard]] Vector3 BoxCenter(const BoundingBox& b) noexcept {
    return Vector3{ (b.min.x + b.max.x) * 0.5f,
                    (b.min.y + b.max.y) * 0.5f,
                    (b.min.z + b.max.z) * 0.5f };
}

/// Half the AABB diagonal — the bounding-sphere radius of the box.
[[nodiscard]] float BoxRadius(const BoundingBox& b) noexcept {
    const float dx = b.max.x - b.min.x;
    const float dy = b.max.y - b.min.y;
    const float dz = b.max.z - b.min.z;
    return 0.5f * std::sqrt(dx * dx + dy * dy + dz * dz);
}

[[nodiscard]] Vector3 Sub(const Vector3& a, const Vector3& b) noexcept {
    return Vector3{ a.x - b.x, a.y - b.y, a.z - b.z };
}

[[nodiscard]] Vector3 Cross(const Vector3& a, const Vector3& b) noexcept {
    return Vector3{ a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x };
}

/// Unit vector; a zero-length input maps to (0,0,0) rather than to NaNs.
[[nodiscard]] Vector3 Unit(const Vector3& v) noexcept {
    const float len = std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z);
    if (!(len > 1e-20f)) return Vector3{ 0.0f, 0.0f, 0.0f };
    return Vector3{ v.x / len, v.y / len, v.z / len };
}

/// splitmix64. Fully specified by its constants, so the pose set is identical
/// on every compiler and every run. `<random>` is deliberately NOT used: the
/// standard fixes the engines but not the distributions, and a pose set that
/// drifted between toolchains would silently change what this suite covers.
struct SplitMix64 {
    std::uint64_t state = 0;

    explicit SplitMix64(std::uint64_t seed) noexcept : state(seed) {}

    [[nodiscard]] std::uint64_t Next() noexcept {
        state += 0x9E3779B97F4A7C15ull;
        std::uint64_t z = state;
        z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
        z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
        return z ^ (z >> 31);
    }

    /// Uniform in [0, 1): 24 mantissa bits, exactly representable in float.
    [[nodiscard]] float NextUnit() noexcept {
        return static_cast<float>(Next() >> 40) * (1.0f / 16777216.0f);
    }
};

/// \p count unit directions: a golden-angle Fibonacci lattice, jittered off the
/// lattice (so the repulsion has no exact ties) and then relaxed by
/// \p relaxIterations of deterministic pairwise repulsion. The relaxation
/// removes the lattice's residual clustering while keeping the result a pure
/// function of (\p count, \p relaxIterations, \p seed).
[[nodiscard]] std::vector<Vector3> RelaxedFibonacciSphere(int count,
                                                          int relaxIterations,
                                                          std::uint64_t seed) {
    std::vector<Vector3> points;
    points.reserve(static_cast<std::size_t>(count));

    constexpr float kGoldenAngle = 2.39996323f; // pi * (3 - sqrt(5)), rounded
    for (int i = 0; i < count; ++i) {
        const float y = 1.0f - 2.0f * (static_cast<float>(i) + 0.5f) / static_cast<float>(count);
        const float r = std::sqrt(std::max(0.0f, 1.0f - y * y));
        const float theta = kGoldenAngle * static_cast<float>(i);
        points.push_back(Vector3{ r * std::cos(theta), y, r * std::sin(theta) });
    }

    SplitMix64 rng(seed);
    for (Vector3& p : points) {
        p.x += (rng.NextUnit() - 0.5f) * 0.05f;
        p.y += (rng.NextUnit() - 0.5f) * 0.05f;
        p.z += (rng.NextUnit() - 0.5f) * 0.05f;
        p = Unit(p);
    }

    const float minSep = 1.6f / std::sqrt(static_cast<float>(count));
    for (int iter = 0; iter < relaxIterations; ++iter) {
        for (std::size_t i = 0; i < points.size(); ++i) {
            const Vector3 self = points[i];
            Vector3 push{ 0.0f, 0.0f, 0.0f };
            for (std::size_t j = 0; j < points.size(); ++j) {
                if (i == j) continue;
                const Vector3 d = Sub(self, points[j]);
                const float len = std::sqrt(d.x * d.x + d.y * d.y + d.z * d.z);
                if (len > 1e-6f && len < minSep) {
                    const float w = (minSep - len) / len;
                    push.x += d.x * w;
                    push.y += d.y * w;
                    push.z += d.z * w;
                }
            }
            points[i] = Unit(Vector3{ self.x + push.x * 0.5f,
                                      self.y + push.y * 0.5f,
                                      self.z + push.z * 0.5f });
        }
    }
    return points;
}

/// A pinhole camera looking at \p center from \p center + dir * distance.
struct CameraBasis {
    Vector3 eye{};
    Vector3 forward{};
    Vector3 right{};
    Vector3 up{};
};

[[nodiscard]] CameraBasis PoseCamera(const Vector3& center, const Vector3& dir, float distance) noexcept {
    CameraBasis cam;
    cam.eye = Vector3{ center.x + dir.x * distance,
                       center.y + dir.y * distance,
                       center.z + dir.z * distance };
    cam.forward = Unit(Sub(center, cam.eye));

    // A world-up that is never parallel to the view direction, so the basis is
    // always well defined (a grazing polar pose would otherwise produce NaNs
    // and make a parity failure meaningless).
    Vector3 worldUp{ 0.0f, 1.0f, 0.0f };
    if (std::fabs(cam.forward.y) > 0.99f) worldUp = Vector3{ 0.0f, 0.0f, 1.0f };

    cam.right = Unit(Cross(cam.forward, worldUp));
    cam.up = Cross(cam.right, cam.forward);
    return cam;
}

/// \p side x \p side rays over a square pinhole frustum, pixel centres,
/// row-major, all sharing \p cam.eye.
void BuildGridRays(const CameraBasis& cam, float fovY, int side, std::vector<Ray>& out) {
    out.clear();
    const float tanHalf = std::tan(fovY * 0.5f);
    const float invSide = 1.0f / static_cast<float>(side);
    for (int j = 0; j < side; ++j) {
        const float ndcY = 1.0f - 2.0f * (static_cast<float>(j) + 0.5f) * invSide;
        for (int i = 0; i < side; ++i) {
            const float ndcX = 2.0f * (static_cast<float>(i) + 0.5f) * invSide - 1.0f;
            const Vector3 d{
                cam.forward.x + (cam.right.x * ndcX + cam.up.x * ndcY) * tanHalf,
                cam.forward.y + (cam.right.y * ndcX + cam.up.y * ndcY) * tanHalf,
                cam.forward.z + (cam.right.z * ndcX + cam.up.z * ndcY) * tanHalf
            };
            Ray ray{};
            ray.position = cam.eye;
            ray.direction = Unit(d);
            out.push_back(ray);
        }
    }
}

// ---------------------------------------------------------------------------
// The shared labelled baseline: the bunny + its binned-SAH FlatBVH + its export
// ---------------------------------------------------------------------------

struct CountedBaseline {
    std::vector<Triangle> tris;
    BoundingBox bounds{};
    FlatBVH bvh;
    CountedTree tree;
    bool ok = false;
};

/// Build the baseline once per process. Every gate below reads the SAME tree,
/// so the OBJ parse and the build are paid once and a failure is reproducible
/// from a single artifact.
[[nodiscard]] CountedBaseline BuildBaseline() {
    CountedBaseline b;

    const nosp::render::MeshLoadResult loaded = nosp::render::LoadBunnyMesh();
    if (!loaded.ok || loaded.mesh.triangles.empty()) {
        std::fprintf(stderr,
                     "FATAL: could not load the Stanford Bunny (%s).\n"
                     "       Run scripts/setup_dependencies.ps1 to fetch it.\n",
                     nosp::render::kBunnyAssetRelativePath);
        return b;
    }
    b.tris = loaded.mesh.triangles;
    b.bounds = loaded.mesh.bounds;

    if (b.tris.size() != static_cast<std::size_t>(nosp::render::kBunnyTriangleCount)) {
        std::fprintf(stderr, "FATAL: bunny has %zu triangles, expected %u.\n",
                     b.tris.size(), nosp::render::kBunnyTriangleCount);
        return b;
    }

    // The label baseline exactly as `BuildCountedSahTree` configures it for the
    // `FlatBvhSah` entrant out of `ExportInputs` defaults, so this suite pins the
    // export of the REAL baseline tree rather than of a test-only tree.
    BuildConfig cfg{};
    cfg.leafSize = 8;
    cfg.binCount = 16;
    cfg.maxDepth = 12;
    cfg.traversalCost = 1.0f;
    cfg.intersectionCost = 1.2f;

    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(b.tris.size()));
    b.bvh = SplitConstrainedBuilder::BuildDefaultSAH(b.tris, cfg, arena);

    const ExportResult exported = ExportFlatBvh(b.bvh, b.tree);
    if (!exported.ok()) {
        std::fprintf(stderr, "FATAL: ExportFlatBvh refused the baseline tree: %s\n",
                     exported.reason.c_str());
        return b;
    }

    b.ok = true;
    return b;
}

[[nodiscard]] const CountedBaseline& GetBaseline() {
    static const CountedBaseline baseline = BuildBaseline();
    return baseline;
}

// ---------------------------------------------------------------------------
// Structural helpers used by the validator gate
// ---------------------------------------------------------------------------

[[nodiscard]] std::size_t IndexOfFirstLeaf(const CountedTree& tree) noexcept {
    for (std::size_t i = 0; i < tree.nodes.size(); ++i) {
        if (tree.nodes[i].childCount == 0) return i;
    }
    return tree.nodes.size();
}

[[nodiscard]] std::size_t IndexOfFirstInternal(const CountedTree& tree) noexcept {
    for (std::size_t i = 0; i < tree.nodes.size(); ++i) {
        if (tree.nodes[i].childCount != 0) return i;
    }
    return tree.nodes.size();
}

// ---------------------------------------------------------------------------
// 1. flatbvh_export_bit_identical
// ---------------------------------------------------------------------------

void flatbvh_export_bit_identical() {
    std::printf("[flatbvh_export_bit_identical]\n");

    const CountedBaseline& b = GetBaseline();
    CHECK(b.ok);
    if (!b.ok) return;

    const std::span<const Triangle> tris(b.tris);

    std::string why;
    const bool baselineValid = ValidateCountedTree(b.tree, b.tris.size(), &why);
    CHECK(baselineValid);
    if (!baselineValid) std::fprintf(stderr, "  validator said: %s\n", why.c_str());

    // The exporter must be a pure translation: no renumbering, no reordering,
    // no duplicated or dropped primitive.
    CHECK(b.tree.primIndices == b.bvh.primIndices);
    CHECK(b.tree.nodes.size() == b.bvh.nodes.size());
    CHECK(b.tree.maxChildren == 2);
    CHECK(b.tree.primIndices.size() == b.tris.size());

    // The entrant dispatch is what the tournament actually calls, so the tree it
    // produces must be the same tree `ExportFlatBvh` produces here.
    {
        ExportInputs in;
        in.triangles = tris;
        CountedTree viaEntrant;
        const ExportResult entrant = BuildCountedEntrant(
            static_cast<std::uint16_t>(EntrantId::FlatBvhSah), in, viaEntrant);
        CHECK(entrant.ok());
        if (entrant.ok()) {
            CHECK(viaEntrant.nodes.size() == b.tree.nodes.size());
            CHECK(viaEntrant.primIndices == b.tree.primIndices);
            CHECK(viaEntrant.maxDepth == b.tree.maxDepth);
            bool sameNodes = viaEntrant.nodes.size() == b.tree.nodes.size();
            for (std::size_t i = 0; sameNodes && i < b.tree.nodes.size(); ++i) {
                const CountedNode& x = viaEntrant.nodes[i];
                const CountedNode& y = b.tree.nodes[i];
                sameNodes = x.firstChild == y.firstChild && x.childCount == y.childCount &&
                            x.axis == y.axis && x.firstPrim == y.firstPrim &&
                            x.primCount == y.primCount &&
                            BitEqual(x.box.min.x, y.box.min.x) &&
                            BitEqual(x.box.min.y, y.box.min.y) &&
                            BitEqual(x.box.min.z, y.box.min.z) &&
                            BitEqual(x.box.max.x, y.box.max.x) &&
                            BitEqual(x.box.max.y, y.box.max.y) &&
                            BitEqual(x.box.max.z, y.box.max.z);
            }
            CHECK(sameNodes);
        } else {
            std::fprintf(stderr, "  BuildCountedEntrant(FlatBvhSah) said: %s\n",
                         entrant.reason.c_str());
        }
    }

    const Vector3 center = BoxCenter(b.bounds);
    const float radius = BoxRadius(b.bounds);

    constexpr int kPoseCount = 48;
    constexpr int kRayGridSide = 64;
    constexpr float kFovY = 0.9f; // ~51.6 degrees

    // 48 poses on a relaxed Fibonacci sphere around the mesh bounding-sphere
    // centre, relaxation seeded from a fixed constant (no std::random_device).
    const std::vector<Vector3> directions =
        RelaxedFibonacciSphere(kPoseCount, 8, 0x5EED1234C0FFEEull);
    CHECK(directions.size() == static_cast<std::size_t>(kPoseCount));

    // Frame the bounding sphere to ~87% of the frustum height.
    const float distance = radius / std::tan(kFovY * 0.5f) * 1.15f;

    CountedScratch scratch;
    scratch.Reserve(b.tree);
    CHECK(!scratch.stack.empty());

    std::vector<Ray> rays;
    rays.reserve(static_cast<std::size_t>(kRayGridSide) * static_cast<std::size_t>(kRayGridSide));

    std::size_t totalRays = 0;
    std::size_t countedHits = 0;
    std::size_t labelHits = 0;
    std::size_t mismatches = 0;
    bool reportedFirst = false;
    std::uint64_t countedBoxTotal = 0;
    std::uint64_t countedTriTotal = 0;

    const auto start = std::chrono::steady_clock::now();

    for (int pose = 0; pose < kPoseCount; ++pose) {
        const CameraBasis cam = PoseCamera(center, directions[static_cast<std::size_t>(pose)], distance);
        BuildGridRays(cam, kFovY, kRayGridSide, rays);

        for (std::size_t r = 0; r < rays.size(); ++r) {
            const RayHit counted = TraverseCountedTree<true>(b.tree, tris, rays[r], scratch);
            const RayHit label = TraverseRay<true>(b.bvh, tris, rays[r], nullptr);

            ++totalRays;
            countedBoxTotal += counted.boxTests;
            countedTriTotal += counted.triTests;
            if (counted.t >= 0.0f) ++countedHits;
            if (label.t >= 0.0f) ++labelHits;

            if (!HitsEqual(counted, label)) {
                ++mismatches;
                if (!reportedFirst) {
                    reportedFirst = true;
                    std::fprintf(stderr,
                                 "  first mismatch: pose %d ray %zu\n"
                                 "    counted t=%.9g prim=%u boxTests=%u triTests=%u\n"
                                 "    label   t=%.9g prim=%u boxTests=%u triTests=%u\n",
                                 pose, r,
                                 static_cast<double>(counted.t), counted.prim,
                                 counted.boxTests, counted.triTests,
                                 static_cast<double>(label.t), label.prim,
                                 label.boxTests, label.triTests);
                }
            }
        }
    }

    const double elapsedMs =
        std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count();

    const std::size_t expectedRays = static_cast<std::size_t>(kPoseCount) *
                                     static_cast<std::size_t>(kRayGridSide) *
                                     static_cast<std::size_t>(kRayGridSide);
    CHECK(totalRays == expectedRays);
    CHECK(mismatches == 0u);

    // Anti-vacuity: a tree that returned nothing would "match" trivially. The
    // trace must contain a substantial number of hits and non-trivial counts.
    // The pose set is deterministic, so this trace yields 33,352 hits; the floor
    // below is a tenth of the rays, i.e. far under the real figure but far above
    // anything a broken tree could produce.
    CHECK(countedHits == labelHits);
    CHECK(countedHits > totalRays / 10u);
    CHECK(countedBoxTotal > 0u);
    CHECK(countedTriTotal > 0u);

    std::printf("  poses=%d grid=%dx%d rays=%zu mismatches=%zu hits=%zu\n",
                kPoseCount, kRayGridSide, kRayGridSide, totalRays, mismatches, countedHits);
    std::printf("  boxTests=%llu triTests=%llu elapsed=%.1f ms\n",
                static_cast<unsigned long long>(countedBoxTotal),
                static_cast<unsigned long long>(countedTriTotal), elapsedMs);
}

// ---------------------------------------------------------------------------
// 2. nary_near_first_order
// ---------------------------------------------------------------------------

void nary_near_first_order() {
    std::printf("[nary_near_first_order]\n");

    // Hand-built tree, deliberately laid out so a raw index-order fallback is
    // WRONG. Node indices: 0 = root (4 children), 1..4 = the four children,
    // 5..8 = one leaf under each child. The child boxes sit at scrambled
    // entry distances along +X and the leaves' primitives are numbered in the
    // same scrambled order, so neither index order nor primitive order can
    // accidentally produce the near-first result.
    //
    //   child index : leaf index : prim : box x range     : slab entry distance
    //        1           5         0     [6.95, 7.05]            6.95
    //        2           6         1     [0.95, 1.05]            0.95   <- NEAREST
    //        3           7         2     [4.95, 5.05]            4.95
    //        4           8         3     [2.95, 3.05]            2.95
    //
    // Ray: origin (0,0,0), direction +X (normalized: (1,0,0)).
    // Root box: x in [0, 8], y, z in [-1, 1] (contains the origin, so its own
    // entry distance is 0 and it is always accepted).
    // Leaf primitive k is a unit triangle in the YZ plane at x = 7/1/5/3 for
    // k = 0/1/2/3, so `TriIntersect` returns exactly t = 7/1/5/3 respectively
    // (the Moller-Trumbore derivation gives t = the plane's x exactly here).
    //
    // ASCENDING entry order is child 2 (0.95), 4 (2.95), 3 (4.95), 1 (6.95).
    //
    // HAND-COMPUTED COUNTS FOR THAT ORDER:
    //   boxTests = 1 (root) + 4 (every child is popped and charged a node test,
    //              including the ones the slab test then rejects, because the
    //              increment precedes the slab test on every iteration)
    //              + 1 (only the nearest child's leaf is ever reached) = 6.
    //   triTests = 1. The nearest leaf's triangle is hit at t = 1, which shrinks
    //              tmax to 1. Every other child box is entered at 2.95, 4.95 and
    //              6.95 -- all beyond 1 -- so those children are rejected and
    //              their leaves are never popped, so their triangles are never
    //              tested.
    //
    // WHY triTests == 1 IS AN ORDER ASSERTION AND NOT JUST A COUNT: any other
    // visiting order tests a farther triangle BEFORE the shrink can prune it.
    // Raw index order (1,2,3,4) gives 2 triangle tests; descending entry order
    // gives 3. So exactly 1 is reachable only when the nearest child is popped
    // first, which is the property under test.
    std::vector<Triangle> tris;
    tris.reserve(4);
    const float leafX[4] = { 7.0f, 1.0f, 5.0f, 3.0f };
    for (float x : leafX) {
        tris.push_back(Triangle{ Vector3{ x, -0.5f, -0.5f },
                                 Vector3{ x,  0.5f, -0.5f },
                                 Vector3{ x,  0.5f,  0.5f } });
    }

    CountedTree tree;
    tree.nodes.resize(9);

    CountedNode& root = tree.nodes[0];
    root.box = BoundingBox{ Vector3{ 0.0f, -1.0f, -1.0f }, Vector3{ 8.0f, 1.0f, 1.0f } };
    root.firstChild = 1;
    root.childCount = 4;
    root.axis = 0; // ignored for wider-than-binary nodes
    root.firstPrim = 0;
    root.primCount = 0;

    for (std::size_t k = 0; k < 4; ++k) {
        const float x = leafX[k];
        CountedNode& child = tree.nodes[1 + k];
        child.box = BoundingBox{ Vector3{ x - 0.05f, -0.75f, -0.75f },
                                 Vector3{ x + 0.05f,  0.75f,  0.75f } };
        child.firstChild = static_cast<std::uint32_t>(5 + k);
        child.childCount = 1;
        child.axis = 0;
        child.firstPrim = 0;
        child.primCount = 0;

        CountedNode& leaf = tree.nodes[5 + k];
        leaf.box = child.box;
        leaf.firstChild = 0;
        leaf.childCount = 0;
        leaf.axis = 0;
        leaf.firstPrim = static_cast<std::uint32_t>(k);
        leaf.primCount = 1;
    }

    tree.primIndices = { 0u, 1u, 2u, 3u }; // identity: prim k is triangle k
    tree.maxChildren = 4;
    tree.maxDepth = 3; // root -> child -> leaf

    // The hand-built fixture must be structurally legal, otherwise the counts
    // below would be measuring a malformed tree.
    CHECK(ValidateCountedTree(tree, 4, nullptr));

    CountedScratch scratch;
    scratch.Reserve(tree);
    CHECK(scratch.stack.size() >= tree.nodes.size());
    CHECK(scratch.childOrder.size() >= 4u);

    Ray ray{};
    ray.position = Vector3{ 0.0f, 0.0f, 0.0f };
    ray.direction = Vector3{ 1.0f, 0.0f, 0.0f };

    const RayHit hit = TraverseCountedTree<true>(tree, std::span<const Triangle>(tris), ray, scratch);

    CHECK(hit.boxTests == 6u);
    CHECK(hit.triTests == 1u);
    CHECK(hit.prim == 1u);              // the nearest leaf's primitive
    CHECK(BitEqual(hit.t, 1.0f));       // hit exactly at the nearest plane

    // Same tree, but with the child boxes ordered so that index order IS the
    // near-first order: the counts must be identical, which shows the assertion
    // above measures the ordering rule and not the index layout.
    {
        CountedTree ascending = tree;
        const float order[4] = { 1.0f, 3.0f, 5.0f, 7.0f };
        std::uint32_t primOfChild[4] = { 1u, 3u, 2u, 0u };
        for (std::size_t k = 0; k < 4; ++k) {
            CountedNode& child = ascending.nodes[1 + k];
            child.box = BoundingBox{ Vector3{ order[k] - 0.05f, -0.75f, -0.75f },
                                     Vector3{ order[k] + 0.05f,  0.75f,  0.75f } };
            ascending.nodes[5 + k].box = child.box;
            ascending.nodes[5 + k].firstPrim = primOfChild[k];
        }
        CountedScratch scratch2;
        scratch2.Reserve(ascending);
        const RayHit hit2 =
            TraverseCountedTree<true>(ascending, std::span<const Triangle>(tris), ray, scratch2);
        CHECK(hit2.boxTests == 6u);
        CHECK(hit2.triTests == 1u);
        CHECK(hit2.prim == 1u);
        CHECK(BitEqual(hit2.t, 1.0f));
    }

    // And the scrambled order must NOT degenerate to index order: a raw
    // index-order traversal of the original fixture would test two triangles.
    CHECK(hit.triTests != 2u);

    std::printf("  boxTests=%u triTests=%u t=%.9g prim=%u\n",
                hit.boxTests, hit.triTests, static_cast<double>(hit.t), hit.prim);
}

// ---------------------------------------------------------------------------
// 3. bruteforce_counts
// ---------------------------------------------------------------------------

void bruteforce_counts() {
    std::printf("[bruteforce_counts]\n");

    const CountedBaseline& b = GetBaseline();
    CHECK(b.ok);
    if (!b.ok) return;

    const std::span<const Triangle> tris(b.tris);

    std::vector<BoundingBox> objectBoxes;
    ComputeTriangleBounds(tris, objectBoxes);
    CHECK(objectBoxes.size() == tris.size());

    CountedTree tree;
    const ExportResult exported = BuildCountedBruteForce(objectBoxes, tree);
    CHECK(exported.ok());
    if (!exported.ok()) {
        std::fprintf(stderr, "  BuildCountedBruteForce said: %s\n", exported.reason.c_str());
        return;
    }

    CHECK(tree.nodes.size() == 1u);
    CHECK(tree.nodes[0].childCount == 0u);
    CHECK(static_cast<std::size_t>(tree.nodes[0].primCount) == objectBoxes.size());
    CHECK(tree.primIndices.size() == objectBoxes.size());
    CHECK(tree.maxDepth == 1u);
    CHECK(ValidateCountedTree(tree, objectBoxes.size(), nullptr));

    // DEVIATION FROM THE PLAN'S PROSE -- identical in the header, repeated here
    // because this is the assertion that pins it.
    //
    // plan_per_view_structure_selection.md's prose describes BruteForce as
    // having "0 node tests". The kernel as implemented charges ONE node test for
    // every popped node, root included, for EVERY structure, by one uniform
    // rule -- and that uniform rule is exactly what the existing label kernel
    // `TraverseRay` does (`if constexpr (Count) ++hit.boxTests;` precedes the
    // slab test on every loop iteration, with no exemption for the root).
    //
    // The uniform rule is the fair one: a "0 node tests" oracle row would
    // compare the oracle measured under one rule against every hierarchy
    // measured under another, and would understate the cost of the structure
    // that actually has to be scanned. So the honest assertion is `rays * 1`,
    // and 0 node tests is not even expressible under this kernel, because a ray
    // always pops at least the root.
    //
    // The ray set is built so that every ray is GUARANTEED to enter the union
    // box: the origin lies on a sphere that strictly contains the mesh AABB, and
    // the target lies strictly inside that AABB. A convex box hit by the segment
    // to an interior point is always intersected, so no ray can skip the root's
    // single node test. That makes `boxTests == rays * 1` an exact identity
    // rather than a hope.
    constexpr int kGridSide = 32; // 1,024 rays: 1,024 x 4,968 triangle tests
    const Vector3 center = BoxCenter(b.bounds);
    const float radius = BoxRadius(b.bounds);
    const Vector3 halfExtent{ (b.bounds.max.x - b.bounds.min.x) * 0.5f,
                              (b.bounds.max.y - b.bounds.min.y) * 0.5f,
                              (b.bounds.max.z - b.bounds.min.z) * 0.5f };

    const int rayCount = kGridSide * kGridSide;
    const std::vector<Vector3> directions =
        RelaxedFibonacciSphere(rayCount, 0, 0xC0FFEE1234567ull);
    CHECK(directions.size() == static_cast<std::size_t>(rayCount));

    SplitMix64 jitter(0x0DDBA11CAFEull);
    std::vector<Ray> rays;
    rays.reserve(static_cast<std::size_t>(rayCount));
    for (int i = 0; i < rayCount; ++i) {
        const Vector3 dir = directions[static_cast<std::size_t>(i)];
        const Vector3 origin{ center.x + dir.x * radius * 1.5f,
                              center.y + dir.y * radius * 1.5f,
                              center.z + dir.z * radius * 1.5f };
        // Strictly inside the mesh AABB: |offset| <= 0.25 of each half extent.
        const Vector3 target{ center.x + halfExtent.x * (jitter.NextUnit() - 0.5f) * 0.5f,
                              center.y + halfExtent.y * (jitter.NextUnit() - 0.5f) * 0.5f,
                              center.z + halfExtent.z * (jitter.NextUnit() - 0.5f) * 0.5f };
        Ray ray{};
        ray.position = origin;
        ray.direction = Unit(Sub(target, origin));
        rays.push_back(ray);
    }

    CountedScratch scratch;
    scratch.Reserve(tree);

    TraversalStats stats;
    std::size_t rootTestViolations = 0;
    for (const Ray& ray : rays) {
        const RayHit hit = TraverseCountedTree<true>(tree, tris, ray, scratch, &stats);
        if (hit.boxTests != 1u) ++rootTestViolations;
    }

    const std::size_t raysTraced = rays.size();
    CHECK(raysTraced == static_cast<std::size_t>(rayCount));
    CHECK(rootTestViolations == 0u);
    CHECK(stats.boxTests == static_cast<std::uint64_t>(raysTraced) * 1u);
    CHECK(stats.triTests == static_cast<std::uint64_t>(raysTraced) *
                                static_cast<std::uint64_t>(tris.size()));
    CHECK(stats.triTests == static_cast<std::uint64_t>(raysTraced) * 4968u);

    std::printf("  rays=%zu boxTests=%llu (rays*1) triTests=%llu (rays*%zu)\n",
                raysTraced,
                static_cast<unsigned long long>(stats.boxTests),
                static_cast<unsigned long long>(stats.triTests),
                tris.size());
}

// ---------------------------------------------------------------------------
// 4. segment_range
// ---------------------------------------------------------------------------

/// A hand-built two-triangle scene whose hit distances are exact by
/// construction: the leaves are one node holding both primitives (so the
/// traversal has no hierarchy to hide behind), and the triangles are unit
/// squares in the YZ plane at x = 5 and x = 20. A ray from the origin along +X
/// hits them at exactly t = 5 and t = 20.
struct SegmentFixture {
    std::vector<Triangle> tris;
    CountedTree tree;
};

[[nodiscard]] SegmentFixture MakeSegmentFixture() {
    SegmentFixture f;
    f.tris.push_back(Triangle{ Vector3{ 5.0f, -0.5f, -0.5f },
                               Vector3{ 5.0f,  0.5f, -0.5f },
                               Vector3{ 5.0f,  0.5f,  0.5f } }); // prim 0, t = 5
    f.tris.push_back(Triangle{ Vector3{ 20.0f, -0.5f, -0.5f },
                               Vector3{ 20.0f,  0.5f, -0.5f },
                               Vector3{ 20.0f,  0.5f,  0.5f } }); // prim 1, t = 20

    CountedNode root{};
    root.box = BoundingBox{ Vector3{ 4.0f, -0.5f, -0.5f }, Vector3{ 21.0f, 0.5f, 0.5f } };
    root.firstChild = 0;
    root.childCount = 0;
    root.firstPrim = 0;
    root.primCount = 2;
    f.tree.nodes.push_back(root);
    f.tree.primIndices = { 0u, 1u };
    f.tree.maxChildren = 2;
    f.tree.maxDepth = 1;
    return f;
}

void segment_range() {
    std::printf("[segment_range]\n");

    const CountedBaseline& b = GetBaseline();
    CHECK(b.ok);
    if (!b.ok) return;
    const std::span<const Triangle> bunnyTris(b.tris);

    // (a) The defaults must reproduce the bare call bit-for-bit -- this is the
    //     whole-view path, which must stay byte-identical to the label kernel.
    {
        CountedScratch scratch;
        scratch.Reserve(b.tree);
        const Vector3 center = BoxCenter(b.bounds);
        const float radius = BoxRadius(b.bounds);
        const std::vector<Vector3> directions =
            RelaxedFibonacciSphere(4, 2, 0xA11CE5EEDull);
        std::vector<Ray> rays;
        std::size_t compared = 0;
        std::size_t mismatch = 0;
        for (std::size_t p = 0; p < directions.size(); ++p) {
            const CameraBasis cam = PoseCamera(center, directions[p], radius * 3.0f);
            BuildGridRays(cam, 0.9f, 16, rays);
            for (const Ray& ray : rays) {
                const RayHit bare = TraverseCountedTree<true>(b.tree, bunnyTris, ray, scratch);
                const RayHit defaults =
                    TraverseCountedTree<true>(b.tree, bunnyTris, ray, scratch, nullptr, 0.0f, 1e30f);
                ++compared;
                if (!HitsEqual(bare, defaults)) ++mismatch;
            }
        }
        CHECK(compared == 4u * 16u * 16u);
        CHECK(mismatch == 0u);
        std::printf("  (a) explicit-defaults vs bare: compared=%zu mismatches=%zu\n",
                    compared, mismatch);
    }

    // (b) + (c) on the analytic fixture, where every expected value is exact and
    //     written down in the table. `t` is the CALLER's parameter: a kernel that
    //     leaked its local, origin-shifted parameter would report 1.0 instead of
    //     5.0 for the [4, 6] segment, which this table catches.
    const SegmentFixture f = MakeSegmentFixture();
    std::string fixtureWhy;
    const bool fixtureValid = ValidateCountedTree(f.tree, f.tris.size(), &fixtureWhy);
    CHECK(fixtureValid);
    if (!fixtureValid) std::fprintf(stderr, "  fixture invalid: %s\n", fixtureWhy.c_str());

    struct SegmentCase {
        const char* label;
        float tMin;
        float tMax;
        bool expectHit;
        float expectedT;
        std::uint32_t expectedPrim;
    };
    const SegmentCase cases[] = {
        { "defaults [0, 1e30)",        0.0f,   1e30f, true,   5.0f,  0u },
        { "segment [0, 10] near only", 0.0f,  10.0f,  true,   5.0f,  0u },
        { "segment [4, 6] caller t",   4.0f,   6.0f,  true,   5.0f,  0u },
        { "segment [4, 1e30)",         4.0f,   1e30f, true,   5.0f,  0u },
        { "segment [7, 30] far only",  7.0f,  30.0f,  true,  20.0f,  1u },
        { "segment [6, 8] gap",        6.0f,   8.0f,  false, 0.0f,  0u },
        { "segment [10, 15] gap",     10.0f,  15.0f,  false, 0.0f,  0u },
        { "segment [25, 30] past all", 25.0f, 30.0f,  false, 0.0f,  0u },
        { "segment [100, 200] beyond", 100.0f, 200.0f, false, 0.0f,  0u }
    };

    Ray ray{};
    ray.position = Vector3{ 0.0f, 0.0f, 0.0f };
    ray.direction = Vector3{ 1.0f, 0.0f, 0.0f };
    const std::span<const Triangle> fixtureTris(f.tris);

    CountedScratch scratch;
    scratch.Reserve(f.tree);

    for (const SegmentCase& c : cases) {
        const RayHit hit =
            TraverseCountedTree<true>(f.tree, fixtureTris, ray, scratch, nullptr, c.tMin, c.tMax);
        if (c.expectHit) {
            CHECK(hit.t >= 0.0f);
            CHECK(BitEqual(hit.t, c.expectedT));
            CHECK(hit.prim == c.expectedPrim);
            CHECK(hit.t <= c.tMax);
        } else {
            CHECK(hit.t < 0.0f);
        }
        std::printf("  (b/c) %-28s tMin=%-6.1f tMax=%-11.6g -> t=%.9g prim=%u\n",
                    c.label, static_cast<double>(c.tMin), static_cast<double>(c.tMax),
                    static_cast<double>(hit.t), hit.prim);
    }

    // (b) on the real bunny tree, where the expected value is derived from the
    //     full-ray hit rather than written down: a segment that CONTAINS the
    //     closest hit must return it unchanged (identical bits, identical prim),
    //     and a segment that stops short of it must miss entirely.
    {
        CountedScratch s;
        s.Reserve(b.tree);
        const Vector3 center = BoxCenter(b.bounds);
        const std::vector<Vector3> directions = RelaxedFibonacciSphere(1, 4, 0xBEEFCAFEull);
        const CameraBasis cam = PoseCamera(center, directions[0], BoxRadius(b.bounds) / std::tan(0.45f) * 1.15f);
        std::vector<Ray> rays;
        BuildGridRays(cam, 0.9f, 64, rays);

        std::size_t hitsSeen = 0;
        std::size_t containedParity = 0;
        std::size_t shortSegmentViolations = 0;
        for (const Ray& r : rays) {
            if (hitsSeen >= 256u) break;
            const RayHit full = TraverseCountedTree<true>(b.tree, bunnyTris, r, s);
            if (full.t < 0.0f) continue;
            ++hitsSeen;
            const float t0 = full.t;

            const RayHit contained =
                TraverseCountedTree<true>(b.tree, bunnyTris, r, s, nullptr, 0.0f, t0 * 1.001f + 1e-6f);
            if (BitEqual(contained.t, t0) && contained.prim == full.prim) ++containedParity;

            // t0 is the CLOSEST hit, so no hit exists below it: a segment
            // ending strictly before t0 must therefore miss.
            const RayHit shortSeg =
                TraverseCountedTree<true>(b.tree, bunnyTris, r, s, nullptr, 0.0f, t0 * 0.5f);
            if (shortSeg.t >= 0.0f) ++shortSegmentViolations;
        }
        CHECK(hitsSeen > 0u);
        CHECK(containedParity == hitsSeen);
        CHECK(shortSegmentViolations == 0u);
        std::printf("  (b) bunny containment: hits=%zu parity=%zu short-segment-violations=%zu\n",
                    hitsSeen, containedParity, shortSegmentViolations);
    }
}

// ---------------------------------------------------------------------------
// 5. validation_rejects_broken_trees
// ---------------------------------------------------------------------------

void validation_rejects_broken_trees() {
    std::printf("[validation_rejects_broken_trees]\n");

    const CountedBaseline& b = GetBaseline();
    CHECK(b.ok);
    if (!b.ok) return;

    // ACCEPTS the real exported trees: the binned-SAH label baseline and the
    // brute-force oracle, over their true object counts.
    {
        std::string why;
        const bool okBaseline = ValidateCountedTree(b.tree, b.tris.size(), &why);
        CHECK(okBaseline);
        if (!okBaseline) std::fprintf(stderr, "  baseline rejected: %s\n", why.c_str());

        std::vector<BoundingBox> boxes;
        ComputeTriangleBounds(b.tris, boxes);
        CountedTree oracle;
        const ExportResult oracleResult = BuildCountedBruteForce(boxes, oracle);
        CHECK(oracleResult.ok());
        if (oracleResult.ok()) {
            std::string oracleWhy;
            const bool okOracle = ValidateCountedTree(oracle, boxes.size(), &oracleWhy);
            CHECK(okOracle);
            if (!okOracle) std::fprintf(stderr, "  oracle rejected: %s\n", oracleWhy.c_str());
        }
    }

    // REJECTS a primitive range past `primIndices`.
    {
        CountedTree broken = b.tree;
        const std::size_t leaf = IndexOfFirstLeaf(broken);
        CHECK(leaf != broken.nodes.size());
        if (leaf != broken.nodes.size()) {
            broken.nodes[leaf].primCount =
                static_cast<std::uint32_t>(broken.primIndices.size() + 1u);
            std::string why;
            const bool accepted = ValidateCountedTree(broken, b.tris.size(), &why);
            CHECK(!accepted);
            CHECK(why.find("primitive range past primIndices") != std::string::npos);
            std::printf("  primitive-range rejection: %s\n", why.c_str());
        }
    }

    // REJECTS a child range past `nodes`.
    {
        CountedTree broken = b.tree;
        const std::size_t internal = IndexOfFirstInternal(broken);
        CHECK(internal != broken.nodes.size());
        if (internal != broken.nodes.size()) {
            broken.nodes[internal].firstChild = static_cast<std::uint32_t>(broken.nodes.size());
            broken.nodes[internal].childCount = 2;
            std::string why;
            const bool accepted = ValidateCountedTree(broken, b.tris.size(), &why);
            CHECK(!accepted);
            CHECK(why.find("child range past nodes") != std::string::npos);
            std::printf("  child-range rejection: %s\n", why.c_str());
        }
    }

    // REJECTS an object that appears in no leaf. The same tree must be ACCEPTED
    // over its true object count, so the rejection is the coverage rule and not
    // an accidental layout error.
    {
        CountedTree uncovered;
        CountedNode leaf{};
        leaf.box = BoundingBox{ Vector3{ 0.0f, 0.0f, 0.0f }, Vector3{ 1.0f, 1.0f, 1.0f } };
        leaf.childCount = 0;
        leaf.firstPrim = 0;
        leaf.primCount = 3;
        uncovered.nodes.push_back(leaf);
        uncovered.primIndices = { 0u, 1u, 2u };
        uncovered.maxChildren = 2;
        uncovered.maxDepth = 1;

        CHECK(ValidateCountedTree(uncovered, 3, nullptr));

        std::string why;
        const bool accepted = ValidateCountedTree(uncovered, 4, &why);
        CHECK(!accepted);
        CHECK(why.find("appears in no leaf") != std::string::npos);
        std::printf("  coverage rejection: %s\n", why.c_str());
    }

    // REJECTS a `maxDepth` that disagrees with the real depth, in both
    // directions (too deep and too shallow).
    {
        CountedTree broken = b.tree;
        CHECK(broken.maxDepth >= 1u);

        broken.maxDepth = broken.maxDepth + 1u;
        std::string why;
        bool accepted = ValidateCountedTree(broken, b.tris.size(), &why);
        CHECK(!accepted);
        CHECK(why.find("declared maxDepth") != std::string::npos);
        std::printf("  maxDepth (too deep) rejection: %s\n", why.c_str());

        broken.maxDepth = (b.tree.maxDepth > 1u) ? (b.tree.maxDepth - 1u) : 0u;
        why.clear();
        accepted = ValidateCountedTree(broken, b.tris.size(), &why);
        CHECK(!accepted);
        CHECK(why.find("declared maxDepth") != std::string::npos);
        std::printf("  maxDepth (too shallow) rejection: %s\n", why.c_str());
    }

    // REJECTS a `maxChildren` that cannot express the tree it describes.
    {
        CountedTree broken = b.tree;
        broken.maxChildren = 1;
        std::string why;
        const bool accepted = ValidateCountedTree(broken, b.tris.size(), &why);
        CHECK(!accepted);
        CHECK(why.find("declared maxChildren") != std::string::npos);
        std::printf("  maxChildren rejection: %s\n", why.c_str());
    }

    // The unmutated baseline is still accepted: the mutations above worked on
    // copies, so nothing here has corrupted the shared fixture.
    CHECK(ValidateCountedTree(b.tree, b.tris.size(), nullptr));
}

// ---------------------------------------------------------------------------
// 6. no_alloc_per_trace
// ---------------------------------------------------------------------------

void no_alloc_per_trace() {
    std::printf("[no_alloc_per_trace]\n");

    const CountedBaseline& b = GetBaseline();
    CHECK(b.ok);
    if (!b.ok) return;

    // Everything the trace touches is built BEFORE the gate: the scratch is
    // reserved, the ray set and the per-ray hit buffer are sized, so the gate
    // measures the query path itself and not the setup around it.
    CountedScratch scratch;
    scratch.Reserve(b.tree);
    CHECK(!scratch.stack.empty());
    CHECK(!scratch.childOrder.empty());

    constexpr int kSide = 32;
    const Vector3 center = BoxCenter(b.bounds);
    const std::vector<Vector3> directions = RelaxedFibonacciSphere(4, 2, 0x51DEC0DEull);
    const CameraBasis cam = PoseCamera(center, directions[0], BoxRadius(b.bounds) * 2.4f);
    std::vector<Ray> rays;
    BuildGridRays(cam, 0.9f, kSide, rays);
    CHECK(rays.size() == static_cast<std::size_t>(kSide) * static_cast<std::size_t>(kSide));

    std::vector<RayHit> hits(rays.size());
    TraversalStats stats;
    const std::span<const Triangle> tris(b.tris);

    nosp::test::WarmUpAllocator();
    nosp::test::ResetAllocCounters();

    NOSP_EXPECT_NO_ALLOC({
        for (std::size_t i = 0; i < rays.size(); ++i) {
            hits[i] = TraverseCountedTree<true>(b.tree, tris, rays[i], scratch, &stats);
        }
    });

    CHECK(nosp::test::GetFailureCount() == 0);

    // A vacuous trace would be allocation-free too, so the gate only means
    // something if the trace actually did work.
    std::size_t hitCount = 0;
    for (const RayHit& h : hits) {
        if (h.t >= 0.0f) ++hitCount;
    }
    CHECK(stats.boxTests > 0u);
    CHECK(stats.triTests > 0u);
    CHECK(hitCount > 0u);

    std::printf("  rays=%zu hits=%zu boxTests=%llu triTests=%llu alloc-failures=%d\n",
                rays.size(), hitCount,
                static_cast<unsigned long long>(stats.boxTests),
                static_cast<unsigned long long>(stats.triTests),
                nosp::test::GetFailureCount());
}

} // namespace

int main() {
    std::printf("nosp counted-tree verification suite\n");

    const auto start = std::chrono::steady_clock::now();

    flatbvh_export_bit_identical();
    nary_near_first_order();
    bruteforce_counts();
    segment_range();
    validation_rejects_broken_trees();
    no_alloc_per_trace();

    const double elapsedMs =
        std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count();
    const int allocFailures = nosp::test::GetFailureCount();

    std::printf("checks=%d failures=%d alloc-failures=%d total=%.1f ms\n",
                g_checks, g_failures, allocFailures, elapsedMs);

    return (g_failures == 0 && allocFailures == 0) ? 0 : 1;
}

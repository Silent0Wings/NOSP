// Verification suite for the indexicon R-tree (MBR) node exporter
// (plan_per_view_structure_selection.md Stage 2 Item 2): `ExportRTree` and
// `BuildCountedRTree` in src/spatial/IndexiconAdapters.cpp.
//
// WHAT THIS FILE GATES
//
//   * `structural_parity`  - every exported internal box contains each child
//     box, the root contains every object, every object id appears in exactly
//     one leaf, `ValidateCountedTree` accepts the tree, and the bunny export is
//     genuinely hierarchical (more than one leaf, fanout >= 2).
//   * `oracle_parity`      - 16 views x 32 x 32 rays on the bunny: the counted
//     kernel's closest hit equals the brute-force closest hit (same prim, or
//     same t within 1e-6 relative). Required: 100%.
//   * `nary_order_counts`  - the counted kernel (Count = true) and the
//     Count = false instantiation agree on every ray, and every ray tests at
//     least one box (the root).
//   * `small_inputs`       - one object, two objects, and an empty input.
//   * `trace_no_alloc`     - the query path allocates nothing after
//     `CountedScratch::Reserve`, gated by the allocation harness.
//
// SKIP BEHAVIOUR. The bunny is a checked-in asset fetched by
// scripts/setup_dependencies.ps1. When it is absent the four mesh-based tests
// print a SKIP line and return without counting a failure; `small_inputs`
// needs no mesh and always runs. A bunny that is present but fails to export
// IS a failure.
//
// STYLE. Same as tests/spatial/test_counted_tree.cpp: a plain `CHECK` macro
// counting into `g_failures`, `main` returning non-zero when anything failed.

#include "../NoAllocTestHarness.hpp"

#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/IndexiconAdapters.hpp"
#include "nosp/spatial/StructureExporters.hpp"
#include "nosp/spatial/TraversalKernel.hpp"
#include "nosp/spatial/VendoredExporters.hpp"

#include <algorithm>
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

using nosp::spatial::BuildCountedRTree;
using nosp::spatial::ComputeTriangleBounds;
using nosp::spatial::CountedNode;
using nosp::spatial::CountedScratch;
using nosp::spatial::CountedTree;
using nosp::spatial::ExportInputs;
using nosp::spatial::ExportResult;
using nosp::spatial::ExportRTree;
using nosp::spatial::ExportStatus;
using nosp::spatial::RayHit;
using nosp::spatial::TraversalStats;
using nosp::spatial::TraverseCountedTree;
using nosp::spatial::Triangle;
using nosp::spatial::ValidateCountedTree;

namespace {

// ---------------------------------------------------------------------------
// Test plumbing (mirrors tests/spatial/test_counted_tree.cpp)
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

[[nodiscard]] bool BitEqual(float a, float b) noexcept {
    return std::bit_cast<std::uint32_t>(a) == std::bit_cast<std::uint32_t>(b);
}

[[nodiscard]] Vector3 BoxCenter(const BoundingBox& b) noexcept {
    return Vector3{ (b.min.x + b.max.x) * 0.5f,
                    (b.min.y + b.max.y) * 0.5f,
                    (b.min.z + b.max.z) * 0.5f };
}

/// Half the AABB diagonal.
[[nodiscard]] float BoxRadius(const BoundingBox& b) noexcept {
    const float dx = b.max.x - b.min.x;
    const float dy = b.max.y - b.min.y;
    const float dz = b.max.z - b.min.z;
    return 0.5f * std::sqrt(dx * dx + dy * dy + dz * dz);
}

/// True when \p inner lies inside \p outer, allowing \p eps of float slack.
[[nodiscard]] bool BoxContains(const BoundingBox& outer, const BoundingBox& inner, float eps) noexcept {
    return inner.min.x >= outer.min.x - eps && inner.min.y >= outer.min.y - eps &&
           inner.min.z >= outer.min.z - eps && inner.max.x <= outer.max.x + eps &&
           inner.max.y <= outer.max.y + eps && inner.max.z <= outer.max.z + eps;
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

/// splitmix64: fully specified by its constants, so the view set is identical
/// on every compiler and every run.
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

/// \p count unit directions: a golden-angle Fibonacci lattice, jittered and
/// relaxed by deterministic pairwise repulsion. A pure function of its arguments.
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

    Vector3 worldUp{ 0.0f, 1.0f, 0.0f };
    if (std::fabs(cam.forward.y) > 0.99f) worldUp = Vector3{ 0.0f, 0.0f, 1.0f };

    cam.right = Unit(Cross(cam.forward, worldUp));
    cam.up = Cross(cam.right, cam.forward);
    return cam;
}

/// \p side x \p side rays over a square pinhole frustum, pixel centres, row-major.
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
// The shared bunny baseline: mesh + object boxes + R-tree export, built once.
// ---------------------------------------------------------------------------

struct Bunny {
    bool present = false;          ///< The asset file was found and parsed
    bool ok = false;               ///< The R-tree export succeeded
    std::vector<Triangle> tris;
    std::vector<BoundingBox> boxes; ///< Per-triangle AABB, mesh order (object id = index)
    BoundingBox bounds{};
    CountedTree tree;
};

[[nodiscard]] Bunny BuildBunny() {
    Bunny b;

    const nosp::render::MeshLoadResult loaded = nosp::render::LoadBunnyMesh();
    if (!loaded.ok || loaded.mesh.triangles.empty()) {
        return b; // absent: reported as SKIP by the callers, not as a failure
    }
    b.present = true;
    b.tris = loaded.mesh.triangles;
    b.bounds = loaded.mesh.bounds;

    if (b.tris.size() != static_cast<std::size_t>(nosp::render::kBunnyTriangleCount)) {
        std::fprintf(stderr, "bunny has %zu triangles, expected %u\n",
                     b.tris.size(), nosp::render::kBunnyTriangleCount);
        return b;
    }

    ComputeTriangleBounds(b.tris, b.boxes);

    ExportInputs in{};
    in.triangles = std::span<const Triangle>(b.tris);
    in.objectBoxes = std::span<const BoundingBox>(b.boxes);

    const ExportResult exported = BuildCountedRTree(in, b.tree);
    if (!exported.ok()) {
        std::fprintf(stderr, "BuildCountedRTree refused the bunny: %s\n", exported.reason.c_str());
        return b;
    }
    b.ok = true;
    return b;
}

[[nodiscard]] const Bunny& GetBunny() {
    static const Bunny bunny = BuildBunny();
    return bunny;
}

void PrintSkip(const char* name) {
    std::printf("  SKIP %s: bunny asset not present (%s)\n", name,
                nosp::render::kBunnyAssetRelativePath);
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

void structural_parity() {
    std::printf("[structural_parity]\n");

    const Bunny& b = GetBunny();
    if (!b.present) { PrintSkip("structural_parity"); return; }
    CHECK(b.ok);
    if (!b.ok) return;

    const std::size_t n = b.boxes.size();
    std::string why;
    CHECK(ValidateCountedTree(b.tree, n, &why));
    if (!why.empty()) std::fprintf(stderr, "  ValidateCountedTree: %s\n", why.c_str());

    constexpr float kEps = 1e-5f;
    std::size_t leaves = 0;
    std::size_t internals = 0;
    bool containsOk = true;
    for (std::size_t i = 0; i < b.tree.nodes.size(); ++i) {
        const CountedNode& node = b.tree.nodes[i];
        if (node.childCount == 0) {
            ++leaves;
            continue;
        }
        ++internals;
        for (std::size_t k = 0; k < node.childCount; ++k) {
            const CountedNode& child = b.tree.nodes[node.firstChild + k];
            if (!BoxContains(node.box, child.box, kEps)) containsOk = false;
        }
    }
    CHECK(containsOk);
    CHECK(internals >= 1);
    CHECK(leaves > 1);
    CHECK(b.tree.maxChildren >= 2);
    CHECK(b.tree.maxDepth >= 2);

    // The root must contain every object box (the R-tree root is the union of
    // all entries), otherwise a culling walk could start outside the data.
    bool rootOk = !b.tree.nodes.empty();
    if (rootOk) {
        for (const BoundingBox& box : b.boxes) {
            if (!BoxContains(b.tree.nodes[0].box, box, kEps)) { rootOk = false; break; }
        }
    }
    CHECK(rootOk);

    // Leaf prim union == all ids, each exactly once (an R-tree stores each object
    // in one leaf; a duplicate would double-count a triangle's cost).
    std::vector<std::uint32_t> seen(n, 0u);
    for (const CountedNode& node : b.tree.nodes) {
        if (node.childCount != 0) continue;
        for (std::uint32_t k = 0; k < node.primCount; ++k) {
            const std::uint32_t prim = b.tree.primIndices[node.firstPrim + k];
            if (prim < n) ++seen[prim];
        }
    }
    bool exactlyOnce = b.tree.primIndices.size() == n;
    for (std::uint32_t c : seen) {
        if (c != 1u) { exactlyOnce = false; break; }
    }
    CHECK(exactlyOnce);

    std::printf("  nodes=%zu leaves=%zu internals=%zu maxChildren=%u maxDepth=%u\n",
                b.tree.nodes.size(), leaves, internals,
                static_cast<unsigned>(b.tree.maxChildren), static_cast<unsigned>(b.tree.maxDepth));
}

void oracle_parity() {
    std::printf("[oracle_parity]\n");

    const Bunny& b = GetBunny();
    if (!b.present) { PrintSkip("oracle_parity"); return; }
    CHECK(b.ok);
    if (!b.ok) return;

    const std::span<const Triangle> tris(b.tris);
    CountedScratch scratch;
    scratch.Reserve(b.tree);

    const Vector3 center = BoxCenter(b.bounds);
    const float radius = BoxRadius(b.bounds);
    const std::vector<Vector3> dirs = RelaxedFibonacciSphere(16, 2, 0x5EED0001ull);

    std::size_t total = 0;
    std::size_t agree = 0;
    std::size_t hits = 0;
    std::vector<Ray> rays;
    for (const Vector3& dir : dirs) {
        const CameraBasis cam = PoseCamera(center, dir, radius * 2.4f);
        BuildGridRays(cam, 0.9f, 32, rays);
        for (const Ray& ray : rays) {
            ++total;

            // Brute-force closest hit over every triangle: the oracle.
            float bestT = -1.0f;
            std::uint32_t bestPrim = 0;
            for (std::uint32_t p = 0; p < tris.size(); ++p) {
                const float t = nosp::spatial::detail::TriIntersect(tris[p], ray);
                if (t >= 0.0f && (bestT < 0.0f || t < bestT)) {
                    bestT = t;
                    bestPrim = p;
                }
            }

            const RayHit hit = TraverseCountedTree<true>(b.tree, tris, ray, scratch);
            const bool bruteHit = bestT >= 0.0f;
            const bool kernelHit = hit.t >= 0.0f;
            if (kernelHit) ++hits;

            bool same = false;
            if (!bruteHit || !kernelHit) {
                same = (bruteHit == kernelHit);
            } else {
                same = (hit.prim == bestPrim) ||
                       (std::fabs(hit.t - bestT) <= 1e-6f * bestT);
            }
            if (same) ++agree;
        }
    }

    CHECK(total == 16u * 32u * 32u);
    CHECK(agree == total);
    CHECK(hits > 0u);
    std::printf("  rays=%zu agree=%zu hits=%zu\n", total, agree, hits);
}

void nary_order_counts() {
    std::printf("[nary_order_counts]\n");

    const Bunny& b = GetBunny();
    if (!b.present) { PrintSkip("nary_order_counts"); return; }
    CHECK(b.ok);
    if (!b.ok) return;

    // The R-tree is genuinely n-ary: the counted kernel's slab-entry ordering for
    // wider nodes is what this test exercises, not the binary sign rule.
    CHECK(b.tree.maxChildren > 2);

    const std::span<const Triangle> tris(b.tris);
    CountedScratch scratch;
    scratch.Reserve(b.tree);

    const Vector3 center = BoxCenter(b.bounds);
    const float radius = BoxRadius(b.bounds);
    const std::vector<Vector3> dirs = RelaxedFibonacciSphere(4, 2, 0x5EED0002ull);

    std::size_t checked = 0;
    std::size_t agreeing = 0;
    std::uint64_t boxTotal = 0;
    TraversalStats stats;
    std::vector<Ray> rays;
    for (const Vector3& dir : dirs) {
        const CameraBasis cam = PoseCamera(center, dir, radius * 2.4f);
        BuildGridRays(cam, 0.9f, 8, rays);
        for (const Ray& ray : rays) {
            const RayHit counted = TraverseCountedTree<true>(b.tree, tris, ray, scratch, &stats);
            const RayHit bare = TraverseCountedTree<false>(b.tree, tris, ray, scratch);
            ++checked;

            CHECK(counted.boxTests >= 1u); // the root is always tested
            boxTotal += counted.boxTests;
            if (BitEqual(counted.t, bare.t) && counted.prim == bare.prim) ++agreeing;
        }
    }

    CHECK(checked == 4u * 8u * 8u);
    CHECK(agreeing == checked);
    CHECK(stats.boxTests > 0u);
    CHECK(stats.boxTests == boxTotal);
    std::printf("  rays=%zu agreeing=%zu boxTests=%llu\n", checked, agreeing,
                static_cast<unsigned long long>(stats.boxTests));
}

void small_inputs() {
    std::printf("[small_inputs]\n");

    // One object: the root is the only node and it is a leaf.
    {
        const std::vector<BoundingBox> one = {
            BoundingBox{ Vector3{ 0.0f, 0.0f, 0.0f }, Vector3{ 1.0f, 1.0f, 1.0f } } };
        ExportInputs in{};
        in.objectBoxes = std::span<const BoundingBox>(one);
        CountedTree tree;
        const ExportResult r = BuildCountedRTree(in, tree);
        CHECK(r.ok());
        std::string why;
        CHECK(ValidateCountedTree(tree, 1, &why));
        CHECK(tree.nodes.size() == 1u);
        CHECK(tree.nodes.size() == 1u && tree.nodes[0].childCount == 0u);
        CHECK(tree.primIndices.size() == 1u && tree.primIndices[0] == 0u);
        CHECK(tree.maxDepth == 1u);
        CHECK(tree.maxChildren == 0u);
    }

    // Two objects: still one leaf, both ids present once.
    {
        const std::vector<BoundingBox> two = {
            BoundingBox{ Vector3{ 0.0f, 0.0f, 0.0f }, Vector3{ 1.0f, 1.0f, 1.0f } },
            BoundingBox{ Vector3{ 2.0f, 2.0f, 2.0f }, Vector3{ 3.0f, 3.0f, 3.0f } } };
        ExportInputs in{};
        in.objectBoxes = std::span<const BoundingBox>(two);
        CountedTree tree;
        const ExportResult r = BuildCountedRTree(in, tree);
        CHECK(r.ok());
        std::string why;
        CHECK(ValidateCountedTree(tree, 2, &why));
        CHECK(tree.nodes.size() == 1u);
        CHECK(tree.primIndices.size() == 2u);
        CHECK(tree.maxDepth == 1u);
        // The root box is the union of the two objects.
        CHECK(tree.nodes.size() == 1u && BitEqual(tree.nodes[0].box.max.x, 3.0f));
        CHECK(tree.nodes.size() == 1u && BitEqual(tree.nodes[0].box.min.x, 0.0f));
    }

    // Empty input: Uncounted with a reason, and no nodes left behind.
    {
        ExportInputs in{};
        CountedTree tree;
        const ExportResult r = BuildCountedRTree(in, tree);
        CHECK(r.status == ExportStatus::Uncounted);
        CHECK(!r.reason.empty());
        CHECK(tree.nodes.empty());
        CHECK(tree.primIndices.empty());
    }

    // An R-tree never built: ExportRTree refuses rather than dereferencing.
    {
        nosp::spatial::IndexiconRTreeMBRIndex unbuilt;
        CountedTree tree;
        const ExportResult r = ExportRTree(unbuilt, tree);
        CHECK(!r.ok());
        CHECK(!r.reason.empty());
        CHECK(tree.nodes.empty());
    }
}

void trace_no_alloc() {
    std::printf("[trace_no_alloc]\n");

    const Bunny& b = GetBunny();
    if (!b.present) { PrintSkip("trace_no_alloc"); return; }
    CHECK(b.ok);
    if (!b.ok) return;

    // Everything the trace touches is built before the gate: the scratch is
    // reserved, the rays and the hit buffer are sized.
    CountedScratch scratch;
    scratch.Reserve(b.tree);
    CHECK(scratch.IsReservedFor(b.tree));

    const std::span<const Triangle> tris(b.tris);
    const Vector3 center = BoxCenter(b.bounds);
    const std::vector<Vector3> dirs = RelaxedFibonacciSphere(4, 2, 0x5EED0003ull);
    const CameraBasis cam = PoseCamera(center, dirs[0], BoxRadius(b.bounds) * 2.4f);
    std::vector<Ray> rays;
    BuildGridRays(cam, 0.9f, 32, rays);

    std::vector<RayHit> hits(rays.size());
    TraversalStats stats;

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
    CHECK(hitCount > 0u);

    std::printf("  rays=%zu hits=%zu boxTests=%llu alloc-failures=%d\n",
                rays.size(), hitCount,
                static_cast<unsigned long long>(stats.boxTests),
                nosp::test::GetFailureCount());
}

} // namespace

int main() {
    std::printf("nosp R-tree export verification suite\n");

    const auto start = std::chrono::steady_clock::now();

    small_inputs();
    structural_parity();
    oracle_parity();
    nary_order_counts();
    trace_no_alloc();

    const double elapsedMs =
        std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count();
    const int allocFailures = nosp::test::GetFailureCount();

    std::printf("checks=%d failures=%d alloc-failures=%d total=%.1f ms\n",
                g_checks, g_failures, allocFailures, elapsedMs);

    return (g_failures == 0 && allocFailures == 0) ? 0 : 1;
}

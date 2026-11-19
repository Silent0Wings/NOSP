// Verification suite for the tinybvh exporter (plan_per_view_structure_selection.md
// Stage 2 Item 2): `ExportTinyBvh` and `BuildCountedTinyBvh`.
//
// WHAT THIS FILE GATES
//
//   * `structural_parity` - the exported node boxes, level by level, equal the
//     native tinybvh node boxes walked through the public
//     `TinyBVHIndex::ForEachNodeAtDepth`. The leaf primitive union is every object
//     id exactly once, `ValidateCountedTree` passes, and the declared `maxDepth`
//     equals the native `MaxDepth()`.
//   * `oracle_parity` - for 16 views x 32x32 rays aimed at the bunny, the closest
//     hit from `TraverseCountedTree<true>` over the exported tree equals a
//     brute-force closest hit over every triangle: the same primitive, or the
//     same `t` within 1e-6 relative. Required for 100% of rays.
//   * `small_inputs` - one and two objects export and validate (a root leaf for
//     one object); empty input and an unbuilt index are `Uncounted` with a reason.
//   * `trace_no_alloc` - one traversal sweep of the exported tree allocates
//     nothing once the scratch is reserved.
//
// STYLE. Same as tests/spatial/test_counted_tree.cpp: a plain `CHECK` macro
// counting into `g_failures`, `main` returning non-zero when anything failed.

#include "../NoAllocTestHarness.hpp"

#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/StructureExporters.hpp"
#include "nosp/spatial/TinyBVHIndex.hpp"
#include "nosp/spatial/TraversalKernel.hpp"
#include "nosp/spatial/VendoredExporters.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <span>
#include <string>
#include <utility>
#include <vector>

using nosp::spatial::BuildCountedTinyBvh;
using nosp::spatial::ComputeTriangleBounds;
using nosp::spatial::CountedNode;
using nosp::spatial::CountedScratch;
using nosp::spatial::CountedTree;
using nosp::spatial::ExportInputs;
using nosp::spatial::ExportResult;
using nosp::spatial::ExportStatus;
using nosp::spatial::ExportTinyBvh;
using nosp::spatial::RayHit;
using nosp::spatial::TinyBVHIndex;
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

// ---------------------------------------------------------------------------
// Small deterministic helpers
// ---------------------------------------------------------------------------

[[nodiscard]] Vector3 BoxCenter(const BoundingBox& b) noexcept {
    return Vector3{ (b.min.x + b.max.x) * 0.5f,
                    (b.min.y + b.max.y) * 0.5f,
                    (b.min.z + b.max.z) * 0.5f };
}

/// Half the AABB diagonal: the bounding-sphere radius of the box.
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

/// splitmix64. Fully specified by its constants, so the view set is identical on
/// every compiler and every run. `<random>` is deliberately NOT used: the standard
/// fixes the engines but not the distributions.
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

/// Uniform unit direction from two deterministic draws (z uniform, phi uniform).
[[nodiscard]] Vector3 UniformDirection(SplitMix64& rng) noexcept {
    const float z = 2.0f * rng.NextUnit() - 1.0f;
    const float phi = 6.2831853f * rng.NextUnit();
    const float r = std::sqrt(std::max(0.0f, 1.0f - z * z));
    return Vector3{ r * std::cos(phi), z, r * std::sin(phi) };
}

/// side x side rays from eye = center + dir * distance, looking at \p center,
/// pixel centres, row-major. Every ray shares the eye.
void BuildViewRays(const Vector3& center, const Vector3& dir, float distance,
                   float fovY, int side, std::vector<Ray>& out) {
    out.clear();
    const Vector3 eye{ center.x + dir.x * distance,
                       center.y + dir.y * distance,
                       center.z + dir.z * distance };
    const Vector3 forward = Unit(Sub(center, eye));

    // A world-up that is never parallel to the view direction keeps the basis defined.
    Vector3 worldUp{ 0.0f, 1.0f, 0.0f };
    if (std::fabs(forward.y) > 0.99f) worldUp = Vector3{ 0.0f, 0.0f, 1.0f };
    const Vector3 right = Unit(Cross(forward, worldUp));
    const Vector3 up = Cross(right, forward);

    const float tanHalf = std::tan(fovY * 0.5f);
    const float invSide = 1.0f / static_cast<float>(side);
    for (int j = 0; j < side; ++j) {
        const float ndcY = 1.0f - 2.0f * (static_cast<float>(j) + 0.5f) * invSide;
        for (int i = 0; i < side; ++i) {
            const float ndcX = 2.0f * (static_cast<float>(i) + 0.5f) * invSide - 1.0f;
            const Vector3 d{
                forward.x + (right.x * ndcX + up.x * ndcY) * tanHalf,
                forward.y + (right.y * ndcX + up.y * ndcY) * tanHalf,
                forward.z + (right.z * ndcX + up.z * ndcY) * tanHalf
            };
            Ray ray{};
            ray.position = eye;
            ray.direction = Unit(d);
            out.push_back(ray);
        }
    }
}

// ---------------------------------------------------------------------------
// Node keys for the per-level structural comparison
// ---------------------------------------------------------------------------

struct NodeKey {
    std::array<float, 6> box{};
    bool leaf = false;
};

[[nodiscard]] NodeKey KeyOf(const BoundingBox& b, bool leaf) noexcept {
    NodeKey key;
    key.box = std::array<float, 6>{ b.min.x, b.min.y, b.min.z, b.max.x, b.max.y, b.max.z };
    key.leaf = leaf;
    return key;
}

[[nodiscard]] bool KeyLess(const NodeKey& a, const NodeKey& b) noexcept {
    if (a.box != b.box) {
        return std::lexicographical_compare(a.box.begin(), a.box.end(), b.box.begin(), b.box.end());
    }
    return a.leaf < b.leaf;
}

[[nodiscard]] bool KeyEqual(const NodeKey& a, const NodeKey& b) noexcept {
    return a.box == b.box && a.leaf == b.leaf;
}

/// The exported nodes that sit at \p depth (root = depth 0). A leaf above
/// \p depth is not carried down, which is exactly how ForEachNodeAtDepth behaves.
void ExportedLevel(const CountedTree& tree, std::size_t depth, std::vector<NodeKey>& out) {
    std::vector<std::uint32_t> level{ 0u };
    std::vector<std::uint32_t> next;
    for (std::size_t d = 0; d < depth; ++d) {
        next.clear();
        for (const std::uint32_t idx : level) {
            const CountedNode& node = tree.nodes[idx];
            if (node.childCount == 0) continue;
            for (std::uint32_t k = 0; k < node.childCount; ++k) {
                next.push_back(node.firstChild + k);
            }
        }
        std::swap(level, next);
    }

    out.clear();
    for (const std::uint32_t idx : level) {
        const CountedNode& node = tree.nodes[idx];
        out.push_back(KeyOf(node.box, node.childCount == 0));
    }
}

// ---------------------------------------------------------------------------
// The shared fixture: the bunny, its native tinybvh index, and its export
// ---------------------------------------------------------------------------

struct BunnyFixture {
    std::vector<Triangle> tris;
    std::vector<BoundingBox> boxes;   ///< Per-triangle AABBs, mesh order (the tinybvh input)
    BoundingBox bounds{};
    TinyBVHIndex index;
    CountedTree tree;
    bool ok = false;
};

void BuildBunnyFixture(BunnyFixture& f) {
    const nosp::render::MeshLoadResult loaded = nosp::render::LoadBunnyMesh();
    if (!loaded.ok || loaded.mesh.triangles.empty()) {
        std::fprintf(stderr,
                     "FATAL: could not load the Stanford Bunny (%s).\n"
                     "       Run scripts/setup_dependencies.ps1 to fetch it.\n",
                     nosp::render::kBunnyAssetRelativePath);
        return;
    }
    f.tris = loaded.mesh.triangles;
    f.bounds = loaded.mesh.bounds;

    if (f.tris.size() != static_cast<std::size_t>(nosp::render::kBunnyTriangleCount)) {
        std::fprintf(stderr, "FATAL: bunny has %zu triangles, expected %u.\n",
                     f.tris.size(), nosp::render::kBunnyTriangleCount);
        return;
    }

    ComputeTriangleBounds(std::span<const Triangle>(f.tris), f.boxes);
    f.index.Build(std::span<const BoundingBox>(f.boxes));

    const ExportResult exported = ExportTinyBvh(f.index, f.tree);
    if (!exported.ok()) {
        std::fprintf(stderr, "FATAL: ExportTinyBvh refused the bunny tinybvh index: %s\n",
                     exported.reason.c_str());
        return;
    }

    f.ok = true;
}

[[nodiscard]] const BunnyFixture& GetFixture() {
    static BunnyFixture fixture;
    static const bool built = (BuildBunnyFixture(fixture), true);
    (void)built;
    return fixture;
}

// ---------------------------------------------------------------------------
// 1. structural_parity
// ---------------------------------------------------------------------------

void structural_parity() {
    std::printf("[structural_parity]\n");

    const BunnyFixture& f = GetFixture();
    CHECK(f.ok);
    if (!f.ok) return;

    const std::size_t nativeMaxDepth = f.index.MaxDepth();
    CHECK(static_cast<std::size_t>(f.tree.maxDepth) == nativeMaxDepth);

    // Level-by-level: the native node boxes (from the public walk) and the
    // exported node boxes must be the same multiset at every depth.
    std::size_t nativeTotal = 0;
    std::size_t exportedTotal = 0;
    std::vector<NodeKey> native;
    std::vector<NodeKey> exported;
    for (std::size_t d = 0; d < nativeMaxDepth; ++d) {
        native.clear();
        f.index.ForEachNodeAtDepth(d, [&native](const BoundingBox& b, bool leaf) {
            native.push_back(KeyOf(b, leaf));
        });
        ExportedLevel(f.tree, d, exported);

        std::sort(native.begin(), native.end(), KeyLess);
        std::sort(exported.begin(), exported.end(), KeyLess);
        const bool sameLevel = native.size() == exported.size() &&
                               std::equal(native.begin(), native.end(), exported.begin(), KeyEqual);
        CHECK(sameLevel);

        nativeTotal += native.size();
        exportedTotal += exported.size();
    }
    CHECK(nativeTotal == f.tree.nodes.size());
    CHECK(exportedTotal == f.tree.nodes.size());

    std::string why;
    const bool valid = ValidateCountedTree(f.tree, f.boxes.size(), &why);
    CHECK(valid);
    if (!valid) {
        std::fprintf(stderr, "  validator: %s\n", why.c_str());
        return;
    }

    // Leaf primitive union: every object id exactly once.
    std::vector<std::uint32_t> prims;
    prims.reserve(f.boxes.size());
    std::size_t leafCount = 0;
    for (const CountedNode& node : f.tree.nodes) {
        if (node.childCount != 0) continue;
        ++leafCount;
        for (std::uint32_t k = 0; k < node.primCount; ++k) {
            prims.push_back(f.tree.primIndices[node.firstPrim + k]);
        }
    }
    std::sort(prims.begin(), prims.end());
    bool exactlyOnce = prims.size() == f.boxes.size();
    for (std::size_t i = 0; exactlyOnce && i < prims.size(); ++i) {
        exactlyOnce = prims[i] == static_cast<std::uint32_t>(i);
    }
    CHECK(exactlyOnce);
    CHECK(leafCount > 1u);

    std::printf("  nodes=%zu leaves=%zu maxDepth=%u objects=%zu\n",
                f.tree.nodes.size(), leafCount, f.tree.maxDepth, f.boxes.size());
}

// ---------------------------------------------------------------------------
// 2. oracle_parity
// ---------------------------------------------------------------------------

void oracle_parity() {
    std::printf("[oracle_parity]\n");

    const BunnyFixture& f = GetFixture();
    CHECK(f.ok);
    if (!f.ok) return;

    constexpr int kViews = 16;
    constexpr int kSide = 32;
    constexpr float kFovY = 0.9f; // ~51.6 degrees

    const Vector3 center = BoxCenter(f.bounds);
    const float radius = BoxRadius(f.bounds);
    // Frame the bounding sphere to ~87% of the frustum height.
    const float distance = radius / std::tan(kFovY * 0.5f) * 1.15f;

    SplitMix64 rng(0x7131B0A4C0FFEEull);

    CountedScratch scratch;
    scratch.Reserve(f.tree);
    const std::span<const Triangle> tris(f.tris);

    std::vector<Ray> rays;
    rays.reserve(static_cast<std::size_t>(kSide) * static_cast<std::size_t>(kSide));

    std::size_t total = 0;
    std::size_t hitCount = 0;
    std::size_t mismatches = 0;

    for (int view = 0; view < kViews; ++view) {
        const Vector3 dir = UniformDirection(rng);
        BuildViewRays(center, dir, distance, kFovY, kSide, rays);

        for (const Ray& ray : rays) {
            ++total;
            const RayHit kernel = TraverseCountedTree<true>(f.tree, tris, ray, scratch);

            // Brute force: every triangle, the same intersector the kernel uses.
            float bestT = -1.0f;
            std::uint32_t bestPrim = 0;
            for (std::size_t k = 0; k < f.tris.size(); ++k) {
                const float t = nosp::spatial::detail::TriIntersect(f.tris[k], ray);
                if (t >= 0.0f && (bestT < 0.0f || t < bestT)) {
                    bestT = t;
                    bestPrim = static_cast<std::uint32_t>(k);
                }
            }

            if (bestT >= 0.0f) ++hitCount;

            bool agree = false;
            if (bestT < 0.0f || kernel.t < 0.0f) {
                agree = (bestT < 0.0f) == (kernel.t < 0.0f);
            } else {
                agree = kernel.prim == bestPrim ||
                        std::fabs(kernel.t - bestT) <= 1e-6f * std::fabs(bestT);
            }
            if (!agree) ++mismatches;
        }
    }

    CHECK(total == static_cast<std::size_t>(kViews) * static_cast<std::size_t>(kSide) * static_cast<std::size_t>(kSide));
    CHECK(mismatches == 0u);
    CHECK(hitCount > total / 10u);

    std::printf("  views=%d rays=%zu hits=%zu mismatches=%zu\n",
                kViews, total, hitCount, mismatches);
}

// ---------------------------------------------------------------------------
// 3. small_inputs
// ---------------------------------------------------------------------------

void small_inputs() {
    std::printf("[small_inputs]\n");

    // One and two objects: the root may be a leaf, and the export must still be
    // a valid counted tree over exactly those objects.
    for (const std::size_t n : std::array<std::size_t, 2>{ 1u, 2u }) {
        std::vector<BoundingBox> boxes;
        boxes.reserve(n);
        for (std::size_t i = 0; i < n; ++i) {
            const float x = static_cast<float>(i) * 2.0f;
            BoundingBox b{};
            b.min = Vector3{ x, 0.0f, 0.0f };
            b.max = Vector3{ x + 1.0f, 1.0f, 1.0f };
            boxes.push_back(b);
        }

        ExportInputs in{};
        in.objectBoxes = std::span<const BoundingBox>(boxes);

        CountedTree tree;
        const ExportResult r = BuildCountedTinyBvh(in, tree);
        CHECK(r.ok());

        std::string why;
        CHECK(ValidateCountedTree(tree, n, &why));
        if (!why.empty()) std::fprintf(stderr, "  validator (n=%zu): %s\n", n, why.c_str());
        CHECK(!tree.nodes.empty());
        if (n == 1u) {
            // A single object is a root leaf: one node, primitive 0, depth 1.
            CHECK(tree.nodes.size() == 1u);
            CHECK(tree.nodes[0].childCount == 0u);
            CHECK(tree.maxDepth == 1u);
        }
    }

    // Empty input: no objects, so nothing to build. Uncounted with a reason.
    {
        ExportInputs in{};
        CountedTree tree;
        const ExportResult r = BuildCountedTinyBvh(in, tree);
        CHECK(r.status == ExportStatus::Uncounted);
        CHECK(!r.reason.empty());
        CHECK(tree.nodes.empty());
    }

    // An index that was never built is Uncounted with a reason, not a crash.
    {
        TinyBVHIndex unbuilt;
        CountedTree tree;
        const ExportResult r = ExportTinyBvh(unbuilt, tree);
        CHECK(r.status == ExportStatus::Uncounted);
        CHECK(!r.reason.empty());
        CHECK(tree.nodes.empty());
    }
}

// ---------------------------------------------------------------------------
// 4. trace_no_alloc
// ---------------------------------------------------------------------------

void trace_no_alloc() {
    std::printf("[trace_no_alloc]\n");

    const BunnyFixture& f = GetFixture();
    CHECK(f.ok);
    if (!f.ok) return;

    // Everything the trace touches is built BEFORE the gate: the scratch is
    // reserved, the ray set and the per-ray hit buffer are sized, so the gate
    // measures the query path itself and not the setup around it.
    CountedScratch scratch;
    scratch.Reserve(f.tree);
    CHECK(!scratch.stack.empty());
    CHECK(!scratch.childOrder.empty());

    constexpr int kSide = 32;
    SplitMix64 rng(0x51DEC0DEull);
    const Vector3 center = BoxCenter(f.bounds);
    const Vector3 dir = UniformDirection(rng);
    std::vector<Ray> rays;
    BuildViewRays(center, dir, BoxRadius(f.bounds) * 2.4f, 0.9f, kSide, rays);
    CHECK(rays.size() == static_cast<std::size_t>(kSide) * static_cast<std::size_t>(kSide));

    std::vector<RayHit> hits(rays.size());
    TraversalStats stats;
    const std::span<const Triangle> tris(f.tris);

    nosp::test::WarmUpAllocator();
    nosp::test::ResetAllocCounters();

    NOSP_EXPECT_NO_ALLOC({
        for (std::size_t i = 0; i < rays.size(); ++i) {
            hits[i] = TraverseCountedTree<true>(f.tree, tris, rays[i], scratch, &stats);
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

/// Every binary node carries the near-first hint (`AssignNearFirstHints`): `axis`
/// is the axis of widest child-centre separation and the first child is the low
/// side on it. Without it the kernel's sign rule visits the children in the
/// library's order whenever the ray's x is positive, whatever the split axis.
void near_first_hints(const CountedTree& tree) {
    std::printf("[near_first_hints]\n");
    const auto centre = [](const BoundingBox& b, unsigned axis) {
        return axis == 0 ? b.min.x + b.max.x : axis == 1 ? b.min.y + b.max.y : b.min.z + b.max.z;
    };
    std::size_t binary = 0, offX = 0, wrongAxis = 0, highFirst = 0;
    for (const CountedNode& node : tree.nodes) {
        if (node.childCount != 2) continue;
        ++binary;
        const BoundingBox& a = tree.nodes[node.firstChild].box;
        const BoundingBox& b = tree.nodes[node.firstChild + 1].box;
        float best = -1.0f;
        for (unsigned k = 0; k < 3; ++k) best = std::max(best, std::fabs(centre(a, k) - centre(b, k)));
        if (std::fabs(centre(a, node.axis) - centre(b, node.axis)) != best) ++wrongAxis;
        if (centre(a, node.axis) > centre(b, node.axis)) ++highFirst;
        if (node.axis != 0) ++offX;
    }
    CHECK(binary > 0u);
    CHECK(wrongAxis == 0u);
    CHECK(highFirst == 0u);
    CHECK(offX > 0u);  // the bunny has Y and Z splits; all-0 would be the old export
    std::printf("  binary=%zu offX=%zu wrongAxis=%zu highFirst=%zu\n", binary, offX, wrongAxis, highFirst);
}

int main() {
    std::printf("nosp tinybvh exporter verification suite\n");

    const auto start = std::chrono::steady_clock::now();

    structural_parity();
    oracle_parity();
    small_inputs();
    trace_no_alloc();
    near_first_hints(GetFixture().tree);

    const double elapsedMs =
        std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count();
    const int allocFailures = nosp::test::GetFailureCount();

    std::printf("checks=%d failures=%d alloc-failures=%d total=%.1f ms\n",
                g_checks, g_failures, allocFailures, elapsedMs);

    return (g_failures == 0 && allocFailures == 0) ? 0 : 1;
}

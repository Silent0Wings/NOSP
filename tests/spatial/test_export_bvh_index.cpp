// Verification suite for the madmann91/bvh counted exporter
// (plan_per_view_structure_selection.md Stage 2 Item 2).
//
// WHAT THIS FILE GATES
//
//   * `structural_parity` — the exported tree is a well-formed counted tree:
//     `ValidateCountedTree` passes, every inner box contains both children,
//     every leaf box contains its primitives' AABBs, every object id appears in
//     exactly one leaf, and the node count is 2 * leaves - 1.
//   * `oracle_parity` — for a fixed ray set, the closest hit of
//     `TraverseCountedTree<true>` on the exported tree equals a brute-force
//     closest hit over all triangles (`detail::TriIntersect`), 100% of rays.
//   * `small_inputs` — empty, one-object (root is a leaf) and two-object inputs,
//     unbuilt indices and NaN boxes are reported with the right status.
//   * `trace_no_alloc` — one traversal sweep after `CountedScratch::Reserve`
//     performs no heap allocation.
//
// The exporter reads the library's node bounds directly, so the multiset of
// native node boxes is NOT compared here: `BVHIndex`'s state is private, and the
// structural checks above are what the public API can observe.
//
// STYLE. Same as tests/spatial/test_counted_tree.cpp: a plain `CHECK` macro
// counting into `g_failures`, `main` returning non-zero when anything failed.

#include "../NoAllocTestHarness.hpp"

#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/StructureExporters.hpp"
#include "nosp/spatial/TraversalKernel.hpp"
#include "nosp/spatial/VendoredExporters.hpp"

#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <span>
#include <string>
#include <vector>

using nosp::spatial::BVHIndex;
using nosp::spatial::BuildCountedBvhIndex;
using nosp::spatial::ComputeTriangleBounds;
using nosp::spatial::CountedNode;
using nosp::spatial::CountedScratch;
using nosp::spatial::CountedTree;
using nosp::spatial::ExportBvhIndex;
using nosp::spatial::ExportInputs;
using nosp::spatial::ExportResult;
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

// ---------------------------------------------------------------------------
// Deterministic helpers
// ---------------------------------------------------------------------------

/// splitmix64: fully specified by its constants, so the view set is identical on
/// every compiler. `<random>` is deliberately not used (its distributions vary).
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

    /// Uniform float in [-1, 1).
    [[nodiscard]] float Signed() noexcept {
        const double u = static_cast<double>(Next() >> 11) * (1.0 / 9007199254740992.0);
        return static_cast<float>(2.0 * u - 1.0);
    }
};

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

/// `outer` contains `inner` componentwise (closed intervals).
[[nodiscard]] bool Contains(const BoundingBox& outer, const BoundingBox& inner) noexcept {
    return outer.min.x <= inner.min.x && outer.min.y <= inner.min.y && outer.min.z <= inner.min.z &&
           outer.max.x >= inner.max.x && outer.max.y >= inner.max.y && outer.max.z >= inner.max.z;
}

[[nodiscard]] bool SameBox(const BoundingBox& a, const BoundingBox& b) noexcept {
    return a.min.x == b.min.x && a.min.y == b.min.y && a.min.z == b.min.z &&
           a.max.x == b.max.x && a.max.y == b.max.y && a.max.z == b.max.z;
}

/// A pinhole view: eye on a sphere around the mesh, looking at its centre.
struct View {
    Vector3 eye{};
    Vector3 forward{};
    Vector3 right{};
    Vector3 up{};
};

[[nodiscard]] View MakeView(const Vector3& center, const Vector3& dir, float distance) noexcept {
    View v;
    v.eye = Vector3{ center.x + dir.x * distance,
                     center.y + dir.y * distance,
                     center.z + dir.z * distance };
    v.forward = Unit(Sub(center, v.eye));

    // A world-up that is never parallel to the view direction.
    Vector3 worldUp{ 0.0f, 1.0f, 0.0f };
    if (std::fabs(v.forward.y) > 0.99f) worldUp = Vector3{ 0.0f, 0.0f, 1.0f };
    v.right = Unit(Cross(v.forward, worldUp));
    v.up = Cross(v.right, v.forward);
    return v;
}

/// side x side pinhole rays through the view, row-major.
void BuildViewRays(const View& v, float fovY, int side, std::vector<Ray>& out) {
    out.clear();
    const float tanHalf = std::tan(fovY * 0.5f);
    const float invSide = 1.0f / static_cast<float>(side);
    for (int j = 0; j < side; ++j) {
        const float ndcY = 1.0f - 2.0f * (static_cast<float>(j) + 0.5f) * invSide;
        for (int i = 0; i < side; ++i) {
            const float ndcX = 2.0f * (static_cast<float>(i) + 0.5f) * invSide - 1.0f;
            const Vector3 d{
                v.forward.x + (v.right.x * ndcX + v.up.x * ndcY) * tanHalf,
                v.forward.y + (v.right.y * ndcX + v.up.y * ndcY) * tanHalf,
                v.forward.z + (v.right.z * ndcX + v.up.z * ndcY) * tanHalf
            };
            Ray ray{};
            ray.position = v.eye;
            ray.direction = Unit(d);
            out.push_back(ray);
        }
    }
}

/// `count` deterministic unit directions (rejection-sampled from the unit ball).
[[nodiscard]] std::vector<Vector3> FixedDirections(std::size_t count, std::uint64_t seed) {
    SplitMix64 rng(seed);
    std::vector<Vector3> dirs;
    dirs.reserve(count);
    while (dirs.size() < count) {
        const Vector3 v{ rng.Signed(), rng.Signed(), rng.Signed() };
        const float len2 = v.x * v.x + v.y * v.y + v.z * v.z;
        if (len2 < 0.01f || len2 > 1.0f) continue;
        dirs.push_back(Unit(v));
    }
    return dirs;
}

// ---------------------------------------------------------------------------
// Shared baseline: the bunny, its triangle AABBs, and its exported BVH tree
// ---------------------------------------------------------------------------

struct Baseline {
    std::vector<Triangle> tris;
    std::vector<BoundingBox> boxes;
    BoundingBox bounds{};
    CountedTree tree;
    bool ok = false;
};

/// Build the baseline once per process. A missing asset is a hard failure, the
/// same as in test_counted_tree.cpp: this suite never substitutes geometry.
[[nodiscard]] Baseline BuildBaseline() {
    Baseline b;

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
    ComputeTriangleBounds(b.tris, b.boxes);

    ExportInputs in{};
    in.triangles = std::span<const Triangle>(b.tris);
    in.objectBoxes = std::span<const BoundingBox>(b.boxes);
    const ExportResult r = BuildCountedBvhIndex(in, b.tree);
    if (!r.ok()) {
        std::fprintf(stderr, "FATAL: BuildCountedBvhIndex(bunny) uncounted: %s\n", r.reason.c_str());
        return b;
    }
    b.ok = true;
    return b;
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

void structural_parity(const Baseline& b) {
    std::printf("[structural_parity]\n");
    CHECK(b.ok);
    if (!b.ok) return;

    const CountedTree& tree = b.tree;
    const std::size_t n = b.boxes.size();

    std::string why;
    CHECK(ValidateCountedTree(tree, n, &why));
    if (!why.empty()) std::fprintf(stderr, "  validator: %s\n", why.c_str());

    CHECK(tree.maxChildren == 2u);
    CHECK(!tree.nodes.empty());

    std::size_t leaves = 0;
    std::size_t inner = 0;
    std::size_t primRefs = 0;
    std::size_t boxViolations = 0;
    for (std::size_t i = 0; i < tree.nodes.size(); ++i) {
        const CountedNode& node = tree.nodes[i];
        if (node.childCount == 0) {
            ++leaves;
            primRefs += node.primCount;
            for (std::uint32_t k = 0; k < node.primCount; ++k) {
                const std::uint32_t prim = tree.primIndices[node.firstPrim + k];
                if (!Contains(node.box, b.boxes[prim])) ++boxViolations;
            }
        } else {
            ++inner;
            CHECK(node.childCount == 2u);
            CHECK(static_cast<std::size_t>(node.firstChild) > i);
            if (static_cast<std::size_t>(node.firstChild) + 1u >= tree.nodes.size()) {
                ++boxViolations;
                continue;
            }
            const CountedNode& c0 = tree.nodes[node.firstChild];
            const CountedNode& c1 = tree.nodes[node.firstChild + 1u];
            if (!Contains(node.box, c0.box) || !Contains(node.box, c1.box)) ++boxViolations;
        }
    }
    CHECK(boxViolations == 0u);
    CHECK(leaves >= 1u);
    CHECK(inner + 1u == leaves);
    CHECK(tree.nodes.size() == 2u * leaves - 1u);

    // Every object is listed by exactly one leaf.
    CHECK(primRefs == n);
    CHECK(tree.primIndices.size() == n);
    std::vector<std::uint32_t> listed(n, 0u);
    for (const std::uint32_t prim : tree.primIndices) {
        if (prim < n) ++listed[prim];
    }
    std::size_t multiplyOrMissing = 0;
    for (const std::uint32_t c : listed) {
        if (c != 1u) ++multiplyOrMissing;
    }
    CHECK(multiplyOrMissing == 0u);

    // The root bounds the whole mesh; the root is the union of every object box.
    BoundingBox unionBox = b.boxes.front();
    for (const BoundingBox& box : b.boxes) {
        unionBox.min.x = std::fmin(unionBox.min.x, box.min.x);
        unionBox.min.y = std::fmin(unionBox.min.y, box.min.y);
        unionBox.min.z = std::fmin(unionBox.min.z, box.min.z);
        unionBox.max.x = std::fmax(unionBox.max.x, box.max.x);
        unionBox.max.y = std::fmax(unionBox.max.y, box.max.y);
        unionBox.max.z = std::fmax(unionBox.max.z, box.max.z);
    }
    CHECK(SameBox(tree.nodes[0].box, unionBox));

    std::printf("  nodes=%zu leaves=%zu inner=%zu maxDepth=%u boxViolations=%zu\n",
                tree.nodes.size(), leaves, inner, tree.maxDepth, boxViolations);
}

/// Closest hit by exhaustive search, with the same acceptance rule as the kernel
/// (t >= 0 and t <= 1e30, strictly-smaller wins).
[[nodiscard]] RayHit BruteForceClosest(std::span<const Triangle> tris, const Ray& ray) {
    RayHit best;
    for (std::size_t i = 0; i < tris.size(); ++i) {
        const float t = nosp::spatial::detail::TriIntersect(tris[i], ray);
        if (t >= 0.0f && t <= 1e30f && (best.t < 0.0f || t < best.t)) {
            best.t = t;
            best.prim = static_cast<std::uint32_t>(i);
        }
    }
    return best;
}

/// Hit/miss must agree; a hit agrees when its t matches within 1e-6 relative.
[[nodiscard]] bool ClosestAgrees(const RayHit& counted, const RayHit& oracle) noexcept {
    const bool countedHit = counted.t >= 0.0f;
    const bool oracleHit = oracle.t >= 0.0f;
    if (!countedHit || !oracleHit) return countedHit == oracleHit;
    return std::fabs(counted.t - oracle.t) <= 1e-6f * std::fabs(oracle.t);
}

void oracle_parity(const Baseline& b) {
    std::printf("[oracle_parity]\n");
    CHECK(b.ok);
    if (!b.ok) return;

    constexpr std::size_t kViews = 16;
    constexpr int kSide = 32;
    const Vector3 center = BoxCenter(b.bounds);
    const float distance = BoxRadius(b.bounds) * 2.4f;
    const std::vector<Vector3> dirs = FixedDirections(kViews, 0x0BAD5EEDull);

    CountedScratch scratch;
    scratch.Reserve(b.tree);
    const std::span<const Triangle> tris(b.tris);

    std::vector<Ray> rays;
    std::size_t total = 0;
    std::size_t agree = 0;
    std::size_t hits = 0;
    for (std::size_t v = 0; v < kViews; ++v) {
        const View view = MakeView(center, dirs[v], distance);
        BuildViewRays(view, 0.9f, kSide, rays);
        for (const Ray& ray : rays) {
            const RayHit counted = TraverseCountedTree<true>(b.tree, tris, ray, scratch);
            const RayHit oracle = BruteForceClosest(tris, ray);
            ++total;
            if (oracle.t >= 0.0f) ++hits;
            if (ClosestAgrees(counted, oracle)) ++agree;
        }
    }

    CHECK(total == kViews * static_cast<std::size_t>(kSide) * static_cast<std::size_t>(kSide));
    CHECK(hits > 0u);
    CHECK(agree == total);
    std::printf("  rays=%zu hits=%zu agree=%zu\n", total, hits, agree);
}

void small_inputs() {
    std::printf("[small_inputs]\n");

    // Empty input: Uncounted with a reason.
    {
        CountedTree tree;
        ExportInputs in{};
        const ExportResult r = BuildCountedBvhIndex(in, tree);
        CHECK(r.status == ExportStatus::Uncounted);
        CHECK(!r.reason.empty());
    }

    // Unbuilt index: Uncounted with a reason.
    {
        CountedTree tree;
        const BVHIndex unbuilt;
        const ExportResult r = ExportBvhIndex(unbuilt, tree);
        CHECK(r.status == ExportStatus::Uncounted);
        CHECK(!r.reason.empty());
    }

    // One object: the root is a leaf.
    {
        const std::vector<BoundingBox> boxes{ BoundingBox{ { 0.0f, 0.0f, 0.0f }, { 1.0f, 1.0f, 1.0f } } };
        CountedTree tree;
        ExportInputs in{};
        in.objectBoxes = std::span<const BoundingBox>(boxes);
        const ExportResult r = BuildCountedBvhIndex(in, tree);
        CHECK(r.ok());
        std::string why;
        CHECK(ValidateCountedTree(tree, boxes.size(), &why));
        CHECK(tree.nodes.size() == 1u);
        CHECK(tree.nodes[0].childCount == 0u);
        CHECK(tree.nodes[0].primCount == 1u);
        CHECK(tree.primIndices.size() == 1u && tree.primIndices[0] == 0u);
        CHECK(tree.maxDepth == 1u);
    }

    // Two objects with bucketSize 1 (a leaf holds one object): one inner node
    // and two leaves. With the default bucketSize 8 the root would stay a leaf.
    {
        const std::vector<BoundingBox> boxes{
            BoundingBox{ { 0.0f, 0.0f, 0.0f }, { 1.0f, 1.0f, 1.0f } },
            BoundingBox{ { 5.0f, 5.0f, 5.0f }, { 6.0f, 6.0f, 6.0f } }
        };
        CountedTree tree;
        ExportInputs in{};
        in.bucketSize = 1;
        in.objectBoxes = std::span<const BoundingBox>(boxes);
        const ExportResult r = BuildCountedBvhIndex(in, tree);
        CHECK(r.ok());
        std::string why;
        CHECK(ValidateCountedTree(tree, boxes.size(), &why));
        CHECK(tree.nodes.size() == 3u);
        CHECK(tree.maxDepth == 2u);
    }

    // A NaN box cannot be placed in the structure: the counted tree would not
    // bound it, so the export is refused with the count in the reason.
    {
        const float nan = std::nanf("");
        const std::vector<BoundingBox> boxes{
            BoundingBox{ { 0.0f, 0.0f, 0.0f }, { 1.0f, 1.0f, 1.0f } },
            BoundingBox{ { nan, 0.0f, 0.0f }, { 1.0f, 1.0f, 1.0f } }
        };
        CountedTree tree;
        ExportInputs in{};
        in.objectBoxes = std::span<const BoundingBox>(boxes);
        const ExportResult r = BuildCountedBvhIndex(in, tree);
        CHECK(r.status == ExportStatus::Uncounted);
        CHECK(r.reason.find("1 object") != std::string::npos);
    }
}

void trace_no_alloc(const Baseline& b) {
    std::printf("[trace_no_alloc]\n");
    CHECK(b.ok);
    if (!b.ok) return;

    // Everything the trace touches is built BEFORE the gate: the scratch is
    // reserved, the ray set and the per-ray hit buffer are sized.
    CountedScratch scratch;
    scratch.Reserve(b.tree);
    CHECK(!scratch.stack.empty());

    constexpr int kSide = 32;
    const View view = MakeView(BoxCenter(b.bounds), FixedDirections(1, 0x51DEC0DEull)[0],
                               BoxRadius(b.bounds) * 2.4f);
    std::vector<Ray> rays;
    BuildViewRays(view, 0.9f, kSide, rays);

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
    std::printf("nosp madmann91/bvh exporter verification suite\n");

    const auto start = std::chrono::steady_clock::now();

    const Baseline baseline = BuildBaseline();
    structural_parity(baseline);
    oracle_parity(baseline);
    small_inputs();
    trace_no_alloc(baseline);
    near_first_hints(baseline.tree);

    const double elapsedMs =
        std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count();
    const int allocFailures = nosp::test::GetFailureCount();

    std::printf("checks=%d failures=%d alloc-failures=%d total=%.1f ms\n",
                g_checks, g_failures, allocFailures, elapsedMs);

    return (g_failures == 0 && allocFailures == 0) ? 0 : 1;
}

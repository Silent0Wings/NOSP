// Tests for nosp::spatial::SplitConstrainedBuilder — the `builder-tests`
// acceptance item of `split-constrained-bvh-builder`. Implements the
// NORMATIVE test matrix in section 7 of
// .ignore/implementation/plan_split_constrained_bvh_builder.md, one test
// function per row, called from main():
//
//   reachability | determinism | arena-reuse | forced-root | oriented-root
//   parity-with-traversal | sah-quality | leaf-termination | budget
//   config-edge
//
// Plus ONE additional behavioral regression group beyond the normative
// matrix, called last from main():
//
//   adversarial-mutation — in-place mutation of triangle data (same data
//   pointer, same span size) must invalidate the builder's internal
//   per-primitive record cache so the rebuilt tree reflects the mutation.
//   Backlog entry `prim-rec-cache-fingerprint-robustness`, sub-task
//   `adversarial-mutation-test`; see TestAdversarialMutation for the
//   probe-defeating mutation rationale.
//
// ---------------------------------------------------------------------------
// NOTE ON TEST DATA — synthetic mesh substituting for the tracker's bunny:
// the tracker's done-when references the bunny, but mesh-asset-pipeline is
// unbuilt — there is NO mesh file anywhere in the repo to load. Like
// tests/spatial/test_mesh_splitter.cpp, this suite generates a deterministic
// SYNTHETIC mesh in-code: std::mt19937 with a FIXED seed producing 1500
// triangles whose centroids are spread uniformly through
// (-2,-1,-2)..(2,1,2) with +/-0.12 vertex offsets. The budget test sweeps
// ALL 153 candidate planes (3 axes x 51 offsets t = 0.00..1.00 step 0.02),
// matching the tracker's "153 constrained builds" done-when.
// ---------------------------------------------------------------------------
//
// Harness style copied from tests/spatial/test_mesh_splitter.cpp
// (self-contained CHECK macro, g_checks/g_failures, own main(), PASS/FAIL).
// No raylib FUNCTION calls — only the Vector3/BoundingBox/Ray PODs that
// nosp/Core.hpp pulls in via raylib.h.
//
// The brute-force parity oracle reuses nosp::spatial::detail::TriIntersect
// (exported by TraversalKernel.hpp) instead of a local Moller-Trumbore:
// that guarantees the identical epsilon predicate on both sides of the
// comparison, so any mismatch is a BVH traversal bug, never an epsilon
// drift.

#include "nosp/spatial/FlatBvhValidate.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <random>
#include <utility>
#include <vector>

using nosp::spatial::BuildArena;
using nosp::spatial::BuildConfig;
using nosp::spatial::BvhNode;
using nosp::spatial::FlatBVH;
using nosp::spatial::RayHit;
using nosp::spatial::SplitConstrainedBuilder;
using nosp::spatial::SplitPlane;
using nosp::spatial::TraceRaySet;
using nosp::spatial::TraversalStats;
using nosp::spatial::Triangle;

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

// --- test constants --------------------------------------------------------
constexpr int kTriCount        = 1500;   // synthetic "bunny" triangle count
constexpr unsigned kMeshSeed   = 1337u;  // fixed seed => byte-identical regeneration
constexpr int kOffsetCount     = 51;     // t = 0.00 .. 1.00 step 0.02
constexpr int kCandidateCount  = 3 * kOffsetCount; // 153 candidates (3 axes x 51)
constexpr int kReachSeeds      = 20;     // reachability: 20 fixed seeds
constexpr int kParityRays      = 10000;  // parity-with-traversal ray count
constexpr int kSahRays         = 2000;   // sah-quality measurement rays
constexpr int kClusterTris     = 300;    // per cluster in the two-cluster mesh
constexpr int kIdenticalTris   = 600;    // all-identical-centroid degenerate mesh
constexpr double kBudgetMs     = 350.0;  // smoke reference only: printed, never asserted (see TestBudget)
constexpr int kMutTriCount     = 201;    // adversarial-mutation mesh size (odd: n/4=50, n/2=100, 3n/4=150)

// --- small local math (tests must not call raylib/raymath functions) -------
/// Triangle centroid c = (v0 + v1 + v2) / 3 — same formula as
/// MeshSplitter.cpp's Centroid() (plan arch section 3.2).
Vector3 Centroid(const Triangle& t) {
    Vector3 c;
    c.x = (t.v0.x + t.v1.x + t.v2.x) / 3.0f;
    c.y = (t.v0.y + t.v1.y + t.v2.y) / 3.0f;
    c.z = (t.v0.z + t.v1.z + t.v2.z) / 3.0f;
    return c;
}

/// The box the synthetic centroids fill: candidate planes are computed on it.
BoundingBox GeneratorBox() {
    BoundingBox b;
    b.min = { -2.0f, -1.0f, -2.0f };
    b.max = {  2.0f,  1.0f,  2.0f };
    return b;
}

/// Tight AABB over every vertex — the "mesh box".
BoundingBox MeshBounds(const std::vector<Triangle>& tris) {
    BoundingBox b;
    b.min = {  1e30f,  1e30f,  1e30f };
    b.max = { -1e30f, -1e30f, -1e30f };
    for (const Triangle& t : tris) {
        const Vector3 vs[3] = { t.v0, t.v1, t.v2 };
        for (const Vector3& v : vs) {
            if (v.x < b.min.x) b.min.x = v.x;
            if (v.y < b.min.y) b.min.y = v.y;
            if (v.z < b.min.z) b.min.z = v.z;
            if (v.x > b.max.x) b.max.x = v.x;
            if (v.y > b.max.y) b.max.y = v.y;
            if (v.z > b.max.z) b.max.z = v.z;
        }
    }
    return b;
}

/// t for offset index k in [0, 50]: k * 0.02, with the last sample pinned to
/// exactly 1.0f (0.02f is not exactly representable — pin the edge case).
float CandidateT(int k) {
    return (k == kOffsetCount - 1) ? 1.0f : static_cast<float>(k) * 0.02f;
}

/// Deterministic synthetic mesh — the bunny stand-in described at the top of
/// this file. Same seed => byte-identical regeneration, so two calls are
/// independent-but-equal inputs for the determinism test.
std::vector<Triangle> MakeSyntheticMesh(unsigned seed) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> px(-2.0f, 2.0f);
    std::uniform_real_distribution<float> py(-1.0f, 1.0f);
    std::uniform_real_distribution<float> pz(-2.0f, 2.0f);
    std::uniform_real_distribution<float> off(-0.12f, 0.12f);

    std::vector<Triangle> tris;
    tris.reserve(static_cast<std::size_t>(kTriCount));
    for (int i = 0; i < kTriCount; ++i) {
        const Vector3 c{ px(rng), py(rng), pz(rng) }; // centroid in the box
        Triangle t;
        t.v0 = { c.x + off(rng), c.y + off(rng), c.z + off(rng) };
        t.v1 = { c.x + off(rng), c.y + off(rng), c.z + off(rng) };
        t.v2 = { c.x + off(rng), c.y + off(rng), c.z + off(rng) };
        tris.push_back(t);
    }
    return tris;
}

/// Two-cluster synthetic mesh for the sah-quality row: 300 triangles in a
/// TIGHT cluster centred near x = -6 and 300 near x = +6, vertex offsets
/// +/-0.06. The bimodal X distribution makes an edge-forced root split
/// (t = 0.01 / t = 0.99) provably worse than SAH's natural between-cluster
/// split — see TestSahQuality for the cost rationale.
std::vector<Triangle> MakeClusterMesh(unsigned seed) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> c(-0.6f, 0.6f);   // tight cluster box
    std::uniform_real_distribution<float> off(-0.06f, 0.06f);

    std::vector<Triangle> tris;
    tris.reserve(static_cast<std::size_t>(2 * kClusterTris));
    for (int i = 0; i < 2 * kClusterTris; ++i) {
        const float cx = (i < kClusterTris) ? -6.0f : 6.0f;
        const Vector3 ctr{ cx + c(rng), c(rng), c(rng) };
        Triangle t;
        t.v0 = { ctr.x + off(rng), ctr.y + off(rng), ctr.z + off(rng) };
        t.v1 = { ctr.x + off(rng), ctr.y + off(rng), ctr.z + off(rng) };
        t.v2 = { ctr.x + off(rng), ctr.y + off(rng), ctr.z + off(rng) };
        tris.push_back(t);
    }
    return tris;
}

/// 600 byte-identical triangles: every centroid is the SAME point, so no
/// centroid binning can find a valid boundary (plan section 8 risk row —
/// "infinite recursion when SAH keeps splitting the same set").
std::vector<Triangle> MakeIdenticalMesh() {
    Triangle proto;
    proto.v0 = { 0.25f, -0.5f, 0.25f };
    proto.v1 = { 0.75f, -0.5f, 0.25f };
    proto.v2 = { 0.50f, -0.5f, 0.75f };
    return std::vector<Triangle>(static_cast<std::size_t>(kIdenticalTris), proto);
}

/// Adversarial-mutation mesh (backlog `prim-rec-cache-fingerprint-robustness`):
/// 201 triangles whose vertices are finite and stay inside [-10, 10]
/// (centroids in [-9, 9], vertex offsets +/-0.5 -> every |vertex| <= 9.5).
/// The ODD count 201 is chosen to pin the builder's per-primitive record
/// cache probe indices exactly: n/4 = 50, n/2 = 100, 3n/4 = 150, and the
/// strided-probe stride 1 + n/64 = 4. Same fixed seed => byte-identical
/// regeneration, like every other generator in this file.
std::vector<Triangle> MakeMutationMesh() {
    std::mt19937 rng(kMeshSeed);
    std::uniform_real_distribution<float> p(-9.0f, 9.0f);
    std::uniform_real_distribution<float> off(-0.5f, 0.5f);

    std::vector<Triangle> tris;
    tris.reserve(static_cast<std::size_t>(kMutTriCount));
    for (int i = 0; i < kMutTriCount; ++i) {
        const Vector3 c{ p(rng), p(rng), p(rng) }; // centroid in [-9, 9]^3
        Triangle t;
        t.v0 = { c.x + off(rng), c.y + off(rng), c.z + off(rng) };
        t.v1 = { c.x + off(rng), c.y + off(rng), c.z + off(rng) };
        t.v2 = { c.x + off(rng), c.y + off(rng), c.z + off(rng) };
        tris.push_back(t);
    }
    return tris;
}

/// Mirrors tests/spatial/test_traversal_kernel.cpp's MakeRay exactly: raylib
/// rays carry a normalized direction.
Ray MakeRay(float ox, float oy, float oz, float dx, float dy, float dz) {
    Ray r{};
    r.position = { ox, oy, oz };
    const float len = std::sqrt(dx * dx + dy * dy + dz * dz);
    r.direction = { dx / len, dy / len, dz / len };
    return r;
}

/// Brute-force closest hit: the parity oracle. Reuses
/// nosp::spatial::detail::TriIntersect — the SAME epsilon predicate the
/// kernel uses — with the identical tie rule (first strictly-closest wins).
RayHit BruteForce(const std::vector<Triangle>& tris, const Ray& ray) {
    RayHit best;
    for (std::size_t i = 0; i < tris.size(); ++i) {
        const float t = nosp::spatial::detail::TriIntersect(tris[i], ray);
        if (t >= 0.0f && (best.t < 0.0f || t < best.t)) {
            best.t = t;
            best.prim = static_cast<std::uint32_t>(i);
            best.triTests++;
        }
    }
    return best;
}

// --- FlatBVH walkers -------------------------------------------------------

/// Collect every primitive id in the preorder subtree rooted at \p start.
/// Bounds-checked and iteration-capped: a malformed tree (child pointer out
/// of range, cycle) terminates instead of hanging the suite.
void GatherSubtree(const FlatBVH& bvh, std::uint32_t start,
                   std::vector<std::uint32_t>& out) {
    std::vector<std::uint32_t> stack;
    stack.push_back(start);
    std::size_t guard = 0;
    while (!stack.empty() && guard < 1000000u) {
        ++guard;
        const std::uint32_t idx = stack.back();
        stack.pop_back();
        if (idx >= bvh.nodes.size()) continue; // malformed child pointer
        const BvhNode& node = bvh.nodes[idx];
        if (node.count > 0) {
            for (std::uint32_t k = 0; k < node.count; ++k) {
                const std::uint64_t p =
                    static_cast<std::uint64_t>(node.leftOrFirst) + k;
                if (p < bvh.primIndices.size()) {
                    out.push_back(bvh.primIndices[static_cast<std::size_t>(p)]);
                }
            }
        } else {
            stack.push_back(node.leftOrFirst);
            stack.push_back(node.leftOrFirst + 1u);
        }
    }
}

/// Tree depth with the ROOT counted at depth 0 (plan section 5.1: a node is
/// a leaf when "depth >= maxDepth", i.e. the root starts at depth 0).
int TreeDepth(const FlatBVH& bvh) {
    if (bvh.nodes.empty()) return 0;
    std::vector<std::pair<std::uint32_t, int>> stack;
    stack.push_back({ 0u, 0 });
    int maxDepth = 0;
    std::size_t guard = 0;
    while (!stack.empty() && guard < 1000000u) {
        ++guard;
        const std::uint32_t idx = stack.back().first;
        const int depth = stack.back().second;
        stack.pop_back();
        if (idx >= bvh.nodes.size()) continue;
        if (depth > maxDepth) maxDepth = depth;
        const BvhNode& node = bvh.nodes[idx];
        if (node.count == 0) {
            stack.push_back({ node.leftOrFirst, depth + 1 });
            stack.push_back({ node.leftOrFirst + 1u, depth + 1 });
        }
    }
    return maxDepth;
}

/// R7 / row "reachability", upgraded to the shared layout contract
/// (backlog `flatbvh-layout-contract-validator`): every node reachable exactly
/// once from the root, internal children in-bounds and sibling-adjacent
/// (right at leftOrFirst + 1), leaf ranges partitioning primIndices, and each
/// input triangle index exactly once. Delegates to nosp::spatial's
/// CheckFlatBVHLayout; fails loudly (once per build, with the first violation
/// and the build tag) instead of spamming one line per missing index.
void VerifyReachability(const FlatBVH& bvh, std::size_t n, const char* tag) {
    CHECK(!bvh.nodes.empty());
    const nosp::spatial::FlatBvhLayoutError err =
        nosp::spatial::CheckFlatBVHLayout(bvh, static_cast<std::uint32_t>(n));
    CHECK(err == nosp::spatial::FlatBvhLayoutError::None);
    if (err != nosp::spatial::FlatBvhLayoutError::None) {
        std::fprintf(stderr, "  (layout contract failed in %s build: %s)\n", tag,
                     nosp::spatial::FlatBvhLayoutErrorName(err));
    }
}

/// Every node box has finite coordinates (row "config-edge": no NaN may leak
/// into the tree when Ct/Ci are zeroed).
bool AllBoxesFinite(const FlatBVH& bvh) {
    for (const BvhNode& node : bvh.nodes) {
        if (!std::isfinite(node.box.min.x) || !std::isfinite(node.box.min.y) ||
            !std::isfinite(node.box.min.z) || !std::isfinite(node.box.max.x) ||
            !std::isfinite(node.box.max.y) || !std::isfinite(node.box.max.z)) {
            return false;
        }
    }
    return true;
}

/// Snapshot of a build result. The header documents the returned FlatBVH as
/// "a view into arena ... valid until the next Build* call", so every test
/// copies nodes/primIndices out BEFORE touching the same arena again — this
/// is safe whether the implementation returns deep copies or not.
struct Snap {
    std::vector<BvhNode> nodes;
    std::vector<std::uint32_t> idx;
};

Snap Take(const FlatBVH& b) {
    Snap s;
    s.nodes = b.nodes;
    s.idx = b.primIndices;
    return s;
}

/// Row "determinism": memcmp-equal nodes AND indices (R6: bit-identical).
void SameOutput(const Snap& a, const Snap& b) {
    CHECK(a.nodes.size() == b.nodes.size());
    if (a.nodes.size() == b.nodes.size()) {
        CHECK(a.nodes.empty() ||
              std::memcmp(a.nodes.data(), b.nodes.data(),
                          a.nodes.size() * sizeof(BvhNode)) == 0);
    }
    CHECK(a.idx.size() == b.idx.size());
    if (a.idx.size() == b.idx.size()) {
        CHECK(a.idx.empty() ||
              std::memcmp(a.idx.data(), b.idx.data(),
                          a.idx.size() * sizeof(std::uint32_t)) == 0);
    }
}

/// The complement of SameOutput for "must DIFFER" assertions: true iff both
/// node arrays AND both index arrays are bit-identical. Pure predicate — the
/// caller CHECKs the verdict so the expected-difference pin stays visible.
bool SnapEqual(const Snap& a, const Snap& b) {
    return a.nodes.size() == b.nodes.size() && a.idx.size() == b.idx.size() &&
           (a.nodes.empty() ||
            std::memcmp(a.nodes.data(), b.nodes.data(),
                        a.nodes.size() * sizeof(BvhNode)) == 0) &&
           (a.idx.empty() ||
            std::memcmp(a.idx.data(), b.idx.data(),
                        a.idx.size() * sizeof(std::uint32_t)) == 0);
}

// ---------------------------------------------------------------------------
// 1. reachability (plan section 7, row "reachability" / requirement R7):
//    for 20 fixed seeds AND both entry points, every input triangle index
//    appears EXACTLY ONCE across leaf ranges.
// ---------------------------------------------------------------------------
void TestReachability() {
    int builds = 0;
    for (int s = 0; s < kReachSeeds; ++s) {
        const std::vector<Triangle> tris =
            MakeSyntheticMesh(kMeshSeed + static_cast<unsigned>(s));
        const std::size_t n = tris.size();
        CHECK(n == static_cast<std::size_t>(kTriCount));

        BuildConfig cfg;
        BuildArena arena;

        // Entry point 1: unconstrained binned SAH.
        const FlatBVH def = SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, arena);
        VerifyReachability(def, n, "BuildDefaultSAH");
        ++builds;

        // Entry point 2: forced root. Vary axis and offset across seeds; all
        // offsets are interior (0.15 .. 0.78), and even an empty-side
        // fallback leaf would still have to satisfy R7.
        const int axis = s % 3;
        const float t = 0.15f + 0.07f * static_cast<float>(s % 10);
        const SplitPlane plane = SplitPlane::AxisAligned(axis, GeneratorBox(), t);
        const FlatBVH forced = SplitConstrainedBuilder::BuildWithSplit(tris, plane, cfg, arena);
        VerifyReachability(forced, n, "BuildWithSplit");
        ++builds;
    }
    CHECK(builds == 2 * kReachSeeds);
    std::printf("reachability: %d builds (20 seeds x both entry points) each "
                "cover every triangle exactly once\n", builds);
}

// ---------------------------------------------------------------------------
// 2. determinism (plan section 7, row "determinism" / requirement R6):
//    (a) two fresh-arena builds of the same mesh -> memcmp nodes AND indices;
//    (b) arena-reuse path: build A, Reset(), build B (same inputs) ->
//    identical to a fresh-arena build C.
// ---------------------------------------------------------------------------
void TestDeterminism() {
    const std::vector<Triangle> tris = MakeSyntheticMesh(kMeshSeed);
    BuildConfig cfg;
    std::size_t refNodes = 0; // node count of the first fresh-arena build, for logging
    const SplitPlane plane =
        SplitPlane::AxisAligned(0, MeshBounds(tris), 0.4f);

    // (a) BuildDefaultSAH: fresh arena each time.
    {
        BuildArena arenaA;
        BuildArena arenaB;
        const Snap sa = Take(SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, arenaA));
        const Snap sb = Take(SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, arenaB));
        CHECK(sa.nodes.size() > 1); // non-vacuous: a real tree, not empty output
        refNodes = sa.nodes.size();
        SameOutput(sa, sb);
    }

    // (a) BuildWithSplit: fresh arena each time.
    {
        BuildArena arenaA;
        BuildArena arenaB;
        const Snap sa = Take(SplitConstrainedBuilder::BuildWithSplit(tris, plane, cfg, arenaA));
        const Snap sb = Take(SplitConstrainedBuilder::BuildWithSplit(tris, plane, cfg, arenaB));
        CHECK(sa.nodes.size() > 1);
        SameOutput(sa, sb);
    }

    // (b) arena-reuse path, BuildDefaultSAH: A, Reset(), B vs fresh C.
    {
        BuildArena reused;
        const Snap sa = Take(SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, reused));
        reused.Reset();
        const Snap sb = Take(SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, reused));
        BuildArena fresh;
        const Snap sc = Take(SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, fresh));
        CHECK(sb.nodes.size() > 1);
        SameOutput(sa, sb); // same inputs => identical across the Reset
        SameOutput(sb, sc); // reused arena == fresh arena (R3 + R6)
    }

    // (b) arena-reuse path, BuildWithSplit: A, Reset(), B vs fresh C.
    {
        BuildArena reused;
        const Snap sa = Take(SplitConstrainedBuilder::BuildWithSplit(tris, plane, cfg, reused));
        reused.Reset();
        const Snap sb = Take(SplitConstrainedBuilder::BuildWithSplit(tris, plane, cfg, reused));
        BuildArena fresh;
        const Snap sc = Take(SplitConstrainedBuilder::BuildWithSplit(tris, plane, cfg, fresh));
        CHECK(sb.nodes.size() > 1);
        SameOutput(sa, sb);
        SameOutput(sb, sc);
    }

    std::printf("determinism: fresh-arena + arena-reuse builds bit-identical "
                "for both entry points (%zu nodes in reference build)\n",
                refNodes);
}

// ---------------------------------------------------------------------------
// 3. arena-reuse (plan section 7, row "arena-reuse" / requirement R3):
//    warm the arena with one build, record capacities, run 10 more builds,
//    assert capacities UNCHANGED — Reserve is monotonic and Build* clears
//    without freeing.
// ---------------------------------------------------------------------------
void TestArenaReuse() {
    const std::vector<Triangle> tris = MakeSyntheticMesh(kMeshSeed);
    BuildConfig cfg;
    BuildArena arena;

    // Warm-up build (allocates the buffers via Reserve at Build* entry).
    const FlatBVH warm = SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, arena);
    CHECK(!warm.nodes.empty());
    VerifyReachability(warm, tris.size(), "arena-warm");

    const std::size_t capNodes = arena.nodes.capacity();
    const std::size_t capIdx = arena.indices.capacity();
    const std::size_t capOrder = arena.centroidsOrder.capacity();
    const std::size_t capCent = arena.centroids.capacity();
    // nodes/indices must be warmed; centroidsOrder/centroids capacities are
    // only compared for equality below (an implementation may legitimately
    // leave an unused scratch buffer at capacity 0 — R3 forbids GROWTH, not
    // a cold buffer).
    CHECK(capNodes > 0);
    CHECK(capIdx > 0);

    // Reserve is idempotent/monotonic: a smaller request must not shrink.
    arena.Reserve(1);
    CHECK(arena.nodes.capacity() == capNodes);
    CHECK(arena.indices.capacity() == capIdx);
    CHECK(arena.centroidsOrder.capacity() == capOrder);
    CHECK(arena.centroids.capacity() == capCent);

    // 10 more builds on the same arena, alternating entry points and planes.
    for (int i = 0; i < 10; ++i) {
        const int axis = i % 3;
        const float t = 0.30f + 0.05f * static_cast<float>(i % 5);
        const SplitPlane plane = SplitPlane::AxisAligned(axis, GeneratorBox(), t);
        const FlatBVH bvh = (i % 2 == 0)
            ? SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, arena)
            : SplitConstrainedBuilder::BuildWithSplit(tris, plane, cfg, arena);
        CHECK(!bvh.nodes.empty());
        // "reserved once": capacity stays after warm-up (clear-without-free).
        CHECK(arena.nodes.capacity() == capNodes &&
              arena.indices.capacity() == capIdx &&
              arena.centroidsOrder.capacity() == capOrder &&
              arena.centroids.capacity() == capCent);
    }

    std::printf("arena-reuse: 10 builds kept capacities (nodes=%zu idx=%zu "
                "order=%zu centroids=%zu)\n",
                capNodes, capIdx, capOrder, capCent);
}

// ---------------------------------------------------------------------------
// 4. forced-root (plan section 7, row "forced-root" / requirement R2):
//    axis-aligned plane at t = 0.4 of the mesh box. Walk the root's left
//    subtree leaf ranges -> every primitive centroid on the LOWER side
//    (SignedDistance <= 1e-5 for the +X normal); right subtree -> >= -1e-5. Root exists, count == 0, children adjacent
//    (nodes[leftOrFirst], nodes[leftOrFirst + 1]) and in bounds.
// ---------------------------------------------------------------------------
void TestForcedRoot() {
    const std::vector<Triangle> tris = MakeSyntheticMesh(kMeshSeed);
    const std::size_t n = tris.size();
    const BoundingBox box = MeshBounds(tris); // "the mesh box"
    const SplitPlane plane = SplitPlane::AxisAligned(0, box, 0.4f);

    BuildConfig cfg;
    BuildArena arena;
    const FlatBVH bvh = SplitConstrainedBuilder::BuildWithSplit(tris, plane, cfg, arena);

    // Root node exists and is internal (t = 0.4 is interior, both sides
    // non-empty => the degenerate-leaf fallback must NOT trigger).
    CHECK(!bvh.nodes.empty());
    if (bvh.nodes.empty()) return;
    const BvhNode& root = bvh.nodes[0];
    CHECK(root.count == 0);

    // Children adjacent: left at leftOrFirst, right at leftOrFirst + 1.
    const std::uint32_t leftChild = root.leftOrFirst;
    CHECK(leftChild >= 1u);
    CHECK(leftChild + 1u < bvh.nodes.size());

    std::vector<std::uint32_t> leftPrims;
    std::vector<std::uint32_t> rightPrims;
    GatherSubtree(bvh, leftChild, leftPrims);
    GatherSubtree(bvh, leftChild + 1u, rightPrims);
    CHECK(!leftPrims.empty());
    CHECK(!rightPrims.empty());

    // The two children are THE children: their subtrees together contain
    // every primitive exactly once.
    std::vector<int> seen(n, 0);
    for (std::uint32_t p : leftPrims)  if (p < n) ++seen[p];
    for (std::uint32_t p : rightPrims) if (p < n) ++seen[p];
    bool coversAll = (leftPrims.size() + rightPrims.size() == n);
    for (std::size_t i = 0; i < n; ++i) {
        if (seen[i] != 1) { coversAll = false; break; }
    }
    CHECK(coversAll);

    // Side check on CENTROIDS: MeshSplitter::ClassifyTriangles partitions by
    // centroid SignedDistance; the builder then places the side that is LOWER
    // along the ordering axis in the left slot (see below).
    int leftBad = 0;
    int rightBad = 0;
    // forced-root-child-order: the LEFT slot holds the LOWER side along the
    // root's ordering axis (the kernel's near-first contract). For a normal
    // pointing toward +axis that is the h < 0 side.
    for (std::uint32_t p : leftPrims) {
        if (p >= n || plane.SignedDistance(Centroid(tris[p])) > 1e-5f) ++leftBad;
    }
    for (std::uint32_t p : rightPrims) {
        if (p >= n || plane.SignedDistance(Centroid(tris[p])) < -1e-5f) ++rightBad;
    }
    CHECK(root.axis == 0); // dominant normal axis (ties -> lowest), never the old sentinel 3
    CHECK(leftBad == 0);
    CHECK(rightBad == 0);

    VerifyReachability(bvh, n, "forced-root");
    std::printf("forced-root: t=0.40 X-plane, left=%zu right=%zu primitives, "
                "side-check violations L=%d R=%d\n",
                leftPrims.size(), rightPrims.size(), leftBad, rightBad);
}

// ---------------------------------------------------------------------------
// 5. oriented-root (plan section 7, row "oriented-root" / requirement R4):
//    diagonal SplitPlane::Oriented(n = (1,1,1)/sqrt(3), d = 0.5): same
//    centroid side-check, successful build, reachability.
//
//    HEADER-CONTRACT AMBIGUITY, DOCUMENTED: plan section 7's row says
//    "children still axis-aligned (BvhNode.axis <= 3)" and plan section 5.1
//    informally states the oriented root stores axis = 3 as a sentinel — but
//    SplitConstrainedBuilder.hpp / BvhNode NEVER specify an axis value for an
//    oriented root (BvhNode.axis is documented only as "Split axis (0/1/2),
//    hint for child ordering", and the traversal kernel masks with
//    'axis & 3u', so any stored value is legal). Per the task we therefore
//    do NOT pin or range-check the axis field here; we assert only the
//    side-check, a successful build, and reachability.
// ---------------------------------------------------------------------------
void TestOrientedRoot() {
    const std::vector<Triangle> tris = MakeSyntheticMesh(kMeshSeed);
    const std::size_t n = tris.size();
    const float inv = 1.0f / std::sqrt(3.0f);
    const Vector3 nrm{ inv, inv, inv }; // unit diagonal normal
    const SplitPlane plane = SplitPlane::Oriented(nrm, 0.5f);

    BuildConfig cfg;
    BuildArena arena;
    const FlatBVH bvh = SplitConstrainedBuilder::BuildWithSplit(tris, plane, cfg, arena);

    CHECK(!bvh.nodes.empty()); // successful build
    if (bvh.nodes.empty()) return;
    const BvhNode& root = bvh.nodes[0];
    CHECK(root.count == 0);    // interior plane: both sides non-empty

    const std::uint32_t leftChild = root.leftOrFirst;
    CHECK(leftChild >= 1u);
    CHECK(leftChild + 1u < bvh.nodes.size());

    std::vector<std::uint32_t> leftPrims;
    std::vector<std::uint32_t> rightPrims;
    GatherSubtree(bvh, leftChild, leftPrims);
    GatherSubtree(bvh, leftChild + 1u, rightPrims);
    CHECK(!leftPrims.empty());
    CHECK(!rightPrims.empty());

    std::vector<int> seen(n, 0);
    for (std::uint32_t p : leftPrims)  if (p < n) ++seen[p];
    for (std::uint32_t p : rightPrims) if (p < n) ++seen[p];
    bool coversAll = (leftPrims.size() + rightPrims.size() == n);
    for (std::size_t i = 0; i < n; ++i) {
        if (seen[i] != 1) { coversAll = false; break; }
    }
    CHECK(coversAll);

    // Same side-check as TestForcedRoot, against the DIAGONAL plane.
    int leftBad = 0;
    int rightBad = 0;
    // forced-root-child-order: the LEFT slot holds the LOWER side along the
    // root's ordering axis (the kernel's near-first contract). For a normal
    // pointing toward +axis that is the h < 0 side.
    for (std::uint32_t p : leftPrims) {
        if (p >= n || plane.SignedDistance(Centroid(tris[p])) > 1e-5f) ++leftBad;
    }
    for (std::uint32_t p : rightPrims) {
        if (p >= n || plane.SignedDistance(Centroid(tris[p])) < -1e-5f) ++rightBad;
    }
    CHECK(root.axis == 0); // dominant normal axis (ties -> lowest), never the old sentinel 3
    CHECK(leftBad == 0);
    CHECK(rightBad == 0);

    VerifyReachability(bvh, n, "oriented-root");
    std::printf("oriented-root: n=(1,1,1)/sqrt(3) d=0.50, left=%zu right=%zu "
                "prims, side-check violations L=%d R=%d (axis field pinned "
                "to the dominant normal axis: forced-root-child-order)\n",
                leftPrims.size(), rightPrims.size(), leftBad, rightBad);
}

// ---------------------------------------------------------------------------
// 6. parity-with-traversal (plan section 7, row "parity-with-traversal" /
//    requirements R5 + acceptance "10k-ray parity = 100%"): both entry points
//    feed TraceRaySet; every ray's closest hit must equal brute force
//    (same prim, t within 1e-5) OR both miss. The ray set is generated ONCE
//    (same seed => identical rays in both passes) and the brute-force oracle
//    is computed once and reused, so the two passes differ only in the tree.
// ---------------------------------------------------------------------------
void TestTraversalParity() {
    const std::vector<Triangle> tris = MakeSyntheticMesh(kMeshSeed);
    BuildConfig cfg;
    const SplitPlane plane =
        SplitPlane::AxisAligned(0, MeshBounds(tris), 0.5f);

    // Seeded ray set — mirrors test_traversal_kernel.cpp's generator exactly.
    std::mt19937 rng(42);
    std::uniform_real_distribution<float> dist(-8.0f, 8.0f);
    std::vector<Ray> rays;
    rays.reserve(static_cast<std::size_t>(kParityRays));
    for (int i = 0; i < kParityRays; ++i) {
        rays.push_back(MakeRay(dist(rng), dist(rng), 5.0f,
                               dist(rng), dist(rng), -5.0f));
    }

    // Brute-force oracle, computed once, shared by both passes.
    std::vector<RayHit> ref(rays.size());
    int refHits = 0;
    for (std::size_t i = 0; i < rays.size(); ++i) {
        ref[i] = BruteForce(tris, rays[i]);
        if (ref[i].t >= 0.0f) ++refHits;
    }
    CHECK(refHits > 50); // sanity: the synthetic mesh is actually hittable

    for (int pass = 0; pass < 2; ++pass) {
        BuildArena arena;
        const FlatBVH bvh = (pass == 0)
            ? SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, arena)
            : SplitConstrainedBuilder::BuildWithSplit(tris, plane, cfg, arena);
        CHECK(!bvh.nodes.empty());

        std::vector<RayHit> got(rays.size());
        const TraversalStats st = TraceRaySet(bvh, tris, rays, got);
        CHECK(st.maxDepth <= nosp::spatial::kMaxStackDepth);

        int bothHit = 0, bothMiss = 0, mismatches = 0;
        for (std::size_t i = 0; i < rays.size(); ++i) {
            const RayHit& r = ref[i];
            const RayHit& g = got[i];
            if (r.t < 0.0f && g.t < 0.0f) {
                ++bothMiss;
            } else if (r.t >= 0.0f && g.t >= 0.0f && r.prim == g.prim &&
                       std::fabs(r.t - g.t) <= 1e-5f) {
                ++bothHit;
            } else {
                ++mismatches;
                if (mismatches <= 5) {
                    std::fprintf(stderr,
                                 "parity mismatch (%s) ray %zu: "
                                 "ref(t=%g prim=%u) got(t=%g prim=%u)\n",
                                 pass == 0 ? "BuildDefaultSAH" : "BuildWithSplit",
                                 i, double(r.t), r.prim, double(g.t), g.prim);
                }
            }
        }
        std::printf("parity [%s]: %d hits, %d misses, %d mismatches "
                    "(boxTests=%llu triTests=%llu)\n",
                    pass == 0 ? "BuildDefaultSAH" : "BuildWithSplit",
                    bothHit, bothMiss, mismatches,
                    static_cast<unsigned long long>(st.boxTests),
                    static_cast<unsigned long long>(st.triTests));
        CHECK(mismatches == 0); // 100% parity required
        CHECK(bothHit + bothMiss == kParityRays);
        CHECK(bothHit > 50);
    }
    std::printf("parity: 100%% brute-force parity over %d rays for BOTH "
                "entry points (oracle = detail::TriIntersect)\n", kParityRays);
}

// ---------------------------------------------------------------------------
// 7. sah-quality (plan section 7, row "sah-quality"): proxy for the tracker's
//    "SAH <= median on bunny" done-when — there is no bunny and a forced
//    MEDIAN split on the worst axis is not expressible through BuildWithSplit
//    (the API forces an arbitrary candidate plane, not a computed median), so
//    the defensible proxy is: on a two-cluster mesh whose optimal root split
//    lies in the GAP between clusters, BuildDefaultSAH's measured traversal
//    cost (boxTests*Ct + triTests*Ci via TraceRaySet, the instrument the
//    tracker's ground-truth sweep uses) must beat BOTH pathological EDGE
//    splits the candidate set includes, t = 0.01 and t = 0.99. An edge split
//    severs the far edge of one cluster, so every ray pays at least one extra
//    box test and the severed sliver's subtree is traversed through a
//    near-full-scene box — strictly more cost than SAH's between-cluster
//    root. This is the same "only the root split varies, same instrument"
//    discipline as the tracker's candidate sweep.
// ---------------------------------------------------------------------------
void TestSahQuality() {
    const std::vector<Triangle> tris = MakeClusterMesh(2024u);
    const std::size_t n = tris.size();
    CHECK(n == static_cast<std::size_t>(2 * kClusterTris));

    // Measurement rays: seeded, alternating between the two clusters so BOTH
    // clusters are actually penetrated — miss-only rays would stop at the
    // root box and carry no signal about tree quality.
    std::mt19937 rng(777u);
    std::uniform_real_distribution<float> org(-2.0f, 2.0f);   // origin jitter
    std::uniform_real_distribution<float> tgt(-0.75f, 0.75f); // aim inside cluster
    std::vector<Ray> rays;
    rays.reserve(static_cast<std::size_t>(kSahRays));
    for (int i = 0; i < kSahRays; ++i) {
        const float cx = (i % 2 == 0) ? -6.0f : 6.0f;
        const float ox = cx + org(rng);
        const float oy = org(rng);
        const float oz = 8.0f;
        const float tx = cx + tgt(rng);
        const float ty = tgt(rng);
        const float tz = -1.0f;
        rays.push_back(MakeRay(ox, oy, oz, tx - ox, ty - oy, tz - oz));
    }

    BuildConfig cfg; // default Ct = 1.0, Ci = 1.2 (spec section 2)
    const BoundingBox box = MeshBounds(tris);
    const SplitPlane edgeLo = SplitPlane::AxisAligned(0, box, 0.01f);
    const SplitPlane edgeHi = SplitPlane::AxisAligned(0, box, 0.99f);

    auto cost = [&](const FlatBVH& bvh) -> double {
        const TraversalStats st = TraceRaySet(bvh, tris, rays, {});
        return static_cast<double>(st.boxTests) * double(cfg.traversalCost) +
               static_cast<double>(st.triTests) * double(cfg.intersectionCost);
    };

    BuildArena arenaSah;
    BuildArena arenaLo;
    BuildArena arenaHi;
    const FlatBVH sah = SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, arenaSah);
    const FlatBVH lo  = SplitConstrainedBuilder::BuildWithSplit(tris, edgeLo, cfg, arenaLo);
    const FlatBVH hi  = SplitConstrainedBuilder::BuildWithSplit(tris, edgeHi, cfg, arenaHi);
    VerifyReachability(sah, n, "sah-default");
    VerifyReachability(lo, n, "sah-edge-lo");
    VerifyReachability(hi, n, "sah-edge-hi");

    const double cSah = cost(sah);
    const double cLo  = cost(lo);
    const double cHi  = cost(hi);
    std::printf("sah-quality: cost over %d rays — SAH=%.0f  edge(t=0.01)=%.0f  "
                "edge(t=0.99)=%.0f  (boxTests*%g + triTests*%g)\n",
                kSahRays, cSah, cLo, cHi,
                double(cfg.traversalCost), double(cfg.intersectionCost));
    CHECK(std::isfinite(cSah) && std::isfinite(cLo) && std::isfinite(cHi));
    CHECK(cSah <= cLo); // SAH beats the low-edge pathological root split
    CHECK(cSah <= cHi); // SAH beats the high-edge pathological root split
}

// ---------------------------------------------------------------------------
// 8. leaf-termination (plan section 7, row "leaf-termination" / requirement
//    R1): (a) leafSize >= N -> single leaf node; (b) maxDepth = 1 -> depth
//    <= 1; (c) all-identical centroids -> terminates, no hang, nodes bounded
//    by 2N; (d) leafSize = 1, binCount = 2 -> valid tree + reachability.
// ---------------------------------------------------------------------------
void TestLeafTermination() {
    const std::vector<Triangle> tris = MakeSyntheticMesh(kMeshSeed);
    const std::size_t n = tris.size();

    // Sanity: the default depth cap must stay under the kernel's stack cap.
    const BuildConfig defaults;
    CHECK(defaults.maxDepth < nosp::spatial::kMaxStackDepth);

    // (a) leafSize >= N -> single node, and it is a LEAF holding all N.
    {
        BuildConfig cfg;
        cfg.leafSize = 1500; // == N: "count <= leafSize" terminates at root
        BuildArena arena;
        const FlatBVH bvh = SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, arena);
        CHECK(bvh.nodes.size() == 1);
        if (!bvh.nodes.empty()) {
            CHECK(bvh.nodes[0].count == n); // it's a leaf, holding every prim
        }
        CHECK(bvh.primIndices.size() == n);
        VerifyReachability(bvh, n, "leafSize>=N");
    }

    // (b) maxDepth = 1 -> tree depth <= 1 (root counted at depth 0; plan
    // section 5.1: leaf when depth >= maxDepth). Under either plausible
    // counting convention this holds: root-at-0 gives depth 1, root-at-1
    // makes the root itself a leaf (depth 0).
    {
        BuildConfig cfg;
        cfg.maxDepth = 1;
        BuildArena arena;
        const FlatBVH bvh = SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, arena);
        const int depth = TreeDepth(bvh);
        std::printf("leaf-termination: maxDepth=1 -> walked depth = %d\n", depth);
        CHECK(depth <= 1);
        CHECK(!bvh.nodes.empty());
        VerifyReachability(bvh, n, "maxDepth=1");
    }

    // (c) all-identical centroids (600 identical triangles): must terminate
    // (leaf or small tree), no hang. Hard sanity bound: a preorder tree whose
    // leaves each hold >= 1 primitive has at most 2N - 1 nodes.
    {
        const std::vector<Triangle> ident = MakeIdenticalMesh();
        const std::size_t m = ident.size();
        CHECK(m == static_cast<std::size_t>(kIdenticalTris));

        BuildConfig cfg;
        BuildArena arenaA;
        const auto t0 = std::chrono::steady_clock::now();
        const FlatBVH def = SplitConstrainedBuilder::BuildDefaultSAH(ident, cfg, arenaA);
        const FlatBVH forced = SplitConstrainedBuilder::BuildWithSplit(
            ident, SplitPlane::AxisAligned(0, MeshBounds(ident), 0.4f), cfg, arenaA);
        const auto t1 = std::chrono::steady_clock::now();
        const double ms =
            std::chrono::duration<double, std::milli>(t1 - t0).count();

        std::printf("leaf-termination: identical centroids -> default=%zu "
                    "nodes, forced=%zu nodes (bound 2N=%zu) in %.2f ms\n",
                    def.nodes.size(), forced.nodes.size(), 2u * m, ms);
        CHECK(def.nodes.size() >= 1);
        CHECK(def.nodes.size() <= 2u * m);   // bounded: no runaway splitting
        CHECK(forced.nodes.size() >= 1);
        CHECK(forced.nodes.size() <= 2u * m);
        VerifyReachability(def, m, "identical-default");
        VerifyReachability(forced, m, "identical-forced");
    }

    // (d) leafSize = 1, binCount = 2 -> valid tree + reachability.
    {
        BuildConfig cfg;
        cfg.leafSize = 1;
        cfg.binCount = 2;
        BuildArena arena;
        const FlatBVH bvh = SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, arena);
        CHECK(!bvh.nodes.empty());
        CHECK(TreeDepth(bvh) <= int(cfg.maxDepth));
        VerifyReachability(bvh, n, "leafSize=1,binCount=2");
    }
}

// ---------------------------------------------------------------------------
// 9. budget (plan section 7, row "budget" / tracker done-when): 153
//    BuildWithSplit calls (3 axes x 51 t) over the 1500-triangle mesh with
//    ONE reused arena is timed and REPORTED (median of 3 samples). Only the
//    counted quantities are asserted (153 builds, non-empty trees): the wall
//    clock depends on machine load and the synthetic fixture, so it is no
//    gate. The arena is NOT warmed first —
//    all 153 calls (including the first Reserve) are timed, the literal
//    reading of "153 builds < 150 ms". No output inside the timed loop.
// ---------------------------------------------------------------------------
void TestBudget() {
    const std::vector<Triangle> tris = MakeSyntheticMesh(kMeshSeed);
    const BoundingBox box = GeneratorBox();
    BuildConfig cfg;

    constexpr int kNumSamples = 3;
    double samples[kNumSamples] = { 0.0 };
    std::size_t accNodes = 0;
    int built = 0;

    for (int s = 0; s < kNumSamples; ++s) {
        BuildArena arena; // ONE arena reused across all 153 builds per sample
        accNodes = 0;
        built = 0;
        const auto t0 = std::chrono::steady_clock::now();
        for (int k = 0; k < kOffsetCount; ++k) {
            const float t = CandidateT(k);
            for (int axis = 0; axis < 3; ++axis) {
                const SplitPlane plane = SplitPlane::AxisAligned(axis, box, t);
                const FlatBVH bvh =
                    SplitConstrainedBuilder::BuildWithSplit(tris, plane, cfg, arena);
                accNodes += bvh.nodes.size();
                ++built;
            }
        }
        const auto t1 = std::chrono::steady_clock::now();
        samples[s] = std::chrono::duration<double, std::milli>(t1 - t0).count();
    }

    std::sort(samples, samples + kNumSamples);
    const double medianMs = samples[kNumSamples / 2];

    CHECK(built == kCandidateCount); // 3 axes x 51 offsets = 153
    CHECK(accNodes > 0);             // non-vacuous: real trees were built
    // Wall-clock is reported, never asserted (test-suite-load-flakiness,
    // `gate-split`): a busy machine must not fail a correctness suite. The
    // latency figure is owned by nosp_benchmark's BM_ForcedSplitSweep153_Bunny.
    std::printf("budget [informational]: 153 BuildWithSplit calls samples = [%.2f, %.2f, %.2f] ms, median = %.2f ms (limit %.0f ms, %zu nodes total)\n",
                samples[0], samples[1], samples[2], medianMs, kBudgetMs, accNodes);
}

// ---------------------------------------------------------------------------
// 10. config-edge (plan section 7, row "config-edge"): binCount = 2 and
//     binCount = 64 both produce reachable trees; traversalCost = 0 (Ct = 0)
//     and intersectionCost = 0 (Ci = 0) produce trees whose every node box
//     has finite coordinates (no NaN leaks into the tree).
// ---------------------------------------------------------------------------
void TestConfigEdge() {
    const std::vector<Triangle> tris = MakeSyntheticMesh(kMeshSeed);
    const std::size_t n = tris.size();
    const SplitPlane mid =
        SplitPlane::AxisAligned(0, MeshBounds(tris), 0.5f);

    // binCount = 2 and binCount = 64 -> reachable trees, both entry points.
    const std::uint16_t bins[2] = { 2, 64 };
    for (const std::uint16_t b : bins) {
        BuildConfig cfg;
        cfg.binCount = b;
        BuildArena arenaDef;
        const FlatBVH def = SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, arenaDef);
        VerifyReachability(def, n, "binCount");
        BuildArena arenaForced;
        const FlatBVH forced =
            SplitConstrainedBuilder::BuildWithSplit(tris, mid, cfg, arenaForced);
        VerifyReachability(forced, n, "binCount-forced");
    }

    // Ct = 0: finite coordinates in every node box (no NaN in the tree).
    {
        BuildConfig cfg;
        cfg.traversalCost = 0.0f;
        BuildArena arenaDef;
        const FlatBVH def = SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, arenaDef);
        CHECK(!def.nodes.empty());
        CHECK(AllBoxesFinite(def));
        BuildArena arenaForced;
        const FlatBVH forced =
            SplitConstrainedBuilder::BuildWithSplit(tris, mid, cfg, arenaForced);
        CHECK(!forced.nodes.empty());
        CHECK(AllBoxesFinite(forced));
    }

    // Ci = 0: same finiteness contract.
    {
        BuildConfig cfg;
        cfg.intersectionCost = 0.0f;
        BuildArena arenaDef;
        const FlatBVH def = SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, arenaDef);
        CHECK(!def.nodes.empty());
        CHECK(AllBoxesFinite(def));
        BuildArena arenaForced;
        const FlatBVH forced =
            SplitConstrainedBuilder::BuildWithSplit(tris, mid, cfg, arenaForced);
        CHECK(!forced.nodes.empty());
        CHECK(AllBoxesFinite(forced));
    }

    std::printf("config-edge: binCount={2,64} reachable; Ct=0 and Ci=0 "
                "trees have finite node boxes\n");
}

// ---------------------------------------------------------------------------
// 11. adversarial-mutation (backlog `prim-rec-cache-fingerprint-robustness`,
//     sub-task `adversarial-mutation-test`) — NOT a plan-matrix row: a
//     BEHAVIORAL regression guard for the builder's internal per-primitive
//     record cache (a thread_local PrimRec buffer keyed by data pointer +
//     count + a cheap probe fingerprint). It mutates triangle data IN PLACE
//     — without changing the data pointer or the span size — and asserts the
//     rebuilt tree reflects the mutation.
//
//     THE ADVERSARIAL MUTATION — why no probe can see it. The old
//     fingerprint scheme computes these probes over n = 201:
//       probe0    = sum of all 9 float components of tris[0]   -> untouched
//       probe1    = sum of all 9 float components of tris[200] -> untouched
//       probe2..4 = sums of v0.xyz of tris[50], tris[100],
//                   tris[150]                                  -> untouched
//       probe5    = strided sum over i = 0, 4, 8, ... of
//                   (v0.x - v0.y + v0.z), stride = 1 + 201/64 = 4
//                                                        -> 7 not a multiple of 4
//     The edit writes ONLY tris[7].v1.x = 500. Index 7 is not 0, not
//     n-1 = 200, not n/4 = 50, not n/2 = 100, not 3n/4 = 150, and not a
//     stride-4 sample; and it touches NO v0 component, so every sampled
//     (v0.x - v0.y + v0.z) term is bit-identical as well. The data pointer
//     and the count do not change. EVERY probe is therefore bit-identical
//     after the mutation while the geometry actually changed — the old
//     scheme is GUARANTEED a stale cache hit on the post-mutation rebuild
//     (not a probabilistic collision), and that rebuild silently reflects
//     the PRE-mutation geometry.
//
//     EXPECTED against the stale-probe scheme: step 4a's SameOutput and
//     step 4b's root-AABB pins are RED (T_mut is the pre-mutation tree,
//     while the fresh-pointer reference rebuild is correct). Against any
//     implementation that invalidates on CONTENT, every check is green.
//
//     ORDERING IS LOAD-BEARING for adversariality: the T_mut build must run
//     BEFORE the fresh-pointer reference build. The record cache holds a
//     single slot; a reference-first order would re-prime that slot with
//     correct records under a fresh key, turning the T_mut build into a
//     cache MISS and hiding the bug entirely.
// ---------------------------------------------------------------------------
void TestAdversarialMutation() {
    std::vector<Triangle> tris = MakeMutationMesh();
    const std::size_t n = tris.size();
    CHECK(n == static_cast<std::size_t>(kMutTriCount));

    BuildConfig cfg; // default config, like the other groups
    const Triangle* const spanPtr = tris.data();
    const std::size_t spanLen = tris.size();

    // -- 1. pre-mutation build over span S, snapshotted --------------------
    Snap pre;
    {
        BuildArena arena;
        pre = Take(SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, arena));
    }
    CHECK(!pre.nodes.empty());
    CHECK(pre.nodes.size() > 1); // non-vacuous: a real tree, not one leaf

    // -- 2. in-place mutation, adversarial against every probe -------------
    // Only tris[7].v1.x moves (to 500): index 7 dodges probe0's tris[0],
    // probe1's tris[200], probe2..4's tris[50/100/150] and the stride-4
    // probe5 samples; v1 is invisible to probe5, which reads v0 components
    // only. See the group header for the full bit-identity argument.
    const Triangle saved = tris[7]; // restored byte-for-byte in steps 5 and 7
    tris[7].v1.x = 500.0f;
    CHECK(tris.data() == spanPtr); // in place: same data pointer ...
    CHECK(tris.size() == spanLen); // ... same span size

    // -- 3. rebuild over the SAME span (same pointer, same size) -----------
    Snap mut;
    {
        BuildArena arena;
        const FlatBVH bvh =
            SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, arena);
        VerifyReachability(bvh, n, "adversarial-mut"); // 4c, same build
        mut = Take(bvh);
    }

    // -- 4a. must equal a FRESH-pointer reference of the mutated data ------
    // The copy holds the mutated content at a DIFFERENT data pointer, so a
    // content-correct cache rebuilds (or correctly re-hits) it either way.
    // Against the stale-probe scheme T_mut is the pre-mutation tree while
    // the reference is right -> this check is the red one.
    std::vector<Triangle> copy = tris;
    CHECK(copy.data() != tris.data()); // distinct buffers: load-bearing
    Snap ref;
    {
        BuildArena arena;
        ref = Take(SplitConstrainedBuilder::BuildDefaultSAH(copy, cfg, arena));
    }
    CHECK(!ref.nodes.empty());
    SameOutput(mut, ref);

    if (pre.nodes.empty() || mut.nodes.empty()) return;
    const BvhNode& preRoot = pre.nodes[0];
    const BvhNode& mutRoot = mut.nodes[0];

    // -- 4b. the difference is the RIGHT difference, not "somehow" ---------
    // The moved vertex (500, _, _) must be enclosed by T_mut's root box and
    // NOTHING else may move. MakeMutationMesh keeps every vertex inside
    // [-10, 10] (|v| <= 9.5), so T_pre's root.max.x <= 11; the min corner
    // and max.y/max.z are order-independent min/max folds over UNCHANGED
    // vertex values, hence bit-identical between the two trees. Against the
    // stale-probe scheme T_mut's root is still the pre box -> red.
    CHECK(!SnapEqual(pre, mut)); // the rebuild must differ at all
    CHECK(preRoot.box.max.x <= 11.0f);
    CHECK(std::fabs(mutRoot.box.max.x - 500.0f) <= 1e-2f);
    CHECK(mutRoot.box.min.x == preRoot.box.min.x);
    CHECK(mutRoot.box.min.y == preRoot.box.min.y);
    CHECK(mutRoot.box.min.z == preRoot.box.min.z);
    CHECK(mutRoot.box.max.y == preRoot.box.max.y);
    CHECK(mutRoot.box.max.z == preRoot.box.max.z);

    // -- 5. restore the original bytes; rebuild over the SAME span ---------
    // Bidirectional invalidation: validity tracks CONTENT — moving the
    // vertex away AND back must each produce the matching tree, so the
    // rebuild must equal T_pre again (never "some earlier state").
    tris[7] = saved;
    CHECK(tris.data() == spanPtr);
    CHECK(tris.size() == spanLen);
    Snap restored;
    {
        BuildArena arena;
        restored =
            Take(SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, arena));
    }
    CHECK(!restored.nodes.empty());
    SameOutput(restored, pre);

    // -- 6. hit-path determinism over unchanged data -----------------------
    // Two more rebuilds of unchanged bytes must agree with each other AND
    // with T_pre: a cache hit may only reproduce the content's tree.
    Snap hit1;
    Snap hit2;
    {
        BuildArena a1;
        hit1 = Take(SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, a1));
        BuildArena a2;
        hit2 = Take(SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, a2));
    }
    CHECK(!hit1.nodes.empty());
    SameOutput(hit1, hit2);
    SameOutput(hit1, pre);

    // -- 7. compact repeat through BuildWithSplit --------------------------
    // The sweep's calling pattern: ONE fixed root plane reused across the
    // pre/mut/reference/restore builds. Same adversarial core as steps 1-5.
    const SplitPlane plane =
        SplitPlane::AxisAligned(0, MeshBounds(tris), 0.5f);
    Snap fpre;
    {
        BuildArena arena;
        fpre = Take(
            SplitConstrainedBuilder::BuildWithSplit(tris, plane, cfg, arena));
    }
    CHECK(!fpre.nodes.empty());
    tris[7].v1.x = 500.0f; // the same probe-invisible edit as step 2
    Snap fmut;
    {
        BuildArena arena;
        const FlatBVH bvh =
            SplitConstrainedBuilder::BuildWithSplit(tris, plane, cfg, arena);
        VerifyReachability(bvh, n, "adversarial-mut-forced");
        fmut = Take(bvh);
    }
    std::vector<Triangle> fcopy = tris;
    Snap fref;
    {
        BuildArena arena;
        fref = Take(
            SplitConstrainedBuilder::BuildWithSplit(fcopy, plane, cfg, arena));
    }
    CHECK(!fref.nodes.empty());
    SameOutput(fmut, fref); // red under the stale-probe scheme
    if (!fmut.nodes.empty()) {
        CHECK(std::fabs(fmut.nodes[0].box.max.x - 500.0f) <= 1e-2f);
    }
    tris[7] = saved;
    Snap frestore;
    {
        BuildArena arena;
        frestore = Take(
            SplitConstrainedBuilder::BuildWithSplit(tris, plane, cfg, arena));
    }
    SameOutput(frestore, fpre);

    std::printf("adversarial-mutation: in-place tris[7].v1.x=500 edit is "
                "invisible to every probe; both entry points rebuilt over "
                "the SAME span must track CONTENT (root.max.x -> 500, "
                "restore == pre)\n");
}

// ---------------------------------------------------------------------------
// 12. layout-contract seeded corruption (backlog
//     `flatbvh-layout-contract-validator`): a REAL builder tree passes the
//     shared validator, and the same tree re-laid-out the way the retired
//     test-local `local_bvh` builder did it (right child appended after the
//     whole left subtree, i.e. at leftOrFirst + subtreeSize(left)) is
//     rejected. The kernel itself does not fail on that layout -- it reads
//     the right child at leftOrFirst + 1 and silently traces a different
//     tree -- which is exactly why the validator must catch it first.
// ---------------------------------------------------------------------------

/// Re-emits the subtree rooted at \p s of \p src in the retired layout:
/// preorder, left child immediately after its parent, right child after the
/// ENTIRE left subtree; leftOrFirst stores only the left child. Returns the
/// new index of \p s. Recursion depth is the tree depth (< kMaxStackDepth).
std::uint32_t EmitRetiredLayout(const FlatBVH& src, std::uint32_t s,
                                std::vector<BvhNode>& out) {
    const auto self = static_cast<std::uint32_t>(out.size());
    out.push_back(src.nodes[s]);
    if (src.nodes[s].count == 0) {
        const std::uint32_t left = EmitRetiredLayout(src, src.nodes[s].leftOrFirst, out);
        (void)EmitRetiredLayout(src, src.nodes[s].leftOrFirst + 1u, out);
        out[self].leftOrFirst = left;
    }
    return self;
}

void TestLayoutContractSeededCorruption() {
    using nosp::spatial::CheckFlatBVHLayout;
    using nosp::spatial::FlatBvhLayoutError;
    using nosp::spatial::FlatBvhLayoutErrorName;

    const std::vector<Triangle> tris = MakeSyntheticMesh(kMeshSeed);
    const auto n = static_cast<std::uint32_t>(tris.size());
    BuildConfig cfg;
    BuildArena arena;
    const FlatBVH good = SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, arena);
    CHECK(good.nodes.size() > 7); // non-vacuous: the left subtree has > 1 node
    CHECK(CheckFlatBVHLayout(good, n) == FlatBvhLayoutError::None);

    // (1) The exact retired mis-indexing, applied to the real tree.
    FlatBVH retired;
    retired.primIndices = good.primIndices;
    retired.nodes.reserve(good.nodes.size());
    (void)EmitRetiredLayout(good, 0, retired.nodes);
    CHECK(retired.nodes.size() == good.nodes.size());
    const FlatBvhLayoutError retiredErr = CheckFlatBVHLayout(retired, n);
    CHECK(retiredErr != FlatBvhLayoutError::None);

    // The silent failure the validator exists to prevent: the kernel traces
    // the retired layout without any error but reports different counters
    // (fixed seeds, so the difference is deterministic).
    std::mt19937 rng(42);
    std::uniform_real_distribution<float> dist(-8.0f, 8.0f);
    std::vector<Ray> rays;
    rays.reserve(256);
    for (int i = 0; i < 256; ++i) {
        rays.push_back(MakeRay(dist(rng), dist(rng), 5.0f, dist(rng), dist(rng), -5.0f));
    }
    const TraversalStats goodSt = TraceRaySet(good, tris, rays);
    const TraversalStats retiredSt = TraceRaySet(retired, tris, rays);
    CHECK(goodSt.boxTests != retiredSt.boxTests);

    // (2) Single-field corruptions of the valid tree, one contract clause each.
    FlatBVH badChild = good;
    badChild.nodes[0].leftOrFirst = static_cast<std::uint32_t>(good.nodes.size() - 1);
    const FlatBvhLayoutError childErr = CheckFlatBVHLayout(badChild, n);
    CHECK(childErr == FlatBvhLayoutError::ChildOutOfBounds);

    FlatBVH badPrim = good;
    badPrim.primIndices[1] = badPrim.primIndices[0];
    const FlatBvhLayoutError primErr = CheckFlatBVHLayout(badPrim, n);
    CHECK(primErr == FlatBvhLayoutError::PrimIndexDuplicated);

    FlatBVH badCount = good;
    std::size_t firstLeaf = 0;
    while (badCount.nodes[firstLeaf].count == 0) ++firstLeaf;
    ++badCount.nodes[firstLeaf].count; // overlaps the next leaf or overruns the array
    const FlatBvhLayoutError countErr = CheckFlatBVHLayout(badCount, n);
    CHECK(countErr == FlatBvhLayoutError::PrimSlotCoveredTwice ||
          countErr == FlatBvhLayoutError::LeafRangeOutOfBounds);

    std::printf("layout-contract: real SAH tree (%zu nodes) valid; retired "
                "right-after-left-subtree layout rejected (%s) while the kernel "
                "silently reports boxTests %llu vs %llu, triTests %llu vs %llu "
                "(retired vs valid, 256 rays); seeded corruptions rejected "
                "(%s, %s, %s)\n",
                good.nodes.size(), FlatBvhLayoutErrorName(retiredErr),
                static_cast<unsigned long long>(retiredSt.boxTests),
                static_cast<unsigned long long>(goodSt.boxTests),
                static_cast<unsigned long long>(retiredSt.triTests),
                static_cast<unsigned long long>(goodSt.triTests),
                FlatBvhLayoutErrorName(childErr), FlatBvhLayoutErrorName(primErr),
                FlatBvhLayoutErrorName(countErr));
}

} // namespace

// project-sah-weak-on-hdc regression (2026-10-17): two coplanar quads side by
// side (all four triangles at y = 0, so the root box is FLAT: dy = 0). The old
// AreaFrom returned 0 for any box with a zero extent, FindBestSplit called the
// root degenerate and the whole scene became ONE leaf of 4 triangles. A flat box
// has a real SAH area; the builder must separate the two far-apart quads.
void TestFlatBoxSplits() {
    auto quad = [](float x0, float x1) {
        const Vector3 a{ x0, 0.0f, 0.0f }, b{ x1, 0.0f, 0.0f }, c{ x1, 0.0f, 1.0f }, d{ x0, 0.0f, 1.0f };
        return std::vector<Triangle>{ Triangle{ a, b, c }, Triangle{ a, c, d } };
    };
    std::vector<Triangle> tris = quad(0.0f, 1.0f);
    const std::vector<Triangle> right = quad(9.0f, 10.0f);
    tris.insert(tris.end(), right.begin(), right.end());
    BuildConfig cfg;
    cfg.leafSize = 1;
    BuildArena arena;
    const FlatBVH bvh = SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg, arena);
    CHECK(nosp::spatial::HasUsableRoot(bvh)); // the root is an internal node
    CHECK(bvh.nodes.size() >= 3);
    bool quadsSeparated = false;
    if (bvh.nodes.size() >= 3 && bvh.nodes[0].count == 0) {
        const auto& l = bvh.nodes[bvh.nodes[0].leftOrFirst];
        const auto& r = bvh.nodes[bvh.nodes[0].leftOrFirst + 1];
        quadsSeparated = (l.box.max.x <= 1.0f && r.box.min.x >= 9.0f) || (r.box.max.x <= 1.0f && l.box.min.x >= 9.0f);
    }
    CHECK(quadsSeparated);
    std::printf("flat-box: two coplanar quads (root box dy = 0) -> %zu nodes, root splits the quads apart: %s\n",
                bvh.nodes.size(), quadsSeparated ? "yes (PASS)" : "NO (FAIL)");
}

int main() {
    TestReachability();
    TestDeterminism();
    TestArenaReuse();
    TestForcedRoot();
    TestOrientedRoot();
    TestTraversalParity();
    TestSahQuality();
    TestLeafTermination();
    TestBudget();
    TestConfigEdge();
    TestAdversarialMutation();
    TestLayoutContractSeededCorruption();
    TestFlatBoxSplits();

    if (g_failures == 0) {
        std::printf("PASS: %d checks\n", g_checks);
        return 0;
    }
    std::fprintf(stderr, "FAILED: %d of %d checks\n", g_failures, g_checks);
    return 1;
}

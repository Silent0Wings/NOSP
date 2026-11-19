// Tests for nosp::spatial traversal kernel (plan_instrumented_traversal_kernel.md
// section 7): layout, 10k-ray brute-force parity, determinism, counter realism,
// counted-vs-uncounted equivalence, depth cap, degenerate rays, batch sums.

#include "nosp/spatial/TraversalKernel.hpp"
#include "nosp/spatial/FlatBvhValidate.hpp"

#include <cmath>
#include <cstdio>
#include <cstring>
#include <random>
#include <vector>

using nosp::spatial::BvhNode;
using nosp::spatial::FlatBVH;
using nosp::spatial::RayHit;
using nosp::spatial::TraceRaySet;
using nosp::spatial::TraversalStats;
using nosp::spatial::TraverseRay;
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

Ray MakeRay(float ox, float oy, float oz, float dx, float dy, float dz) {
    Ray r{};
    r.position = { ox, oy, oz };
    // Raylib rays carry a normalized direction.
    const float len = std::sqrt(dx * dx + dy * dy + dz * dz);
    r.direction = { dx / len, dy / len, dz / len };
    return r;
}

/// Brute-force closest hit: the parity oracle (identical t >= 0 predicate).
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

/// Hand-built 2-level BVH over two leaves (left = prims 0..1, right = 2..3),
/// split on X at 0. Preorder: [root, left, right].
struct TestScene {
    std::vector<Triangle> tris;
    FlatBVH bvh;
};

TestScene MakeScene() {
    TestScene s;
    // Four unit triangles in the XY plane at z = 0, arranged left/right of x=0.
    s.tris.push_back({ { -2, -1, 0 }, { -1, -1, 0 }, { -1, 1, 0 } }); // prim 0 (left)
    s.tris.push_back({ { -2, -1, 0 }, { -1,  1, 0 }, { -2, 1, 0 } }); // prim 1 (left)
    s.tris.push_back({ {  1, -1, 0 }, {  2, -1, 0 }, {  2, 1, 0 } }); // prim 2 (right)
    s.tris.push_back({ {  1, -1, 0 }, {  2,  1, 0 }, {  1, 1, 0 } }); // prim 3 (right)

    BvhNode root{};
    root.box = { { -2.0f, -1.0f, -0.01f }, { 2.0f, 1.0f, 0.01f } };
    root.leftOrFirst = 1; // left child
    root.count = 0;
    root.axis = 0;

    BvhNode left{};
    left.box = { { -2.0f, -1.0f, -0.01f }, { -1.0f, 1.0f, 0.01f } };
    left.leftOrFirst = 0; // primIndices[0..1]
    left.count = 2;
    left.axis = 0;

    BvhNode right{};
    right.box = { { 1.0f, -1.0f, -0.01f }, { 2.0f, 1.0f, 0.01f } };
    right.leftOrFirst = 2; // primIndices[2..3]
    right.count = 2;
    right.axis = 0;

    s.bvh.nodes = { root, left, right };
    s.bvh.primIndices = { 0, 1, 2, 3 };
    return s;
}

void TestLayout() {
    CHECK(sizeof(BvhNode) == 32); // compile-time, echoed
    CHECK(alignof(BvhNode) == 32);
    // The shared fixture honours the layout contract it is used to test.
    CHECK(nosp::spatial::ValidateFlatBVH(MakeScene().bvh, 4));
    std::printf("layout: BvhNode = %zu bytes, align %zu\n",
                sizeof(BvhNode), alignof(BvhNode));
}

void TestCountersAreReal() {
    const TestScene s = MakeScene();

    // A ray straight at the left leaf: box tests = root + left + far child
    // (popped and slab-rejected after the hit — a rejected box test still
    // counts), triangle tests = 2 (both left prims), hit prim 0 or 1.
    const Ray ray = MakeRay(-1.5f, 0.0f, 5.0f, 0.0f, 0.0f, -1.0f);
    TraversalStats st;
    const RayHit hit = TraverseRay<true>(s.bvh, s.tris, ray, &st);
    CHECK(hit.t >= 0.0f);
    CHECK(hit.prim <= 1);
    CHECK(hit.boxTests == 3);
    CHECK(hit.triTests == 2);
    CHECK(st.boxTests == 3);
    CHECK(st.triTests == 2);
    CHECK(st.maxDepth == 2);

    // A miss contributes zero triangle tests.
    const Ray miss = MakeRay(0.0f, 5.0f, 5.0f, 0.0f, 0.0f, -1.0f);
    TraversalStats mst;
    const RayHit mhit = TraverseRay<true>(s.bvh, s.tris, miss, &mst);
    CHECK(mhit.t < 0.0f);
    CHECK(mhit.triTests == 0);
    CHECK(mst.boxTests >= 1); // root was tested
    CHECK(mst.triTests == 0);

    // Empty BVH: no work, no crash.
    const FlatBVH empty;
    TraversalStats est;
    const RayHit ehit = TraverseRay<true>(empty, s.tris, ray, &est);
    CHECK(ehit.t < 0.0f);
    CHECK(est.boxTests == 0);
}

// ---------------------------------------------------------------------------
// Composite cost helper (backlog `box-test-metric-is-gameable`): the shared
// C = Ct*boxTests + Ci*triTests figure that every traversal-quality claim must
// publish beside its box-test count. Defaults must match the repo contract
// (Ct = 1.0, Ci = 1.2, PartitionConfigSchema).
// ---------------------------------------------------------------------------
void TestCompositeTraversalCost() {
    // Defaults: Ct = 1.0, Ci = 1.2.
    const double c1 = nosp::spatial::CompositeTraversalCost(10, 100);
    CHECK(std::abs(c1 - (10.0 + 1.2 * 100.0)) < 1e-6);

    // The gameable anchor: a single-leaf tree records the global box-test
    // minimum (1 per ray) while testing every triangle (4,968 bunny tris per
    // ray). The composite must expose the cost the box count hides.
    TraversalStats st;
    st.boxTests = 1;
    st.triTests = 4968;
    const double composite = nosp::spatial::CompositeTraversalCost(st);
    CHECK(std::abs(composite - (1.0 + 1.2 * 4968.0)) < 1e-6);
    CHECK(composite > static_cast<double>(st.boxTests)); // box count alone hides the cost

    // Explicit Ct/Ci override (same as the headroom benchmark uses).
    const double c2 = nosp::spatial::CompositeTraversalCost(st, 2.0, 3.0);
    CHECK(std::abs(c2 - (2.0 * 1.0 + 3.0 * 4968.0)) < 1e-6);

    // Zero counters -> zero cost (both overloads agree).
    CHECK(nosp::spatial::CompositeTraversalCost(TraversalStats{}) == 0.0);
    CHECK(nosp::spatial::CompositeTraversalCost(0, 0, 1.5, 4.0) == 0.0);

    std::printf("composite cost: boxTests=1 triTests=4968 -> %.2f (Ct=1, Ci=1.2)\n",
                composite);
}

void TestCountedVsUncounted() {
    // Counters must not perturb the traversal path (R4 equivalence).
    const TestScene s = MakeScene();
    std::mt19937 rng(1234);
    std::uniform_real_distribution<float> dist(-6.0f, 6.0f);

    int hits = 0;
    for (int i = 0; i < 1000; ++i) {
        const Ray ray = MakeRay(dist(rng), dist(rng), 5.0f, dist(rng), dist(rng), -5.0f);
        const RayHit c = TraverseRay<true>(s.bvh, s.tris, ray, nullptr);
        const RayHit u = TraverseRay<false>(s.bvh, s.tris, ray, nullptr);
        CHECK(c.t == u.t);
        CHECK(c.prim == u.prim);
        // Uncounted path must not report counters.
        CHECK(u.boxTests == 0);
        CHECK(u.triTests == 0);
        if (c.t >= 0.0f) ++hits;
    }
    CHECK(hits > 5); // sanity: the generator actually hits sometimes (thin slab => low rate)
}

void TestParityAndDeterminism() {
    const TestScene s = MakeScene();
    std::mt19937 rng(42);
    std::uniform_real_distribution<float> dist(-8.0f, 8.0f);

    std::vector<Ray> rays;
    rays.reserve(10000);
    for (int i = 0; i < 10000; ++i) {
        rays.push_back(MakeRay(dist(rng), dist(rng), 5.0f, dist(rng), dist(rng), -5.0f));
    }

    // Pass 1: parity with brute force (100% required).
    int bothMiss = 0, bothHit = 0, mismatches = 0;
    std::vector<RayHit> hits1(rays.size());
    const TraversalStats st1 = TraceRaySet(s.bvh, s.tris, rays, hits1);
    for (std::size_t i = 0; i < rays.size(); ++i) {
        const RayHit ref = BruteForce(s.tris, rays[i]);
        const RayHit& got = hits1[i];
        if (ref.t < 0.0f && got.t < 0.0f) {
            ++bothMiss;
        } else if (ref.t >= 0.0f && got.t >= 0.0f && ref.prim == got.prim &&
                   std::abs(ref.t - got.t) <= 1e-5f) {
            ++bothHit;
        } else {
            ++mismatches;
            if (mismatches <= 5) {
                std::fprintf(stderr,
                             "parity mismatch ray %zu: ref(t=%g prim=%u) got(t=%g prim=%u)\n",
                             i, double(ref.t), ref.prim, double(got.t), got.prim);
            }
        }
    }
    std::printf("parity: %d hits, %d misses, %d mismatches\n", bothHit, bothMiss, mismatches);
    CHECK(mismatches == 0);
    CHECK(bothHit + bothMiss == 10000);
    CHECK(bothHit > 100); // the scene is actually hittable

    // Pass 2: determinism — identical counters and per-ray hits (R7).
    std::vector<RayHit> hits2(rays.size());
    const TraversalStats st2 = TraceRaySet(s.bvh, s.tris, rays, hits2);
    CHECK(st1.boxTests == st2.boxTests);
    CHECK(st1.triTests == st2.triTests);
    CHECK(st1.maxDepth == st2.maxDepth);
    CHECK(hits1.size() == hits2.size());
    CHECK(std::memcmp(hits1.data(), hits2.data(),
                      hits1.size() * sizeof(RayHit)) == 0);
    std::printf("determinism: boxTests=%llu triTests=%llu maxDepth=%u\n",
                static_cast<unsigned long long>(st1.boxTests),
                static_cast<unsigned long long>(st1.triTests), st1.maxDepth);
    CHECK(st1.triTests > 0);
}

void TestBatchSums() {
    const TestScene s = MakeScene();
    std::mt19937 rng(7);
    std::uniform_real_distribution<float> dist(-8.0f, 8.0f);

    std::vector<Ray> rays;
    for (int i = 0; i < 256; ++i) rays.push_back(MakeRay(dist(rng), dist(rng), 5.0f, dist(rng), dist(rng), -5.0f));

    // outHits given: populated.
    std::vector<RayHit> out(rays.size());
    const TraversalStats batched = TraceRaySet(s.bvh, s.tris, rays, out);

    // Manual per-ray loop must sum identically.
    TraversalStats manual;
    for (const auto& ray : rays) {
        RayHit h = TraverseRay<true>(s.bvh, s.tris, ray, &manual);
        (void)h;
    }
    CHECK(batched.boxTests == manual.boxTests);
    CHECK(batched.triTests == manual.triTests);

    // No outHits span: same totals, no crash.
    const TraversalStats noOut = TraceRaySet(s.bvh, s.tris, rays);
    CHECK(noOut.boxTests == batched.boxTests);
    CHECK(noOut.triTests == batched.triTests);

    // outHits is exactly sized; spot-check entries match direct traversal.
    bool allMatch = true;
    for (std::size_t i = 0; i < rays.size(); i += 64) {
        const RayHit direct = TraverseRay<true>(s.bvh, s.tris, rays[i], nullptr);
        if (direct.t != out[i].t || direct.prim != out[i].prim) allMatch = false;
    }
    CHECK(allMatch);
}

void TestDegenerateRays() {
    const TestScene s = MakeScene();

    // Ray exactly parallel to X (invDir.x = inf): left/right classification.
    {
        const Ray ray = MakeRay(-1.5f, 0.0f, 5.0f, 0.0f, 0.0f, -1.0f); // dir.x = 0
        RayHit h = TraverseRay<true>(s.bvh, s.tris, ray, nullptr);
        CHECK(h.t >= 0.0f);
    }
    // Parallel to Y (dir.y = 0).
    {
        const Ray ray = MakeRay(-1.5f, 0.0f, 5.0f, 0.0f, 1.0f, -1.0f);
        RayHit h = TraverseRay<true>(s.bvh, s.tris, ray, nullptr);
        const RayHit ref = BruteForce(s.tris, ray);
        CHECK((h.t < 0.0f) == (ref.t < 0.0f));
    }
    // Axis-aligned ray shooting away from the scene: clean miss, no NaN.
    {
        const Ray ray = MakeRay(0.0f, 0.0f, 5.0f, 1.0f, 0.0f, 0.0f);
        RayHit h = TraverseRay<true>(s.bvh, s.tris, ray, nullptr);
        CHECK(h.t < 0.0f);
        CHECK(std::isfinite(h.t));
    }
    // Zero-length direction: must terminate (not hang) with a miss or hit.
    {
        Ray ray{};
        ray.position = { -1.5f, 0.0f, 5.0f };
        ray.direction = { 0.0f, 0.0f, 0.0f };
        RayHit h = TraverseRay<true>(s.bvh, s.tris, ray, nullptr);
        CHECK(std::isfinite(h.t));
    }
}

void TestDepthCap() {
    // A degenerate chain of internal nodes, deeper than the stack cap.
    FlatBVH deep;
    constexpr int kChain = 100; // > kMaxStackDepth (64)
    deep.nodes.resize(kChain);
    for (int i = 0; i < kChain; ++i) {
        BvhNode n{};
        n.box = { { -1, -1, -1 }, { 1, 1, 1 } };
        n.count = 0;
        n.axis = 1; // split on Y: ray with dir.y = 0 keeps taking left
        n.leftOrFirst = (i + 1 < kChain) ? static_cast<std::uint32_t>(i + 1)
                                         : 0;
        // Last node: turn it into a leaf pointing at prim 0 (guard: empty prim list).
        if (i == kChain - 1) { n.count = 1; n.leftOrFirst = 0; }
        deep.nodes[i] = n;
    }
    deep.primIndices = { 0 };
    // Deliberately malformed robustness fixture, NOT a tree: node i+1 is both
    // the left child of node i and the right child of node i-1, and node 98's
    // right child (index 100) is out of bounds. The shared validator must
    // reject it (the DFS walks the right spine first, so the first violation
    // it reports is ChildOutOfBounds); the kernel must still terminate on it.
    const nosp::spatial::FlatBvhLayoutError deepErr =
        nosp::spatial::CheckFlatBVHLayout(deep, 1);
    CHECK(deepErr == nosp::spatial::FlatBvhLayoutError::ChildOutOfBounds);

    const Ray ray = MakeRay(0.0f, 0.0f, 5.0f, 0.0f, 0.0f, -1.0f);
    TraversalStats st;
    const RayHit h = TraverseRay<true>(deep, MakeScene().tris, ray, &st);
    CHECK(std::isfinite(h.t));
    CHECK(st.maxDepth <= nosp::spatial::kMaxStackDepth);
    std::printf("depth cap: maxDepth=%u (cap %u)\n", st.maxDepth,
                nosp::spatial::kMaxStackDepth);
}

// ---------------------------------------------------------------------------
// Origin-INSIDE-box regression (kernel fix audit_20261002-140940):
// SlabTestInv must return entry 0.0 when the ray ORIGIN already sits inside
// the node box (enter < 0, exit >= 0), so traversal DESCENDS instead of
// pruning. Every other test ray starts outside every box (z~5), so this
// branch had no coverage after the fix — before the fix this ray was
// classified a miss (triTests == 0) and it must now reach the leaf.
// ---------------------------------------------------------------------------
void TestOriginInsideBox() {
    const TestScene s = MakeScene();

    // Origin strictly inside the root AND left-leaf boxes (z in [-0.01,0.01]),
    // aimed at prim 0 (x=-1.5, y=-0.5 is interior to that triangle; the
    // leaves leave a gap at x in (-1,1), which the control test documents):
    // descends root -> left leaf, hits at t > 0.
    const Ray ray = MakeRay(-1.5f, -0.5f, 0.005f, 0.0f, 0.0f, -1.0f);
    TraversalStats st;
    const RayHit hit = TraverseRay<true>(s.bvh, s.tris, ray, &st);
    CHECK(hit.t >= 0.0f);
    CHECK(hit.prim <= 1);
    CHECK(st.triTests == 2);   // left leaf prims; 0 proves the old pruning bug
    CHECK(st.boxTests == 3);   // root + left + far sibling (slab-rejected)

    // Control: same ray from OUTSIDE behaves as before (still hits).
    const Ray out = MakeRay(-1.5f, -0.5f, 5.0f, 0.0f, 0.0f, -1.0f);
    TraversalStats st2;
    const RayHit hit2 = TraverseRay<true>(s.bvh, s.tris, out, &st2);
    CHECK(hit2.t >= 0.0f);
    CHECK(hit2.prim <= 1);

    // Parity with brute force for inside-origin rays (100 random starts).
    // Origins bias into the left-prim footprint (x in [-1.9,-1.1]) so the set
    // mixes hits and misses instead of living entirely in the leaf gap.
    std::mt19937 rng(77);
    std::uniform_real_distribution<float> inx(-1.9f, -1.1f);
    std::uniform_real_distribution<float> iny(-0.9f, 0.9f);
    std::uniform_real_distribution<float> ind(-1.0f, 1.0f);
    int mismatches = 0;
    for (int i = 0; i < 100; ++i) {
        const Ray r = MakeRay(inx(rng), iny(rng), 0.005f, ind(rng), ind(rng), -3.0f);
        const RayHit got = TraverseRay<true>(s.bvh, s.tris, r, nullptr);
        const RayHit ref = BruteForce(s.tris, r);
        const bool bothMiss = (got.t < 0.0f) && (ref.t < 0.0f);
        const bool bothHit = (got.t >= 0.0f) && (ref.t >= 0.0f) &&
                             got.prim == ref.prim &&
                             std::abs(got.t - ref.t) <= 1e-5f;
        if (!(bothMiss || bothHit)) ++mismatches;
    }
    CHECK(mismatches == 0);
    std::printf("origin-inside-box: descend+hit, control, 100-ray parity (PASS)\n");
}

// ---------------------------------------------------------------------------
// Shared layout-contract validator (backlog `flatbvh-layout-contract-validator`).
//
// Negative case: the exact retired `local_bvh` mis-indexing -- the right child
// stored after the whole left subtree (leftOrFirst + subtreeSize(left))
// instead of at leftOrFirst + 1 -- next to its correctly indexed twin over
// the same four triangles. The kernel traces the bad twin WITHOUT any error
// and silently loses the right subtree; the validator must reject it.
// ---------------------------------------------------------------------------

BvhNode MakeNode(const BoundingBox& box, std::uint32_t leftOrFirst, std::uint16_t count) {
    BvhNode n{};
    n.box = box;
    n.leftOrFirst = leftOrFirst;
    n.count = count;
    n.axis = 0;
    return n;
}

/// Seven-node, two-level tree over MakeScene's triangles, one prim per leaf.
/// \p retired = false: kernel layout (children of node i at leftOrFirst and
/// leftOrFirst + 1; order root, L, R, LL, LR, RL, RR).
/// \p retired = true: the retired layout (order root, L, LL, LR, R, RL, RR;
/// the right child sits at leftOrFirst + subtreeSize(left), so the root's
/// "right" as read by the kernel is LL).
FlatBVH MakeTwoLevelTree(bool retired) {
    const BoundingBox all   = { { -2.0f, -1.0f, -0.01f }, {  2.0f, 1.0f, 0.01f } };
    const BoundingBox leftB = { { -2.0f, -1.0f, -0.01f }, { -1.0f, 1.0f, 0.01f } };
    const BoundingBox rightB = { {  1.0f, -1.0f, -0.01f }, {  2.0f, 1.0f, 0.01f } };

    FlatBVH bvh;
    bvh.primIndices = { 0, 1, 2, 3 };
    if (!retired) {
        bvh.nodes = { MakeNode(all, 1, 0),                       // 0 root -> 1, 2
                      MakeNode(leftB, 3, 0),                     // 1 L    -> 3, 4
                      MakeNode(rightB, 5, 0),                    // 2 R    -> 5, 6
                      MakeNode(leftB, 0, 1), MakeNode(leftB, 1, 1),     // 3 LL, 4 LR
                      MakeNode(rightB, 2, 1), MakeNode(rightB, 3, 1) }; // 5 RL, 6 RR
    } else {
        bvh.nodes = { MakeNode(all, 1, 0),                       // 0 root: left 1, right meant at 4
                      MakeNode(leftB, 2, 0),                     // 1 L: left 2, right 3
                      MakeNode(leftB, 0, 1), MakeNode(leftB, 1, 1),     // 2 LL, 3 LR
                      MakeNode(rightB, 5, 0),                    // 4 R: left 5, right 6
                      MakeNode(rightB, 2, 1), MakeNode(rightB, 3, 1) }; // 5 RL, 6 RR
    }
    return bvh;
}

void TestLayoutContractValidator() {
    using nosp::spatial::CheckFlatBVHLayout;
    using nosp::spatial::FlatBvhLayoutError;
    using nosp::spatial::ValidateFlatBVH;

    const TestScene s = MakeScene();
    const FlatBVH good = MakeTwoLevelTree(false);
    const FlatBVH bad = MakeTwoLevelTree(true);

    // Correct twin passes, retired twin is rejected (shared-child detection:
    // the kernel reaches LL both as the root's right child and as L's left).
    CHECK(ValidateFlatBVH(good, 4));
    CHECK(!ValidateFlatBVH(bad, 4));
    CHECK(CheckFlatBVHLayout(bad, 4) == FlatBvhLayoutError::NodeReachedTwice);

    // Why the check is needed: the kernel does not fail on the bad twin, it
    // silently misses a triangle the correct twin and brute force both hit.
    const Ray ray = MakeRay(1.7f, -0.5f, 5.0f, 0.0f, 0.0f, -1.0f); // inside prim 2
    const RayHit ref = BruteForce(s.tris, ray);
    const RayHit hitGood = TraverseRay<true>(good, s.tris, ray, nullptr);
    const RayHit hitBad = TraverseRay<true>(bad, s.tris, ray, nullptr);
    CHECK(ref.t >= 0.0f && ref.prim == 2);
    CHECK(hitGood.t >= 0.0f && hitGood.prim == 2);
    CHECK(hitBad.t < 0.0f); // right subtree unreachable: silent miss

    // One seeded violation per contract clause, on the 3-node scene.
    CHECK(ValidateFlatBVH(s.bvh, 4));
    {
        FlatBVH t = s.bvh;
        t.nodes.push_back(t.nodes[1]); // orphan: never referenced
        CHECK(CheckFlatBVHLayout(t, 4) == FlatBvhLayoutError::NodeUnreachable);
    }
    {
        FlatBVH t = s.bvh;
        t.nodes[0].leftOrFirst = 0; // root lists itself as a child: cycle
        CHECK(CheckFlatBVHLayout(t, 4) == FlatBvhLayoutError::NodeReachedTwice);
    }
    {
        FlatBVH t = s.bvh;
        t.nodes[0].leftOrFirst = 2; // right child would be index 3 (out of bounds)
        CHECK(CheckFlatBVHLayout(t, 4) == FlatBvhLayoutError::ChildOutOfBounds);
    }
    {
        FlatBVH t = s.bvh;
        t.nodes[1].count = 1; // slot 1 owned by no leaf
        CHECK(CheckFlatBVHLayout(t, 4) == FlatBvhLayoutError::PrimSlotUncovered);
    }
    {
        FlatBVH t = s.bvh;
        t.nodes[2].leftOrFirst = 1; // right leaf overlaps the left leaf's slot 1
        CHECK(CheckFlatBVHLayout(t, 4) == FlatBvhLayoutError::PrimSlotCoveredTwice);
    }
    {
        FlatBVH t = s.bvh;
        t.nodes[2].count = 3; // [2, 5) overruns primIndices
        CHECK(CheckFlatBVHLayout(t, 4) == FlatBvhLayoutError::LeafRangeOutOfBounds);
    }
    {
        FlatBVH t = s.bvh;
        t.primIndices[3] = 7; // not a valid triangle index
        CHECK(CheckFlatBVHLayout(t, 4) == FlatBvhLayoutError::PrimIndexOutOfRange);
    }
    {
        FlatBVH t = s.bvh;
        t.primIndices[3] = 0; // triangle 0 twice, triangle 3 lost
        CHECK(CheckFlatBVHLayout(t, 4) == FlatBvhLayoutError::PrimIndexDuplicated);
    }
    CHECK(CheckFlatBVHLayout(s.bvh, 5) == FlatBvhLayoutError::PrimIndexCountMismatch);

    // Empty-tree rule: valid only for zero triangles and no indices.
    CHECK(ValidateFlatBVH(FlatBVH{}, 0));
    CHECK(CheckFlatBVHLayout(FlatBVH{}, 4) == FlatBvhLayoutError::EmptyTreeWithPrimitives);

    std::printf("layout contract: correct twin valid, retired right-after-left-subtree "
                "twin rejected (kernel silently missed prim 2), 10 seeded "
                "violations rejected (PASS)\n");
}

} // namespace

// A direction component of -0.0f compares >= 0 but its reciprocal is -inf.
// The slab order must follow the reciprocal's sign, or the ray misses every
// box it does not straddle on that axis (found by the grid DDA oracle test,
// 2026-10-16). Each -0 ray must hit exactly what its +0 twin hits.
void TestSignedZeroDirection() {
    const TestScene s = MakeScene();
    const Ray plusZero = MakeRay(-1.5f, -0.5f, 5.0f, 0.0f, 0.0f, -1.0f);
    const Ray minusZero = MakeRay(-1.5f, -0.5f, 5.0f, -0.0f, -0.0f, -1.0f);
    CHECK(std::signbit(minusZero.direction.x) && std::signbit(minusZero.direction.y));
    TraversalStats sa;
    TraversalStats sb;
    const RayHit a = TraverseRay<true>(s.bvh, s.tris, plusZero, &sa);
    const RayHit b = TraverseRay<true>(s.bvh, s.tris, minusZero, &sb);
    CHECK(a.t >= 0.0f);
    CHECK(b.t >= 0.0f);
    CHECK(a.prim == b.prim);
    CHECK(a.t == b.t);

    // Direct slab check: a box the ray passes through with a -0 parallel axis.
    BoundingBox box{};
    box.min = { -2.0f, -1.0f, -1.0f };
    box.max = { -1.0f, 0.0f, 1.0f };
    const Vector3 inv = { 1.0f / minusZero.direction.x, 1.0f / minusZero.direction.y,
                          1.0f / minusZero.direction.z };
    CHECK(nosp::spatial::detail::SlabTestInv(box, minusZero, inv, 1e30f) >= 0.0f);
}

int main() {
    TestLayout();
    TestCountersAreReal();
    TestCompositeTraversalCost();
    TestCountedVsUncounted();
    TestParityAndDeterminism();
    TestBatchSums();
    TestDegenerateRays();
    TestDepthCap();
    TestOriginInsideBox();
    TestLayoutContractValidator();
    TestSignedZeroDirection();

    if (g_failures == 0) {
        std::printf("PASS: %d checks\n", g_checks);
        return 0;
    }
    std::fprintf(stderr, "FAILED: %d of %d checks\n", g_failures, g_checks);
    return 1;
}

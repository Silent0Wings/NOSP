// test_surface_pruned_query — SurfacePrunedQuery, U2 of svm-curved-occlusion-split
// (plan_svm_curved_occlusion_split.md Stage 3 Items 9-10).
//
// What is pinned here:
//   A. Hand-built scene with a known answer: a row of clusters along +X and a
//      purely linear field f = a * eta + b0 (D = 0, L = |a| exact). The front set
//      is exactly the clusters past a known X, and the bound must prune AND
//      accept whole subtrees (non-trivial hierarchy use).
//   B. Parity on real meshes (bunny, dragon_res4, dragon_res3), 64 orbit poses,
//      3 thresholds per pose (quartiles of the flat f), half the poses with a
//      narrow FOV so the frustum really clips:
//        - conservative pruned set == flat set through the same rows (EXACT);
//        - flat set == U1's ConditionalSurfaceField::EvaluateUnits + frustum,
//          outside the float tie band |f - tau| <= tieBand (ties counted);
//        - tau = -inf == BruteForceIndex over the cluster boxes;
//        - tau = +inf == empty;
//        - U2b mask baked at the camera == conservative set (bin-centre case);
//        - no stack overflow.
//   C. Bound soundness: per depth level, the actual half-range of f under a node
//      never exceeds the Lipschitz half-width (plus slack).
//   D. NOSP_EXPECT_NO_ALLOC on Query, QueryMasked, QueryFlat, EvaluateClustersFlat.
//
// The field weights here are a deterministic SYNTHETIC draw (unit-test fixture).
// They are never gate evidence (PLAYGROUND_RULES rule 9); the G-Q gate runs on the
// trained field through `nosp_svm_surface query`.

#include "nosp/spatial/SurfacePrunedQuery.hpp"
#include "nosp/spatial/ConditionalSurfaceField.hpp"
#include "nosp/spatial/TriangleClusterSet.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/TraversalKernel.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/MeshAsset.hpp"

#include "../NoAllocTestHarness.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <limits>
#include <string>
#include <vector>

using namespace nosp;
using namespace nosp::spatial;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                     \
    do {                                                                                \
        ++g_checks;                                                                     \
        if (!(cond)) {                                                                  \
            ++g_failures;                                                               \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);        \
        }                                                                               \
    } while (0)

constexpr float kInf = std::numeric_limits<float>::infinity();

BoundingBox TriBox(const Triangle& t) {
    return { { std::min({ t.v0.x, t.v1.x, t.v2.x }), std::min({ t.v0.y, t.v1.y, t.v2.y }),
               std::min({ t.v0.z, t.v1.z, t.v2.z }) },
             { std::max({ t.v0.x, t.v1.x, t.v2.x }), std::max({ t.v0.y, t.v1.y, t.v2.y }),
               std::max({ t.v0.z, t.v1.z, t.v2.z }) } };
}

BoundingBox Union(const BoundingBox& a, const BoundingBox& b) {
    return { { std::min(a.min.x, b.min.x), std::min(a.min.y, b.min.y), std::min(a.min.z, b.min.z) },
             { std::max(a.max.x, b.max.x), std::max(a.max.y, b.max.y), std::max(a.max.z, b.max.z) } };
}

std::vector<BoundingBox> BoxesOf(const TriangleClusterSet& cs) {
    std::vector<BoundingBox> boxes;
    for (const Cluster& c : cs.Clusters()) boxes.push_back(c.box);
    return boxes;
}

std::vector<std::uint32_t> Sorted(std::span<const std::uint32_t> ids, std::uint32_t count) {
    std::vector<std::uint32_t> v(ids.begin(), ids.begin() + count);
    std::sort(v.begin(), v.end());
    return v;
}

// Deterministic normal draws (splitmix64 + Box-Muller), so the fixture is the
// same on every compiler and run.
struct Rng {
    std::uint64_t s;
    double Uniform() {
        s += 0x9E3779B97F4A7C15ull;
        std::uint64_t z = s;
        z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
        z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
        z ^= z >> 31;
        return (static_cast<double>(z >> 11) + 0.5) * (1.0 / 9007199254740992.0);
    }
    float Normal(double sigma) {
        const double u1 = Uniform(), u2 = Uniform();
        return static_cast<float>(sigma * std::sqrt(-2.0 * std::log(u1)) * std::cos(6.283185307179586 * u2));
    }
};

FieldParams SyntheticField(std::uint32_t D, const BoundingBox& bounds, std::uint64_t seed) {
    FieldParams p;
    p.D = D;
    p.rffSeed = seed;
    p.frame.center = { 0.5f * (bounds.min.x + bounds.max.x), 0.5f * (bounds.min.y + bounds.max.y),
                       0.5f * (bounds.min.z + bounds.max.z) };
    const float dx = bounds.max.x - bounds.min.x, dy = bounds.max.y - bounds.min.y, dz = bounds.max.z - bounds.min.z;
    p.frame.radius = 0.5f * std::sqrt(dx * dx + dy * dy + dz * dz);
    Rng rng{ seed };
    p.G.resize(std::size_t(D) * 3);
    p.H.resize(std::size_t(D) * 3);
    p.S.resize(D);
    p.Phi.resize(D);
    for (auto& g : p.G) g = rng.Normal(1.0 / p.sigmaX);
    for (auto& h : p.H) h = rng.Normal(1.0 / p.sigmaOmega);
    for (auto& s : p.S) s = rng.Normal(1.0 / p.sigmaRho);
    for (auto& f : p.Phi) f = static_cast<float>(6.283185307179586 * rng.Uniform());
    // One weight set [a, b0, w...]: a strong nearness term plus a curved part.
    p.weights.resize(std::size_t(D) + 2);
    p.weights[0] = 2.0f;
    p.weights[1] = 0.0f;
    for (std::uint32_t k = 0; k < D; ++k) p.weights[2 + k] = rng.Normal(0.6 / std::sqrt(double(D)));
    return p;
}

// --------------------------------------------------------------------------
// A. Hand-built scene: clusters in a row along +X, linear field.
// --------------------------------------------------------------------------
void TestHandBuilt() {
    // 256 small triangles at x = 0..255, one cluster per 4 triangles -> 64 clusters.
    std::vector<Triangle> tris;
    for (int i = 0; i < 256; ++i) {
        const float x = static_cast<float>(i);
        tris.push_back({ { x, 0.0f, 0.0f }, { x + 0.5f, 0.0f, 0.0f }, { x, 0.5f, 0.0f } });
    }
    ClusterConfig cfg;
    cfg.trianglesPerCluster = 4;
    const TriangleClusterSet cs = TriangleClusterSet::Build(tris, cfg);
    CHECK(cs.Clusters().size() == 64);
    const std::vector<BoundingBox> boxes = BoxesOf(cs);
    const std::vector<Vector3> centroids = cs.Centroids();

    // Frame centre at x = 128, radius 128: xn.x = (x - 128) / 128. Eye far on +X,
    // so omega = +X and eta = xn.x. f = a * eta + b0 with a = 1 -> L = 1 exactly.
    SurfaceRowSource src;
    src.D = 0;
    src.center = { 128.0f, 0.0f, 0.0f };
    src.radius = 128.0f;
    src.lipschitzX = 1.0f;
    const SurfacePrunedQuery q(cs.ClusterBvh(), boxes, centroids, src);
    CHECK(q.CoeffCount() == 2);

    Frustum all{}; // all-zero planes accept every finite box (FrustumExtractor.hpp)
    const Vector3 eye{ 1.0e6f, 0.0f, 0.0f };
    const float theta[2] = { 1.0f, 0.0f };
    std::vector<std::uint32_t> out(q.ClusterCount()), flat(q.ClusterCount());
    std::uint32_t n = 0, nf = 0;
    CullQueryStats st;

    // tau = 0 -> front iff centroid x >= 128 -> exactly the upper 32 clusters.
    q.Query(all, eye, theta, 0.0f, out, n, st);
    q.QueryFlat(all, eye, theta, 0.0f, flat, nf);
    CHECK(Sorted(out, n) == Sorted(flat, nf));
    std::uint32_t expected = 0;
    for (const Vector3& c : centroids) expected += (c.x - 128.0f) / 128.0f >= 0.0f ? 1u : 0u;
    CHECK(n == expected);
    CHECK(n == 32);
    CHECK(st.unitsOut == n);           // every output unit is counted once
    CHECK(st.subtreesPruned > 0);      // whole lower subtrees dropped by the bound
    CHECK(st.subtreesAccepted > 0);    // whole upper subtrees skipped surface tests
    CHECK(st.UnitsResolvedAbove() > 0);
    CHECK(st.nodeEvals + st.unitEvals < q.NodeCount() + q.ClusterCount()); // fewer than a full sweep
    CHECK(st.stackOverflows == 0);
    std::printf("A: hand-built 64 clusters: out %u, nodes visited %u, evals %u, pruned %u, accepted %u, "
                "resolved above leaves %u\n", n, st.nodesVisited, st.nodeEvals + st.unitEvals, st.subtreesPruned,
                st.subtreesAccepted, st.UnitsResolvedAbove());

    // A valid L is a precondition (too small an L is unsound by definition). Check
    // instead that the bound is what does the pruning: with a huge L nothing is
    // resolved above the leaves, yet the set is unchanged.
    SurfaceRowSource loose = src;
    loose.lipschitzX = 1.0e6f;
    const SurfacePrunedQuery qLoose(cs.ClusterBvh(), boxes, centroids, loose);
    qLoose.Query(all, eye, theta, 0.0f, out, n, st);
    CHECK(n == 32);
    CHECK(st.UnitsResolvedAbove() == 0);

    // tau = -inf: everything; tau = +inf: nothing.
    q.Query(all, eye, theta, -kInf, out, n, st);
    CHECK(n == q.ClusterCount());
    q.Query(all, eye, theta, kInf, out, n, st);
    CHECK(n == 0);
}

// --------------------------------------------------------------------------
// B-D. Real meshes with the U1 field.
// --------------------------------------------------------------------------
struct Tally {
    std::uint64_t queries = 0, prunedVsFlatMismatch = 0, flatVsU1Mismatch = 0, tieBand = 0;
    std::uint64_t bruteMismatch = 0, maskMismatch = 0, plusInfNonEmpty = 0, overflows = 0;
    std::uint64_t clustersOut = 0, resolvedAbove = 0, frustumClusters = 0;
    std::uint64_t evalsPruned = 0, evalsFlat = 0, boundViolations = 0;
    double maxRowDiff = 0.0;
};

const char* KindName(BoundKind k) { return k == BoundKind::Lipschitz ? "lipschitz" : "node_deviation"; }

void OnMesh(const char* name, const std::vector<Triangle>& tris, std::uint32_t D, BoundKind kind, Tally& t,
            bool printTightness) {
    BoundingBox bounds = TriBox(tris[0]);
    for (const auto& tr : tris) bounds = Union(bounds, TriBox(tr));
    const TriangleClusterSet cs = TriangleClusterSet::Build(tris);
    const std::vector<Vector3> centroids = cs.Centroids();
    const FieldParams params = SyntheticField(D, bounds, 0xC0FFEEull + D);
    const ConditionalSurfaceField field(params, centroids);
    SurfacePrunedQuery q(cs, field);
    q.SetBoundKind(kind);
    CHECK(q.ClusterCount() == cs.Clusters().size());
    CHECK(q.LipschitzX() > 0.0f);

    BruteForceIndex brute;
    const std::vector<BoundingBox> boxes = BoxesOf(cs);
    brute.Build(boxes);

    camera::OrbitParams op;
    op.count = 64;
    const auto poses = camera::OrbitRig::Generate(bounds, op);
    CHECK(poses.size() == 64);

    const std::size_t nc = q.ClusterCount();
    std::vector<float> theta(q.CoeffCount()), fMine(nc), fU1(nc), sortedF(nc);
    std::vector<std::uint32_t> out(nc), flat(nc), masked(nc);
    std::vector<std::size_t> bruteOut;
    bruteOut.reserve(nc);
    std::vector<BoundTightnessLevel> tightSum;

    for (std::size_t pi = 0; pi < poses.size(); ++pi) {
        Camera3D cam = poses[pi].camera;
        if (pi % 2 == 1) cam.fovy = 18.0f; // narrow: the frustum clips part of the mesh
        const Frustum fr = render::MakeFrustumFromCamera(cam, 1.0f, 1e-3f, 1e4f);
        const Vector3 eye = cam.position;
        field.Coefficients(eye, theta);
        q.EvaluateClustersFlat(eye, theta, fMine);
        field.EvaluateUnits(theta, eye, fU1);
        double sAbs = 0.0;
        for (float v : theta) sAbs += std::fabs(v);
        const float tieBand = static_cast<float>(1e-5 * sAbs);
        for (std::size_t j = 0; j < nc; ++j)
            t.maxRowDiff = std::max(t.maxRowDiff, double(std::fabs(fMine[j] - fU1[j])));

        sortedF = fMine;
        std::sort(sortedF.begin(), sortedF.end());
        const float taus[3] = { sortedF[nc / 4], sortedF[nc / 2], sortedF[(3 * nc) / 4] };
        for (float tau : taus) {
            ++t.queries;
            std::uint32_t n = 0, nf = 0, nm = 0;
            CullQueryStats st, stm;
            q.Query(fr, eye, theta, tau, out, n, st);
            q.QueryFlat(fr, eye, theta, tau, flat, nf);
            const auto a = Sorted(out, n);
            const auto b = Sorted(flat, nf);
            if (a != b) ++t.prunedVsFlatMismatch;
            t.overflows += st.stackOverflows;
            t.clustersOut += n;
            t.resolvedAbove += st.UnitsResolvedAbove();
            t.evalsPruned += std::uint64_t(st.nodeEvals) + st.unitEvals;

            // U1 flat (EvaluateUnits) + frustum, outside the tie band.
            std::uint32_t frustumCount = 0;
            for (std::size_t j = 0; j < nc; ++j) {
                if (!fr.Intersects(boxes[j])) continue;
                ++frustumCount;
                const bool u1Front = fU1[j] >= tau;
                const bool mine = std::binary_search(b.begin(), b.end(), static_cast<std::uint32_t>(j));
                if (std::fabs(fU1[j] - tau) <= tieBand) {
                    if (u1Front != mine) ++t.tieBand;
                } else if (u1Front != mine) {
                    ++t.flatVsU1Mismatch;
                }
            }
            t.frustumClusters += frustumCount;
            t.evalsFlat += frustumCount;

            // U2b mask baked at this camera (the bin-centre case).
            const std::vector<std::uint64_t> mask = q.BakeFrontMask(eye, theta, tau);
            q.QueryMasked(fr, mask, masked, nm, stm);
            if (Sorted(masked, nm) != a) ++t.maskMismatch;
            t.overflows += stm.stackOverflows;
        }

        // tau = -inf equals the frustum oracle at cluster granularity.
        {
            std::uint32_t n = 0;
            CullQueryStats st;
            q.Query(fr, eye, theta, -kInf, out, n, st);
            brute.QuerySorted(fr, bruteOut);
            const auto a = Sorted(out, n);
            bool same = a.size() == bruteOut.size();
            for (std::size_t i = 0; same && i < a.size(); ++i) same = a[i] == bruteOut[i];
            if (!same) ++t.bruteMismatch;
            q.Query(fr, eye, theta, kInf, out, n, st);
            if (n != 0) ++t.plusInfNonEmpty;
        }

        // C. Bound soundness per level (median tau).
        const auto levels = q.BoundTightness(fr, eye, theta, taus[1]);
        for (const auto& lv : levels) {
            if (lv.nodes > 0 && lv.meanActualHalfRange > lv.meanBoundHalfWidth * (1.0 + 1e-5) + 1e-6)
                ++t.boundViolations;
            if (tightSum.size() <= lv.depth) tightSum.resize(lv.depth + 1u);
            auto& s = tightSum[lv.depth];
            s.depth = lv.depth;
            s.nodes += lv.nodes;
            s.resolved += lv.resolved;
            s.meanBoundHalfWidth += lv.meanBoundHalfWidth * lv.nodes;
            s.meanActualHalfRange += lv.meanActualHalfRange * lv.nodes;
        }
    }

    // D. Zero allocation on the hot paths (after the warm-up above).
    {
        const Camera3D cam = poses[0].camera;
        const Frustum fr = render::MakeFrustumFromCamera(cam, 1.0f, 1e-3f, 1e4f);
        const std::vector<std::uint64_t> mask = q.BakeFrontMask(cam.position, theta, 0.0f);
        std::uint32_t n = 0;
        CullQueryStats st;
        NOSP_EXPECT_NO_ALLOC(q.Query(fr, cam.position, theta, 0.0f, out, n, st));
        NOSP_EXPECT_NO_ALLOC(q.QueryMasked(fr, mask, out, n, st));
        NOSP_EXPECT_NO_ALLOC(q.QueryFlat(fr, cam.position, theta, 0.0f, out, n));
        NOSP_EXPECT_NO_ALLOC(q.EvaluateClustersFlat(cam.position, theta, fMine));
    }

    std::printf("B: %-12s [%s] %zu tris, %zu clusters, %zu nodes, D=%u, L=%.3f: %llu queries; "
                "pruned!=flat %llu; flat!=U1 %llu (tie-band %llu); tau=-inf!=brute %llu; mask!=pruned %llu; "
                "overflows %llu; max |f_rows - f_U1| %.3g; evals pruned/flat-frustum %.3f; "
                "clusters resolved above leaves %.1f%% of output-decided\n",
                name, KindName(kind), tris.size(), nc, q.NodeCount(), D, double(q.LipschitzX()),
                (unsigned long long)t.queries, (unsigned long long)t.prunedVsFlatMismatch,
                (unsigned long long)t.flatVsU1Mismatch, (unsigned long long)t.tieBand,
                (unsigned long long)t.bruteMismatch, (unsigned long long)t.maskMismatch,
                (unsigned long long)t.overflows, t.maxRowDiff,
                t.evalsFlat ? double(t.evalsPruned) / double(t.evalsFlat) : 0.0,
                t.frustumClusters ? 100.0 * double(t.resolvedAbove) / double(t.frustumClusters) : 0.0);
    if (printTightness) {
        std::printf("C: bound tightness (%s, %s, SYNTHETIC field weights, median tau, 64 poses)\n", name,
                    KindName(kind));
        std::printf("   depth,nodes,resolved_pct,mean_bound_half_width,mean_actual_half_range\n");
        for (const auto& s : tightSum) {
            if (s.nodes == 0) continue;
            std::printf("   %u,%u,%.2f,%.4f,%.4f\n", s.depth, s.nodes, 100.0 * s.resolved / s.nodes,
                        s.meanBoundHalfWidth / s.nodes, s.meanActualHalfRange / s.nodes);
        }
    }
}

void TestMeshes() {
    struct Item { const char* name; std::vector<Triangle> tris; std::uint32_t D; };
    std::vector<Item> meshes;
    const render::MeshLoadResult bunny = render::LoadBunnyMesh();
    CHECK(bunny.ok);
    if (bunny.ok) meshes.push_back({ "bunny", bunny.mesh.triangles, 256 });
    for (const char* rel : { "external/3d/dragon_res4.obj.txt", "external/3d/dragon_res3.obj.txt" }) {
        const std::string path = render::ResolveAssetPath(rel);
        if (path.empty()) {
            std::printf("B: SKIP %s (asset absent; run scripts/fetch_dragon.py)\n", rel);
            continue;
        }
        const render::MeshLoadResult m = render::LoadObjMesh(path);
        CHECK(m.ok);
        if (m.ok) meshes.push_back({ std::string(rel).find("res4") != std::string::npos ? "dragon_res4" : "dragon_res3",
                                     m.mesh.triangles, 64 });
    }
    for (std::size_t i = 0; i < meshes.size(); ++i) {
        Tally byKind[2];
        const BoundKind kinds[2] = { BoundKind::Lipschitz, BoundKind::NodeDeviation };
        for (int k = 0; k < 2; ++k) {
            Tally& t = byKind[k];
            OnMesh(meshes[i].name, meshes[i].tris, meshes[i].D, kinds[k], t, i == 0);
            CHECK(t.prunedVsFlatMismatch == 0);
            CHECK(t.flatVsU1Mismatch == 0);
            CHECK(t.bruteMismatch == 0);
            CHECK(t.maskMismatch == 0);
            CHECK(t.plusInfNonEmpty == 0);
            CHECK(t.overflows == 0);
            CHECK(t.boundViolations == 0);
            CHECK(t.clustersOut > 0);
        }
        // Same sets either way; the deviation bound is never looser than Lipschitz.
        CHECK(byKind[0].clustersOut == byKind[1].clustersOut);
        CHECK(byKind[1].resolvedAbove >= byKind[0].resolvedAbove);
    }
}

// The NodeDeviation bound on the hand-built row (D = 0): |a| * d_n <= |a| * r_n,
// so it resolves at least as much as Lipschitz, with the same set.
void TestHandBuiltDeviation() {
    std::vector<Triangle> tris;
    for (int i = 0; i < 256; ++i) {
        const float x = static_cast<float>(i);
        tris.push_back({ { x, 0.0f, 0.0f }, { x + 0.5f, 0.0f, 0.0f }, { x, 0.5f, 0.0f } });
    }
    ClusterConfig cfg;
    cfg.trianglesPerCluster = 4;
    const TriangleClusterSet cs = TriangleClusterSet::Build(tris, cfg);
    SurfaceRowSource src;
    src.center = { 128.0f, 0.0f, 0.0f };
    src.radius = 128.0f;
    src.lipschitzX = 1.0f;
    SurfacePrunedQuery q(cs.ClusterBvh(), BoxesOf(cs), cs.Centroids(), src);
    Frustum all{};
    const float theta[2] = { 1.0f, 0.0f };
    std::vector<std::uint32_t> out(q.ClusterCount());
    std::uint32_t nL = 0, nD = 0;
    CullQueryStats sL, sD;
    q.Query(all, { 1.0e6f, 0.0f, 0.0f }, theta, 0.1f, out, nL, sL);
    const auto setL = Sorted(out, nL);
    q.SetBoundKind(BoundKind::NodeDeviation);
    q.Query(all, { 1.0e6f, 0.0f, 0.0f }, theta, 0.1f, out, nD, sD);
    CHECK(Sorted(out, nD) == setL);
    CHECK(sD.UnitsResolvedAbove() >= sL.UnitsResolvedAbove());
    CHECK(sD.boundEvals > 0 && sL.boundEvals == 0);
    std::printf("A2: hand-built tau 0.1: lipschitz resolved-above %u (evals %u), node_deviation %u (evals %u)\n",
                sL.UnitsResolvedAbove(), sL.nodeEvals + sL.unitEvals, sD.UnitsResolvedAbove(),
                sD.nodeEvals + sD.unitEvals);
}

} // namespace

int main() {
    TestHandBuilt();
    TestHandBuiltDeviation();
    TestMeshes();
    const int allocFailures = nosp::test::GetFailureCount();
    CHECK(allocFailures == 0);
    std::printf("surface_pruned_query: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}

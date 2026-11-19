// PathWeightedBuilder unit tests (plan_path_specialized_partition.md Stage 3).
// Real bunny only; rays are camera rays from OrbitTrajectory::GreatCircle poses.
// CHECK / Finish come from SvmSurfaceTestUtil.hpp (the repo's plain counter
// pattern); that header defines the CHECK macro, so it is reused instead of a
// second definition.

#include "SvmSurfaceTestUtil.hpp"

#include "nosp/camera/OrbitTrajectory.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/spatial/PathWeightedBuilder.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <limits>
#include <random>
#include <span>
#include <string>
#include <vector>

using namespace nosp::spatial;

namespace {

/// Camera rays from poses [kBegin, kEnd) of a closed great circle of `count`
/// poses (16x16 grid per pose, appended).
std::vector<Ray> ArcRays(const svmtest::Mesh& mesh, int count, int kBegin, int kEnd, float inclinationDeg) {
    nosp::camera::GreatCircleParams gp;
    gp.count = count;
    gp.inclinationDeg = inclinationDeg;
    const auto poses = nosp::camera::OrbitTrajectory::GreatCircle(mesh.bounds, gp);
    std::vector<Ray> all;
    std::vector<Ray> tmp;
    for (int k = kBegin; k < kEnd && k < static_cast<int>(poses.size()); ++k) {
        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(poses[static_cast<std::size_t>(k)].camera, 16,
                                                               1.0f, tmp);
        all.insert(all.end(), tmp.begin(), tmp.end());
    }
    return all;
}

bool SameBytes(const FlatBVH& a, const FlatBVH& b) {
    if (a.nodes.size() != b.nodes.size() || a.primIndices.size() != b.primIndices.size()) return false;
    if (!a.nodes.empty() &&
        std::memcmp(a.nodes.data(), b.nodes.data(), a.nodes.size() * sizeof(BvhNode)) != 0) return false;
    if (!a.primIndices.empty() &&
        std::memcmp(a.primIndices.data(), b.primIndices.data(),
                    a.primIndices.size() * sizeof(std::uint32_t)) != 0) return false;
    return true;
}

bool BoxInside(const BoundingBox& child, const BoundingBox& parent) {
    return child.min.x >= parent.min.x && child.min.y >= parent.min.y && child.min.z >= parent.min.z &&
           child.max.x <= parent.max.x && child.max.y <= parent.max.y && child.max.z <= parent.max.z;
}

struct TreeInfo {
    bool ok = false;
    std::uint32_t leaves = 0;
    std::uint32_t maxLeaf = 0;
    std::uint64_t leafPrims = 0;
};

/// Structural validation: reachability, leaf counts > 0, contiguous disjoint
/// leaf ranges covering primIndices, a permutation of [0, n), child boxes inside
/// the parent box.
TreeInfo Validate(const FlatBVH& t, std::size_t n) {
    TreeInfo info;
    if (t.nodes.empty() || t.primIndices.size() != n) return info;
    std::vector<char> seenPrim(n, 0);
    std::vector<char> covered(n, 0);
    std::vector<char> visited(t.nodes.size(), 0);
    std::vector<std::uint32_t> stack{ 0 };
    bool ok = true;
    while (!stack.empty()) {
        const std::uint32_t i = stack.back();
        stack.pop_back();
        if (i >= t.nodes.size() || visited[i]) { ok = false; continue; }
        visited[i] = 1;
        const BvhNode& nd = t.nodes[i];
        if (nd.count > 0) {
            ++info.leaves;
            info.maxLeaf = std::max<std::uint32_t>(info.maxLeaf, nd.count);
            info.leafPrims += nd.count;
            for (std::uint32_t k = 0; k < nd.count; ++k) {
                const std::size_t pos = static_cast<std::size_t>(nd.leftOrFirst) + k;
                if (pos >= n || covered[pos]) { ok = false; continue; }
                covered[pos] = 1;
                const std::uint32_t p = t.primIndices[pos];
                if (p >= n || seenPrim[p]) { ok = false; continue; }
                seenPrim[p] = 1;
            }
        } else {
            const std::uint32_t l = nd.leftOrFirst;
            if (l + 1 >= t.nodes.size()) { ok = false; continue; }
            if (!BoxInside(t.nodes[l].box, nd.box) || !BoxInside(t.nodes[l + 1].box, nd.box)) ok = false;
            stack.push_back(l);
            stack.push_back(l + 1);
        }
    }
    for (std::size_t i = 0; i < n; ++i) if (!seenPrim[i] || !covered[i]) ok = false;
    for (char v : visited) if (!v) ok = false;
    info.ok = ok;
    return info;
}

FlatBVH BuildSah(const std::vector<Triangle>& tris) {
    BuildArena arena;
    return SplitConstrainedBuilder::BuildDefaultSAH(tris, BuildConfig{}, arena);
}

bool BuildPath(const std::vector<Triangle>& tris, const std::vector<Ray>& rays, const PathBuildConfig& cfg,
               FlatBVH& out, PathBuildStats* stats = nullptr) {
    BuildArena arena;
    std::string err;
    return PathWeightedBuilder::Build(tris, rays, cfg, arena, out, err, stats);
}

void TestAlpha0EqualsSah(const svmtest::Mesh& mesh) {
    const FlatBVH sah = BuildSah(mesh.tris);
    const std::vector<Ray> sets[3] = { {}, ArcRays(mesh, 32, 0, 4, 20.0f), ArcRays(mesh, 16, 0, 16, 35.0f) };
    for (const auto& rays : sets) {
        PathBuildConfig cfg;
        cfg.alpha = 0.0f;
        cfg.kMin = 50; // must be ignored at alpha == 0
        FlatBVH path;
        const bool ok = BuildPath(mesh.tris, rays, cfg, path);
        CHECK(ok);
        CHECK(SameBytes(sah, path));
    }
}

void TestSegmentEntryBruteForce(const svmtest::Mesh& mesh) {
    std::mt19937 rng(20261016u);
    std::uniform_real_distribution<float> u01(0.0f, 1.0f);
    const BoundingBox b = mesh.bounds;
    const float r = mesh.radius;
    auto rnd = [&](float lo, float hi) { return lo + (hi - lo) * u01(rng); };
    int agreeInside = 0;
    for (int iter = 0; iter < 3000; ++iter) {
        BoundingBox box;
        Ray ray;
        ray.position = { rnd(b.min.x - r, b.max.x + r), rnd(b.min.y - r, b.max.y + r),
                         rnd(b.min.z - r, b.max.z + r) };
        if (iter % 5 == 0) { // ray starts inside the box
            const Vector3 h{ rnd(0.01f, 0.5f) * r, rnd(0.01f, 0.5f) * r, rnd(0.01f, 0.5f) * r };
            box.min = { ray.position.x - h.x, ray.position.y - h.y, ray.position.z - h.z };
            box.max = { ray.position.x + h.x, ray.position.y + h.y, ray.position.z + h.z };
        } else {
            const Vector3 p{ rnd(b.min.x, b.max.x), rnd(b.min.y, b.max.y), rnd(b.min.z, b.max.z) };
            const Vector3 q{ rnd(b.min.x, b.max.x), rnd(b.min.y, b.max.y), rnd(b.min.z, b.max.z) };
            box.min = { std::min(p.x, q.x), std::min(p.y, q.y), std::min(p.z, q.z) };
            box.max = { std::max(p.x, q.x), std::max(p.y, q.y), std::max(p.z, q.z) };
        }
        float d[3] = { rnd(-1.0f, 1.0f), rnd(-1.0f, 1.0f), rnd(-1.0f, 1.0f) };
        for (float& c : d) if (u01(rng) < 0.3f) c = 0.0f; // axis-parallel cases
        if (d[0] == 0.0f && d[1] == 0.0f && d[2] == 0.0f) d[0] = 1.0f;
        const float len = std::sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
        ray.direction = { d[0] / len, d[1] / len, d[2] / len };

        const float tFar = 8.0f * r;
        const bool infinite = u01(rng) < 0.25f;
        const float tMax = infinite ? std::numeric_limits<float>::infinity() : rnd(0.0f, 3.0f * r);
        const float tEnd = infinite ? tFar : std::min(tMax, tFar);

        constexpr int kSteps = 4000;
        const float step = tEnd / float(kSteps);
        float minDist = std::numeric_limits<float>::infinity();
        for (int s = 0; s <= kSteps; ++s) {
            const float t = step * float(s);
            const float px = ray.position.x + t * ray.direction.x;
            const float py = ray.position.y + t * ray.direction.y;
            const float pz = ray.position.z + t * ray.direction.z;
            const float dx = std::max(std::max(box.min.x - px, px - box.max.x), 0.0f);
            const float dy = std::max(std::max(box.min.y - py, py - box.max.y), 0.0f);
            const float dz = std::max(std::max(box.min.z - pz, pz - box.max.z), 0.0f);
            minDist = std::min(minDist, std::max(dx, std::max(dy, dz)));
        }
        const bool got = PathWeightedBuilder::SegmentEntersBox(ray, tMax, box);
        // A sample point inside the box proves the segment enters it.
        if (minDist == 0.0f) { CHECK(got); ++agreeInside; }
        // A reported entry must be within one sampling step (|dir| = 1, so each
        // coordinate moves at most `step` per sample) plus float slack of the box.
        if (got) { CHECK(minDist <= step + 1e-4f * r); }
        if (!got) { CHECK(minDist > 0.0f); }
    }
    CHECK(agreeInside > 100); // sanity: the generator produced real entries

    // Hand-built edge cases.
    BoundingBox unit{ { -1.0f, -1.0f, -1.0f }, { 1.0f, 1.0f, 1.0f } };
    CHECK(PathWeightedBuilder::SegmentEntersBox(Ray{ { 0.0f, 0.0f, 0.0f }, { 1.0f, 0.0f, 0.0f } }, 0.0f, unit));
    CHECK(!PathWeightedBuilder::SegmentEntersBox(Ray{ { -3.0f, 0.0f, 0.0f }, { 1.0f, 0.0f, 0.0f } }, 1.0f, unit));
    CHECK(PathWeightedBuilder::SegmentEntersBox(Ray{ { -3.0f, 0.0f, 0.0f }, { 1.0f, 0.0f, 0.0f } }, 2.0f, unit));
    CHECK(PathWeightedBuilder::SegmentEntersBox(Ray{ { -3.0f, 1.0f, 0.0f }, { 1.0f, 0.0f, 0.0f } },
                                                std::numeric_limits<float>::infinity(), unit)); // grazing face
    CHECK(!PathWeightedBuilder::SegmentEntersBox(Ray{ { -3.0f, 1.5f, 0.0f }, { 1.0f, 0.0f, 0.0f } },
                                                 std::numeric_limits<float>::infinity(), unit));
    CHECK(!PathWeightedBuilder::SegmentEntersBox(Ray{ { 3.0f, 0.0f, 0.0f }, { 1.0f, 0.0f, 0.0f } },
                                                 std::numeric_limits<float>::infinity(), unit)); // behind origin
}

void TestColdLeafCap(const svmtest::Mesh& mesh) {
    const std::vector<Ray> rays = ArcRays(mesh, 32, 0, 4, 20.0f);
    // kMin huge: every node is cold, so every leaf is a cold leaf and obeys the cap.
    PathBuildConfig cfg;
    cfg.alpha = 1.0f;
    cfg.kMin = 0xFFFFFFFFu;
    cfg.leafSizeCold = 32;
    FlatBVH t;
    PathBuildStats st;
    CHECK(BuildPath(mesh.tris, rays, cfg, t, &st));
    const TreeInfo info = Validate(t, mesh.tris.size());
    CHECK(info.ok);
    CHECK(info.maxLeaf <= cfg.leafSizeCold);
    CHECK(info.leafPrims == mesh.tris.size());
    CHECK(st.hotLeaves == 0);
    CHECK(st.coldLeaves == info.leaves);
    CHECK(st.coldPrimitives == mesh.tris.size());
    CHECK(st.referenceHits > 0);

    // Mixed hot/cold: stats must stay consistent with the tree.
    cfg.kMin = 20;
    cfg.leafSizeCold = 64;
    PathBuildStats st2;
    FlatBVH t2;
    CHECK(BuildPath(mesh.tris, rays, cfg, t2, &st2));
    const TreeInfo info2 = Validate(t2, mesh.tris.size());
    CHECK(info2.ok);
    CHECK(st2.coldLeaves + st2.hotLeaves == info2.leaves);
    CHECK(st2.coldPrimitives <= info2.leafPrims);
    CHECK(st2.coldLeaves > 0);
}

/// R2 cold cap: plain SAH declines on a node whose centroids all coincide, so the
/// cap must be enforced by the forced median split.
void TestColdCapForcedSplit(const svmtest::Mesh& mesh) {
    PathBuildConfig cfg;
    cfg.alpha = 1.0f;
    cfg.kMin = 0xFFFFFFFFu; // every node is cold
    cfg.leafSizeCold = 4;   // == base.leafSize on the bunny
    const std::uint32_t cap = static_cast<std::uint32_t>(cfg.leafSizeCold);

    // Fixture A: 40 copies of one real bunny triangle. Every centroid coincides
    // (zero extent), so SAH declines at every node and the whole tree comes from
    // the forced split.
    const std::vector<Triangle> same(40, mesh.tris.front());
    FlatBVH a;
    PathBuildStats sa;
    CHECK(BuildPath(same, {}, cfg, a, &sa));
    const TreeInfo infoA = Validate(a, same.size());
    CHECK(infoA.ok);
    CHECK(infoA.maxLeaf <= cap);
    CHECK(infoA.leafPrims == same.size());
    CHECK(infoA.leaves >= same.size() / cap); // a split really happened
    CHECK(sa.hotLeaves == 0);
    CHECK(sa.coldLeaves == infoA.leaves);
    CHECK(sa.coldPrimitives == same.size());

    // Fixture B: the whole bunny plus 40 duplicates of its first triangle. Every
    // leaf stays within the cap, nothing is hot, and each primitive appears once.
    std::vector<Triangle> mixed = mesh.tris;
    mixed.insert(mixed.end(), 40, mesh.tris.front());
    FlatBVH b;
    PathBuildStats sb;
    CHECK(BuildPath(mixed, ArcRays(mesh, 32, 0, 4, 20.0f), cfg, b, &sb));
    const TreeInfo infoB = Validate(b, mixed.size());
    CHECK(infoB.ok);
    CHECK(infoB.maxLeaf <= cap);
    CHECK(infoB.leafPrims == mixed.size());
    CHECK(sb.hotLeaves == 0);
    CHECK(sb.coldLeaves == infoB.leaves);
    CHECK(sb.coldPrimitives == mixed.size());
}

void TestRefusals(const svmtest::Mesh& mesh) {
    BuildArena arena;
    FlatBVH out;
    std::string err;
    const std::span<const Ray> noRays;
    PathBuildConfig cfg;
    cfg.alpha = -0.1f;
    CHECK(!PathWeightedBuilder::Build(mesh.tris, noRays, cfg, arena, out, err));
    CHECK(!err.empty());
    cfg.alpha = 1.1f;
    err.clear();
    CHECK(!PathWeightedBuilder::Build(mesh.tris, noRays, cfg, arena, out, err));
    CHECK(!err.empty());
    cfg = PathBuildConfig{};
    cfg.leafSizeCold = static_cast<std::uint16_t>(cfg.base.leafSize - 1);
    err.clear();
    CHECK(!PathWeightedBuilder::Build(mesh.tris, noRays, cfg, arena, out, err));
    CHECK(!err.empty());
    cfg.leafSizeCold = 65;
    err.clear();
    CHECK(!PathWeightedBuilder::Build(mesh.tris, noRays, cfg, arena, out, err));
    CHECK(!err.empty());
    cfg = PathBuildConfig{};
    err.clear();
    CHECK(!PathWeightedBuilder::Build(std::span<const Triangle>{}, noRays, cfg, arena, out, err));
    CHECK(!err.empty());
    CHECK(out.nodes.empty());
}

void TestFirstHitInvariant(const svmtest::Mesh& mesh) {
    const std::vector<Ray> rays = ArcRays(mesh, 32, 0, 4, 20.0f);
    const FlatBVH sah = BuildSah(mesh.tris);
    std::vector<RayHit> refHits(rays.size());
    (void)TraceRaySet(sah, mesh.tris, rays, std::span<RayHit>(refHits));
    for (const float alpha : { 0.5f, 1.0f }) {
        PathBuildConfig cfg;
        cfg.alpha = alpha;
        FlatBVH path;
        CHECK(BuildPath(mesh.tris, rays, cfg, path));
        std::vector<RayHit> hits(rays.size());
        (void)TraceRaySet(path, mesh.tris, rays, std::span<RayHit>(hits));
        // The closest-hit t is a min over per-triangle intersection results,
        // which do not depend on the tree; only slab pruning could differ, and
        // it can only skip boxes beyond the current best. Expect exact equality;
        // 1e-6 relative is allowed for slab-rounding at box faces.
        std::size_t bad = 0;
        for (std::size_t i = 0; i < rays.size(); ++i) {
            const bool h0 = refHits[i].t >= 0.0f;
            const bool h1 = hits[i].t >= 0.0f;
            if (h0 != h1) { ++bad; continue; }
            if (h0 && std::fabs(hits[i].t - refHits[i].t) > 1e-6f * std::max(1.0f, refHits[i].t)) ++bad;
        }
        CHECK(bad == 0);
    }
}

void TestDeterministic(const svmtest::Mesh& mesh) {
    const std::vector<Ray> rays = ArcRays(mesh, 32, 0, 4, 20.0f);
    PathBuildConfig cfg;
    cfg.alpha = 0.75f;
    cfg.kMin = 3;
    FlatBVH a, b;
    PathBuildStats sa, sb;
    CHECK(BuildPath(mesh.tris, rays, cfg, a, &sa));
    CHECK(BuildPath(mesh.tris, rays, cfg, b, &sb));
    CHECK(SameBytes(a, b));
    CHECK(sa.coldLeaves == sb.coldLeaves && sa.hotLeaves == sb.hotLeaves &&
          sa.coldPrimitives == sb.coldPrimitives && sa.referenceHits == sb.referenceHits);
    // A warm (reused) arena must give the same bytes as a fresh one.
    BuildArena warm;
    std::string err;
    FlatBVH c;
    CHECK(PathWeightedBuilder::Build(mesh.tris, rays, cfg, warm, c, err));
    CHECK(PathWeightedBuilder::Build(mesh.tris, rays, cfg, warm, c, err));
    CHECK(SameBytes(a, c));
}

void TestValidTree(const svmtest::Mesh& mesh) {
    const std::vector<Ray> rays = ArcRays(mesh, 32, 0, 4, 20.0f);
    for (const float alpha : { 0.0f, 0.5f, 1.0f }) {
        PathBuildConfig cfg;
        cfg.alpha = alpha;
        cfg.kMin = 5;
        FlatBVH t;
        CHECK(BuildPath(mesh.tris, rays, cfg, t));
        const TreeInfo info = Validate(t, mesh.tris.size());
        CHECK(info.ok);
        CHECK(info.leafPrims == mesh.tris.size());
    }
    // Empty ray set at alpha > 0: every node cold, still a valid tree.
    PathBuildConfig cfg;
    cfg.alpha = 0.75f;
    FlatBVH t;
    PathBuildStats st;
    CHECK(BuildPath(mesh.tris, {}, cfg, t, &st));
    CHECK(Validate(t, mesh.tris.size()).ok);
    CHECK(st.hotLeaves == 0 && st.coldPrimitives == mesh.tris.size());
}

} // namespace

int main() {
    const svmtest::Mesh mesh = svmtest::Bunny();
    CHECK(!mesh.tris.empty());
    if (mesh.tris.empty()) return svmtest::Finish("path_weighted_builder");

    TestAlpha0EqualsSah(mesh);
    TestSegmentEntryBruteForce(mesh);
    TestColdLeafCap(mesh);
    TestColdCapForcedSplit(mesh);
    TestRefusals(mesh);
    TestFirstHitInvariant(mesh);
    TestDeterministic(mesh);
    TestValidTree(mesh);
    return svmtest::Finish("path_weighted_builder");
}

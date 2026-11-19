// .nosppt unit tests (plan_path_specialized_partition.md, path-tree-cli).
// Real bunny; Train rays from a GreatCircle path (16x16 grid per frame), HalfFrame
// and Jitter probe rays for the parity and seed checks. CHECK / Finish come from
// SvmSurfaceTestUtil.hpp.
//
// Sections: round trip (memory and file), refusals (bad magic, CRC, truncation,
// reserved field and child index with a re-stamped CRC), deterministic build (Train
// and seeded Jitter), BruteForce parity of the first hits.

#include "SvmSurfaceTestUtil.hpp"

#include "nosp/camera/OrbitTrajectory.hpp"
#include "nosp/math/Crc32.hpp"
#include "nosp/spatial/PathRaySet.hpp"
#include "nosp/spatial/PathTreeFile.hpp"
#include "nosp/spatial/PathTreeReport.hpp"
#include "nosp/spatial/PathWeightedBuilder.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <limits>
#include <span>
#include <string>
#include <vector>

using namespace nosp::spatial;
namespace cam = nosp::camera;
namespace fs = std::filesystem;

namespace {

struct Built {
    PathTreeProvenance prov{};
    FlatBVH tree;
    PathRaySet train;
};

std::vector<cam::OrbitPose> CirclePath(const svmtest::Mesh& mesh, int count) {
    cam::GreatCircleParams gp;
    gp.count = count;
    return cam::OrbitTrajectory::GreatCircle(mesh.bounds, gp);
}

/// Builds the path tree on the rays of `poses` in `mode` (grid 16, in-memory path: empty pose hex).
bool BuildTree(const svmtest::Mesh& mesh, const std::vector<cam::OrbitPose>& poses, PathRayMode mode,
               std::uint32_t seed, float alpha, Built& out, std::string& err) {
    PathRayConfig rc;
    rc.gridResolution = 16;
    rc.mode = mode;
    rc.seed = seed;
    if (!PathRaySet::Build(poses, rc, std::string{}, out.train, err)) return false;

    PathBuildConfig cfg;
    cfg.alpha = alpha;
    cfg.kMin = 4;
    cfg.leafSizeCold = 64;
    BuildArena arena;
    if (!PathWeightedBuilder::Build(mesh.tris, out.train.Rays(), cfg, arena, out.tree, err)) return false;

    out.prov = PathTreeProvenance{};
    out.prov.meshSha256.fill(0xAB);  // test provenance: no mesh is hashed here
    out.prov.poseSha256.fill(0xCD);
    out.prov.trainRayFp = out.train.Fingerprint();
    out.prov.alpha = cfg.alpha;
    out.prov.kMin = cfg.kMin;
    out.prov.leafSizeCold = cfg.leafSizeCold;
    out.prov.leafSize = cfg.base.leafSize;
    out.prov.binCount = cfg.base.binCount;
    out.prov.maxDepth = cfg.base.maxDepth;
    out.prov.traversalCost = cfg.base.traversalCost;
    out.prov.intersectionCost = cfg.base.intersectionCost;
    out.prov.gridResolution = rc.gridResolution;
    out.prov.frameCount = out.train.FrameCount();
    return true;
}

bool SameTree(const FlatBVH& a, const FlatBVH& b) {
    if (a.nodes.size() != b.nodes.size() || a.primIndices.size() != b.primIndices.size()) return false;
    if (!a.nodes.empty() &&
        std::memcmp(a.nodes.data(), b.nodes.data(), a.nodes.size() * sizeof(BvhNode)) != 0) return false;
    if (!a.primIndices.empty() &&
        std::memcmp(a.primIndices.data(), b.primIndices.data(),
                    a.primIndices.size() * sizeof(std::uint32_t)) != 0) return false;
    return true;
}

/// Recomputes the trailing CRC after a deliberate edit, so only the edit is refused.
void Restamp(std::vector<std::byte>& b) {
    const std::size_t payload = b.size() - 4;
    const std::uint32_t crc = nosp::math::Crc32(std::span<const std::byte>(b.data(), payload));
    for (std::size_t i = 0; i < 4; ++i) b[payload + i] = static_cast<std::byte>((crc >> (8 * i)) & 0xFFu);
}

void PutU32At(std::vector<std::byte>& b, std::size_t at, std::uint32_t v) {
    for (std::size_t i = 0; i < 4; ++i) b[at + i] = static_cast<std::byte>((v >> (8 * i)) & 0xFFu);
}

void TestRoundTrip(const svmtest::Mesh& mesh) {
    Built built;
    std::string err;
    CHECK(BuildTree(mesh, CirclePath(mesh, 24), PathRayMode::Train, 0, 0.75f, built, err));
    if (built.tree.nodes.empty()) return;
    CHECK(HasUsableRoot(built.tree));

    const std::vector<std::byte> bytes = EncodePathTree(built.prov, built.tree);
    CHECK(!bytes.empty());
    CHECK(bytes.size() == PathTreeFileSize(built.tree));

    PathTreeProvenance prov2;
    FlatBVH tree2;
    CHECK(DecodePathTree(bytes, prov2, tree2, err));
    CHECK(prov2 == built.prov);
    CHECK(SameTree(tree2, built.tree));
    CHECK(EncodePathTree(prov2, tree2) == bytes);

    const fs::path file = fs::temp_directory_path() / "nosp_path_tree_file_roundtrip.nosppt";
    CHECK(SavePathTree(file, built.prov, built.tree, err));
    PathTreeProvenance prov3;
    FlatBVH tree3;
    CHECK(LoadPathTree(file, prov3, tree3, err));
    CHECK(prov3 == built.prov);
    CHECK(SameTree(tree3, built.tree));
    std::error_code ec;
    fs::remove(file, ec);
}

void TestRefusals(const svmtest::Mesh& mesh) {
    Built built;
    std::string err;
    CHECK(BuildTree(mesh, CirclePath(mesh, 24), PathRayMode::Train, 0, 0.75f, built, err));
    if (built.tree.nodes.empty()) return;
    const std::vector<std::byte> good = EncodePathTree(built.prov, built.tree);
    const std::size_t nodesAt = kPathTreeHeaderBytes;

    PathTreeProvenance prov;
    FlatBVH tree;
    const PathTreeProvenance untouched = prov;

    // Bad magic.
    {
        std::vector<std::byte> b = good;
        b[0] = std::byte{ 'X' };
        CHECK(!DecodePathTree(b, prov, tree, err));
        CHECK(prov == untouched && tree.nodes.empty());
    }
    // CRC: one flipped payload byte (node area), CRC left stale.
    {
        std::vector<std::byte> b = good;
        b[nodesAt + 5] = static_cast<std::byte>(std::to_integer<unsigned>(b[nodesAt + 5]) ^ 0x01u);
        CHECK(!DecodePathTree(b, prov, tree, err));
        CHECK(err.find("CRC") != std::string::npos);
        CHECK(prov == untouched && tree.nodes.empty());
    }
    // Truncation.
    {
        std::vector<std::byte> b(good.begin(), good.end() - 1);
        CHECK(!DecodePathTree(b, prov, tree, err));
    }
    // Reserved header field, CRC re-stamped: only the reserved check can refuse it.
    {
        std::vector<std::byte> b = good;
        b[20] = std::byte{ 1 };
        Restamp(b);
        CHECK(!DecodePathTree(b, prov, tree, err));
        CHECK(err.find("reserved") != std::string::npos);
    }
    // Root child index outside the node array, CRC re-stamped.
    {
        std::vector<std::byte> b = good;
        PutU32At(b, nodesAt + 24, 0xFFFFFFF0u);
        Restamp(b);
        CHECK(!DecodePathTree(b, prov, tree, err));
        CHECK(prov == untouched && tree.nodes.empty());
    }
    // Good bytes still decode after all the refusals above (nothing shared was touched).
    CHECK(DecodePathTree(good, prov, tree, err));
    CHECK(prov == built.prov);
}

void TestDeterminism(const svmtest::Mesh& mesh) {
    std::string err;
    Built a, b;
    CHECK(BuildTree(mesh, CirclePath(mesh, 24), PathRayMode::Train, 0, 0.75f, a, err));
    CHECK(BuildTree(mesh, CirclePath(mesh, 24), PathRayMode::Train, 0, 0.75f, b, err));
    CHECK(EncodePathTree(a.prov, a.tree) == EncodePathTree(b.prov, b.tree));

    // Seeded path: jittered rays for seed 7 build the same bytes twice; seed 8 is a different ray set.
    Built j7a, j7b, j8;
    CHECK(BuildTree(mesh, CirclePath(mesh, 24), PathRayMode::Jitter, 7, 0.75f, j7a, err));
    CHECK(BuildTree(mesh, CirclePath(mesh, 24), PathRayMode::Jitter, 7, 0.75f, j7b, err));
    CHECK(BuildTree(mesh, CirclePath(mesh, 24), PathRayMode::Jitter, 8, 0.75f, j8, err));
    CHECK(EncodePathTree(j7a.prov, j7a.tree) == EncodePathTree(j7b.prov, j7b.tree));
    CHECK(j7a.prov.trainRayFp == j7b.prov.trainRayFp);
    CHECK(j7a.prov.trainRayFp != j8.prov.trainRayFp);
}

void TestBruteParity(const svmtest::Mesh& mesh) {
    std::string err;
    const std::vector<cam::OrbitPose> path = CirclePath(mesh, 24);
    Built built;
    CHECK(BuildTree(mesh, path, PathRayMode::Train, 0, 0.75f, built, err));
    if (built.tree.nodes.empty()) return;

    const std::vector<std::byte> bytes = EncodePathTree(built.prov, built.tree);
    PathTreeProvenance prov2;
    FlatBVH decoded;
    CHECK(DecodePathTree(bytes, prov2, decoded, err));

    // Probe rays: held-out midpoints of the first 8 poses (HalfFrame, 7 frames x 256 rays).
    const std::vector<cam::OrbitPose> head(path.begin(), path.begin() + 8);
    PathRayConfig hc;
    hc.gridResolution = 16;
    hc.mode = PathRayMode::HalfFrame;
    PathRaySet probe;
    CHECK(PathRaySet::Build(head, hc, std::string{}, probe, err));
    const std::span<const Ray> rays = probe.Rays();
    if (rays.empty()) return;

    const std::span<const Triangle> tris(mesh.tris);
    std::vector<RayHit> hits(rays.size());
    std::vector<RayHit> hits2(rays.size());
    (void)TraceRaySet(built.tree, tris, rays, hits);
    (void)TraceRaySet(decoded, tris, rays, hits2);

    std::size_t mismatches = 0;
    std::size_t hitCount = 0;
    std::size_t decodeMismatches = 0;
    for (std::size_t i = 0; i < rays.size(); ++i) {
        // Brute force: closest positive hit over every triangle.
        float best = std::numeric_limits<float>::infinity();
        for (const Triangle& tri : tris) {
            const float t = nosp::spatial::detail::TriIntersect(tri, rays[i]);
            if (t >= 0.0f && t < best) best = t;
        }
        const bool bruteHit = std::isfinite(best);
        const bool treeHit = hits[i].t >= 0.0f;
        if (treeHit) ++hitCount;
        if (treeHit != bruteHit ||
            (bruteHit && std::fabs(hits[i].t - best) > 1e-5f * std::max(1.0f, best))) {
            ++mismatches;
        }
        if (hits[i].t != hits2[i].t) ++decodeMismatches;
    }
    CHECK(hitCount > 0);
    CHECK(mismatches == 0);
    CHECK(decodeMismatches == 0);
}

// Pure report helpers (PathTreeReport.hpp): alpha list, ratio, leaf-depth histogram.
void TestReportHelpers(const svmtest::Mesh& mesh) {
    std::vector<double> a;
    std::string err;
    CHECK(ParseAlphaList("0,0.25,0.75,1", a, err));
    CHECK(a.size() == 4 && a[1] == 0.25 && a[3] == 1.0);
    CHECK(ParseAlphaList("0.5", a, err) && a.size() == 1);
    CHECK(!ParseAlphaList("", a, err) && a.empty());
    CHECK(!ParseAlphaList("0.5,", a, err));
    CHECK(!ParseAlphaList(",0.5", a, err));
    CHECK(!ParseAlphaList("0.5,x", a, err));
    CHECK(!ParseAlphaList("0.5,1.5", a, err));
    CHECK(!ParseAlphaList("-0.1", a, err));
    CHECK(!ParseAlphaList("nan", a, err));

    double r = -1.0;
    CHECK(CostRatio(3.0, 4.0, r) && r == 0.75);
    CHECK(!CostRatio(3.0, 0.0, r) && r == 0.75);
    CHECK(!CostRatio(3.0, -1.0, r));
    CHECK(CsvRatio(1.0, 0.0).empty());
    CHECK(!CsvRatio(1.0, 2.0).empty());

    // Hand-built preorder tree: root -> (leaf[2 prims], inner -> (leaf[3], leaf[1])).
    FlatBVH t;
    t.nodes.resize(5);
    t.nodes[0].leftOrFirst = 1; t.nodes[0].count = 0;
    t.nodes[1].leftOrFirst = 0; t.nodes[1].count = 2;
    t.nodes[2].leftOrFirst = 3; t.nodes[2].count = 0;
    t.nodes[3].leftOrFirst = 2; t.nodes[3].count = 3;
    t.nodes[4].leftOrFirst = 5; t.nodes[4].count = 1;
    const std::vector<DepthBin> h = LeafDepthHistogram(t);
    CHECK(h.size() == 3);
    if (h.size() == 3) {
        CHECK(h[0].leafCount == 0 && h[1].leafCount == 1 && h[1].primCount == 2);
        CHECK(h[2].leafCount == 2 && h[2].primCount == 4 && h[2].depth == 2);
    }
    CHECK(HistogramLeafTotal(h) == 3 && HistogramMaxDepth(h) == 2);
    CHECK(LeafDepthHistogram(FlatBVH{}).empty());

    // Real tree: every primitive lands in exactly one leaf.
    BuildArena arena;
    FlatBVH sah;
    SplitConstrainedBuilder::BuildDefaultSAH(mesh.tris, BuildConfig{}, arena, sah);
    const std::vector<DepthBin> hs = LeafDepthHistogram(sah);
    std::uint64_t prims = 0;
    for (const DepthBin& b : hs) prims += b.primCount;
    CHECK(prims == sah.primIndices.size());
}

} // namespace

int main() {
    const svmtest::Mesh mesh = svmtest::Bunny();
    CHECK(!mesh.tris.empty());
    if (mesh.tris.empty()) return svmtest::Finish("path_tree_file");

    TestRoundTrip(mesh);
    TestRefusals(mesh);
    TestDeterminism(mesh);
    TestBruteParity(mesh);
    TestReportHelpers(mesh);
    return svmtest::Finish("path_tree_file");
}

// test_occluder_selection — lossless two-pass occlusion culling (plan_svm_curved_occlusion_split.md
// Stage 3 Item 12).
//
//   A  Select: each source picks exactly the clusters its rule names; DepthHeuristic
//      picks the nearest ceil(q * m); cold-start fallbacks are flagged; a missing
//      input yields 0 occluders and missingInput, never a guess.
//   B  Hand-built scene with exact Hi-Z: the oracle source reaches E = 1 (only the
//      visible clusters are drawn); no occluders draw everything (E = V / candidates).
//   C  Real meshes (bunny, dragon_res4, stacked plates) x 64 orbit poses x all eight
//      sources: P = 0 on EVERY frame (pixel-identical ID buffers), counts identical
//      on a repeated run, zero allocation in Select and RunTwoPass.
//
// The Curved / Hybrid / KnnLookup arms are driven here by a deterministic
// ARBITRARY per-cluster key and vote (hash of the cluster id and pose). That is a
// correctness test: losslessness must hold for ANY key. It is not evidence about
// the trained field, and no number from this file feeds a gate.

#include "nosp/spatial/OccluderSelection.hpp"
#include "nosp/spatial/TriangleClusterSet.hpp"
#include "nosp/spatial/VisibilityIdBuffer.hpp"
#include "nosp/spatial/ViewpointMetricProfiler.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/MeshAsset.hpp"

#include "../NoAllocTestHarness.hpp"

#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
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

constexpr std::array<OccluderSource, kOccluderSourceCount> kSources = {
    OccluderSource::None, OccluderSource::Temporal, OccluderSource::DepthHeuristic, OccluderSource::Planar,
    OccluderSource::Curved, OccluderSource::KnnLookup, OccluderSource::Oracle, OccluderSource::HybridTemporalCurved,
};

std::uint32_t Hash(std::uint32_t a, std::uint32_t b) {
    std::uint32_t h = a * 0x9E3779B1u ^ (b + 0x7F4A7C15u + (a << 6) + (a >> 2));
    h ^= h >> 16;
    h *= 0x85EBCA6Bu;
    h ^= h >> 13;
    h *= 0xC2B2AE35u;
    h ^= h >> 16;
    return h;
}

// --------------------------------------------------------------------------
void TestSelect() {
    const std::vector<std::uint8_t> cand = { 1, 1, 0, 1, 1, 1 };
    const std::vector<float> depth = { 0.9f, 0.1f, 0.0f, 0.5f, 0.3f, 0.7f };
    const std::vector<float> key = { 1.0f, -1.0f, 5.0f, 0.5f, 0.0f, -0.1f };
    const std::vector<std::uint8_t> prev = { 0, 1, 1, 0, 0, 1 };
    const std::vector<std::uint8_t> vote = { 1, 0, 1, 1, 0, 0 };
    const std::vector<std::uint8_t> oracle = { 0, 1, 1, 0, 1, 0 };
    std::vector<std::uint32_t> rank(6), out(6);
    OccluderInputs in{ cand, depth, key, prev, vote, oracle };
    OccluderParams p;
    p.depthFraction = 0.4f; // ceil(0.4 * 5) = 2 nearest candidates: 1 (0.1), 4 (0.3)
    p.planarT = 0.5f;
    p.curvedTau = 0.0f;
    auto run = [&](OccluderSource s, const OccluderInputs& inputs) {
        const SelectResult r = OccluderSelection::Select(s, inputs, p, rank, out);
        return std::make_pair(r, std::vector<std::uint32_t>(out.begin(), out.begin() + r.count));
    };
    using V = std::vector<std::uint32_t>;
    CHECK(run(OccluderSource::None, in).second.empty());
    CHECK(run(OccluderSource::Temporal, in).second == (V{ 1, 5 }));
    CHECK(run(OccluderSource::DepthHeuristic, in).second == (V{ 1, 4 }));
    CHECK(run(OccluderSource::Planar, in).second == (V{ 1, 3, 4 }));
    CHECK(run(OccluderSource::Curved, in).second == (V{ 0, 3, 4 }));
    CHECK(run(OccluderSource::KnnLookup, in).second == (V{ 0, 3 }));
    CHECK(run(OccluderSource::Oracle, in).second == (V{ 1, 4 }));
    CHECK(run(OccluderSource::HybridTemporalCurved, in).second == (V{ 0, 1, 3, 4, 5 }));

    OccluderInputs cold = in;
    cold.prevVisible = {};
    auto t = run(OccluderSource::Temporal, cold);
    CHECK(t.first.fellBack && t.second == (V{ 1, 4 }));
    auto h = run(OccluderSource::HybridTemporalCurved, cold);
    CHECK(h.first.fellBack && h.second == (V{ 0, 3, 4 }));

    OccluderInputs missing = in;
    missing.curvedKey = {};
    auto m = run(OccluderSource::Curved, missing);
    CHECK(m.first.missingInput && m.first.count == 0);

    p.depthFraction = 1.0f;
    CHECK(run(OccluderSource::DepthHeuristic, in).second == (V{ 0, 1, 3, 4, 5 }));
    p.depthFraction = 0.0f;
    CHECK(run(OccluderSource::DepthHeuristic, in).second.empty());

    CHECK(std::string(OccluderSourceName(OccluderSource::HybridTemporalCurved)) == "hybrid_temporal_curved");
    std::printf("A: Select rules, fallbacks, missing inputs: done\n");
}

// --------------------------------------------------------------------------
std::vector<Triangle> Quad(float x0, float y0, float x1, float y1, float z) {
    return { { { x0, y0, z }, { x1, y0, z }, { x1, y1, z } }, { { x0, y0, z }, { x1, y1, z }, { x0, y1, z } } };
}

void TestHandBuiltOracle() {
    // Camera at the origin looking down -Z. Cluster 0: a wall at z = -5 wider than
    // the view. Clusters 1..3: small quads behind it (hidden). Cluster 4: a small
    // quad in front (visible).
    std::vector<Triangle> tris;
    std::vector<std::uint32_t> clusterOf;
    std::vector<BoundingBox> boxes;
    auto add = [&](const std::vector<Triangle>& q, std::uint32_t c) {
        BoundingBox b{ q[0].v0, q[0].v0 };
        for (const auto& t : q) {
            tris.push_back(t);
            clusterOf.push_back(c);
            for (const Vector3& v : { t.v0, t.v1, t.v2 }) {
                b.min = { std::min(b.min.x, v.x), std::min(b.min.y, v.y), std::min(b.min.z, v.z) };
                b.max = { std::max(b.max.x, v.x), std::max(b.max.y, v.y), std::max(b.max.z, v.z) };
            }
        }
        boxes.push_back(b);
    };
    add(Quad(-50, -50, 50, 50, -5), 0);
    add(Quad(-1, -1, 0, 0, -8), 1);
    add(Quad(0.5f, 0.5f, 1.5f, 1.5f, -9), 2);
    add(Quad(-2, 1, -1, 2, -7), 3);
    add(Quad(-0.5f, -0.5f, 0.5f, 0.5f, -3), 4);

    const ViewFrame frame = VisibilityIdBuffer::MakeFrame({ 0, 0, 0 }, { 0, 0, -1 }, { 0, 1, 0 }, 60.0f, 0.1f, 100.0f);
    CHECK(frame.valid);
    const IdBufferConfig cfg{ 64 };
    std::vector<std::uint32_t> fullIds(VisibilityIdBuffer::RequiredPixels(cfg));
    std::vector<float> fullDepth(fullIds.size());
    CHECK(VisibilityIdBuffer::Render(tris, frame, cfg, IdBufferView{ fullIds, fullDepth, cfg.resolution }));

    TwoPassScratch scratch;
    scratch.Allocate(tris.size(), boxes.size(), cfg.resolution);
    const ClusterView view{ clusterOf, boxes };
    const std::vector<std::uint8_t> cand(boxes.size(), 1);
    std::vector<std::uint8_t> vis(boxes.size());
    ClusterVisibilityFromIds(fullIds, clusterOf, vis);
    CHECK((vis == std::vector<std::uint8_t>{ 1, 0, 0, 0, 1 }));

    const std::vector<std::uint32_t> oracleO = { 0, 4 };
    const TwoPassCounts exact = RunTwoPass(tris, view, frame, cfg, oracleO, cand, fullIds, scratch, { true });
    CHECK(exact.lossless && exact.visible == 2 && exact.n1 == 2 && exact.w1 == 0);
    CHECK(exact.n2Tested == 3 && exact.n2Drawn == 0 && exact.efficiency == 1.0);
    const TwoPassCounts coarse = RunTwoPass(tris, view, frame, cfg, oracleO, cand, fullIds, scratch);
    CHECK(coarse.lossless && coarse.n2Drawn >= exact.n2Drawn);

    const TwoPassCounts none = RunTwoPass(tris, view, frame, cfg, {}, cand, fullIds, scratch);
    CHECK(none.lossless && none.n1 == 0 && none.n2Drawn == 5 && none.efficiency == 2.0 / 5.0);

    // A wasted occluder (hidden cluster 2 in pass 1) is counted, and still lossless.
    const std::vector<std::uint32_t> wasteful = { 0, 2, 4 };
    const TwoPassCounts w = RunTwoPass(tris, view, frame, cfg, wasteful, cand, fullIds, scratch, { true });
    CHECK(w.lossless && w.w1 == 1 && w.drawn == 3);

    // Only the in-front quad as occluder: the wall must survive pass 2.
    const std::vector<std::uint32_t> partial = { 4 };
    const TwoPassCounts p = RunTwoPass(tris, view, frame, cfg, partial, cand, fullIds, scratch, { true });
    CHECK(p.lossless && p.n2Drawn >= 1);

    // Short scratch refuses (counts zeroed, not lossless).
    TwoPassScratch small;
    small.Allocate(1, 1, 4);
    CHECK(!RunTwoPass(tris, view, frame, cfg, oracleO, cand, fullIds, small).lossless);
    std::printf("B: hand-built oracle E = %.3f (exact Hi-Z), none E = %.3f\n", exact.efficiency, none.efficiency);
}

// --------------------------------------------------------------------------
std::vector<Triangle> StackedPlates() {
    std::vector<Triangle> tris;
    for (int k = 0; k < 6; ++k) {
        const float y = -0.5f + 0.2f * float(k);
        const int n = 12;
        for (int i = 0; i < n; ++i) {
            for (int j = 0; j < n; ++j) {
                const float x0 = -1 + 2.0f * float(i) / n, x1 = -1 + 2.0f * float(i + 1) / n;
                const float z0 = -1 + 2.0f * float(j) / n, z1 = -1 + 2.0f * float(j + 1) / n;
                tris.push_back({ { x0, y, z0 }, { x1, y, z0 }, { x1, y, z1 } });
                tris.push_back({ { x0, y, z0 }, { x1, y, z1 }, { x0, y, z1 } });
            }
        }
    }
    return tris;
}

struct MeshTally {
    std::uint64_t frames = 0, lossyFrames = 0, rasterFailures = 0, determinismMismatches = 0;
    std::array<double, kOccluderSourceCount> sumE{};
};

void RunMesh(const char* name, const std::vector<Triangle>& tris, MeshTally& tally) {
    const TriangleClusterSet set = TriangleClusterSet::Build(tris);
    const std::vector<BoundingBox> boxes = ClusterBoxes(set);
    const ClusterView view{ set.ClusterOfTriangle(), boxes };
    const std::size_t nc = boxes.size();

    BoundingBox bounds = boxes.front();
    for (const auto& b : boxes) {
        bounds.min = { std::min(bounds.min.x, b.min.x), std::min(bounds.min.y, b.min.y), std::min(bounds.min.z, b.min.z) };
        bounds.max = { std::max(bounds.max.x, b.max.x), std::max(bounds.max.y, b.max.y), std::max(bounds.max.z, b.max.z) };
    }
    camera::OrbitParams op;
    op.count = 64;
    const auto poses = camera::OrbitRig::Generate(bounds, op);
    CHECK(poses.size() == 64);

    const IdBufferConfig cfg{ 64 };
    std::vector<std::uint32_t> fullIds(VisibilityIdBuffer::RequiredPixels(cfg));
    std::vector<float> fullDepth(fullIds.size());
    TwoPassScratch scratch;
    scratch.Allocate(tris.size(), nc, cfg.resolution);
    std::vector<std::uint8_t> cand(nc), oracle(nc), prev(nc), vote(nc);
    std::vector<float> depth(nc), key(nc);
    std::vector<std::uint32_t> rank(nc), occ(nc);
    bool havePrev = false;
    nosp::test::WarmUpAllocator();

    for (std::size_t pi = 0; pi < poses.size(); ++pi) {
        const Frustum fr = render::MakeFrustumFromCamera(poses[pi].camera, 1.0f, 1e-3f, 1e4f);
        ViewFrame frame;
        CHECK(ViewpointMetricProfiler::RecoverViewFrame(fr, frame));
        CHECK(VisibilityIdBuffer::Render(tris, frame, cfg, IdBufferView{ fullIds, fullDepth, cfg.resolution }));
        FrustumCandidates(fr, boxes, cand);
        NormalizedClusterDepth(frame, boxes, cand, depth);
        ClusterVisibilityFromIds(fullIds, set.ClusterOfTriangle(), oracle);
        for (std::size_t c = 0; c < nc; ++c) {
            const std::uint32_t h = Hash(std::uint32_t(c), std::uint32_t(pi));
            key[c] = float(h & 0xFFFF) / 65535.0f - 0.5f; // arbitrary key, see file header
            vote[c] = std::uint8_t((h >> 16) & 1u);
        }
        OccluderInputs in{ cand, depth, key, havePrev ? std::span<const std::uint8_t>(prev) : std::span<const std::uint8_t>{},
                           vote, oracle };
        OccluderParams params;
        for (std::size_t s = 0; s < kSources.size(); ++s) {
            SelectResult sel;
            TwoPassCounts counts;
            NOSP_EXPECT_NO_ALLOC({ sel = OccluderSelection::Select(kSources[s], in, params, rank, occ); });
            const std::span<const std::uint32_t> o(occ.data(), sel.count);
            NOSP_EXPECT_NO_ALLOC({ counts = RunTwoPass(tris, view, frame, cfg, o, cand, fullIds, scratch); });
            CHECK(!sel.missingInput);
            ++tally.frames;
            if (!counts.rasterOk) ++tally.rasterFailures;
            if (!counts.lossless) {
                ++tally.lossyFrames;
                std::fprintf(stderr, "LOSSY %s pose %zu source %s: %llu px\n", name, pi, OccluderSourceName(kSources[s]),
                             (unsigned long long)counts.lostPixels);
            }
            tally.sumE[s] += counts.efficiency;
            // Determinism: the same frame again gives identical counts.
            const TwoPassCounts again = RunTwoPass(tris, view, frame, cfg, o, cand, fullIds, scratch);
            if (again.n1 != counts.n1 || again.n2Drawn != counts.n2Drawn || again.n2Tested != counts.n2Tested ||
                again.w1 != counts.w1 || again.lostPixels != counts.lostPixels) {
                ++tally.determinismMismatches;
            }
            if (kSources[s] == OccluderSource::Oracle) CHECK(counts.w1 == 0);
        }
        prev = oracle; // Temporal: this frame's visible set feeds the next pose
        havePrev = true;
    }
    std::printf("C: %-15s %zu tris, %zu clusters: %llu frames, lossy %llu, raster failures %llu; mean E:",
                name, tris.size(), nc, (unsigned long long)tally.frames, (unsigned long long)tally.lossyFrames,
                (unsigned long long)tally.rasterFailures);
    for (std::size_t s = 0; s < kSources.size(); ++s) {
        std::printf(" %s=%.3f", OccluderSourceName(kSources[s]), tally.sumE[s] / double(poses.size()));
    }
    std::printf("\n");
}

void TestMeshes() {
    struct Item { const char* name; std::vector<Triangle> tris; };
    std::vector<Item> meshes;
    const render::MeshLoadResult bunny = render::LoadBunnyMesh();
    CHECK(bunny.ok);
    if (bunny.ok) meshes.push_back({ "bunny", bunny.mesh.triangles });
    const std::string dragonPath = render::ResolveAssetPath("external/3d/dragon_res4.obj.txt");
    if (dragonPath.empty()) {
        std::printf("C: SKIP dragon_res4 (asset absent; run scripts/fetch_dragon.py)\n");
    } else {
        const render::MeshLoadResult dragon = render::LoadObjMesh(dragonPath);
        CHECK(dragon.ok);
        if (dragon.ok) meshes.push_back({ "dragon_res4", dragon.mesh.triangles });
    }
    meshes.push_back({ "stacked_plates", StackedPlates() });
    for (const auto& m : meshes) {
        MeshTally t;
        RunMesh(m.name, m.tris, t);
        CHECK(t.frames == 64 * kSources.size());
        CHECK(t.lossyFrames == 0);
        CHECK(t.rasterFailures == 0);
        CHECK(t.determinismMismatches == 0);
    }
}

} // namespace

int main() {
    TestSelect();
    TestHandBuiltOracle();
    TestMeshes();
    CHECK(nosp::test::GetFailureCount() == 0);
    std::printf("occluder_selection: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}

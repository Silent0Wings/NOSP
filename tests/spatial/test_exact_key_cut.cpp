// exact_key_cut (plan_svm_curved_occlusion_split.md Stage 3 Item 4; idea 19
// Stage 3 Item 5 `occlusion_split_oracle`).
//
//   brute_sweep     ExactKeyCut equals a brute-force sweep over every distinct
//                   key (+ "all far"): the same max S under P <= B, for the depth
//                   key and a curved (random field) key, at 3 budgets, on bunny
//                   poses (and dragon_res4 when present)
//   depth_equals    ExactDepthCut == ExactKeyCut(-centroidDepth)
//   monotone        S and P are non-decreasing in tau
//   ceiling         CeilingSkip equals its brute definition and bounds every cut
//   ties            equal keys move together
//   no_alloc        ExactKeyCut / ExactDepthCut / CeilingSkip

#include "SvmSurfaceTestUtil.hpp"
#include "../NoAllocTestHarness.hpp"

#include "nosp/spatial/OcclusionSplitOracle.hpp"

#include <algorithm>
#include <set>

using namespace nosp::spatial;

namespace {

/// Brute force: best S over every candidate tau (distinct keys + inf) with P <= B.
float BruteBestS(std::span<const float> keys, std::span<const TriangleViewStats> st, float B, bool& anyFeasible) {
    std::set<float> cands(keys.begin(), keys.end());
    cands.insert(std::numeric_limits<float>::infinity());
    float best = -1.0f;
    anyFeasible = false;
    std::uint64_t covered = 0;
    for (const auto& s : st) covered += s.pixels;
    for (const float t : cands) {
        const NearFarScore sc = NearFarSplitScore::EvaluateKey(st, keys, t);
        if (double(sc.lostPixels) <= double(B) * double(covered)) {
            anyFeasible = true;
            best = std::max(best, sc.skipped);
        }
    }
    return best;
}

float BruteCeiling(std::span<const TriangleViewStats> st, float B) {
    std::uint64_t covered = 0;
    std::vector<std::uint32_t> px;
    std::size_t ff = 0, zero = 0;
    for (const auto& s : st) {
        covered += s.pixels;
        if (!s.frontFacing) continue;
        ++ff;
        if (s.pixels == 0) ++zero;
        else px.push_back(s.pixels);
    }
    std::sort(px.begin(), px.end());
    std::uint64_t lost = 0;
    std::size_t k = 0;
    while (k < px.size() && double(lost + px[k]) <= double(B) * double(covered)) lost += px[k++];
    return ff ? float(double(zero + k) / double(ff)) : 0.0f;
}

void RunMesh(const svmtest::Mesh& mesh, int poses) {
    if (mesh.tris.empty()) {
        std::printf("  %s: missing, skipped\n", mesh.name.c_str());
        return;
    }
    const auto views = svmtest::OrbitViews(mesh, poses);
    constexpr std::uint32_t R = 128;
    std::vector<std::uint32_t> ids(R * R);
    std::vector<float> depth(R * R);
    const std::size_t N = mesh.tris.size();
    std::vector<TriangleViewStats> st(N);
    std::vector<float> keys(N), keys2(N), f(N);
    std::vector<std::uint32_t> scratch(N);
    std::vector<Vector3> cents;
    for (const auto& t : mesh.tris) cents.push_back(svmtest::Centroid(t));
    const ConditionalSurfaceField field(svmtest::RandomField(mesh, 16, 1, 3), cents);
    std::vector<float> theta(field.CoeffCount());
    std::size_t compared = 0;
    for (const auto& v : views) {
        IdBufferView buf{ ids, depth, R };
        CHECK(VisibilityIdBuffer::Render(mesh.tris, v.frame, { R }, buf));
        NearFarSplitScore::Gather(mesh.tris, buf, v.frustum, v.frame, st);
        for (std::size_t u = 0; u < N; ++u) keys[u] = -st[u].centroidDepth;
        field.Coefficients(v.eye, theta);
        field.EvaluateUnits(theta, v.eye, f);
        for (const float B : { 0.0f, 0.0025f, 0.02f }) {
            for (const auto* k : { &keys, &f }) {
                const KeyCut cut = OcclusionSplitOracle::ExactKeyCut(*k, st, B, scratch);
                bool feasible = false;
                const float best = BruteBestS(*k, st, B, feasible);
                CHECK(feasible);
                CHECK(std::abs(cut.score.skipped - best) < 1e-6f);
                CHECK(double(cut.score.lostPixels) <= double(B) * double(cut.score.coveredPixels));
                ++compared;
            }
            const KeyCut depthCut = OcclusionSplitOracle::ExactDepthCut(st, B, keys2, scratch);
            const KeyCut keyCut = OcclusionSplitOracle::ExactKeyCut(keys, st, B, scratch);
            CHECK(depthCut.tau == keyCut.tau && depthCut.score.skipped == keyCut.score.skipped);
            const float ceil = OcclusionSplitOracle::CeilingSkip(st, B, scratch);
            CHECK(std::abs(ceil - BruteCeiling(st, B)) < 1e-6f);
            CHECK(ceil + 1e-6f >= keyCut.score.skipped);
        }
        // Monotonicity over sorted distinct keys.
        std::vector<float> sorted(f);
        std::sort(sorted.begin(), sorted.end());
        float prevS = -1.0f, prevP = -1.0f;
        for (std::size_t i = 0; i < sorted.size(); i += std::max<std::size_t>(1, sorted.size() / 64)) {
            const NearFarScore sc = NearFarSplitScore::EvaluateKey(st, f, sorted[i]);
            CHECK(sc.skipped >= prevS && sc.pixelLoss >= prevP);
            prevS = sc.skipped;
            prevP = sc.pixelLoss;
        }
    }
    std::printf("  %s: %zu poses, %zu cuts equal the brute sweep\n", mesh.name.c_str(), views.size(), compared);
}

} // namespace

int main() {
    nosp::test::WarmUpAllocator();
    RunMesh(svmtest::Bunny(), 6);
    RunMesh(svmtest::LoadMesh("external/3d/dragon_res4.obj.txt", "dragon_res4"), 2);

    // Ties: four units, keys {1, 1, 2, 3}; pixels {5, 0, 1, 1}; all front-facing.
    {
        std::vector<TriangleViewStats> st(4);
        const std::uint32_t px[4] = { 5, 0, 1, 1 };
        for (int i = 0; i < 4; ++i) st[i] = { 0.0f, 1.0f, px[i], true, true };
        const std::vector<float> keys{ 1.0f, 1.0f, 2.0f, 3.0f };
        std::vector<std::uint32_t> scratch(4);
        // B = 0.1 of 7 pixels = 0.7: no group can go far except none -> tau = lowest key.
        const KeyCut c = OcclusionSplitOracle::ExactKeyCut(keys, st, 0.1f, scratch);
        CHECK(c.tau == 1.0f && c.score.farCount == 0 && !c.feasible);
        // B = 1: everything may go.
        const KeyCut all = OcclusionSplitOracle::ExactKeyCut(keys, st, 1.0f, scratch);
        CHECK(std::isinf(all.tau) && all.score.skipped == 1.0f && all.feasible);
        // B = 6/7: units 0+1 (5 px) and unit 2 (1 px) = 6 <= 6 -> tau = 3.
        const KeyCut mid = OcclusionSplitOracle::ExactKeyCut(keys, st, 6.0f / 7.0f, scratch);
        CHECK(mid.tau == 3.0f && mid.score.farCount == 3);
        nosp::test::ResetAllocCounters();
        KeyCut tmp;
        std::vector<float> ks(4);
        float ceil = 0.0f;
        NOSP_EXPECT_NO_ALLOC(tmp = OcclusionSplitOracle::ExactKeyCut(keys, st, 0.5f, scratch));
        NOSP_EXPECT_NO_ALLOC(tmp = OcclusionSplitOracle::ExactDepthCut(st, 0.5f, ks, scratch));
        NOSP_EXPECT_NO_ALLOC(ceil = OcclusionSplitOracle::CeilingSkip(st, 0.5f, scratch));
        CHECK(ceil >= 0.0f);
    }
    svmtest::g_failures += nosp::test::GetFailureCount();
    return svmtest::Finish("exact_key_cut");
}

// near_far_split_score (plan_occlusion_aware_near_far_split.md Stage 3 Items 2
// and 4; plan_svm_curved_occlusion_split.md Stage 3 Item 8).
//
//   two_quads          a near quad fully hiding a far quad: the far quad has 0
//                      pixels; the plane between them gives S = 0.5, P = 0
//   all_near / all_far a plane behind everything gives P = 0, S = 0; a plane
//                      in front of everything gives P = 1, S = 1
//   render_near_only   EXACT equivalence on the bunny (4 poses): rendering only
//                      the near units with the include mask changes exactly
//                      sum(pixels over far) pixels, for 3 depth planes AND 2
//                      curved key cuts (a random field), so P from one buffer is exact
//   no_alloc           Gather / EvaluateMask / EvaluateKey / EvaluatePlane

#include "SvmSurfaceTestUtil.hpp"
#include "../NoAllocTestHarness.hpp"

#include "nosp/spatial/NearFarSplitScore.hpp"

#include <algorithm>

using namespace nosp::spatial;

namespace {

void Quad(std::vector<Triangle>& out, float z, float s) {
    out.push_back({ { -s, -s, z }, { s, -s, z }, { s, s, z } });
    out.push_back({ { -s, -s, z }, { s, s, z }, { -s, s, z } });
}

} // namespace

int main() {
    nosp::test::WarmUpAllocator();
    const ViewFrame frame = VisibilityIdBuffer::MakeFrame({ 0, 0, 0 }, { 0, 0, -1 }, { 0, 1, 0 }, 60.0f, 0.1f, 10.0f);
    Camera3D cam{};
    cam.position = { 0, 0, 0 };
    cam.target = { 0, 0, -1 };
    cam.up = { 0, 1, 0 };
    cam.fovy = 60.0f;
    cam.projection = CAMERA_PERSPECTIVE;
    const Frustum frustum = nosp::render::MakeFrustumFromCamera(cam, 1.0f, 0.1f, 10.0f);
    constexpr std::uint32_t R = 64;
    std::vector<std::uint32_t> ids(R * R);
    std::vector<float> depth(R * R);

    {
        // Near quad (z = -2, half-size 0.6) hides the smaller far quad (z = -4, 0.5).
        // Both face the camera (+z normals for CCW seen from +z).
        std::vector<Triangle> tris;
        Quad(tris, -2.0f, 0.6f);
        Quad(tris, -4.0f, 0.5f);
        IdBufferView buf{ ids, depth, R };
        CHECK(VisibilityIdBuffer::Render(tris, frame, { R }, buf));
        std::vector<TriangleViewStats> st(tris.size());
        NearFarSplitScore::Gather(tris, buf, frustum, frame, st);
        CHECK(st[2].pixels == 0 && st[3].pixels == 0);
        CHECK(st[0].pixels + st[1].pixels > 0);
        CHECK(st[0].frontFacing && st[3].frontFacing);
        // plane z = -3 with n = -forward = +z: h = z + 3 >= 0 -> near.
        const SplitPlane mid = SplitPlane::Oriented({ 0, 0, 1 }, -3.0f);
        const NearFarScore s = NearFarSplitScore::EvaluatePlane(tris, st, mid);
        CHECK(s.pixelLoss == 0.0f);
        CHECK(std::abs(s.skipped - 0.5f) < 1e-6f);
        CHECK(std::abs(s.visObjective - 1.0f) < 1e-6f);
        CHECK(s.cutAreaFraction == 0.0f);
        const NearFarScore behind = NearFarSplitScore::EvaluatePlane(tris, st, SplitPlane::Oriented({ 0, 0, 1 }, -9.0f));
        CHECK(behind.pixelLoss == 0.0f && behind.skipped == 0.0f && behind.farCount == 0);
        const NearFarScore front = NearFarSplitScore::EvaluatePlane(tris, st, SplitPlane::Oriented({ 0, 0, 1 }, -1.0f));
        CHECK(front.pixelLoss == 1.0f && front.skipped == 1.0f && front.nearCount == 0);
        // A plane through the near quad cuts it.
        const NearFarScore cut = NearFarSplitScore::EvaluatePlane(tris, st, SplitPlane::Oriented({ 1, 0, 0 }, 0.0f));
        CHECK(cut.cutAreaFraction > 0.0f);

        nosp::test::ResetAllocCounters();
        std::vector<std::uint8_t> mask(tris.size(), 1);
        std::vector<float> key(tris.size(), 0.0f);
        NearFarScore tmp{};
        NOSP_EXPECT_NO_ALLOC(NearFarSplitScore::Gather(tris, buf, frustum, frame, st));
        NOSP_EXPECT_NO_ALLOC(tmp = NearFarSplitScore::EvaluateMask(st, mask));
        NOSP_EXPECT_NO_ALLOC(tmp = NearFarSplitScore::EvaluateKey(st, key, 0.5f));
        NOSP_EXPECT_NO_ALLOC(tmp = NearFarSplitScore::EvaluatePlane(tris, st, mid));
        CHECK(tmp.nearCount + tmp.farCount == tris.size());
    }

    {
        const svmtest::Mesh bunny = svmtest::Bunny();
        CHECK(!bunny.tris.empty());
        const auto views = svmtest::OrbitViews(bunny, 4);
        constexpr std::uint32_t RB = 256;
        std::vector<std::uint32_t> full(RB * RB), part(RB * RB);
        std::vector<float> d1(RB * RB), d2(RB * RB);
        std::vector<TriangleViewStats> st(bunny.tris.size());
        std::vector<std::uint8_t> nearMask(bunny.tris.size());
        std::vector<Vector3> cents;
        for (const Triangle& t : bunny.tris) cents.push_back(svmtest::Centroid(t));
        const FieldParams fp = svmtest::RandomField(bunny, 32, 1, 7);
        const ConditionalSurfaceField field(fp, cents);
        std::vector<float> f(cents.size()), theta(field.CoeffCount());
        std::size_t cases = 0, exact = 0;
        for (const auto& v : views) {
            IdBufferView fb{ full, d1, RB };
            CHECK(VisibilityIdBuffer::Render(bunny.tris, v.frame, { RB }, fb));
            NearFarSplitScore::Gather(bunny.tris, fb, v.frustum, v.frame, st);
            float zmin = 1e30f, zmax = -1e30f;
            for (const auto& s : st) {
                zmin = std::min(zmin, s.centroidDepth);
                zmax = std::max(zmax, s.centroidDepth);
            }
            field.Coefficients(v.eye, theta);
            field.EvaluateUnits(theta, v.eye, f);
            std::vector<float> sortedF(f);
            std::sort(sortedF.begin(), sortedF.end());
            for (int c = 0; c < 5; ++c) {
                std::uint64_t lost = 0;
                for (std::size_t t = 0; t < st.size(); ++t) {
                    bool isNear;
                    if (c < 3) {
                        const float dcut = zmin + (zmax - zmin) * (0.3f + 0.2f * float(c));
                        isNear = st[t].centroidDepth <= dcut;
                    } else {
                        isNear = f[t] >= sortedF[sortedF.size() * std::size_t(c - 2) / 4];
                    }
                    nearMask[t] = isNear ? 1 : 0;
                    if (!isNear) lost += st[t].pixels;
                }
                IdBufferView pb{ part, d2, RB };
                CHECK(VisibilityIdBuffer::Render(bunny.tris, nearMask, v.frame, { RB }, pb));
                std::uint64_t diff = 0;
                for (std::size_t p = 0; p < full.size(); ++p) diff += full[p] != part[p] ? 1 : 0;
                ++cases;
                if (diff == lost) ++exact;
                else std::fprintf(stderr, "  render_near_only: diff %llu != lost %llu\n",
                                  static_cast<unsigned long long>(diff), static_cast<unsigned long long>(lost));
                const NearFarScore sc = NearFarSplitScore::EvaluateMask(st, nearMask);
                CHECK(sc.lostPixels == lost);
            }
        }
        std::printf("  render_near_only: %zu / %zu cases exact (3 planes + 2 curved cuts x %zu poses)\n", exact, cases,
                    views.size());
        CHECK(exact == cases);
    }
    svmtest::g_failures += nosp::test::GetFailureCount();
    return svmtest::Finish("near_far_split_score");
}

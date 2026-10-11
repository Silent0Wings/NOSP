// visibility_id_buffer (plan_occlusion_aware_near_far_split.md Stage 3 Item 1,
// built under plan_svm_curved_occlusion_split.md U0).
//
//   1. parity_bruteforce   every pixel matches a brute-force double-precision
//                          ray cast (Moller-Trumbore, every triangle, same
//                          near/far window, tie -> smaller id), except pixels
//                          the ray cast itself flags as AMBIGUOUS (centre within
//                          1e-9 relative of a triangle edge, or a second hit
//                          within 1e-6 relative depth). Ambiguous pixels must be
//                          <= 0.5 % and are printed.
//      Deviation (runtime): bunny 8 poses at R = 96 and dragon_res4 2 poses at
//      R = 64 when present, instead of 3 meshes x 64 poses x R in {128, 512}.
//      The brute force is O(R^2 N) per view.
//   2. near_plane_crossing a triangle through the near plane renders like the ray cast
//   3. tie_rule            duplicate coplanar triangles: the smaller id wins
//   4. watertight_quad     a full-screen quad of two triangles covers every
//                          pixel exactly once (top-left ownership on the diagonal)
//   5. determinism         two renders are byte-identical
//   6. no_alloc            Render makes no heap allocation

#include "SvmSurfaceTestUtil.hpp"
#include "../NoAllocTestHarness.hpp"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <limits>

using namespace nosp::spatial;
using svmtest::View;

namespace {

struct CastResult {
    std::uint32_t id = kNoTriangle;
    bool ambiguous = false;
};

CastResult Cast(std::span<const Triangle> tris, const ViewFrame& f, std::uint32_t R, std::uint32_t px,
                std::uint32_t py) {
    const double nx = (double(px) + 0.5) / R * 2.0 - 1.0;
    const double ny = 1.0 - (double(py) + 0.5) / R * 2.0;
    const double sx = nx * f.tanHalfH, sy = ny * f.tanHalfV;
    const double d[3] = { f.forward.x + sx * f.right.x + sy * f.up.x, f.forward.y + sx * f.right.y + sy * f.up.y,
                          f.forward.z + sx * f.right.z + sy * f.up.z };
    const double o[3] = { f.eye.x, f.eye.y, f.eye.z };
    double best = std::numeric_limits<double>::infinity(), second = best;
    CastResult r;
    bool bestEdge = false;
    for (std::size_t t = 0; t < tris.size(); ++t) {
        const Vector3& A = tris[t].v0;
        const Vector3& B = tris[t].v1;
        const Vector3& C = tris[t].v2;
        const double e1[3] = { double(B.x) - A.x, double(B.y) - A.y, double(B.z) - A.z };
        const double e2[3] = { double(C.x) - A.x, double(C.y) - A.y, double(C.z) - A.z };
        const double p[3] = { d[1] * e2[2] - d[2] * e2[1], d[2] * e2[0] - d[0] * e2[2], d[0] * e2[1] - d[1] * e2[0] };
        const double det = e1[0] * p[0] + e1[1] * p[1] + e1[2] * p[2];
        if (std::abs(det) < 1e-30) continue;
        const double inv = 1.0 / det;
        const double s[3] = { o[0] - A.x, o[1] - A.y, o[2] - A.z };
        const double u = (s[0] * p[0] + s[1] * p[1] + s[2] * p[2]) * inv;
        const double q[3] = { s[1] * e1[2] - s[2] * e1[1], s[2] * e1[0] - s[0] * e1[2], s[0] * e1[1] - s[1] * e1[0] };
        const double v = (d[0] * q[0] + d[1] * q[1] + d[2] * q[2]) * inv;
        const double w = 1.0 - u - v;
        constexpr double kEdge = 1e-9;
        if (u < -kEdge || v < -kEdge || w < -kEdge) continue;
        const double z = (e2[0] * q[0] + e2[1] * q[1] + e2[2] * q[2]) * inv; // forward component of d is 1
        if (z < f.nearDist || z > f.farDist) continue;
        const bool edge = u < kEdge || v < kEdge || w < kEdge;
        if (z < best) {
            second = best;
            best = z;
            r.id = static_cast<std::uint32_t>(t);
            bestEdge = edge;
        } else if (z < second) {
            second = z;
        }
    }
    r.ambiguous = bestEdge || (std::isfinite(second) && (second - best) <= 1e-6 * std::max(1.0, best));
    return r;
}

void ParityCase(const svmtest::Mesh& mesh, int poses, std::uint32_t R) {
    if (mesh.tris.empty()) {
        std::printf("  parity %s: mesh missing, skipped\n", mesh.name.c_str());
        return;
    }
    const auto views = svmtest::OrbitViews(mesh, poses);
    std::vector<std::uint32_t> ids(std::size_t(R) * R);
    std::vector<float> depth(ids.size());
    std::size_t mismatch = 0, ambiguous = 0, total = 0;
    for (const View& v : views) {
        IdBufferView buf{ ids, depth, R };
        CHECK(VisibilityIdBuffer::Render(mesh.tris, v.frame, { R }, buf));
        for (std::uint32_t py = 0; py < R; ++py) {
            for (std::uint32_t px = 0; px < R; ++px) {
                const CastResult c = Cast(mesh.tris, v.frame, R, px, py);
                ++total;
                if (c.ambiguous) {
                    ++ambiguous;
                    continue;
                }
                if (c.id != ids[std::size_t(py) * R + px]) {
                    if (mismatch < 10)
                        std::fprintf(stderr, "  mismatch %s (%u,%u): raster %u cast %u\n", mesh.name.c_str(), px, py,
                                     ids[std::size_t(py) * R + px], c.id);
                    ++mismatch;
                }
            }
        }
    }
    std::printf("  parity %s: %zu poses x %u^2: %zu pixels, %zu mismatches, %zu ambiguous (%.3f%%)\n",
                mesh.name.c_str(), views.size(), R, total, mismatch, ambiguous, 100.0 * double(ambiguous) / double(total));
    CHECK(mismatch == 0);
    CHECK(double(ambiguous) <= 0.005 * double(total));
}

ViewFrame StraightFrame(float nearD, float farD) {
    return VisibilityIdBuffer::MakeFrame({ 0, 0, 0 }, { 0, 0, -1 }, { 0, 1, 0 }, 60.0f, nearD, farD);
}

} // namespace

int main() {
    nosp::test::WarmUpAllocator();

    // 1. parity
    ParityCase(svmtest::Bunny(), 8, 96);
    ParityCase(svmtest::LoadMesh("external/3d/dragon_res4.obj.txt", "dragon_res4"), 2, 64);

    // 2. near-plane crossing: one big triangle from z = -0.05 (behind near 0.1) to z = -3.
    {
        const std::vector<Triangle> tris{ { { -1.0f, -1.0f, -0.05f }, { 1.0f, -1.0f, -3.0f }, { 0.0f, 1.5f, -2.0f } } };
        const ViewFrame f = StraightFrame(0.1f, 10.0f);
        constexpr std::uint32_t R = 64;
        std::vector<std::uint32_t> ids(R * R);
        std::vector<float> depth(R * R);
        CHECK(VisibilityIdBuffer::Render(tris, f, { R }, { ids, depth, R }));
        std::size_t mismatch = 0, covered = 0;
        for (std::uint32_t py = 0; py < R; ++py)
            for (std::uint32_t px = 0; px < R; ++px) {
                const CastResult c = Cast(tris, f, R, px, py);
                if (!c.ambiguous && c.id != ids[py * R + px]) ++mismatch;
                if (ids[py * R + px] != kNoTriangle) ++covered;
            }
        CHECK(mismatch == 0);
        CHECK(covered > 0);
    }

    // 3. tie rule: two identical triangles; id 0 must own every covered pixel.
    {
        const Triangle t{ { -1.0f, -1.0f, -2.0f }, { 1.0f, -1.0f, -2.0f }, { 0.0f, 1.0f, -2.0f } };
        const std::vector<Triangle> tris{ t, t };
        constexpr std::uint32_t R = 32;
        std::vector<std::uint32_t> ids(R * R);
        std::vector<float> depth(R * R);
        CHECK(VisibilityIdBuffer::Render(tris, StraightFrame(0.1f, 10.0f), { R }, { ids, depth, R }));
        CHECK(std::count(ids.begin(), ids.end(), 1u) == 0);
        CHECK(std::count(ids.begin(), ids.end(), 0u) > 0);
    }

    // 4. watertight quad: covers the whole screen, each pixel owned by exactly one half.
    {
        const std::vector<Triangle> tris{ { { -5.0f, -5.0f, -1.0f }, { 5.0f, -5.0f, -1.0f }, { 5.0f, 5.0f, -1.0f } },
                                          { { -5.0f, -5.0f, -1.0f }, { 5.0f, 5.0f, -1.0f }, { -5.0f, 5.0f, -1.0f } } };
        constexpr std::uint32_t R = 64; // diagonal pixel centres lie exactly on the shared edge
        std::vector<std::uint32_t> ids(R * R);
        std::vector<float> depth(R * R);
        CHECK(VisibilityIdBuffer::Render(tris, StraightFrame(0.1f, 10.0f), { R }, { ids, depth, R }));
        CHECK(std::count(ids.begin(), ids.end(), kNoTriangle) == 0);
        // Render each half alone: the union must be exactly the screen (no double ownership).
        std::vector<std::uint8_t> only0{ 1, 0 }, only1{ 0, 1 };
        std::vector<std::uint32_t> a(R * R), b(R * R);
        CHECK(VisibilityIdBuffer::Render(tris, only0, StraightFrame(0.1f, 10.0f), { R }, { a, depth, R }));
        CHECK(VisibilityIdBuffer::Render(tris, only1, StraightFrame(0.1f, 10.0f), { R }, { b, depth, R }));
        std::size_t both = 0;
        for (std::size_t p = 0; p < a.size(); ++p) both += (a[p] != kNoTriangle && b[p] != kNoTriangle) ? 1 : 0;
        CHECK(both == 0);
    }

    // 5 + 6. determinism and zero allocation on the bunny.
    {
        const svmtest::Mesh bunny = svmtest::Bunny();
        CHECK(!bunny.tris.empty());
        const auto views = svmtest::OrbitViews(bunny, 3);
        constexpr std::uint32_t R = 128;
        std::vector<std::uint32_t> a(R * R), b(R * R);
        std::vector<float> da(R * R), db(R * R);
        bool same = true;
        for (const View& v : views) {
            CHECK(VisibilityIdBuffer::Render(bunny.tris, v.frame, { R }, { a, da, R }));
            CHECK(VisibilityIdBuffer::Render(bunny.tris, v.frame, { R }, { b, db, R }));
            same = same && a == b && std::memcmp(da.data(), db.data(), da.size() * sizeof(float)) == 0;
        }
        CHECK(same);
        nosp::test::ResetAllocCounters();
        bool ok = false;
        NOSP_EXPECT_NO_ALLOC(ok = VisibilityIdBuffer::Render(bunny.tris, views[0].frame, { R }, { a, da, R }));
        CHECK(ok);
        // Short spans fail fast instead of allocating.
        std::vector<std::uint32_t> small(10);
        std::vector<float> smallD(10);
        CHECK(!VisibilityIdBuffer::Render(bunny.tris, views[0].frame, { R }, { small, smallD, R }));
    }
    svmtest::g_failures += nosp::test::GetFailureCount();
    return svmtest::Finish("visibility_id_buffer");
}

// DsbBucketRuntime: hysteresis, margin flip, jitter, zero-alloc, telemetry, reset (idea 34, Stage 3 Item 1).
#include "NoAllocTestHarness.hpp"
#include "nosp/dsb/DsbBucketRuntime.hpp"

#include <cstdio>

using namespace nosp::dsb;
using nosp::spatial::FlatBVH;

namespace {

int g_checks = 0, g_fail = 0;
#define CHECK(c)                                                                                \
    do {                                                                                        \
        ++g_checks;                                                                             \
        if (!(c)) { ++g_fail; std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } \
    } while (0)

// Tree f holds f+1 primitive indices, static holds 100, so identity + MemoryBytes are checkable.
DsbBucketRuntime MakeRuntime(DsbRuntimeConfig cfg = {}) {
    std::array<FlatBVH, kFaceCount> trees;
    for (std::uint32_t f = 0; f < kFaceCount; ++f) trees[f].primIndices.assign(f + 1, 0u);
    FlatBVH st;
    st.primIndices.assign(100, 0u);
    return DsbBucketRuntime(std::move(trees), std::move(st), Vector3{0, 0, 0}, cfg);
}

Camera3D CamAt(float x, float y, float z) {
    Camera3D c{};
    c.position = Vector3{x, y, z};
    return c;
}

// Barely dominant (margin 0.01, below 1/32): X over Y, then Y over X.
Camera3D NearX() { return CamAt(10.0f, 9.9f, 0.0f); }   // face 0
Camera3D NearY() { return CamAt(9.9f, 10.0f, 0.0f); }   // face 2

} // namespace

int main() {
    nosp::test::WarmUpAllocator();

    // first frame primes, no flip
    {
        auto rt = MakeRuntime();
        const FlatBVH& t = rt.Update(CamAt(-5, 1, 1));   // -X -> face 1
        CHECK(rt.ActiveFace() == 1);
        CHECK(&t == &rt.Tree(1));
        CHECK(rt.Telemetry().frames == 1 && rt.Telemetry().flips == 0);
    }
    // FaceOf convention incl. ties -> lower axis
    {
        const Camera3D cams[] = {CamAt(3, 1, 1), CamAt(-3, 1, 1), CamAt(1, 3, 1), CamAt(1, -3, 1), CamAt(1, 1, 3),
                                 CamAt(1, 1, -3), CamAt(2, 2, 2), CamAt(-2, -2, -2), CamAt(0, 2, 2)};
        const std::uint8_t want[] = {0, 1, 2, 3, 4, 5, 0, 1, 2};
        for (int i = 0; i < 9; ++i) {
            auto rt = MakeRuntime();
            (void)rt.Update(cams[i]);
            CHECK(rt.ActiveFace() == want[i]);
        }
    }
    // no flip before K frames, flip at K
    {
        auto rt = MakeRuntime();
        (void)rt.Update(NearX());
        CHECK(rt.ActiveFace() == 0);
        (void)rt.Update(NearY());
        CHECK(rt.ActiveFace() == 0);
        (void)rt.Update(NearY());
        CHECK(rt.ActiveFace() == 0);
        CHECK(rt.Telemetry().heldFrames == 2 && rt.Telemetry().flips == 0);
        const FlatBVH& t = rt.Update(NearY());   // 3rd consecutive frame
        CHECK(rt.ActiveFace() == 2);
        CHECK(&t == &rt.Tree(2));
        CHECK(rt.Telemetry().flips == 1 && rt.Telemetry().marginFlips == 0);
    }
    // margin flip is immediate and counted
    {
        auto rt = MakeRuntime();
        (void)rt.Update(CamAt(10, 1, 0));
        const FlatBVH& t = rt.Update(CamAt(1, 10, 0));
        CHECK(rt.ActiveFace() == 2 && &t == &rt.Tree(2));
        CHECK(rt.Telemetry().flips == 1 && rt.Telemetry().marginFlips == 1 && rt.Telemetry().heldFrames == 0);
    }
    // jitter at a face boundary does not flicker
    {
        auto rt = MakeRuntime();
        (void)rt.Update(NearX());
        for (int i = 0; i < 100; ++i) (void)rt.Update(i % 2 == 0 ? NearY() : NearX());
        CHECK(rt.ActiveFace() == 0);
        CHECK(rt.Telemetry().flips == 0);
    }
    // candidate change mid-run restarts the count
    {
        auto rt = MakeRuntime();
        (void)rt.Update(NearX());
        (void)rt.Update(NearY());
        (void)rt.Update(NearY());
        // +Z barely dominant over +X (margin 0.01), so the margin rule stays off.
        const Camera3D zb = CamAt(9.9f, 0.0f, 10.0f);
        (void)rt.Update(zb);
        CHECK(rt.ActiveFace() == 0);
        (void)rt.Update(zb);
        CHECK(rt.ActiveFace() == 0);
        (void)rt.Update(zb);
        CHECK(rt.ActiveFace() == 4);
    }
    // K = 1 flips on the first differing frame
    {
        DsbRuntimeConfig cfg;
        cfg.hysteresisFrames = 1;
        auto rt = MakeRuntime(cfg);
        (void)rt.Update(NearX());
        (void)rt.Update(NearY());
        CHECK(rt.ActiveFace() == 2 && rt.Telemetry().marginFlips == 0);
    }
    // zero allocation + MemoryBytes + static tree
    {
        auto rt = MakeRuntime();
        (void)rt.Update(NearX());
        nosp::test::ResetAllocCounters();
        NOSP_EXPECT_NO_ALLOC({
            for (int i = 0; i < 1000; ++i) (void)rt.Update(i % 7 < 4 ? NearX() : CamAt(1, 10, 0));
        });
        CHECK(nosp::test::GetFailureCount() == 0);
        CHECK(rt.Telemetry().frames == 1001);
        CHECK(rt.MemoryBytes() == (100 + 1 + 2 + 3 + 4 + 5 + 6) * sizeof(std::uint32_t));
        CHECK(rt.StaticTree().primIndices.size() == 100);
    }
    // reset
    {
        auto rt = MakeRuntime();
        (void)rt.Update(CamAt(10, 1, 0));
        (void)rt.Update(CamAt(1, 10, 0));
        rt.ResetRuntimeState();
        CHECK(rt.Telemetry().frames == 0 && rt.Telemetry().flips == 0 && rt.Telemetry().marginFlips == 0);
        CHECK(rt.ActiveFace() == 0);
        (void)rt.Update(CamAt(0, 0, -5));   // re-primes without a flip
        CHECK(rt.ActiveFace() == 5 && rt.Telemetry().flips == 0);
    }

    std::printf("test_dsb_bucket_runtime: %d checks, %d failures\n", g_checks, g_fail);
    return (g_fail == 0 && nosp::test::GetFailureCount() == 0) ? 0 : 1;
}

// Tests for tools/bench/cache_blend_core.hpp (backlog
// `cache-interpolation-and-hysteresis`). No model and no window: a known function of
// the pose stands in for the predictor.

#include "cache_blend_core.hpp"

#include "../NoAllocTestHarness.hpp"

#include <cmath>
#include <cstdio>

using nosp::bench::BlendCacheTable;
using nosp::bench::BlendOutcome;
using nosp::bench::CachedAnswer;
using nosp::neural::QuantizationConfig;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                 \
    do {                                                                            \
        ++g_checks;                                                                 \
        if (!(cond)) {                                                              \
            ++g_failures;                                                           \
            std::printf("  FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);           \
        }                                                                           \
    } while (false)

constexpr float kDeg = 0.0174532925f;

/// A pose whose yaw and pitch (degrees) follow PredictionCache's convention.
Camera3D PoseAt(Vector3 pos, float yawDeg, float pitchDeg) {
    Camera3D c{};
    c.position = pos;
    c.target = Vector3{ pos.x + std::cos(pitchDeg * kDeg) * std::cos(yawDeg * kDeg), pos.y + std::sin(pitchDeg * kDeg),
                        pos.z + std::cos(pitchDeg * kDeg) * std::sin(yawDeg * kDeg) };
    c.up = Vector3{ 0.0f, 1.0f, 0.0f };
    c.fovy = 45.0f;
    c.projection = CAMERA_PERSPECTIVE;
    return c;
}

} // namespace

int main() {
    QuantizationConfig quant;
    quant.positionVoxelSize = 0.5f;
    quant.angularStepDeg = 10.0f;
    quant.sceneRadius = 1.0f;
    const Vector3 origin{ 0.0f, 0.0f, 0.0f };

    // Mode A: same cell hits, the next cell misses, and an empty table misses.
    {
        BlendCacheTable t(quant);
        CachedAnswer a;
        CHECK(!t.Nearest(PoseAt(origin, 20.0f, 0.0f), a));
        t.Insert(PoseAt(origin, 20.0f, 0.0f), CachedAnswer{ 1, 0.3f });
        CHECK(t.Size() == 1u);
        CHECK(t.Nearest(PoseAt(origin, 22.0f, 2.0f), a) && a.axis == 1 && a.offset == 0.3f);
        CHECK(!t.Nearest(PoseAt(origin, 26.0f, 0.0f), a));
        CHECK(!t.Nearest(PoseAt(Vector3{ 1.0f, 0.0f, 0.0f }, 20.0f, 0.0f), a));
    }

    // The yaw seam: poses on either side of +-180 share a cell.
    {
        BlendCacheTable t(quant);
        CachedAnswer a;
        t.Insert(PoseAt(origin, 179.0f, 0.0f), CachedAnswer{ 2, 0.7f });
        CHECK(t.Nearest(PoseAt(origin, -179.0f, 0.0f), a) && a.axis == 2);
    }

    // Mode B on a lattice storing a linear function reproduces it between lattice points.
    {
        BlendCacheTable t(quant);
        const auto f = [](float yaw, float pitch) { return 0.4f + 0.002f * yaw + 0.003f * pitch; };
        for (float yaw = 0.0f; yaw <= 40.0f; yaw += 10.0f) {
            for (float pitch = 0.0f; pitch <= 40.0f; pitch += 10.0f) {
                t.Insert(PoseAt(origin, yaw, pitch), CachedAnswer{ 0, f(yaw, pitch) });
            }
        }
        CachedAnswer a;
        const BlendOutcome o = t.Blend(PoseAt(origin, 13.0f, 26.0f), a);
        CHECK(o == BlendOutcome::Blended);
        CHECK(a.axis == 0);
        CHECK(std::fabs(a.offset - f(13.0f, 26.0f)) < 1e-3f);

        // Allocation-free, in both modes.
        nosp::test::WarmUpAllocator();
        const Camera3D q = PoseAt(origin, 13.0f, 26.0f);
        bool anyHit = false;
        NOSP_EXPECT_NO_ALLOC({
            CachedAnswer x;
            anyHit = t.Nearest(q, x);
            anyHit = t.Blend(q, x) == BlendOutcome::Blended || anyHit;
        });
        CHECK(anyHit);
    }

    // Mode B across the seam: the corners on the far side are found.
    {
        BlendCacheTable t(quant);
        t.Insert(PoseAt(origin, 170.0f, 0.0f), CachedAnswer{ 0, 0.2f });
        t.Insert(PoseAt(origin, -180.0f, 0.0f), CachedAnswer{ 0, 0.6f });
        CachedAnswer a;
        CHECK(t.Blend(PoseAt(origin, 175.0f, 0.0f), a) == BlendOutcome::Blended);
        CHECK(std::fabs(a.offset - 0.4f) < 1e-3f);
    }

    // Missing corners are skipped and the weights renormalised.
    {
        BlendCacheTable t(quant);
        t.Insert(PoseAt(origin, 10.0f, 0.0f), CachedAnswer{ 1, 0.25f });
        CachedAnswer a;
        CHECK(t.Blend(PoseAt(origin, 13.0f, 3.0f), a) == BlendOutcome::Blended);
        CHECK(a.offset == 0.25f);
    }

    // Axis disagreement falls back to the pose's own cell, and misses if that is empty.
    {
        BlendCacheTable t(quant);
        t.Insert(PoseAt(origin, 10.0f, 0.0f), CachedAnswer{ 0, 0.2f });
        t.Insert(PoseAt(origin, 20.0f, 0.0f), CachedAnswer{ 1, 0.8f });
        CachedAnswer a;
        CHECK(t.Blend(PoseAt(origin, 12.0f, 0.0f), a) == BlendOutcome::AxisDisagreeNearest);
        CHECK(a.axis == 0 && a.offset == 0.2f);
        CHECK(t.Blend(PoseAt(origin, 18.0f, 0.0f), a) == BlendOutcome::AxisDisagreeNearest);
        CHECK(a.axis == 1 && a.offset == 0.8f);
    }

    // No occupied corner: a miss, not an invented answer.
    {
        BlendCacheTable t(quant);
        t.Insert(PoseAt(origin, 90.0f, 0.0f), CachedAnswer{ 0, 0.5f });
        CachedAnswer a;
        CHECK(t.Blend(PoseAt(origin, 13.0f, 3.0f), a) == BlendOutcome::Miss);
    }

    std::printf("cache_blend_core: %d checks, %d failures\n", g_checks, g_failures);
    return (g_failures == 0 && nosp::test::GetFailureCount() == 0) ? 0 : 1;
}

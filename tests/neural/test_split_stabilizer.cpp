#include "nosp/neural/SplitStabilizer.hpp"

#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>

using nosp::SpatialSplit;
using nosp::neural::SplitStabilizer;
using nosp::neural::SplitStabilizerConfig;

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

#define CHECK_NEAR(a, b, eps)                                                        \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (std::fabs((a) - (b)) > (eps)) {                                          \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: |%f - %f| > %f\n",                      \
                         __FILE__, __LINE__, static_cast<double>(a),                 \
                         static_cast<double>(b), static_cast<double>(eps));          \
        }                                                                            \
    } while (0)

void TestInitialization() {
    SplitStabilizer stabilizer;
    SpatialSplit raw{ .axis = 1, .offset = 0.65f }; // Y axis
    SpatialSplit out{};

    bool rebuild = stabilizer.Filter(raw, 0.9f, 0.0, out);
    CHECK(rebuild);
    CHECK(out.axis == 1);
    CHECK_NEAR(out.offset, 0.65f, 1e-6f);
    CHECK(stabilizer.GetTelemetry().rebuildCount == 1);
}

void TestAxisHysteresis() {
    SplitStabilizerConfig cfg{
        .consecutiveFrameThreshold = 3,
        .minConfidenceMargin = 0.2f,
        .maxRebuildsPerSec = 100
    };
    SplitStabilizer stabilizer(cfg);

    SpatialSplit initSplit{ .axis = 0, .offset = 0.5f };
    SpatialSplit out{};
    stabilizer.Filter(initSplit, 0.9f, 0.0, out);
    CHECK(out.axis == 0);

    // Rapid alternating flicker (0 -> 1 -> 0 -> 1)
    for (int i = 0; i < 6; ++i) {
        SpatialSplit flick{ .axis = (i % 2 == 0) ? 1 : 0, .offset = 0.5f };
        stabilizer.Filter(flick, 0.9f, 0.01 * (i + 1), out);
        CHECK(out.axis == 0); // Must remain locked on X (0)
    }

    // Now send Axis 1 (Y) for 3 consecutive frames with high confidence
    stabilizer.Filter(SpatialSplit{ .axis = 1, .offset = 0.5f }, 0.8f, 0.10, out);
    CHECK(out.axis == 0); // Frame 1 of lead: still 0
    stabilizer.Filter(SpatialSplit{ .axis = 1, .offset = 0.5f }, 0.8f, 0.11, out);
    CHECK(out.axis == 0); // Frame 2 of lead: still 0
    bool switched = stabilizer.Filter(SpatialSplit{ .axis = 1, .offset = 0.5f }, 0.8f, 0.12, out);
    CHECK(switched);
    CHECK(out.axis == 1); // Frame 3: switched to Y (1)!
    CHECK(stabilizer.GetTelemetry().axisSwitches == 1);

    // Low confidence input (< 0.20) should never trigger axis switch even after many frames
    for (int i = 0; i < 5; ++i) {
        stabilizer.Filter(SpatialSplit{ .axis = 2, .offset = 0.5f }, 0.10f, 0.20 + i * 0.01, out);
        CHECK(out.axis == 1); // Kept 1
    }
}

void TestOffsetSmoothingAndDeadband() {
    SplitStabilizerConfig cfg{
        .offsetEmaAlpha = 0.5f,
        .offsetDeadband = 0.03f,
        .maxRebuildsPerSec = 100
    };
    SplitStabilizer stabilizer(cfg);

    SpatialSplit out{};
    stabilizer.Filter(SpatialSplit{ .axis = 0, .offset = 0.50f }, 0.9f, 0.0, out);
    CHECK_NEAR(out.offset, 0.50f, 1e-6f);

    // Perturbation below deadband: 0.50 -> 0.52 (delta 0.02 * 0.5 alpha = 0.01 < 0.03 deadband)
    bool rebuild = stabilizer.Filter(SpatialSplit{ .axis = 0, .offset = 0.52f }, 0.9f, 0.01, out);
    CHECK(!rebuild);
    CHECK_NEAR(out.offset, 0.50f, 1e-6f);

    // Step change: 0.50 -> 0.80
    // Smoothed = 0.5 * 0.80 + 0.5 * 0.50 = 0.65 (delta 0.15 >= 0.03) -> triggers rebuild
    rebuild = stabilizer.Filter(SpatialSplit{ .axis = 0, .offset = 0.80f }, 0.9f, 0.02, out);
    CHECK(rebuild);
    CHECK_NEAR(out.offset, 0.65f, 1e-6f);
}

void TestRebuildRateLimiting() {
    SplitStabilizerConfig cfg{
        .offsetEmaAlpha = 1.0f,
        .offsetDeadband = 0.01f,
        .maxRebuildsPerSec = 10 // Max 1 rebuild every 100ms
    };
    SplitStabilizer stabilizer(cfg);

    SpatialSplit out{};
    // First frame: t = 0.0s -> rebuild 1
    CHECK(stabilizer.Filter(SpatialSplit{ .axis = 0, .offset = 0.1f }, 0.9f, 0.0, out));

    // Next frame at t = 0.02s (20ms later) with different offset -> suppressed!
    CHECK(!stabilizer.Filter(SpatialSplit{ .axis = 0, .offset = 0.3f }, 0.9f, 0.02, out));
    CHECK(stabilizer.GetTelemetry().suppressedRebuildCount == 1);

    // Next frame at t = 0.11s (110ms later > 100ms interval) -> rebuild allowed!
    CHECK(stabilizer.Filter(SpatialSplit{ .axis = 0, .offset = 0.5f }, 0.9f, 0.11, out));
    CHECK(stabilizer.GetTelemetry().rebuildCount == 2);
}

/// heuristic-cache-validity-audit, adversarial: a rate-limited change must be
/// deferred, not dropped. After a suppressed change the stabilizer already
/// reports the new split; if no further change arrives, the caller's built
/// structure would otherwise stay on the old split forever while
/// outStabilizedSplit says otherwise.
/// Red-proved 2026-10-14 against the pre-fix code: the t = 0.11 s frame
/// returned false (see plan_heuristic_cache_validity_audit.md).
void TestSuppressedRebuildIsDeferredNotDropped() {
    SplitStabilizerConfig cfg{
        .offsetEmaAlpha = 1.0f,
        .offsetDeadband = 0.01f,
        .maxRebuildsPerSec = 10 // Max 1 rebuild every 100ms
    };
    SplitStabilizer stabilizer(cfg);

    SpatialSplit out{};
    CHECK(stabilizer.Filter(SpatialSplit{ .axis = 0, .offset = 0.1f }, 0.9f, 0.0, out));
    // Change inside the interval: suppressed, but already reported as active.
    CHECK(!stabilizer.Filter(SpatialSplit{ .axis = 0, .offset = 0.3f }, 0.9f, 0.02, out));
    CHECK_NEAR(out.offset, 0.3f, 1e-6f);
    // Still inside the interval, no new change: no rebuild yet.
    CHECK(!stabilizer.Filter(SpatialSplit{ .axis = 0, .offset = 0.3f }, 0.9f, 0.05, out));
    // Interval elapsed, prediction unchanged: the owed rebuild must fire now.
    CHECK(stabilizer.Filter(SpatialSplit{ .axis = 0, .offset = 0.3f }, 0.9f, 0.11, out));
    CHECK_NEAR(out.offset, 0.3f, 1e-6f);
    // ...exactly once.
    CHECK(!stabilizer.Filter(SpatialSplit{ .axis = 0, .offset = 0.3f }, 0.9f, 0.25, out));
    CHECK(stabilizer.GetTelemetry().rebuildCount == 2);
}

/// stabilizer-tests: a synthetic oscillating prediction must produce at most one
/// axis switch per K-frame window. Phase 1: a square wave (axis 1 for K frames,
/// axis 0 for K frames, repeated) at full confidence. Each half-period is a
/// full K-frame lead, so the stabilizer switches once per K frames (not zero,
/// so the input is shown to drive switches) and never twice inside one window.
/// Phase 2: per-frame alternation (0, 1, 0, 1, ...) never leads for K frames,
/// so it must produce no switch at all.
void TestOscillatingPredictionSwitchesAtMostOncePerWindow() {
    constexpr int kK = 3;
    constexpr int kFrames = 60;
    SplitStabilizerConfig cfg{
        .consecutiveFrameThreshold = static_cast<std::uint32_t>(kK),
        .minConfidenceMargin = 0.2f,
        .maxRebuildsPerSec = 1000
    };
    SplitStabilizer stabilizer(cfg);

    SpatialSplit out{};
    stabilizer.Filter(SpatialSplit{ .axis = 0, .offset = 0.5f }, 0.9f, 0.0, out);

    std::array<bool, kFrames> switchedAt{};
    std::uint64_t prevSwitches = stabilizer.GetTelemetry().axisSwitches;
    for (int i = 0; i < kFrames; ++i) {
        const int axis = ((i / kK) % 2 == 0) ? 1 : 0;
        stabilizer.Filter(SpatialSplit{ .axis = axis, .offset = 0.5f }, 0.9f, 0.01 * (i + 1), out);
        const std::uint64_t switches = stabilizer.GetTelemetry().axisSwitches;
        switchedAt[i] = (switches != prevSwitches);
        prevSwitches = switches;
    }

    const std::uint64_t total = stabilizer.GetTelemetry().axisSwitches;
    CHECK(total >= 1);                                          // the oscillation does drive switches
    CHECK(total <= static_cast<std::uint64_t>(kFrames / kK));   // at most one per K frames overall

    int maxInWindow = 0;
    for (int w = 0; w + kK <= kFrames; ++w) {
        int inWindow = 0;
        for (int j = w; j < w + kK; ++j) {
            inWindow += switchedAt[j] ? 1 : 0;
        }
        if (inWindow > maxInWindow) {
            maxInWindow = inWindow;
        }
    }
    CHECK(maxInWindow <= 1);

    // Phase 2: per-frame alternation never leads for K frames -> zero switches.
    const std::uint64_t before = stabilizer.GetTelemetry().axisSwitches;
    const int lockedAxis = out.axis;
    for (int i = 0; i < kFrames; ++i) {
        const int axis = (i % 2 == 0) ? 1 : 0;
        stabilizer.Filter(SpatialSplit{ .axis = axis, .offset = 0.5f }, 0.9f, 1.0 + 0.01 * (i + 1), out);
        CHECK(out.axis == lockedAxis);
    }
    CHECK(stabilizer.GetTelemetry().axisSwitches == before);
}

} // namespace

int main() {
    std::printf("=== SplitStabilizer Unit Tests ===\n");
    TestInitialization();
    TestAxisHysteresis();
    TestOffsetSmoothingAndDeadband();
    TestRebuildRateLimiting();
    TestSuppressedRebuildIsDeferredNotDropped();
    TestOscillatingPredictionSwitchesAtMostOncePerWindow();

    std::printf("Summary: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}

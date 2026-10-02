#include "nosp/render/TelemetryOverlayHUD.hpp"

#include <cmath>
#include <cstdio>

using namespace nosp::render;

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

void TestInitialStateAndConfig() {
    TelemetryOverlayConfig cfg{};
    cfg.visible = true;
    cfg.smoothingFactor = 0.2f;

    TelemetryOverlayHUD hud(cfg);
    CHECK(hud.IsVisible());

    hud.ToggleVisibility();
    CHECK(!hud.IsVisible());

    hud.SetVisible(true);
    CHECK(hud.IsVisible());

    std::printf("test_initial_state_and_config: visibility and config verified (PASS)\n");
}

void TestEMASmoothing() {
    TelemetryOverlayConfig cfg{};
    cfg.smoothingFactor = 0.5f; // 50/50 blend for clean arithmetic assertion

    TelemetryOverlayHUD hud(cfg);

    TelemetryMetrics m1{};
    m1.fps = 60.0f;
    m1.frameTimeMs = 16.0;
    m1.queryLatencyUs = 100.0;
    m1.neuralInferenceLatencyUs = 50.0;
    m1.activeBackendName = "Static SAH BVH";

    hud.Update(m1, 0.016f);
    CHECK(std::abs(hud.GetSmoothedMetrics().fps - 60.0f) < 1e-4f);
    CHECK(std::abs(hud.GetSmoothedMetrics().frameTimeMs - 16.0) < 1e-4);

    TelemetryMetrics m2{};
    m2.fps = 40.0f;
    m2.frameTimeMs = 24.0;
    m2.queryLatencyUs = 200.0;
    m2.neuralInferenceLatencyUs = 70.0;
    m2.activeBackendName = "NOSP Neural";

    hud.Update(m2, 0.016f);
    // (60 * 0.5 + 40 * 0.5) = 50
    CHECK(std::abs(hud.GetSmoothedMetrics().fps - 50.0f) < 1e-3f);
    // (16 * 0.5 + 24 * 0.5) = 20
    CHECK(std::abs(hud.GetSmoothedMetrics().frameTimeMs - 20.0) < 1e-3);
    // (100 * 0.5 + 200 * 0.5) = 150
    CHECK(std::abs(hud.GetSmoothedMetrics().queryLatencyUs - 150.0) < 1e-3);
    // (50 * 0.5 + 70 * 0.5) = 60
    CHECK(std::abs(hud.GetSmoothedMetrics().neuralInferenceLatencyUs - 60.0) < 1e-3);

    CHECK(hud.GetSmoothedMetrics().activeBackendName == "NOSP Neural");

    std::printf("test_ema_smoothing: EMA smoothing correctly filters latency metrics (PASS)\n");
}

void TestDirectCountersAndSummaryString() {
    TelemetryOverlayHUD hud;

    TelemetryMetrics m{};
    m.fps = 60.0f;
    m.frameTimeMs = 16.6;
    m.queryLatencyUs = 85.0;
    m.neuralInferenceLatencyUs = 45.0;
    m.boxTests = 12345;
    m.triTests = 6789;
    m.visibleInstances = 200;
    m.totalInstances = 1000;
    m.memoryBytes = 1024 * 512; // 512 KB
    m.activeBackendName = "Uniform Grid";

    hud.Update(m);

    CHECK(hud.GetSmoothedMetrics().boxTests == 12345);
    CHECK(hud.GetSmoothedMetrics().triTests == 6789);
    CHECK(hud.GetSmoothedMetrics().visibleInstances == 200);
    CHECK(hud.GetSmoothedMetrics().totalInstances == 1000);
    CHECK(hud.GetSmoothedMetrics().memoryBytes == 1024 * 512);

    std::string summary = hud.FormatSummaryString();
    CHECK(summary.find("Uniform Grid") != std::string::npos);
    CHECK(summary.find("512 KB") != std::string::npos);
    CHECK(summary.find("12345") != std::string::npos);

    std::printf("test_direct_counters: counters and summary formatting verified (PASS)\n");
}

void TestHeadlessDrawSafety() {
    TelemetryOverlayHUD hud;
    // Calling Draw with no Raylib window must safely no-op via IsWindowReady()
    hud.Draw(1280, 720);
    CHECK(hud.IsVisible());

    std::printf("test_headless_draw_safety: headless Draw() executes safely without OpenGL window (PASS)\n");
}

} // namespace

int main() {
    std::printf("Running telemetry-overlay-hud tests...\n");
    TestInitialStateAndConfig();
    TestEMASmoothing();
    TestDirectCountersAndSummaryString();
    TestHeadlessDrawSafety();

    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}

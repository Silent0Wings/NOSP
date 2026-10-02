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

void TestGraphSeriesRingBuffer() {
    TelemetryGraphSeries series(3);
    CHECK(series.Capacity() == 3);
    CHECK(series.Empty());
    CHECK(series.Size() == 0);
    CHECK(series.Latest() == 0.0);
    CHECK(series.Min() == 0.0);
    CHECK(series.Max() == 0.0);
    CHECK(series.Mean() == 0.0);
    CHECK(series.At(0) == 0.0); // out-of-range stays safe

    series.Push(10.0);
    series.Push(30.0);
    CHECK(series.Size() == 2);
    CHECK(series.At(0) == 10.0); // chronological: oldest first
    CHECK(series.At(1) == 30.0);
    CHECK(series.Latest() == 30.0);
    CHECK(series.Min() == 10.0);
    CHECK(series.Max() == 30.0);
    CHECK(std::abs(series.Mean() - 20.0) < 1e-9);

    // Overflow wraps: push 20 then 50 -> oldest (10) is evicted, size stays 3.
    series.Push(20.0);
    CHECK(series.Size() == 3);
    series.Push(50.0);
    CHECK(series.Size() == 3); // capped at capacity
    CHECK(series.At(0) == 30.0); // 10 evicted
    CHECK(series.At(1) == 20.0);
    CHECK(series.At(2) == 50.0);
    CHECK(series.Latest() == 50.0);
    CHECK(series.Min() == 20.0);
    CHECK(series.Max() == 50.0);

    series.Clear();
    CHECK(series.Empty());
    CHECK(series.Size() == 0);

    std::printf("test_graph_series_ring_buffer: ring buffer wraparound and stats verified (PASS)\n");
}

void TestGraphHistoriesAndToggles() {
    TelemetryOverlayConfig cfg{};
    cfg.historySamples = 4;
    cfg.showGraphs = true;
    cfg.smoothingFactor = 0.5f; // 50/50 blend for clean arithmetic assertion

    TelemetryOverlayHUD hud(cfg);
    CHECK(hud.AreGraphsVisible());

    hud.ToggleGraphs();
    CHECK(!hud.AreGraphsVisible());
    hud.SetGraphsVisible(true);
    CHECK(hud.AreGraphsVisible());

    TelemetryMetrics m{};
    m.frameTimeMs = 16.0;
    m.queryLatencyUs = 80.0;
    m.memoryBytes = 2048; // -> 2 KB in history
    m.visibleInstances = 7;
    hud.Update(m);

    m.frameTimeMs = 24.0;
    m.queryLatencyUs = 120.0;
    m.memoryBytes = 4096; // -> 4 KB
    m.visibleInstances = 3;
    hud.Update(m);

    CHECK(hud.GetFrameTimeHistory().Size() == 2);
    CHECK(hud.GetFrameTimeHistory().At(0) == 16.0);
    CHECK(hud.GetFrameTimeHistory().At(1) == 24.0);
    CHECK(hud.GetQueryLatencyHistory().Latest() == 120.0);
    CHECK(hud.GetMemoryHistory().At(0) == 2.0); // bytes converted to KB
    CHECK(hud.GetMemoryHistory().At(1) == 4.0);
    CHECK(hud.GetVisibleCountHistory().Min() == 3.0);
    CHECK(hud.GetVisibleCountHistory().Max() == 7.0);

    // Graph history records raw samples even though text rows show EMA values.
    CHECK(std::abs(hud.GetSmoothedMetrics().frameTimeMs - 20.0) < 1e-3);

    std::printf("test_graph_histories_and_toggles: graph channels record raw samples (PASS)\n");
}

void TestGraphSummaryString() {
    TelemetryOverlayHUD hud;

    TelemetryMetrics m{};
    m.frameTimeMs = 10.0;
    m.queryLatencyUs = 50.0;
    m.memoryBytes = 1024;
    m.visibleInstances = 5;
    hud.Update(m);

    m.frameTimeMs = 20.0;
    m.queryLatencyUs = 150.0;
    m.memoryBytes = 3072;
    m.visibleInstances = 15;
    hud.Update(m);

    const std::string summary = hud.FormatSummaryString();
    CHECK(summary.find("Graph frame ms: 10.0 / 15.0 / 20.0") != std::string::npos);
    CHECK(summary.find("Graph query us: 50.0 / 100.0 / 150.0") != std::string::npos);
    CHECK(summary.find("Graph memory KB: 1.0 / 2.0 / 3.0") != std::string::npos);
    CHECK(summary.find("Graph visible: 5.0 / 10.0 / 15.0") != std::string::npos);

    std::printf("test_graph_summary_string: graph window statistics exported in summary (PASS)\n");
}

void TestHeadlessDrawSafetyWithGraphs() {
    TelemetryOverlayConfig cfg{};
    cfg.showGraphs = true;
    TelemetryOverlayHUD hud(cfg);

    TelemetryMetrics m{};
    m.frameTimeMs = 16.0;
    m.visibleInstances = 1;
    hud.Update(m);

    // Draw must no-op headlessly even with the graph panel enabled and data present.
    hud.Draw(1280, 720);
    CHECK(hud.IsVisible());
    CHECK(hud.AreGraphsVisible());

    std::printf("test_headless_draw_safety_with_graphs: graph Draw() headless-safe (PASS)\n");
}

} // namespace

int main() {
    std::printf("Running telemetry-overlay-hud tests...\n");
    TestInitialStateAndConfig();
    TestEMASmoothing();
    TestDirectCountersAndSummaryString();
    TestHeadlessDrawSafety();
    TestGraphSeriesRingBuffer();
    TestGraphHistoriesAndToggles();
    TestGraphSummaryString();
    TestHeadlessDrawSafetyWithGraphs();

    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}

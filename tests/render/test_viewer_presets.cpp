#include "nosp/render/ViewerPresets.hpp"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>

using nosp::render::ViewerController;
using nosp::render::ViewerPresetType;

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

#define CHECK_STR_EQ(a, b)                                                           \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (std::strcmp((a), (b)) != 0) {                                            \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: '%s' != '%s'\n",                        \
                         __FILE__, __LINE__, (a), (b));                              \
        }                                                                            \
    } while (0)

void TestPresetInitializationAndNames() {
    ViewerController controller;
    CHECK(controller.GetActivePresetType() == ViewerPresetType::ORBIT_INSPECTION);
    CHECK_STR_EQ(controller.GetActivePresetName(), "Orbit Inspection");
    CHECK(controller.GetActivePreset() != nullptr);
}

void TestPresetSwitchingAndCycling() {
    ViewerController controller;

    // Direct switches
    controller.SetPreset(ViewerPresetType::SPATIAL_PARTITION);
    CHECK(controller.GetActivePresetType() == ViewerPresetType::SPATIAL_PARTITION);
    CHECK_STR_EQ(controller.GetActivePresetName(), "Spatial Partition");

    controller.SetPreset(ViewerPresetType::TELEMETRY_HUD);
    CHECK(controller.GetActivePresetType() == ViewerPresetType::TELEMETRY_HUD);
    CHECK_STR_EQ(controller.GetActivePresetName(), "Telemetry HUD");

    // Cycling
    controller.CyclePreset();
    CHECK(controller.GetActivePresetType() == ViewerPresetType::ORBIT_INSPECTION);

    controller.CyclePreset();
    CHECK(controller.GetActivePresetType() == ViewerPresetType::SPATIAL_PARTITION);

    controller.CyclePreset();
    CHECK(controller.GetActivePresetType() == ViewerPresetType::TELEMETRY_HUD);
}

void TestSharedContextIntegrity() {
    ViewerController controller;
    auto& ctx = controller.GetContext();

    ctx.activeBackend = "TinyBVH";
    ctx.metrics.visibleInstances = 450;
    ctx.metrics.totalInstances = 1000;
    ctx.activeSplit.axis = 2;
    ctx.activeSplit.offset = 0.75f;
    ctx.isPaused = true;

    CHECK(controller.GetContext().activeBackend == "TinyBVH");
    CHECK(controller.GetContext().metrics.visibleInstances == 450);
    CHECK(controller.GetContext().activeSplit.axis == 2);
    CHECK(controller.GetContext().isPaused == true);
}

void TestHeadlessUpdateAndDrawSafety() {
    ViewerController controller;
    Camera3D cam{};
    cam.position = { 0.0f, 5.0f, 10.0f };
    cam.target = { 0.0f, 0.0f, 0.0f };
    cam.up = { 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;

    for (int i = 0; i < 3; ++i) {
        controller.CyclePreset();
        controller.Update(0.016f, cam);
        controller.Draw3D(cam);
        controller.Draw2D(1280, 720);
    }

    CHECK(true);
}

} // namespace

int main() {
    std::printf("Running nosp viewer presets unit tests...\n");

    TestPresetInitializationAndNames();
    TestPresetSwitchingAndCycling();
    TestSharedContextIntegrity();
    TestHeadlessUpdateAndDrawSafety();

    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}

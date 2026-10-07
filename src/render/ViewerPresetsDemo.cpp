// ViewerPresetsDemo: interactive preset switcher showcasing the three
// nosp::render viewer presets (Orbit Inspection, Spatial Partition, Telemetry
// HUD) behind one ViewerController. The shared context is fed every frame with
// synthetic-but-plausible telemetry: frame/latency figures derive from
// GetFrameTime() plus a small deterministic LCG, while the split axis/offset
// and the spatial backend name cycle on timers. A persistent control guide
// card shows the active preset (highlighted row per preset) and the hotkey
// legend.
//
// Controls (handled inside ViewerController::HandleGlobalInput() - the demo
// only documents these, it does not handle them again):
//   1 / 2 / 3 : switch preset (Orbit Inspection / Spatial Partition / Telemetry HUD)
//   TAB       : cycle preset
//   SPACE     : pause / resume synthetic telemetry evolution
//   H         : toggle help / control guide card
//   G         : toggle gizmo overlays
// Demo-local keys:
//   MOUSE     : orbit (drag) / zoom (wheel)
//   R         : reset camera (the capture-snapshot bump is done by the controller)
//   ESC       : quit (clean teardown: unload mesh, controller scope, CloseWindow)
//
// Usage: nosp_viewer_presets_demo [--smoke <frames>]
//   --smoke N  run N frames round-robining through all three presets (so each
//              one runs at least once), then take the same clean-exit path as
//              ESC and print "SMOKE OK" to stdout.

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>

// Vendored Raylib headers last and under a diagnostic shield so their
// -Wall/-Wextra noise cannot leak into this TU (CMake also marks the include
// dir SYSTEM). The nosp header pulls raylib.h/raymath.h transitively via
// nosp/Core.hpp, so it sits inside the shield too. GCC needs the explicit
// -Wmissing-field-initializers name here (raymath.h `{ 0 }` aggregate inits);
// group names alone do not suppress it. The shield covers only the includes,
// while demo code compiles under the normal warning set.
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wall"
#pragma GCC diagnostic ignored "-Wextra"
#pragma GCC diagnostic ignored "-Wmissing-field-initializers"
#include "nosp/render/ViewerPresets.hpp"
#include "nosp/render/example/SceneDraw.hpp"
#include "raylib.h"
#include "raymath.h"
#pragma GCC diagnostic pop

using nosp::render::IViewerPreset;
using nosp::render::TelemetryMetrics;
using nosp::render::ViewerController;
using nosp::render::ViewerPresetType;
using nosp::render::ViewerSharedContext;
using nosp::render::example::DollyMode;
using nosp::render::example::HandleMouseOrbit;
using nosp::render::example::OrbitCameraState;
using nosp::render::example::OrbitInputProfile;
using nosp::render::example::ToVector3;

namespace {

constexpr int kScreenW = 1280;
constexpr int kScreenH = 720;

// Spatial backend names cycled through the shared context. Static storage:
// assigning these into ViewerSharedContext::activeBackend (std::string) stays
// inside the small-string buffer and never heap-allocates per frame.
const char* const kBackends[] = {
    "BruteForce", "UniformGrid", "Octree", "BVH", "NOSP"
};
constexpr std::size_t kBackendCount = sizeof(kBackends) / sizeof(kBackends[0]);

// Plausible per-backend telemetry figures: query latency (microseconds),
// AABB box tests per frame, and acceleration-structure footprint (bytes).
constexpr float kBackendQueryUs[] = { 92.0f, 44.0f, 27.0f, 17.0f, 11.0f };
constexpr std::uint64_t kBackendBoxTests[] = { 18000, 3600, 1700, 950, 720 };
constexpr std::size_t kBackendMemoryBytes[] = { 2048, 131072, 262144, 393216, 2621440 };

// Synthetic-evolution timers (seconds of simulated time).
constexpr float kSplitAxisPeriod = 2.5f;
constexpr float kBackendPeriod = 3.5f;

// Camera orbit defaults and clamps.
constexpr float kDefaultYaw = 0.85f;
constexpr float kDefaultPitch = 0.55f;
constexpr float kDefaultDist = 8.0f;
constexpr float kMinCamDist = 2.5f;
constexpr float kMaxCamDist = 30.0f;

// Control guide card geometry (right edge, clear of the preset HUDs).
constexpr int kGuideX = kScreenW - 312;
constexpr int kGuideY = 36;
constexpr int kGuideW = 300;
constexpr int kGuideRowH = 20;
constexpr int kGuideBodyH = 322;

// Small deterministic LCG: zero heap, reproducible telemetry jitter.
constexpr std::uint32_t kLcgSeed = 20261005u;

std::uint32_t NextLcg(std::uint32_t& state) {
    state = state * 1664525u + 1013904223u;
    return state;
}

// Uniform float in [0, 1).
float LcgUnit(std::uint32_t& state) {
    return static_cast<float>(NextLcg(state) >> 8) * (1.0f / 16777216.0f);
}

// This demo's old camera used a +X-yaw convention: position =
// dist*(cos(pitch)*cos(yaw), sin(pitch), cos(pitch)*sin(yaw)). The shared
// `OrbitCameraState` measures yaw from +Z, and converting `yawRad = pi/2 - yaw`
// in `float` is not bit-exact, which made raylib's lit shader amplify a ~5e-7
// camera difference into a visible pixel diff. To keep the pixels byte-identical
// we therefore keep the +X yaw IN the `yawRad` field (a thin, local convention)
// and write the position with the same `float` evaluation order the old code
// used. The mouse feel (left-drag only, +-1.4 rad pitch, additive dolly
// 0.8/wheel-step clamped to [2.5, 30]) is the profile below; `yawSign = -1`
// makes `ApplyOrbitInput` do `yaw -= dx*rpp` exactly like the old handler.
constexpr OrbitInputProfile kOrbitProfile{
    0b001, 0.005f, 1.4f, DollyMode::Additive, 0.8f, kMinCamDist, kMaxCamDist, -1.0f };

using OrbitState = OrbitCameraState;

OrbitState MakeDefaultOrbit() {
    OrbitState o{};
    o.target = nosp::render::example::Vec3{ 0.0f, 0.0f, 0.0f };
    o.distance = kDefaultDist;
    o.yawRad = kDefaultYaw;   // stored +X (this demo's legacy convention)
    o.pitchRad = kDefaultPitch;
    o.fovyDeg = 45.0f;
    return o;
}

/// Local +X-yaw camera write, matching the legacy float evaluation order exactly.
void ApplyOrbit(const OrbitState& o, Camera3D& cam) {
    cam.target = ToVector3(o.target);
    cam.position = {
        o.distance * std::cos(o.pitchRad) * std::cos(o.yawRad),
        o.distance * std::sin(o.pitchRad),
        o.distance * std::cos(o.pitchRad) * std::sin(o.yawRad)
    };
    cam.up = { 0.0f, 1.0f, 0.0f };
    cam.fovy = o.fovyDeg;
    cam.projection = CAMERA_PERSPECTIVE;
}

// Synthetic-evolution state (advances only while the controller is unpaused).
struct SynthState {
    float simTime = 0.0f;
    float splitTimer = 0.0f;
    float backendTimer = 0.0f;
    int splitAxis = 0;
    std::size_t backendIdx = 0;
    std::uint32_t lcg = kLcgSeed;
};

// Feed the shared context with synthetic-but-plausible telemetry. Everything
// comes from static tables and scalar math - zero heap allocations per frame.
// `frameMs` is passed in so a smoke-shot run can freeze the clock.
void FeedSharedContext(ViewerSharedContext& ctx, float simTime, std::size_t backendIdx,
                       nosp::SpatialSplit split, std::uint32_t& lcg, double frameMs) {
    ctx.activeSplit = split;
    ctx.activeBackend = kBackends[backendIdx];

    const float waveA = std::sin(simTime * 1.7f);
    const float waveB = std::sin(simTime * 0.6f);

    TelemetryMetrics& m = ctx.metrics;
    m.fps = (frameMs > 0.0) ? static_cast<float>(1000.0 / frameMs) : 0.0f;
    m.frameTimeMs = frameMs + static_cast<double>(0.35f * (LcgUnit(lcg) - 0.5f));
    m.queryLatencyUs = static_cast<double>(
        kBackendQueryUs[backendIdx] * (1.0f + 0.12f * waveA) + 2.0f * (LcgUnit(lcg) - 0.5f));
    m.neuralInferenceLatencyUs = static_cast<double>(
        120.0f + 25.0f * waveB + 6.0f * (LcgUnit(lcg) - 0.5f));
    m.boxTests = static_cast<std::uint64_t>(
        static_cast<float>(kBackendBoxTests[backendIdx]) * (1.0f + 0.15f * waveB) + 64.0f * LcgUnit(lcg));
    m.triTests = m.boxTests / 7u + static_cast<std::uint64_t>(32.0f * LcgUnit(lcg));
    m.totalInstances = 256;
    m.visibleInstances = std::min(static_cast<std::size_t>(
                                      128.0f + 60.0f * waveB + 8.0f * LcgUnit(lcg)),
                                  m.totalInstances);
    m.memoryBytes = kBackendMemoryBytes[backendIdx];
    m.activeBackendName = kBackends[backendIdx];
}

// Persistent control guide card: active preset name, one highlighted row per
// preset, and the full hotkey legend. Hidden together with the controller's
// own help banner when the H flag is off.
void DrawControlGuide(const ViewerController& controller, const ViewerSharedContext& ctx) {
    if (!ctx.showHelp) {
        DrawText("[H] control guide", kScreenW - 170, kScreenH - 46, 14, Color{ 200, 200, 200, 160 });
        return;
    }

    DrawRectangle(kGuideX, kGuideY, kGuideW, kGuideBodyH, Color{ 14, 17, 22, 225 });
    DrawRectangleLines(kGuideX, kGuideY, kGuideW, kGuideBodyH, Color{ 70, 80, 100, 200 });

    DrawText("NOSP VIEWER PRESETS DEMO", kGuideX + 10, kGuideY + 7, 16, GOLD);

    char line[112];
    std::snprintf(line, sizeof(line), "Active: %s", controller.GetActivePresetName());
    DrawText(line, kGuideX + 10, kGuideY + 30, 14, RAYWHITE);

    struct PresetRow { ViewerPresetType type; const char* label; };
    static constexpr PresetRow kPresetRows[] = {
        { ViewerPresetType::ORBIT_INSPECTION,  "[1] Orbit Inspection"  },
        { ViewerPresetType::SPATIAL_PARTITION, "[2] Spatial Partition" },
        { ViewerPresetType::TELEMETRY_HUD,     "[3] Telemetry HUD"     },
    };

    int row = kGuideY + 54;
    for (const PresetRow& r : kPresetRows) {
        const bool active = (controller.GetActivePresetType() == r.type);
        if (active) {
            DrawRectangle(kGuideX + 6, row - 2, kGuideW - 12, kGuideRowH, Color{ 46, 68, 112, 230 });
        }
        DrawText(active ? ">" : " ", kGuideX + 12, row + 2, 14, GOLD);
        DrawText(r.label, kGuideX + 28, row + 2, 14, active ? YELLOW : LIGHTGRAY);
        row += kGuideRowH;
    }

    row += 6;
    DrawLine(kGuideX + 8, row, kGuideX + kGuideW - 8, row, Color{ 70, 80, 100, 200 });
    row += 8;

    DrawText("[TAB]   Cycle preset",        kGuideX + 12, row + 2, 14, LIGHTGRAY); row += kGuideRowH;
    DrawText("[SPACE] Pause / resume",      kGuideX + 12, row + 2, 14, LIGHTGRAY); row += kGuideRowH;
    DrawText("[H]     Help on/off",         kGuideX + 12, row + 2, 14, LIGHTGRAY); row += kGuideRowH;
    DrawText("[G]     Gizmos on/off",       kGuideX + 12, row + 2, 14, LIGHTGRAY); row += kGuideRowH;
    DrawText("[R]     Reset view + capture", kGuideX + 12, row + 2, 14, LIGHTGRAY); row += kGuideRowH;
    DrawText("[ESC]   Exit demo",           kGuideX + 12, row + 2, 14, LIGHTGRAY); row += kGuideRowH;

    row += 6;
    DrawLine(kGuideX + 8, row, kGuideX + kGuideW - 8, row, Color{ 70, 80, 100, 200 });
    row += 8;

    std::snprintf(line, sizeof(line), "Backend: %s", ctx.activeBackend.c_str());
    DrawText(line, kGuideX + 12, row + 2, 14, SKYBLUE);
    row += kGuideRowH;

    const char* axisStr = (ctx.activeSplit.axis == 0) ? "X" : (ctx.activeSplit.axis == 1) ? "Y" : "Z";
    std::snprintf(line, sizeof(line), "Split:   %s @ %.2f", axisStr,
                  static_cast<double>(ctx.activeSplit.offset));
    DrawText(line, kGuideX + 12, row + 2, 14, SKYBLUE);
    row += kGuideRowH;

    std::snprintf(line, sizeof(line), "State:   %s  |  Gizmos %s",
                  ctx.isPaused ? "PAUSED" : "RUNNING", ctx.showGizmos ? "ON" : "off");
    DrawText(line, kGuideX + 12, row + 2, 14, ctx.isPaused ? ORANGE : LIME);
}

} // namespace

int main(int argc, char** argv) {
    int smokeFrames = -1;
    const char* smokeShotPath = nullptr;
    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--smoke") == 0 && i + 1 < argc) {
            const long v = std::strtol(argv[++i], nullptr, 10);
            smokeFrames = (v > 0) ? static_cast<int>(v) : 1;
        } else if (std::strcmp(argv[i], "--smoke-shot") == 0 && i + 1 < argc) {
            smokeShotPath = argv[++i];
        }
    }
    // A smoke run must reach every preset at least once: the round-robin below
    // advances one preset per frame, so the floor is three frames.
    if (smokeFrames > 0 && smokeFrames < 3) {
        smokeFrames = 3;
    }

    SetConfigFlags(FLAG_MSAA_4X_HINT | FLAG_VSYNC_HINT);
    InitWindow(kScreenW, kScreenH, "NOSP Viewer Presets Demo");
    SetTargetFPS(60);

    {
        // Target mesh at the origin + ground grid; both RAII objects destruct
        // at scope exit, so the controller teardown and the model unload run
        // before CloseWindow.
        nosp::render::ModelHandle target(LoadModelFromMesh(GenMeshSphere(1.25f, 32, 16)));
        ViewerController controller;

        OrbitState orbit = MakeDefaultOrbit();
        Camera3D camera{};
        ApplyOrbit(orbit, camera);

        SynthState synth;
        int frameIdx = 0;

        while (!WindowShouldClose()) {
            // ---- Demo-local input (camera + exit) ----
            // Preset switching (1/2/3/TAB), pause (SPACE), help (H), gizmos (G)
            // and the capture request (R) are handled exactly once per frame by
            // ViewerController::HandleGlobalInput() further below - no keys are
            // double-handled here. R is split on purpose: the controller bumps
            // captureRequestedCount, the demo resets the camera.
            HandleMouseOrbit(orbit, kOrbitProfile);
            if (IsKeyPressed(KEY_R)) {
                orbit = MakeDefaultOrbit();
            }
            if (IsKeyPressed(KEY_ESCAPE)) {
                break;
            }
            ApplyOrbit(orbit, camera);

            const float dt = (smokeShotPath != nullptr) ? (1.0f / 60.0f) : GetFrameTime();
            ViewerSharedContext& ctx = controller.GetContext();

            // Smoke mode: round-robin all three presets via SetPreset().
            if (smokeFrames > 0) {
                controller.SetPreset(static_cast<ViewerPresetType>(frameIdx % 3));
            }

            // ---- Synthetic telemetry (frozen while paused) ----
            if (!ctx.isPaused) {
                synth.simTime += dt;
                synth.splitTimer += dt;
                synth.backendTimer += dt;
                if (synth.splitTimer >= kSplitAxisPeriod) {
                    synth.splitTimer -= kSplitAxisPeriod;
                    synth.splitAxis = (synth.splitAxis + 1) % 3;
                }
                if (synth.backendTimer >= kBackendPeriod) {
                    synth.backendTimer -= kBackendPeriod;
                    synth.backendIdx = (synth.backendIdx + 1) % kBackendCount;
                }
            }
            const float splitT = 0.5f + 0.45f * std::sin(synth.simTime * 0.35f);
            FeedSharedContext(ctx, synth.simTime, synth.backendIdx,
                              nosp::SpatialSplit{ synth.splitAxis, splitT }, synth.lcg,
                              (smokeShotPath != nullptr)
                                  ? (1000.0 / 60.0)
                                  : static_cast<double>(GetFrameTime()) * 1000.0);

            // ---- Input pass + preset update, exactly once each per frame ----
            // ViewerController::Update() is documented as "update active preset
            // and process inputs": its body is HandleGlobalInput() followed by
            // the active preset's Update(). Raylib latches IsKeyPressed() for
            // the whole frame, so calling HandleGlobalInput() *and*
            // controller.Update() would double-fire TAB/1-3/SPACE/H/G/R
            // (SPACE/H/G would toggle twice and become no-ops). The two passes
            // therefore run explicitly, in the documented order - equivalently
            // one controller.Update(dt, camera) minus its internal input pass.
            controller.HandleGlobalInput();
            if (IViewerPreset* active = controller.GetActivePreset()) {
                active->Update(dt, camera);
            }

            // ---- 3D pass: scene + active preset gizmos ----
            BeginDrawing();
            ClearBackground(Color{ 24, 26, 30, 255 });

            BeginMode3D(camera);
            DrawGrid(20, 1.0f);
            DrawModel(target.Get(), Vector3Zero(), 1.0f, Color{ 140, 180, 240, 255 });
            if (ctx.showGizmos) {
                DrawModelWires(target.Get(), Vector3Zero(), 1.0f, Color{ 40, 60, 100, 180 });
            }
            controller.Draw3D(camera);
            EndMode3D();

            // ---- 2D pass: preset HUDs, controller banners, guide card ----
            controller.Draw2D(kScreenW, kScreenH);
            DrawControlGuide(controller, ctx);
            EndDrawing();

            ++frameIdx;
            if (smokeFrames > 0 && frameIdx >= smokeFrames) {
                break;
            }
        }
    } // controller + target model destroyed here (RAII), before CloseWindow

    // ---- Clean teardown (same path for ESC and --smoke) ----
    if (smokeFrames > 0 && smokeShotPath != nullptr) TakeScreenshot(smokeShotPath);
    CloseWindow();

    if (smokeFrames > 0) {
        std::printf("SMOKE OK\n");
        std::fflush(stdout);
    }
    return 0;
}

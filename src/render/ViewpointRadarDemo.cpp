// ViewpointRadarDemo: interactive orbit camera around a target mesh with a
// ViewpointRadar HUD (Lambert azimuthal equal-area disc). 256 deterministic
// Fibonacci-sphere training viewpoints spread across the trained orbital
// range feed the radar; the live camera blip, heading cone and out-of-bounds
// telemetry update every frame with zero heap allocations in the frame loop.
//
// Controls:
//   MOUSE DRAG  : orbit the camera around the target
//   MOUSE WHEEL : zoom (camera distance; may leave the trained range -> OOB)
//   SPACE       : pause / resume slow auto-orbit
//   H           : toggle HUD + help card (also radar visibility)
//   G           : toggle gizmo extras (orbit-range rings, wireframe overlay)
//   TAB         : cycle radar layers (both -> points -> grid -> blip only)
//   R           : reset camera to the default pose
//   ESC         : quit (clean teardown: unload model, then CloseWindow)
//
// The orange ring on the radar is the held-out cap boundary (cap_holdout's y > 0.7);
// inside it the camera is extrapolating and an EXTRAPOLATING badge shows.
//
// Usage: nosp_viewpoint_radar_demo [--smoke <frames>] [--smoke-shot PNG] [--pitch RAD]
//   --smoke-shot PNG  with --smoke, write the last frame.
//   --pitch RAD       start at this orbit pitch instead of the default.
//   --smoke N  run N frames headless-ish, then take the clean-exit path and
//              print "SMOKE OK" to stdout.

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

#include "nosp/render/GizmoOverlays.hpp"
#include "nosp/render/ViewpointRadar.hpp"
#include "nosp/render/example/SceneDraw.hpp"
#include "raylib.h"
#include "raymath.h"

using nosp::render::RadarSample;
using nosp::render::ViewpointRadar;
using nosp::render::ViewpointRadarConfig;
using nosp::render::example::ApplyOrbitCamera;
using nosp::render::example::OrbitCameraState;
using nosp::render::example::YawOrigin;

namespace {

constexpr int kScreenW = 1280;
constexpr int kScreenH = 720;

constexpr int kTrainingCount = 256;
constexpr float kGoldenAngle = 2.399963229728653f;

// Trained orbital range around the target (world units).
constexpr float kMinTrainedRadius = 6.0f;
constexpr float kMaxTrainedRadius = 14.0f;

// Camera zoom clamp: wide enough to leave the trained range on both sides,
// so the radar out-of-bounds path is demonstrable.
constexpr float kMinCamDist = 2.5f;
constexpr float kMaxCamDist = 40.0f;

// Default camera pose (inside the trained range).
constexpr float kDefaultYaw = 0.85f;
constexpr float kDefaultPitch = 0.55f;
constexpr float kDefaultDist = 10.0f;

constexpr float kPitchClamp = 1.45f;
constexpr float kAutoOrbitSpeed = 0.12f;   // rad/s
constexpr float kDragSensitivity = 0.005f;
constexpr float kZoomStep = 1.2f;
constexpr float kTau = 6.28318530718f;

// Radar layer cycle driven by TAB.
constexpr int kLayerCount = 4;
const char* const kLayerNames[kLayerCount] = {
    "points + grid", "points only", "grid only", "blip only"
};

const char* const kHelpLines[] = {
    "CONTROLS",
    "MOUSE DRAG    orbit camera",
    "MOUSE WHEEL   zoom distance",
    "SPACE         pause/resume auto-orbit",
    "H             toggle HUD + help",
    "G             toggle gizmo rings/wireframe",
    "TAB           cycle radar layers",
    "R             reset camera pose",
    "ESC           quit",
};
constexpr int kHelpLineCount = static_cast<int>(sizeof(kHelpLines) / sizeof(kHelpLines[0]));

/// Deterministic Fibonacci-sphere viewpoints with radius spread across the
/// trained orbital range. Setup-time only: reserved once, never touched again.
std::vector<RadarSample> BuildTrainingSamples() {
    std::vector<RadarSample> samples;
    samples.reserve(kTrainingCount);
    for (int i = 0; i < kTrainingCount; ++i) {
        const float t = (static_cast<float>(i) + 0.5f) / static_cast<float>(kTrainingCount);
        const float y = 1.0f - 2.0f * t;
        const float ring = std::sqrt(std::max(0.0f, 1.0f - y * y));
        const float phi = static_cast<float>(i) * kGoldenAngle;

        // Golden-ratio stride spreads radii deterministically over [min, max].
        const float frac = std::fmod(static_cast<float>(i) * 0.61803398875f, 1.0f);
        const float radius = kMinTrainedRadius + (kMaxTrainedRadius - kMinTrainedRadius) * frac;

        RadarSample s;
        s.position = { radius * ring * std::cos(phi), radius * y, radius * ring * std::sin(phi) };
        s.bestAxis = i % 3;
        s.score = 0.25f + 0.75f * std::fmod(static_cast<float>(i) * 0.38196601125f, 1.0f);
        samples.push_back(s);
    }
    return samples;
}

// The demo's orbit state is the shared `OrbitCameraState`: this demo's legacy
// camera measured yaw from +X, so the origin is DECLARED (`yawOrigin =
// YawOrigin::PlusX`) instead of being re-derived, and the shared camera write
// evaluates the legacy float expression in its original operand order -- the
// camera stays bit-identical to the private writer this file used to keep.
using OrbitState = OrbitCameraState;

OrbitState MakeDefaultOrbit() {
    OrbitState o{};
    o.target = nosp::render::example::Vec3{ 0.0f, 0.0f, 0.0f };
    o.distance = kDefaultDist;
    o.yawRad = kDefaultYaw;
    o.pitchRad = kDefaultPitch;
    o.fovyDeg = 45.0f; // matches the camera's one-time init below
    o.yawOrigin = YawOrigin::PlusX;
    return o;
}

void HandleCameraInput(OrbitState& orbit) {
    if (IsMouseButtonDown(MOUSE_BUTTON_LEFT) || IsMouseButtonDown(MOUSE_BUTTON_RIGHT) ||
        IsMouseButtonDown(MOUSE_BUTTON_MIDDLE)) {
        const Vector2 delta = GetMouseDelta();
        orbit.yawRad -= delta.x * kDragSensitivity;
        orbit.pitchRad += delta.y * kDragSensitivity;
        orbit.pitchRad = std::clamp(orbit.pitchRad, -kPitchClamp, kPitchClamp);
    }
    const float wheel = GetMouseWheelMove();
    if (wheel != 0.0f) {
        orbit.distance = std::clamp(orbit.distance - wheel * kZoomStep, kMinCamDist, kMaxCamDist);
    }
}

/// RAII owner of the generated target model: UnloadModel releases the
/// uploaded mesh deterministically before CloseWindow.
struct ModelOwner {
    Model model{};

    explicit ModelOwner(Mesh mesh) : model(LoadModelFromMesh(mesh)) {}
    ModelOwner(const ModelOwner&) = delete;
    ModelOwner& operator=(const ModelOwner&) = delete;
    ~ModelOwner() {
        if (model.meshCount > 0) UnloadModel(model);
    }
};

/// Ground reference grid plus optional orbit-range rings (line based).
void DrawOrbitRing(float radius, Color color, int segments) {
    for (int i = 0; i < segments; ++i) {
        const float a0 = kTau * static_cast<float>(i) / static_cast<float>(segments);
        const float a1 = kTau * static_cast<float>(i + 1) / static_cast<float>(segments);
        const Vector3 p0 = { radius * std::cos(a0), 0.0f, radius * std::sin(a0) };
        const Vector3 p1 = { radius * std::cos(a1), 0.0f, radius * std::sin(a1) };
        DrawLine3D(p0, p1, color);
    }
}

void DrawTopBar(bool paused, int layer) {
    DrawRectangle(0, 0, kScreenW, 40, Color{ 0, 0, 0, 160 });
    char line[256];
    std::snprintf(line, sizeof(line),
                  "NOSP Viewpoint Radar Demo  |  auto-orbit %s  |  radar layers [TAB]: %s",
                  paused ? "PAUSED" : "ON", kLayerNames[layer]);
    DrawText(line, 10, 8, 18, RAYWHITE);
}

/// Live telemetry readout: heading angle, distance vs trained range, FPS.
void DrawTelemetryCard(const ViewpointRadar& radar, bool paused) {
    const int px = kScreenW - 320;
    const int py = 56;
    DrawRectangle(px, py, 300, 128, Color{ 0, 0, 0, 150 });
    DrawRectangleLines(px, py, 300, 128, Color{ 70, 80, 100, 200 });

    float headingDeg = radar.GetCameraHeadingAngle() * RAD2DEG;
    if (headingDeg < 0.0f) headingDeg += 360.0f;

    char line[128];
    std::snprintf(line, sizeof(line), "Heading: %.1f deg", headingDeg);
    DrawText(line, px + 12, py + 12, 18, SKYBLUE);

    std::snprintf(line, sizeof(line), "Distance: %.2f", radar.GetCurrentDistance());
    DrawText(line, px + 12, py + 38, 18, radar.IsOutOfBounds() ? RED : LIME);

    std::snprintf(line, sizeof(line), "Trained range: [%.1f, %.1f]", kMinTrainedRadius, kMaxTrainedRadius);
    DrawText(line, px + 12, py + 62, 16, LIGHTGRAY);

    std::snprintf(line, sizeof(line), "FPS: %d", GetFPS());
    DrawText(line, px + 12, py + 86, 16, YELLOW);

    std::snprintf(line, sizeof(line), "Auto-orbit: %s", paused ? "PAUSED" : "ON");
    DrawText(line, px + 150, py + 86, 16, GOLD);
}

void DrawHelpCard() {
    const int px = 12;
    const int py = kScreenH - 26 - 18 * kHelpLineCount;
    const int pw = 330;
    const int ph = 14 + 18 * kHelpLineCount;
    DrawRectangle(px, py, pw, ph, Color{ 0, 0, 0, 150 });
    DrawRectangleLines(px, py, pw, ph, Color{ 70, 80, 100, 200 });
    for (int i = 0; i < kHelpLineCount; ++i) {
        DrawText(kHelpLines[i], px + 10, py + 8 + 18 * i, 15, i == 0 ? GOLD : LIGHTGRAY);
    }
}

/// Demo-side out-of-bounds badge: flashing banner plus distance readout.
void DrawOutOfBoundsBadge(float distance, float timeSec) {
    const float pulse = 0.55f + 0.45f * std::sin(timeSec * 6.0f);
    const Color flash = ColorAlpha(Color{ 255, 45, 45, 255 }, pulse);

    const int bx = kScreenW / 2 - 210;
    const int by = 52;
    DrawRectangleRounded(Rectangle{ static_cast<float>(bx), static_cast<float>(by), 420.0f, 54.0f },
                         0.3f, 6, flash);
    DrawText("OUT OF BOUNDS", bx + 118, by + 8, 22, RAYWHITE);

    char line[128];
    std::snprintf(line, sizeof(line), "distance %.2f  vs trained [%.1f, %.1f]",
                  distance, kMinTrainedRadius, kMaxTrainedRadius);
    DrawText(line, bx + 84, by + 34, 15, Color{ 255, 230, 230, 255 });
}

} // namespace

int main(int argc, char** argv) {
    int smokeFrames = -1;
    const char* smokeShotPath = nullptr;
    bool hasPitch = false;
    float startPitch = 0.0f;
    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--smoke") == 0 && i + 1 < argc) {
            const long v = std::strtol(argv[++i], nullptr, 10);
            smokeFrames = (v > 0) ? static_cast<int>(v) : 1;
        } else if (std::strcmp(argv[i], "--smoke-shot") == 0 && i + 1 < argc) {
            smokeShotPath = argv[++i];
        } else if (std::strcmp(argv[i], "--pitch") == 0 && i + 1 < argc) {
            startPitch = std::strtof(argv[++i], nullptr);
            hasPitch = true;
        }
    }

    // ---- Setup: deterministic training data, radar config, camera pose ----
    const std::vector<RadarSample> training = BuildTrainingSamples();

    ViewpointRadarConfig radarCfg;
    radarCfg.centerX = 140.0f;
    radarCfg.centerY = 220.0f;
    radarCfg.radius = 100.0f;
    radarCfg.minTrainedRadius = kMinTrainedRadius;
    radarCfg.maxTrainedRadius = kMaxTrainedRadius;

    ViewpointRadar radar(radarCfg);
    radar.SetTrainingSamples(training);

    Camera3D cam{};
    cam.up = { 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    cam.projection = CAMERA_PERSPECTIVE;

    OrbitState orbit = MakeDefaultOrbit();
    if (hasPitch) orbit.pitchRad = startPitch;
    ApplyOrbitCamera(orbit, cam);

    bool extrapolating = false;
    bool paused = false;
    bool showHud = true;
    bool showGizmos = true;
    int layer = 0;
    int frameIdx = 0;

    SetConfigFlags(FLAG_MSAA_4X_HINT | FLAG_VSYNC_HINT);
    InitWindow(kScreenW, kScreenH, "NOSP Viewpoint Radar Demo");
    SetTargetFPS(60);

    {
        // RAII scope: the model is unloaded before CloseWindow below.
        ModelOwner targetModel{ GenMeshKnot(0.6f, 1.2f, 24, 128) };

        while (!WindowShouldClose()) {
            // ---- Input ----
            HandleCameraInput(orbit);

            if (IsKeyPressed(KEY_SPACE)) paused = !paused;
            if (IsKeyPressed(KEY_H)) {
                showHud = !showHud;
                radar.SetVisible(showHud);
            }
            if (IsKeyPressed(KEY_G)) showGizmos = !showGizmos;
            if (IsKeyPressed(KEY_TAB)) {
                layer = (layer + 1) % kLayerCount;
                ViewpointRadarConfig cfg = radar.GetConfig();
                cfg.showTrainingPoints = (layer == 0 || layer == 1);
                cfg.showGrid = (layer == 0 || layer == 2);
                radar.SetConfig(cfg);
            }
            if (IsKeyPressed(KEY_R)) orbit = MakeDefaultOrbit();
            if (IsKeyPressed(KEY_ESCAPE)) break;

            // ---- Simulation ----
            const float dt = GetFrameTime();
            if (!paused) orbit.yawRad += kAutoOrbitSpeed * dt;
            ApplyOrbitCamera(orbit, cam);

            radar.UpdateCamera(cam, cam.target);
            extrapolating = nosp::render::IsInHeldOutCap(cam.position, cam.target, nosp::render::kHeldOutCapY);

            // ---- 3D pass ----
            BeginDrawing();
            ClearBackground(Color{ 24, 26, 30, 255 });

            BeginMode3D(cam);
            DrawGrid(32, 1.0f);
            DrawModel(targetModel.model, Vector3{ 0.0f, 0.0f, 0.0f }, 1.0f, Color{ 140, 180, 240, 255 });
            if (showGizmos) {
                DrawModelWires(targetModel.model, Vector3{ 0.0f, 0.0f, 0.0f }, 1.0f, Color{ 40, 60, 100, 180 });
                DrawOrbitRing(kMinTrainedRadius, Color{ 80, 220, 120, 180 }, 64);
                DrawOrbitRing(kMaxTrainedRadius, Color{ 235, 120, 75, 180 }, 64);
            }
            EndMode3D();

            // ---- 2D pass ----
            if (showHud) {
                DrawTopBar(paused, layer);
                radar.Draw();
                nosp::render::DrawHeldOutCapBoundary(radarCfg.centerX, radarCfg.centerY, radarCfg.radius,
                                                     nosp::render::kHeldOutCapY, Color{ 255, 150, 40, 230 });
                if (extrapolating) {
                    const int bx = static_cast<int>(radarCfg.centerX - 55.0f);
                    const int by = static_cast<int>(radarCfg.centerY - radarCfg.radius - 24.0f);
                    DrawRectangle(bx, by, 110, 18, Color{ 255, 150, 40, 240 });
                    DrawText("EXTRAPOLATING", bx + 8, by + 4, 10, BLACK);
                }
                DrawTelemetryCard(radar, paused);
                DrawHelpCard();
                if (radar.IsOutOfBounds()) {
                    DrawOutOfBoundsBadge(radar.GetCurrentDistance(), static_cast<float>(GetTime()));
                }
            }
            EndDrawing();

            ++frameIdx;
            if (smokeFrames > 0 && frameIdx >= smokeFrames) break;
        }
    }

    // ---- Clean teardown (same path for ESC and --smoke) ----
    if (smokeFrames > 0 && smokeShotPath != nullptr) TakeScreenshot(smokeShotPath);
    CloseWindow();

    if (smokeFrames > 0) {
        std::printf("RADAR cap_radius=%.4f extrapolating=%d\n",
                    nosp::render::LambertRadiusOfLatitude(nosp::render::kHeldOutCapY), extrapolating ? 1 : 0);
        std::printf("SMOKE OK\n");
        std::fflush(stdout);
    }
    return 0;
}

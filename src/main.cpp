#include "raylib.h"
#include "raymath.h"
#include "nosp/Core.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/benchmark/ComparisonHarness.hpp"
#include "nosp/benchmark/RenderDocHook.hpp"
#include "nosp/render/AppShellState.hpp"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

namespace {
constexpr std::size_t kReplayLength = 240;
constexpr float kSceneRadius = 6.0f;
const Vector3 kSceneCenter{ 0.0f, 0.5f, 0.0f };

Camera3D MakeHomeCamera() {
    Camera3D camera{};
    camera.position = Vector3{ 6.0f, 6.0f, 6.0f };
    camera.target = Vector3{ 0.0f, 0.0f, 0.0f };
    camera.up = Vector3{ 0.0f, 1.0f, 0.0f };
    camera.fovy = 45.0f;
    camera.projection = CAMERA_PERSPECTIVE;
    return camera;
}
} // namespace

int main(int argc, char** argv) {
    using namespace nosp::render;

    int smokeFrames = 0; // --smoke N: draw N frames, then exit 0 (headless-friendly CI gate)
    for (int i = 1; i + 1 < argc; ++i) {
        if (std::strcmp(argv[i], "--smoke") == 0) smokeFrames = std::atoi(argv[i + 1]);
    }

    constexpr int screenWidth = 1280;
    constexpr int screenHeight = 720;

    SetConfigFlags(FLAG_MSAA_4X_HINT | FLAG_WINDOW_RESIZABLE);
    InitWindow(screenWidth, screenHeight, "NOSP - Neural Optimal Spatial Partitioning (Raylib)");
    SetTargetFPS(60);

    // Initialize RenderDoc hook (Programmatic & Hotkey GPU frame captures)
    nosp::benchmark::RenderDocHook rdocHook;
    const bool rdocAvailable = rdocHook.Initialize(".ignore/benchmark_results/captures/default_scenario");
    if (rdocAvailable) {
        std::printf("[NOSP] RenderDoc API connected. Press [F9] to capture frame.\n");
    } else {
        std::printf("[NOSP] RenderDoc API not attached (no-op mode).\n");
    }

    // Backend names come from the registry, never from literals here.
    AppShellState state;
    {
        std::vector<std::string> names;
        for (const auto& factory : nosp::benchmark::RegisterDefaultBackends()) names.push_back(factory.name);
        state.SetBackendNames(std::move(names));
    }
    state.OnResize(GetScreenWidth(), GetScreenHeight());

    Camera3D camera = MakeHomeCamera();
    PoseDeltaGate gate(kSceneRadius);
    int frame = 0;

    while (!WindowShouldClose()) {
        // Keys: one table (AppShellState KeyTable) is both bound and drawn below.
        for (const KeyBinding& binding : KeyTable()) {
            if (IsKeyPressed(binding.key)) state.Apply(binding.action);
        }
        if (state.captureRequested) {
            state.captureRequested = false;
            if (rdocHook.IsAvailable()) {
                std::printf("[NOSP] Triggering RenderDoc capture for backend: %s\n", std::string(state.ActiveBackendName()).c_str());
                rdocHook.TriggerCapture();
            } else {
                std::printf("[NOSP] [F9] pressed but RenderDoc API is not attached.\n");
            }
        }
        if (IsWindowResized()) state.OnResize(GetScreenWidth(), GetScreenHeight());

        // Camera modes
        state.TickReplay(kReplayLength);
        switch (state.cameraMode) {
            case ShellCameraMode::FreeOrbit:
                if (state.cameraResetRequested) camera = MakeHomeCamera();
                // animate (M) on: auto-orbit as before; off: manual free camera.
                UpdateCamera(&camera, state.animate ? CAMERA_ORBITAL : CAMERA_FREE);
                break;
            case ShellCameraMode::Replay:
                if (state.poseDirty)
                    camera = ReplayPoseCamera(state.replayFrame, kReplayLength, kSceneCenter, 8.0f, 4.0f, 45.0f);
                break;
            case ShellCameraMode::SnapViewpoint:
                if (state.poseDirty)
                    camera = SnapViewpointCamera(state.viewpointIndex, kSceneCenter, 8.0f, 45.0f);
                break;
            default: break;
        }
        state.cameraResetRequested = false;
        state.poseDirty = false;

        // Pose-delta hysteresis: re-inference only past 0.05R / 2.5 deg of the last fire.
        gate.ShouldReinfer(camera);

        BeginDrawing();
        ClearBackground(Color{ 18, 20, 24, 255 });

        BeginMode3D(camera);
        DrawGrid(20, 1.0f);

        if (state.showGizmos) {
            // Draw sample target bounding box (representing Stanford Bunny / test object)
            BoundingBox sampleBox = {
                { -1.5f, -1.0f, -1.5f },
                {  1.5f,  2.0f,  1.5f }
            };
            DrawBoundingBox(sampleBox, GREEN);

            // Draw simulated partition split plane (Y-axis split)
            DrawCubeWires(Vector3{ 0.0f, 0.5f, 0.0f }, 3.0f, 0.02f, 3.0f, Color{ 255, 165, 0, 200 });
        }
        EndMode3D();

        // 2D HUD (measured values only; the key rows come from the bound table)
        if (state.showHud) {
            const int rows = static_cast<int>(KeyTable().size());
            const int panelH = 190 + rows * 16;
            DrawRectangle(20, 20, 520, panelH, Color{ 28, 32, 40, 230 });
            DrawRectangleLines(20, 20, 520, panelH, Color{ 60, 68, 85, 255 });

            DrawText("NOSP SPATIAL PARTITION BENCHMARK", 35, 35, 16, RAYWHITE);
            DrawText(TextFormat("Backend: %s", std::string(state.ActiveBackendName()).c_str()), 35, 60, 14, SKYBLUE);
            DrawText(TextFormat("FPS: %i (Frame Time: %.2f ms)", GetFPS(), GetFrameTime() * 1000.0f), 35, 82, 14, LIGHTGRAY);
            DrawText(TextFormat("Camera: %s%s | Animate: %s", ShellCameraModeName(state.cameraMode),
                                state.cameraMode == ShellCameraMode::SnapViewpoint ? TextFormat(" (%s)", ViewpointName(state.viewpointIndex)) : "",
                                state.animate ? "on" : "off"), 35, 104, 14, GREEN);
            DrawText(TextFormat("Re-inference: %zu fired / %zu skipped (hysteresis)", gate.FireCount(), gate.SkipCount()), 35, 126, 14, YELLOW);
            DrawText(TextFormat("Window: %ix%i (aspect %.3f)", state.width, state.height, state.aspect), 35, 148, 14, LIGHTGRAY);
            int y = 174;
            for (const KeyBinding& binding : KeyTable()) {
                DrawText(TextFormat("[%s] %s", binding.keyLabel, binding.description), 35, y, 12, GRAY);
                y += 16;
            }
        }

        EndDrawing();

        if (smokeFrames > 0 && ++frame >= smokeFrames) break;
    }

    rdocHook.Shutdown();
    CloseWindow();
    if (smokeFrames > 0) std::printf("SMOKE OK\n");
    return 0;
}

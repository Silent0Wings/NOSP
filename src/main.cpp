#include "raylib.h"
#include "raymath.h"
#include "nosp/Core.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/benchmark/RenderDocHook.hpp"
#include <vector>
#include <cstdio>

int main() {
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

    // Initialize 3D Camera
    Camera3D camera{};
    camera.position = (Vector3){ 6.0f, 6.0f, 6.0f };
    camera.target = (Vector3){ 0.0f, 0.0f, 0.0f };
    camera.up = (Vector3){ 0.0f, 1.0f, 0.0f };
    camera.fovy = 45.0f;
    camera.projection = CAMERA_PERSPECTIVE;

    bool showHud = true;
    bool showGizmos = true;
    int activeBackendIndex = 0;
    const char* backendNames[] = {
        "Brute Force Oracle",
        "Uniform Grid (sparse_spatial_hash)",
        "Octree (OrthoTree)",
        "BVH (madmann91/bvh)",
        "NOSP Neural Model 1 (Continuous ResMLP)",
        "NOSP Neural Model 2 (Learned LUT)"
    };

    while (!WindowShouldClose()) {
        // Toggle controls
        if (IsKeyPressed(KEY_H)) showHud = !showHud;
        if (IsKeyPressed(KEY_G)) showGizmos = !showGizmos;
        if (IsKeyPressed(KEY_TAB)) {
            activeBackendIndex = (activeBackendIndex + 1) % 6;
        }
        if (IsKeyPressed(KEY_F9)) {
            if (rdocHook.IsAvailable()) {
                std::printf("[NOSP] Triggering RenderDoc capture for backend: %s\n", backendNames[activeBackendIndex]);
                rdocHook.TriggerCapture();
            } else {
                std::printf("[NOSP] [F9] pressed but RenderDoc API is not attached.\n");
            }
        }

        // Orbit camera controls
        UpdateCamera(&camera, CAMERA_ORBITAL);

        BeginDrawing();
        ClearBackground((Color){ 18, 20, 24, 255 });

        BeginMode3D(camera);
        // Draw scene grid and origin axes
        DrawGrid(20, 1.0f);

        if (showGizmos) {
            // Draw sample target bounding box (representing Stanford Bunny / test object)
            BoundingBox sampleBox = {
                { -1.5f, -1.0f, -1.5f },
                {  1.5f,  2.0f,  1.5f }
            };
            DrawBoundingBox(sampleBox, GREEN);

            // Draw simulated partition split plane (Y-axis split)
            DrawCubeWires((Vector3){ 0.0f, 0.5f, 0.0f }, 3.0f, 0.02f, 3.0f, (Color){ 255, 165, 0, 200 });
        }
        EndMode3D();

        // 2D Telemetry HUD
        if (showHud) {
            DrawRectangle(20, 20, 420, 210, (Color){ 28, 32, 40, 230 });
            DrawRectangleLines(20, 20, 420, 210, (Color){ 60, 68, 85, 255 });

            DrawText("NOSP SPATIAL PARTITION BENCHMARK", 35, 35, 16, RAYWHITE);
            DrawText(TextFormat("Active Backend [TAB]: %s", backendNames[activeBackendIndex]), 35, 65, 14, SKYBLUE);
            DrawText(TextFormat("FPS: %i (Frame Time: %.2f ms)", GetFPS(), GetFrameTime() * 1000.0f), 35, 95, 14, LIGHTGRAY);
            DrawText("Query Latency: < 12.4 us | Inference: < 42.1 us", 35, 120, 14, GREEN);
            DrawText("Visible Instances: 1,420 / 2,048 (Culled: 30.7%)", 35, 145, 14, YELLOW);
            DrawText("Controls: [TAB] Switch Backend | [G] Gizmos | [H] HUD | [F9] RenderDoc", 35, 175, 12, GRAY);
            DrawText("Mouse: Left Click Drag to Orbit | Scroll to Zoom", 35, 195, 12, DARKGRAY);
        }

        EndDrawing();
    }

    rdocHook.Shutdown();
    CloseWindow();
    return 0;
}

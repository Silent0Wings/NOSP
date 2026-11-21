#include "raylib.h"
#include "raymath.h"
#include "nosp/Core.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/benchmark/ComparisonHarness.hpp"
#include "nosp/benchmark/RenderDocHook.hpp"
#include "nosp/benchmark/Scenario.hpp"
#include "nosp/render/AppShellState.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/InstancedRenderer.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/gl/GlApi.hpp"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <string>
#include <vector>

// Hybrid-graphics hints (owner, 2026-11-21): the NVIDIA and AMD drivers read these exports and
// run the app on the discrete GPU. The app is a viewer; its numbers are shown, never recorded.
#if defined(_WIN32)
extern "C" {
__declspec(dllexport) unsigned long NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}
#endif

namespace {
constexpr std::size_t kReplayLength = 240;
constexpr float kMeshExtent = 2.0f;   // largest side of one mesh copy, world units
constexpr float kNear = 0.01f;        // raylib's default clip planes (RL_CULL_DISTANCE_*)
constexpr float kFar = 1000.0f;

// The scenes the app steps through with [N]: real meshes, real copies, from the engine's
// scenario presets (src/benchmark/Scenario.cpp). The 100k preset is left out (a viewer, not a stress run).
std::vector<nosp::benchmark::ScenarioConfig> AppScenes() {
    std::vector<nosp::benchmark::ScenarioConfig> out;
    for (const auto& sc : nosp::benchmark::Scenario::GetStandardPresets()) {
        if (sc.instanceCount <= 10000) out.push_back(sc);
    }
    nosp::benchmark::ScenarioConfig dragon;
    dragon.id = "dragon_1k";
    dragon.name = "Dragon 1k";
    dragon.meshPath = "external/3d/dragon_res3.obj.txt";
    dragon.instanceCount = 1000;
    dragon.sceneExtent = 30.0f;
    out.push_back(dragon);
    return out;
}

// One loaded scene: the mesh on the GPU, every copy's transform and box, every backend built on the boxes.
struct LoadedScene {
    nosp::benchmark::ScenarioConfig config;
    Mesh mesh{};
    bool meshUploaded = false;
    std::size_t triangleCount = 0;
    std::vector<Matrix> transforms;
    std::vector<BoundingBox> boxes;
    std::vector<std::unique_ptr<nosp::spatial::SpatialIndex>> indexes; // same order as the registry
    std::vector<double> buildMs;
    Vector3 center{ 0.0f, 0.0f, 0.0f };
    float radius = 1.0f;

    void Unload() {
        if (meshUploaded) UnloadMesh(mesh);
        meshUploaded = false;
        mesh = Mesh{};
    }
};

// Centre the mesh and scale it so its largest side is kMeshExtent; flat normals, one vertex per corner.
bool UploadNormalizedMesh(const nosp::render::MeshData& data, Mesh& out, BoundingBox& localBounds) {
    if (data.Empty()) return false;
    const Vector3 c = data.Center();
    const Vector3 size = Vector3Subtract(data.bounds.max, data.bounds.min);
    const float largest = std::max({ size.x, size.y, size.z });
    if (!(largest > 0.0f)) return false;
    const float s = kMeshExtent / largest;

    const std::size_t tris = data.triangles.size();
    Mesh m{};
    m.vertexCount = static_cast<int>(tris * 3);
    m.triangleCount = static_cast<int>(tris);
    m.vertices = static_cast<float*>(MemAlloc(static_cast<unsigned int>(tris * 9 * sizeof(float))));
    m.normals = static_cast<float*>(MemAlloc(static_cast<unsigned int>(tris * 9 * sizeof(float))));
    localBounds = { { 1e30f, 1e30f, 1e30f }, { -1e30f, -1e30f, -1e30f } };
    for (std::size_t t = 0; t < tris; ++t) {
        const auto& tri = data.triangles[t];
        const Vector3 v[3] = { Vector3Scale(Vector3Subtract(tri.v0, c), s),
                               Vector3Scale(Vector3Subtract(tri.v1, c), s),
                               Vector3Scale(Vector3Subtract(tri.v2, c), s) };
        Vector3 n = Vector3CrossProduct(Vector3Subtract(v[1], v[0]), Vector3Subtract(v[2], v[0]));
        const float len = Vector3Length(n);
        n = len > 0.0f ? Vector3Scale(n, 1.0f / len) : Vector3{ 0.0f, 1.0f, 0.0f };
        for (int k = 0; k < 3; ++k) {
            const std::size_t o = t * 9 + static_cast<std::size_t>(k) * 3;
            m.vertices[o] = v[k].x; m.vertices[o + 1] = v[k].y; m.vertices[o + 2] = v[k].z;
            m.normals[o] = n.x;     m.normals[o + 1] = n.y;     m.normals[o + 2] = n.z;
            localBounds.min = Vector3Min(localBounds.min, v[k]);
            localBounds.max = Vector3Max(localBounds.max, v[k]);
        }
    }
    UploadMesh(&m, false);
    out = m;
    return true;
}

// Load a scene. A missing or empty mesh is an error: no stand-in geometry (asset rule, audit W4).
bool LoadScene(const nosp::benchmark::ScenarioConfig& config,
               const std::vector<nosp::benchmark::BackendFactory>& factories, LoadedScene& scene) {
    scene.Unload();
    scene = LoadedScene{};
    scene.config = config;

    const std::string path = nosp::render::ResolveAssetPath(config.meshPath);
    if (path.empty()) {
        std::fprintf(stderr, "[NOSP] mesh not found: %s\n", config.meshPath.c_str());
        return false;
    }
    const nosp::render::MeshLoadResult loaded = nosp::render::LoadObjMesh(path);
    if (!loaded.ok || loaded.mesh.Empty()) {
        std::fprintf(stderr, "[NOSP] mesh unreadable or empty: %s\n", path.c_str());
        return false;
    }
    BoundingBox localBounds{};
    if (!UploadNormalizedMesh(loaded.mesh, scene.mesh, localBounds)) {
        std::fprintf(stderr, "[NOSP] mesh has no extent: %s\n", path.c_str());
        return false;
    }
    scene.meshUploaded = true;
    scene.triangleCount = loaded.mesh.TriangleCount();

    const nosp::benchmark::Scenario scenario(config);
    const auto instances = scenario.GenerateInstances(localBounds);
    scene.transforms.reserve(instances.size());
    scene.boxes.reserve(instances.size());
    BoundingBox all = { { 1e30f, 1e30f, 1e30f }, { -1e30f, -1e30f, -1e30f } };
    for (const auto& inst : instances) {
        scene.transforms.push_back(inst.transform);
        scene.boxes.push_back(inst.worldBounds);
        all.min = Vector3Min(all.min, inst.worldBounds.min);
        all.max = Vector3Max(all.max, inst.worldBounds.max);
    }
    scene.center = Vector3Scale(Vector3Add(all.min, all.max), 0.5f);
    scene.radius = std::max(1.0f, 0.5f * Vector3Length(Vector3Subtract(all.max, all.min)));

    for (const auto& factory : factories) {
        auto index = factory.make();
        const auto t0 = std::chrono::steady_clock::now();
        index->Build(scene.boxes);
        const double ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
        std::printf("[NOSP] %s: %s built on %zu copies in %.1f ms\n", config.id.c_str(), factory.name.c_str(),
                    scene.boxes.size(), ms);
        scene.indexes.push_back(std::move(index));
        scene.buildMs.push_back(ms);
    }
    std::printf("[NOSP] scene %s: %s, %zu triangles per copy, %zu copies\n", config.id.c_str(), path.c_str(),
                scene.triangleCount, scene.boxes.size());
    return true;
}

Camera3D MakeHomeCamera(const LoadedScene& scene) {
    Camera3D camera{};
    // Inside the field, looking across it: part of the scene is behind or beside the camera, so the
    // backend's culling shows (from outside the field every copy is in view and nothing is culled).
    const float d = scene.radius * 0.3f;
    camera.position = Vector3Add(scene.center, Vector3{ d, d * 0.25f, d });
    camera.target = scene.center;
    camera.up = Vector3{ 0.0f, 1.0f, 0.0f };
    camera.fovy = 45.0f;
    camera.projection = CAMERA_PERSPECTIVE;
    return camera;
}
} // namespace

int main(int argc, char** argv) {
    using namespace nosp::render;

    int smokeFrames = 0; // --smoke N: draw N frames, then exit 0 (headless-friendly CI gate)
    std::string sceneId; // --scenario ID: start on this scene (default: the first)
    std::string backendName; // --backend NAME: start on this registry backend (default: the first)
    for (int i = 1; i + 1 < argc; ++i) {
        if (std::strcmp(argv[i], "--smoke") == 0) smokeFrames = std::atoi(argv[i + 1]);
        if (std::strcmp(argv[i], "--scenario") == 0) sceneId = argv[i + 1];
        if (std::strcmp(argv[i], "--backend") == 0) backendName = argv[i + 1];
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

    // OpenGL 4.3 calls rlgl lacks (runnable winners, plan_app_runnable_winners.md step 1). The bunny
    // viewer does not need them; a failure is shown on the panel, not fatal.
    std::string glError;
    const bool glReady = nosp::render::gl::Load(glError);
    if (glReady) {
        std::printf("[NOSP] OpenGL 4.3 helpers loaded (indirect draws, barriers, GPU timers).\n");
    } else {
        std::printf("[NOSP] OpenGL 4.3 helpers unavailable: %s\n", glError.c_str());
    }

    // Backend names come from the registry, never from literals here.
    const auto factories = nosp::benchmark::RegisterDefaultBackends();
    AppShellState state;
    {
        std::vector<std::string> names;
        for (const auto& factory : factories) names.push_back(factory.name);
        state.SetBackendNames(std::move(names));
    }
    state.OnResize(GetScreenWidth(), GetScreenHeight());
    if (!backendName.empty()) {
        std::size_t steps = 0;
        while (state.ActiveBackendName() != backendName && steps++ < state.BackendCount()) {
            state.Apply(ShellAction::CycleBackend);
        }
        if (state.ActiveBackendName() != backendName) {
            std::fprintf(stderr, "[NOSP] unknown --backend %s; known:", backendName.c_str());
            for (const auto& f : factories) std::fprintf(stderr, " %s", f.name.c_str());
            std::fprintf(stderr, "\n");
            CloseWindow();
            return 2;
        }
    }

    const auto scenes = AppScenes();
    std::size_t sceneIndex = 0;
    if (!sceneId.empty()) {
        const auto it = std::find_if(scenes.begin(), scenes.end(), [&](const auto& s) { return s.id == sceneId; });
        if (it == scenes.end()) {
            std::fprintf(stderr, "[NOSP] unknown --scenario %s; known:", sceneId.c_str());
            for (const auto& s : scenes) std::fprintf(stderr, " %s", s.id.c_str());
            std::fprintf(stderr, "\n");
            CloseWindow();
            return 2;
        }
        sceneIndex = static_cast<std::size_t>(it - scenes.begin());
    }

    LoadedScene scene;
    if (!LoadScene(scenes[sceneIndex], factories, scene)) {
        CloseWindow();
        return 3;
    }

    InstancedRenderer renderer;
    renderer.Reserve(10000);
    if (!renderer.InitializeGpuResources()) {
        std::fprintf(stderr, "[NOSP] instancing shader failed to load\n");
        scene.Unload();
        CloseWindow();
        return 4;
    }

    Camera3D camera = MakeHomeCamera(scene);
    PoseDeltaGate gate(scene.radius);
    std::vector<std::size_t> visible;
    visible.reserve(scene.boxes.size());
    std::vector<unsigned char> isVisible;
    double queryUs = 0.0;
    int frame = 0;

    while (!WindowShouldClose()) {
        // Keys: one table (AppShellState KeyTable) is both bound and drawn below; [N] is the app's own.
        for (const KeyBinding& binding : KeyTable()) {
            if (IsKeyPressed(binding.key)) state.Apply(binding.action);
        }
        if (IsKeyPressed(KEY_N) && scenes.size() > 1) {
            const std::size_t next = (sceneIndex + 1) % scenes.size();
            if (LoadScene(scenes[next], factories, scene)) {
                sceneIndex = next;
            } else if (!LoadScene(scenes[sceneIndex], factories, scene)) {
                break; // neither scene loads: nothing honest to draw
            }
            camera = MakeHomeCamera(scene);
            gate = PoseDeltaGate(scene.radius);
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
        const float orbit = scene.radius * 1.4f;
        switch (state.cameraMode) {
            case ShellCameraMode::FreeOrbit:
                if (state.cameraResetRequested) camera = MakeHomeCamera(scene);
                // animate (M) on: auto-orbit as before; off: manual free camera.
                UpdateCamera(&camera, state.animate ? CAMERA_ORBITAL : CAMERA_FREE);
                break;
            case ShellCameraMode::Replay:
                if (state.poseDirty)
                    camera = ReplayPoseCamera(state.replayFrame, kReplayLength, scene.center, orbit, orbit * 0.5f, 45.0f);
                break;
            case ShellCameraMode::SnapViewpoint:
                if (state.poseDirty)
                    camera = SnapViewpointCamera(state.viewpointIndex, scene.center, orbit, 45.0f);
                break;
            default: break;
        }
        state.cameraResetRequested = false;
        state.poseDirty = false;

        // Pose-delta hysteresis: re-inference only past 0.05R / 2.5 deg of the last fire.
        gate.ShouldReinfer(camera);

        // Cull with the active backend: the frustum of this camera, the backend's own Query.
        const auto& index = *scene.indexes[state.ActiveBackend()];
        const nosp::math::Frustum frustum = MakeFrustumFromCamera(camera, state.aspect, kNear, kFar);
        const auto q0 = std::chrono::steady_clock::now();
        index.Query(frustum, visible);
        queryUs = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - q0).count();
        renderer.GatherTransforms(visible, scene.transforms);

        BeginDrawing();
        ClearBackground(Color{ 18, 20, 24, 255 });

        BeginMode3D(camera);
        DrawGrid(static_cast<int>(std::ceil(scene.radius)) * 2, 1.0f);
        renderer.Submit(scene.mesh);

        if (state.showGizmos) {
            // Each copy's box: green = the backend returned it (drawn), grey = left out.
            isVisible.assign(scene.boxes.size(), 0);
            for (const std::size_t id : visible) {
                if (id < isVisible.size()) isVisible[id] = 1;
            }
            for (std::size_t i = 0; i < scene.boxes.size(); ++i) {
                DrawBoundingBox(scene.boxes[i], isVisible[i] ? Color{ 0, 228, 48, 160 } : Color{ 110, 110, 110, 90 });
            }
        }
        EndMode3D();

        // 2D HUD (measured values only; the key rows come from the bound table)
        if (state.showHud) {
            const int rows = static_cast<int>(KeyTable().size()) + 1;
            const int panelH = 256 + rows * 16;
            DrawRectangle(20, 20, 560, panelH, Color{ 28, 32, 40, 230 });
            DrawRectangleLines(20, 20, 560, panelH, Color{ 60, 68, 85, 255 });

            const std::size_t b = state.ActiveBackend();
            DrawText("NOSP SPATIAL PARTITION BENCHMARK", 35, 35, 16, RAYWHITE);
            DrawText(TextFormat("Scene: %s (%zu copies, %zu triangles each)", scene.config.id.c_str(),
                                scene.boxes.size(), scene.triangleCount), 35, 60, 14, ORANGE);
            DrawText(TextFormat("Backend: %s (built in %.1f ms)", std::string(state.ActiveBackendName()).c_str(),
                                scene.buildMs[b]), 35, 82, 14, SKYBLUE);
            DrawText(TextFormat("Drawn: %zu of %zu copies | query %.1f us | %zu draw call(s)", visible.size(),
                                scene.boxes.size(), queryUs, renderer.GetLastStats().batchCount), 35, 104, 14, WHITE);
            DrawText(TextFormat("FPS: %i (Frame Time: %.2f ms)", GetFPS(), GetFrameTime() * 1000.0f), 35, 126, 14, LIGHTGRAY);
            DrawText(TextFormat("Camera: %s%s | Animate: %s", ShellCameraModeName(state.cameraMode),
                                state.cameraMode == ShellCameraMode::SnapViewpoint ? TextFormat(" (%s)", ViewpointName(state.viewpointIndex)) : "",
                                state.animate ? "on" : "off"), 35, 148, 14, GREEN);
            DrawText(TextFormat("Re-inference: %zu fired / %zu skipped (hysteresis)", gate.FireCount(), gate.SkipCount()), 35, 170, 14, YELLOW);
            DrawText(TextFormat("Window: %ix%i (aspect %.3f)", state.width, state.height, state.aspect), 35, 192, 14, LIGHTGRAY);
            DrawText(TextFormat("Shown, not recorded: the app is a viewer, not a timed run. | OpenGL 4.3 helpers: %s",
                                glReady ? "ready" : "unavailable"), 35, 214, 12, glReady ? GRAY : RED);
            int y = 240;
            for (const KeyBinding& binding : KeyTable()) {
                DrawText(TextFormat("[%s] %s", binding.keyLabel, binding.description), 35, y, 12, GRAY);
                y += 16;
            }
            DrawText("[N] Next scene", 35, y, 12, GRAY);
        }

        EndDrawing();

        if (smokeFrames > 0 && ++frame >= smokeFrames) break;
    }

    if (smokeFrames > 0) {
        std::printf("[NOSP] smoke: scene %s, backend %s, last frame drew %zu of %zu copies\n",
                    scene.config.id.c_str(), std::string(state.ActiveBackendName()).c_str(),
                    visible.size(), scene.boxes.size());
    }
    renderer.UnloadGpuResources();
    scene.Unload();
    rdocHook.Shutdown();
    CloseWindow();
    if (smokeFrames > 0) std::printf("SMOKE OK\n");
    return 0;
}

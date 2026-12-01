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
#include "nosp/features/PlainPipeline.hpp"
#include "nosp/features/SceneFeature.hpp"
#include "nosp/ui/FlyCamera.hpp"
#include "nosp/ui/GuiApp.hpp"
#include "nosp/scene/WinnerScene.hpp"
#include "rlgl.h"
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

// The GPU's name (GL_RENDERER), for the panel: glGetString is the one call the panel needs that
// neither rlgl nor gl::Api exposes.
std::string GpuRendererName() {
    using GetStringFn = const unsigned char* (*)(unsigned int);
    const auto getString = reinterpret_cast<GetStringFn>(rlGetProcAddress("glGetString"));
    const unsigned char* s = getString != nullptr ? getString(0x1F01) : nullptr;
    return s != nullptr ? std::string(reinterpret_cast<const char*>(s)) : std::string("unknown");
}

// The live comparison of the direct mode, as the GUI's running screen (GuiRunning.cpp) shows it: the GPU times of the
// last frames (a few frames late), never recorded. Red when the chosen method is slower.
constexpr Color kSlowerColor{ 240, 120, 110, 255 };

std::string GpuTimeText(const nosp::features::FrameStats& s) {
    return s.gpuUs > 0.0 ? std::string(TextFormat("%.0f us", s.gpuUs)) : std::string("pending");
}

// The baseline the panel compares with: the chosen feature's own baseline when it has one (169: all casters), else the
// plain pipeline (its off-screen twin, or the chosen feature itself when it is the plain pipeline).
const nosp::features::FrameStats& DirectBaseline(const nosp::features::SceneFeature& chosen,
                                                 const nosp::features::SceneFeature* plain, const char*& name) {
    if (const nosp::features::FrameStats* own = chosen.OwnBaselineStats(); own != nullptr) {
        name = chosen.OwnBaselineName() != nullptr ? chosen.OwnBaselineName() : "own baseline";
        return *own;
    }
    name = "plain";
    return plain != nullptr ? plain->Stats() : chosen.Stats();
}

std::string LiveVerdict(bool hasBaseline, const nosp::features::FrameStats& cs, const nosp::features::FrameStats& bs,
                        const char* baseName, Color& color, bool countedIsQuality) {
    color = GRAY;
    if (!hasBaseline) return "The chosen method is the plain pipeline itself: nothing to compare.";
    // A counted winner (ray tracing, structure choice) wins on a counted cost, never on time: no time verdict.
    // A quality-limit feature (205: the tree quality limit) is shown by its own live row: the time verdict runs.
    if (cs.countedCost >= 0.0 && bs.countedCost > 0.0 && !countedIsQuality)
        return "Its recorded gain is a counted cost, not time: see the 'Counted' line (no time verdict).";
    // A CPU-only feature (164: the tile light lists are built on the CPU) has no GPU time on either side: compare
    // the CPU time (decide) instead, and say so.
    const bool cpuOnly = cs.gpuUs < 0.0 && bs.gpuUs < 0.0 && cs.decideUs > 0.0 && bs.decideUs > 0.0;
    const double chosenUs = cpuOnly ? cs.decideUs : cs.gpuUs;
    const double baseUs = cpuOnly ? bs.decideUs : bs.gpuUs;
    const char* where = cpuOnly ? "on the CPU" : "on the GPU";
    if (chosenUs <= 0.0 || baseUs <= 0.0) return "GPU timing pending: the timer reads a few frames late.";
    // Averaged over ~2 s (exponential, time constant 120 frames): one frame's GPU timer is noisy, and a
    // cache-miss frame of 171 can read several times slower than its average. The direct mode runs one
    // feature per process, so one running average per process is enough.
    static double avgChosen = -1.0;
    static double avgBase = -1.0;
    // The first ~2 s are warm-up and read slower than the method is (145: 138 vs 28 us at frame 30, 24 %
    // faster at frame 600): skip 120 frames before averaging.
    static int warm = 0;
    if (warm < 120) {
        ++warm;
        return std::string(TextFormat("Live comparison warming up (%d of 120 frames)...", warm));
    }
    constexpr double kAlpha = 1.0 / 120.0;
    avgChosen = avgChosen < 0.0 ? chosenUs : avgChosen + kAlpha * (chosenUs - avgChosen);
    avgBase = avgBase < 0.0 ? baseUs : avgBase + kAlpha * (baseUs - avgBase);
    const double ratio = avgChosen / avgBase;
    if (ratio <= 1.0) {
        color = GREEN;
        return std::string(TextFormat("Live, averaged over ~2 s: chosen %.0f us vs %s %.0f us %s: %.0f %% faster (not recorded)",
                                      avgChosen, baseName, avgBase, where, (1.0 - ratio) * 100.0));
    }
    color = kSlowerColor;
    return std::string(TextFormat("Live, averaged over ~2 s: chosen %.0f us vs %s %.0f us %s: %.0f %% slower (not recorded)",
                                  avgChosen, baseName, avgBase, where, (ratio - 1.0) * 100.0));
}

// --winners S10|S40|S160 [--path mix_1]: the real nine-mesh scene of the scene winners, drawn with
// the plain pipeline (their obj_frustum baseline). The camera follows the recorded path, looping;
// [C] toggles a free camera. plan_app_runnable_winners.md step 2 (the menu is step 2b).
int RunWinners(const std::string& sceneName, const std::string& pathName, const std::string& featureId, int smokeFrames,
               bool glReady, const std::string& glError) {
    if (!glReady) {
        std::fprintf(stderr, "[NOSP] --winners needs the OpenGL 4.3 helpers: %s\n", glError.c_str());
        return 5;
    }
    BeginDrawing();
    ClearBackground(Color{ 18, 20, 24, 255 });
    DrawText(TextFormat("Loading scene %s (nine meshes, groups, GPU buffers) ...", sceneName.c_str()), 40, 40, 20,
             RAYWHITE);
    EndDrawing();

    std::string error;
    std::vector<nosp::scene::PathFrame> path;
    if (!nosp::scene::ReadCameraPath(nosp::scene::CameraPathFilePath(sceneName, pathName), path, error)) {
        std::fprintf(stderr, "[NOSP] %s\n", error.c_str());
        return 3;
    }
    // --feature ID: the runnable winner to draw (plain = the baseline); see SceneFeature.hpp. Created first: an
    // own-scene feature (batch 2: one mesh, a ray set, a light grid) loads its own scene and plays its own path,
    // so the nine-mesh scene and the plain baseline are skipped for it.
    std::unique_ptr<nosp::features::SceneFeature> feature = nosp::features::MakeFeature(featureId);
    if (!feature) {
        std::fprintf(stderr, "[NOSP] unknown --feature %s; known:", featureId.c_str());
        for (const auto& f : nosp::features::FeatureList()) std::fprintf(stderr, " %s", f.id.c_str());
        std::fprintf(stderr, "\n");
        return 2;
    }
    const bool ownScene = feature->OwnScene();
    nosp::scene::WinnerScene scene;
    if (!ownScene && !nosp::scene::LoadWinnerScene(sceneName, scene, error)) {
        std::fprintf(stderr, "[NOSP] scene %s: %s\n", sceneName.c_str(), error.c_str());
        return 3;
    }
    std::size_t sceneTris = 0;
    for (const auto& o : scene.file.objects) sceneTris += scene.meshes[o.mesh].grouped.TriangleCount();
    for (const auto& m : scene.meshes) {
        std::printf("[NOSP] mesh %s: %zu triangles, %zu groups, %.0f ms\n", m.path.c_str(),
                    m.grouped.TriangleCount(), m.groupCount, m.loadMs);
    }
    const auto u0 = std::chrono::steady_clock::now();
    const auto progress = [](std::string_view label, float fraction) {
        std::printf("[NOSP] loading: %.*s (%.0f %%)\n", static_cast<int>(label.size()), label.data(), fraction * 100.0f);
    };
    if (!feature->Load(scene, error, progress)) {
        std::fprintf(stderr, "[NOSP] %s: %s\n", feature->Title(), error.c_str());
        return 4;
    }
    const double uploadMs = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - u0).count();
    std::printf("[NOSP] scene %s: %zu objects, %zu triangles; meshes loaded in %.0f ms, GPU upload %.0f ms; path %s "
                "(%zu frames)\n", sceneName.c_str(), scene.file.objects.size(), sceneTris, scene.loadMs, uploadMs,
                pathName.c_str(), path.size());
    // The baseline the panel compares with live: the plain pipeline, its own instance, drawn each frame on the same
    // camera into an off-screen texture (not shown). Not loaded when the chosen feature is the plain pipeline.
    std::unique_ptr<nosp::features::SceneFeature> plain;
    if (featureId != "plain" && !ownScene) {
        plain = nosp::features::MakeFeature("plain");
        if (!plain || !plain->Load(scene, error, progress)) {
            std::fprintf(stderr, "[NOSP] plain baseline: %s\n", error.c_str());
            return 4;
        }
    }
    const std::string gpuName = GpuRendererName();

    // Own-scene features play their own recorded path (CameraAt); 0 frames = free camera only.
    const std::size_t ownFrames = ownScene ? feature->OwnPathLength() : 0;
    const auto cameraOfFrame = [&](std::size_t f) {
        Camera3D c{};
        if (ownScene) {
            if (ownFrames > 0 && feature->CameraAt(f % ownFrames, c)) return c;
            c.position = Vector3{ 3.0f, 2.0f, 3.0f };
            c.target = Vector3{ 0.0f, 0.0f, 0.0f };
            c.up = Vector3{ 0.0f, 1.0f, 0.0f };
            c.fovy = 45.0f;
            c.projection = CAMERA_PERSPECTIVE;
            return c;
        }
        return nosp::features::PlainPipeline::PathCamera(path[f % path.size()]);
    };
    const std::size_t pathLength = ownScene ? std::max<std::size_t>(ownFrames, 1) : path.size();
    Camera3D camera = cameraOfFrame(0);
    bool freeCamera = ownScene && ownFrames == 0;
    bool debugView = false; // G: the feature's debug view (SceneFeature::SetDebugView), off by default
    bool noPanel = false;   // P: hide the text panel (--no-panel: clean pictures of the scene, e.g. the ideas book)
    for (int i = 1; i < __argc; ++i) {
        if (std::strcmp(__argv[i], "--no-panel") == 0) noPanel = true;
        if (std::strcmp(__argv[i], "--debug-view") == 0 && feature->DebugLegend() != nullptr) {
            debugView = true; // --debug-view: start with it on (for pictures of the debug view)
            feature->SetDebugView(true);
        }
    }
    std::size_t pathFrame = 0;
    int frame = 0;
    RenderTexture2D plainTarget{};
    int plainW = 0, plainH = 0;
    nosp::ui::FlyCamera fly;
    bool mouseLook = false;
    while (!WindowShouldClose()) {
        if (IsKeyPressed(KEY_C)) {
            freeCamera = !freeCamera;
            fly.ready = false; // the free camera starts from the path's current camera
        }
        if (IsKeyPressed(KEY_P)) noPanel = !noPanel;
        if (IsKeyPressed(KEY_G) && feature->DebugLegend() != nullptr) {
            debugView = !debugView;
            feature->SetDebugView(debugView);
        }
        if (freeCamera) {
            // the fly camera: yaw wraps (turns all the way round), pitch stops at +-89 degrees, right-drag to look
            nosp::ui::FlyStep(fly, camera, nosp::ui::ReadFlyInput(mouseLook, 5.4f));
        } else {
            camera = cameraOfFrame(pathFrame);
            pathFrame = (pathFrame + 1) % pathLength;
        }
        const int screenW = std::max(1, GetScreenWidth());
        const int screenH = std::max(1, GetScreenHeight());
        const float aspect = static_cast<float>(screenW) / static_cast<float>(screenH);

        // Both decide the same camera; the baseline draws into its texture first (its own GPU timer).
        feature->Decide(camera, aspect);
        if (plain) {
            plain->Decide(camera, aspect);
            if (plainTarget.id == 0 || screenW != plainW || screenH != plainH) {
                if (plainTarget.id != 0) UnloadRenderTexture(plainTarget);
                plainTarget = LoadRenderTexture(screenW, screenH);
                plainW = screenW;
                plainH = screenH;
            }
            BeginTextureMode(plainTarget);
            ClearBackground(Color{ 18, 20, 24, 255 });
            plain->Submit();
            EndTextureMode();
        }

        BeginDrawing();
        ClearBackground(Color{ 18, 20, 24, 255 });
        feature->Submit();

        // The panel: the same lines as the GUI's running screen; its width comes from its longest line.
        const auto& st = feature->Stats();
        const char* baseName = "plain";
        const nosp::features::FrameStats& bs = DirectBaseline(*feature, plain.get(), baseName);
        Color verdictColor = GRAY;
        const std::string verdict = LiveVerdict(plain != nullptr || feature->OwnBaselineStats() != nullptr, st, bs, baseName, verdictColor, feature->CountedCostIsQualityLimit());
        const std::size_t memoryBytes = feature->ExtraMemoryBytes();
        const nosp::features::RecordedResult rec = nosp::features::RecordedFor(feature->RecordedId());
        const std::string sceneLine = ownScene
            ? std::string(TextFormat("Its own scene | its own recorded path (%zu frames)", ownFrames))
            : std::string(TextFormat("Scene %s (scene winners' nine meshes) | path %s", sceneName.c_str(), pathName.c_str()));
        const std::string cameraLine = TextFormat("Camera: %s | load %.1f s", freeCamera ? "free" : TextFormat("path frame %zu", pathFrame), scene.loadMs / 1000.0);
        const bool countedIsQuality = feature->CountedCostIsQualityLimit();
        std::vector<nosp::ui::TextRow> panelRows = {
            { sceneLine, 16, RAYWHITE },
            { TextFormat("Chosen: %s", feature->Title()), 18, ORANGE },
        };
        if (rec.winsOn[0] != '\0') {
            panelRows.push_back({ TextFormat("Wins on: %s", rec.winsOn), 16, GREEN });
            panelRows.push_back({ rec.recorded, 15, LIGHTGRAY });
        }
        panelRows.push_back({ TextFormat("Limit: %s", feature->Limit()), 15, GRAY });
        if (debugView && feature->DebugLegend() != nullptr)
            panelRows.push_back({ TextFormat("Debug view: %s", feature->DebugLegend()), 15, YELLOW });
        panelRows.push_back({ TextFormat("Baseline (%s): decide %.1f us | GPU %s", baseName, bs.decideUs, GpuTimeText(bs).c_str()), 16, LIGHTGRAY });
        panelRows.push_back({ TextFormat("        kept %zu of %zu objects | %zu groups drawn", bs.objectsKept, bs.objectsTotal, bs.groupsDrawn), 16, LIGHTGRAY });
        panelRows.push_back({ TextFormat("Memory: %.1f MB beyond the scene (the plain pipeline keeps 0)", static_cast<double>(memoryBytes) / (1024.0 * 1024.0)), 15, LIGHTGRAY });
        panelRows.push_back({ TextFormat("Chosen: decide %.1f us | GPU %s", st.decideUs, GpuTimeText(st).c_str()), 16, SKYBLUE });
        panelRows.push_back({ sceneTris > 0
                                  ? std::string(TextFormat("        kept %zu of %zu objects | %zu groups drawn | triangles %llu of %zu", st.objectsKept, st.objectsTotal, st.groupsDrawn, static_cast<unsigned long long>(st.trianglesDrawn), sceneTris))
                                  : std::string(TextFormat("        kept %zu of %zu objects | %zu groups drawn | triangles %llu", st.objectsKept, st.objectsTotal, st.groupsDrawn, static_cast<unsigned long long>(st.trianglesDrawn))),
                              16, SKYBLUE });
        // The feature's own live rows (shown, not recorded), one line each.
        std::vector<std::string> liveRows;
        feature->LiveRows(liveRows);
        for (const std::string& line : liveRows) panelRows.push_back({ line, 16, LIGHTGRAY });
        // Counted winners (ray tracing, structure choice): their gain is a counted cost, never a time.
        // A quality limit is shown by the feature's own live row instead.
        if (st.countedCost >= 0.0 && bs.countedCost > 0.0 && !countedIsQuality) {
            const double r = st.countedCost / bs.countedCost;
            panelRows.push_back({ TextFormat("Counted %s: chosen %.0f vs %s %.0f: %.1f %% %s (counted, not time)",
                                             st.countedCostName != nullptr ? st.countedCostName : "cost", st.countedCost, baseName,
                                             bs.countedCost, std::abs(1.0 - r) * 100.0, r <= 1.0 ? "less" : "more"),
                                  16, r <= 1.0 ? GREEN : kSlowerColor });
        }
        panelRows.push_back({ verdict, 18, verdictColor });
        panelRows.push_back({ TextFormat("Renderer: %s | FPS %i", gpuName.c_str(), GetFPS()), 14, LIGHTGRAY });
        panelRows.push_back({ cameraLine, 14, GREEN });
        panelRows.push_back({ feature->DebugLegend() != nullptr ? "[G] show the decision   [C] free / path camera   [Esc] quit   Shown, not recorded."
                                                                : "[C] free / path camera   [Esc] quit   Shown, not recorded.", 12, GRAY });
        if (!noPanel) nosp::ui::DrawTextPanel(20, 20, GetScreenWidth() - 40, panelRows);
        EndDrawing();

        if (smokeFrames > 0 && ++frame >= smokeFrames) break;
    }
    if (smokeFrames > 0) {
        const auto& st = feature->Stats();
        const char* baseName = "plain";
        const nosp::features::FrameStats& bs = DirectBaseline(*feature, plain.get(), baseName);
        Color verdictColor = GRAY;
        const std::string verdict = LiveVerdict(plain != nullptr || feature->OwnBaselineStats() != nullptr, st, bs, baseName, verdictColor, feature->CountedCostIsQualityLimit());
        std::printf("[NOSP] smoke: winners scene %s, feature %s, path %s, last frame kept %zu of %zu objects, %zu groups, %llu "
                    "triangles, decide %.1f us, GPU %s | memory %.1f MB beyond the scene | baseline %s: GPU %s | %s\n",
                    sceneName.c_str(), feature->Id(), pathName.c_str(), st.objectsKept, st.objectsTotal, st.groupsDrawn,
                    static_cast<unsigned long long>(st.trianglesDrawn), st.decideUs, GpuTimeText(st).c_str(),
                    static_cast<double>(feature->ExtraMemoryBytes()) / (1024.0 * 1024.0), baseName, GpuTimeText(bs).c_str(),
                    verdict.c_str());
    }
    if (plainTarget.id != 0) UnloadRenderTexture(plainTarget);
    if (plain) plain->Unload();
    feature->Unload();
    return 0;
}
// The bunny/dragon search-method viewer: the app's first viewer, unchanged (--scenario, --backend, --smoke).
// With escReturns (the GUI's menu entry) Esc leaves it and the menu comes back; otherwise the window's close
// ends it. Returns the exit code; the caller shuts the RenderDoc hook down and closes the window.
int RunBunnyViewer(const std::string& sceneId, const std::string& backendName, int smokeFrames, bool glReady,
                   nosp::benchmark::RenderDocHook& rdocHook, bool escReturns) {
    using namespace nosp::render;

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
            return 2;
        }
        sceneIndex = static_cast<std::size_t>(it - scenes.begin());
    }

    LoadedScene scene;
    if (!LoadScene(scenes[sceneIndex], factories, scene)) {
        return 3;
    }

    InstancedRenderer renderer;
    renderer.Reserve(10000);
    if (!renderer.InitializeGpuResources()) {
        std::fprintf(stderr, "[NOSP] instancing shader failed to load\n");
        scene.Unload();
        return 4;
    }

    Camera3D camera = MakeHomeCamera(scene);
    PoseDeltaGate gate(scene.radius);
    std::vector<std::size_t> visible;
    visible.reserve(scene.boxes.size());
    std::vector<unsigned char> isVisible;
    double queryUs = 0.0;
    int frame = 0;

    nosp::ui::FlyCamera fly; // the manual free camera (animate off)
    bool mouseLook = false;
    while (!WindowShouldClose()) {
        if (escReturns && IsKeyPressed(KEY_ESCAPE)) break; // the GUI's menu entry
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
            fly.ready = false;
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
                if (state.cameraResetRequested) {
                    camera = MakeHomeCamera(scene);
                    fly.ready = false;
                }
                // animate (M) on: raylib's auto-orbit; off: the fly camera (yaw wraps, pitch +-89 degrees, right-drag to look)
                if (state.animate) {
                    UpdateCamera(&camera, CAMERA_ORBITAL);
                    fly.ready = false;
                } else {
                    nosp::ui::FlyStep(fly, camera, nosp::ui::ReadFlyInput(mouseLook, 5.4f));
                }
                break;
            case ShellCameraMode::Replay:
                fly.ready = false; // back in the free mode, the fly camera starts from this pose
                if (state.poseDirty)
                    camera = ReplayPoseCamera(state.replayFrame, kReplayLength, scene.center, orbit, orbit * 0.5f, 45.0f);
                break;
            case ShellCameraMode::SnapViewpoint:
                fly.ready = false;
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
    return 0;
}
} // namespace

int main(int argc, char** argv) {
    using namespace nosp::render;

    int smokeFrames = 0; // --smoke N: draw N frames, then exit 0 (headless-friendly CI gate)
    std::string sceneId; // --scenario ID: start on this scene (default: the first)
    std::string backendName; // --backend NAME: start on this registry backend (default: the first)
    std::string winnersScene; // --winners S10|S40|S160: the scene winners' scene, plain pipeline
    std::string winnersPath = "mix_1"; // --path NAME: its recorded camera path
    std::string featureId = "plain"; // --feature ID: plain, 168, 171, 169, 175, 174 (SceneFeature.hpp)
    int guiSmokeFrames = 0; // --gui-smoke N: the GUI makes the menu choices itself (plain, S10, mix_1)
    bool guiSmokeSplit = false; // --gui-smoke-view full|split
    std::string guiSmokeFeature = "plain"; // --gui-smoke-feature ID: the method the smoke run shows
    std::string guiSmokeDiagram; // --gui-smoke-diagram ID: the menu shows that mechanism diagram, held, then exit
    std::string guiSmokeTab; // --gui-smoke-tab KEY: the menu opens on that category, held 5 s, then exit
    std::string guiSmokeScreen; // --gui-smoke-screen NAME: an interactive screen (start, mesh, idea, training, load), held 5 s
    std::string guiSmokeShot;   // --gui-smoke-shot PATH: a screenshot of that tab or screen
    std::string guiSmokeScreenMesh; // --gui-smoke-screen-mesh PATH: the mesh the --gui-smoke-screen screens show
    std::string guiSmokeSize;   // --gui-smoke-size WxH or max: the window's size for the smoke run (layout checks)
    std::string guiSmokeMesh;   // --gui-smoke-mesh PATH: the path the OBJ file dialog would return (interactive mode)
    std::string guiSmokeIdea;   // --gui-smoke-idea ID: with --gui-smoke-mesh, train that winner and open the session
    int guiSmokeAnchors = 0;           // --gui-smoke-anchors K (idea 165)
    int guiSmokeZone = 0;              // --gui-smoke-zone DEG (idea 165)
    double guiSmokeShotEvery = 0.0;    // --gui-smoke-shot-every S
    double guiSmokeCancelAfter = 0.0;  // --gui-smoke-cancel-after S
    double guiSmokeMainMenuAfter = 0.0; // --gui-smoke-main-menu-after S: Main menu pressed S s in
    std::string guiSmokeConfirm = "yes"; // --gui-smoke-confirm yes|no|keep: the confirm's answer
    int guiSmokeCycles = 0;            // --gui-smoke-cycles N: open winner -> Main menu, N rounds (leak check)
    std::string guiSmokeCycleIds;      // --gui-smoke-cycle-ids A,B,C
    std::string guiSmokeSession;       // --gui-smoke-session NAME: the session --gui-smoke-screen load/open picks
    std::string guiSmokeExport;        // --gui-smoke-export DIR: Export model to DIR as if the folder picker returned it
    for (int i = 1; i + 1 < argc; ++i) {
        if (std::strcmp(argv[i], "--smoke") == 0) smokeFrames = std::atoi(argv[i + 1]);
        if (std::strcmp(argv[i], "--scenario") == 0) sceneId = argv[i + 1];
        if (std::strcmp(argv[i], "--backend") == 0) backendName = argv[i + 1];
        if (std::strcmp(argv[i], "--winners") == 0) winnersScene = argv[i + 1];
        if (std::strcmp(argv[i], "--path") == 0) winnersPath = argv[i + 1];
        if (std::strcmp(argv[i], "--feature") == 0) featureId = argv[i + 1];
        if (std::strcmp(argv[i], "--gui-smoke") == 0) guiSmokeFrames = std::atoi(argv[i + 1]);
        if (std::strcmp(argv[i], "--gui-smoke-view") == 0) guiSmokeSplit = std::strcmp(argv[i + 1], "split") == 0;
        if (std::strcmp(argv[i], "--gui-smoke-feature") == 0) guiSmokeFeature = argv[i + 1];
        if (std::strcmp(argv[i], "--gui-smoke-diagram") == 0) guiSmokeDiagram = argv[i + 1];
        if (std::strcmp(argv[i], "--gui-smoke-tab") == 0) guiSmokeTab = argv[i + 1];
        if (std::strcmp(argv[i], "--gui-smoke-screen") == 0) guiSmokeScreen = argv[i + 1];
        if (std::strcmp(argv[i], "--gui-smoke-shot") == 0) guiSmokeShot = argv[i + 1];
        if (std::strcmp(argv[i], "--gui-smoke-screen-mesh") == 0) guiSmokeScreenMesh = argv[i + 1];
        if (std::strcmp(argv[i], "--gui-smoke-size") == 0) guiSmokeSize = argv[i + 1];
        if (std::strcmp(argv[i], "--gui-smoke-mesh") == 0) guiSmokeMesh = argv[i + 1];
        if (std::strcmp(argv[i], "--gui-smoke-idea") == 0) guiSmokeIdea = argv[i + 1];
        if (std::strcmp(argv[i], "--gui-smoke-anchors") == 0) guiSmokeAnchors = std::atoi(argv[i + 1]);
        if (std::strcmp(argv[i], "--gui-smoke-zone") == 0) guiSmokeZone = std::atoi(argv[i + 1]);
        if (std::strcmp(argv[i], "--gui-smoke-shot-every") == 0) guiSmokeShotEvery = std::atof(argv[i + 1]);
        if (std::strcmp(argv[i], "--gui-smoke-cancel-after") == 0) guiSmokeCancelAfter = std::atof(argv[i + 1]);
        if (std::strcmp(argv[i], "--gui-smoke-main-menu-after") == 0) guiSmokeMainMenuAfter = std::atof(argv[i + 1]);
        if (std::strcmp(argv[i], "--gui-smoke-confirm") == 0) guiSmokeConfirm = argv[i + 1];
        if (std::strcmp(argv[i], "--gui-smoke-cycles") == 0) guiSmokeCycles = std::atoi(argv[i + 1]);
        if (std::strcmp(argv[i], "--gui-smoke-cycle-ids") == 0) guiSmokeCycleIds = argv[i + 1];
        if (std::strcmp(argv[i], "--gui-smoke-session") == 0) guiSmokeSession = argv[i + 1];
        if (std::strcmp(argv[i], "--gui-smoke-export") == 0) guiSmokeExport = argv[i + 1];
    }

    constexpr int screenWidth = 1280;
    constexpr int screenHeight = 720;

    SetConfigFlags(FLAG_MSAA_4X_HINT | FLAG_WINDOW_RESIZABLE);
    InitWindow(screenWidth, screenHeight, "NOSP - Neural Optimal Spatial Partitioning (Raylib)");
    if (!IsWindowReady()) {
        // no usable display (screen off, locked session, no monitor): stop with a clear line, not a crash
        std::fprintf(stderr, "NOSP: no window could be opened (no active display). Turn the screen on or unlock the session, then start again.\n");
        return 3;
    }
    SetTargetFPS(60);
    if (guiSmokeSize == "max") {
        MaximizeWindow();
    } else if (!guiSmokeSize.empty()) {
        const std::size_t x = guiSmokeSize.find('x');
        const int w = std::atoi(guiSmokeSize.substr(0, x).c_str());
        const int h = x == std::string::npos ? 0 : std::atoi(guiSmokeSize.substr(x + 1).c_str());
        if (w >= 320 && h >= 240) {
            SetWindowSize(w, h);
            SetWindowPosition(0, 0);
        }
    }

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

    // No options: the GUI (plan_app_runnable_winners.md, "Added"). The options above keep their own modes.
    const bool guiFlag = std::any_of(argv + 1, argv + argc, [](const char* a) { return std::strcmp(a, "--gui") == 0; });
    const bool guiSmokeKeyD = std::any_of(argv + 1, argv + argc, [](const char* a) { return std::strcmp(a, "--gui-smoke-key-d") == 0; });
    if (argc == 1 || guiFlag || guiSmokeFrames > 0 || !guiSmokeDiagram.empty() || !guiSmokeTab.empty() || !guiSmokeScreen.empty() || !guiSmokeMesh.empty() ||
        guiSmokeCycles > 0) {
        SetExitKey(KEY_NULL); // Esc is the GUI's way back, not the window's quit key
        int rc = 0;
        {
            nosp::ui::GuiOptions options;
            options.smokeFrames = guiSmokeFrames;
            options.smokeSplit = guiSmokeSplit;
            options.smokeFeature = guiSmokeFeature;
            options.smokeDiagram = guiSmokeDiagram;
            options.smokeTab = guiSmokeTab;
            options.smokeScreen = guiSmokeScreen;
            options.smokeShot = guiSmokeShot;
            options.smokeScreenMesh = guiSmokeScreenMesh;
            options.smokeMesh = guiSmokeMesh;
            options.smokeIdea = guiSmokeIdea;
            options.smokeQuick = std::any_of(argv + 1, argv + argc, [](const char* a) { return std::strcmp(a, "--gui-smoke-quick") == 0; });
            options.smokeAnchors = guiSmokeAnchors;
            options.smokeZone = guiSmokeZone;
            options.smokeShotEvery = guiSmokeShotEvery;
            options.smokeCancelAfter = guiSmokeCancelAfter;
            options.smokeMainMenuAfter = guiSmokeMainMenuAfter;
            options.smokeConfirm = guiSmokeConfirm;
            options.smokeCycles = guiSmokeCycles;
            options.smokeCycleIds = guiSmokeCycleIds;
            options.smokeSession = guiSmokeSession;
            options.smokeExportTo = guiSmokeExport;
            options.smokeKeyD = guiSmokeKeyD;
            options.smokeShortcuts = std::any_of(argv + 1, argv + argc, [](const char* a) { return std::strcmp(a, "--gui-smoke-shortcuts") == 0; });
            options.smokeSpin = std::any_of(argv + 1, argv + argc, [](const char* a) { return std::strcmp(a, "--gui-smoke-spin") == 0; });
            options.smokeClean = std::any_of(argv + 1, argv + argc, [](const char* a) { return std::strcmp(a, "--gui-smoke-clean") == 0; });
            options.smokeDebug = std::any_of(argv + 1, argv + argc, [](const char* a) { return std::strcmp(a, "--gui-smoke-debug") == 0; });
            options.startDebugView = std::any_of(argv + 1, argv + argc, [](const char* a) { return std::strcmp(a, "--debug-view") == 0; });
            nosp::ui::GuiApp app(options, glReady, glError,
                                 [&]() { return RunBunnyViewer("", "", 0, glReady, rdocHook, true); });
            rc = app.Run();
        }
        rdocHook.Shutdown();
        CloseWindow();
        if (rc == 0 && (guiSmokeFrames > 0 || !guiSmokeDiagram.empty() || !guiSmokeTab.empty() || !guiSmokeMesh.empty() || guiSmokeCycles > 0))
            std::printf("SMOKE OK\n");
        return rc;
    }

    if (!winnersScene.empty()) {
        const int rc = RunWinners(winnersScene, winnersPath, featureId, smokeFrames, glReady, glError);
        rdocHook.Shutdown();
        CloseWindow();
        if (rc == 0 && smokeFrames > 0) std::printf("SMOKE OK\n");
        return rc;
    }

    const int rc = RunBunnyViewer(sceneId, backendName, smokeFrames, glReady, rdocHook, false);
    rdocHook.Shutdown();
    CloseWindow();
    if (rc == 0 && smokeFrames > 0) std::printf("SMOKE OK\n");
    return rc;
}

// TelemetryHudDemo: drives TelemetryOverlayHUD with real FPS/frame time plus
// synthesized query/inference latencies, and adds rolling performance graphs
// (FPS, frame time, query latency, neural latency, headroom %) that the HUD
// class itself does not draw.
//
// Controls:
//   F1 / H : toggle the telemetry HUD card
//   G      : toggle the graph panel
//   TAB    : cycle active backend name
//   MOUSE  : orbit (drag) / zoom (wheel) - free camera
//   ESC    : quit
//
// Usage: nosp_telemetry_hud_demo [--smoke <frames>]
//   --smoke N  run N frames, then take the clean-exit path and print
//              "SMOKE OK" to stdout.

#include "nosp/render/TelemetryOverlayHUD.hpp"

#include "raylib.h"
#include "raymath.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <random>
#include <vector>

using nosp::render::TelemetryMetrics;
using nosp::render::TelemetryOverlayConfig;
using nosp::render::TelemetryOverlayHUD;

namespace {

constexpr int kScreenW = 1280;
constexpr int kScreenH = 720;
constexpr std::uint32_t kSeed = 20261005u;
constexpr std::size_t kHistCap = 256;

const char* const kBackends[] = {
    "BruteForce", "UniformGrid", "Octree", "BVH", "NOSP-Model1"
};
constexpr std::size_t kBackendCount = sizeof(kBackends) / sizeof(kBackends[0]);

/// Fixed-capacity ring buffer: zero allocation after construction.
struct Ring {
    std::vector<float> buf;
    std::size_t head = 0;
    std::size_t count = 0;
    explicit Ring(std::size_t cap) : buf(cap) {}
    void push(float v) {
        buf[head % buf.size()] = v;
        ++head;
        if (count < buf.size()) ++count;
    }
    float at(std::size_t i) const { // chronological order
        return buf[(head - count + i) % buf.size()];
    }
};

void DrawSparkline(const Ring& r, int x, int y, int w, int h,
                   float vmin, float vmax, Color color, const char* label) {
    DrawRectangleLines(x, y, w, h, Color{ 70, 70, 70, 255 });
    DrawText(label, x + 4, y + 2, 12, LIGHTGRAY);

    const float span = (vmax > vmin) ? (vmax - vmin) : 1.0f;
    const int innerY = y + 16;
    const int innerH = h - 20;
    if (r.count < 2) return;

    for (std::size_t i = 1; i < r.count; ++i) {
        const float x0 = float(x) + float(i - 1) / float(kHistCap - 1) * float(w);
        const float x1 = float(x) + float(i) / float(kHistCap - 1) * float(w);
        const float y0 = float(innerY + innerH) - (r.at(i - 1) - vmin) / span * float(innerH);
        const float y1 = float(innerY + innerH) - (r.at(i) - vmin) / span * float(innerH);
        DrawLineV({ x0, y0 }, { x1, y1 }, color);
    }
}

void DrawHudHint(bool showHud, bool showGraphs, std::size_t backendIdx) {
    DrawRectangle(0, 0, kScreenW, 40, Color{ 0, 0, 0, 160 });
    char line[256];
    std::snprintf(line, sizeof(line),
                  "TelemetryHud Demo  |  backend [TAB]: %s   |  HUD %s  graphs %s",
                  kBackends[backendIdx], showHud ? "ON" : "off", showGraphs ? "ON" : "off");
    DrawText(line, 10, 8, 16, RAYWHITE);
    DrawText("F1/H: toggle HUD   G: toggle graphs   TAB: backend   mouse: orbit   ESC: quit",
             10, kScreenH - 22, 14, GOLD);
}

void HandleMouseOrbit(Camera3D& cam) {
    if (IsMouseButtonDown(MOUSE_BUTTON_LEFT) || IsMouseButtonDown(MOUSE_BUTTON_RIGHT) || IsMouseButtonDown(MOUSE_BUTTON_MIDDLE)) {
        Vector2 delta = GetMouseDelta();
        if (delta.x != 0.0f || delta.y != 0.0f) {
            Vector3 v = { cam.position.x - cam.target.x, cam.position.y - cam.target.y, cam.position.z - cam.target.z };
            float radius = std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z);
            if (radius < 1e-4f) radius = 1e-4f;
            float yaw = std::atan2(v.z, v.x) - delta.x * 0.005f;
            float pitch = std::asin(std::clamp(v.y / radius, -0.999f, 0.999f)) + delta.y * 0.005f;
            pitch = std::clamp(pitch, -1.4f, 1.4f);

            cam.position = {
                cam.target.x + radius * std::cos(pitch) * std::cos(yaw),
                cam.target.y + radius * std::sin(pitch),
                cam.target.z + radius * std::cos(pitch) * std::sin(yaw)
            };
        }
    }
    float wheel = GetMouseWheelMove();
    if (wheel != 0.0f) {
        Vector3 v = { cam.position.x - cam.target.x, cam.position.y - cam.target.y, cam.position.z - cam.target.z };
        float radius = std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z);
        radius = std::max(0.2f, radius - wheel * 0.4f);
        Vector3 dir = Vector3Normalize(v);
        cam.position = { cam.target.x + dir.x * radius, cam.target.y + dir.y * radius, cam.target.z + dir.z * radius };
    }
}

struct Triangle { Vector3 v0, v1, v2; };

std::vector<Triangle> LoadBunnyOrSyntheticScene() {
    const char* paths[] = {
        "external/3d/bunny.obj.txt",
        "../external/3d/bunny.obj.txt",
        "../../external/3d/bunny.obj.txt"
    };
    FILE* fp = nullptr;
    for (const char* p : paths) {
        fp = std::fopen(p, "r");
        if (fp) break;
    }
    if (!fp) return {};

    std::vector<Vector3> verts;
    std::vector<Triangle> tris;
    char line[256];
    while (std::fgets(line, sizeof(line), fp)) {
        if (line[0] == 'v' && line[1] == ' ') {
            float x, y, z;
            if (std::sscanf(line + 2, "%f %f %f", &x, &y, &z) == 3) {
                verts.push_back({x, y, z});
            }
        } else if (line[0] == 'f' && line[1] == ' ') {
            int v1, v2, v3;
            if (std::sscanf(line + 2, "%d %d %d", &v1, &v2, &v3) == 3 &&
                v1 > 0 && v2 > 0 && v3 > 0 &&
                static_cast<std::size_t>(v1) <= verts.size() &&
                static_cast<std::size_t>(v2) <= verts.size() &&
                static_cast<std::size_t>(v3) <= verts.size()) {
                tris.push_back({verts[v1 - 1], verts[v2 - 1], verts[v3 - 1]});
            }
        }
    }
    std::fclose(fp);

    if (tris.empty()) return {};

    Vector3 minP = { 1e9f, 1e9f, 1e9f };
    Vector3 maxP = { -1e9f, -1e9f, -1e9f };
    for (const auto& v : verts) {
        minP.x = std::min(minP.x, v.x); minP.y = std::min(minP.y, v.y); minP.z = std::min(minP.z, v.z);
        maxP.x = std::max(maxP.x, v.x); maxP.y = std::max(maxP.y, v.y); maxP.z = std::max(maxP.z, v.z);
    }
    Vector3 center = { (minP.x + maxP.x) * 0.5f, (minP.y + maxP.y) * 0.5f, (minP.z + maxP.z) * 0.5f };
    float extent = std::max({ maxP.x - minP.x, maxP.y - minP.y, maxP.z - minP.z });
    float scale = (extent > 1e-6f) ? (3.0f / extent) : 1.0f;

    for (auto& t : tris) {
        t.v0 = { (t.v0.x - center.x) * scale, (t.v0.y - center.y) * scale, (t.v0.z - center.z) * scale };
        t.v1 = { (t.v1.x - center.x) * scale, (t.v1.y - center.y) * scale, (t.v1.z - center.z) * scale };
        t.v2 = { (t.v2.x - center.x) * scale, (t.v2.y - center.y) * scale, (t.v2.z - center.z) * scale };
    }
    return tris;
}

Model BuildModelFromTriangles(const std::vector<Triangle>& tris) {
    if (tris.empty()) return { 0 };
    Mesh mesh = { 0 };
    mesh.vertexCount = static_cast<int>(tris.size() * 3);
    mesh.triangleCount = static_cast<int>(tris.size());

    mesh.vertices = static_cast<float*>(RL_MALLOC(mesh.vertexCount * 3 * sizeof(float)));
    mesh.normals = static_cast<float*>(RL_MALLOC(mesh.vertexCount * 3 * sizeof(float)));

    for (std::size_t i = 0; i < tris.size(); ++i) {
        const auto& t = tris[i];
        mesh.vertices[i * 9 + 0] = t.v0.x; mesh.vertices[i * 9 + 1] = t.v0.y; mesh.vertices[i * 9 + 2] = t.v0.z;
        mesh.vertices[i * 9 + 3] = t.v1.x; mesh.vertices[i * 9 + 4] = t.v1.y; mesh.vertices[i * 9 + 5] = t.v1.z;
        mesh.vertices[i * 9 + 6] = t.v2.x; mesh.vertices[i * 9 + 7] = t.v2.y; mesh.vertices[i * 9 + 8] = t.v2.z;

        Vector3 edge1 = Vector3Subtract(t.v1, t.v0);
        Vector3 edge2 = Vector3Subtract(t.v2, t.v0);
        Vector3 n = Vector3Normalize(Vector3CrossProduct(edge1, edge2));

        for (int k = 0; k < 3; ++k) {
            mesh.normals[i * 9 + k * 3 + 0] = n.x;
            mesh.normals[i * 9 + k * 3 + 1] = n.y;
            mesh.normals[i * 9 + k * 3 + 2] = n.z;
        }
    }

    UploadMesh(&mesh, false);
    return LoadModelFromMesh(mesh);
}

} // namespace

int main(int argc, char** argv) {
    int smokeFrames = -1;
    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--smoke") == 0 && i + 1 < argc) {
            const long v = std::strtol(argv[++i], nullptr, 10);
            smokeFrames = (v > 0) ? static_cast<int>(v) : 1;
        }
    }

    constexpr int kBoxCount = 60;
    std::mt19937 rng(kSeed);
    std::uniform_real_distribution<float> pos(-2.5f, 2.5f);
    std::uniform_real_distribution<float> sz(0.15f, 0.35f);

    std::vector<BoundingBox> boxes;
    boxes.reserve(kBoxCount);
    for (int i = 0; i < kBoxCount; ++i) {
        const Vector3 c = { pos(rng), pos(rng), pos(rng) };
        const Vector3 e = { sz(rng) * 0.5f, sz(rng) * 0.5f, sz(rng) * 0.5f };
        boxes.push_back({ { c.x - e.x, c.y - e.y, c.z - e.z },
                          { c.x + e.x, c.y + e.y, c.z + e.z } });
    }

    TelemetryOverlayConfig hudCfg;
    TelemetryOverlayHUD hud(hudCfg);

    Camera3D cam{};
    cam.position = Vector3{ 6.0f, 4.0f, 6.0f };
    cam.target = Vector3{ 0.0f, 0.0f, 0.0f };
    cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    cam.projection = CAMERA_PERSPECTIVE;

    bool showHud = true;
    bool showGraphs = true;
    std::size_t backendIdx = 0;
    int frameIdx = 0;

    Ring fpsHist(kHistCap), frameHist(kHistCap), queryHist(kHistCap),
        neuralHist(kHistCap), headroomHist(kHistCap);

    std::mt19937 jit(kSeed + 1u);
    std::uniform_real_distribution<float> jitter(-1.0f, 1.0f);
    float time = 0.0f;

    SetConfigFlags(FLAG_MSAA_4X_HINT | FLAG_VSYNC_HINT);
    InitWindow(kScreenW, kScreenH, "NOSP TelemetryHud Demo");
    SetTargetFPS(60);

    const std::vector<Triangle> tris = LoadBunnyOrSyntheticScene();
    Model bunnyModel = BuildModelFromTriangles(tris);

    while (!WindowShouldClose()) {
        HandleMouseOrbit(cam);

        if (IsKeyPressed(KEY_F1) || IsKeyPressed(KEY_H)) { showHud = !showHud; hud.SetVisible(showHud); }
        if (IsKeyPressed(KEY_G)) showGraphs = !showGraphs;
        if (IsKeyPressed(KEY_TAB)) backendIdx = (backendIdx + 1) % kBackendCount;
        if (IsKeyPressed(KEY_ESCAPE)) break;

        const float dt = GetFrameTime();
        time += dt;

        const double queryUs = 9.0 + 4.0 * sinf(time * 1.7f) + jitter(jit);
        const double neuralUs = 38.0 + 10.0 * sinf(time * 0.9f) + jitter(jit);
        const std::size_t visible = static_cast<std::size_t>(120.0 + 40.0 * sinf(time * 0.6f) + 0.5);

        TelemetryMetrics m;
        m.fps = static_cast<float>(GetFPS());
        m.frameTimeMs = double(GetFrameTime()) * 1000.0;
        m.queryLatencyUs = queryUs;
        m.neuralInferenceLatencyUs = neuralUs;
        m.boxTests = static_cast<std::uint64_t>(time * 12000.0);
        m.triTests = static_cast<std::uint64_t>(time * 48000.0);
        m.visibleInstances = visible;
        m.totalInstances = static_cast<std::size_t>(kBoxCount);
        m.memoryBytes = static_cast<std::size_t>(1400 + 120 * (backendIdx + 1));
        m.activeBackendName = kBackends[backendIdx];

        hud.Update(m, dt);

        fpsHist.push(m.fps);
        frameHist.push(static_cast<float>(m.frameTimeMs));
        queryHist.push(static_cast<float>(m.queryLatencyUs));
        neuralHist.push(static_cast<float>(m.neuralInferenceLatencyUs));
        const float headroom = std::clamp(100.0f * (1.0f - float(m.frameTimeMs) / 16.667f), 0.0f, 100.0f);
        headroomHist.push(headroom);

        BeginDrawing();
        ClearBackground(Color{ 24, 26, 30, 255 });

        BeginMode3D(cam);
        DrawGrid(24, 1.0f);
        if (bunnyModel.meshCount > 0) {
            DrawModel(bunnyModel, Vector3{ 0, 0, 0 }, 1.0f, Color{ 140, 180, 240, 255 });
            DrawModelWires(bunnyModel, Vector3{ 0, 0, 0 }, 1.0f, Color{ 40, 60, 100, 180 });
        }
        for (const BoundingBox& b : boxes) {
            DrawBoundingBox(b, Color{ 60, 70, 90, 120 });
        }
        EndMode3D();

        if (showHud) hud.Draw(kScreenW, kScreenH);

        if (showGraphs) {
            const int px = 12, py = 220, pw = 440, ph = 90, gap = 100;
            DrawRectangle(px - 6, py - 6, pw + 12, ph * 5 + gap * 4 + 12, Color{ 0, 0, 0, 140 });
            DrawSparkline(fpsHist, px, py, pw, ph, 0.0f, 120.0f, LIME, "FPS");
            DrawSparkline(frameHist, px, py + gap, pw, ph, 0.0f, 40.0f, YELLOW, "Frame time (ms)");
            DrawSparkline(queryHist, px, py + gap * 2, pw, ph, 0.0f, 30.0f, SKYBLUE, "Query latency (us)");
            DrawSparkline(neuralHist, px, py + gap * 3, pw, ph, 0.0f, 80.0f, ORANGE, "Neural latency (us)");
            DrawSparkline(headroomHist, px, py + gap * 4, pw, ph, 0.0f, 100.0f, MAGENTA, "Headroom %");
        }

        DrawHudHint(showHud, showGraphs, backendIdx);
        DrawFPS(kScreenW - 90, 10);
        EndDrawing();

        ++frameIdx;
        if (smokeFrames > 0 && frameIdx >= smokeFrames) break;
    }

    if (bunnyModel.meshCount > 0) UnloadModel(bunnyModel);
    CloseWindow();

    if (smokeFrames > 0) {
        std::printf("SMOKE OK\n");
        std::fflush(stdout);
    }
    return 0;
}

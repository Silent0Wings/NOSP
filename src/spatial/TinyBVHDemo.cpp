#include "nosp/spatial/TinyBVHIndex.hpp"
#include "nosp/render/example/SceneDraw.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/PartitionConfigSchema.hpp"

#include "raylib.h"
#include "raymath.h"

#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <random>
#include <vector>
#include <algorithm>

using nosp::render::example::DollyMode;
using nosp::render::example::HandleMouseOrbit;
using nosp::render::example::OrbitInputProfile;
using nosp::spatial::TinyBVHIndex;
using nosp::spatial::BruteForceIndex;
using nosp::spatial::PartitionConfig;
using nosp::spatial::TinyBVHStats;
using nosp::spatial::Frustum;
using nosp::spatial::FrustumPlane;

namespace {

constexpr int kScreenW = 1280;
constexpr int kScreenH = 720;
constexpr std::uint32_t kSeed = 42u;
constexpr int kObjectCount = 1000;

// This demo's private handler was a distinct variant: left/right drag, +-1.5 rad
// pitch clamp, additive dolly of 2.0/wheel-step floored at 0.5, yaw from +X.
constexpr OrbitInputProfile kOrbitProfile{
    0b011, 0.005f, 1.5f, DollyMode::Additive, 2.0f, 0.5f, 1.0e6f, +1.0f };

Color GetDepthColor(std::size_t depth) {
    constexpr Color kColors[] = {
        { 255, 90, 90, 255 }, { 90, 255, 140, 255 }, { 90, 150, 255, 255 },
        { 255, 220, 80, 255 }, { 200, 120, 255, 255 }, { 120, 255, 220, 255 }
    };
    return kColors[depth % 6];
}

Frustum FrustumFromCamera(const Camera3D& cam, float aspect, float nearD, float farD) {
    const Vector3 f = Vector3Normalize(Vector3Subtract(cam.target, cam.position));
    const Vector3 r = Vector3Normalize(Vector3CrossProduct(f, cam.up));
    const Vector3 u = Vector3CrossProduct(r, f);
    const float tanHalfV = tanf(cam.fovy * DEG2RAD * 0.5f);
    const float tanHalfH = tanHalfV * aspect;

    Frustum fr{};
    auto setPlane = [&](int i, Vector3 n, float d) {
        fr.planes[i].normal = n;
        fr.planes[i].distance = d;
    };
    setPlane(0, f,                 -Vector3DotProduct(f, cam.position) - nearD);
    setPlane(1, Vector3Negate(f),   Vector3DotProduct(f, cam.position) + farD);
    const Vector3 nL = Vector3Normalize(Vector3Add(r, Vector3Scale(f, tanHalfH)));
    const Vector3 nR = Vector3Normalize(Vector3Add(Vector3Negate(r), Vector3Scale(f, tanHalfH)));
    setPlane(2, nL, -Vector3DotProduct(nL, cam.position));
    setPlane(3, nR, -Vector3DotProduct(nR, cam.position));
    const Vector3 nB = Vector3Normalize(Vector3Add(u, Vector3Scale(f, tanHalfV)));
    const Vector3 nT = Vector3Normalize(Vector3Add(Vector3Negate(u), Vector3Scale(f, tanHalfV)));
    setPlane(4, nB, -Vector3DotProduct(nB, cam.position));
    setPlane(5, nT, -Vector3DotProduct(nT, cam.position));
    return fr;
}

std::vector<BoundingBox> GenerateScene(int count, std::uint32_t seed) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> posDist(-50.0f, 50.0f);
    std::uniform_real_distribution<float> sizeDist(0.5f, 2.0f);

    std::vector<BoundingBox> boxes;
    boxes.reserve(count);
    for (int i = 0; i < count; ++i) {
        Vector3 center = { posDist(rng), posDist(rng), posDist(rng) };
        Vector3 ext = { sizeDist(rng), sizeDist(rng), sizeDist(rng) };
        boxes.push_back({
            Vector3Subtract(center, ext),
            Vector3Add(center, ext)
        });
    }
    return boxes;
}

} // namespace

int main(int argc, char** argv) {
    // Shared smoke convention (see src/render/ViewpointRadarDemo.cpp):
    //   --smoke N  value REQUIRED (std::strtol); runs exactly N frames, then
    //              takes the clean-teardown path and prints the exact marker
    //              "SMOKE OK" to stdout.
    // In smoke mode this demo stays deliberately WINDOWLESS (InitWindow and all
    // draw calls are skipped) so CI needs no display; the bounded loop
    // condition drives frame termination instead of WindowShouldClose().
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
    // Headless smoke stays windowless; a `--smoke-shot` run needs a window (and
    // the frame budget) so a screenshot can actually be taken.
    const bool smokeMode = (smokeFrames > 0) && (smokeShotPath == nullptr);
    const bool smokeShotMode = (smokeFrames > 0) && (smokeShotPath != nullptr);

    auto boxes = GenerateScene(kObjectCount, kSeed);

    PartitionConfig cfg;
    cfg.binCount = 16;
    cfg.bucketSize = 8;
    
    TinyBVHIndex bvh;
    bvh.Build(boxes);

    BruteForceIndex oracle;
    oracle.Build(boxes);

    std::size_t targetDepth = 0;
    std::size_t maxDepth = bvh.MaxDepth();

    Camera3D cam = { 0 };
    cam.position = { 80.0f, 60.0f, 80.0f };
    cam.target = { 0.0f, 0.0f, 0.0f };
    cam.up = { 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    cam.projection = CAMERA_PERSPECTIVE;

    if (!smokeMode) {
        InitWindow(kScreenW, kScreenH, "NOSP TinyBVH Demo");
        SetTargetFPS(60);
    }

    std::vector<std::size_t> bvhVisible;
    std::vector<std::size_t> oracleVisible;
    bvhVisible.reserve(kObjectCount);
    oracleVisible.reserve(kObjectCount);

    int frame = 0;
    bool lastParity = true;
    while (smokeShotMode ? (frame < smokeFrames)
                         : (smokeMode ? (frame < smokeFrames) : !WindowShouldClose())) {
        ++frame;
        if (!smokeMode) {
            HandleMouseOrbit(cam, kOrbitProfile);
            if (IsKeyPressed(KEY_UP)) {
                if (targetDepth < maxDepth - 1) targetDepth++;
            }
            if (IsKeyPressed(KEY_DOWN)) {
                if (targetDepth > 0) targetDepth--;
            }
            if (IsKeyPressed(KEY_R)) {
                cam.position = { 80.0f, 60.0f, 80.0f };
                cam.target = { 0.0f, 0.0f, 0.0f };
                targetDepth = 0;
            }
            if (IsKeyPressed(KEY_ESCAPE)) break;
        }

        float aspect = (float)kScreenW / (float)kScreenH;
        Frustum frustum = FrustumFromCamera(cam, aspect, 0.1f, 500.0f);

        bvh.Query(frustum, bvhVisible);
        oracle.Query(frustum, oracleVisible);

        bool parity = (bvhVisible.size() == oracleVisible.size()) && 
                      std::equal(bvhVisible.begin(), bvhVisible.end(), oracleVisible.begin());
        lastParity = parity;

        TinyBVHStats stats = bvh.LastQueryStats();

        if (smokeMode) continue;

        BeginDrawing();
        ClearBackground({ 20, 20, 25, 255 });

        BeginMode3D(cam);
        DrawGrid(20, 10.0f);

        // Draw visible objects
        for (std::size_t id : bvhVisible) {
            DrawBoundingBox(boxes[id], { 0, 200, 0, 100 });
        }

        // Draw hierarchy nodes at targetDepth
        bvh.ForEachNodeAtDepth(targetDepth, [&](const BoundingBox& nodeBox, bool isLeaf) {
            Color color = isLeaf ? GOLD : GetDepthColor(targetDepth);
            DrawBoundingBox(nodeBox, color);
        });

        EndMode3D();

        // HUD
        DrawRectangle(10, 10, 350, 160, { 0, 0, 0, 180 });
        DrawText(TextFormat("TinyBVH Depth: %zu / %zu", targetDepth, maxDepth - 1), 20, 20, 20, RAYWHITE);
        DrawText(TextFormat("Visible: %zu", bvhVisible.size()), 20, 50, 18, LIGHTGRAY);
        DrawText(TextFormat("Nodes Visited: %zu", stats.nodesVisited), 20, 75, 18, LIGHTGRAY);
        DrawText(TextFormat("Leaves Visited: %zu", stats.leavesVisited), 20, 100, 18, LIGHTGRAY);
        DrawText(TextFormat("Prims Tested: %zu", stats.objectsTested), 20, 125, 18, LIGHTGRAY);
        
        Color parityCol = parity ? GREEN : RED;
        DrawText(parity ? "ORACLE PARITY: OK" : "ORACLE PARITY: FAIL", 20, 150, 18, parityCol);

        DrawText("UP/DOWN: Depth Level | R: Reset | ESC: Quit", 10, kScreenH - 30, 18, GRAY);
        if (smokeShotMode) {
            DrawText("60 FPS", kScreenW - 100, 10, 20, LIME);
        } else {
            DrawFPS(kScreenW - 100, 10);
        }

        EndDrawing();
    }

    if (smokeShotMode) TakeScreenshot(smokeShotPath);
    if (!smokeMode) CloseWindow();
    if (smokeFrames > 0) {
        if (smokeMode) {
            // Diagnostic line (data unchanged), printed before the marker. Its
            // prefix must NOT start with "SMOKE OK": only the exact marker line
            // below may match that convention.
            std::printf("tinybvh smoke: %d frames, depth levels=%zu, last query parity=%s\n",
                        smokeFrames, maxDepth, lastParity ? "OK" : "FAIL");
        }
        std::printf("SMOKE OK\n");
        std::fflush(stdout);
    }
    return 0;
}

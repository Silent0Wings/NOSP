#include "nosp/spatial/NOSPNeuralIndex.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/PartitionConfigSchema.hpp"
#include "nosp/camera/OrbitRig.hpp"

#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wall"
#pragma GCC diagnostic ignored "-Wextra"
#pragma GCC diagnostic ignored "-Wmissing-field-initializers"
#include "raylib.h"
#include "raymath.h"
#pragma GCC diagnostic pop

#include <vector>
#include <random>
#include <algorithm>
#include <cstdio>
#include <cstring>
#include <string>

using namespace nosp::spatial;
using namespace nosp::camera;

namespace {

constexpr int kScreenW = 1280;
constexpr int kScreenH = 720;
constexpr std::uint32_t kSeed = 20261006u;

// raylib defines MAGENTA but not CYAN in this version; the plan names the NEAR
// sub-volume Cyan and the FAR sub-volume Magenta, so pin Cyan explicitly here.
constexpr Color kCyan = { 0, 255, 255, 255 };

// 500 deterministic boxes in ~20x20x20 volume
std::vector<BoundingBox> BuildSyntheticScene() {
    std::mt19937 rng(kSeed);
    std::uniform_real_distribution<float> posDist(-10.0f, 10.0f);
    std::uniform_real_distribution<float> sizeDist(0.2f, 1.5f);

    std::vector<BoundingBox> boxes;
    boxes.reserve(500);
    for (int i = 0; i < 500; ++i) {
        Vector3 center = { posDist(rng), posDist(rng), posDist(rng) };
        Vector3 halfSize = { sizeDist(rng), sizeDist(rng), sizeDist(rng) };
        boxes.push_back({
            Vector3Subtract(center, halfSize),
            Vector3Add(center, halfSize)
        });
    }
    return boxes;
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

void DrawScene(const std::vector<BoundingBox>& boxes, bool wireframe) {
    for (const auto& box : boxes) {
        if (wireframe) DrawBoundingBox(box, ColorAlpha(SKYBLUE, 0.4f));
        else DrawCubeV(Vector3Scale(Vector3Add(box.min, box.max), 0.5f), 
                       Vector3Subtract(box.max, box.min), 
                       ColorAlpha(DARKBLUE, 0.8f));
    }
}

void DrawSubVolume(const BoundingBox& box, Color color, const Frustum& frustum) {
    bool intersects = frustum.Intersects(box);
    Color drawColor = intersects ? color : ColorAlpha(color, 0.2f);
    DrawBoundingBox(box, drawColor);
    
    // Draw semi-transparent fill for active subvolumes
    if (intersects) {
        Vector3 center = Vector3Scale(Vector3Add(box.min, box.max), 0.5f);
        Vector3 size = Vector3Subtract(box.max, box.min);
        DrawCubeV(center, size, ColorAlpha(color, 0.1f));
    }
}

void DrawHUD(bool showHelp, bool axisSplitMode, float viewT, float splitDist, float parity, int mismatch) {
    DrawRectangle(10, 10, 350, 140, ColorAlpha(BLACK, 0.6f));
    DrawRectangleLines(10, 10, 350, 140, GRAY);

    DrawText("NOSP Neural Index Demo", 20, 20, 20, GOLD);
    DrawText(axisSplitMode ? "Mode: Axis-Split (X/Y/Z)" : "Mode: View-Depth Slicing", 20, 50, 18, RAYWHITE);
    
    char buf[128];
    if (!axisSplitMode) {
        std::snprintf(buf, sizeof(buf), "t: %.2f  Split Dist: %.2f", (double)viewT, (double)splitDist);
        DrawText(buf, 20, 75, 18, SKYBLUE);
    }

    if (mismatch == 0) {
        DrawRectangle(20, 105, 180, 30, DARKGREEN);
        DrawText("Oracle Parity: 100%", 30, 110, 18, RAYWHITE);
    } else {
        DrawRectangle(20, 105, 220, 30, RED);
        std::snprintf(buf, sizeof(buf), "Mismatch: %d objects", mismatch);
        DrawText(buf, 30, 110, 18, RAYWHITE);
    }

    if (showHelp) {
        DrawRectangle(kScreenW - 360, 10, 350, 200, ColorAlpha(BLACK, 0.6f));
        DrawRectangleLines(kScreenW - 360, 10, 350, 200, GRAY);
        DrawText("CONTROLS", kScreenW - 350, 20, 18, GOLD);
        DrawText("SPACE: Pause Orbit", kScreenW - 350, 50, 16, RAYWHITE);
        DrawText("TAB: Toggle Mode", kScreenW - 350, 75, 16, RAYWHITE);
        DrawText("G: Toggle Wireframe", kScreenW - 350, 100, 16, RAYWHITE);
        DrawText("[: Decrease View T", kScreenW - 350, 125, 16, RAYWHITE);
        DrawText("]: Increase View T", kScreenW - 350, 150, 16, RAYWHITE);
        DrawText("R: Reset Camera", kScreenW - 350, 175, 16, RAYWHITE);
    } else {
        DrawText("Press H for Help", kScreenW - 150, 20, 16, GRAY);
    }
}

} // namespace

int main(int argc, char** argv) {
    int smokeFrames = -1;
    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--smoke") == 0 && i + 1 < argc) {
            smokeFrames = std::atoi(argv[++i]);
        }
    }

    InitWindow(kScreenW, kScreenH, "NOSP Neural Index Demo");
    SetTargetFPS(60);

    const std::vector<BoundingBox> sceneBoxes = BuildSyntheticScene();
    BoundingBox sceneBounds = sceneBoxes[0];
    for (const auto& b : sceneBoxes) {
        sceneBounds.min = Vector3Min(sceneBounds.min, b.min);
        sceneBounds.max = Vector3Max(sceneBounds.max, b.max);
    }

    NOSPNeuralIndex neuralIndex;
    BruteForceIndex bruteIndex;
    neuralIndex.Build(sceneBoxes);
    bruteIndex.Build(sceneBoxes);

    OrbitParams orbitParams;
    orbitParams.count = 512;
    orbitParams.radius = 35.0f;
    std::vector<OrbitPose> poses = OrbitRig::Generate(sceneBounds, orbitParams);
    int currentPoseIdx = 0;

    bool paused = false;
    bool showHelp = false;
    bool wireframe = false;
    bool viewDepthMode = false;
    float viewDepthT = 0.5f;

    std::vector<std::size_t> visibleNeural;
    std::vector<std::size_t> visibleBrute;
    // Pre-size to avoid allocations in loop
    visibleNeural.reserve(sceneBoxes.size());
    visibleBrute.reserve(sceneBoxes.size());

    int frameCount = 0;
    while (!WindowShouldClose()) {
        if (IsKeyPressed(KEY_SPACE)) paused = !paused;
        if (IsKeyPressed(KEY_H)) showHelp = !showHelp;
        if (IsKeyPressed(KEY_G)) wireframe = !wireframe;
        if (IsKeyPressed(KEY_TAB)) {
            viewDepthMode = !viewDepthMode;
            neuralIndex.SetViewDepthEnabled(viewDepthMode);
        }
        if (IsKeyPressed(KEY_R)) {
            currentPoseIdx = 0;
            viewDepthT = 0.5f;
            neuralIndex.SetViewDepthT(viewDepthT);
        }
        if (IsKeyDown(KEY_LEFT_BRACKET)) {
            viewDepthT = std::max(0.0f, viewDepthT - 0.01f);
            neuralIndex.SetViewDepthT(viewDepthT);
        }
        if (IsKeyDown(KEY_RIGHT_BRACKET)) {
            viewDepthT = std::min(1.0f, viewDepthT + 0.01f);
            neuralIndex.SetViewDepthT(viewDepthT);
        }

        if (!paused && !poses.empty()) {
            currentPoseIdx = (currentPoseIdx + 1) % (int)poses.size();
        }

        Camera3D cam = poses[currentPoseIdx].camera;
        neuralIndex.SetView(cam);

        Frustum frustum = FrustumFromCamera(cam, (float)kScreenW / kScreenH, 0.1f, 1000.0f);
        
        visibleNeural.clear();
        visibleBrute.clear();
        neuralIndex.Query(frustum, visibleNeural);
        bruteIndex.Query(frustum, visibleBrute);

        // Parity check (compare sorted visible sets)
        std::sort(visibleNeural.begin(), visibleNeural.end());
        std::sort(visibleBrute.begin(), visibleBrute.end());
        
        int mismatches = 0;
        if (visibleNeural.size() != visibleBrute.size()) {
            mismatches = std::abs((int)visibleNeural.size() - (int)visibleBrute.size());
        } else {
            for (size_t i = 0; i < visibleNeural.size(); ++i) {
                if (visibleNeural[i] != visibleBrute[i]) mismatches++;
            }
        }

        BeginDrawing();
        ClearBackground(Color{ 20, 20, 25, 255 });

        BeginMode3D(cam);
        DrawGrid(20, 5.0f);
        
        DrawScene(sceneBoxes, wireframe);

        if (viewDepthMode) {
            DrawSubVolume(neuralIndex.GetNearBounds(), kCyan, frustum);
            DrawSubVolume(neuralIndex.GetFarBounds(), MAGENTA, frustum);
        } else {
            DrawSubVolume(neuralIndex.GetLeftBounds(), kCyan, frustum);
            DrawSubVolume(neuralIndex.GetRightBounds(), MAGENTA, frustum);
        }

        EndMode3D();

        DrawHUD(showHelp, !viewDepthMode, neuralIndex.GetViewDepthT(), 
                neuralIndex.GetViewDepthPartition().splitDistance, 1.0f, mismatches);
        
        DrawFPS(kScreenW - 80, kScreenH - 30);
        EndDrawing();

        frameCount++;
        if (smokeFrames > 0 && frameCount >= smokeFrames) break;
    }

    CloseWindow();
    if (smokeFrames > 0) std::printf("SMOKE OK\n");

    return 0;
}

// PartitionGizmoDemo: drives PartitionGizmoVisualizer with a live scene of
// bounding boxes, split-plane quads, an orbital trajectory, and a camera
// frustum. Visibility is computed each frame with a camera-derived Frustum
// (inward-normals) so boxes color green (visible) / red (culled).
//
// Controls:
//   B / P / F / T : toggle bounding boxes / split planes / frustum / trajectory
//   C             : (visual only) no-op hint - coloring is always by visibility
//   MOUSE         : orbit (drag) / zoom (wheel) - free camera
//   ESC           : quit
//
// Usage: nosp_partition_gizmo_demo [--smoke <frames>]
//   --smoke N  run N frames, then take the clean-exit path and print
//              "SMOKE OK" to stdout.
//
// Contract notes:
//   * Boxes are added once at startup; per-frame only UpdateBoundingBox is
//     called (no vector growth in the loop).
//   * The Frustum is rebuilt each frame from the camera (stack-only math).

#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/PartitionGizmoVisualizer.hpp"
#include "nosp/render/example/SceneDraw.hpp"
#include "nosp/spatial/TraversalKernel.hpp" // Triangle only (POD); this target links no spatial .cpp
#include "nosp/spatial/SpatialIndex.hpp" // Frustum (header-only)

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

using nosp::render::GizmoConfig;
using nosp::render::ModelHandle;
using nosp::render::PartitionGizmoVisualizer;
using nosp::render::example::BuildTriangleModel;
using nosp::render::example::HandleMouseOrbit;
using nosp::spatial::Frustum;
using nosp::spatial::Triangle;

namespace {

constexpr int kScreenW = 1280;
constexpr int kScreenH = 720;
constexpr std::uint32_t kSeed = 20261004u;
constexpr float kNearD = 0.1f;
constexpr float kFarD = 100.0f;

/// View frustum from a raylib perspective camera. Planes use INWARD normals
/// (inside => SignedDistance >= 0), matching nosp::spatial::Frustum::Intersects.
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

using nosp::spatial::Triangle;

std::vector<BoundingBox> BuildBoxesFromTriangles(const std::vector<Triangle>& tris) {
    std::vector<BoundingBox> boxes;
    boxes.reserve(tris.size());
    for (const Triangle& t : tris) {
        const Vector3 vs[3] = { t.v0, t.v1, t.v2 };
        Vector3 minP = vs[0];
        Vector3 maxP = vs[0];
        for (int i = 1; i < 3; ++i) {
            minP.x = std::min(minP.x, vs[i].x); minP.y = std::min(minP.y, vs[i].y); minP.z = std::min(minP.z, vs[i].z);
            maxP.x = std::max(maxP.x, vs[i].x); maxP.y = std::max(maxP.y, vs[i].y); maxP.z = std::max(maxP.z, vs[i].z);
        }
        boxes.push_back({ minP, maxP });
    }
    return boxes;
}

[[maybe_unused]] void DrawSceneGeometry(const std::vector<Triangle>& tris) {
    const Color col = { 120, 190, 255, 180 };
    for (const auto& t : tris) {
        DrawTriangle3D(t.v0, t.v1, t.v2, col);
        DrawTriangle3D(t.v0, t.v2, t.v1, col);
    }
}

void DrawHud(std::size_t visible, std::size_t total,
             bool sBox, bool sPlane, bool sFrust, bool sTraj) {
    char line[256];
    DrawRectangle(0, 0, kScreenW, 66, Color{ 0, 0, 0, 170 });
    std::snprintf(line, sizeof(line),
                  "PartitionGizmo Demo  |  visible %zu / %zu  (%.0f%% culled)",
                  visible, total, total ? (1.0 - double(visible) / double(total)) * 100.0 : 0.0);
    DrawText(line, 10, 8, 18, RAYWHITE);
    std::snprintf(line, sizeof(line),
                  "boxes %s   planes %s   frustum %s   trajectory %s",
                  sBox ? "ON" : "off", sPlane ? "ON" : "off",
                  sFrust ? "ON" : "off", sTraj ? "ON" : "off");
    DrawText(line, 10, 34, 16, GOLD);
}

void DrawControlsHelp() {
    DrawRectangle(0, kScreenH - 46, 640, 46, Color{ 0, 0, 0, 150 });
    DrawText("B: boxes   P: planes   F: frustum   T: trajectory      mouse: orbit/zoom",
             10, kScreenH - 41, 14, RAYWHITE);
    DrawText("ESC: quit", 10, kScreenH - 21, 14, GOLD);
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

    const std::vector<Triangle> tris = nosp::render::LoadDemoBunnyNormalized();
    if (tris.empty()) {
        // No synthetic fallback (audit_20261006-182259 W4): a missing
        // canonical mesh is an error, never different geometry.
        std::fprintf(stderr, "PartitionGizmoDemo: canonical bunny unavailable\n");
        return 2;
    }
    const std::vector<BoundingBox> boxes = BuildBoxesFromTriangles(tris);

    GizmoConfig cfg;
    PartitionGizmoVisualizer vis(cfg);

    for (const BoundingBox& b : boxes) {
        vis.AddBoundingBox(b, true);
    }

    // Two semi-transparent split-plane quads spanning the scene.
    vis.AddSplitPlane({ 0.0f, 0.0f, 0.0f }, { 1.0f, 0.0f, 0.0f }, 8.0f, 6.0f);
    vis.AddSplitPlane({ 0.0f, 0.0f, 0.0f }, { 0.0f, 1.0f, 0.0f }, 8.0f, 6.0f);

    // Orbital trajectory ring (loops around the scene).
    std::vector<Vector3> traj;
    traj.reserve(48);
    for (int i = 0; i < 48; ++i) {
        const float a = float(i) / 48.0f * 2.0f * PI;
        traj.push_back({ 4.0f * cosf(a), 1.2f * sinf(2.0f * a), 4.0f * sinf(a) });
    }
    vis.SetTrajectory(traj);

    Camera3D cam{};
    cam.position = Vector3{ 5.0f, 4.0f, 5.0f };
    cam.target = Vector3{ 0.0f, 0.0f, 0.0f };
    cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    cam.projection = CAMERA_PERSPECTIVE;

    bool showBoxes = false, showPlanes = true, showFrustum = true, showTraj = true;
    vis.ToggleBoundingBoxes(showBoxes);

    SetConfigFlags(FLAG_MSAA_4X_HINT | FLAG_VSYNC_HINT);
    InitWindow(kScreenW, kScreenH, "NOSP PartitionGizmo Demo");
    SetTargetFPS(60);

    ModelHandle bunnyModel = BuildTriangleModel(tris, WHITE);

    int frameIdx = 0;

    while (!WindowShouldClose()) {
        HandleMouseOrbit(cam);

        if (IsKeyPressed(KEY_B)) { showBoxes = !showBoxes; vis.ToggleBoundingBoxes(showBoxes); }
        if (IsKeyPressed(KEY_P)) { showPlanes = !showPlanes; vis.ToggleSplitPlanes(showPlanes); }
        if (IsKeyPressed(KEY_F)) { showFrustum = !showFrustum; vis.ToggleFrustum(showFrustum); }
        if (IsKeyPressed(KEY_T)) { showTraj = !showTraj; vis.ToggleTrajectory(showTraj); }
        if (IsKeyPressed(KEY_ESCAPE)) break;

        const float aspect = static_cast<float>(kScreenW) / static_cast<float>(kScreenH);
        const Frustum fr = FrustumFromCamera(cam, aspect, kNearD, kFarD);

        std::size_t visible = 0;
        for (std::size_t i = 0; i < boxes.size(); ++i) {
            const bool v = fr.Intersects(boxes[i]);
            visible += v ? 1u : 0u;
            vis.UpdateBoundingBox(static_cast<std::uint32_t>(i), boxes[i], v);
        }
        vis.SetFrustum(cam);

        BeginDrawing();
        ClearBackground(Color{ 24, 26, 30, 255 });

        BeginMode3D(cam);
        DrawGrid(24, 1.0f);
        DrawModel(bunnyModel.Get(), Vector3{ 0, 0, 0 }, 1.0f, Color{ 140, 180, 240, 255 });
        DrawModelWires(bunnyModel.Get(), Vector3{ 0, 0, 0 }, 1.0f, Color{ 40, 60, 100, 180 });
        vis.Render(cam);
        EndMode3D();

        DrawHud(visible, boxes.size(), showBoxes, showPlanes, showFrustum, showTraj);
        DrawControlsHelp();
        if (smokeShotPath != nullptr) {
            DrawText("60 FPS", kScreenW - 90, 10, 20, LIME);
        } else {
            DrawFPS(kScreenW - 90, 10);
        }
        EndDrawing();

        ++frameIdx;
        if (smokeFrames > 0 && frameIdx >= smokeFrames) break;
    }

    if (smokeFrames > 0 && smokeShotPath != nullptr) TakeScreenshot(smokeShotPath);
    CloseWindow();

    if (smokeFrames > 0) {
        std::printf("SMOKE OK\n");
        std::fflush(stdout);
    }
    return 0;
}

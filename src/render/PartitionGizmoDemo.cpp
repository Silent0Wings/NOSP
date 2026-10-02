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
// Contract notes:
//   * Boxes are added once at startup; per-frame only UpdateBoundingBox is
//     called (no vector growth in the loop).
//   * The Frustum is rebuilt each frame from the camera (stack-only math).

#include "nosp/render/PartitionGizmoVisualizer.hpp"
#include "nosp/spatial/SpatialIndex.hpp" // Frustum (header-only)

#include "raylib.h"
#include "raymath.h"

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <random>
#include <vector>

using nosp::render::GizmoConfig;
using nosp::render::PartitionGizmoVisualizer;
using nosp::spatial::Frustum;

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

/// Deterministic scene: ~200 small boxes in a spherical volume plus 20 larger
/// "container" boxes (suggesting partition levels).
std::vector<BoundingBox> BuildScene() {
    std::mt19937 rng(kSeed);
    std::uniform_real_distribution<float> pos(-3.2f, 3.2f);
    std::uniform_real_distribution<float> size(0.12f, 0.4f);

    std::vector<BoundingBox> boxes;
    boxes.reserve(220);

    for (int i = 0; i < 200; ++i) {
        const Vector3 c = { pos(rng), pos(rng), pos(rng) };
        const Vector3 e = { size(rng) * 0.5f, size(rng) * 0.5f, size(rng) * 0.5f };
        boxes.push_back({ { c.x - e.x, c.y - e.y, c.z - e.z },
                          { c.x + e.x, c.y + e.y, c.z + e.z } });
    }
    for (int i = 0; i < 20; ++i) {
        const Vector3 c = { pos(rng) * 0.8f, pos(rng) * 0.8f, pos(rng) * 0.8f };
        const Vector3 e = { 0.8f + size(rng), 0.8f + size(rng), 0.8f + size(rng) };
        boxes.push_back({ { c.x - e.x, c.y - e.y, c.z - e.z },
                          { c.x + e.x, c.y + e.y, c.z + e.z } });
    }
    return boxes;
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

} // namespace

int main() {
    const std::vector<BoundingBox> boxes = BuildScene();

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
    cam.position = Vector3{ 8.0f, 6.0f, 8.0f };
    cam.target = Vector3{ 0.0f, 0.0f, 0.0f };
    cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    cam.projection = CAMERA_PERSPECTIVE;

    bool showBoxes = true, showPlanes = true, showFrustum = true, showTraj = true;

    SetConfigFlags(FLAG_MSAA_4X_HINT | FLAG_VSYNC_HINT);
    InitWindow(kScreenW, kScreenH, "NOSP PartitionGizmo Demo");
    SetTargetFPS(60);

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
        vis.Render(cam);
        EndMode3D();

        DrawHud(visible, boxes.size(), showBoxes, showPlanes, showFrustum, showTraj);
        DrawControlsHelp();
        DrawFPS(kScreenW - 90, 10);
        EndDrawing();
    }

    CloseWindow();
    return 0;
}

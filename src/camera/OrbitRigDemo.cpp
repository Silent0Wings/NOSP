// OrbitRig debug demo: visualizes generated orbit poses around a target box.
//
// Controls:
//   LEFT / RIGHT arrows : cycle the active camera pose
//   N / P               : next / previous pose (aliases)
//   R                   : toggle auto radius (vs manual radius)
//   ESC                 : quit
//
// Shows: target bounds (wireframe), pose markers (spheres), lines from every
// pose to the center, and the active camera's view with frustum edge lines.

#include "nosp/camera/OrbitRig.hpp"

#include "raylib.h"
#include "raymath.h"
#include <cstdio>
#include <vector>

using nosp::camera::OrbitParams;
using nosp::camera::OrbitPose;
using nosp::camera::OrbitRig;

namespace {

constexpr int kScreenW = 1280;
constexpr int kScreenH = 720;

void DrawFrustumEdges(const OrbitPose& pose, float fovyDeg, Color color) {
    // Four edges from the camera position toward the image-plane corners.
    const Vector3 fwdRaw = { pose.target.x - pose.position.x,
                             pose.target.y - pose.position.y,
                             pose.target.z - pose.position.z };
    const float fwdLen = Vector3Length(fwdRaw);
    if (fwdLen < 1e-6f) return;
    const Vector3 fwd = Vector3Scale(fwdRaw, 1.0f / fwdLen);

    Vector3 right = Vector3CrossProduct(fwd, pose.up);
    if (Vector3LengthSqr(right) < 1e-8f) right = Vector3CrossProduct(fwd, Vector3{ 0, 0, 1 });
    right = Vector3Normalize(right);
    const Vector3 up = Vector3Normalize(Vector3CrossProduct(right, fwd));

    const float dist = fwdLen * 0.35f; // near-ish plane for visualization
    const float halfH = dist * tanf(fovyDeg * DEG2RAD * 0.5f);
    const float halfW = halfH * (float(kScreenW) / float(kScreenH));
    const Vector3 center = Vector3Add(pose.position, Vector3Scale(fwd, dist));

    const Vector3 c0 = Vector3Add(Vector3Add(center, Vector3Scale(right, -halfW)), Vector3Scale(up, -halfH));
    const Vector3 c1 = Vector3Add(Vector3Add(center, Vector3Scale(right,  halfW)), Vector3Scale(up, -halfH));
    const Vector3 c2 = Vector3Add(Vector3Add(center, Vector3Scale(right,  halfW)), Vector3Scale(up,  halfH));
    const Vector3 c3 = Vector3Add(Vector3Add(center, Vector3Scale(right, -halfW)), Vector3Scale(up,  halfH));

    DrawLine3D(pose.position, c0, color);
    DrawLine3D(pose.position, c1, color);
    DrawLine3D(pose.position, c2, color);
    DrawLine3D(pose.position, c3, color);
    DrawLine3D(c0, c1, color);
    DrawLine3D(c1, c2, color);
    DrawLine3D(c2, c3, color);
    DrawLine3D(c3, c0, color);
}

} // namespace

int main() {
    // Target mesh stand-in: caller-owned bounding box (mesh loading is out of scope).
    const BoundingBox bounds = { Vector3{ -1.0f, -0.6f, -1.0f }, Vector3{ 1.0f, 0.6f, 1.0f } };

    OrbitParams params;
    params.count = 64;
    params.fovyDeg = 45.0f;
    params.fitMargin = 1.15f;
    params.elevMinDeg = -75.0f; // skip the exact poles by default
    params.elevMaxDeg = 75.0f;

    bool autoRadius = true;
    std::vector<OrbitPose> poses = OrbitRig::Generate(bounds, params);
    if (poses.empty()) {
        std::fprintf(stderr, "OrbitRigDemo: Generate returned no poses\n");
        return 1;
    }

    int active = 0;

    SetConfigFlags(FLAG_MSAA_4X_HINT | FLAG_VSYNC_HINT);
    InitWindow(kScreenW, kScreenH, "NOSP OrbitRig Demo");
    SetTargetFPS(60);

    Camera3D overview{};
    overview.position = Vector3{ 6.0f, 5.0f, 6.0f };
    overview.target = Vector3{ 0.0f, 0.0f, 0.0f };
    overview.up = Vector3{ 0.0f, 1.0f, 0.0f };
    overview.fovy = 45.0f;
    overview.projection = CAMERA_PERSPECTIVE;

    while (!WindowShouldClose()) {
        if (IsKeyPressed(KEY_RIGHT) || IsKeyPressed(KEY_N)) {
            active = (active + 1) % int(poses.size());
        }
        if (IsKeyPressed(KEY_LEFT) || IsKeyPressed(KEY_P)) {
            active = (active + int(poses.size()) - 1) % int(poses.size());
        }
        if (IsKeyPressed(KEY_R)) {
            autoRadius = !autoRadius;
            params.radius = autoRadius ? 0.0f : 4.0f; // manual override = 4 units
            poses = OrbitRig::Generate(bounds, params);
            if (poses.empty()) return 1;
            if (active >= int(poses.size())) active = 0;
        }

        const OrbitPose& pose = poses[active];

        BeginDrawing();
        ClearBackground(RAYWHITE);

        // Active pose view: every camera faces the mesh center.
        BeginMode3D(pose.camera);
        DrawBoundingBox(bounds, DARKGRAY);
        DrawGrid(20, 1.0f);

        // Pose markers + lines to the center.
        for (size_t i = 0; i < poses.size(); ++i) {
            const bool isActive = (int(i) == active);
            DrawSphereWires(poses[i].position, isActive ? 0.06f : 0.035f, 8, 8,
                            isActive ? RED : SKYBLUE);
            DrawLine3D(poses[i].position, poses[i].target,
                       isActive ? Color{ 255, 120, 0, 180 } : Color{ 180, 180, 180, 60 });
        }
        DrawFrustumEdges(pose, params.fovyDeg, GREEN);
        DrawSphere(pose.target, 0.05f, MAROON);
        EndMode3D();

        // HUD
        DrawRectangle(0, 0, kScreenW, 78, Color{ 0, 0, 0, 160 });
        DrawText("OrbitRig Demo  |  LEFT/RIGHT: cycle pose   R: toggle auto/manual radius   ESC: quit",
                 10, 8, 18, WHITE);
        char hud[256];
        std::snprintf(hud, sizeof(hud),
                      "pose %d / %d   azimuth %.1f deg   elevation %.1f deg   radius %.2f   %s",
                      active + 1, int(poses.size()), double(pose.azimuthDeg),
                      double(pose.elevationDeg), double(pose.radius),
                      autoRadius ? "auto-fit" : "manual");
        DrawText(hud, 10, 36, 18, GOLD);
        DrawText(TextFormat("N=%d  fovy=%.0f  elev=[%.0f, %.0f]", params.count,
                            double(params.fovyDeg), double(params.elevMinDeg),
                            double(params.elevMaxDeg)),
                 10, 56, 16, LIGHTGRAY);

        DrawFPS(kScreenW - 90, 10);
        EndDrawing();
    }

    CloseWindow();
    return 0;
}

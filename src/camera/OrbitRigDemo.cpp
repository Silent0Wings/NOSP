// OrbitRig debug demo: visualizes generated orbit poses around a target box.
//
// Controls:
//   LEFT / RIGHT arrows : cycle the active camera pose
//   N / P               : next / previous pose (aliases)
//   R                   : toggle auto radius (vs manual radius)
//   MOUSE               : drag orbit / wheel zoom
//   ESC                 : quit
//
// Shows: Stanford Bunny 3D model, pose markers (spheres), lines from every
// pose to the center, and the active camera's view with frustum edge lines.
//
// Usage: nosp_orbit_demo [--smoke <frames>]
//   --smoke N  run N frames, then take the clean-exit path (unload model,
//              CloseWindow) and print "SMOKE OK" to stdout.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/spatial/MeshSplitter.hpp"

#include "raylib.h"
#include "raymath.h"
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <random>
#include <vector>

using nosp::camera::OrbitParams;
using nosp::camera::OrbitPose;
using nosp::camera::OrbitRig;
using nosp::spatial::Triangle;

namespace {

constexpr int kScreenW = 1280;
constexpr int kScreenH = 720;
constexpr std::uint32_t kSeed = 20261001u;

std::vector<Triangle> BuildSyntheticScene() {
    constexpr int kPerCluster = 300;
    std::mt19937 rng(kSeed);
    std::uniform_real_distribution<float> jitter(-0.5f, 0.5f);

    const Vector3 centers[2] = { { -1.45f, 0.0f, 0.0f }, { 1.45f, 0.0f, 0.0f } };
    std::vector<Triangle> tris;
    tris.reserve(static_cast<std::size_t>(kPerCluster) * 2);

    for (int cluster = 0; cluster < 2; ++cluster) {
        const Vector3& c = centers[cluster];
        for (int i = 0; i < kPerCluster; ++i) {
            const Vector3 p = { c.x + jitter(rng) * 0.90f,
                                c.y + jitter(rng) * 0.70f,
                                c.z + jitter(rng) * 0.90f };
            Triangle t;
            t.v0 = { p.x + jitter(rng) * 0.34f, p.y + jitter(rng) * 0.34f, p.z + jitter(rng) * 0.34f };
            t.v1 = { p.x + jitter(rng) * 0.34f, p.y + jitter(rng) * 0.34f, p.z + jitter(rng) * 0.34f };
            t.v2 = { p.x + jitter(rng) * 0.34f, p.y + jitter(rng) * 0.34f, p.z + jitter(rng) * 0.34f };
            tris.push_back(t);
        }
    }
    return tris;
}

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
    if (!fp) return BuildSyntheticScene();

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

    if (tris.empty()) return BuildSyntheticScene();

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

int main(int argc, char** argv) {
    int smokeFrames = -1;
    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--smoke") == 0 && i + 1 < argc) {
            const long v = std::strtol(argv[++i], nullptr, 10);
            smokeFrames = (v > 0) ? static_cast<int>(v) : 1;
        }
    }

    const std::vector<Triangle> tris = LoadBunnyOrSyntheticScene();

    BoundingBox bounds = { Vector3{ -1.5f, -1.5f, -1.5f }, Vector3{ 1.5f, 1.5f, 1.5f } };
    if (!tris.empty()) {
        bounds = { tris[0].v0, tris[0].v0 };
        for (const Triangle& t : tris) {
            const Vector3 vs[3] = { t.v0, t.v1, t.v2 };
            for (const Vector3& v : vs) {
                bounds.min.x = std::min(bounds.min.x, v.x);
                bounds.min.y = std::min(bounds.min.y, v.y);
                bounds.min.z = std::min(bounds.min.z, v.z);
                bounds.max.x = std::max(bounds.max.x, v.x);
                bounds.max.y = std::max(bounds.max.y, v.y);
                bounds.max.z = std::max(bounds.max.z, v.z);
            }
        }
    }

    OrbitParams params;
    params.count = 64;
    params.fovyDeg = 45.0f;
    params.fitMargin = 1.15f;
    params.elevMinDeg = -75.0f; // skip the exact poles by default
    params.elevMaxDeg = 75.0f;

    bool autoRadius = true;
    const int relaxedSteps = params.relaxSteps; // library default (annealed repulsion)
    std::vector<OrbitPose> poses = OrbitRig::Generate(bounds, params);
    if (poses.empty()) {
        std::fprintf(stderr, "OrbitRigDemo: Generate returned no poses\n");
        return 1;
    }
    nosp::camera::SamplingStats stats = OrbitRig::ComputeSamplingStats(poses);

    int active = 0;

    SetConfigFlags(FLAG_MSAA_4X_HINT | FLAG_VSYNC_HINT);
    InitWindow(kScreenW, kScreenH, "NOSP OrbitRig Demo");
    SetTargetFPS(60);

    Model bunnyModel = BuildModelFromTriangles(tris);

    int frameIdx = 0;
    while (!WindowShouldClose()) {
        HandleMouseOrbit(poses[active].camera);

        if (IsKeyPressed(KEY_RIGHT) || IsKeyPressed(KEY_N)) {
            active = (active + 1) % int(poses.size());
        }
        if (IsKeyPressed(KEY_LEFT) || IsKeyPressed(KEY_P)) {
            active = (active + int(poses.size()) - 1) % int(poses.size());
        }
        bool regenerate = false;
        if (IsKeyPressed(KEY_UP) || IsKeyPressed(KEY_EQUAL) || IsKeyPressed(KEY_KP_ADD)) {
            params.count = std::min(2048, params.count < 64 ? params.count + 8 : params.count + 32);
            regenerate = true;
        }
        if (IsKeyPressed(KEY_DOWN) || IsKeyPressed(KEY_MINUS) || IsKeyPressed(KEY_KP_SUBTRACT)) {
            params.count = std::max(4, params.count <= 64 ? params.count - 8 : params.count - 32);
            regenerate = true;
        }
        if (IsKeyPressed(KEY_R)) {
            autoRadius = !autoRadius;
            params.radius = autoRadius ? 0.0f : 4.0f; // manual override = 4 units
            regenerate = true;
        }
        if (IsKeyPressed(KEY_X)) {
            // Raw golden-angle spiral vs the annealed-repulsion layout the
            // datagen uses (design_intent.md §2).
            params.relaxSteps = (params.relaxSteps > 0) ? 0 : relaxedSteps;
            regenerate = true;
        }
        if (regenerate) {
            poses = OrbitRig::Generate(bounds, params);
            if (poses.empty()) return 1;
            if (active >= int(poses.size())) active = int(poses.size()) - 1;
            stats = OrbitRig::ComputeSamplingStats(poses);
        }

        const OrbitPose& pose = poses[active];

        BeginDrawing();
        ClearBackground(RAYWHITE);

        // Active pose view: every camera faces the mesh center.
        BeginMode3D(pose.camera);
        DrawModel(bunnyModel, Vector3{ 0, 0, 0 }, 1.0f, Color{ 140, 180, 240, 255 });
        DrawModelWires(bunnyModel, Vector3{ 0, 0, 0 }, 1.0f, Color{ 40, 60, 100, 180 });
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
        DrawRectangle(0, 0, kScreenW, 100, Color{ 0, 0, 0, 160 });
        DrawText("OrbitRig Demo  |  LEFT/RIGHT: pose   UP/DOWN (+/-): count   R: radius   X: raw/relaxed   MOUSE: orbit/zoom",
                 10, 8, 18, WHITE);
        DrawText(TextFormat("layout: %s   min spacing %.2f deg   mean NN %.2f deg   min/mean %.3f",
                            params.relaxSteps > 0 ? TextFormat("relaxed (%d steps)", params.relaxSteps)
                                                  : "raw Fibonacci spiral",
                            stats.minAngularSpacingDeg, stats.meanNearestNeighbourDeg,
                            stats.meanNearestNeighbourDeg > 0.0
                                ? stats.minAngularSpacingDeg / stats.meanNearestNeighbourDeg
                                : 0.0),
                 10, 78, 16, SKYBLUE);
        char hud[256];
        std::snprintf(hud, sizeof(hud),
                      "pose %d / %d   azimuth %.1f deg   elevation %.1f deg   radius %.2f   %s",
                      active + 1, int(poses.size()), double(pose.azimuthDeg),
                      double(pose.elevationDeg), double(pose.radius),
                      autoRadius ? "auto-fit" : "manual");
        DrawText(hud, 10, 36, 18, GOLD);
        DrawText(TextFormat("N=%d (density)  fovy=%.0f  elev=[%.0f, %.0f]", params.count,
                            double(params.fovyDeg), double(params.elevMinDeg),
                            double(params.elevMaxDeg)),
                 10, 56, 16, LIGHTGRAY);

        DrawFPS(kScreenW - 90, 10);
        EndDrawing();

        ++frameIdx;
        if (smokeFrames > 0 && frameIdx >= smokeFrames) break;
    }

    UnloadModel(bunnyModel);
    CloseWindow();

    if (smokeFrames > 0) {
        std::printf("SMOKE OK\n");
        std::fflush(stdout);
    }
    return 0;
}

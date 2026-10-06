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

#include "nosp/render/PartitionGizmoVisualizer.hpp"
#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/SpatialIndex.hpp" // Frustum (header-only)

#include "raylib.h"
#include "raymath.h"

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <random>
#include <vector>

using nosp::render::GizmoConfig;
using nosp::render::PartitionGizmoVisualizer;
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

void DrawSceneGeometry(const std::vector<Triangle>& tris) {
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

    Model bunnyModel = BuildModelFromTriangles(tris);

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
        DrawModel(bunnyModel, Vector3{ 0, 0, 0 }, 1.0f, Color{ 140, 180, 240, 255 });
        DrawModelWires(bunnyModel, Vector3{ 0, 0, 0 }, 1.0f, Color{ 40, 60, 100, 180 });
        vis.Render(cam);
        EndMode3D();

        DrawHud(visible, boxes.size(), showBoxes, showPlanes, showFrustum, showTraj);
        DrawControlsHelp();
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

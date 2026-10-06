// MeshSplitter interactive demo: makes the geometry-classification pipeline
// visible - a movable split plane cuts a deterministic two-cluster triangle
// scene, triangles are colored by side (centroid classification, exactly what
// MeshSplitter::ClassifyTriangles uses), straddling triangles can be shown
// clipped (Sutherland-Hodgman) into their exact pieces, and the child AABBs
// plus SAH surface areas are drawn live.
//
// Controls:
//   1 / 2 / 3    : select split axis X / Y / Z
//   , . or - =   : normalized offset t down/up by 0.02 (t in [0,1])
//   TAB          : toggle straddler clip view (exact polygon clipping)
//   MOUSE        : orbit (drag) / zoom (wheel) - free camera
//   ESC          : quit
//
// Usage: nosp_slice_demo [--smoke <frames>]
//   --smoke N  run N frames, then take the clean-exit path and
//              print "SMOKE OK" to stdout.
//
// Contract notes:
//   * Reclassification (ClassifyTriangles + ComputeStats) runs ONLY on axis/t
//     change, never per frame. The indices / color / straddle buffers are
//     reserved once at startup and reused.
//   * ClipTriangle is called only in clip mode, only for vertex-straddling
//     triangles, and uses stack scratch - zero heap allocation per frame.

#include "nosp/spatial/MeshSplitter.hpp"

#include "raylib.h"
#include "raymath.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <numeric>
#include <random>
#include <vector>

using nosp::spatial::MeshSplitter;
using nosp::spatial::SplitPlane;
using nosp::spatial::SplitReject;
using nosp::spatial::SplitStats;
using nosp::spatial::Triangle;

namespace {

constexpr int kScreenW = 1280;
constexpr int kScreenH = 720;
constexpr std::uint32_t kSceneSeed = 20261003u; // fixed mt19937 seed: no file I/O
constexpr float kStep = 0.02f;                  // t delta per key press

const char* const kAxisName[3] = { "X", "Y", "Z" };

constexpr Color kColLeft   = {  90, 230, 140, 255 }; // centroid h >= 0
constexpr Color kColRight  = { 255, 170,  70, 255 }; // centroid h < 0
constexpr Color kColClip   = { 255,  80, 220, 255 }; // straddler pieces (clip view)
constexpr Color kColPlaneFill  = { 90, 200, 255, 70 };
constexpr Color kColPlaneEdge  = { 120, 225, 255, 235 };
constexpr Color kColChildLeft  = { 90, 230, 140, 255 };
constexpr Color kColChildRight = { 255, 170, 70, 255 };
constexpr Color kColHudBar = { 0, 0, 0, 170 };
constexpr Color kColAxisOn = { 255, 205, 60, 255 };

// --- tiny math helpers (plain C++; no raylib calls in the hot path) --------

float Comp(const Vector3& v, int axis) {
    return (axis == 0) ? v.x : ((axis == 1) ? v.y : v.z);
}

void SetComp(Vector3& v, int axis, float value) {
    if (axis == 0) v.x = value;
    else if (axis == 1) v.y = value;
    else v.z = value;
}

// --- scene & model loader --------------------------------------------------

std::vector<Triangle> BuildSyntheticScene() {
    constexpr int kPerCluster = 300;
    std::mt19937 rng(kSceneSeed);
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

/// Tries to load the canonical Stanford Bunny at external/3d/bunny.obj.txt;
/// centers and scales it, falling back to BuildSyntheticScene if absent.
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

/// True when a triangle has vertices clearly on BOTH sides of the plane
/// (vertex-based straddle test, independent of the centroid classification).
bool IsStraddling(const Triangle& t, const SplitPlane& plane) {
    const float eps = 1e-6f * (1.0f + std::fabs(plane.d));
    const float h0 = plane.SignedDistance(t.v0);
    const float h1 = plane.SignedDistance(t.v1);
    const float h2 = plane.SignedDistance(t.v2);
    const float lo = std::min({ h0, h1, h2 });
    const float hi = std::max({ h0, h1, h2 });
    return lo < -eps && hi > eps;
}

// --- draw layers ------------------------------------------------------------

/// Flat-shaded geometry, colored by centroid side. rlgl back-face culls, so
/// each triangle is emitted in both windings to stay visible while orbiting.
void DrawSceneGeometry(const std::vector<Triangle>& tris,
                       const std::vector<Color>& colors) {
    for (std::size_t i = 0; i < tris.size(); ++i) {
        const Triangle& t = tris[i];
        DrawTriangle3D(t.v0, t.v1, t.v2, colors[i]);
        DrawTriangle3D(t.v0, t.v2, t.v1, colors[i]);
    }
}

/// Semi-transparent candidate plane quad spanning the scene bounds on the
/// chosen axis; both windings so it is visible from either side.
void DrawSplitQuad(const SplitPlane& plane, const BoundingBox& box, int axis) {
    const int u = (axis + 1) % 3;
    const int v = (axis + 2) % 3;

    auto corner = [&](float alongU, float alongV) {
        Vector3 p = { 0.0f, 0.0f, 0.0f };
        SetComp(p, axis, plane.d);
        SetComp(p, u, alongU);
        SetComp(p, v, alongV);
        return p;
    };

    const Vector3 p00 = corner(Comp(box.min, u), Comp(box.min, v));
    const Vector3 p10 = corner(Comp(box.max, u), Comp(box.min, v));
    const Vector3 p11 = corner(Comp(box.max, u), Comp(box.max, v));
    const Vector3 p01 = corner(Comp(box.min, u), Comp(box.max, v));

    DrawTriangle3D(p00, p10, p11, kColPlaneFill);
    DrawTriangle3D(p00, p11, p01, kColPlaneFill);
    DrawTriangle3D(p00, p11, p10, kColPlaneFill);
    DrawTriangle3D(p00, p01, p11, kColPlaneFill);

    DrawLine3D(p00, p10, kColPlaneEdge);
    DrawLine3D(p10, p11, kColPlaneEdge);
    DrawLine3D(p11, p01, kColPlaneEdge);
    DrawLine3D(p01, p00, kColPlaneEdge);
}

/// Sutherland-Hodgman pieces of every straddling triangle, drawn magenta.
void DrawClippedStraddlers(const std::vector<Triangle>& tris,
                           const std::vector<std::uint8_t>& straddle,
                           const SplitPlane& plane) {
    for (std::size_t i = 0; i < tris.size(); ++i) {
        if (!straddle[i]) continue;
        Triangle pieces[3];
        const int n = MeshSplitter::ClipTriangle(tris[i], plane, pieces);
        for (int k = 0; k < n; ++k) {
            DrawTriangle3D(pieces[k].v0, pieces[k].v1, pieces[k].v2, kColClip);
            DrawTriangle3D(pieces[k].v0, pieces[k].v2, pieces[k].v1, kColClip);
        }
    }
}

const char* RejectName(SplitReject r) {
    switch (r) {
        case SplitReject::None:           return "OK";
        case SplitReject::EmptyParent:    return "EmptyParent";
        case SplitReject::LeftEmpty:      return "LeftEmpty";
        case SplitReject::RightEmpty:     return "RightEmpty";
        case SplitReject::LeftTooSmall:   return "LeftTooSmall";
        case SplitReject::RightTooSmall:  return "RightTooSmall";
        default:                          return "?";
    }
}

void DrawHud(int axis, int step, int stepCount, const SplitStats& stats,
             std::uint32_t straddleCount, SplitReject reject, bool clipView) {
    char line[256];
    DrawRectangle(0, 0, kScreenW, 78, kColHudBar);

    const float t = static_cast<float>(step) / static_cast<float>(stepCount);
    std::snprintf(line, sizeof(line),
                  "MeshSplitter Demo  |  axis %s   t = %.2f",
                  kAxisName[axis], static_cast<double>(t));
    DrawText(line, 10, 6, 18, RAYWHITE);

    std::snprintf(line, sizeof(line),
                  "left %u   right %u   straddle %u   |   SA left %.2f  right %.2f  overlap %.3f  |  validate: %s",
                  stats.leftCount, stats.rightCount, straddleCount,
                  static_cast<double>(stats.leftArea), static_cast<double>(stats.rightArea),
                  static_cast<double>(stats.overlapVolume), RejectName(reject));
    DrawText(line, 10, 32, 16, LIGHTGRAY);

    // Axis chips + t slider (preview state only).
    for (int a = 0; a < 3; ++a) {
        const int cx = 10 + a * 34;
        const bool on = (a == axis);
        DrawRectangle(cx, 54, 30, 22, on ? kColAxisOn : Color{ 60, 60, 60, 255 });
        DrawRectangleLines(cx, 54, 30, 22, on ? RAYWHITE : GRAY);
        DrawText(kAxisName[a], cx + 11, 58, 16, on ? BLACK : WHITE);
    }

    constexpr int kBarX = 120;
    constexpr int kBarY = 58;
    constexpr int kBarW = 240;
    constexpr int kBarH = 14;
    const float tNorm = static_cast<float>(step) / static_cast<float>(stepCount);
    DrawRectangle(kBarX, kBarY, kBarW, kBarH, Color{ 50, 50, 50, 255 });
    DrawRectangle(kBarX, kBarY, static_cast<int>(tNorm * static_cast<float>(kBarW)), kBarH, kColAxisOn);
    DrawRectangleLines(kBarX, kBarY, kBarW, kBarH, GRAY);

    std::snprintf(line, sizeof(line), "t = %.2f  (step %d / %d)",
                  static_cast<double>(tNorm), step, stepCount);
    DrawText(line, kBarX + kBarW + 12, 57, 16, RAYWHITE);

    DrawText(clipView ? "clip view ON (straddlers magenta)" : "clip view OFF (TAB)",
             690, 58, 14, clipView ? kColClip : GRAY);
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

void DrawControlsHelp() {
    DrawRectangle(0, kScreenH - 46, 640, 46, Color{ 0, 0, 0, 150 });
    DrawText("1/2/3 axis      , . or - = : t step       TAB: straddler clip view",
             10, kScreenH - 41, 14, RAYWHITE);
    DrawText("mouse drag: orbit      wheel: zoom      ESC: quit",
             10, kScreenH - 21, 14, GOLD);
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
    if (tris.empty()) {
        std::fprintf(stderr, "MeshSplitterDemo: empty scene\n");
        return 1;
    }

    // Scene AABB over every triangle vertex.
    BoundingBox sceneBounds = { tris[0].v0, tris[0].v0 };
    for (const Triangle& t : tris) {
        const Vector3 vs[3] = { t.v0, t.v1, t.v2 };
        for (const Vector3& v : vs) {
            sceneBounds.min.x = std::min(sceneBounds.min.x, v.x);
            sceneBounds.min.y = std::min(sceneBounds.min.y, v.y);
            sceneBounds.min.z = std::min(sceneBounds.min.z, v.z);
            sceneBounds.max.x = std::max(sceneBounds.max.x, v.x);
            sceneBounds.max.y = std::max(sceneBounds.max.y, v.y);
            sceneBounds.max.z = std::max(sceneBounds.max.z, v.z);
        }
    }

    constexpr int kStepCount = 50; // t in [0,1] in 0.02 steps

    // Reused buffers (reserved once; never grow in the loop).
    std::vector<std::uint32_t> indices(tris.size());
    std::vector<Color> triColors(tris.size());
    std::vector<std::uint8_t> straddle(tris.size());

    int axis = 0;
    int step = kStepCount / 2;
    bool clipView = false;
    bool dirty = true; // first classification happens at startup
    int frameIdx = 0;

    SplitPlane plane{};
    SplitStats stats{};
    std::uint32_t straddleCount = 0;

    auto recompute = [&]() {
        const float t = static_cast<float>(step) / static_cast<float>(kStepCount);
        plane = SplitPlane::AxisAligned(axis, sceneBounds, t);

        std::iota(indices.begin(), indices.end(), 0u);
        std::uint32_t leftCount = 0;
        MeshSplitter::ClassifyTriangles(plane, tris, indices, leftCount);
        stats = MeshSplitter::ComputeStats(tris, indices, leftCount);

        // Colors follow the centroid classification exactly; straddlers are
        // flagged separately by the vertex test for the optional clip view.
        straddleCount = 0;
        for (std::size_t i = 0; i < tris.size(); ++i) {
            const bool isLeft = i < static_cast<std::size_t>(leftCount);
            const std::uint32_t triId = indices[i];
            triColors[triId] = isLeft ? kColLeft : kColRight;
            const std::uint8_t strad = IsStraddling(tris[triId], plane) ? 1u : 0u;
            straddle[triId] = strad;
            straddleCount += strad;
        }
    };
    recompute();

    Camera3D cam{};
    cam.position = Vector3{ 5.0f, 4.0f, 5.0f };
    cam.target = Vector3{ 0.0f, 0.0f, 0.0f };
    cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    cam.projection = CAMERA_PERSPECTIVE;

    SetConfigFlags(FLAG_MSAA_4X_HINT | FLAG_VSYNC_HINT);
    InitWindow(kScreenW, kScreenH, "NOSP MeshSplitter Demo");
    SetTargetFPS(60);

    Model bunnyModel = BuildModelFromTriangles(tris);

    while (!WindowShouldClose()) {
        HandleMouseOrbit(cam);

        if (IsKeyPressed(KEY_ONE))   { axis = 0; dirty = true; }
        if (IsKeyPressed(KEY_TWO))   { axis = 1; dirty = true; }
        if (IsKeyPressed(KEY_THREE)) { axis = 2; dirty = true; }

        if (IsKeyPressed(KEY_COMMA) || IsKeyPressed(KEY_MINUS)) {
            if (step > 0) { --step; dirty = true; }
        }
        if (IsKeyPressed(KEY_PERIOD) || IsKeyPressed(KEY_EQUAL)) {
            if (step < kStepCount) { ++step; dirty = true; }
        }
        if (IsKeyPressed(KEY_TAB)) clipView = !clipView;
        if (IsKeyPressed(KEY_ESCAPE)) break;

        if (dirty) {
            recompute();
            dirty = false;
        }

        const SplitReject reject = MeshSplitter::ValidateSplit(stats.leftCount, stats.rightCount);

        BeginDrawing();
        ClearBackground(Color{ 24, 26, 30, 255 });

        BeginMode3D(cam);
        DrawGrid(24, 1.0f);
        DrawSceneGeometry(tris, triColors);
        DrawModelWires(bunnyModel, Vector3{ 0, 0, 0 }, 1.0f, Color{ 40, 60, 100, 180 });
        if (clipView) DrawClippedStraddlers(tris, straddle, plane);
        DrawSplitQuad(plane, sceneBounds, axis);
        DrawBoundingBox(stats.leftBox, kColChildLeft);
        DrawBoundingBox(stats.rightBox, kColChildRight);
        EndMode3D();

        DrawHud(axis, step, kStepCount, stats, straddleCount, reject, clipView);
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

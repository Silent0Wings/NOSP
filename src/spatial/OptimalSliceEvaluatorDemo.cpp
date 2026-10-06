// OptimalSliceEvaluator interactive demo: makes the evaluator's ground-truth
// loop visible - orbital camera poses, the cached frustum ray grid, candidate
// split-plane quads cutting the geometry, and the live cost-curve sweep
// t in [0,1] across X/Y/Z (plan_nosp_evaluator_demo.md sections 3.2 / 3.3).
//
// Controls:
//   LEFT / RIGHT : previous/next orbit pose (triggers exactly ONE re-evaluation)
//   1 / 2 / 3    : select candidate split axis X / Y / Z
//   , . or - =   : t down/up by 0.02 (plane preview only - curves precomputed)
//   SPACE        : jump to bestSplit of the current pose (axis + t)
//   TAB          : toggle the subsampled ray-grid overlay
//   ESC          : quit
//
// Usage: nosp_evaluator_demo [--smoke <frames>]
//   --smoke N  run N frames, then take the clean-exit path and
//              print "SMOKE OK" to stdout.
//
// Contract notes:
//   * EvaluateViewpointWithCachedRays runs ONLY on pose change (and once as a
//     startup warm-up) - never per frame. axis/t changes are pure preview: the
//     costVector of the current pose already covers the full 3 x 51 sweep.
//   * One reused buffer set for the whole session: the ray grid vector is
//     reserved once (L1), the RayHit / uint32 scratch spans are pre-sized once,
//     and the single BuildArena is reserved once before the first evaluation.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/spatial/MeshSplitter.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/SplitConstrainedBuilder.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include "raylib.h"
#include "raymath.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <limits>
#include <numeric>
#include <random>
#include <vector>

using nosp::camera::OrbitParams;
using nosp::camera::OrbitPose;
using nosp::camera::OrbitRig;
using nosp::camera::ViewpointMetricProfiler;
using nosp::spatial::BuildArena;
using nosp::spatial::EvaluationResult;
using nosp::spatial::EvaluatorConfig;
using nosp::spatial::MeshSplitter;
using nosp::spatial::OptimalSliceEvaluator;
using nosp::spatial::RayHit;
using nosp::spatial::SplitPlane;
using nosp::spatial::SplitStats;
using nosp::spatial::Triangle;

namespace {

constexpr int kScreenW = 1280;
constexpr int kScreenH = 720;

constexpr int kPoseCount = 12;                 // orbit poses (plan 3.1)
constexpr float kElevMinDeg = -75.0f;          // skip the exact poles
constexpr float kElevMaxDeg = 75.0f;
constexpr float kFovyDeg = 45.0f;
constexpr float kFitMargin = 1.15f;

constexpr std::uint32_t kGridRes = 64;         // 64 x 64 = 4096 cached rays
constexpr std::uint32_t kStepCount = 50;       // 51 samples per axis, dt = 0.02
constexpr std::uint32_t kSamples = kStepCount + 1;      // 51
constexpr std::size_t kSeriesSize = kSamples;           // points per axis series
constexpr std::size_t kCostVectorSize = 3 * kSamples;   // 153 entries
constexpr int kRaySubsample = 4;               // every 4th row/column = 256 lines
constexpr std::uint32_t kSceneSeed = 20261002u;// fixed mt19937 seed: no file I/O
constexpr float kAspect = static_cast<float>(kScreenW) / static_cast<float>(kScreenH);

const char* const kAxisName[3] = { "X", "Y", "Z" };

// Palette (constexpr aggregates; no raylib state involved).
constexpr Color kColClusterA = { 120, 190, 255, 255 }; // first triangle blob
constexpr Color kColClusterB = { 255, 170, 90, 255 };  // second triangle blob
constexpr Color kColPlaneFill = { 90, 200, 255, 70 };  // semi-transparent quad
constexpr Color kColPlaneEdge = { 120, 225, 255, 235 };
constexpr Color kColChildLeft = { 90, 230, 140, 255 };
constexpr Color kColChildRight = { 255, 170, 70, 255 };
constexpr Color kColRayDim = { 120, 200, 255, 70 };
constexpr Color kColRayHit = { 90, 255, 150, 215 };
constexpr Color kColHudBar = { 0, 0, 0, 170 };
constexpr Color kColBorder = { 95, 95, 95, 255 };
constexpr Color kColAxisOn = { 255, 205, 60, 255 };
constexpr Color kColSeries[3] = {
    { 235, 96, 96, 255 },   // X
    { 96, 230, 120, 255 },  // Y
    { 96, 150, 255, 255 }   // Z
};

// --- tiny math helpers (plain C++; zero raylib function calls) -------------

/// Component access by axis index (0 = X, 1 = Y, 2 = Z).
float Comp(const Vector3& v, int axis) {
    return (axis == 0) ? v.x : ((axis == 1) ? v.y : v.z);
}

/// Component write by axis index.
void SetComp(Vector3& v, int axis, float value) {
    if (axis == 0) v.x = value;
    else if (axis == 1) v.y = value;
    else v.z = value;
}

/// Euclidean distance between two points (no raymath dependency).
float LengthBetween(const Vector3& a, const Vector3& b) {
    const float dx = b.x - a.x;
    const float dy = b.y - a.y;
    const float dz = b.z - a.z;
    return std::sqrt(dx * dx + dy * dy + dz * dz);
}

/// Half diagonal of the bounds: conservative scene radius for ray fan lengths.
float BoundsRadius(const BoundingBox& box) {
    const float dx = box.max.x - box.min.x;
    const float dy = box.max.y - box.min.y;
    const float dz = box.max.z - box.min.z;
    return 0.5f * std::sqrt(dx * dx + dy * dy + dz * dz);
}

/// costVector lookup for the active (axis, t) preview: index = axis * 51 + k.
float ActiveCost(const EvaluationResult& res, int axis, int step) {
    const std::size_t idx = std::size_t(axis) * kSeriesSize + std::size_t(step);
    return (idx < res.costVector.size()) ? res.costVector[idx]
                                         : std::numeric_limits<float>::infinity();
}

// --- scene -----------------------------------------------------------------

/// Deterministic two-cluster triangle soup (~600 triangles): mt19937 with a
/// fixed seed keeps every launch bit-identical and the demo never loads files.
/// The blobs are tight and well separated so candidate planes visibly cut them.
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

// --- draw layers (plan 3.2, in draw order) ---------------------------------

/// Layer 1: flat-shaded cluster geometry. rlgl back-face culls, so every
/// triangle is emitted in both windings to stay visible while orbiting.
void DrawSceneGeometry(const std::vector<Triangle>& tris) {
    for (const Triangle& t : tris) {
        const float cx = (t.v0.x + t.v1.x + t.v2.x) * (1.0f / 3.0f);
        const Color color = (cx < 0.0f) ? kColClusterA : kColClusterB;
        DrawTriangle3D(t.v0, t.v1, t.v2, color);
        DrawTriangle3D(t.v0, t.v2, t.v1, color);
    }
}

/// Layer 2: thin line loop through every pose position; active pose red.
void DrawOrbitPath(const std::vector<OrbitPose>& poses, int active) {
    const Color idleLine = { 170, 170, 170, 110 };
    const Color idleAim = { 180, 180, 180, 50 };
    const Color activeAim = { 255, 120, 120, 170 };
    const std::size_t n = poses.size();

    for (std::size_t i = 0; i < n; ++i) {
        const std::size_t next = (i + 1) % n;
        const bool isActive = (static_cast<int>(i) == active);
        DrawLine3D(poses[i].position, poses[next].position,
                   isActive ? activeAim : idleLine);
        DrawLine3D(poses[i].position, poses[i].target,
                   isActive ? activeAim : idleAim);
        DrawSphereWires(poses[i].position, isActive ? 0.07f : 0.04f, 8, 8,
                        isActive ? RED : SKYBLUE);
    }
}

/// Layer 3: subsampled ray overlay - every kRaySubsample-th row AND column of
/// the 64x64 grid (256 lines total). Misses stay dim; hits get a bright
/// origin->hit segment from the evaluation scratch (RayHit.t < 0 == miss).
void DrawRayOverlay(const std::vector<Ray>& rays,
                    const std::vector<RayHit>& hits,
                    bool hitsValid,
                    float rayLen) {
    for (std::uint32_t j = 0; j < kGridRes; j += static_cast<std::uint32_t>(kRaySubsample)) {
        for (std::uint32_t i = 0; i < kGridRes; i += static_cast<std::uint32_t>(kRaySubsample)) {
            const std::size_t idx = std::size_t(j) * kGridRes + std::size_t(i);
            if (idx >= rays.size()) continue;

            const Ray& ray = rays[idx];
            const Vector3 far1 = { ray.position.x + ray.direction.x * rayLen,
                                   ray.position.y + ray.direction.y * rayLen,
                                   ray.position.z + ray.direction.z * rayLen };
            DrawLine3D(ray.position, far1, kColRayDim);

            if (!hitsValid || idx >= hits.size()) continue;
            const float tHit = hits[idx].t;
            if (tHit < 0.0f || tHit > rayLen) continue;
            const Vector3 hp = { ray.position.x + ray.direction.x * tHit,
                                 ray.position.y + ray.direction.y * tHit,
                                 ray.position.z + ray.direction.z * tHit };
            DrawLine3D(ray.position, hp, kColRayHit);
        }
    }
}

/// Layer 4a: the active candidate plane quad spanning the scene bounds.
/// SplitPlane::AxisAligned puts the plane at min + t * (max - min) along the
/// chosen axis; both windings are drawn so the quad is visible from either side.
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

/// Layer 4b: child bounding boxes of the active plane as wireframes
/// (MeshSplitter::ClassifyTriangles + ComputeStats, recomputed on axis/t only).
void DrawChildBoxes(const SplitStats& stats) {
    DrawBoundingBox(stats.leftBox, kColChildLeft);
    DrawBoundingBox(stats.rightBox, kColChildRight);
}

/// Layer 5: bottom-right screen-space cost-curve overlay. Three 51-point
/// series read straight from costVector (index = axis * 51 + k, t = k / 50);
/// +inf / degenerate entries break the polyline and the finite range is
/// normalized into the plot box. White dot = current (axis, t), gold = bestSplit.
void DrawCostOverlay(const EvaluationResult& res, int axis, int step) {
    constexpr int kPlotW = 420;
    constexpr int kPlotH = 230;
    const int x0 = kScreenW - kPlotW - 14;
    const int y0 = kScreenH - kPlotH - 14;

    DrawRectangle(x0, y0, kPlotW, kPlotH, kColHudBar);
    DrawRectangleLines(x0, y0, kPlotW, kPlotH, kColBorder);
    DrawText("cost sweep  t in [0,1]   (X red  Y green  Z blue)", x0 + 10, y0 + 6, 13, LIGHTGRAY);
    DrawText("white dot = current   gold dot = bestSplit", x0 + 10, y0 + 22, 13, LIGHTGRAY);

    const float px = static_cast<float>(x0 + 34);
    const float py = static_cast<float>(y0 + 42);
    const float pw = static_cast<float>(kPlotW - 48);
    const float ph = static_cast<float>(kPlotH - 42 - 30);

    // Normalize over every finite entry of the 153-element cost vector.
    float lo = std::numeric_limits<float>::infinity();
    float hi = -std::numeric_limits<float>::infinity();
    for (const float value : res.costVector) {
        if (!std::isfinite(value)) continue;
        lo = std::min(lo, value);
        hi = std::max(hi, value);
    }

    char text[256];
    if (!(lo <= hi)) {
        std::snprintf(text, sizeof(text), "no finite candidate costs");
        DrawText(text, x0 + 10, y0 + kPlotH / 2, 16, ORANGE);
        return;
    }

    DrawRectangleLines(static_cast<int>(px), static_cast<int>(py),
                       static_cast<int>(pw), static_cast<int>(ph), kColBorder);
    DrawText("hi", x0 + 8, static_cast<int>(py) - 4, 12, GRAY);
    DrawText("lo", x0 + 8, static_cast<int>(py + ph) - 14, 12, GRAY);

    const float span = hi - lo;
    auto mapY = [&](float value) {
        const float n = (span > 0.0f) ? ((value - lo) / span) : 0.5f;
        return py + ph - n * ph;
    };
    auto mapX = [&](int k) {
        return px + (static_cast<float>(k) / static_cast<float>(kStepCount)) * pw;
    };

    for (int s = 0; s < 3; ++s) {
        bool hasPrev = false;
        float prevX = 0.0f;
        float prevY = 0.0f;
        for (int k = 0; k <= static_cast<int>(kStepCount); ++k) {
            const std::size_t idx = std::size_t(s) * kSeriesSize + std::size_t(k);
            if (idx >= res.costVector.size()) break;
            const float value = res.costVector[idx];
            if (!std::isfinite(value)) { hasPrev = false; continue; } // skip +inf
            const float x = mapX(k);
            const float y = mapY(value);
            if (hasPrev) DrawLineV(Vector2{ prevX, prevY }, Vector2{ x, y }, kColSeries[s]);
            prevX = x;
            prevY = y;
            hasPrev = true;
        }
    }

    const float cur = ActiveCost(res, axis, step);
    if (std::isfinite(cur)) {
        DrawCircleV(Vector2{ mapX(step), mapY(cur) }, 5.0f, RAYWHITE);
    }
    if (std::isfinite(res.bestSplit.cost)) {
        const int bestStep = std::clamp(
            static_cast<int>(std::lround(static_cast<double>(res.bestSplit.offset) *
                                         static_cast<double>(kStepCount))),
            0, static_cast<int>(kStepCount));
        const Vector2 marker = { mapX(bestStep), mapY(res.bestSplit.cost) };
        DrawCircleV(marker, 7.0f, GOLD);
        DrawCircleV(marker, 3.0f, BLACK);
    }

    std::snprintf(text, sizeof(text), "min %.3f   max %.3f   active %.3f   best %.3f",
                  static_cast<double>(lo), static_cast<double>(hi),
                  static_cast<double>(cur), static_cast<double>(res.bestSplit.cost));
    DrawText(text, x0 + 10, y0 + kPlotH - 22, 13, GOLD);
}

/// Layer 6 (top): pose identity, evaluation timing, cost readouts and the
/// axis + t preview sliders. Pure presentation - never evaluates anything.
void DrawHud(const EvaluationResult& res,
             const std::vector<OrbitPose>& poses,
             int active, int axis, int step,
             double evalMs, int evalCount,
             bool showRays, bool hitsValid) {
    char line[256];
    const OrbitPose& pose = poses[static_cast<std::size_t>(active)];

    DrawRectangle(0, 0, kScreenW, 86, kColHudBar);

    std::snprintf(line, sizeof(line),
                  "pose %d / %d    azimuth %.1f deg    elevation %.1f deg    radius %.2f",
                  active + 1, static_cast<int>(poses.size()),
                  static_cast<double>(pose.azimuthDeg),
                  static_cast<double>(pose.elevationDeg),
                  static_cast<double>(pose.radius));
    DrawText(line, 10, 6, 18, RAYWHITE);

    std::snprintf(line, sizeof(line), "eval #%d   %.3f ms   %.0f views/s   rays %d   hits %s",
                  evalCount, evalMs, (evalMs > 0.0) ? (1000.0 / evalMs) : 0.0,
                  static_cast<int>(kGridRes) * static_cast<int>(kGridRes),
                  hitsValid ? "ok" : "n/a");
    DrawText(line, 690, 8, 16, GOLD);

    const float activeCost = ActiveCost(res, axis, step);
    const int bestAxis = std::clamp(res.bestSplit.axis, 0, 2);
    std::snprintf(line, sizeof(line),
                  "active cost %.3f    sahCost %.3f    headroom %.2f %%    nearTie %s    best %s t=%.2f cost %.3f",
                  static_cast<double>(activeCost),
                  static_cast<double>(res.sahCost),
                  static_cast<double>(res.headroomPct),
                  res.nearTie ? "YES" : "no",
                  kAxisName[bestAxis],
                  static_cast<double>(res.bestSplit.offset),
                  static_cast<double>(res.bestSplit.cost));
    DrawText(line, 10, 30, 16, LIGHTGRAY);

    // Axis chips + t slider: preview state only (costVector is precomputed).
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
    const float tNorm = static_cast<float>(step) / static_cast<float>(kStepCount);
    DrawRectangle(kBarX, kBarY, kBarW, kBarH, Color{ 50, 50, 50, 255 });
    DrawRectangle(kBarX, kBarY, static_cast<int>(tNorm * static_cast<float>(kBarW)),
                  kBarH, kColAxisOn);
    DrawRectangleLines(kBarX, kBarY, kBarW, kBarH, GRAY);

    std::snprintf(line, sizeof(line), "t = %.2f  (step %d / %d)",
                  static_cast<double>(tNorm), step, static_cast<int>(kStepCount));
    DrawText(line, kBarX + kBarW + 12, 57, 16, RAYWHITE);

    DrawText(showRays ? "ray overlay ON (256 of 4096)" : "ray overlay OFF (TAB)",
             690, 58, 14, showRays ? kColRayHit : GRAY);
}

/// Layer 6 (bottom): the controls table from plan section 3.3.
void DrawControlsHelp() {
    DrawRectangle(0, kScreenH - 46, 500, 46, Color{ 0, 0, 0, 150 });
    DrawText("LEFT/RIGHT pose    1/2/3 axis    , . or - = : t step",
             10, kScreenH - 41, 14, RAYWHITE);
    DrawText("SPACE jump to best    TAB ray overlay    ESC quit",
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

    // --- Build once (startup): geometry, poses and the shared scratch set ---
    const std::vector<Triangle> tris = LoadBunnyOrSyntheticScene();
    const BoundingBox sceneBounds = OptimalSliceEvaluator::ComputeSceneBounds(tris);
    const float sceneRadius = BoundsRadius(sceneBounds);

    OrbitParams params;
    params.count = kPoseCount;
    params.fovyDeg = kFovyDeg;
    params.fitMargin = kFitMargin;
    params.elevMinDeg = kElevMinDeg;
    params.elevMaxDeg = kElevMaxDeg;

    std::vector<OrbitPose> poses = OrbitRig::Generate(sceneBounds, params);
    if (poses.empty()) {
        std::fprintf(stderr, "OptimalSliceEvaluatorDemo: OrbitRig::Generate returned no poses\n");
        return 1;
    }

    EvaluatorConfig evalCfg;
    evalCfg.stepCount = kStepCount;
    evalCfg.rayGridResolution = kGridRes;
    evalCfg.aspectRatio = kAspect;

    // ONE reused buffer set for the whole session: reserve the 64*64 ray grid
    // once (profiler rule L1 - it resizes but never allocates past capacity),
    // pre-size both scratch spans, and reserve the single BuildArena once.
    std::vector<Ray> rays;
    rays.reserve(static_cast<std::size_t>(kGridRes) * static_cast<std::size_t>(kGridRes));
    std::vector<RayHit> scratchHits(static_cast<std::size_t>(kGridRes) * kGridRes);
    std::vector<std::uint32_t> scratchIndices(tris.size());
    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));

    int active = 0;
    int axis = 0;
    int step = static_cast<int>(kStepCount) / 2; // t = 0.50 preview
    bool showRays = true;

    EvaluationResult result{};
    int evalCount = 0;
    double evalMs = 0.0;
    int frameIdx = 0;

    SetConfigFlags(FLAG_MSAA_4X_HINT | FLAG_VSYNC_HINT);
    InitWindow(kScreenW, kScreenH, "NOSP OptimalSliceEvaluator Demo");
    SetTargetFPS(60);

    Model bunnyModel = BuildModelFromTriangles(tris);

    // Plane preview state: child boxes depend on (axis, t) only - never on the
    // pose - so they are recomputed strictly on axis/t changes, not per frame.
    SplitPlane plane{};
    SplitStats childStats{};
    auto recomputePlane = [&]() {
        const float t = static_cast<float>(step) / static_cast<float>(kStepCount);
        plane = SplitPlane::AxisAligned(axis, sceneBounds, t);
        std::iota(scratchIndices.begin(), scratchIndices.end(), 0u);
        std::uint32_t leftCount = 0;
        MeshSplitter::ClassifyTriangles(plane, tris, scratchIndices, leftCount);
        childStats = MeshSplitter::ComputeStats(tris, scratchIndices, leftCount);
    };
    recomputePlane();

    // Exactly one EvaluateViewpointWithCachedRays per pose change; this lambda
    // is the single call site (startup warm-up + LEFT/RIGHT presses only).
    auto evaluateActivePose = [&]() {
        // L2 ray-cache contract: regenerate the grid into the reused vector.
        ViewpointMetricProfiler::GenerateRayGrid(poses[static_cast<std::size_t>(active)].camera,
                                                 kGridRes, kAspect, rays);
        const auto t0 = std::chrono::steady_clock::now();
        result = OptimalSliceEvaluator::EvaluateViewpointWithCachedRays(
            tris, poses[static_cast<std::size_t>(active)].camera, sceneBounds,
            rays, scratchHits, scratchIndices, arena, evalCfg);
        const auto t1 = std::chrono::steady_clock::now();
        evalMs = std::chrono::duration<double, std::milli>(t1 - t0).count();
        ++evalCount;
    };
    evaluateActivePose(); // startup warm-up so frame 1 already shows numbers

    while (!WindowShouldClose()) {
        HandleMouseOrbit(poses[static_cast<std::size_t>(active)].camera);

        bool poseDirty = false;
        bool planeDirty = false;

        // --- controls (plan section 3.3) -----------------------------------
        if (IsKeyPressed(KEY_RIGHT)) {
            active = (active + 1) % static_cast<int>(poses.size());
            poseDirty = true;
        }
        if (IsKeyPressed(KEY_LEFT)) {
            active = (active + static_cast<int>(poses.size()) - 1) %
                     static_cast<int>(poses.size());
            poseDirty = true;
        }
        if (IsKeyPressed(KEY_ONE))   { axis = 0; planeDirty = true; }
        if (IsKeyPressed(KEY_TWO))   { axis = 1; planeDirty = true; }
        if (IsKeyPressed(KEY_THREE)) { axis = 2; planeDirty = true; }

        // t step 0.02 == one entry of the precomputed 51-sample sweep.
        if (IsKeyPressed(KEY_COMMA) || IsKeyPressed(KEY_MINUS)) {
            if (step > 0) { --step; planeDirty = true; }
        }
        if (IsKeyPressed(KEY_PERIOD) || IsKeyPressed(KEY_EQUAL)) {
            if (step < static_cast<int>(kStepCount)) { ++step; planeDirty = true; }
        }
        if (IsKeyPressed(KEY_SPACE)) { // jump to bestSplit of the current pose
            axis = std::clamp(result.bestSplit.axis, 0, 2);
            step = std::clamp(
                static_cast<int>(std::lround(static_cast<double>(result.bestSplit.offset) *
                                             static_cast<double>(kStepCount))),
                0, static_cast<int>(kStepCount));
            planeDirty = true;
        }
        if (IsKeyPressed(KEY_TAB)) showRays = !showRays;
        if (IsKeyPressed(KEY_ESCAPE)) break;

        if (poseDirty) evaluateActivePose(); // exactly one evaluation per pose change
        if (planeDirty) recomputePlane();    // preview only - NEVER re-evaluates

        const OrbitPose& pose = poses[static_cast<std::size_t>(active)];
        // costVector non-empty implies the evaluator ran its baseline profile,
        // i.e. the RayHit scratch now carries this pose's per-ray hit/miss.
        const bool hitsValid = (result.costVector.size() == kCostVectorSize) && !rays.empty();
        const float rayLen = LengthBetween(pose.position, pose.target) + 2.0f * sceneRadius;

        // --- drawing (plan section 3.2 order) -------------------------------
        BeginDrawing();
        ClearBackground(Color{ 24, 26, 30, 255 });

        BeginMode3D(pose.camera);
        DrawGrid(24, 1.0f);

        // Render solid lit 3D Stanford Bunny model with wireframe overlay
        DrawModel(bunnyModel, Vector3{ 0, 0, 0 }, 1.0f, Color{ 140, 180, 240, 255 });
        DrawModelWires(bunnyModel, Vector3{ 0, 0, 0 }, 1.0f, Color{ 40, 60, 100, 180 });

        DrawOrbitPath(poses, active);       // 2. orbit path (active pose red)
        if (showRays) {                     // 3. subsampled ray overlay
            DrawRayOverlay(rays, scratchHits, hitsValid, rayLen);
        }
        DrawSplitQuad(plane, sceneBounds, axis); // 4. active candidate plane
        DrawChildBoxes(childStats);              //    child bounds wireframes
        EndMode3D();

        DrawCostOverlay(result, axis, step); // 5. 2D cost-curve overlay
        DrawHud(result, poses, active, axis, step, evalMs, evalCount,
                showRays, hitsValid);       // 6. HUD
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

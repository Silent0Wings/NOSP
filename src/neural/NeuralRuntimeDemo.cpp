// NeuralRuntimeDemo: drives the DynamicPartitionController end-to-end
// (camera -> PoseTensorEncoder features -> SplitPredictor -> forced-root
// split-constrained build) against the OptimalSliceEvaluator's SAH ground
// truth. Because no .onnx model is present in assets/neural, the "neural"
// predictor is a deterministic STUB that stands in for the ONNX decode; the
// pipeline it exercises (encode -> predict -> sanitize -> forced-root build)
// is the real controller code path, with the SAH baseline as the fallback.
//
// Controls:
//   LEFT / RIGHT : previous / next orbit pose (one re-evaluation + one refit)
//   TAB          : toggle backend Model1 (stub) vs BaselineSAH
//   ESC          : quit
//
// Usage: NeuralRuntimeDemo [--smoke <frames>]
//   --smoke N  run exactly N frames, then take the clean-teardown path
//              (unload model, CloseWindow) and print the exact marker
//              "SMOKE OK" to stdout.
//
// Contract notes:
//   * EvaluateViewpointWithCachedRays and Refit run ONLY on pose change /
//     backend toggle, never per frame.
//   * The stub predictor instance outlives the controller (borrowed pointer).

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/neural/DynamicPartitionController.hpp"
#include "nosp/neural/PoseTensorEncoder.hpp"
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
#include <numeric>
#include <random>
#include <span>
#include <vector>

using nosp::camera::OrbitParams;
using nosp::camera::OrbitPose;
using nosp::camera::OrbitRig;
using nosp::camera::ViewpointMetricProfiler;
using nosp::neural::DynamicPartitionController;
using nosp::neural::ModelSource;
using nosp::neural::SplitPrediction;
using nosp::neural::SplitPredictor;
using nosp::spatial::BuildArena;
using nosp::spatial::EvaluationResult;
using nosp::spatial::EvaluatorConfig;
using nosp::spatial::OptimalSliceEvaluator;
using nosp::spatial::RayHit;
using nosp::spatial::SplitPlane;
using nosp::spatial::Triangle;

namespace {

constexpr int kScreenW = 1280;
constexpr int kScreenH = 720;
constexpr int kPoseCount = 12;
constexpr float kElevMinDeg = -75.0f;
constexpr float kElevMaxDeg = 75.0f;
constexpr float kFovyDeg = 45.0f;
constexpr float kFitMargin = 1.15f;
constexpr std::uint32_t kGridRes = 64;
constexpr std::uint32_t kStepCount = 50;
constexpr std::uint32_t kSceneSeed = 20261007u;
constexpr float kAspect = static_cast<float>(kScreenW) / static_cast<float>(kScreenH);

const char* const kAxisName[3] = { "X", "Y", "Z" };

constexpr Color kColClusterA = { 120, 190, 255, 255 };
constexpr Color kColClusterB = { 255, 170, 90, 255 };
constexpr Color kColSahFill = { 90, 150, 255, 60 };   // ground-truth SAH plane
constexpr Color kColSahEdge = { 110, 170, 255, 235 };
constexpr Color kColNeuralFill = { 255, 170, 60, 60 }; // stub-predicted plane
constexpr Color kColNeuralEdge = { 255, 200, 90, 235 };
constexpr Color kColHudBar = { 0, 0, 0, 170 };

// --- Stub predictor ---------------------------------------------------------

/// Stand-in for the ONNX decode: derives a deterministic (axis, offset) from
/// the encoded camera features. Keeps its last output for HUD display.
class StubPredictor final : public SplitPredictor {
public:
    int lastAxis = 0;
    float lastOffset = 0.5f;

    bool Predict(std::span<const float> features, SplitPrediction& out) override {
        if (features.size() < 3) return false;
        const float a = features[0];
        const float b = features[1];
        const float c = features[2];
        if (!std::isfinite(a) || !std::isfinite(b) || !std::isfinite(c)) return false;

        const float s = std::fabs(a) + std::fabs(b) + std::fabs(c);
        out.axis = static_cast<int>(std::llround(s * 7.0f)) % 3;       // 0..2
        out.offset = 0.5f + 0.4f * std::sin(a + 2.0f * b + 3.0f * c);  // ~[0.1, 0.9]
        out.valid = true;

        lastAxis = out.axis;
        lastOffset = out.offset;
        return true;
    }

    [[nodiscard]] const char* Name() const noexcept override { return "stub"; }
};

// --- tiny math helpers ------------------------------------------------------

float Comp(const Vector3& v, int axis) {
    return (axis == 0) ? v.x : ((axis == 1) ? v.y : v.z);
}

void SetComp(Vector3& v, int axis, float value) {
    if (axis == 0) v.x = value;
    else if (axis == 1) v.y = value;
    else v.z = value;
}

int PlaneAxis(const SplitPlane& p) {
    if (p.normal.x != 0.0f) return 0;
    if (p.normal.y != 0.0f) return 1;
    return 2;
}

float BoundsRadius(const BoundingBox& box) {
    const float dx = box.max.x - box.min.x;
    const float dy = box.max.y - box.min.y;
    const float dz = box.max.z - box.min.z;
    return 0.5f * std::sqrt(dx * dx + dy * dy + dz * dz);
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

// --- draw layers ------------------------------------------------------------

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

void DrawOrbitPath(const std::vector<OrbitPose>& poses, int active) {
    const Color idle = { 170, 170, 170, 110 };
    const Color activeC = { 255, 120, 120, 170 };
    const std::size_t n = poses.size();
    for (std::size_t i = 0; i < n; ++i) {
        const std::size_t next = (i + 1) % n;
        const bool isActive = (static_cast<int>(i) == active);
        DrawLine3D(poses[i].position, poses[next].position, isActive ? activeC : idle);
        DrawSphereWires(poses[i].position, isActive ? 0.07f : 0.04f, 8, 8,
                        isActive ? RED : SKYBLUE);
    }
}

/// Semi-transparent plane quad spanning the scene bounds, from a SplitPlane.
void DrawPlaneQuad(const SplitPlane& plane, const BoundingBox& box,
                   Color fill, Color edge) {
    const int axis = PlaneAxis(plane);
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

    DrawTriangle3D(p00, p10, p11, fill);
    DrawTriangle3D(p00, p11, p01, fill);
    DrawTriangle3D(p00, p11, p10, fill);
    DrawTriangle3D(p00, p01, p11, fill);

    DrawLine3D(p00, p10, edge);
    DrawLine3D(p10, p11, edge);
    DrawLine3D(p11, p01, edge);
    DrawLine3D(p01, p00, edge);
}

void DrawHud(const std::vector<OrbitPose>& poses, int active,
             const EvaluationResult& res, const StubPredictor& stub,
             const DynamicPartitionController& ctrl, bool neuralMode,
             double evalMs, int evalCount) {
    char line[256];
    DrawRectangle(0, 0, kScreenW, 96, kColHudBar);
    const OrbitPose& pose = poses[static_cast<std::size_t>(active)];

    std::snprintf(line, sizeof(line),
                  "pose %d / %d   azimuth %.1f deg   elevation %.1f deg   backend: %s",
                  active + 1, static_cast<int>(poses.size()),
                  static_cast<double>(pose.azimuthDeg),
                  static_cast<double>(pose.elevationDeg),
                  neuralMode ? "Model1 (STUB)" : "BaselineSAH");
    DrawText(line, 10, 6, 18, RAYWHITE);

    std::snprintf(line, sizeof(line),
                  "SAH ground truth: %s t=%.2f cost %.3f   headroom %.2f %%   |   neural (stub): %s t=%.2f",
                  res.bestSplit.valid ? kAxisName[std::clamp(res.bestSplit.axis, 0, 2)] : "?",
                  static_cast<double>(res.bestSplit.offset),
                  static_cast<double>(res.bestSplit.cost),
                  static_cast<double>(res.headroomPct),
                  kAxisName[std::clamp(stub.lastAxis, 0, 2)],
                  static_cast<double>(stub.lastOffset));
    DrawText(line, 10, 32, 16, LIGHTGRAY);

    const auto s = ctrl.Stats();
    std::snprintf(line, sizeof(line),
                  "eval #%d %.3f ms   |   refits %llu  neural %llu  sahFallback %llu  clamp %llu  infer %.3f ms",
                  evalCount, evalMs,
                  static_cast<unsigned long long>(s.refitCount),
                  static_cast<unsigned long long>(s.neuralRefitCount),
                  static_cast<unsigned long long>(s.sahFallbackCount),
                  static_cast<unsigned long long>(s.clampCount),
                  static_cast<double>(s.lastInferenceLatencyMs));
    DrawText(line, 10, 56, 16, LIGHTGRAY);

    const char* err = ctrl.LastError();
    if (err != nullptr && err[0] != '\0') {
        DrawText(err, 10, 78, 14, RED);
    }
}

void DrawControlsHelp() {
    DrawRectangle(0, kScreenH - 46, 640, 46, Color{ 0, 0, 0, 150 });
    DrawText("LEFT/RIGHT: pose      TAB: Model1 (stub) <-> BaselineSAH      ESC: quit",
             10, kScreenH - 41, 14, RAYWHITE);
    DrawText("blue = SAH ground-truth plane      orange = neural predicted plane",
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
        std::fprintf(stderr, "NeuralRuntimeDemo: OrbitRig::Generate returned no poses\n");
        return 1;
    }

    // --- evaluator (SAH ground truth) scratch -------------------------------
    EvaluatorConfig evalCfg;
    evalCfg.stepCount = kStepCount;
    evalCfg.rayGridResolution = kGridRes;
    evalCfg.aspectRatio = kAspect;

    std::vector<Ray> rays;
    rays.reserve(static_cast<std::size_t>(kGridRes) * kGridRes);
    std::vector<RayHit> scratchHits(static_cast<std::size_t>(kGridRes) * kGridRes);
    std::vector<std::uint32_t> scratchIndices(tris.size());
    BuildArena arena;
    arena.Reserve(static_cast<std::uint32_t>(tris.size()));

    // --- controller (stub predictor) ----------------------------------------
    DynamicPartitionController::Config cfg;
    cfg.bounds.center = { (sceneBounds.min.x + sceneBounds.max.x) * 0.5f,
                          (sceneBounds.min.y + sceneBounds.max.y) * 0.5f,
                          (sceneBounds.min.z + sceneBounds.max.z) * 0.5f };
    cfg.bounds.radius = (sceneRadius > 0.0f) ? sceneRadius : 1.0f;

    StubPredictor stub;
    DynamicPartitionController ctrl(cfg);
    ctrl.SetPredictor(&stub); // default source is Model1, so this installs into Model1

    int active = 0;
    bool neuralMode = true;

    EvaluationResult result{};
    int evalCount = 0;
    double evalMs = 0.0;

    SetConfigFlags(FLAG_MSAA_4X_HINT | FLAG_VSYNC_HINT);
    InitWindow(kScreenW, kScreenH, "NOSP NeuralRuntime Demo");
    SetTargetFPS(60);

    Model bunnyModel = BuildModelFromTriangles(tris);

    auto evaluateActivePose = [&]() {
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

    auto refitActivePose = [&]() {
        ctrl.Refit(std::span<const Triangle>(tris), poses[static_cast<std::size_t>(active)].camera);
    };

    evaluateActivePose(); // startup warm-up
    refitActivePose();

    int frameIdx = 0;
    while (!WindowShouldClose()) {
        HandleMouseOrbit(poses[static_cast<std::size_t>(active)].camera);
        bool dirty = false;

        if (IsKeyPressed(KEY_RIGHT)) {
            active = (active + 1) % static_cast<int>(poses.size());
            dirty = true;
        }
        if (IsKeyPressed(KEY_LEFT)) {
            active = (active + static_cast<int>(poses.size()) - 1) %
                     static_cast<int>(poses.size());
            dirty = true;
        }
        if (IsKeyPressed(KEY_TAB)) {
            neuralMode = !neuralMode;
            ctrl.SetModelSource(neuralMode ? ModelSource::Model1 : ModelSource::BaselineSAH);
            dirty = true;
        }
        if (IsKeyPressed(KEY_ESCAPE)) break;

        if (dirty) {
            evaluateActivePose();
            refitActivePose();
        }

        const OrbitPose& pose = poses[static_cast<std::size_t>(active)];

        BeginDrawing();
        ClearBackground(Color{ 24, 26, 30, 255 });

        BeginMode3D(pose.camera);
        DrawGrid(24, 1.0f);

        // Render solid lit 3D Stanford Bunny model with wireframe overlay
        DrawModel(bunnyModel, Vector3{ 0, 0, 0 }, 1.0f, Color{ 140, 180, 240, 255 });
        DrawModelWires(bunnyModel, Vector3{ 0, 0, 0 }, 1.0f, Color{ 40, 60, 100, 180 });

        DrawOrbitPath(poses, active);

        if (result.bestSplit.valid) {
            const SplitPlane sahPlane = SplitPlane::AxisAligned(
                result.bestSplit.axis, sceneBounds, result.bestSplit.offset);
            DrawPlaneQuad(sahPlane, sceneBounds, kColSahFill, kColSahEdge);
        }
        if (neuralMode) {
            const SplitPlane neuralPlane = ctrl.LastSplit();
            DrawPlaneQuad(neuralPlane, sceneBounds, kColNeuralFill, kColNeuralEdge);
            const auto childBounds = ctrl.ChildBounds();
            if (childBounds.size() == 2) {
                DrawBoundingBox(childBounds[0], Color{ 90, 230, 140, 255 });
                DrawBoundingBox(childBounds[1], Color{ 255, 170, 70, 255 });
            }
        }
        EndMode3D();

        DrawHud(poses, active, result, stub, ctrl, neuralMode, evalMs, evalCount);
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

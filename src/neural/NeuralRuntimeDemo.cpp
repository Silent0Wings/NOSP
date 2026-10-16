// NeuralRuntimeDemo: drives the DynamicPartitionController end-to-end with the
// REAL Model 1 ONNX (`--model`, the runtime-inference-replay-runner
// `demo-migration`; no stub): camera -> encoder (Pose7 from the model's stamps)
// -> ONNX -> forced-root split-constrained build, through the runtime gating
// order (refit gate -> PredictionCache -> inference -> SplitStabilizer ->
// rebuild) on EVERY frame, mouse orbit included. Without `--model` it runs the
// labelled SAH-only baseline. The scene is the canonical bunny in the dataset's
// own coordinates, so a model's stamped normalization applies.
//
// Controls:
//   LEFT / RIGHT : previous / next orbit pose (re-evaluates the SAH ground truth)
//   mouse drag   : orbit (the refit gate decides whether to re-infer / rebuild)
//   TAB          : toggle backend Model1 vs BaselineSAH (with a model)
//   ESC          : quit
//
// Usage: NeuralRuntimeDemo [--model M.onnx] [--smoke <frames>]
//   --smoke N  run exactly N frames, then take the clean-teardown path
//              (unload model, CloseWindow) and print the exact marker
//              "SMOKE OK" to stdout.
// Exit codes: 0 ok, 2 model missing / not loadable / bad stamps, 4 unbound model.
//
// Contract notes:
//   * EvaluateViewpointWithCachedRays (the 172-candidate ground truth) runs ONLY
//     on pose change; Refit runs whenever ShouldRefit says so.

#include "nosp/render/MeshAsset.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/neural/DynamicPartitionController.hpp"
#include "nosp/neural/PoseTensorEncoder.hpp"
#include "nosp/neural/PredictionCache.hpp"
#include "nosp/neural/RuntimeReplay.hpp"
#include "nosp/neural/SplitStabilizer.hpp"
#include "nosp/render/example/SceneDraw.hpp"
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
using nosp::render::ModelHandle;
using nosp::render::example::BuildTriangleModel;
using nosp::render::example::DrawPlaneQuad;
using nosp::render::example::HandleMouseOrbit;
using nosp::render::example::ToBox3;
using nosp::render::example::ToPlane3;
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
constexpr Color kColNeuralFill = { 255, 170, 60, 60 }; // model-predicted plane
constexpr Color kColNeuralEdge = { 255, 200, 90, 235 };
constexpr Color kColHudBar = { 0, 0, 0, 170 };

/// Runtime counters accumulated from the controller's per-Refit telemetry.
struct RuntimeCounters {
    unsigned long long frames = 0, gateOpen = 0, inferences = 0, cacheHits = 0, rebuilds = 0, suppressed = 0;
};

// --- tiny math helpers ------------------------------------------------------

float BoundsRadius(const BoundingBox& box) {
    const float dx = box.max.x - box.min.x;
    const float dy = box.max.y - box.min.y;
    const float dz = box.max.z - box.min.z;
    return 0.5f * std::sqrt(dx * dx + dy * dy + dz * dz);
}

// --- draw layers ------------------------------------------------------------

void DrawOrbitPath(const std::vector<OrbitPose>& poses, int active, float scale) {
    const Color idle = { 170, 170, 170, 110 };
    const Color activeC = { 255, 120, 120, 170 };
    const std::size_t n = poses.size();
    for (std::size_t i = 0; i < n; ++i) {
        const std::size_t next = (i + 1) % n;
        const bool isActive = (static_cast<int>(i) == active);
        DrawLine3D(poses[i].position, poses[next].position, isActive ? activeC : idle);
        DrawSphereWires(poses[i].position, (isActive ? 0.07f : 0.04f) * scale, 8, 8,
                        isActive ? RED : SKYBLUE);
    }
}

void DrawHud(const std::vector<OrbitPose>& poses, int active,
             const EvaluationResult& res, const RuntimeCounters& rc, const char* backendName,
             const DynamicPartitionController& ctrl, bool neuralMode,
             double evalMs, int evalCount, bool frozen) {
    char line[256];
    DrawRectangle(0, 0, kScreenW, 96, kColHudBar);
    const OrbitPose& pose = poses[static_cast<std::size_t>(active)];

    std::snprintf(line, sizeof(line),
                  "pose %d / %d   azimuth %.1f deg   elevation %.1f deg   backend: %s",
                  active + 1, static_cast<int>(poses.size()),
                  static_cast<double>(pose.azimuthDeg),
                  static_cast<double>(pose.elevationDeg),
                  neuralMode ? backendName : "BaselineSAH");
    DrawText(line, 10, 6, 18, RAYWHITE);

    const SplitPlane neural = ctrl.LastSplit();
    const int nAxis = (std::fabs(neural.normal.x) >= std::fabs(neural.normal.y) &&
                       std::fabs(neural.normal.x) >= std::fabs(neural.normal.z)) ? 0
                      : (std::fabs(neural.normal.y) >= std::fabs(neural.normal.z) ? 1 : 2);
    std::snprintf(line, sizeof(line),
                  "SAH ground truth: %s t=%.2f cost %.3f   headroom %.2f %%   |   model split: %s   "
                  "frames %llu  gate %llu  infer %llu  cache %llu  rebuild %llu  held %llu",
                  res.bestSplit.valid ? kAxisName[std::clamp(res.bestSplit.axis, 0, 2)] : "?",
                  static_cast<double>(res.bestSplit.offset),
                  static_cast<double>(res.bestSplit.cost),
                  static_cast<double>(res.headroomPct),
                  ctrl.Stats().neuralRefitCount > 0 ? kAxisName[nAxis] : "-", rc.frames, rc.gateOpen,
                  rc.inferences, rc.cacheHits, rc.rebuilds, rc.suppressed);
    DrawText(line, 10, 32, 16, LIGHTGRAY);

    const auto s = ctrl.Stats();
    const double inferMs = frozen ? 0.0 : static_cast<double>(s.lastInferenceLatencyMs);
    std::snprintf(line, sizeof(line),
                  "eval #%d %.3f ms   |   refits %llu  neural %llu  sahFallback %llu  clamp %llu  infer %.3f ms",
                  evalCount, evalMs,
                  static_cast<unsigned long long>(s.refitCount),
                  static_cast<unsigned long long>(s.neuralRefitCount),
                  static_cast<unsigned long long>(s.sahFallbackCount),
                  static_cast<unsigned long long>(s.clampCount),
                  inferMs);
    DrawText(line, 10, 56, 16, LIGHTGRAY);

    const char* err = ctrl.LastError();
    if (err != nullptr && err[0] != '\0') {
        DrawText(err, 10, 78, 14, RED);
    }
}

void DrawControlsHelp() {
    DrawRectangle(0, kScreenH - 46, 640, 46, Color{ 0, 0, 0, 150 });
    DrawText("LEFT/RIGHT: pose   mouse: orbit   TAB: Model1 <-> BaselineSAH   ESC: quit",
             10, kScreenH - 41, 14, RAYWHITE);
    DrawText("blue = SAH ground-truth plane      orange = neural predicted plane",
             10, kScreenH - 21, 14, GOLD);
}

} // namespace

int main(int argc, char** argv) {
    int smokeFrames = -1;
    const char* smokeShotPath = nullptr;
    const char* modelPath = nullptr;
    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--model") == 0 && i + 1 < argc) {
            modelPath = argv[++i];
        } else if (std::strcmp(argv[i], "--smoke") == 0 && i + 1 < argc) {
            const long v = std::strtol(argv[++i], nullptr, 10);
            smokeFrames = (v > 0) ? static_cast<int>(v) : 1;
        } else if (std::strcmp(argv[i], "--smoke-shot") == 0 && i + 1 < argc) {
            smokeShotPath = argv[++i];
        }
    }

    // The bunny in the DATASET's coordinates (not the normalized demo copy): a
    // model's stamped pose normalization was fitted there.
    const nosp::render::MeshLoadResult bunny = nosp::render::LoadBunnyMesh();
    const std::vector<Triangle> tris = bunny.ok ? bunny.mesh.triangles : std::vector<Triangle>{};
    if (tris.empty()) {
        // No synthetic fallback (audit_20261006-182259 W4): a missing
        // canonical mesh is an error, never different geometry.
        std::fprintf(stderr, "NeuralRuntimeDemo: canonical bunny unavailable\n");
        return 2;
    }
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

    // --- controller: the real model, or the labelled SAH-only baseline -------
    DynamicPartitionController::Config cfg;
    cfg.bounds.center = { (sceneBounds.min.x + sceneBounds.max.x) * 0.5f,
                          (sceneBounds.min.y + sceneBounds.max.y) * 0.5f,
                          (sceneBounds.min.z + sceneBounds.max.z) * 0.5f };
    cfg.bounds.radius = (sceneRadius > 0.0f) ? sceneRadius : 1.0f;
    char backendName[160] = "BaselineSAH (no --model)";
    if (modelPath != nullptr) {
        const nosp::neural::Model1Setup setup = nosp::neural::ConfigureModel1(modelPath, cfg);
        if (setup.exitCode != 0) {
            std::fprintf(stderr, "NeuralRuntimeDemo: %s\n", setup.error.c_str());
            return setup.exitCode;
        }
        std::snprintf(backendName, sizeof(backendName), "Model1 (%s)", setup.encoder.c_str());
    }
    DynamicPartitionController ctrl(cfg);
    const bool haveModel = modelPath != nullptr;
    if (haveModel && !ctrl.HasModel1Predictor()) {
        std::fprintf(stderr, "NeuralRuntimeDemo: model '%s' could not be loaded (contract or width mismatch, or "
                             "no ONNX Runtime); no fallback predictor\n", modelPath);
        return 2;
    }
    if (!haveModel) ctrl.SetModelSource(ModelSource::BaselineSAH);
    nosp::neural::PredictionCache cache;
    nosp::neural::SplitStabilizer stabilizer;
    ctrl.SetPredictionCache(&cache);
    ctrl.SetStabilizer(&stabilizer);
    RuntimeCounters counters;

    int active = 0;
    bool neuralMode = haveModel;

    EvaluationResult result{};
    int evalCount = 0;
    double evalMs = 0.0;

    SetConfigFlags(FLAG_MSAA_4X_HINT | FLAG_VSYNC_HINT);
    InitWindow(kScreenW, kScreenH, "NOSP NeuralRuntime Demo");
    SetTargetFPS(60);

    ModelHandle bunnyModel = BuildTriangleModel(tris, WHITE);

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

    // The runtime cadence: every frame asks the refit gate; only an open gate
    // reaches the cache / inference / stabilizer / rebuild chain.
    auto runtimeFrame = [&](const Camera3D& camera) {
        ctrl.AdvanceFrame();
        ctrl.SetFrameTimeSec(GetTime());
        ++counters.frames;
        if (!ctrl.ShouldRefit(camera)) return;
        ++counters.gateOpen;
        ctrl.Refit(std::span<const Triangle>(tris), camera);
        const auto& t = ctrl.LastFrameTelemetry();
        counters.inferences += t.inferenceRan;
        counters.cacheHits += t.cacheHit;
        counters.rebuilds += t.rebuildRan;
        counters.suppressed += !t.stabilizerAccepted;
    };

    evaluateActivePose(); // startup warm-up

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
        if (IsKeyPressed(KEY_TAB) && haveModel) {
            neuralMode = !neuralMode;
            ctrl.SetModelSource(neuralMode ? ModelSource::Model1 : ModelSource::BaselineSAH);
            ctrl.InvalidateRefit(); // a backend switch must rebuild
        }
        if (IsKeyPressed(KEY_ESCAPE)) break;

        if (dirty) evaluateActivePose();
        runtimeFrame(poses[static_cast<std::size_t>(active)].camera);

        const OrbitPose& pose = poses[static_cast<std::size_t>(active)];

        BeginDrawing();
        ClearBackground(Color{ 24, 26, 30, 255 });

        BeginMode3D(pose.camera);
        DrawGrid(24, std::max(sceneRadius, 1e-3f) * 0.5f);

        // Render solid lit 3D Stanford Bunny model with wireframe overlay
        DrawModel(bunnyModel.Get(), Vector3{ 0, 0, 0 }, 1.0f, Color{ 140, 180, 240, 255 });
        DrawModelWires(bunnyModel.Get(), Vector3{ 0, 0, 0 }, 1.0f, Color{ 40, 60, 100, 180 });

        DrawOrbitPath(poses, active, std::max(sceneRadius, 1e-3f));

        if (result.bestSplit.valid) {
            const SplitPlane sahPlane = SplitPlane::AxisAligned(
                result.bestSplit.axis, sceneBounds, result.bestSplit.offset);
            DrawPlaneQuad(ToPlane3(sahPlane), ToBox3(sceneBounds), kColSahFill, kColSahEdge);
        }
        if (neuralMode) {
            const SplitPlane neuralPlane = ctrl.LastSplit();
            DrawPlaneQuad(ToPlane3(neuralPlane), ToBox3(sceneBounds), kColNeuralFill, kColNeuralEdge);
            const auto childBounds = ctrl.ChildBounds();
            if (childBounds.size() == 2) {
                DrawBoundingBox(childBounds[0], Color{ 90, 230, 140, 255 });
                DrawBoundingBox(childBounds[1], Color{ 255, 170, 70, 255 });
            }
        }
        EndMode3D();

        DrawHud(poses, active, result, counters, backendName, ctrl, neuralMode,
                (smokeShotPath != nullptr) ? 0.0 : evalMs, evalCount,
                smokeShotPath != nullptr);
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
        std::printf("runtime: backend %s, frames %llu, gate %llu, inferences %llu, cache hits %llu, rebuilds %llu, "
                    "neural refits %llu\n",
                    backendName, counters.frames, counters.gateOpen, counters.inferences, counters.cacheHits,
                    counters.rebuilds, static_cast<unsigned long long>(ctrl.Stats().neuralRefitCount));
        std::printf("SMOKE OK\n");
        std::fflush(stdout);
    }
    return 0;
}

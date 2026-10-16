// OrbitRig debug demo: visualizes generated orbit poses around a target box.
//
// Controls:
//   LEFT / RIGHT arrows : cycle the active camera pose
//   N / P               : next / previous pose (aliases)
//   R                   : toggle auto radius (vs manual radius)
//   T                   : cycle layout: scatter -> great circle (30 deg) -> helix
//                         (OrbitTrajectory; P was taken by previous-pose)
//   MOUSE               : drag orbit / wheel zoom
//   ESC                 : quit
//
// Shows: Stanford Bunny 3D model, pose markers (spheres), lines from every
// pose to the center, and the active camera's view with frustum edge lines.
//
// Usage: nosp_orbit_demo [--smoke <frames>] [--path scatter|great_circle|helix]
//   --smoke N  run N frames, then take the clean-exit path (unload model,
//              CloseWindow) and print "SMOKE OK" to stdout.

#include "nosp/render/MeshAsset.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/OrbitTrajectory.hpp"
#include "nosp/render/example/SceneDraw.hpp"
#include "nosp/spatial/MeshSplitter.hpp"

#include "raylib.h"
#include "raymath.h"
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <random>
#include <vector>

using nosp::camera::OrbitParams;
using nosp::camera::OrbitPose;
using nosp::camera::OrbitRig;
using nosp::render::ModelHandle;
using nosp::render::example::BuildTriangleModel;
using nosp::render::example::DrawFrustumWireframe;
using nosp::render::example::HandleMouseOrbit;
using nosp::spatial::Triangle;

namespace {

constexpr int kScreenW = 1280;
constexpr int kScreenH = 720;
constexpr std::uint32_t kSeed = 20261001u;

} // namespace

int main(int argc, char** argv) {
    int smokeFrames = -1;
    const char* smokeShotPath = nullptr;
    int pathMode = 0; // 0 scatter (OrbitRig), 1 great circle, 2 helix (OrbitTrajectory)
    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--smoke") == 0 && i + 1 < argc) {
            const long v = std::strtol(argv[++i], nullptr, 10);
            smokeFrames = (v > 0) ? static_cast<int>(v) : 1;
        } else if (std::strcmp(argv[i], "--smoke-shot") == 0 && i + 1 < argc) {
            smokeShotPath = argv[++i];
        } else if (std::strcmp(argv[i], "--path") == 0 && i + 1 < argc) {
            const char* v = argv[++i];
            if (std::strcmp(v, "great_circle") == 0) pathMode = 1;
            else if (std::strcmp(v, "helix") == 0) pathMode = 2;
            else if (std::strcmp(v, "scatter") == 0) pathMode = 0;
            else {
                std::fprintf(stderr, "OrbitRigDemo: unknown --path '%s'\n", v);
                return 3;
            }
        }
    }

    const std::vector<Triangle> tris = nosp::render::LoadDemoBunnyNormalized();
    if (tris.empty()) {
        // No synthetic fallback (audit_20261006-182259 W4): a missing
        // canonical mesh is an error, never different geometry.
        std::fprintf(stderr, "OrbitRigDemo: canonical bunny unavailable\n");
        return 2;
    }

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
    // One generator for every layout, so the count/radius keys apply to paths too.
    auto generate = [&]() -> std::vector<OrbitPose> {
        if (pathMode == 1) {
            nosp::camera::GreatCircleParams g;
            g.count = params.count;
            g.inclinationDeg = 30.0f;
            g.radius = params.radius;
            g.fovyDeg = params.fovyDeg;
            g.fitMargin = params.fitMargin;
            return nosp::camera::OrbitTrajectory::GreatCircle(bounds, g);
        }
        if (pathMode == 2) {
            nosp::camera::HelixParams h;
            h.count = params.count;
            h.turns = 4.0f;
            h.bandDeg = 75.0f;
            h.radius = params.radius;
            h.fovyDeg = params.fovyDeg;
            h.fitMargin = params.fitMargin;
            return nosp::camera::OrbitTrajectory::Helix(bounds, h);
        }
        return OrbitRig::Generate(bounds, params);
    };
    std::vector<OrbitPose> poses = generate();
    if (poses.empty()) {
        std::fprintf(stderr, "OrbitRigDemo: Generate returned no poses\n");
        return 1;
    }
    nosp::camera::SamplingStats stats = OrbitRig::ComputeSamplingStats(poses);

    int active = 0;

    SetConfigFlags(FLAG_MSAA_4X_HINT | FLAG_VSYNC_HINT);
    InitWindow(kScreenW, kScreenH, "NOSP OrbitRig Demo");
    SetTargetFPS(60);

    ModelHandle bunnyModel = BuildTriangleModel(tris, WHITE);

    int frameIdx = 0;
    bool failed = false; // set in-loop; the exit code is decided AFTER teardown.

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
        if (IsKeyPressed(KEY_T)) {
            pathMode = (pathMode + 1) % 3;
            regenerate = true;
        }
        if (IsKeyPressed(KEY_X)) {
            // Raw golden-angle spiral vs the annealed-repulsion layout the
            // datagen uses (design_intent.md §2).
            params.relaxSteps = (params.relaxSteps > 0) ? 0 : relaxedSteps;
            regenerate = true;
        }
        if (regenerate) {
            poses = generate();
            if (poses.empty()) {
                // Never return from inside the windowed region: flag the
                // failure and break so UnloadModel/CloseWindow still run.
                failed = true;
                break;
            }
            if (active >= int(poses.size())) active = int(poses.size()) - 1;
            stats = OrbitRig::ComputeSamplingStats(poses);
        }

        const OrbitPose& pose = poses[active];

        BeginDrawing();
        ClearBackground(RAYWHITE);

        // Active pose view: every camera faces the mesh center.
        BeginMode3D(pose.camera);
        DrawModel(bunnyModel.Get(), Vector3{ 0, 0, 0 }, 1.0f, Color{ 140, 180, 240, 255 });
        DrawModelWires(bunnyModel.Get(), Vector3{ 0, 0, 0 }, 1.0f, Color{ 40, 60, 100, 180 });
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
        // Path layouts: the ordered polyline through consecutive poses (closed
        // for the great circle). Drawn from the pose vector itself, so nothing
        // is allocated per frame.
        if (pathMode != 0) {
            for (size_t i = 1; i < poses.size(); ++i) {
                DrawLine3D(poses[i - 1].position, poses[i].position, Color{ 220, 40, 160, 255 });
            }
            if (pathMode == 1 && poses.size() > 2) {
                DrawLine3D(poses.back().position, poses.front().position, Color{ 220, 40, 160, 255 });
            }
        }
        DrawFrustumWireframe(pose, params.fovyDeg,
                             static_cast<float>(kScreenW) / static_cast<float>(kScreenH),
                             0.35f, GREEN);
        DrawSphere(pose.target, 0.05f, MAROON);
        EndMode3D();

        // HUD
        DrawRectangle(0, 0, kScreenW, 100, Color{ 0, 0, 0, 160 });
        DrawText("OrbitRig Demo  |  LEFT/RIGHT: pose   +/-: count   R: radius   X: raw/relaxed   T: layout   MOUSE",
                 10, 8, 18, WHITE);
        DrawText(TextFormat("layout: %s   min spacing %.2f deg   mean NN %.2f deg   min/mean %.3f",
                            pathMode == 1   ? "PATH great circle (incl 30 deg)"
                            : pathMode == 2 ? "PATH helix (4 turns, +/-75 deg)"
                            : params.relaxSteps > 0 ? TextFormat("relaxed (%d steps)", params.relaxSteps)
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
        // In path modes the scatter elev limits don't apply — show the
        // actual elevation span of the generated poses instead.
        float hudElevMin = params.elevMinDeg;
        float hudElevMax = params.elevMaxDeg;
        if (pathMode != 0 && !poses.empty()) {
            hudElevMin = poses[0].elevationDeg;
            hudElevMax = poses[0].elevationDeg;
            for (const auto& p : poses) {
                hudElevMin = std::min(hudElevMin, p.elevationDeg);
                hudElevMax = std::max(hudElevMax, p.elevationDeg);
            }
        }
        DrawText(TextFormat("N=%d (density)  fovy=%.0f  elev=[%.0f, %.0f]", params.count,
                            double(params.fovyDeg), double(hudElevMin),
                            double(hudElevMax)),
                 10, 56, 16, LIGHTGRAY);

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
    bunnyModel.Reset(); // explicit UnloadModel (RAII destructor becomes a no-op)
    CloseWindow();

    // Single exit funnel: every in-loop failure leaves through the teardown
    // above and only then reports non-zero.
    if (failed) return 1;

    if (!failed && smokeFrames > 0) {
        std::printf("SMOKE OK\n");
        std::fflush(stdout);
    }
    return 0;
}

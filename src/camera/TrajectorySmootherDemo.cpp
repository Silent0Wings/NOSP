// TrajectorySmoother interactive demo: generates OrbitPose samples with
// OrbitRig, smooths them into a continuous Catmull-Rom camera path, and
// animates a camera along it.
//
// Controls:
//   SPACE      : pause / resume the animation
//   LEFT/RIGHT : scrub the parameter t backward / forward
//   ESC        : quit
//
// Shows the raw waypoints (blue spheres), the smoothed path (yellow polyline),
// the look-at target (red sphere), and a HUD with t, arc length and segment
// index.
//
// Usage: nosp_trajectory_smoother_demo [--smoke <frames>]
//   --smoke N  run N frames, then take the clean-exit path (CloseWindow)
//              and print "SMOKE OK" to stdout.

#include "nosp/camera/TrajectorySmoother.hpp"
#include "nosp/camera/OrbitRig.hpp"

#include "raylib.h"
#include "raymath.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

using nosp::camera::OrbitParams;
using nosp::camera::OrbitPose;
using nosp::camera::OrbitRig;
using nosp::camera::TrajectoryParams;
using nosp::camera::TrajectoryPose;
using nosp::camera::TrajectorySample;
using nosp::camera::TrajectorySmoother;

namespace {

constexpr int kScreenW = 1280;
constexpr int kScreenH = 720;
constexpr int kPathDivisions = 400;

// Rebuild a raylib camera from a sampled pose. The quaternion is scalar-first
// (w, x, y, z); raylib's Quaternion is (x, y, z, w). forward = rotate(-Z),
// up = rotate(+Y), matching the basis used by TrajectorySample::FromOrbitPose.
Camera3D CameraFromPose(const TrajectoryPose& pose) {
    Camera3D cam{};
    cam.position = pose.position;
    cam.fovy = pose.fovyDeg;
    cam.projection = CAMERA_PERSPECTIVE;
    const Quaternion q{ pose.rotX, pose.rotY, pose.rotZ, pose.rotW };
    const Vector3 forward = Vector3RotateByQuaternion(Vector3{ 0.0f, 0.0f, -1.0f }, q);
    cam.target = Vector3Add(cam.position, forward);
    cam.up = Vector3RotateByQuaternion(Vector3{ 0.0f, 1.0f, 0.0f }, q);
    return cam;
}

}  // namespace

int main(int argc, char** argv) {
    int smokeFrames = -1;
    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--smoke") == 0 && i + 1 < argc) {
            const long v = std::strtol(argv[++i], nullptr, 10);
            smokeFrames = (v > 0) ? static_cast<int>(v) : 1;
        }
    }

    const BoundingBox bounds{ Vector3{ -1.5f, -1.5f, -1.5f }, Vector3{ 1.5f, 1.5f, 1.5f } };

    OrbitParams op;
    op.count = 48;
    op.fovyDeg = 45.0f;
    op.elevMinDeg = -45.0f;
    op.elevMaxDeg = 45.0f;
    std::vector<OrbitPose> poses = OrbitRig::Generate(bounds, op);
    if (poses.empty()) {
        std::fprintf(stderr, "TrajectorySmootherDemo: OrbitRig::Generate returned no poses\n");
        return 1;
    }

    // Sort by azimuth so the trajectory is a coherent loop around the target.
    std::sort(poses.begin(), poses.end(),
              [](const OrbitPose& a, const OrbitPose& b) { return a.azimuthDeg < b.azimuthDeg; });

    std::vector<TrajectorySample> samples;
    samples.reserve(poses.size());
    for (const auto& p : poses) samples.push_back(TrajectorySample::FromOrbitPose(p));

    TrajectoryParams tp;
    tp.closedLoop = true;
    const TrajectorySmoother smoother = TrajectorySmoother::Build(samples, tp);

    // Precompute the smoothed polyline once (the smoother is static).
    std::vector<Vector3> path(kPathDivisions + 1);
    {
        std::vector<TrajectoryPose> tmp(kPathDivisions + 1);
        smoother.SampleUniform(tmp, kPathDivisions);
        for (std::size_t i = 0; i < tmp.size(); ++i) path[i] = tmp[i].position;
    }

    SetConfigFlags(FLAG_MSAA_4X_HINT | FLAG_VSYNC_HINT);
    InitWindow(kScreenW, kScreenH, "NOSP TrajectorySmoother Demo");
    SetTargetFPS(60);

    float t = 0.0f;
    bool paused = false;
    const float speed = 0.06f;  // normalized parameter per second

    int frameIdx = 0;
    while (!WindowShouldClose()) {
        if (IsKeyPressed(KEY_SPACE)) paused = !paused;
        if (IsKeyPressed(KEY_RIGHT)) t += 0.02f;
        if (IsKeyPressed(KEY_LEFT)) t -= 0.02f;
        if (!paused) t += speed * GetFrameTime();
        t = std::fmod(t, 1.0f);
        if (t < 0.0f) t += 1.0f;

        const TrajectoryPose pose = smoother.SampleAt(t);
        const Camera3D cam = CameraFromPose(pose);

        std::size_t seg = 0;
        float local = 0.0f;
        smoother.FindClosest(t, &seg, &local);

        BeginDrawing();
        ClearBackground(Color{ 20, 22, 28, 255 });

        BeginMode3D(cam);
        DrawGrid(20, 1.0f);
        DrawBoundingBox(bounds, LIGHTGRAY);
        DrawSphere(Vector3{ 0.0f, 0.0f, 0.0f }, 0.10f, MAROON);  // look-at target

        // Raw waypoints.
        for (const auto& p : poses) DrawSphere(p.position, 0.05f, SKYBLUE);

        // Smoothed path.
        for (int i = 0; i < kPathDivisions; ++i) {
            DrawLine3D(path[i], path[i + 1], YELLOW);
        }
        EndMode3D();

        // HUD.
        DrawRectangle(0, 0, kScreenW, 80, Color{ 0, 0, 0, 160 });
        DrawText("TrajectorySmoother Demo  |  SPACE: pause   LEFT/RIGHT: scrub", 10, 8, 18, WHITE);
        char hud[256];
        std::snprintf(hud, sizeof(hud),
                      "t = %.3f   arc = %.2f / %.2f   segment %d / %d   waypoints %d   %s",
                      double(t), double(t * smoother.TotalArcLength()),
                      double(smoother.TotalArcLength()), int(seg),
                      int(smoother.SegmentCount()), int(smoother.WaypointCount()),
                      paused ? "PAUSED" : "PLAYING");
        DrawText(hud, 10, 36, 18, GOLD);
        DrawFPS(kScreenW - 90, 10);
        EndDrawing();

        ++frameIdx;
        if (smokeFrames > 0 && frameIdx >= smokeFrames) break;
    }

    CloseWindow();

    if (smokeFrames > 0) {
        std::printf("SMOKE OK\n");
        std::fflush(stdout);
    }
    return 0;
}

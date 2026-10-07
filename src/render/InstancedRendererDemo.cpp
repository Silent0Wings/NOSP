// InstancedRendererDemo: instancing + frustum-culling stress test for
// nosp::render::InstancedRenderer. Spawns a randomized instance cloud in a
// 100x100x100 volume, culls it every frame against a Gribb-Hartmann Frustum
// built from the active camera (nosp::spatial::Frustum), and submits the
// visible transforms through InstancedRenderer::GatherTransforms/Submit so
// chunked DrawMeshInstanced batches (<= 8192 each) show up in the telemetry.
// Every buffer is allocated once at startup; the frame loop is allocation-free.
//
// Controls:
//   SPACE  : pause/resume the slow automatic camera sweep
//   H      : toggle the telemetry HUD + help card
//   G      : toggle bounding box gizmos (first 256 instances only)
//   TAB    : cycle render mode (solid / wireframe-ish tint / culling debug)
//   R      : reset camera
//   WASD   : pan camera rig   |  ARROWS: rotate
//   MOUSE  : orbit (drag) / zoom (wheel)
//   ESC    : clean exit
//
// CLI:
//   --instances N   instance count (1..200000, default 10000)
//   --smoke FRAMES  render FRAMES frames, then take the clean-exit path and
//                   print "SMOKE OK" to stdout

// Vendored raylib headers use `= { 0 }` aggregate inits that trip
// -Wmissing-field-initializers under -Wextra. Silence that diagnostic for the
// include region only; this translation unit's own code stays fully checked.
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wmissing-field-initializers"

#include "nosp/Core.hpp"
#include "nosp/render/InstancedRenderer.hpp"
#include "nosp/render/example/SceneDraw.hpp"
#include "nosp/spatial/SpatialIndex.hpp"

#include "raylib.h"
#include "raymath.h"

#pragma GCC diagnostic pop

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <random>
#include <span>
#include <vector>

using nosp::render::InstancedRenderer;
using nosp::render::InstancedRendererConfig;
using nosp::render::InstancedSubmissionStats;
using nosp::render::example::DollyMode;
using nosp::render::example::HandleMouseOrbit;
using nosp::render::example::OrbitCameraState;
using nosp::render::example::OrbitInputProfile;
using nosp::render::example::ToVector3;
using nosp::render::example::Vec3;
using nosp::spatial::Frustum;
using nosp::spatial::FrustumPlane;

namespace {

constexpr int kScreenW = 1280;
constexpr int kScreenH = 720;
constexpr float kAspect = static_cast<float>(kScreenW) / static_cast<float>(kScreenH);
constexpr std::uint32_t kSeed = 20261006u;

constexpr std::size_t kDefaultInstances = 10000;
constexpr std::size_t kMaxInstances = 200000;
constexpr std::size_t kGizmoSubset = 256;   // bounded subset for wire overlays
constexpr std::size_t kMaxBatchSize = 8192; // GPU matrices per DrawMeshInstanced call

constexpr float kWorldHalfExtent = 50.0f;   // instances live in a 100^3 volume
constexpr float kNearPlane = 0.1f;
constexpr float kFarPlane = 500.0f;

// Default camera rig and automatic sweep (slow pan/tilt + dolly so the
// visible set keeps changing while the sweep is running).
constexpr Vector3 kCamTarget{ 0.0f, 0.0f, 0.0f };
constexpr float kCamYaw = 0.45f;
constexpr float kCamPitch = 0.35f;
constexpr float kCamRadius = 165.0f;
constexpr float kSweepYawAmp = 0.45f;
constexpr float kSweepYawFreq = 0.13f;
constexpr float kSweepPitchAmp = 0.35f;
constexpr float kSweepPitchFreq = 0.09f;
constexpr float kSweepZoomMin = 0.62f;
constexpr float kSweepZoomFreq = 0.07f;

// Unit cube corner/edge tables for the wireframe-ish overlay. Corner bit 0/1/2
// select the +/- half-extent along X/Y/Z (GenMeshCube(1,1,1) spans -0.5..0.5).
constexpr Vector3 kUnitBoxCorners[8] = {
    { -0.5f, -0.5f, -0.5f }, {  0.5f, -0.5f, -0.5f },
    { -0.5f,  0.5f, -0.5f }, {  0.5f,  0.5f, -0.5f },
    { -0.5f, -0.5f,  0.5f }, {  0.5f, -0.5f,  0.5f },
    { -0.5f,  0.5f,  0.5f }, {  0.5f,  0.5f,  0.5f }
};
constexpr int kUnitBoxEdges[12][2] = {
    { 0, 1 }, { 2, 3 }, { 4, 5 }, { 6, 7 },   // X-aligned edges
    { 0, 2 }, { 1, 3 }, { 4, 6 }, { 5, 7 },   // Y-aligned edges
    { 0, 4 }, { 1, 5 }, { 2, 6 }, { 3, 7 }    // Z-aligned edges
};

constexpr Color kClearColor{ 24, 26, 30, 255 };
constexpr Color kPanelColor{ 0, 0, 0, 160 };
constexpr Color kWireTint{ 120, 220, 255, 255 };
constexpr Color kGizmoTint{ 255, 170, 60, 255 };
constexpr Color kVisibleTint{ 80, 230, 120, 255 };
constexpr Color kCulledTint{ 230, 80, 80, 255 };

const char* const kModeNames[3] = {
    "Solid instanced", "Wireframe-ish tint", "Culling debug colors"
};

/// Normalize a plane given as (a, b, c, d) and wrap it as FrustumPlane.
FrustumPlane MakePlane(float a, float b, float c, float d) {
    const float len = std::sqrt(a * a + b * b + c * c);
    const float inv = (len > 1e-8f) ? (1.0f / len) : 1.0f;
    return FrustumPlane{ { a * inv, b * inv, c * inv }, d * inv };
}

/// Gribb-Hartmann frustum plane extraction from the composed camera
/// view-projection matrix (same inward-normal convention as
/// PartitionGizmoDemo.cpp's FrustumFromCamera: inside => SignedDistance >= 0,
/// matching nosp::spatial::Frustum::Intersects). GetCameraMatrix() returns the
/// view matrix; raylib's MatrixMultiply(a, b) applies a first, then b.
Frustum FrustumFromCamera(const Camera3D& cam) {
    const Matrix view = GetCameraMatrix(cam);  // world -> view
    const Matrix proj = MatrixPerspective(static_cast<double>(cam.fovy) * DEG2RAD,
                                          static_cast<double>(kAspect),
                                          kNearPlane, kFarPlane);
    const Matrix m = MatrixMultiply(view, proj); // view applied first, then projection

    // Clip-space rows: clip = (dot(r0, p4), dot(r1, p4), dot(r2, p4), dot(r3, p4)).
    const float r0[4] = { m.m0,  m.m4,  m.m8,  m.m12 };
    const float r1[4] = { m.m1,  m.m5,  m.m9,  m.m13 };
    const float r2[4] = { m.m2,  m.m6,  m.m10, m.m14 };
    const float r3[4] = { m.m3,  m.m7,  m.m11, m.m15 };

    Frustum fr{};
    fr.planes[0] = MakePlane(r3[0] + r0[0], r3[1] + r0[1], r3[2] + r0[2], r3[3] + r0[3]); // Left
    fr.planes[1] = MakePlane(r3[0] - r0[0], r3[1] - r0[1], r3[2] - r0[2], r3[3] - r0[3]); // Right
    fr.planes[2] = MakePlane(r3[0] + r1[0], r3[1] + r1[1], r3[2] + r1[2], r3[3] + r1[3]); // Bottom
    fr.planes[3] = MakePlane(r3[0] - r1[0], r3[1] - r1[1], r3[2] - r1[2], r3[3] - r1[3]); // Top
    fr.planes[4] = MakePlane(r3[0] + r2[0], r3[1] + r2[1], r3[2] + r2[2], r3[3] + r2[3]); // Near
    fr.planes[5] = MakePlane(r3[0] - r2[0], r3[1] - r2[1], r3[2] - r2[2], r3[3] - r2[3]); // Far
    return fr;
}

/// Build the full instance population once: randomized transforms (position in
/// the 100^3 volume, uniform scale, random rotation) plus exact world AABBs of
/// the transformed unit cube for culling.
void BuildInstances(std::size_t count,
                    std::vector<Matrix>& transforms,
                    std::vector<BoundingBox>& boxes) {
    std::mt19937 rng(kSeed);
    std::uniform_real_distribution<float> posDist(-kWorldHalfExtent, kWorldHalfExtent);
    std::uniform_real_distribution<float> axisDist(-1.0f, 1.0f);
    std::uniform_real_distribution<float> angleDist(0.0f, 2.0f * PI);
    std::uniform_real_distribution<float> scaleDist(0.25f, 1.25f);

    transforms.clear();
    boxes.clear();
    transforms.reserve(count);
    boxes.reserve(count);

    for (std::size_t i = 0; i < count; ++i) {
        const Vector3 position = { posDist(rng), posDist(rng), posDist(rng) };
        Vector3 axis = { axisDist(rng), axisDist(rng), axisDist(rng) };
        if (Vector3LengthSqr(axis) < 1e-6f) axis = { 0.0f, 1.0f, 0.0f };
        axis = Vector3Normalize(axis);
        const float angle = angleDist(rng);
        const float scale = scaleDist(rng);

        // scale -> rotate -> translate (raylib MatrixMultiply(a, b) applies a first)
        const Matrix transform = MatrixMultiply(
            MatrixMultiply(MatrixScale(scale, scale, scale), MatrixRotate(axis, angle)),
            MatrixTranslate(position.x, position.y, position.z));
        transforms.push_back(transform);

        const Vector3 world0 = Vector3Transform(kUnitBoxCorners[0], transform);
        BoundingBox box{ world0, world0 };
        for (int c = 1; c < 8; ++c) {
            const Vector3 world = Vector3Transform(kUnitBoxCorners[c], transform);
            box.min = Vector3Min(box.min, world);
            box.max = Vector3Max(box.max, world);
        }
        boxes.push_back(box);
    }
}

/// Draw the exact wireframe of one transformed unit cube (12 edges).
void DrawInstanceWireframe(const Matrix& transform, Color color) {
    Vector3 corners[8];
    for (int i = 0; i < 8; ++i) {
        corners[i] = Vector3Transform(kUnitBoxCorners[i], transform);
    }
    for (const auto& edge : kUnitBoxEdges) {
        DrawLine3D(corners[edge[0]], corners[edge[1]], color);
    }
}

// The camera rig is the shared `OrbitCameraState` (yaw from +Z, pitch, distance
// around a target). Its mouse feel is the demo's old private handler, expressed
// as an input profile: left-drag only, +-1.4 rad pitch clamp, additive dolly of
// 6.0/wheel-step clamped to [15, 600].
constexpr OrbitInputProfile kOrbitProfile{
    0b001, 0.005f, 1.4f, DollyMode::Additive, 6.0f, 15.0f, 600.0f, -1.0f };

using OrbitRig = OrbitCameraState;

/// The demo's original starting rig (yaw 0.45, pitch 0.35, radius 165 around the
/// origin), expressed in the shared `OrbitCameraState` fields.
OrbitRig MakeDefaultRig() {
    return OrbitRig{ Vec3{ kCamTarget.x, kCamTarget.y, kCamTarget.z },
                     kCamRadius, kCamYaw, kCamPitch, 45.0f };
}

/// Resolve the rig plus sweep offsets into the active Camera3D (stack-only).
Camera3D ResolveCamera(const OrbitRig& rig, float sweepPhase) {
    const float yaw = rig.yawRad + kSweepYawAmp * std::sin(sweepPhase * kSweepYawFreq);
    const float pitch = std::clamp(
        rig.pitchRad + kSweepPitchAmp * std::sin(sweepPhase * kSweepPitchFreq), -1.4f, 1.4f);
    const float zoom = kSweepZoomMin
        + (1.0f - kSweepZoomMin) * (0.5f + 0.5f * std::cos(sweepPhase * kSweepZoomFreq));

    const float r = rig.distance * zoom;
    Camera3D cam{};
    cam.position = {
        rig.target.x + r * std::cos(pitch) * std::sin(yaw),
        rig.target.y + r * std::sin(pitch),
        rig.target.z + r * std::cos(pitch) * std::cos(yaw)
    };
    cam.target = ToVector3(rig.target);
    cam.up = { 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    cam.projection = CAMERA_PERSPECTIVE;
    return cam;
}

/// WASD pans the rig along the view plane; arrow keys rotate.
void HandleKeyboardMove(OrbitRig& rig, float dt) {
    const float moveSpeed = std::max(20.0f, rig.distance * 0.6f) * dt;
    const float rotSpeed = 1.2f * dt;

    if (IsKeyDown(KEY_LEFT)) rig.yawRad += rotSpeed;
    if (IsKeyDown(KEY_RIGHT)) rig.yawRad -= rotSpeed;
    if (IsKeyDown(KEY_UP)) rig.pitchRad = std::clamp(rig.pitchRad + rotSpeed, -1.4f, 1.4f);
    if (IsKeyDown(KEY_DOWN)) rig.pitchRad = std::clamp(rig.pitchRad - rotSpeed, -1.4f, 1.4f);

    const Vec3 forward{
        std::cos(rig.pitchRad) * std::sin(rig.yawRad),
        std::sin(rig.pitchRad),
        std::cos(rig.pitchRad) * std::cos(rig.yawRad)
    };
    const Vec3 right{ std::cos(rig.yawRad), 0.0f, -std::sin(rig.yawRad) };

    if (IsKeyDown(KEY_W)) rig.target = rig.target + forward * moveSpeed;
    if (IsKeyDown(KEY_S)) rig.target = rig.target - forward * moveSpeed;
    if (IsKeyDown(KEY_D)) rig.target = rig.target + right * moveSpeed;
    if (IsKeyDown(KEY_A)) rig.target = rig.target - right * moveSpeed;
}

/// 2D telemetry HUD + help card. TextFormat() uses raylib's static buffers, so
/// no dynamic text is built here.
void DrawHud(const InstancedSubmissionStats& stats, std::size_t totalInstances,
             std::size_t visibleCount, int renderMode, int fps, float submitUs) {
    const float visiblePct = (totalInstances > 0)
        ? (100.0f * static_cast<float>(visibleCount) / static_cast<float>(totalInstances))
        : 0.0f;

    DrawRectangle(10, 10, 330, 190, kPanelColor);
    DrawText("NOSP Instanced Renderer Demo", 20, 18, 20, RAYWHITE);
    DrawText(TextFormat("Instances:   %d", static_cast<int>(totalInstances)), 20, 48, 18, LIGHTGRAY);
    DrawText(TextFormat("Visible:     %d (%.1f%%)",
                        static_cast<int>(visibleCount), visiblePct), 20, 72, 18, LIME);
    DrawText(TextFormat("Gathered:    %d", static_cast<int>(stats.gatheredInstances)),
             20, 96, 18, SKYBLUE);
    DrawText(TextFormat("GPU batches: %d", static_cast<int>(stats.batchCount)),
             20, 120, 18, YELLOW);
    DrawText(TextFormat("CPU submit:  %.1f us", submitUs),
             20, 144, 18, ORANGE);
    DrawText(TextFormat("Mode: %s", kModeNames[renderMode]), 20, 168, 18, GOLD);

    DrawRectangle(10, kScreenH - 170, 520, 160, kPanelColor);
    DrawText("SPACE: pause/resume camera sweep     H: toggle HUD", 20, kScreenH - 158, 16, RAYWHITE);
    DrawText("G: toggle bounding box gizmos       TAB: cycle render mode", 20, kScreenH - 134, 16, RAYWHITE);
    DrawText("R: reset camera                     ESC: quit", 20, kScreenH - 110, 16, RAYWHITE);
    DrawText("WASD: pan rig    ARROWS: rotate    MOUSE: orbit    WHEEL: zoom",
             20, kScreenH - 86, 16, RAYWHITE);
    DrawText("Gizmos/wires cover only the first 256 instances (bounded subset).",
             20, kScreenH - 56, 14, LIGHTGRAY);
    DrawText(TextFormat("FPS: %d", fps), 20, kScreenH - 32, 16, LIME);
}

struct Options {
    std::size_t instanceCount = kDefaultInstances;
    long smokeFrames = -1;  // >= 0: render that many frames, then clean exit + "SMOKE OK"
    const char* smokeShot = nullptr;  // --smoke-shot <png>: screenshot after the last frame
    bool ok = true;
};

Options ParseOptions(int argc, char** argv) {
    Options opts;
    for (int i = 1; i < argc; ++i) {
        const bool hasNext = (i + 1) < argc;
        if (hasNext && std::strcmp(argv[i], "--instances") == 0) {
            const long v = std::strtol(argv[++i], nullptr, 10);
            if (v < 1) {
                opts.ok = false;
            } else {
                opts.instanceCount = std::min<std::size_t>(static_cast<std::size_t>(v), kMaxInstances);
            }
        } else if (hasNext && std::strcmp(argv[i], "--smoke") == 0) {
            const long v = std::strtol(argv[++i], nullptr, 10);
            if (v < 0) {
                opts.ok = false;
            } else {
                opts.smokeFrames = v;
            }
        } else if (hasNext && std::strcmp(argv[i], "--smoke-shot") == 0) {
            opts.smokeShot = argv[++i];
        } else {
            opts.ok = false;
        }
    }
    return opts;
}

} // namespace

int main(int argc, char** argv) {
    const Options opts = ParseOptions(argc, argv);
    if (!opts.ok) {
        std::printf("Usage: nosp_instanced_renderer_demo [--instances N (1..200000)] [--smoke FRAMES]\n");
        return 1;
    }

    // --- Setup: every per-frame buffer is allocated exactly here ------------
    std::vector<Matrix> allTransforms;
    std::vector<BoundingBox> instanceBoxes;
    BuildInstances(opts.instanceCount, allTransforms, instanceBoxes);

    std::vector<std::size_t> visibleIds;
    visibleIds.reserve(opts.instanceCount); // 100% reserved: clear()+push_back never grows

    SetConfigFlags(FLAG_MSAA_4X_HINT | FLAG_VSYNC_HINT);
    InitWindow(kScreenW, kScreenH, "NOSP Instanced Renderer Demo");
    SetTargetFPS(60);

    Mesh cubeMesh = GenMeshCube(1.0f, 1.0f, 1.0f);

    InstancedRendererConfig rendererCfg;
    rendererCfg.initialCapacity = opts.instanceCount;
    rendererCfg.maxBatchSize = kMaxBatchSize;
    rendererCfg.diffuseColor = Color{ 200, 205, 215, 255 };
    InstancedRenderer renderer(rendererCfg);
    renderer.Reserve(opts.instanceCount);
    renderer.InitializeGpuResources();

    OrbitRig rig = MakeDefaultRig();
    bool paused = false;
    bool showHud = true;
    bool showGizmos = false;
    int renderMode = 0;
    float sweepPhase = 0.0f;
    long frameCount = 0;

    // --- Frame loop: zero heap allocations ---------------------------------
    while (!WindowShouldClose()) {
        if (opts.smokeFrames >= 0 && frameCount >= opts.smokeFrames) break;
        if (IsKeyPressed(KEY_ESCAPE)) break;
        if (IsKeyPressed(KEY_SPACE)) paused = !paused;
        if (IsKeyPressed(KEY_H)) showHud = !showHud;
        if (IsKeyPressed(KEY_G)) showGizmos = !showGizmos;
        if (IsKeyPressed(KEY_TAB)) renderMode = (renderMode + 1) % 3;
        if (IsKeyPressed(KEY_R)) {
            rig = MakeDefaultRig();
            sweepPhase = 0.0f;
        }

        const float dt = (opts.smokeShot != nullptr) ? (1.0f / 60.0f) : GetFrameTime();
        HandleMouseOrbit(rig, kOrbitProfile);
        HandleKeyboardMove(rig, dt);
        if (!paused) sweepPhase += dt;

        const Camera3D cam = ResolveCamera(rig, sweepPhase);

        // 1) Extract the six frustum planes of the active camera.
        const Frustum frustum = FrustumFromCamera(cam);

        // 2) Cull instance AABBs; visibleIds never exceeds its reserved capacity.
        visibleIds.clear();
        for (std::size_t i = 0; i < instanceBoxes.size(); ++i) {
            if (frustum.Intersects(instanceBoxes[i])) {
                visibleIds.push_back(i);
            }
        }

        // 3) Gather visible transforms and submit chunked instanced batches.
        renderer.GatherTransforms(visibleIds, allTransforms);

        BeginDrawing();
        ClearBackground(kClearColor);

        BeginMode3D(cam);
        renderer.Submit(cubeMesh); // chunked DrawMeshInstanced, <= 8192 per call

        DrawGrid(30, 10.0f);

        if (showGizmos) {
            const std::size_t subset = std::min(kGizmoSubset, instanceBoxes.size());
            for (std::size_t i = 0; i < subset; ++i) {
                DrawBoundingBox(instanceBoxes[i], kGizmoTint);
            }
        }
        if (renderMode == 1) {
            // Wireframe-ish tint: exact wireframe of the first 256 gathered
            // instances over the solid instanced fill.
            const std::span<const Matrix> gathered = renderer.GetGatheredTransforms();
            const std::size_t subset = std::min(kGizmoSubset, gathered.size());
            for (std::size_t i = 0; i < subset; ++i) {
                DrawInstanceWireframe(gathered[i], kWireTint);
            }
        } else if (renderMode == 2) {
            // Culling debug colors: green = passes the frustum test, red = culled.
            const std::size_t subset = std::min(kGizmoSubset, instanceBoxes.size());
            for (std::size_t i = 0; i < subset; ++i) {
                const bool visible = frustum.Intersects(instanceBoxes[i]);
                DrawBoundingBox(instanceBoxes[i], visible ? kVisibleTint : kCulledTint);
            }
        }
        EndMode3D();

        if (showHud) {
            const InstancedSubmissionStats& stats = renderer.GetLastStats();
            DrawHud(stats, opts.instanceCount, visibleIds.size(), renderMode,
                    (opts.smokeShot != nullptr) ? 60 : GetFPS(),
                    (opts.smokeShot != nullptr)
                        ? 0.0f
                        : static_cast<float>(stats.submissionCpuTimeUs));
        }
        EndDrawing();

        ++frameCount;
    }

    // --- Deterministic shutdown (same path for ESC and --smoke) ------------
    if (opts.smokeFrames >= 0 && opts.smokeShot != nullptr) TakeScreenshot(opts.smokeShot);
    renderer.UnloadGpuResources();
    UnloadMesh(cubeMesh);
    CloseWindow();

    if (opts.smokeFrames >= 0) {
        std::printf("SMOKE OK\n");
        std::fflush(stdout);
    }
    return 0;
}

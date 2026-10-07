// NOSPNeuralIndexDemo: the neural-index demo on canonical-bunny instances
// (neural-index-demo-bunny-instances). Retires the 500 synthetic random boxes:
// the scene is now the canonical Stanford Bunny instanced through
// nosp::benchmark::GenerateScene, every visible instance draws the real bunny,
// the HUD names the partitioner honestly ("dominant-axis heuristic, no
// network"), and the parity check is set-exact (|A △ B|) against
// BruteForceIndex.
//
// Controls:
//   SPACE  : pause/resume the orbit
//   H      : toggle help
//   G      : toggle wireframe (culled instances drawn as dim AABBs)
//   TAB    : toggle view-depth slicing mode
//   D      : cycle the scene distribution
//   C      : toggle 1k <-> 10k instances
//   [ / ]  : decrease / increase view-depth split t
//   R      : reset camera
//
// CLI:
//   --smoke FRAMES  render FRAMES frames, then clean-exit and print "SMOKE OK".

#include "nosp/spatial/NOSPNeuralIndex.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/PartitionConfigSchema.hpp"
#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "NeuralIndexDemoScene.hpp"

#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wall"
#pragma GCC diagnostic ignored "-Wextra"
#pragma GCC diagnostic ignored "-Wmissing-field-initializers"
#include "raylib.h"
#include "raymath.h"
#pragma GCC diagnostic pop

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <span>
#include <string>
#include <vector>

using namespace nosp::spatial;
using namespace nosp::camera;
using nosp::benchmark::SceneDistribution;
using nosp::benchmark::SceneSpec;

namespace {

constexpr int kScreenW = 1280;
constexpr int kScreenH = 720;
constexpr std::uint32_t kSeed = 20261006u;
constexpr float kExtent = 20.0f;
constexpr std::uint64_t kSmallInstances = 1000;
constexpr std::uint64_t kLargeInstances = 10000;
constexpr std::size_t kDrawCap = 2000; // bunny DrawMesh calls per frame

// raylib defines MAGENTA but not CYAN in this version; the plan names the NEAR
// sub-volume Cyan and the FAR sub-volume Magenta, so pin Cyan explicitly here.
constexpr Color kCyan = { 0, 255, 255, 255 };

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

/// Build a raylib `Model` from the unit-sphere bunny triangle soup (flat-normals
/// plus a baked two-light shade, so it renders without any texture or material
/// setup). Uploaded once at startup; drawn per instance via `DrawMesh`.
nosp::render::ModelHandle BuildBunnyGpuModel(std::span<const nosp::spatial::Triangle> tris) {
    if (tris.empty() || !IsWindowReady()) return nosp::render::ModelHandle{};

    const int triCount = static_cast<int>(tris.size());
    Mesh m{};
    m.triangleCount = triCount;
    m.vertexCount = triCount * 3;
    m.vertices = static_cast<float*>(MemAlloc(static_cast<unsigned>(m.vertexCount) * 3u * sizeof(float)));
    m.normals = static_cast<float*>(MemAlloc(static_cast<unsigned>(m.vertexCount) * 3u * sizeof(float)));
    m.colors = static_cast<unsigned char*>(MemAlloc(static_cast<unsigned>(m.vertexCount) * 4u));

    const Vector3 key = Vector3Normalize({ 0.5f, 1.0f, 0.7f });
    const Vector3 fill = Vector3Normalize({ -0.6f, 0.2f, -0.5f });
    for (int t = 0; t < triCount; ++t) {
        const auto& tri = tris[static_cast<std::size_t>(t)];
        const Vector3 p[3] = { tri.v0, tri.v1, tri.v2 };
        const Vector3 n = Vector3Normalize(
            Vector3CrossProduct(Vector3Subtract(p[1], p[0]), Vector3Subtract(p[2], p[0])));
        const float shade = std::min(1.0f, 0.18f + 0.65f * std::fabs(Vector3DotProduct(n, key)) +
                                               0.25f * std::max(0.0f, Vector3DotProduct(n, fill)));
        for (int k = 0; k < 3; ++k) {
            const int i = 3 * t + k;
            m.vertices[3 * i + 0] = p[k].x;
            m.vertices[3 * i + 1] = p[k].y;
            m.vertices[3 * i + 2] = p[k].z;
            m.normals[3 * i + 0] = n.x;
            m.normals[3 * i + 1] = n.y;
            m.normals[3 * i + 2] = n.z;
            m.colors[4 * i + 0] = static_cast<unsigned char>(20.0f + 90.0f * shade);
            m.colors[4 * i + 1] = static_cast<unsigned char>(20.0f + 200.0f * shade);
            m.colors[4 * i + 2] = static_cast<unsigned char>(20.0f + 150.0f * shade);
            m.colors[4 * i + 3] = 255;
        }
    }
    UploadMesh(&m, false);
    Model model = LoadModelFromMesh(m);
    return nosp::render::ModelHandle(model);
}

void DrawSubVolume(const BoundingBox& box, Color color, const Frustum& frustum) {
    const bool intersects = frustum.Intersects(box);
    const Color drawColor = intersects ? color : ColorAlpha(color, 0.2f);
    DrawBoundingBox(box, drawColor);

    if (intersects) {
        const Vector3 center = Vector3Scale(Vector3Add(box.min, box.max), 0.5f);
        const Vector3 size = Vector3Subtract(box.max, box.min);
        DrawCubeV(center, size, ColorAlpha(color, 0.1f));
    }
}

void DrawHUD(const nosp::spatial::demo::DemoScene& scene, SceneDistribution distribution,
             bool showHelp, bool viewDepthMode, float viewT, float splitDist,
             const nosp::spatial::demo::ParityResult& parity, std::size_t visibleCount,
             std::size_t oracleCount, std::size_t drawnCount, std::size_t cappedCount) {
    const int panelH = 190;
    DrawRectangle(10, 10, 460, panelH, ColorAlpha(BLACK, 0.6f));
    DrawRectangleLines(10, 10, 460, panelH, GRAY);

    DrawText("NOSP Neural Index Demo", 20, 18, 20, GOLD);

    char buf[192];
    std::snprintf(buf, sizeof(buf), "instances: %zu  dist: %s  seed: %u",
                  scene.instances.size(),
                  nosp::benchmark::SceneDistributionName(distribution), kSeed);
    DrawText(buf, 20, 44, 17, RAYWHITE);

    std::snprintf(buf, sizeof(buf), "visible: index %zu  oracle %zu", visibleCount, oracleCount);
    DrawText(buf, 20, 66, 17, SKYBLUE);

    // Honest partitioner label (todo finding F8): the index is a dominant-axis
    // heuristic with no network; the view-depth mode is the same index's
    // view-aligned slicing.
    const char* partitioner = viewDepthMode
        ? "partitioner: view-aligned depth slicing (no network)"
        : "partitioner: dominant-axis heuristic (no network)";
    DrawText(partitioner, 20, 88, 16, GRAY);

    if (!viewDepthMode) {
        std::snprintf(buf, sizeof(buf), "t: %.2f  Split Dist: %.2f", (double)viewT, (double)splitDist);
        DrawText(buf, 20, 108, 16, SKYBLUE);
    }

    const std::size_t diff = parity.SymmetricDifference();
    if (diff == 0) {
        DrawRectangle(20, 130, 210, 26, DARKGREEN);
        DrawText("parity |A^B| = 0", 30, 135, 17, RAYWHITE);
    } else {
        DrawRectangle(20, 130, 250, 26, RED);
        std::snprintf(buf, sizeof(buf), "parity |A^B| = %zu", diff);
        DrawText(buf, 30, 135, 17, RAYWHITE);
    }

    std::snprintf(buf, sizeof(buf), "mesh SHA: %.8s", scene.meshSha256.c_str());
    DrawText(buf, 20, 164, 15, LIGHTGRAY);

    if (cappedCount > 0) {
        std::snprintf(buf, sizeof(buf), "drawing %zu of %zu visible", drawnCount, cappedCount);
        DrawText(buf, 250, 164, 16, YELLOW);
    }

    if (showHelp) {
        DrawRectangle(kScreenW - 400, 10, 390, 230, ColorAlpha(BLACK, 0.6f));
        DrawRectangleLines(kScreenW - 400, 10, 390, 230, GRAY);
        DrawText("CONTROLS", kScreenW - 390, 20, 18, GOLD);
        DrawText("SPACE: Pause Orbit", kScreenW - 390, 50, 16, RAYWHITE);
        DrawText("TAB: Toggle View-Depth Mode", kScreenW - 390, 75, 16, RAYWHITE);
        DrawText("D: Cycle Distribution", kScreenW - 390, 100, 16, RAYWHITE);
        DrawText("C: Toggle 1k / 10k Instances", kScreenW - 390, 125, 16, RAYWHITE);
        DrawText("G: Toggle Wireframe (culled AABBs)", kScreenW - 390, 150, 16, RAYWHITE);
        DrawText("[: Decrease View T", kScreenW - 390, 175, 16, RAYWHITE);
        DrawText("]: Increase View T", kScreenW - 390, 200, 16, RAYWHITE);
        DrawText("R: Reset Camera", kScreenW - 390, 225, 16, RAYWHITE);
    } else {
        DrawText("Press H for Help", kScreenW - 150, 20, 16, GRAY);
    }
}

} // namespace

int main(int argc, char** argv) {
    int smokeFrames = -1;
    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--smoke") == 0 && i + 1 < argc) {
            smokeFrames = std::atoi(argv[++i]);
        }
    }

    InitWindow(kScreenW, kScreenH, "NOSP Neural Index Demo");
    SetTargetFPS(60);

    // --- Load the canonical bunny once; no synthetic fallback --------------
    std::string error;
    const nosp::spatial::demo::BunnyInstanceMesh bunnyMesh =
        nosp::spatial::demo::LoadBunnyInstanceMesh(error);
    if (!bunnyMesh.ok) {
        std::fprintf(stderr, "NOSP Neural Index Demo: %s\n", error.c_str());
        CloseWindow();
        return 2;
    }
    const nosp::render::ModelHandle bunnyModel = BuildBunnyGpuModel(bunnyMesh.triangles);

    // --- Scene state and the tested window-free builder ---------------------
    SceneDistribution distribution = SceneDistribution::GAUSSIAN_CLUSTER;
    std::uint64_t instanceCount = kSmallInstances;

    NOSPNeuralIndex neuralIndex;
    BruteForceIndex bruteIndex;

    std::vector<OrbitPose> poses;
    nosp::spatial::demo::DemoScene scene;

    auto rebuildScene = [&]() -> bool {
        const SceneSpec spec{ distribution, instanceCount, kSeed, kExtent, bunnyMesh.localBounds };
        scene = nosp::spatial::demo::BuildBunnyInstanceScene(spec, error);
        if (scene.instances.empty()) {
            std::fprintf(stderr, "NOSP Neural Index Demo: %s\n", error.c_str());
            return false;
        }
        neuralIndex.Build(scene.worldBounds);
        bruteIndex.Build(scene.worldBounds);

        OrbitParams orbitParams;
        orbitParams.count = 512;
        orbitParams.radius = 0.0f; // auto-fit from the scene bounds
        poses = OrbitRig::Generate(scene.sceneBounds, orbitParams);
        return true;
    };

    if (!rebuildScene()) {
        CloseWindow();
        return 2;
    }

    int currentPoseIdx = 0;
    bool paused = false;
    bool showHelp = false;
    bool wireframe = false;
    bool viewDepthMode = false;
    float viewDepthT = 0.5f;

    // Every per-frame buffer is reserved once to the largest scene so the query,
    // compare and draw-list fill never allocate.
    std::vector<std::size_t> visibleNeural;
    std::vector<std::size_t> visibleBrute;
    std::vector<unsigned char> visibleFlags;
    visibleNeural.reserve(kLargeInstances);
    visibleBrute.reserve(kLargeInstances);
    visibleFlags.resize(kLargeInstances, 0);

    int frameCount = 0;
    while (!WindowShouldClose()) {
        if (IsKeyPressed(KEY_SPACE)) paused = !paused;
        if (IsKeyPressed(KEY_H)) showHelp = !showHelp;
        if (IsKeyPressed(KEY_G)) wireframe = !wireframe;
        if (IsKeyPressed(KEY_TAB)) {
            viewDepthMode = !viewDepthMode;
            neuralIndex.SetViewDepthEnabled(viewDepthMode);
        }
        if (IsKeyPressed(KEY_D)) {
            distribution = static_cast<SceneDistribution>(
                (static_cast<int>(distribution) + 1) % 4);
            if (!rebuildScene()) { CloseWindow(); return 2; }
            currentPoseIdx = 0;
        }
        if (IsKeyPressed(KEY_C)) {
            instanceCount = (instanceCount == kSmallInstances) ? kLargeInstances : kSmallInstances;
            if (!rebuildScene()) { CloseWindow(); return 2; }
            currentPoseIdx = 0;
        }
        if (IsKeyPressed(KEY_R)) {
            currentPoseIdx = 0;
            viewDepthT = 0.5f;
            neuralIndex.SetViewDepthT(viewDepthT);
        }
        if (IsKeyDown(KEY_LEFT_BRACKET)) {
            viewDepthT = std::max(0.0f, viewDepthT - 0.01f);
            neuralIndex.SetViewDepthT(viewDepthT);
        }
        if (IsKeyDown(KEY_RIGHT_BRACKET)) {
            viewDepthT = std::min(1.0f, viewDepthT + 0.01f);
            neuralIndex.SetViewDepthT(viewDepthT);
        }

        if (!paused && !poses.empty()) {
            currentPoseIdx = (currentPoseIdx + 1) % static_cast<int>(poses.size());
        }

        const Camera3D cam = poses[static_cast<std::size_t>(currentPoseIdx)].camera;
        neuralIndex.SetView(cam);

        const Frustum frustum = FrustumFromCamera(cam, static_cast<float>(kScreenW) / kScreenH,
                                                  0.1f, 1000.0f);

        visibleNeural.clear();
        visibleBrute.clear();
        neuralIndex.Query(frustum, visibleNeural);
        bruteIndex.Query(frustum, visibleBrute);

        std::sort(visibleNeural.begin(), visibleNeural.end());
        std::sort(visibleBrute.begin(), visibleBrute.end());
        const nosp::spatial::demo::ParityResult parity =
            nosp::spatial::demo::CompareVisibleSets(visibleNeural, visibleBrute);

        // Wireframe overlay: mark the visible ids so culled instances can be
        // drawn as dim AABBs (opt-in, so the frame cost is off by default).
        if (wireframe) {
            std::fill(visibleFlags.begin(), visibleFlags.end(), static_cast<unsigned char>(0));
            for (const std::size_t id : visibleNeural) {
                if (id < visibleFlags.size()) visibleFlags[id] = 1;
            }
        }

        BeginDrawing();
        ClearBackground(Color{ 20, 20, 25, 255 });

        BeginMode3D(cam);
        DrawGrid(20, 5.0f);

        // Draw the real bunny for every visible instance, capped for
        // interactivity. The exact stored transform maps the unit-sphere bunny
        // to world, so the drawn mesh and the culled AABB are the same object.
        const std::size_t drawnCount = std::min(visibleNeural.size(), kDrawCap);
        for (std::size_t i = 0; i < drawnCount; ++i) {
            const std::size_t id = visibleNeural[i];
            DrawMesh(bunnyModel.Get().meshes[0], bunnyModel.Get().materials[0],
                     scene.instances[id].transform);
        }

        if (wireframe) {
            for (std::size_t id = 0; id < scene.instances.size(); ++id) {
                if (visibleFlags[id] != 0) continue;
                DrawBoundingBox(scene.instances[id].worldBounds, ColorAlpha(DARKGRAY, 0.35f));
            }
        }

        if (viewDepthMode) {
            DrawSubVolume(neuralIndex.GetNearBounds(), kCyan, frustum);
            DrawSubVolume(neuralIndex.GetFarBounds(), MAGENTA, frustum);
        } else {
            DrawSubVolume(neuralIndex.GetLeftBounds(), kCyan, frustum);
            DrawSubVolume(neuralIndex.GetRightBounds(), MAGENTA, frustum);
        }

        EndMode3D();

        DrawHUD(scene, distribution, showHelp, viewDepthMode, neuralIndex.GetViewDepthT(),
                neuralIndex.GetViewDepthPartition().splitDistance, parity, visibleNeural.size(),
                visibleBrute.size(), drawnCount,
                (visibleNeural.size() > kDrawCap) ? visibleNeural.size() : 0);

        DrawFPS(kScreenW - 80, kScreenH - 30);
        EndDrawing();

        frameCount++;
        if (smokeFrames > 0 && frameCount >= smokeFrames) break;
    }

    CloseWindow();
    if (smokeFrames > 0) std::printf("SMOKE OK\n");

    return 0;
}

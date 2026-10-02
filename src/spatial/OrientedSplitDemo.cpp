// OrientedSplitDemo: shows two non-axis-aligned partitioning paths.
//   * PCA view: PCAOrientedIndex's hierarchical node boxes (depth-colored)
//     with per-node split-axis hints, plus a live frustum query.
//   * Oriented view: an OrientedIndex<BruteForceIndex> driven in a rotated
//     local frame - the rotated basis (tangent/bitangent/normal), a
//     non-axis-aligned split plane through the centroid, and live culling
//     with the wrapper's candidate/rejection diagnostics.
//
// Controls:
//   TAB  : toggle PCA view vs Oriented-wrapper view
//   Q/E  : yaw the oriented-frame normal around Y
//   W/S  : pitch the oriented-frame normal around X
//   R    : reset the normal to +Z
//   MOUSE: orbit (drag) / zoom (wheel) - free camera
//   ESC  : quit

#include "nosp/spatial/OrientedTreeWrapper.hpp"
#include "nosp/spatial/PCAOrientedIndex.hpp"
#include "nosp/spatial/PartitionConfigSchema.hpp"
#include "nosp/spatial/SpatialIndex.hpp"

#include "raylib.h"
#include "raymath.h"

#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <functional>
#include <random>
#include <vector>

using nosp::spatial::BruteForceIndex;
using nosp::spatial::Frustum;
using nosp::spatial::OrientedIndex;
using nosp::spatial::PartitionConfig;
using nosp::spatial::PCAOrientedIndex;

namespace {

constexpr int kScreenW = 1280;
constexpr int kScreenH = 720;
constexpr std::uint32_t kSeed = 20261006u;
constexpr float kNearD = 0.1f;
constexpr float kFarD = 100.0f;

constexpr Color kDepthColors[6] = {
    { 255, 90, 90, 255 }, { 90, 255, 140, 255 }, { 90, 150, 255, 255 },
    { 255, 220, 80, 255 }, { 200, 120, 255, 255 }, { 120, 255, 220, 255 }
};

/// View frustum from a raylib perspective camera (inward normals).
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

/// Deterministic boxes arranged along a diagonal (non-axis-aligned) direction
/// so PCA finds genuinely rotated splits.
std::vector<BoundingBox> BuildScene(BoundingBox& outSceneBounds) {
    std::mt19937 rng(kSeed);
    std::uniform_real_distribution<float> along(-3.0f, 3.0f);
    std::uniform_real_distribution<float> spread(-0.6f, 0.6f);
    std::uniform_real_distribution<float> sz(0.08f, 0.22f);

    const Vector3 dir = Vector3Normalize({ 1.0f, 0.6f, 0.35f });
    // Build an orthonormal basis around dir.
    const Vector3 up = { 0.0f, 1.0f, 0.0f };
    const Vector3 side = Vector3Normalize(Vector3CrossProduct(dir, up));
    const Vector3 vert = Vector3CrossProduct(side, dir);

    std::vector<BoundingBox> boxes;
    boxes.reserve(300);
    bool first = true;

    for (int i = 0; i < 300; ++i) {
        const float t = along(rng);
        const Vector3 c = Vector3Add(Vector3Add(
            Vector3Scale(dir, t),
            Vector3Scale(side, spread(rng))),
            Vector3Scale(vert, spread(rng)));
        const Vector3 e = { sz(rng) * 0.5f, sz(rng) * 0.5f, sz(rng) * 0.5f };
        const BoundingBox b = { { c.x - e.x, c.y - e.y, c.z - e.z },
                                { c.x + e.x, c.y + e.y, c.z + e.z } };
        boxes.push_back(b);

        if (first) { outSceneBounds = b; first = false; }
        else {
            outSceneBounds.min.x = std::min(outSceneBounds.min.x, b.min.x);
            outSceneBounds.min.y = std::min(outSceneBounds.min.y, b.min.y);
            outSceneBounds.min.z = std::min(outSceneBounds.min.z, b.min.z);
            outSceneBounds.max.x = std::max(outSceneBounds.max.x, b.max.x);
            outSceneBounds.max.y = std::max(outSceneBounds.max.y, b.max.y);
            outSceneBounds.max.z = std::max(outSceneBounds.max.z, b.max.z);
        }
    }
    return boxes;
}

void DrawOrientedSplitPlane(const nosp::spatial::detail::OrientedFrame& frame) {
    const float S = 3.2f;
    const Vector3 c = frame.centroid;
    const Vector3 t = frame.tangent;
    const Vector3 b = frame.bitangent;

    const Vector3 p00 = Vector3Add(Vector3Add(c, Vector3Scale(t, -S)), Vector3Scale(b, -S));
    const Vector3 p10 = Vector3Add(Vector3Add(c, Vector3Scale(t,  S)), Vector3Scale(b, -S));
    const Vector3 p11 = Vector3Add(Vector3Add(c, Vector3Scale(t,  S)), Vector3Scale(b,  S));
    const Vector3 p01 = Vector3Add(Vector3Add(c, Vector3Scale(t, -S)), Vector3Scale(b,  S));

    const Color fill = { 90, 200, 255, 60 };
    const Color edge = { 120, 225, 255, 235 };
    DrawTriangle3D(p00, p10, p11, fill);
    DrawTriangle3D(p00, p11, p01, fill);
    DrawTriangle3D(p00, p11, p10, fill);
    DrawTriangle3D(p00, p01, p11, fill);
    DrawLine3D(p00, p10, edge);
    DrawLine3D(p10, p11, edge);
    DrawLine3D(p11, p01, edge);
    DrawLine3D(p01, p00, edge);
}

void DrawOrientedFrame(const nosp::spatial::detail::OrientedFrame& frame) {
    const float L = 3.6f;
    const Vector3 c = frame.centroid;
    DrawLine3D(c, Vector3Add(c, Vector3Scale(frame.tangent, L)), RED);
    DrawLine3D(c, Vector3Add(c, Vector3Scale(frame.bitangent, L)), GREEN);
    DrawLine3D(c, Vector3Add(c, Vector3Scale(frame.normal, L)), BLUE);
    DrawSphere(c, 0.06f, YELLOW);
}

void DrawBoxes(const std::vector<BoundingBox>& boxes,
               const std::vector<std::uint8_t>& visibleFlag, bool useVisibility) {
    for (std::size_t i = 0; i < boxes.size(); ++i) {
        const Color c = useVisibility
            ? (visibleFlag[i] ? Color{ 90, 230, 140, 255 } : Color{ 255, 90, 90, 160 })
            : Color{ 60, 70, 90, 120 };
        DrawBoundingBox(boxes[i], c);
    }
}

void DrawHud(bool pcaView, const Vector3& normal, float yawDeg, float pitchDeg,
             const PCAOrientedIndex& pca, const nosp::spatial::WrapperStats& wstats,
             float headroomRad, std::size_t visible, std::size_t total) {
    char line[256];
    DrawRectangle(0, 0, kScreenW, 86, Color{ 0, 0, 0, 170 });

    if (pcaView) {
        const auto s = pca.Stats();
        std::snprintf(line, sizeof(line),
                      "PCA view  |  nodes %zu   leaves %zu   maxDepth %zu   degenerateAxisFallbacks %zu   objectsPerLeafMax %zu",
                      s.nodeCount, s.leafCount, s.maxDepthReached,
                      s.degenerateAxisFallbacks, s.objectsPerLeafMax);
        DrawText(line, 10, 6, 17, RAYWHITE);
    } else {
        std::snprintf(line, sizeof(line),
                      "Oriented wrapper view  |  normal (%.2f, %.2f, %.2f)  yaw %.0f deg  pitch %.0f deg",
                      static_cast<double>(normal.x), static_cast<double>(normal.y),
                      static_cast<double>(normal.z), static_cast<double>(yawDeg),
                      static_cast<double>(pitchDeg));
        DrawText(line, 10, 6, 17, RAYWHITE);

        std::snprintf(line, sizeof(line),
                      "candidates %zu   exactRejected %zu   inflatedObjects %zu   rotationHeadroom %.1f deg",
                      wstats.candidateCount, wstats.exactRejected, wstats.inflatedObjects,
                      static_cast<double>(headroomRad) * RAD2DEG);
        DrawText(line, 10, 32, 16, LIGHTGRAY);
    }

    std::snprintf(line, sizeof(line), "visible %zu / %zu   |   TAB: view   Q/E yaw   W/S pitch   R reset",
                  visible, total);
    DrawText(line, 10, 56, 15, GOLD);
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

} // namespace

int main() {
    BoundingBox sceneBounds{};
    const std::vector<BoundingBox> boxes = BuildScene(sceneBounds);

    PartitionConfig cfg;

    PCAOrientedIndex pca(cfg);
    pca.Build(boxes);

    Vector3 normal = { 0.0f, 0.0f, 1.0f };
    float yawRad = 0.0f;
    float pitchRad = 0.0f;

    OrientedIndex<BruteForceIndex> oriented(normal, cfg);
    oriented.Build(boxes);

    auto frame = nosp::spatial::detail::BuildFrame(sceneBounds, normal);

    bool pcaView = true;
    std::vector<std::size_t> visible;
    visible.reserve(boxes.size());
    std::vector<std::uint8_t> visibleFlag(boxes.size());

    Camera3D cam{};
    cam.position = Vector3{ 9.0f, 7.0f, 9.0f };
    cam.target = Vector3{ 0.0f, 0.0f, 0.0f };
    cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    cam.projection = CAMERA_PERSPECTIVE;

    SetConfigFlags(FLAG_MSAA_4X_HINT | FLAG_VSYNC_HINT);
    InitWindow(kScreenW, kScreenH, "NOSP OrientedSplit Demo");
    SetTargetFPS(60);

    while (!WindowShouldClose()) {
        HandleMouseOrbit(cam);

        if (IsKeyPressed(KEY_TAB)) pcaView = !pcaView;
        if (IsKeyPressed(KEY_Q)) yawRad -= 0.10f;
        if (IsKeyPressed(KEY_E)) yawRad += 0.10f;
        if (IsKeyPressed(KEY_W)) pitchRad += 0.10f;
        if (IsKeyPressed(KEY_S)) pitchRad -= 0.10f;
        if (IsKeyPressed(KEY_R)) { yawRad = 0.0f; pitchRad = 0.0f; }
        if (IsKeyPressed(KEY_ESCAPE)) break;

        // Rebuild the oriented frame + index whenever the normal changed.
        normal = { cosf(pitchRad) * sinf(yawRad),
                   sinf(pitchRad),
                   cosf(pitchRad) * cosf(yawRad) };
        frame = nosp::spatial::detail::BuildFrame(sceneBounds, normal);
        oriented.SetOrientation(normal);
        oriented.Build(boxes);

        const float aspect = static_cast<float>(kScreenW) / static_cast<float>(kScreenH);
        const Frustum fr = FrustumFromCamera(cam, aspect, kNearD, kFarD);

        std::fill(visibleFlag.begin(), visibleFlag.end(), 0u);
        visible.clear();
        if (pcaView) {
            pca.Query(fr, visible);
        } else {
            oriented.Query(fr, visible);
        }
        for (const std::size_t id : visible) {
            if (id < visibleFlag.size()) visibleFlag[id] = 1u;
        }

        const nosp::spatial::WrapperStats wstats = oriented.Stats();

        BeginDrawing();
        ClearBackground(Color{ 24, 26, 30, 255 });

        BeginMode3D(cam);
        DrawGrid(24, 1.0f);

        DrawBoxes(boxes, visibleFlag, /*useVisibility=*/true);

        if (pcaView) {
            // Draw PCA node boxes depth-colored (internal nodes only).
            const auto nodes = pca.Nodes();
            std::function<void(std::uint32_t, int)> drawNode = [&](std::uint32_t idx, int depth) {
                if (idx >= nodes.size()) return;
                const auto& n = nodes[idx];
                if (n.count != 0) return; // leaf: geometry already drawn
                const Color c = kDepthColors[depth % 6];
                DrawBoundingBox(n.box, c);
                const Vector3 center = {
                    (n.box.min.x + n.box.max.x) * 0.5f,
                    (n.box.min.y + n.box.max.y) * 0.5f,
                    (n.box.min.z + n.box.max.z) * 0.5f
                };
                Vector3 dir = { 0.0f, 0.0f, 0.0f };
                const int ax = n.axis & 3u;
                if (ax == 0) dir.x = 1.0f;
                else if (ax == 1) dir.y = 1.0f;
                else dir.z = 1.0f;
                const float ext = (ax == 0) ? (n.box.max.x - n.box.min.x) * 0.5f
                               : (ax == 1) ? (n.box.max.y - n.box.min.y) * 0.5f
                                           : (n.box.max.z - n.box.min.z) * 0.5f;
                DrawLine3D(Vector3Add(center, Vector3Scale(dir, -ext)),
                           Vector3Add(center, Vector3Scale(dir,  ext)), c);
                drawNode(n.childOrFirst, depth + 1);
                drawNode(n.childOrFirst + 1, depth + 1);
            };
            drawNode(0, 0);
        } else {
            DrawOrientedFrame(frame);
            DrawOrientedSplitPlane(frame);
        }

        EndMode3D();

        DrawHud(pcaView, normal, yawRad * RAD2DEG, pitchRad * RAD2DEG,
                pca, wstats, frame.rotationHeadroomRadians, visible.size(), boxes.size());
        DrawFPS(kScreenW - 90, 10);
        EndDrawing();
    }

    CloseWindow();
    return 0;
}

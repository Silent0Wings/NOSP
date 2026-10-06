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
//
// Usage: nosp_oriented_split_demo [--smoke <frames>]
//   --smoke N  run N frames, then take the clean-exit path and
//              print "SMOKE OK" to stdout.

#include "nosp/spatial/MeshSplitter.hpp"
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
#include <cstdlib>
#include <cstring>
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

std::vector<BoundingBox> BuildBoxesFromTriangles(const std::vector<Triangle>& tris, BoundingBox& outSceneBounds) {
    std::vector<BoundingBox> boxes;
    boxes.reserve(tris.size());
    bool first = true;

    for (const Triangle& t : tris) {
        const Vector3 vs[3] = { t.v0, t.v1, t.v2 };
        Vector3 minP = vs[0];
        Vector3 maxP = vs[0];
        for (int i = 1; i < 3; ++i) {
            minP.x = std::min(minP.x, vs[i].x); minP.y = std::min(minP.y, vs[i].y); minP.z = std::min(minP.z, vs[i].z);
            maxP.x = std::max(maxP.x, vs[i].x); maxP.y = std::max(maxP.y, vs[i].y); maxP.z = std::max(maxP.z, vs[i].z);
        }
        const BoundingBox b = { minP, maxP };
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

void DrawOrientedBox(const BoundingBox& localBox, const nosp::spatial::detail::OrientedFrame& frame, Color color) {
    const Vector3 c[8] = {
        nosp::spatial::detail::ToWorldPoint({ localBox.min.x, localBox.min.y, localBox.min.z }, frame),
        nosp::spatial::detail::ToWorldPoint({ localBox.max.x, localBox.min.y, localBox.min.z }, frame),
        nosp::spatial::detail::ToWorldPoint({ localBox.max.x, localBox.max.y, localBox.min.z }, frame),
        nosp::spatial::detail::ToWorldPoint({ localBox.min.x, localBox.max.y, localBox.min.z }, frame),
        nosp::spatial::detail::ToWorldPoint({ localBox.min.x, localBox.min.y, localBox.max.z }, frame),
        nosp::spatial::detail::ToWorldPoint({ localBox.max.x, localBox.min.y, localBox.max.z }, frame),
        nosp::spatial::detail::ToWorldPoint({ localBox.max.x, localBox.max.y, localBox.max.z }, frame),
        nosp::spatial::detail::ToWorldPoint({ localBox.min.x, localBox.max.y, localBox.max.z }, frame)
    };

    DrawLine3D(c[0], c[1], color); DrawLine3D(c[1], c[2], color); DrawLine3D(c[2], c[3], color); DrawLine3D(c[3], c[0], color);
    DrawLine3D(c[4], c[5], color); DrawLine3D(c[5], c[6], color); DrawLine3D(c[6], c[7], color); DrawLine3D(c[7], c[4], color);
    DrawLine3D(c[0], c[4], color); DrawLine3D(c[1], c[5], color); DrawLine3D(c[2], c[6], color); DrawLine3D(c[3], c[7], color);
}

struct PartitionLocalBoxes {
    BoundingBox overall{};
    BoundingBox leftSide{};   // -Z local side
    BoundingBox rightSide{};  // +Z local side
    bool hasLeft = false;
    bool hasRight = false;
};

PartitionLocalBoxes ComputePartitionLocalBoxes(const std::vector<BoundingBox>& worldBoxes,
                                                const nosp::spatial::detail::OrientedFrame& frame) {
    PartitionLocalBoxes res{};
    bool firstOverall = true;
    for (const auto& wbox : worldBoxes) {
        const BoundingBox lbox = nosp::spatial::detail::ToLocalAabb(wbox, frame);
        if (firstOverall) {
            res.overall = lbox;
            firstOverall = false;
        } else {
            res.overall.min.x = std::min(res.overall.min.x, lbox.min.x);
            res.overall.min.y = std::min(res.overall.min.y, lbox.min.y);
            res.overall.min.z = std::min(res.overall.min.z, lbox.min.z);
            res.overall.max.x = std::max(res.overall.max.x, lbox.max.x);
            res.overall.max.y = std::max(res.overall.max.y, lbox.max.y);
            res.overall.max.z = std::max(res.overall.max.z, lbox.max.z);
        }

        if (lbox.min.z <= 0.0f) {
            BoundingBox leftSub = lbox;
            leftSub.max.z = std::min(leftSub.max.z, 0.0f);
            if (!res.hasLeft) {
                res.leftSide = leftSub;
                res.hasLeft = true;
            } else {
                res.leftSide.min.x = std::min(res.leftSide.min.x, leftSub.min.x);
                res.leftSide.min.y = std::min(res.leftSide.min.y, leftSub.min.y);
                res.leftSide.min.z = std::min(res.leftSide.min.z, leftSub.min.z);
                res.leftSide.max.x = std::max(res.leftSide.max.x, leftSub.max.x);
                res.leftSide.max.y = std::max(res.leftSide.max.y, leftSub.max.y);
                res.leftSide.max.z = std::max(res.leftSide.max.z, leftSub.max.z);
            }
        }
        if (lbox.max.z >= 0.0f) {
            BoundingBox rightSub = lbox;
            rightSub.min.z = std::max(rightSub.min.z, 0.0f);
            if (!res.hasRight) {
                res.rightSide = rightSub;
                res.hasRight = true;
            } else {
                res.rightSide.min.x = std::min(res.rightSide.min.x, rightSub.min.x);
                res.rightSide.min.y = std::min(res.rightSide.min.y, rightSub.min.y);
                res.rightSide.min.z = std::min(res.rightSide.min.z, rightSub.min.z);
                res.rightSide.max.x = std::max(res.rightSide.max.x, rightSub.max.x);
                res.rightSide.max.y = std::max(res.rightSide.max.y, rightSub.max.y);
                res.rightSide.max.z = std::max(res.rightSide.max.z, rightSub.max.z);
            }
        }
    }
    return res;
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

void DrawHud(bool pcaView, bool showBoxes, const Vector3& normal, float yawDeg, float pitchDeg,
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

    std::snprintf(line, sizeof(line), "visible %zu / %zu   |   TAB: view   B: boxes (%s)   Q/E: yaw   W/S: pitch   R: reset",
                  visible, total, showBoxes ? "ON" : "OFF");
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

void DrawSceneGeometry(const std::vector<Triangle>& tris, const nosp::spatial::detail::OrientedFrame& frame) {
    const Color kColLeft = { 120, 190, 255, 255 };  // -Z local side
    const Color kColRight = { 255, 170, 90, 255 }; // +Z local side
    for (const auto& t : tris) {
        const Vector3 center = { (t.v0.x + t.v1.x + t.v2.x) * (1.0f / 3.0f),
                                 (t.v0.y + t.v1.y + t.v2.y) * (1.0f / 3.0f),
                                 (t.v0.z + t.v1.z + t.v2.z) * (1.0f / 3.0f) };
        const float dot = Vector3DotProduct(Vector3Subtract(center, frame.centroid), frame.normal);
        const Color col = (dot <= 0.0f) ? kColLeft : kColRight;
        DrawTriangle3D(t.v0, t.v1, t.v2, col);
        DrawTriangle3D(t.v0, t.v2, t.v1, col);
    }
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
    BoundingBox sceneBounds{};
    const std::vector<BoundingBox> boxes = BuildBoxesFromTriangles(tris, sceneBounds);

    PartitionConfig cfg;

    PCAOrientedIndex pca(cfg);
    pca.Build(boxes);

    Vector3 normal = { 0.0f, 0.0f, 1.0f };
    float yawRad = 0.0f;
    float pitchRad = 0.0f;

    OrientedIndex<BruteForceIndex> oriented(normal, cfg);
    oriented.Build(boxes);

    auto frame = nosp::spatial::detail::BuildFrame(sceneBounds, normal);

    bool pcaView = false; // default to Oriented wrapper view so plane & rotated partition are active
    bool showBoxes = false;
    int frameIdx = 0;
    std::vector<std::size_t> visible;
    visible.reserve(boxes.size());
    std::vector<std::uint8_t> visibleFlag(boxes.size());

    Camera3D cam{};
    cam.position = Vector3{ 5.0f, 4.0f, 5.0f };
    cam.target = Vector3{ 0.0f, 0.0f, 0.0f };
    cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    cam.projection = CAMERA_PERSPECTIVE;

    SetConfigFlags(FLAG_MSAA_4X_HINT | FLAG_VSYNC_HINT);
    InitWindow(kScreenW, kScreenH, "NOSP OrientedSplit Demo");
    SetTargetFPS(60);

    Model bunnyModel = BuildModelFromTriangles(tris);

    while (!WindowShouldClose()) {
        HandleMouseOrbit(cam);

        const float dt = GetFrameTime();
        if (IsKeyPressed(KEY_TAB)) pcaView = !pcaView;
        if (IsKeyPressed(KEY_B)) showBoxes = !showBoxes;

        // Continuous smooth rotation while holding keys
        if (IsKeyDown(KEY_Q)) yawRad -= 1.5f * dt;
        if (IsKeyDown(KEY_E)) yawRad += 1.5f * dt;
        if (IsKeyDown(KEY_W)) pitchRad += 1.5f * dt;
        if (IsKeyDown(KEY_S)) pitchRad -= 1.5f * dt;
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

        // Render side-classified 3D Stanford Bunny geometry with wireframe overlay
        DrawSceneGeometry(tris, frame);
        DrawModelWires(bunnyModel, Vector3{ 0, 0, 0 }, 1.0f, Color{ 40, 60, 100, 180 });

        if (showBoxes) {
            DrawBoxes(boxes, visibleFlag, /*useVisibility=*/true);
        }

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

            // Render live rotating Oriented Bounding Box (OBB) & side-partition bounding boxes
            PartitionLocalBoxes pboxes = ComputePartitionLocalBoxes(boxes, frame);
            DrawOrientedBox(pboxes.overall, frame, Color{ 255, 235, 100, 220 }); // Rotated overall OBB
            if (pboxes.hasLeft) DrawOrientedBox(pboxes.leftSide, frame, Color{ 90, 200, 255, 255 }); // -Z side partition box
            if (pboxes.hasRight) DrawOrientedBox(pboxes.rightSide, frame, Color{ 255, 160, 60, 255 }); // +Z side partition box
        }

        EndMode3D();

        DrawHud(pcaView, showBoxes, normal, yawRad * RAD2DEG, pitchRad * RAD2DEG,
                pca, wstats, frame.rotationHeadroomRadians, visible.size(), boxes.size());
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



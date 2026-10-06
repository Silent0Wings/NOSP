// ViewpointProfilerDemo: interactive visualization of nosp::camera's viewpoint
// metric profiler. As the camera orbits a scene it shows, in real time:
//   * the profiler's M x M frustum ray grid (subsampled lines, hit/miss colored),
//   * a depth/hit heat map over that grid,
//   * a continuous split-plane cost curve (t in [0.1, 0.9] per axis) with the
//     best-split marker, plus orbit sample points colored by winning axis.
//
// Controls:
//   MOUSE drag : orbit          wheel : zoom
//   R          : resample current viewpoint (new deterministic jitter seed)
//   SPACE      : pause the automatic orbit
//   G          : cycle grid resolution 16 -> 32 -> 64
//   UP / DOWN  : raise / lower the orbit sample-density count
//   ESC        : quit
//
// Usage: nosp_viewpoint_profiler_demo [--smoke <frames>]
//   --smoke N  run N frames, then take the clean-exit path (unload model,
//              CloseWindow) and print "SMOKE OK" to stdout.
//
// Contract notes:
//   * The ray grid vector and BOTH RayHit scratch buffers are reserved once
//     before the frame loop and only resized when the grid resolution grows -
//     GenerateRayGrid/ProfileViewpoint never allocate themselves, so per-frame
//     allocation is a defect here.
//   * The split cost curve is a pure function of the current viewpoint, so it
//     is cached and recomputed only when the camera, grid resolution, aspect,
//     or jitter seed changes (see the cache-key comparison in the loop).
//   * This TU implements its own median-split FlatBVH builder because the
//     nosp_viewpoint_profiler_demo target does not link SplitConstrainedBuilder
//     (or MeshSplitter); the 51 candidate forced-root trees are precomputed once
//     at startup since they depend only on the (static) scene, not the camera.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include "raylib.h"
#include "raymath.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <limits>
#include <random>
#include <span>
#include <vector>

namespace {

constexpr int kScreenW = 1400;
constexpr int kScreenH = 800;
constexpr std::uint32_t kSeed = 20261021u;
constexpr float kNearD = 0.1f;
constexpr float kFarD = 6.0f;

constexpr int kCurveSamples = 17;          // ~17 t samples in [0.1, 0.9]
constexpr float kTMin = 0.1f;
constexpr float kTMax = 0.9f;
constexpr std::uint32_t kMaxGridRes = 128; // matches profiler's clamp ceiling

constexpr Color kAxisColors[3] = {
    { 255, 90, 90, 255 },   // X
    { 90, 220, 120, 255 },  // Y
    { 90, 150, 255, 255 },  // Z
};

using nosp::camera::OrbitPose;
using nosp::camera::OrbitRig;
using nosp::camera::ViewpointMetricProfiler;
using nosp::camera::ViewpointMetrics;
using nosp::camera::ViewpointProfilerConfig;
using nosp::spatial::BvhNode;
using nosp::spatial::FlatBVH;
using nosp::spatial::RayHit;
using nosp::spatial::Triangle;

/// Cached split-cost curve: primaryCost for each axis over the t samples,
/// plus the global best split (axis + sample).
struct SplitCurve {
    std::array<double, kCurveSamples> cost[3] = {};
    double bestCost = std::numeric_limits<double>::infinity();
    int bestAxis = 0;
    int bestSample = 0;
};

const char* AxisName(int axis) {
    return axis == 0 ? "X" : (axis == 1 ? "Y" : "Z");
}

[[nodiscard]] float SampleT(int s) {
    return kTMin + static_cast<float>(s) * ((kTMax - kTMin) / static_cast<float>(kCurveSamples - 1));
}

[[nodiscard]] Vector3 BoxCenter(const BoundingBox& b) {
    return { (b.min.x + b.max.x) * 0.5f, (b.min.y + b.max.y) * 0.5f, (b.min.z + b.max.z) * 0.5f };
}

[[nodiscard]] float AxisOffset(const BoundingBox& b, int axis, float t) {
    const float mn = axis == 0 ? b.min.x : (axis == 1 ? b.min.y : b.min.z);
    const float mx = axis == 0 ? b.max.x : (axis == 1 ? b.max.y : b.max.z);
    return mn + t * (mx - mn);
}

[[nodiscard]] Vector3 Centroid(const Triangle& t) {
    return {
        (t.v0.x + t.v1.x + t.v2.x) * (1.0f / 3.0f),
        (t.v0.y + t.v1.y + t.v2.y) * (1.0f / 3.0f),
        (t.v0.z + t.v1.z + t.v2.z) * (1.0f / 3.0f),
    };
}

[[nodiscard]] float CentroidAxis(const Vector3& c, int axis) {
    return axis == 0 ? c.x : (axis == 1 ? c.y : c.z);
}

[[nodiscard]] int DominantAxis(const BoundingBox& b) {
    const float dx = b.max.x - b.min.x;
    const float dy = b.max.y - b.min.y;
    const float dz = b.max.z - b.min.z;
    if (dx >= dy && dx >= dz) return 0;
    if (dy >= dz) return 1;
    return 2;
}

void ExpandBox(BoundingBox& b, bool& seen, Vector3 v) {
    if (!seen) {
        b.min = v;
        b.max = v;
        seen = true;
        return;
    }
    b.min.x = std::min(b.min.x, v.x);
    b.min.y = std::min(b.min.y, v.y);
    b.min.z = std::min(b.min.z, v.z);
    b.max.x = std::max(b.max.x, v.x);
    b.max.y = std::max(b.max.y, v.y);
    b.max.z = std::max(b.max.z, v.z);
}

[[nodiscard]] BoundingBox ComputeSceneBounds(const std::vector<Triangle>& tris) {
    BoundingBox b{};
    bool seen = false;
    for (const Triangle& t : tris) {
        ExpandBox(b, seen, t.v0);
        ExpandBox(b, seen, t.v1);
        ExpandBox(b, seen, t.v2);
    }
    return b;
}

// ---------------------------------------------------------------------------
// Scene loading: bunny.obj.txt at a few relative paths, else a deterministic
// two-cluster synthetic scene (same approach as PartitionGizmoDemo).
// ---------------------------------------------------------------------------
[[nodiscard]] std::vector<Triangle> BuildSyntheticScene() {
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

[[nodiscard]] std::vector<Triangle> LoadBunnyOrSyntheticScene() {
    const char* paths[] = {
        "external/3d/bunny.obj.txt",
        "../external/3d/bunny.obj.txt",
        "../../external/3d/bunny.obj.txt",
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
                verts.push_back({ x, y, z });
            }
        } else if (line[0] == 'f' && line[1] == ' ') {
            int v1, v2, v3;
            if (std::sscanf(line + 2, "%d %d %d", &v1, &v2, &v3) == 3 &&
                v1 > 0 && v2 > 0 && v3 > 0 &&
                static_cast<std::size_t>(v1) <= verts.size() &&
                static_cast<std::size_t>(v2) <= verts.size() &&
                static_cast<std::size_t>(v3) <= verts.size()) {
                tris.push_back({ verts[v1 - 1], verts[v2 - 1], verts[v3 - 1] });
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
    const Vector3 center = BoxCenter({ minP, maxP });
    const float extent = std::max({ maxP.x - minP.x, maxP.y - minP.y, maxP.z - minP.z });
    const float scale = (extent > 1e-6f) ? (3.0f / extent) : 1.0f;

    for (auto& t : tris) {
        t.v0 = { (t.v0.x - center.x) * scale, (t.v0.y - center.y) * scale, (t.v0.z - center.z) * scale };
        t.v1 = { (t.v1.x - center.x) * scale, (t.v1.y - center.y) * scale, (t.v1.z - center.z) * scale };
        t.v2 = { (t.v2.x - center.x) * scale, (t.v2.y - center.y) * scale, (t.v2.z - center.z) * scale };
    }
    return tris;
}

// ---------------------------------------------------------------------------
// FlatBVH builder (median split). This TU cannot link SplitConstrainedBuilder,
// so it builds the kernel's preorder layout itself: every internal node stores
// its left child's index and the right child sits at leftOrFirst + 1 (the
// "sibling-adjacent" contract the traversal kernel relies on).
// ---------------------------------------------------------------------------
struct FlatBvhBuilder {
    std::uint16_t leafSize = 4;
    std::uint16_t maxDepth = 40;

    // Scratch (capacity persists across builds; contents rewritten each build).
    std::vector<std::uint32_t> indices;
    std::vector<Vector3> centroids;
    std::vector<BvhNode> nodes;
    std::vector<std::uint32_t> primIndices;

    void Prepare(std::span<const Triangle> tris) {
        const std::size_t n = tris.size();
        if (indices.size() < n) indices.resize(n);
        if (centroids.size() < n) centroids.resize(n);
        for (std::size_t i = 0; i < n; ++i) {
            indices[i] = static_cast<std::uint32_t>(i);
            centroids[i] = Centroid(tris[i]);
        }
        nodes.clear();
        primIndices.clear();
        if (n > 0) nodes.reserve(2 * n - 1);
    }

    [[nodiscard]] FlatBVH CopyOut() const {
        FlatBVH out;
        out.nodes = nodes;
        out.primIndices = primIndices;
        return out;
    }

    [[nodiscard]] BoundingBox RangeBounds(std::span<const Triangle> tris,
                                          std::uint32_t first, std::uint32_t count) const {
        BoundingBox b{};
        bool seen = false;
        for (std::uint32_t k = 0; k < count; ++k) {
            const Triangle& t = tris[indices[first + k]];
            ExpandBox(b, seen, t.v0);
            ExpandBox(b, seen, t.v1);
            ExpandBox(b, seen, t.v2);
        }
        return b;
    }

    // Object-median split by centroid along the node's dominant axis.
    void Emit(std::span<const Triangle> tris, std::uint32_t slot,
              std::uint32_t first, std::uint32_t count, std::uint32_t depth) {
        const BoundingBox box = RangeBounds(tris, first, count);
        const int axis = DominantAxis(box);
        if (count <= leafSize || depth >= maxDepth) {
            nodes[slot] = { box, first, static_cast<std::uint16_t>(count),
                            static_cast<std::uint8_t>(axis), 0 };
            return;
        }

        auto begin = indices.begin() + static_cast<std::ptrdiff_t>(first);
        auto mid = begin + static_cast<std::ptrdiff_t>(count / 2);
        auto end = begin + static_cast<std::ptrdiff_t>(count);
        std::nth_element(begin, mid, end, [&](std::uint32_t a, std::uint32_t b) {
            return CentroidAxis(centroids[a], axis) < CentroidAxis(centroids[b], axis);
        });

        const std::uint32_t leftCount = count / 2; // >= 1 because count > leafSize >= 1
        const std::uint32_t leftSlot = static_cast<std::uint32_t>(nodes.size());
        nodes.push_back(BvhNode{});
        nodes.push_back(BvhNode{});
        nodes[slot] = { box, leftSlot, 0, static_cast<std::uint8_t>(axis), 0 };

        Emit(tris, leftSlot, first, leftCount, depth + 1);
        Emit(tris, leftSlot + 1, first + leftCount, count - leftCount, depth + 1);
    }

    // Root split forced to an axis-aligned plane at offset d; children then
    // recurse with the standard median split (only the root decision varies,
    // mirroring BuildWithSplit's contract). A degenerate plane (one empty side)
    // collapses to a single leaf rather than a childless internal node.
    void EmitForcedRoot(std::span<const Triangle> tris, std::uint32_t slot,
                        std::uint32_t first, std::uint32_t count, std::uint32_t depth,
                        int axis, float d) {
        const BoundingBox box = RangeBounds(tris, first, count);
        const int domAxis = DominantAxis(box);
        if (count <= leafSize || depth >= maxDepth) {
            nodes[slot] = { box, first, static_cast<std::uint16_t>(count),
                            static_cast<std::uint8_t>(domAxis), 0 };
            return;
        }

        auto begin = indices.begin() + static_cast<std::ptrdiff_t>(first);
        auto end = begin + static_cast<std::ptrdiff_t>(count);
        auto mid = std::partition(begin, end, [&](std::uint32_t idx) {
            return CentroidAxis(centroids[idx], axis) < d;
        });
        const std::uint32_t leftCount = static_cast<std::uint32_t>(mid - begin);

        if (leftCount == 0 || leftCount == count) {
            nodes[slot] = { box, first, static_cast<std::uint16_t>(count),
                            static_cast<std::uint8_t>(domAxis), 0 };
            return;
        }

        const std::uint32_t leftSlot = static_cast<std::uint32_t>(nodes.size());
        nodes.push_back(BvhNode{});
        nodes.push_back(BvhNode{});
        nodes[slot] = { box, leftSlot, 0, static_cast<std::uint8_t>(axis), 0 };

        Emit(tris, leftSlot, first, leftCount, depth + 1);
        Emit(tris, leftSlot + 1, first + leftCount, count - leftCount, depth + 1);
    }

    [[nodiscard]] FlatBVH Build(std::span<const Triangle> tris) {
        Prepare(tris);
        if (!tris.empty()) {
            nodes.push_back(BvhNode{});
            Emit(tris, 0, 0, static_cast<std::uint32_t>(tris.size()), 0);
        }
        primIndices.assign(indices.begin(), indices.begin() + static_cast<std::ptrdiff_t>(tris.size()));
        return CopyOut();
    }

    [[nodiscard]] FlatBVH BuildForcedRoot(std::span<const Triangle> tris, int axis, float d) {
        Prepare(tris);
        if (!tris.empty()) {
            nodes.push_back(BvhNode{});
            EmitForcedRoot(tris, 0, 0, static_cast<std::uint32_t>(tris.size()), 0, axis, d);
        }
        primIndices.assign(indices.begin(), indices.begin() + static_cast<std::ptrdiff_t>(tris.size()));
        return CopyOut();
    }
};

// ---------------------------------------------------------------------------
// Rendering helpers (raylib draw calls; each guards on IsWindowReady()).
// ---------------------------------------------------------------------------
[[nodiscard]] Model BuildModelFromTriangles(const std::vector<Triangle>& tris) {
    Mesh mesh{}; // value-init zeroes every member (pointers null, counts 0)
    mesh.vertexCount = static_cast<int>(tris.size() * 3);
    mesh.triangleCount = static_cast<int>(tris.size());

    mesh.vertices = static_cast<float*>(RL_MALLOC(mesh.vertexCount * 3 * sizeof(float)));
    mesh.normals = static_cast<float*>(RL_MALLOC(mesh.vertexCount * 3 * sizeof(float)));

    for (std::size_t i = 0; i < tris.size(); ++i) {
        const Triangle& t = tris[i];
        mesh.vertices[i * 9 + 0] = t.v0.x; mesh.vertices[i * 9 + 1] = t.v0.y; mesh.vertices[i * 9 + 2] = t.v0.z;
        mesh.vertices[i * 9 + 3] = t.v1.x; mesh.vertices[i * 9 + 4] = t.v1.y; mesh.vertices[i * 9 + 5] = t.v1.z;
        mesh.vertices[i * 9 + 6] = t.v2.x; mesh.vertices[i * 9 + 7] = t.v2.y; mesh.vertices[i * 9 + 8] = t.v2.z;

        const Vector3 n = Vector3Normalize(Vector3CrossProduct(
            Vector3Subtract(t.v1, t.v0), Vector3Subtract(t.v2, t.v0)));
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
    if (IsMouseButtonDown(MOUSE_BUTTON_LEFT) || IsMouseButtonDown(MOUSE_BUTTON_RIGHT) ||
        IsMouseButtonDown(MOUSE_BUTTON_MIDDLE)) {
        const Vector2 delta = GetMouseDelta();
        if (delta.x != 0.0f || delta.y != 0.0f) {
            Vector3 v = Vector3Subtract(cam.position, cam.target);
            float radius = Vector3Length(v);
            if (radius < 1e-4f) radius = 1e-4f;
            float yaw = std::atan2(v.z, v.x) - delta.x * 0.005f;
            float pitch = std::asin(std::clamp(v.y / radius, -0.999f, 0.999f)) + delta.y * 0.005f;
            pitch = std::clamp(pitch, -1.4f, 1.4f);
            cam.position = {
                cam.target.x + radius * std::cos(pitch) * std::cos(yaw),
                cam.target.y + radius * std::sin(pitch),
                cam.target.z + radius * std::cos(pitch) * std::sin(yaw),
            };
        }
    }
    const float wheel = GetMouseWheelMove();
    if (wheel != 0.0f) {
        Vector3 v = Vector3Subtract(cam.position, cam.target);
        float radius = Vector3Length(v);
        radius = std::max(0.2f, radius - wheel * 0.4f);
        const Vector3 dir = Vector3Normalize(v);
        cam.position = Vector3Add(cam.target, Vector3Scale(dir, radius));
    }
}

[[nodiscard]] bool CameraEqual(const Camera3D& a, const Camera3D& b) {
    return a.position.x == b.position.x && a.position.y == b.position.y && a.position.z == b.position.z &&
           a.target.x == b.target.x && a.target.y == b.target.y && a.target.z == b.target.z &&
           a.up.x == b.up.x && a.up.y == b.up.y && a.up.z == b.up.z &&
           a.fovy == b.fovy && a.projection == b.projection;
}

// --- 3D overlays ------------------------------------------------------------

void DrawFrustumWireframe(const Camera3D& cam, float aspect, float nearD, float farD, Color color) {
    if (!IsWindowReady()) return;
    const Vector3 f = Vector3Normalize(Vector3Subtract(cam.target, cam.position));
    const Vector3 r = Vector3Normalize(Vector3CrossProduct(f, cam.up));
    const Vector3 u = Vector3CrossProduct(r, f);
    const float tanHalfV = std::tan(cam.fovy * DEG2RAD * 0.5f);
    const float tanHalfH = tanHalfV * aspect;

    const Vector3 nC = Vector3Add(cam.position, Vector3Scale(f, nearD));
    const Vector3 fC = Vector3Add(cam.position, Vector3Scale(f, farD));
    const Vector3 rN = Vector3Scale(r, tanHalfH * nearD);
    const Vector3 uN = Vector3Scale(u, tanHalfV * nearD);
    const Vector3 rF = Vector3Scale(r, tanHalfH * farD);
    const Vector3 uF = Vector3Scale(u, tanHalfV * farD);

    Vector3 n[4] = {
        Vector3Add(Vector3Add(nC, rN), uN),
        Vector3Add(Vector3Subtract(nC, rN), uN),
        Vector3Subtract(Vector3Subtract(nC, rN), uN),
        Vector3Subtract(Vector3Add(nC, rN), uN),
    };
    Vector3 fr[4] = {
        Vector3Add(Vector3Add(fC, rF), uF),
        Vector3Add(Vector3Subtract(fC, rF), uF),
        Vector3Subtract(Vector3Subtract(fC, rF), uF),
        Vector3Subtract(Vector3Add(fC, rF), uF),
    };

    for (int i = 0; i < 4; ++i) {
        DrawLine3D(n[i], n[(i + 1) % 4], color);
        DrawLine3D(fr[i], fr[(i + 1) % 4], color);
        DrawLine3D(n[i], fr[i], color);
    }
}

void DrawRayGridLines(std::span<const Ray> rays, std::span<const RayHit> hits,
                      std::uint32_t gridRes, float rayLen) {
    if (!IsWindowReady()) return;
    if (rays.empty() || hits.size() < rays.size()) return;

    // Subsample to at most a few hundred lines regardless of M (16 -> 256 lines,
    // 32 -> 256, 64 -> 256 at stride 1/2/4).
    const int stride = std::max(1, static_cast<int>(std::ceil(static_cast<float>(gridRes) / 20.0f)));
    const Color kHit = { 80, 230, 120, 160 };
    const Color kMiss = { 150, 95, 95, 110 };

    for (std::uint32_t j = 0; j < gridRes; j += static_cast<std::uint32_t>(stride)) {
        for (std::uint32_t i = 0; i < gridRes; i += static_cast<std::uint32_t>(stride)) {
            const std::size_t idx = static_cast<std::size_t>(j) * gridRes + i;
            const Ray& ray = rays[idx];
            const Vector3 end = Vector3Add(ray.position, Vector3Scale(ray.direction, rayLen));
            const Color c = (hits[idx].t >= 0.0f) ? kHit : kMiss;
            DrawLine3D(ray.position, end, c);
        }
    }
}

void DrawOrbitPoints(const std::vector<OrbitPose>& poses, const std::vector<int>& bestAxis) {
    if (!IsWindowReady()) return;
    for (std::size_t i = 0; i < poses.size(); ++i) {
        // Color by which axis won the coarse per-pose split scan (single
        // neutral color when the scan was not computed).
        const Color c = (i < bestAxis.size() && bestAxis[i] >= 0 && bestAxis[i] < 3)
                            ? kAxisColors[bestAxis[i]]
                            : Color{ 150, 155, 170, 255 };
        DrawSphere(poses[i].position, 0.045f, c);
    }
}

// --- 2D panels --------------------------------------------------------------

[[nodiscard]] double CurveMin(const SplitCurve& c) {
    double m = std::numeric_limits<double>::infinity();
    for (int axis = 0; axis < 3; ++axis)
        for (int s = 0; s < kCurveSamples; ++s) m = std::min(m, c.cost[axis][s]);
    return m;
}

[[nodiscard]] double CurveMax(const SplitCurve& c) {
    double m = 0.0;
    for (int axis = 0; axis < 3; ++axis)
        for (int s = 0; s < kCurveSamples; ++s) m = std::max(m, c.cost[axis][s]);
    return m;
}

void DrawCurvePanel(const SplitCurve& curve, int x, int y, int w, int h) {
    if (!IsWindowReady()) return;
    DrawRectangle(x, y, w, h, Color{ 18, 20, 26, 235 });
    DrawRectangleLines(x, y, w, h, Color{ 90, 100, 120, 255 });
    DrawText("Split-plane cost curve  Ct*box + Ci*tri", x + 10, y + 6, 15, Color{ 200, 205, 215, 255 });

    const int leftMargin = 52, rightMargin = 14, topMargin = 32, bottomMargin = 26;
    const int plotX = x + leftMargin;
    const int plotY = y + topMargin;
    const int plotW = w - leftMargin - rightMargin;
    const int plotH = h - topMargin - bottomMargin;

    const double cMin = CurveMin(curve);
    double cMax = CurveMax(curve);
    if (cMax <= cMin) cMax = cMin + 1.0;

    auto mapX = [&](float t) {
        return static_cast<float>(plotX) + (t - kTMin) / (kTMax - kTMin) * static_cast<float>(plotW);
    };
    auto mapY = [&](double c) {
        return static_cast<float>(plotY + plotH) -
               static_cast<float>((c - cMin) / (cMax - cMin)) * static_cast<float>(plotH);
    };

    // Axes.
    DrawLineV({ static_cast<float>(plotX), static_cast<float>(plotY) },
              { static_cast<float>(plotX), static_cast<float>(plotY + plotH) }, Color{ 120, 130, 150, 255 });
    DrawLineV({ static_cast<float>(plotX), static_cast<float>(plotY + plotH) },
              { static_cast<float>(plotX + plotW), static_cast<float>(plotY + plotH) }, Color{ 120, 130, 150, 255 });

    // X tick labels (t values).
    char label[32];
    for (int k = 0; k < 5; ++k) {
        const float t = 0.1f + 0.2f * static_cast<float>(k);
        const int tx = static_cast<int>(mapX(t));
        DrawLineV({ static_cast<float>(tx), static_cast<float>(plotY + plotH) },
                  { static_cast<float>(tx), static_cast<float>(plotY + plotH + 4) }, Color{ 120, 130, 150, 255 });
        std::snprintf(label, sizeof(label), "%.1f", t);
        DrawText(label, tx - 8, plotY + plotH + 7, 12, Color{ 160, 168, 185, 255 });
    }

    // Y tick labels (cost values).
    for (int k = 0; k < 3; ++k) {
        const double c = cMin + (cMax - cMin) * static_cast<double>(k) / 2.0;
        const int ty = static_cast<int>(mapY(c));
        std::snprintf(label, sizeof(label), "%.0f", c);
        DrawText(label, x + 4, ty - 6, 12, Color{ 160, 168, 185, 255 });
        DrawLineV({ static_cast<float>(plotX - 4), static_cast<float>(ty) },
                  { static_cast<float>(plotX), static_cast<float>(ty) }, Color{ 120, 130, 150, 255 });
    }

    // Three colored polylines.
    for (int axis = 0; axis < 3; ++axis) {
        for (int s = 1; s < kCurveSamples; ++s) {
            DrawLineV({ mapX(SampleT(s - 1)), mapY(curve.cost[axis][s - 1]) },
                      { mapX(SampleT(s)), mapY(curve.cost[axis][s]) }, kAxisColors[axis]);
        }
    }

    // Best-split marker + winning axis label.
    const float bestT = SampleT(curve.bestSample);
    const float bx = mapX(bestT);
    const float by = mapY(curve.bestCost);
    DrawLineV({ bx, static_cast<float>(plotY) }, { bx, static_cast<float>(plotY + plotH) },
              Color{ 255, 220, 90, 90 });
    DrawCircleV({ bx, by }, 5.0f, Color{ 255, 220, 90, 255 });
    std::snprintf(label, sizeof(label), "best: %s @ t=%.2f", AxisName(curve.bestAxis), bestT);
    DrawText(label, x + leftMargin + 6, plotY + 4, 14, Color{ 255, 220, 90, 255 });
}

void DrawHeatMap(std::span<const RayHit> hits, std::uint32_t gridRes,
                 int x, int y, int w, int h, float depthScale) {
    if (!IsWindowReady()) return;
    DrawRectangle(x, y, w, h, Color{ 14, 16, 20, 235 });
    DrawRectangleLines(x, y, w, h, Color{ 90, 100, 120, 255 });
    DrawText("Hit heat map", x + 8, y + 6, 14, Color{ 200, 205, 215, 255 });

    const int pad = 26;
    const int gx = x + 8;
    const int gy = y + pad;
    const int gw = w - 16;
    const int gh = h - pad - 8;

    const float cellW = static_cast<float>(gw) / static_cast<float>(gridRes);
    const float cellH = static_cast<float>(gh) / static_cast<float>(gridRes);
    const float scale = (depthScale > 1e-6f) ? depthScale : 1.0f;

    for (std::uint32_t j = 0; j < gridRes; ++j) {
        for (std::uint32_t i = 0; i < gridRes; ++i) {
            const RayHit& hit = hits[static_cast<std::size_t>(j) * gridRes + i];
            Color c = { 26, 30, 40, 255 }; // miss
            if (hit.t >= 0.0f) {
                const float f = std::clamp(hit.t / scale, 0.0f, 1.0f);
                c = {
                    255,
                    static_cast<unsigned char>(220.0f - 160.0f * f),
                    static_cast<unsigned char>(90.0f - 60.0f * f),
                    255,
                };
            }
            const int cx = gx + static_cast<int>(static_cast<float>(i) * cellW);
            const int cy = gy + static_cast<int>(static_cast<float>(j) * cellH);
            DrawRectangle(cx, cy, std::max(1, static_cast<int>(std::ceil(cellW))),
                          std::max(1, static_cast<int>(std::ceil(cellH))), c);
        }
    }
}

void DrawHud(const ViewpointMetrics& m, std::uint32_t gridRes,
             const SplitCurve& curve, int sampleDensity, std::uint32_t jitterSeed,
             bool autoOrbit, std::size_t triCount) {
    if (!IsWindowReady()) return;
    char line[256];
    DrawRectangle(0, 0, kScreenW, 66, Color{ 0, 0, 0, 170 });
    std::snprintf(line, sizeof(line),
                  "grid %ux%u   tris %zu   coverage %.1f%%   maxDepth %u   "
                  "boxTests %llu   triTests %llu   primaryCost %.0f",
                  gridRes, gridRes, triCount, static_cast<double>(m.hitCoverage) * 100.0,
                  m.maxDepth,
                  static_cast<unsigned long long>(m.boxTests),
                  static_cast<unsigned long long>(m.triTests),
                  m.primaryCost);
    DrawText(line, 10, 6, 17, RAYWHITE);
    std::snprintf(line, sizeof(line),
                  "best split %s @ t=%.2f   orbit samples %d   jitter %u   %s",
                  AxisName(curve.bestAxis), SampleT(curve.bestSample),
                  sampleDensity, jitterSeed, autoOrbit ? "auto-orbit ON" : "auto-orbit PAUSED");
    DrawText(line, 10, 34, 16, GOLD);
}

void DrawControlsHelp() {
    if (!IsWindowReady()) return;
    DrawRectangle(0, kScreenH - 44, 900, 44, Color{ 0, 0, 0, 150 });
    DrawText("drag: orbit   wheel: zoom   R: resample   SPACE: pause   "
             "G: grid 16/32/64   UP/DOWN: sample density   ESC: quit",
             10, kScreenH - 36, 14, RAYWHITE);
}

// ---------------------------------------------------------------------------
// Split cost evaluation over the precomputed candidate trees.
// ---------------------------------------------------------------------------
[[nodiscard]] SplitCurve EvaluateCurve(
    std::span<const Triangle> tris,
    const std::array<std::array<FlatBVH, kCurveSamples>, 3>& candidates,
    std::span<const Ray> rays,
    std::span<RayHit> scratch,
    const ViewpointProfilerConfig& cfg) {
    SplitCurve curve;
    for (int axis = 0; axis < 3; ++axis) {
        for (int s = 0; s < kCurveSamples; ++s) {
            const ViewpointMetrics m = ViewpointMetricProfiler::ProfileViewpoint(
                candidates[axis][s], tris, rays, scratch, cfg);
            curve.cost[axis][s] = m.primaryCost;
            if (m.primaryCost < curve.bestCost) {
                curve.bestCost = m.primaryCost;
                curve.bestAxis = axis;
                curve.bestSample = s;
            }
        }
    }
    return curve;
}

// Coarse per-pose winning-axis scan (grid 16) for the orbit point coloring.
void ComputePoseBestAxes(
    const std::vector<OrbitPose>& poses,
    std::span<const Triangle> tris,
    const std::array<std::array<FlatBVH, kCurveSamples>, 3>& candidates,
    float aspect,
    const ViewpointProfilerConfig& cfg,
    std::vector<int>& outBestAxis) {
    outBestAxis.resize(poses.size());
    std::vector<Ray> poseRays;
    std::vector<RayHit> poseHits;
    constexpr std::uint32_t kPoseGrid = 16;
    poseRays.reserve(kPoseGrid * kPoseGrid);
    poseHits.reserve(kPoseGrid * kPoseGrid);

    for (std::size_t p = 0; p < poses.size(); ++p) {
        ViewpointMetricProfiler::GenerateRayGrid(poses[p].camera, kPoseGrid, aspect, poseRays, 0);
        if (poseHits.size() < poseRays.size()) poseHits.resize(poseRays.size());

        double best = std::numeric_limits<double>::infinity();
        int bestAxis = 0;
        for (int axis = 0; axis < 3; ++axis) {
            for (int s = 0; s < kCurveSamples; ++s) {
                const ViewpointMetrics m = ViewpointMetricProfiler::ProfileViewpoint(
                    candidates[axis][s], tris, poseRays, poseHits, cfg);
                if (m.primaryCost < best) {
                    best = m.primaryCost;
                    bestAxis = axis;
                }
            }
        }
        outBestAxis[p] = bestAxis;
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
    const BoundingBox sceneBounds = ComputeSceneBounds(tris);
    const Vector3 sceneCenter = BoxCenter(sceneBounds);
    const Vector3 sceneSize = Vector3Subtract(sceneBounds.max, sceneBounds.min);
    const float sceneDiagonal = Vector3Length(sceneSize);

    // Build the default BVH plus the 51 forced-root candidates once. These
    // depend only on the static scene, so no rebuild is needed per frame.
    FlatBvhBuilder builder;
    const FlatBVH defaultBvh = builder.Build(tris);

    std::array<std::array<FlatBVH, kCurveSamples>, 3> candidates;
    for (int axis = 0; axis < 3; ++axis) {
        for (int s = 0; s < kCurveSamples; ++s) {
            candidates[axis][s] = builder.BuildForcedRoot(tris, axis, AxisOffset(sceneBounds, axis, SampleT(s)));
        }
    }

    ViewpointProfilerConfig profCfg;
    profCfg.gridResolution = 32;
    profCfg.aspectRatio = static_cast<float>(kScreenW) / static_cast<float>(kScreenH);
    profCfg.ct = 1.0f;
    profCfg.ci = 1.2f;
    profCfg.jitterSeed = 0;

    constexpr float kAspect = static_cast<float>(kScreenW) / static_cast<float>(kScreenH);

    // Orbit sample points + per-pose winning axis.
    int sampleDensity = 48;
    std::vector<OrbitPose> poses;
    std::vector<int> poseBestAxis;
    auto rebuildOrbitPoses = [&]() {
        nosp::camera::OrbitParams params;
        params.count = sampleDensity;
        params.fovyDeg = 45.0f;
        params.fitMargin = 1.3f;
        poses = OrbitRig::Generate(sceneBounds, params);
        ComputePoseBestAxes(poses, tris, candidates, kAspect, profCfg, poseBestAxis);
    };
    rebuildOrbitPoses();

    Camera3D cam{};
    cam.position = { 4.5f, 2.6f, 4.5f };
    cam.target = sceneCenter;
    cam.up = { 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    cam.projection = CAMERA_PERSPECTIVE;

    // Reserved ONCE outside the frame loop; sized for the profiler's maximum
    // grid so any later resize lands on existing capacity (no allocation).
    constexpr std::size_t kMaxRayCapacity = static_cast<std::size_t>(kMaxGridRes) * kMaxGridRes;
    std::vector<Ray> rayGrid;
    std::vector<RayHit> hitsScratch;
    std::vector<RayHit> curveScratch;
    rayGrid.reserve(kMaxRayCapacity);
    hitsScratch.reserve(kMaxRayCapacity);
    curveScratch.reserve(kMaxRayCapacity);

    // Split-curve cache (viewpoint keyed).
    SplitCurve curve;
    bool curveValid = false;
    Camera3D curveCam{};
    std::uint32_t curveGridRes = 0;
    float curveAspect = 0.0f;
    std::uint32_t curveSeed = 0xFFFFFFFFu;

    std::uint32_t gridRes = 32;
    std::uint32_t jitterSeed = 0;
    bool autoOrbit = true;

    SetConfigFlags(FLAG_MSAA_4X_HINT | FLAG_VSYNC_HINT);
    InitWindow(kScreenW, kScreenH, "NOSP Viewpoint Profiler Demo");
    SetTargetFPS(60);

    const Model bunnyModel = BuildModelFromTriangles(tris);

    int frameIdx = 0;
    while (!WindowShouldClose()) {
        const float dt = GetFrameTime();
        const bool dragging = IsMouseButtonDown(MOUSE_BUTTON_LEFT) ||
                              IsMouseButtonDown(MOUSE_BUTTON_RIGHT) ||
                              IsMouseButtonDown(MOUSE_BUTTON_MIDDLE);

        HandleMouseOrbit(cam);
        if (autoOrbit && !dragging) {
            const Vector3 v = Vector3Subtract(cam.position, cam.target);
            const float radius = Vector3Length(v);
            if (radius > 1e-4f) {
                const float yaw = std::atan2(v.z, v.x) + dt * 0.3f;
                const float pitch = std::asin(std::clamp(v.y / radius, -0.999f, 0.999f));
                cam.position = {
                    cam.target.x + radius * std::cos(pitch) * std::cos(yaw),
                    cam.target.y + radius * std::sin(pitch),
                    cam.target.z + radius * std::cos(pitch) * std::sin(yaw),
                };
            }
        }

        if (IsKeyPressed(KEY_R)) { jitterSeed = (jitterSeed + 1u) & 0xFFFFFFu; }
        if (IsKeyPressed(KEY_SPACE)) { autoOrbit = !autoOrbit; }
        if (IsKeyPressed(KEY_G)) {
            gridRes = (gridRes == 16) ? 32 : (gridRes == 32) ? 64 : 16;
        }
        if (IsKeyPressed(KEY_UP)) { sampleDensity = std::min(256, sampleDensity + 8); rebuildOrbitPoses(); }
        if (IsKeyPressed(KEY_DOWN)) { sampleDensity = std::max(16, sampleDensity - 8); rebuildOrbitPoses(); }
        if (IsKeyPressed(KEY_ESCAPE)) break;

        const float aspect = static_cast<float>(kScreenW) / static_cast<float>(kScreenH);
        profCfg.aspectRatio = aspect;
        profCfg.gridResolution = gridRes;

        // Per-frame ray grid + profile (both allocation-free: reserved above).
        ViewpointMetricProfiler::GenerateRayGrid(cam, gridRes, aspect, rayGrid, jitterSeed);
        if (hitsScratch.size() < rayGrid.size()) hitsScratch.resize(rayGrid.size());
        const ViewpointMetrics metrics = ViewpointMetricProfiler::ProfileViewpoint(
            defaultBvh, tris, rayGrid, hitsScratch, profCfg);

        // Cache the curve per (camera, grid, aspect, seed): recompute only when
        // the sampled viewpoint actually changes, never every frame.
        if (!curveValid || !CameraEqual(cam, curveCam) || gridRes != curveGridRes ||
            aspect != curveAspect || jitterSeed != curveSeed) {
            if (curveScratch.size() < rayGrid.size()) curveScratch.resize(rayGrid.size());
            curve = EvaluateCurve(tris, candidates, rayGrid, curveScratch, profCfg);
            curveValid = true;
            curveCam = cam;
            curveGridRes = gridRes;
            curveAspect = aspect;
            curveSeed = jitterSeed;
        }

        BeginDrawing();
        ClearBackground(Color{ 24, 26, 30, 255 });

        BeginMode3D(cam);
        DrawGrid(24, 1.0f);
        DrawModel(bunnyModel, Vector3{ 0, 0, 0 }, 1.0f, Color{ 150, 180, 220, 255 });
        DrawModelWires(bunnyModel, Vector3{ 0, 0, 0 }, 1.0f, Color{ 40, 60, 90, 140 });
        DrawFrustumWireframe(cam, aspect, kNearD, kFarD, Color{ 220, 200, 90, 200 });
        DrawRayGridLines(rayGrid, hitsScratch, gridRes, 3.0f);
        DrawOrbitPoints(poses, poseBestAxis);
        EndMode3D();

        DrawCurvePanel(curve, 880, 56, 504, 430);
        DrawHeatMap(hitsScratch, gridRes, 880, 520, 216, 216, sceneDiagonal);
        DrawHud(metrics, gridRes, curve, sampleDensity, jitterSeed, autoOrbit, tris.size());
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

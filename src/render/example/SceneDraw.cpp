// SceneDraw -- see include/nosp/render/example/SceneDraw.hpp.
//
// The Raylib-facing half of the hoisted scene helpers. Every entry point that
// would touch the GPU checks `IsWindowReady()` first, so a headless `--verify`
// or a unit test can call the whole API with no window and no crash; the pure
// geometry lives in SceneDrawMath.cpp.

#include "nosp/render/example/SceneDraw.hpp"

#include <algorithm>
#include <array>
#include <cmath>

namespace nosp::render::example {

namespace {

/// A vertex-coloured, non-indexed model has 3 vertices per triangle.
std::size_t VertexFloatCount(std::size_t triangleCount) noexcept {
    return triangleCount * 3u * 3u;
}

std::size_t VertexColorCount(std::size_t triangleCount) noexcept {
    return triangleCount * 3u * 4u;
}

void StoreVertex(float* vertices, std::size_t vertexIndex, const Vector3& p) noexcept {
    const std::size_t base = vertexIndex * 3u;
    vertices[base + 0] = p.x;
    vertices[base + 1] = p.y;
    vertices[base + 2] = p.z;
}

void StoreColor(unsigned char* colors, std::size_t vertexIndex, const Color& c) noexcept {
    const std::size_t base = vertexIndex * 4u;
    colors[base + 0] = c.r;
    colors[base + 1] = c.g;
    colors[base + 2] = c.b;
    colors[base + 3] = c.a;
}

/// Build a mesh whose per-triangle colour comes from `colorAt(triangleIndex)`.
template <typename ColorAtFn>
nosp::render::ModelHandle BuildTriangleModelImpl(
    std::span<const nosp::spatial::Triangle> triangles, ColorAtFn colorAt) {
    if (!IsWindowReady() || triangles.empty()) return nosp::render::ModelHandle{};

    const std::size_t vertexCount = triangles.size() * 3u;
    Mesh mesh{};
    mesh.vertexCount = static_cast<int>(vertexCount);
    mesh.triangleCount = static_cast<int>(triangles.size());
    mesh.vertices = static_cast<float*>(MemAlloc(VertexFloatCount(triangles.size()) *
                                                 sizeof(float)));
    mesh.colors = static_cast<unsigned char*>(
        MemAlloc(VertexColorCount(triangles.size()) * sizeof(unsigned char)));
    if (mesh.vertices == nullptr || mesh.colors == nullptr) {
        if (mesh.vertices != nullptr) MemFree(mesh.vertices);
        if (mesh.colors != nullptr) MemFree(mesh.colors);
        return nosp::render::ModelHandle{};
    }

    for (std::size_t i = 0; i < triangles.size(); ++i) {
        const nosp::spatial::Triangle& triangle = triangles[i];
        const Color color = colorAt(i);
        const std::size_t baseVertex = i * 3u;
        StoreVertex(mesh.vertices, baseVertex + 0, triangle.v0);
        StoreVertex(mesh.vertices, baseVertex + 1, triangle.v1);
        StoreVertex(mesh.vertices, baseVertex + 2, triangle.v2);
        StoreColor(mesh.colors, baseVertex + 0, color);
        StoreColor(mesh.colors, baseVertex + 1, color);
        StoreColor(mesh.colors, baseVertex + 2, color);
    }

    // The mesh owns the CPU buffers from here: UploadMesh uploads the static
    // geometry and `LoadModelFromMesh` hands ownership to the Model, so
    // `UnloadModel` frees them exactly once. No std::vector may own this memory.
    UploadMesh(&mesh, false);
    Model model = LoadModelFromMesh(mesh);
    return nosp::render::ModelHandle(model);
}

} // namespace

std::size_t FrustumCorners(const Camera3D& camera, float aspect, float nearDist, float farDist,
                           std::span<Vector3> out) noexcept {
    std::array<Vec3, 8> corners{};
    const std::size_t written = FrustumCorners(camera.fovy, aspect, nearDist, farDist,
                                               ToVec3(camera.position),
                                               ToVec3(camera.target), ToVec3(camera.up),
                                               std::span<Vec3>(corners.data(), corners.size()));
    if (written == 0) return 0;
    const std::size_t count = std::min(written, out.size());
    for (std::size_t i = 0; i < count; ++i) {
        out[i] = ToVector3(corners[i]);
    }
    return count;
}

std::size_t BuildRayFan(const Camera3D& camera, float aspect, float nearDist,
                        std::uint32_t gridSide, std::span<RayFanRay> out) noexcept {
    return BuildRayFan(camera.fovy, aspect, nearDist, ToVec3(camera.position),
                       ToVec3(camera.target), ToVec3(camera.up), gridSide, out);
}

void FitOrbitToBox(OrbitCameraState& state, const Box3& box, float margin) noexcept {
    state.target = BoxCenter(box);
    const float radius = std::max(BoxRadius(box), 1.0e-4f);
    const float halfFovy = state.fovyDeg * kDegToRad * 0.5f;
    const float sine = std::sin(halfFovy);
    const float denominator = (sine > 1.0e-4f) ? sine : 1.0e-4f;
    state.distance = radius * std::max(margin, 1.0f) / denominator;
}

void ApplyOrbitCamera(const OrbitCameraState& state, Camera3D& camera) noexcept {
    camera.position = ToVector3(OrbitCameraPosition(state));
    camera.target = ToVector3(state.target);
    camera.up = Vector3{ 0.0f, 1.0f, 0.0f };
    camera.fovy = state.fovyDeg;
    camera.projection = CAMERA_PERSPECTIVE;
}

bool HandleMouseOrbit(OrbitCameraState& state, float radiansPerPixel,
                      float dollyPerWheelStep) noexcept {
    if (!IsWindowReady()) return false;

    bool changed = false;
    if (IsMouseButtonDown(MOUSE_BUTTON_LEFT)) {
        const Vector2 delta = GetMouseDelta();
        if (delta.x != 0.0f || delta.y != 0.0f) {
            state.yawRad -= delta.x * radiansPerPixel;
            state.pitchRad = ClampOrbitPitch(state.pitchRad + delta.y * radiansPerPixel);
            changed = true;
        }
    }

    const float wheel = GetMouseWheelMove();
    if (wheel != 0.0f) {
        state.distance *= (1.0f - wheel * dollyPerWheelStep);
        state.distance = std::clamp(state.distance, 1.0e-3f, 1.0e6f);
        changed = true;
    }
    return changed;
}

nosp::render::ModelHandle BuildTriangleModel(
    std::span<const nosp::spatial::Triangle> triangles,
    std::span<const Color> triangleColors) {
    return BuildTriangleModelImpl(triangles, [&](std::size_t i) {
        return (i < triangleColors.size()) ? triangleColors[i] : Color{ 200, 200, 200, 255 };
    });
}

nosp::render::ModelHandle BuildTriangleModel(
    std::span<const nosp::spatial::Triangle> triangles, Color tint) {
    return BuildTriangleModelImpl(triangles, [&](std::size_t) { return tint; });
}

void SplitTrianglesByPlane(std::span<const nosp::spatial::Triangle> triangles,
                           const Plane3& plane, std::vector<std::size_t>& leftOut,
                           std::vector<std::size_t>& rightOut) {
    leftOut.clear();
    rightOut.clear();
    for (std::size_t i = 0; i < triangles.size(); ++i) {
        const nosp::spatial::Triangle& triangle = triangles[i];
        const Vec3 centroid = (ToVec3(triangle.v0) + ToVec3(triangle.v1) + ToVec3(triangle.v2)) *
                              (1.0f / 3.0f);
        if (SignedDistance(plane, centroid) >= 0.0f) {
            leftOut.push_back(i);
        } else {
            rightOut.push_back(i);
        }
    }
}

nosp::render::ModelHandle BuildSideColoredModel(
    std::span<const nosp::spatial::Triangle> triangles, const Plane3& plane, Color leftTint,
    Color rightTint, std::vector<Color>& colorScratch) {
    colorScratch.resize(triangles.size());
    for (std::size_t i = 0; i < triangles.size(); ++i) {
        const nosp::spatial::Triangle& triangle = triangles[i];
        const Vec3 centroid = (ToVec3(triangle.v0) + ToVec3(triangle.v1) + ToVec3(triangle.v2)) *
                              (1.0f / 3.0f);
        colorScratch[i] = (SignedDistance(plane, centroid) >= 0.0f) ? leftTint : rightTint;
    }
    return BuildTriangleModel(triangles, std::span<const Color>(colorScratch.data(),
                                                                colorScratch.size()));
}

void DrawPlaneQuad(const Plane3& plane, const Box3& box, Color color, float thickness) {
    if (!IsWindowReady()) return;

    std::array<Vec3, kMaxPlaneQuadVertices> polygon{};
    const std::size_t count =
        ClipPlaneQuadToAabb(plane, box, std::span<Vec3>(polygon.data(), polygon.size()));
    if (count < 3) return;

    for (std::size_t i = 0; i < count; ++i) {
        const Vector3 a = ToVector3(polygon[i]);
        const Vector3 b = ToVector3(polygon[(i + 1) % count]);
        DrawLine3D(a, b, color);
        if (thickness > 1.0f) {
            // A cheap thickness: draw the same edge with a small screen-space
            // offset so a highlighted quad reads clearly.
            const Vector3 shift{ 0.0f, thickness * 0.002f, 0.0f };
            DrawLine3D(a + shift, b + shift, color);
        }
    }
}

void DrawFrustumWireframe(const Camera3D& camera, float aspect, float nearDist, float farDist,
                          Color color) {
    if (!IsWindowReady()) return;

    std::array<Vector3, 8> corners{};
    if (FrustumCorners(camera, aspect, nearDist, farDist,
                       std::span<Vector3>(corners.data(), corners.size())) != 8) {
        return;
    }

    for (int plane = 0; plane < 2; ++plane) {
        const int base = plane * 4;
        for (int i = 0; i < 4; ++i) {
            DrawLine3D(corners[base + i], corners[base + (i + 1) % 4], color);
        }
    }
    for (int i = 0; i < 4; ++i) {
        DrawLine3D(corners[i], corners[i + 4], color);
    }
}

void DrawRayFan(const Camera3D& camera, float aspect, float nearDist, std::uint32_t gridSide,
                Color color) {
    if (!IsWindowReady()) return;

    constexpr std::uint32_t kMaxGridSide = 16;
    const std::uint32_t side = std::min(gridSide, kMaxGridSide);
    if (side == 0) return;

    std::array<RayFanRay, kMaxGridSide * kMaxGridSide> rays{};
    const std::size_t count = BuildRayFan(camera, aspect, nearDist, side,
                                          std::span<RayFanRay>(rays.data(), rays.size()));
    for (std::size_t i = 0; i < count; ++i) {
        const Vector3 origin = ToVector3(rays[i].origin);
        DrawLine3D(origin, origin + ToVector3(rays[i].direction) * nearDist, color);
    }
}

void DrawChildBoxes(std::span<const BoundingBox> boxes, Color color) {
    if (!IsWindowReady()) return;
    for (const BoundingBox& box : boxes) {
        const Vector3 center{ (box.min.x + box.max.x) * 0.5f, (box.min.y + box.max.y) * 0.5f,
                              (box.min.z + box.max.z) * 0.5f };
        const Vector3 size{ box.max.x - box.min.x, box.max.y - box.min.y, box.max.z - box.min.z };
        DrawCubeWiresV(center, size, color);
    }
}

} // namespace nosp::render::example

// SceneDraw -- see include/nosp/render/example/SceneDraw.hpp.
//
// The Raylib-facing half of the hoisted scene helpers. Every entry point that
// would touch the GPU checks `IsWindowReady()` first, so a headless `--verify`
// or a unit test can call the whole API with no window and no crash; the pure
// geometry lives in SceneDrawMath.cpp.

#include "nosp/render/example/SceneDraw.hpp"

#include "rlgl.h" // rlPushMatrix / rlScalef for HudScaleScope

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
    mesh.vertices = static_cast<float*>(MemAlloc(
        static_cast<unsigned int>(VertexFloatCount(triangles.size()) * sizeof(float))));
    mesh.colors = static_cast<unsigned char*>(MemAlloc(
        static_cast<unsigned int>(VertexColorCount(triangles.size()) * sizeof(unsigned char))));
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

/// Snapshot the live mouse state into an `OrbitInput` (window must be ready).
OrbitInput ReadOrbitInput() noexcept {
    OrbitInput input{};
    const Vector2 delta = GetMouseDelta();
    input.dx = delta.x;
    input.dy = delta.y;
    input.wheel = GetMouseWheelMove();
    if (IsMouseButtonDown(MOUSE_BUTTON_LEFT)) input.buttonsDown |= 0b001;
    if (IsMouseButtonDown(MOUSE_BUTTON_RIGHT)) input.buttonsDown |= 0b010;
    if (IsMouseButtonDown(MOUSE_BUTTON_MIDDLE)) input.buttonsDown |= 0b100;
    return input;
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

// `ApplyOrbitCamera` is defined inline in SceneDraw.hpp (single shared
// implementation reachable from demo TUs that link only raylib).

OrbitCameraState OrbitStateFromCamera(const Camera3D& camera, YawOrigin origin) noexcept {
    OrbitCameraState state{};
    state.target = ToVec3(camera.target);
    const Vec3 v = ToVec3(camera.position) - state.target;
    // The legacy handler floors the radius at 1e-4 before rotating; keep that
    // here so a camera posed essentially on its target cannot desync.
    float radius = Length(v);
    if (!(radius > 1.0e-4f)) radius = 1.0e-4f;
    state.distance = radius;
    state.pitchRad = std::asin(std::clamp(v.y / radius, -0.999f, 0.999f));
    // Yaw is inverted in the origin it was written in: from +Z the inverse is
    // atan2(v.x, v.z) (the +Z writer above), from +X it is atan2(v.z, v.x)
    // (the legacy demos' +X writer). The chosen origin travels with the state.
    state.yawRad = (origin == YawOrigin::PlusX) ? std::atan2(v.z, v.x)
                                                : std::atan2(v.x, v.z);
    state.fovyDeg = camera.fovy;
    state.yawOrigin = origin;
    return state;
}

bool HandleMouseOrbit(Camera3D& camera, const OrbitInputProfile& profile) noexcept {
    if (!IsWindowReady()) return false;

    OrbitCameraState state = OrbitStateFromCamera(camera);
    if (!ApplyOrbitInput(state, ReadOrbitInput(), profile)) return false;
    ApplyOrbitCamera(state, camera);
    return true;
}

bool HandleMouseOrbit(OrbitCameraState& state, const OrbitInputProfile& profile) noexcept {
    if (!IsWindowReady()) return false;
    return ApplyOrbitInput(state, ReadOrbitInput(), profile);
}

bool HandleMouseOrbit(OrbitCameraState& state, float radiansPerPixel,
                      float dollyPerWheelStep) noexcept {
    if (!IsWindowReady()) return false;
    // Thin wrapper over the example profile so the E01-E12 examples are
    // unchanged; the two floats only override that profile's tuning.
    OrbitInputProfile profile = kExampleProfile;
    profile.radiansPerPixel = radiansPerPixel;
    profile.dollyStep = dollyPerWheelStep;
    return ApplyOrbitInput(state, ReadOrbitInput(), profile);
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

void DrawPlaneQuad(const Plane3& plane, const Box3& box, Color fill, Color edge,
                   float thickness) {
    if (!IsWindowReady()) return;

    // Axis-aligned fast path: the legacy demos drew the box cross-section
    // rectangle at `plane.d` with a fixed winding/order, and the semi-transparent
    // fill must be bit-identical. Detect a unit-axis normal and reproduce that
    // rectangle exactly rather than running it through the general clipper.
    int axis = -1;
    if (plane.normal.x != 0.0f && plane.normal.y == 0.0f && plane.normal.z == 0.0f) axis = 0;
    else if (plane.normal.y != 0.0f && plane.normal.x == 0.0f && plane.normal.z == 0.0f) axis = 1;
    else if (plane.normal.z != 0.0f && plane.normal.x == 0.0f && plane.normal.y == 0.0f) axis = 2;

    if (axis >= 0) {
        const int u = (axis + 1) % 3;
        const int v = (axis + 2) % 3;
        auto comp = [&](const Vec3& p, int a) {
            return a == 0 ? p.x : (a == 1 ? p.y : p.z);
        };
        auto corner = [&](float alongU, float alongV) {
            Vector3 p{ 0.0f, 0.0f, 0.0f };
            float* c[3] = { &p.x, &p.y, &p.z };
            *c[axis] = plane.d;
            *c[u] = alongU;
            *c[v] = alongV;
            return p;
        };
        const Vector3 p00 = corner(comp(box.min, u), comp(box.min, v));
        const Vector3 p10 = corner(comp(box.max, u), comp(box.min, v));
        const Vector3 p11 = corner(comp(box.max, u), comp(box.max, v));
        const Vector3 p01 = corner(comp(box.min, u), comp(box.max, v));

        DrawTriangle3D(p00, p10, p11, fill);
        DrawTriangle3D(p00, p11, p01, fill);
        DrawTriangle3D(p00, p11, p10, fill);
        DrawTriangle3D(p00, p01, p11, fill);

        DrawLine3D(p00, p10, edge);
        DrawLine3D(p10, p11, edge);
        DrawLine3D(p11, p01, edge);
        DrawLine3D(p01, p00, edge);
        return;
    }

    std::array<Vec3, kMaxPlaneQuadVertices> polygon{};
    const std::size_t count =
        ClipPlaneQuadToAabb(plane, box, std::span<Vec3>(polygon.data(), polygon.size()));
    if (count < 3) return;

    // Filled fan in BOTH windings (rlgl back-face culls, so both are needed to
    // stay visible while orbiting), exactly the legacy demos' four-triangle
    // split-plane fill, then the closed outline on top.
    for (std::size_t i = 1; i + 1 < count; ++i) {
        DrawTriangle3D(ToVector3(polygon[0]), ToVector3(polygon[i]),
                       ToVector3(polygon[i + 1]), fill);
    }
    for (std::size_t i = 1; i + 1 < count; ++i) {
        DrawTriangle3D(ToVector3(polygon[0]), ToVector3(polygon[i + 1]),
                       ToVector3(polygon[i]), fill);
    }
    for (std::size_t i = 0; i < count; ++i) {
        const Vector3 a = ToVector3(polygon[i]);
        const Vector3 b = ToVector3(polygon[(i + 1) % count]);
        DrawLine3D(a, b, edge);
        if (thickness > 1.0f) {
            const Vector3 shift{ 0.0f, thickness * 0.002f, 0.0f };
            DrawLine3D(a + shift, b + shift, edge);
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

void DrawFrustumWireframe(const nosp::camera::OrbitPose& pose, float fovyDeg,
                          float aspect, float distFraction, Color color) {
    if (!IsWindowReady()) return;

    // The legacy `DrawFrustumEdges` viewing cone: four edges from the pose
    // position to the corners of a plane `distFraction` of the way to the
    // target, plus that plane's four edges.
    const Vec3 fwdRaw = ToVec3(pose.target) - ToVec3(pose.position);
    const float fwdLen = Length(fwdRaw);
    if (!(fwdLen > 1.0e-6f)) return;
    const Vec3 fwd = fwdRaw * (1.0f / fwdLen);

    Vec3 right = Cross(fwd, ToVec3(pose.up));
    if (LengthSq(right) < 1.0e-8f) right = Cross(fwd, Vec3{ 0.0f, 0.0f, 1.0f });
    right = Normalize(right);
    const Vec3 up = Normalize(Cross(right, fwd));

    const float dist = fwdLen * distFraction;
    const float halfH = dist * std::tan(fovyDeg * kDegToRad * 0.5f);
    const float halfW = halfH * aspect;
    const Vec3 center = ToVec3(pose.position) + fwd * dist;

    const Vector3 c[4] = {
        ToVector3(center - right * halfW - up * halfH),
        ToVector3(center + right * halfW - up * halfH),
        ToVector3(center + right * halfW + up * halfH),
        ToVector3(center - right * halfW + up * halfH),
    };
    const Vector3 pos = pose.position;

    for (int i = 0; i < 4; ++i) DrawLine3D(pos, c[i], color);
    for (int i = 0; i < 4; ++i) DrawLine3D(c[i], c[(i + 1) % 4], color);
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

// ---------------------------------------------------------------------------
// HUD scale
// ---------------------------------------------------------------------------

HudScaleScope::HudScaleScope(float scale) noexcept
    : active_(IsWindowReady() && std::isfinite(scale) && scale != 1.0f && scale > 0.0f) {
    if (!active_) return;
    // Flush first: vertices already batched must keep the matrix they were
    // submitted under. No rlMatrixMode() call here or in the destructor:
    // rlgl (6.1-dev) rlPushMatrix redirects `currentMatrix` to its separate
    // `transform` matrix, and rlMatrixMode(RL_MODELVIEW) would point it back
    // at `modelview`, so the pop restored the wrong matrix and the scale
    // leaked into the next scope (the shell HUD drew at scale^2).
    rlDrawRenderBatchActive();
    rlPushMatrix();
    rlScalef(scale, scale, 1.0f);
}

HudScaleScope::~HudScaleScope() {
    if (!active_) return;
    rlDrawRenderBatchActive();
    rlPopMatrix();
}

void BeginHudScissor(float x, float y, float width, float height, float scale) {
    const float x0 = std::floor(x * scale);
    const float y0 = std::floor(y * scale);
    const float x1 = std::ceil((x + width) * scale);
    const float y1 = std::ceil((y + height) * scale);
    BeginScissorMode(static_cast<int>(x0), static_cast<int>(y0), static_cast<int>(x1 - x0),
                     static_cast<int>(y1 - y0));
}

} // namespace nosp::render::example

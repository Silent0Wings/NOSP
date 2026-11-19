// Shared, headless frustum extraction (plan_shared_frustum_extractor.md).
//
// Implements exactly the contract declared in
// `include/nosp/render/FrustumExtractor.hpp`. This file is the ONE place in the
// engine that turns a `Camera3D` into `math::Frustum` planes; the gradient
// labeler, the counted culling kernel's parity tests and every backend
// comparison read the same six planes from here (`.agents/AGENTS.md`:
// "All spatial backends must use the exact same shared Frustum extraction and
// exact AABB-Frustum intersection test").
//
// No rlgl / GL calls and no GL state: only Raylib data types and the inline
// raymath helpers (ComputeViewProjection), so this is safe in headless tests and
// offline collection.

#include "nosp/render/FrustumExtractor.hpp"

#include <cmath>

namespace nosp::render {
namespace {

constexpr float kPi = 3.14159265358979323846f;

// Below this length a direction is treated as degenerate. The extractor then
// returns the all-zero plane set instead of NaN planes. That set ACCEPTS every finite
// box (see the header's `MakeFrustumFromCamera` contract); callers that need a
// hard failure detect it with `IsDegenerateFrustum`.
constexpr float kMinDirectionLength = 1e-12f;

[[nodiscard]] Vector3 Sub(Vector3 a, Vector3 b) noexcept {
    return Vector3{ a.x - b.x, a.y - b.y, a.z - b.z };
}

[[nodiscard]] float Dot(Vector3 a, Vector3 b) noexcept {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

[[nodiscard]] Vector3 Cross(Vector3 a, Vector3 b) noexcept {
    return Vector3{ a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x };
}

[[nodiscard]] float Length(Vector3 v) noexcept {
    return std::sqrt(Dot(v, v));
}

/// Unit vector; `ok` is false when the input is too short to normalize.
[[nodiscard]] Vector3 Normalize(Vector3 v, bool& ok) noexcept {
    const float len = Length(v);
    if (!(len > kMinDirectionLength)) {
        ok = false;
        return Vector3{ 0.0f, 0.0f, 0.0f };
    }
    const float inv = 1.0f / len;
    ok = true;
    return Vector3{ v.x * inv, v.y * inv, v.z * inv };
}

[[nodiscard]] Vector3 AddScaled(Vector3 a, Vector3 b, float s) noexcept {
    return Vector3{ a.x + b.x * s, a.y + b.y * s, a.z + b.z * s };
}

/// A degenerate camera yields the all-zero plane set. See the header: such a
/// frustum ACCEPTS every finite box, which is the safe direction (a tie, never a
/// fabricated free winner). `IsDegenerateFrustum` is how a caller detects it.
[[nodiscard]] math::Frustum ZeroFrustum() noexcept {
    math::Frustum f{};
    for (auto& plane : f.planes) plane = math::FrustumPlane{ Vector3{ 0.0f, 0.0f, 0.0f }, 0.0f };
    return f;
}

} // namespace

FrustumExtractionParams FrustumExtractionParams::Default() noexcept {
    // The bunny is normalized to unit-ish scale by the collection pipeline, so
    // a near plane of 1e-3 and a far plane of 1e3 bracket every depth shell
    // (radius scales 0.4 .. 8 of the auto-fit radius) with room to spare.
    return FrustumExtractionParams{ 1.0f, 1e-3f, 1e3f };
}

math::Frustum MakeFrustumFromCamera(const Camera3D& camera,
                                       const FrustumExtractionParams& params) noexcept {
    if (!(params.aspect > 0.0f) || !(params.farDist > params.nearDist)) return ZeroFrustum();
    if (!(camera.fovy > 0.0f)) return ZeroFrustum();

    const Vector3 position = camera.position;

    bool ok = false;
    const Vector3 forward = Normalize(Sub(camera.target, position), ok);
    if (!ok) return ZeroFrustum();
    const Vector3 right = Normalize(Cross(forward, camera.up), ok);
    if (!ok) return ZeroFrustum();
    const Vector3 cameraUp = Cross(right, forward);

    const float tanHalfV = std::tan(camera.fovy * kPi / 180.0f * 0.5f);
    const float tanHalfH = tanHalfV * params.aspect;

    math::Frustum frustum{};

    // Side planes through the eye, inward normals, normalized so
    // `SignedDistance` is a true distance and every backend shares one scale.
    const Vector3 leftNormal = Normalize(AddScaled(right, forward, tanHalfH), ok);
    const Vector3 rightNormal = Normalize(AddScaled(Vector3{ -right.x, -right.y, -right.z },
                                                    forward, tanHalfH), ok);
    const Vector3 bottomNormal = Normalize(AddScaled(cameraUp, forward, tanHalfV), ok);
    const Vector3 topNormal = Normalize(AddScaled(Vector3{ -cameraUp.x, -cameraUp.y, -cameraUp.z },
                                                  forward, tanHalfV), ok);

    frustum.planes[0] = math::FrustumPlane{ leftNormal, -Dot(leftNormal, position) };
    frustum.planes[1] = math::FrustumPlane{ rightNormal, -Dot(rightNormal, position) };
    frustum.planes[2] = math::FrustumPlane{ bottomNormal, -Dot(bottomNormal, position) };
    frustum.planes[3] = math::FrustumPlane{ topNormal, -Dot(topNormal, position) };
    frustum.planes[4] = math::FrustumPlane{
        forward, -(Dot(forward, position) + params.nearDist)
    };
    frustum.planes[5] = math::FrustumPlane{
        Vector3{ -forward.x, -forward.y, -forward.z },
        Dot(forward, position) + params.farDist
    };
    return frustum;
}

math::Frustum MakeFrustumFromCamera(const Camera3D& camera,
                                       float aspect,
                                       float nearDist,
                                       float farDist) noexcept {
    FrustumExtractionParams params{};
    params.aspect = aspect;
    params.nearDist = nearDist;
    params.farDist = farDist;
    return MakeFrustumFromCamera(camera, params);
}

std::size_t FrustumCorners(const Camera3D& camera,
                           const FrustumExtractionParams& params,
                           std::span<Vector3> out) noexcept {
    if (!(params.aspect > 0.0f) || !(params.farDist > params.nearDist)) return 0;
    if (!(camera.fovy > 0.0f)) return 0;

    const Vector3 position = camera.position;
    bool ok = false;
    const Vector3 forward = Normalize(Sub(camera.target, position), ok);
    if (!ok) return 0;
    const Vector3 right = Normalize(Cross(forward, camera.up), ok);
    if (!ok) return 0;
    const Vector3 cameraUp = Cross(right, forward);

    const float tanHalfV = std::tan(camera.fovy * kPi / 180.0f * 0.5f);
    const float tanHalfH = tanHalfV * params.aspect;

    // Near plane (0..3) then far plane (4..7), same winding: BL, BR, TR, TL.
    const float distances[2] = { params.nearDist, params.farDist };
    std::size_t written = 0;
    for (const float d : distances) {
        const Vector3 center{ position.x + forward.x * d,
                              position.y + forward.y * d,
                              position.z + forward.z * d };
        const float halfW = d * tanHalfH;
        const float halfH = d * tanHalfV;
        const Vector3 corners[4] = {
            AddScaled(AddScaled(center, right, -halfW), cameraUp, -halfH),
            AddScaled(AddScaled(center, right, halfW), cameraUp, -halfH),
            AddScaled(AddScaled(center, right, halfW), cameraUp, halfH),
            AddScaled(AddScaled(center, right, -halfW), cameraUp, halfH),
        };
        for (const Vector3& corner : corners) {
            if (written >= out.size()) return written;
            out[written++] = corner;
        }
    }
    return written;
}

std::size_t FrustumCorners(const Camera3D& camera,
                           const FrustumExtractionParams& params,
                           Vector3 out[kFrustumCornerCount]) noexcept {
    return FrustumCorners(camera, params, std::span<Vector3>(out, kFrustumCornerCount));
}

float FrustumCornerResidual(const math::Frustum& frustum,
                            std::span<const Vector3> corners) noexcept {
    // The header's contract: 0 when the six planes contain their own corners.
    // A corner that sits exactly on a plane has SignedDistance 0 and is not a
    // residual; only penetration (a corner on the outside of a plane) counts,
    // reported as its depth. Flooding this with |distance| would report the
    // corners' distance to the planes they are NOT on, which is large by
    // construction and would make the invariant unusable.
    float worst = 0.0f;
    for (const Vector3& corner : corners) {
        for (const auto& plane : frustum.planes) {
            const float d = plane.SignedDistance(corner);
            if (d < 0.0f && -d > worst) worst = -d;
        }
    }
    return worst;
}

Matrix ComputeViewProjection(const Camera3D& camera,
                             float aspect,
                             float nearZ,
                             float farZ) noexcept {
    // These refusals are a SUPERSET of MakeFrustumFromCamera's: both refuse a
    // degenerate pose, but only this path also refuses non-perspective cameras,
    // fovy >= 180 and nearZ <= 0 (MakeFrustumFromCamera builds a perspective
    // frustum for those).
    if (camera.projection != CAMERA_PERSPECTIVE) return Matrix{};
    if (!(aspect > 0.0f) || !(nearZ > 0.0f) || !(farZ > nearZ)) return Matrix{};
    if (!(camera.fovy > 0.0f) || !(camera.fovy < 180.0f)) return Matrix{};

    bool ok = false;
    const Vector3 forward = Normalize(Sub(camera.target, camera.position), ok);
    if (!ok) return Matrix{};
    (void)Normalize(Cross(forward, camera.up), ok);
    if (!ok) return Matrix{};

    const Matrix view = MatrixLookAt(camera.position, camera.target, camera.up);
    // raylib's MatrixPerspective takes the vertical field of view in radians.
    const Matrix proj = MatrixPerspective(camera.fovy * kPi / 180.0f, aspect, nearZ, farZ);
    // MatrixMultiply(a, b) applies a first, then b (same use as PartitionGizmoDemo).
    return MatrixMultiply(view, proj);
}

math::Frustum FrustumFromViewProjection(const Matrix& m) noexcept {
    // Row r of the clip matrix as (x, y, z, w) coefficients, from raylib's
    // column-major fields: element (r, c) is m[4*c + r].
    const float row[4][4] = {
        { m.m0, m.m4, m.m8,  m.m12 },
        { m.m1, m.m5, m.m9,  m.m13 },
        { m.m2, m.m6, m.m10, m.m14 },
        { m.m3, m.m7, m.m11, m.m15 },
    };
    // Plane i = row3 + kSign[i] * row[kRow[i]]. Order: Left, Right, Bottom, Top, Near, Far.
    constexpr int kRow[6] = { 0, 0, 1, 1, 2, 2 };
    constexpr float kSign[6] = { 1.0f, -1.0f, 1.0f, -1.0f, 1.0f, -1.0f };

    math::Frustum frustum{};
    for (int i = 0; i < 6; ++i) {
        const int k = kRow[i];
        const float s = kSign[i];
        const float a = row[3][0] + s * row[k][0];
        const float b = row[3][1] + s * row[k][1];
        const float c = row[3][2] + s * row[k][2];
        const float d = row[3][3] + s * row[k][3];
        const float len = std::sqrt(a * a + b * b + c * c);
        // Refuse the whole set on a zero or non-finite plane: a partly valid frustum
        // would mix real planes with degenerate ones.
        if (!std::isfinite(len) || !std::isfinite(d) || !(len > kMinDirectionLength)) {
            return ZeroFrustum();
        }
        const float inv = 1.0f / len;
        frustum.planes[i] = math::FrustumPlane{ Vector3{ a * inv, b * inv, c * inv }, d * inv };
    }
    return frustum;
}

bool IsDegenerateFrustum(const math::Frustum& frustum) noexcept {
    for (const auto& plane : frustum.planes) {
        if (plane.normal.x != 0.0f || plane.normal.y != 0.0f || plane.normal.z != 0.0f) {
            return false;
        }
    }
    return true;
}

} // namespace nosp::render

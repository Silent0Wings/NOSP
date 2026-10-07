#pragma once

// SceneDrawMath -- the pure geometry behind the hoisted scene helpers.
//
// WHY THIS HEADER EXISTS SEPARATELY. plan_example_step_player_framework.md
// section 1.2 item 6 asks for one implementation of the helpers that ten demos
// copy-paste today, and requires the plane-quad clipping and the frustum-corner
// math to be PURE so they can be unit-tested. This header is therefore free of
// any Raylib dependency -- no raylib.h, no GL, no window -- and
// `tests/render/test_scene_draw_math.cpp` exercises it directly. `SceneDraw.hpp`
// adds the thin Raylib-typed wrappers and the GPU-side helpers on top.
//
// All functions here are `noexcept`, allocation-free and deterministic.

#include <cmath>
#include <cstddef>
#include <cstdint>
#include <span>

namespace nosp::render::example {

inline constexpr float kPi = 3.14159265358979323846f;
inline constexpr float kDegToRad = kPi / 180.0f;

/// Three-component vector. Deliberately not raylib's `Vector3` so the math and
/// its tests build without the renderer.
struct Vec3 {
    float x = 0.0f;
    float y = 0.0f;
    float z = 0.0f;
};

[[nodiscard]] constexpr Vec3 operator+(const Vec3& a, const Vec3& b) noexcept {
    return Vec3{ a.x + b.x, a.y + b.y, a.z + b.z };
}
[[nodiscard]] constexpr Vec3 operator-(const Vec3& a, const Vec3& b) noexcept {
    return Vec3{ a.x - b.x, a.y - b.y, a.z - b.z };
}
[[nodiscard]] constexpr Vec3 operator-(const Vec3& a) noexcept {
    return Vec3{ -a.x, -a.y, -a.z };
}
[[nodiscard]] constexpr Vec3 operator*(const Vec3& a, float s) noexcept {
    return Vec3{ a.x * s, a.y * s, a.z * s };
}
[[nodiscard]] constexpr Vec3 operator*(float s, const Vec3& a) noexcept { return a * s; }

[[nodiscard]] constexpr float Dot(const Vec3& a, const Vec3& b) noexcept {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}
[[nodiscard]] constexpr Vec3 Cross(const Vec3& a, const Vec3& b) noexcept {
    return Vec3{ a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x };
}
[[nodiscard]] constexpr float LengthSq(const Vec3& a) noexcept { return Dot(a, a); }
[[nodiscard]] inline float Length(const Vec3& a) noexcept {
    return std::sqrt(LengthSq(a));
}
/// Returns (0,0,0) for a zero-length input rather than NaNs.
[[nodiscard]] inline Vec3 Normalize(const Vec3& a) noexcept {
    const float len = Length(a);
    if (!(len > 1e-20f)) return Vec3{};
    const float inv = 1.0f / len;
    return Vec3{ a.x * inv, a.y * inv, a.z * inv };
}

/// Axis-aligned bounding box; `min[i] <= max[i]` is required by the clipper.
struct Box3 {
    Vec3 min{};
    Vec3 max{};
};

[[nodiscard]] inline Vec3 BoxCenter(const Box3& box) noexcept {
    return Vec3{ (box.min.x + box.max.x) * 0.5f,
                 (box.min.y + box.max.y) * 0.5f,
                 (box.min.z + box.max.z) * 0.5f };
}

/// Half the box diagonal: the radius of the box's bounding sphere.
[[nodiscard]] inline float BoxRadius(const Box3& box) noexcept {
    return 0.5f * Length(box.max - box.min);
}

/// A plane in the form `normal . x = d`. `normal` need not be unit length; it is
/// normalised internally wherever that matters, and `d` is scaled with it.
struct Plane3 {
    Vec3 normal{ 0.0f, 1.0f, 0.0f };
    float d = 0.0f;
};

/// The plane through `point` with the given (possibly non-unit) normal.
[[nodiscard]] inline Plane3 MakePlane(const Vec3& normal, const Vec3& point) noexcept {
    return Plane3{ normal, Dot(normal, point) };
}

/// The axis-aligned plane `x[axis] = coordinate` (axis 0/1/2; out-of-range
/// defaults to the X axis).
[[nodiscard]] inline Plane3 MakeAxisPlane(int axis, float coordinate) noexcept {
    Vec3 n{ 1.0f, 0.0f, 0.0f };
    if (axis == 1) n = Vec3{ 0.0f, 1.0f, 0.0f };
    else if (axis == 2) n = Vec3{ 0.0f, 0.0f, 1.0f };
    return Plane3{ n, coordinate };
}

/// Signed distance from `point` to `plane`, positive on the side the normal
/// points to. Scale-independent (the normal is normalised first).
[[nodiscard]] inline float SignedDistance(const Plane3& plane, const Vec3& point) noexcept {
    const float len = Length(plane.normal);
    if (!(len > 1e-20f)) return 0.0f;
    const float inv = 1.0f / len;
    return (Dot(plane.normal, point) - plane.d) * inv;
}

/// Maximum vertex count produced by `ClipPlaneQuadToAabb`: four quad corners
/// plus at most one new vertex per box face.
inline constexpr std::size_t kMaxPlaneQuadVertices = 10;

/// The cross-section of `plane` with the AABB `box`, produced by clipping a quad
/// that lies on the plane against the box's six half-spaces (Sutherland-Hodgman).
///
/// The starting quad is centred on the projection of the box centre onto the
/// plane and is sized to the box's full diagonal, which is large enough to
/// contain the entire cross-section, so the result is exactly `plane ∩ box`.
///
/// Returns the number of vertices written to `out` (never more than
/// `kMaxPlaneQuadVertices` and never more than `out.size()`):
///   * 0 when the plane misses the box,
///   * 0 when the intersection is degenerate (a point or a segment: the plane
///     only touches an edge or a corner), because that is not a quad,
///   * otherwise 3..6 vertices, in order around the polygon, each lying on the
///     plane and inside the box.
///
/// Pure: no Raylib call, no window, no allocation.
[[nodiscard]] std::size_t ClipPlaneQuadToAabb(const Plane3& plane, const Box3& box,
                                              std::span<Vec3> out) noexcept;

/// Perspective-frustum corners in world space.
///
/// `out` must hold at least 8 entries. The order is near plane first, then far
/// plane, and inside each plane (bottom-left, bottom-right, top-right, top-left)
/// as seen from the camera:
///   * [0..3] near, [4..7] far
///   * `nearDist`/`farDist` are positive distances along the view direction
///   * the view direction is `normalize(target - position)`, so `target` is the
///     point the camera looks at, not a direction vector
///   * `up` need not be perpendicular to the view direction
///
/// Returns 8, or 0 when `out` is too small or the basis is degenerate.
[[nodiscard]] std::size_t FrustumCorners(float fovyDeg, float aspect,
                                         float nearDist, float farDist,
                                         const Vec3& position, const Vec3& target,
                                         const Vec3& up, std::span<Vec3> out) noexcept;

/// One ray of a view-plane fan.
struct RayFanRay {
    Vec3 origin{};
    Vec3 direction{ 0.0f, 0.0f, -1.0f };
};

/// A `gridSide` x `gridSide` fan of rays from `position` through a regular grid on
/// the near plane of the frustum described by `fovyDeg`/`aspect`. Ray
/// `(row * gridSide + col)` starts at the camera and points at the sample, in
/// row-major order from the bottom-left. `target` is the point being looked at
/// (see `FrustumCorners`). Returns the number of rays written, or 0 for a
/// degenerate basis, a zero grid or an undersized `out`.
[[nodiscard]] std::size_t BuildRayFan(float fovyDeg, float aspect, float nearDist,
                                      const Vec3& position, const Vec3& target,
                                      const Vec3& up, std::uint32_t gridSide,
                                      std::span<RayFanRay> out) noexcept;

/// Orbit-camera state: a distance, two angles and a fovy around a target.
struct OrbitCameraState {
    Vec3 target{ 0.0f, 0.0f, 0.0f };
    float distance = 2.0f;
    float yawRad = 0.6f;   ///< Rotation about +Y, measured from +Z.
    float pitchRad = 0.3f; ///< Elevation above the XZ plane, clamped to +-85 deg.
    float fovyDeg = 45.0f;
};

/// Clamp an orbit pitch to +-85 degrees so the camera never hits the pole.
[[nodiscard]] inline float ClampOrbitPitch(float pitchRad) noexcept {
    constexpr float kLimit = 85.0f * kDegToRad;
    if (pitchRad > kLimit) return kLimit;
    if (pitchRad < -kLimit) return -kLimit;
    return pitchRad;
}

/// World-space position of the orbit camera: `target + distance * direction`.
[[nodiscard]] inline Vec3 OrbitCameraPosition(const OrbitCameraState& state) noexcept {
    const float pitch = ClampOrbitPitch(state.pitchRad);
    const float cosPitch = std::cos(pitch);
    const Vec3 direction{ cosPitch * std::sin(state.yawRad),
                          std::sin(pitch),
                          cosPitch * std::cos(state.yawRad) };
    return state.target + direction * state.distance;
}

} // namespace nosp::render::example

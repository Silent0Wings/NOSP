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

/// Which world axis `OrbitCameraState::yawRad` is measured from: the zero
/// point of the yaw angle in the XZ plane is declared, never guessed, so a
/// state always carries the origin its yaw was written in.
///
///   * `PlusZ` -- the framework default: yaw 0 looks down +Z and grows toward
///     +X (`direction = {cosP*sin(yaw), sinP, cosP*cos(yaw)}`).
///   * `PlusX` -- the legacy demos' convention: yaw 0 looks down +X and grows
///     toward +Z (`direction = {cosP*cos(yaw), sinP, cosP*sin(yaw)}`), written
///     in the legacy float operand order by `OrbitCameraPosition` so a demo
///     that declares `PlusX` keeps byte-identical pixels.
///
/// The two are related by `yawFromPlusZ = pi/2 - yawFromPlusX`; converting in
/// `float` is not bit-exact, which is exactly why the origin is stored instead
/// of derived. The default `PlusZ` leaves every existing state's behaviour
/// bit-for-bit unchanged.
enum class YawOrigin : std::uint8_t {
    PlusZ, ///< yaw measured from +Z (framework default).
    PlusX, ///< yaw measured from +X (legacy demos).
};

/// Orbit-camera state: a distance, two angles and a fovy around a target.
struct OrbitCameraState {
    Vec3 target{ 0.0f, 0.0f, 0.0f };
    float distance = 2.0f;
    float yawRad = 0.6f;   ///< Rotation about +Y, measured from `yawOrigin`.
    float pitchRad = 0.3f; ///< Elevation above the XZ plane, clamped to +-85 deg.
    float fovyDeg = 45.0f;
    /// Axis `yawRad` is measured from (see `YawOrigin`). Defaults to `PlusZ`,
    /// so a state that never mentions it keeps the framework convention.
    YawOrigin yawOrigin = YawOrigin::PlusZ;
};

/// Clamp an orbit pitch to +-85 degrees so the camera never hits the pole.
[[nodiscard]] inline float ClampOrbitPitch(float pitchRad) noexcept {
    constexpr float kLimit = 85.0f * kDegToRad;
    if (pitchRad > kLimit) return kLimit;
    if (pitchRad < -kLimit) return -kLimit;
    return pitchRad;
}

/// World-space position of the orbit camera: `target + distance * direction`.
/// The direction is built from `state.yawOrigin` (see `YawOrigin`); both
/// branches keep their exact float operand order, so neither convention pays a
/// rounding cost when it is migrated here.
[[nodiscard]] inline Vec3 OrbitCameraPosition(const OrbitCameraState& state) noexcept {
    const float pitch = ClampOrbitPitch(state.pitchRad);
    const float cosPitch = std::cos(pitch);
    if (state.yawOrigin == YawOrigin::PlusX) {
        // Legacy +X writer, operand order preserved verbatim so a migrated demo
        // stays bit-identical: `distance * cos(pitch) * cos(yaw)` evaluated
        // left-to-right is exactly `(distance * cosPitch) * cosYaw`.
        const Vec3 offset{ state.distance * cosPitch * std::cos(state.yawRad),
                           state.distance * std::sin(pitch),
                           state.distance * cosPitch * std::sin(state.yawRad) };
        return state.target + offset;
    }
    const Vec3 direction{ cosPitch * std::sin(state.yawRad),
                          std::sin(pitch),
                          cosPitch * std::cos(state.yawRad) };
    return state.target + direction * state.distance;
}

// ---------------------------------------------------------------------------
// Mouse-orbit input (pure, allocation-free, deterministic)
// ---------------------------------------------------------------------------

/// How the mouse wheel changes the orbit distance.
enum class DollyMode : std::uint8_t {
    Additive,        ///< `distance = max(minDistance, distance - wheel * dollyStep)`
    Multiplicative,  ///< `distance = clamp(distance * (1 - wheel * dollyStep), ...)`
};

/// The tunables that make two otherwise-identical orbit handlers feel
/// different. A "profile" is the whole set, so a demo switches feel by
/// swapping one constant, never by re-pasting the handler.
struct OrbitInputProfile {
    std::uint8_t buttonMask = 0; ///< bit0 left, bit1 right, bit2 middle
    float radiansPerPixel = 0.008f;
    float pitchLimitRad = 85.0f * kDegToRad; ///< symmetric pitch clamp
    DollyMode dolly = DollyMode::Multiplicative;
    float dollyStep = 0.12f; ///< additive: distance per wheel step; multiplicative: fraction
    float minDistance = 1.0e-3f;
    float maxDistance = 1.0e6f;
    /// Sign of the yaw drag, pinned by the parity test against the legacy demos'
    /// verbatim handler. `OrbitCameraState::yawRad` declares its axis in
    /// `yawOrigin` (default +Z, the framework convention), while the legacy
    /// demos measure yaw from +X (`atan2(v.z, v.x)`). The two
    /// conventions are `yawFromPlusZ = pi/2 - yawFromPlusX`, so a positive
    /// `dx` (drag right) that DECREASES the +X yaw INCREASES the +Z yaw:
    ///   * `+1.0f` -> legacy demos (yaw measured from +X);
    ///   * `-1.0f` -> example framework (yaw measured from +Z).
    float yawSign = -1.0f;
};

/// The legacy demos' exact mouse feel: left/right/middle all drag, 0.005 rad/px,
/// pitch clamped to +-1.4 rad, additive dolly of 0.4/wheel-step floored at 0.2.
inline constexpr OrbitInputProfile kLegacyDemoProfile{
    0b111, 0.005f, 1.4f, DollyMode::Additive, 0.4f, 0.2f, 1.0e6f, +1.0f };

/// The example framework's feel: left-drag only, 0.008 rad/px, pitch clamped to
/// +-85 deg, multiplicative dolly of 0.12/wheel-step clamped to [1e-3, 1e6].
inline constexpr OrbitInputProfile kExampleProfile{
    0b001, 0.008f, 85.0f * kDegToRad, DollyMode::Multiplicative, 0.12f, 1.0e-3f, 1.0e6f, -1.0f };

/// One frame of orbit input, decoupled from any window or mouse API so the
/// transform is pure and testable.
struct OrbitInput {
    float dx = 0.0f;          ///< Mouse delta X in pixels this frame.
    float dy = 0.0f;          ///< Mouse delta Y in pixels this frame.
    float wheel = 0.0f;       ///< Mouse wheel movement this frame.
    std::uint8_t buttonsDown = 0; ///< bit0 left, bit1 right, bit2 middle.
};

/// Apply one frame of mouse input to an orbit state under `profile`.
///
/// Pure: no Raylib call, no window, no allocation. Returns true when the state
/// changed. `state.yawRad`/`pitchRad`/`distance` are mutated in place; the
/// rotation runs before the dolly so a frame that both drags and dollies ends at
/// the same state the legacy handler reaches (drag, then wheel on the result).
[[nodiscard]] bool ApplyOrbitInput(OrbitCameraState& state, const OrbitInput& input,
                                   const OrbitInputProfile& profile) noexcept;

} // namespace nosp::render::example

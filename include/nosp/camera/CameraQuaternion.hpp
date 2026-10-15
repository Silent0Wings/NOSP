#pragma once

// The camera module's quaternion conventions, in ONE place
// (orbit-generator-reconciliation `stage2-one-quaternion`).
//
// Two conventions exist, and a dataset records which one its poses use
// (provenance v3 key `pose_quat_convention`):
//
//   "direction_yaw_pitch"  (every v1/v2 dataset): only the view direction is
//       encoded. dir = normalize(target - position), yaw = atan2(dir.z, dir.x),
//       pitch = asin(dir.y), q = Ry(yaw) * Rx(pitch), canonicalised to w >= 0.
//       It ignores the camera's up vector, so two cameras that differ only by
//       roll get the SAME quaternion -- a roll sweep written with it would be
//       aliased (identical features, different labels).
//
//   "basis" (R5): the full camera->world rotation. Local (+X, +Y, -Z) map to
//       (right, trueUp, forward) with forward = normalize(target - position),
//       right = normalize(cross(forward, up)), trueUp = cross(right, forward);
//       scalar-first, unit length, canonicalised to w >= 0 in records. Carries
//       roll. TrajectorySample::FromCamera has always used this basis (without
//       the w >= 0 canonicalisation, which its interpolation does not want).
//
// Both functions are the code previously duplicated in CameraPathScript.cpp,
// BatchDataCollector.cpp, CollectionLoopModel.cpp, DepthPlaneDatagenMain.cpp
// and TrajectorySmoother.cpp, moved here verbatim; outputs are bit-identical
// (pinned by test_camera_quaternion's goldens, captured from the old code).

#include "nosp/Core.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>

namespace nosp::camera {

/// Scalar-first quaternion: [0] = w, [1] = x, [2] = y, [3] = z.
using QuatWXYZ = std::array<float, 4>;

enum class PoseQuatConvention : std::uint8_t {
    DirectionYawPitch = 0, ///< provenance "direction_yaw_pitch" (v1/v2 datasets)
    Basis = 1,             ///< provenance "basis"
};

[[nodiscard]] inline const char* PoseQuatConventionName(PoseQuatConvention c) noexcept {
    return c == PoseQuatConvention::Basis ? "basis" : "direction_yaw_pitch";
}

namespace quat_detail {

constexpr float kQuatEps = 1e-6f;
constexpr float kBasisEps = 1e-6f;

inline float Length3(Vector3 v) { return std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z); }
inline Vector3 Sub3(Vector3 a, Vector3 b) { return { a.x - b.x, a.y - b.y, a.z - b.z }; }
inline Vector3 Cross3(Vector3 a, Vector3 b) {
    return { a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x };
}
inline Vector3 Scale3(Vector3 v, float s) { return { v.x * s, v.y * s, v.z * s }; }
inline Vector3 Normalize3(Vector3 v, Vector3 fallback) {
    const float len = Length3(v);
    return len < kBasisEps ? fallback : Scale3(v, 1.0f / len);
}
inline QuatWXYZ QuatNormalize(const QuatWXYZ& q) {
    const float len = std::sqrt(q[0] * q[0] + q[1] * q[1] + q[2] * q[2] + q[3] * q[3]);
    if (len < kQuatEps) return { 1.0f, 0.0f, 0.0f, 0.0f }; // identity fallback
    const float ilen = 1.0f / len;
    return { q[0] * ilen, q[1] * ilen, q[2] * ilen, q[3] * ilen };
}

} // namespace quat_detail

/// Orthonormal camera basis -> unit quaternion (scalar-first). The basis is
/// X = right, Y = trueUp, Z = -forward; R = [right | trueUp | -forward].
/// Shepperd's trace method, stable for all axes.
[[nodiscard]] inline QuatWXYZ QuatFromBasis(Vector3 forward, Vector3 right, Vector3 trueUp) {
    const float r00 = right.x, r01 = trueUp.x, r02 = -forward.x;
    const float r10 = right.y, r11 = trueUp.y, r12 = -forward.y;
    const float r20 = right.z, r21 = trueUp.z, r22 = -forward.z;

    const float tr = r00 + r11 + r22;
    QuatWXYZ q{};
    if (tr > 0.0f) {
        const float s = std::sqrt(tr + 1.0f) * 2.0f;
        q[0] = 0.25f * s;
        q[1] = (r21 - r12) / s;
        q[2] = (r02 - r20) / s;
        q[3] = (r10 - r01) / s;
    } else if (r00 > r11 && r00 > r22) {
        const float s = std::sqrt(1.0f + r00 - r11 - r22) * 2.0f;
        q[0] = (r21 - r12) / s;
        q[1] = 0.25f * s;
        q[2] = (r01 + r10) / s;
        q[3] = (r02 + r20) / s;
    } else if (r11 > r22) {
        const float s = std::sqrt(1.0f + r11 - r00 - r22) * 2.0f;
        q[0] = (r02 - r20) / s;
        q[1] = (r01 + r10) / s;
        q[2] = 0.25f * s;
        q[3] = (r12 + r21) / s;
    } else {
        const float s = std::sqrt(1.0f + r22 - r00 - r11) * 2.0f;
        q[0] = (r10 - r01) / s;
        q[1] = (r02 + r20) / s;
        q[2] = (r12 + r21) / s;
        q[3] = 0.25f * s;
    }
    return quat_detail::QuatNormalize(q); // absorb floating-point drift
}

/// The basis quaternion of a camera (position/target/up), NOT canonicalised
/// (TrajectorySample::FromCamera's exact output). Fallbacks keep it finite when
/// target == position or the view direction is parallel to up.
[[nodiscard]] inline QuatWXYZ BasisQuatFromLookAt(Vector3 position, Vector3 target, Vector3 up) {
    using namespace quat_detail;
    const Vector3 forward = Normalize3(Sub3(target, position), Vector3{ 0.0f, 0.0f, -1.0f });
    const Vector3 right = Normalize3(Cross3(forward, up), Vector3{ 1.0f, 0.0f, 0.0f });
    const Vector3 trueUp = Cross3(right, forward);
    return QuatFromBasis(forward, right, trueUp);
}

/// The legacy direction-only quaternion (yaw/pitch), w >= 0, double math.
[[nodiscard]] inline QuatWXYZ DirectionYawPitchQuat(Vector3 position, Vector3 target) noexcept {
    const double dx = double(target.x) - double(position.x);
    const double dy = double(target.y) - double(position.y);
    const double dz = double(target.z) - double(position.z);
    const double len = std::sqrt(dx * dx + dy * dy + dz * dz);
    double ux = 0.0, uy = 0.0, uz = -1.0;
    if (len > 1e-12) {
        ux = dx / len;
        uy = dy / len;
        uz = dz / len;
    }
    const double yaw = std::atan2(uz, ux);
    const double sy = std::max(-1.0, std::min(1.0, uy));
    const double pitch = std::asin(sy);
    const double cy = std::cos(yaw * 0.5);
    const double wy = std::sin(yaw * 0.5);
    const double cp = std::cos(pitch * 0.5);
    const double sp = std::sin(pitch * 0.5);
    // q = Ry(yaw) * Rx(pitch) = (cy*cp, cy*sp, wy*cp, -wy*sp)
    double w = cy * cp;
    double x = cy * sp;
    double y = wy * cp;
    double z = -wy * sp;
    if (w < 0.0) { // canonical hemisphere: qw >= 0
        w = -w; x = -x; y = -y; z = -z;
    }
    return { float(w), float(x), float(y), float(z) };
}

/// A dataset pose record for \p cam in the given convention. The
/// DirectionYawPitch form is bit-identical to every pre-v3 dataset.
[[nodiscard]] inline CameraPoseRecord MakePoseRecordWith(const Camera3D& cam, std::uint32_t id,
                                                         PoseQuatConvention convention) noexcept {
    CameraPoseRecord rec{};
    rec.posX = cam.position.x;
    rec.posY = cam.position.y;
    rec.posZ = cam.position.z;
    rec.fov = cam.fovy;
    rec.viewpointId = id;
    QuatWXYZ q = (convention == PoseQuatConvention::Basis)
                     ? BasisQuatFromLookAt(cam.position, cam.target, cam.up)
                     : DirectionYawPitchQuat(cam.position, cam.target);
    if (convention == PoseQuatConvention::Basis && q[0] < 0.0f) {
        q = { -q[0], -q[1], -q[2], -q[3] }; // R5: records are canonical, w >= 0
    }
    rec.rotW = q[0];
    rec.rotX = q[1];
    rec.rotY = q[2];
    rec.rotZ = q[3];
    return rec;
}

} // namespace nosp::camera

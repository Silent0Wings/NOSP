#pragma once

// Shared geometry primitives (plan_core_geometry_math.md, Stage 1 Item 1).
//
// Stage 1 contract: every function here reproduces, operation for operation,
// the duplicate it mirrors, so migrating a caller is a no-op on every measured
// output. Each comment cites the mirrored source. Stage 2 (2026-10-28) migrated
// the file-local duplicates (NOSPNeuralIndex MakeEmptyBox / ExpandBox,
// PCAOrientedIndex Centroid, ViewParameterPredictor BoxCentroid, Scenario /
// SceneGenerator TransformAABB); those removed originals are preserved verbatim
// as `ref::` in tests/math/test_geometry.cpp. The three surface-area variants
// stay separate until the owner picks one rule.
//
// Header-only: every function is per-box or per-ray hot-path code and none of
// them needs a .cpp. None allocates. Floating-point evaluation order is part of
// the contract: do not "simplify" an expression without re-running the parity
// tests in tests/math/test_geometry.cpp.

#include "nosp/Core.hpp"

#include <algorithm>
#include <limits>

namespace nosp::math {

// --- AABB helpers -------------------------------------------------------------

/// Empty-box sentinel: min = +inf, max = -inf. Mirrors `MakeEmptyBox()` in
/// src/spatial/NOSPNeuralIndex.cpp (anonymous namespace).
[[nodiscard]] constexpr BoundingBox EmptyBox() noexcept {
    constexpr float kInf = std::numeric_limits<float>::infinity();
    return BoundingBox{ Vector3{ kInf, kInf, kInf }, Vector3{ -kInf, -kInf, -kInf } };
}

/// Smallest box containing both \p a and \p b. Mirrors `ExpandBox(box, other)`
/// in src/spatial/NOSPNeuralIndex.cpp (anonymous namespace): the same
/// std::min / std::max argument order, so NaN and signed-zero handling match.
[[nodiscard]] inline BoundingBox UnionBox(const BoundingBox& a, const BoundingBox& b) noexcept {
    return BoundingBox{
        Vector3{ std::min(a.min.x, b.min.x), std::min(a.min.y, b.min.y), std::min(a.min.z, b.min.z) },
        Vector3{ std::max(a.max.x, b.max.x), std::max(a.max.y, b.max.y), std::max(a.max.z, b.max.z) }
    };
}

/// Box centre, computed in float as (min + max) * 0.5f per axis. Mirrors
/// `Centroid(const BoundingBox&)` in src/spatial/PCAOrientedIndex.cpp:73 and
/// the identical `BoxCentroid` in src/neural/ViewParameterPredictor.cpp:28.
[[nodiscard]] constexpr Vector3 Centroid(const BoundingBox& box) noexcept {
    return { (box.min.x + box.max.x) * 0.5f,
             (box.min.y + box.max.y) * 0.5f,
             (box.min.z + box.max.z) * 0.5f };
}

/// Surface area, double precision, with the SAH empty rule: any non-positive
/// extent gives 0. Mirrors `SurfaceArea(const BoundingBox&)` in
/// src/spatial/BinnedSAHSplitter.cpp:64 (anonymous namespace, double result).
/// Expression: 2 * (dx*dy + dy*dz + dx*dz).
[[nodiscard]] inline double SurfaceAreaDouble(const BoundingBox& box) noexcept {
    const double dx = double(box.max.x) - double(box.min.x);
    const double dy = double(box.max.y) - double(box.min.y);
    const double dz = double(box.max.z) - double(box.min.z);
    if (dx <= 0.0 || dy <= 0.0 || dz <= 0.0) return 0.0;
    return 2.0 * (dx * dy + dy * dz + dx * dz);
}

/// Surface area as float (computed in double, cast once). Mirrors
/// `nosp::spatial::MeshSplitter::SurfaceArea` in src/spatial/MeshSplitter.cpp:312.
/// An empty or inverted box returns 0. Same bits as the MeshSplitter body:
/// the degenerate branch yields +0.0f and the rest is float(2.0 * (...)).
[[nodiscard]] inline float SurfaceArea(const BoundingBox& box) noexcept {
    return float(SurfaceAreaDouble(box));
}

/// Surface area clamped per axis, double precision. Mirrors `BoxSurfaceArea`
/// in src/camera/ViewpointMetricProfiler.cpp:178 (anonymous namespace).
/// DIFFERENT RULE from SurfaceArea: there is no empty early-out, each extent is
/// clamped to >= 0 instead, so a FLAT box (one zero extent) keeps the area of
/// its two non-degenerate faces. Kept as its own function because the metric
/// profiler's costs depend on that value (plan Q1/Q2, owner decision pending).
[[nodiscard]] inline double ClampedSurfaceArea(const BoundingBox& box) noexcept {
    const double dx = std::max(0.0, double(box.max.x) - double(box.min.x));
    const double dy = std::max(0.0, double(box.max.y) - double(box.min.y));
    const double dz = std::max(0.0, double(box.max.z) - double(box.min.z));
    return 2.0 * (dx * dy + dy * dz + dz * dx);
}

/// Intersection volume of two boxes as float, computed in double. Zero when any
/// axis does not overlap with positive extent (touching faces give 0). Mirrors
/// `nosp::spatial::MeshSplitter::OverlapVolume` in src/spatial/MeshSplitter.cpp:322.
[[nodiscard]] inline float OverlapVolume(const BoundingBox& a, const BoundingBox& b) noexcept {
    const double ex = std::min(double(a.max.x), double(b.max.x)) -
                      std::max(double(a.min.x), double(b.min.x));
    const double ey = std::min(double(a.max.y), double(b.max.y)) -
                      std::max(double(a.min.y), double(b.min.y));
    const double ez = std::min(double(a.max.z), double(b.max.z)) -
                      std::max(double(a.min.z), double(b.min.z));
    if (ex <= 0.0 || ey <= 0.0 || ez <= 0.0) return 0.0f;
    return float(ex * ey * ez);
}

/// Exact world-space AABB of a local box under an affine raylib Matrix (Arvo's
/// method). The linear part is the upper-left 3x3 of the column-major matrix
/// (row i = { m_i, m_(i+4), m_(i+8) }); the translation is m12, m13, m14.
/// Mirrors `TransformAABB` in src/benchmark/Scenario.cpp:14 AND the
/// independently written copy in src/benchmark/SceneGenerator.cpp:54. Both
/// perform the same float additions in the same order; the test checks each.
[[nodiscard]] inline BoundingBox TransformAABB(const BoundingBox& local, const Matrix& m) noexcept {
    float lo[3] = { m.m12, m.m13, m.m14 };
    float hi[3] = { m.m12, m.m13, m.m14 };

    const float a[3] = { local.min.x, local.min.y, local.min.z };
    const float b[3] = { local.max.x, local.max.y, local.max.z };

    const float mat[3][3] = {
        { m.m0, m.m4, m.m8 },
        { m.m1, m.m5, m.m9 },
        { m.m2, m.m6, m.m10 }
    };

    for (int i = 0; i < 3; ++i) {
        for (int j = 0; j < 3; ++j) {
            const float e = mat[i][j] * a[j];
            const float f = mat[i][j] * b[j];
            if (e < f) {
                lo[i] += e;
                hi[i] += f;
            } else {
                lo[i] += f;
                hi[i] += e;
            }
        }
    }
    return BoundingBox{ Vector3{ lo[0], lo[1], lo[2] }, Vector3{ hi[0], hi[1], hi[2] } };
}

// --- Ray / box ----------------------------------------------------------------

/// Ray vs AABB slab test, IEEE-safe, with the reciprocal direction precomputed.
/// Mirrors `nosp::spatial::detail::SlabTestInv` in src/spatial/TraversalKernel.cpp:7,
/// bit for bit. The slab order is chosen by the SIGN OF invDir, not of the
/// direction: a direction component of -0.0f compares >= 0, but its reciprocal
/// is -inf, and ordering by direction would make the ray miss every box it does
/// not straddle on that axis. A parallel axis gives +-inf and never NaN (only
/// invDir multiplications occur, no 0 * inf on the box bounds in the ordering).
///
/// Returns the entry distance (0 when the origin is inside the box), or -1 on
/// miss (separated slabs, box entirely behind the origin, or entry beyond tMax).
[[nodiscard]] inline float RaySlab(Vector3 origin, Vector3 invDir, const BoundingBox& box,
                                   float tMax) noexcept {
    float enter, exit;

    const float bx0 = (box.min.x - origin.x) * invDir.x;
    const float bx1 = (box.max.x - origin.x) * invDir.x;
    enter = (invDir.x >= 0.0f) ? bx0 : bx1;
    exit  = (invDir.x >= 0.0f) ? bx1 : bx0;

    const float by0 = (box.min.y - origin.y) * invDir.y;
    const float by1 = (box.max.y - origin.y) * invDir.y;
    const float ey = (invDir.y >= 0.0f) ? by0 : by1;
    const float xy = (invDir.y >= 0.0f) ? by1 : by0;
    if (ey > enter) enter = ey;
    if (xy < exit) exit = xy;

    const float bz0 = (box.min.z - origin.z) * invDir.z;
    const float bz1 = (box.max.z - origin.z) * invDir.z;
    const float ez = (invDir.z >= 0.0f) ? bz0 : bz1;
    const float xz = (invDir.z >= 0.0f) ? bz1 : bz0;
    if (ez > enter) enter = ez;
    if (xz < exit) exit = xz;

    // Miss: separated slabs, box entirely behind the origin (exit < 0), or entry beyond tMax.
    if (exit < 0.0f || enter > exit || enter > tMax) return -1.0f;
    // Origin inside box (enter < 0): entry distance is 0.0f.
    return (enter < 0.0f) ? 0.0f : enter;
}

// --- Ray / triangle -----------------------------------------------------------

/// Determinant threshold of RayTriangle. |det| below this rejects the triangle
/// as degenerate (zero or near-zero area, or a ray parallel to its plane).
/// Value 1e-8f, copied from `detail::TriIntersect` (TraversalKernel.cpp:50).
/// Because it is an absolute value, a triangle with edge lengths on the order
/// of 1e-4 or less is rejected regardless of the ray.
inline constexpr float kTriangleDetEpsilon = 1e-8f;

/// Double-sided Moller-Trumbore ray vs triangle. Mirrors
/// `nosp::spatial::detail::TriIntersect` (src/spatial/TraversalKernel.cpp:45),
/// taking the vertices directly instead of nosp::spatial::Triangle so this
/// header does not depend on the spatial module.
///
/// Returns t >= 0 on hit, -1 on miss. The t >= 0 test uses NO epsilon, so a hit
/// exactly at the ray origin (t == 0) counts. Barycentric bounds are closed
/// (u and v in [0, 1], u + v <= 1). Back faces hit.
[[nodiscard]] inline float RayTriangle(Vector3 origin, Vector3 dir,
                                       Vector3 v0, Vector3 v1, Vector3 v2) noexcept {
    const Vector3 e1 = { v1.x - v0.x, v1.y - v0.y, v1.z - v0.z };
    const Vector3 e2 = { v2.x - v0.x, v2.y - v0.y, v2.z - v0.z };

    // p = dir x e2
    const float px = dir.y * e2.z - dir.z * e2.y;
    const float py = dir.z * e2.x - dir.x * e2.z;
    const float pz = dir.x * e2.y - dir.y * e2.x;

    const float det = e1.x * px + e1.y * py + e1.z * pz;
    if (det > -kTriangleDetEpsilon && det < kTriangleDetEpsilon) return -1.0f; // double-sided: |det|
    const float invDet = 1.0f / det;

    const float tx = origin.x - v0.x;
    const float ty = origin.y - v0.y;
    const float tz = origin.z - v0.z;

    const float u = (tx * px + ty * py + tz * pz) * invDet;
    if (u < 0.0f || u > 1.0f) return -1.0f;

    // q = t x e1
    const float qx = ty * e1.z - tz * e1.y;
    const float qy = tz * e1.x - tx * e1.z;
    const float qz = tx * e1.y - ty * e1.x;

    const float v = (dir.x * qx + dir.y * qy + dir.z * qz) * invDet;
    if (v < 0.0f || u + v > 1.0f) return -1.0f;

    const float t = (e2.x * qx + e2.y * qy + e2.z * qz) * invDet;
    return (t >= 0.0f) ? t : -1.0f;
}

// --- Plane --------------------------------------------------------------------

/// Oriented plane n . x + d = 0 with the same layout and signed-distance
/// expression as `nosp::math::FrustumPlane` (nosp/math/Frustum.hpp; `nosp::spatial::FrustumPlane` is a using-declaration of it). Stage 2
/// may make FrustumPlane an alias of this type (plan Q5).
struct Plane {
    Vector3 normal;
    float distance;

    /// Mirrors FrustumPlane::SignedDistance (include/nosp/math/Frustum.hpp).
    [[nodiscard]] constexpr float SignedDistance(Vector3 point) const noexcept {
        return (normal.x * point.x + normal.y * point.y + normal.z * point.z) + distance;
    }
};

} // namespace nosp::math

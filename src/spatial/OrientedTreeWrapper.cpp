// Rotated-frame geometry core for the oriented wrapper — todo
// `oriented-coordinate-transform`, sub-tasks frame-construction /
// geometry-transform / frustum-transform.
//
// Non-template on purpose: OrientedIndex<Inner> in the header is plumbing
// (storage, stats, exact recheck), while the transform maths must compile
// ONCE, be linkable from the test TU — which instantiates the template for
// two different inner backends — and be unit-testable without instantiating
// any template at all.

#include "nosp/spatial/OrientedTreeWrapper.hpp"

#include <algorithm>
#include <cmath>

namespace nosp::spatial::detail {
namespace {

// Pole/zero guards. For a FINITE unit normal the least-aligned-axis choice
// already bounds the Gram-Schmidt remainder at sqrt(1 - 1/3) = 0.816, so both
// floors are pure backstops: they exist so the noexcept contract can never
// leak a NaN basis, not because ordinary input approaches them.
constexpr float kMinNormalSq = 1e-20f;     ///< |n| < 1e-10 counts as a zero normal
constexpr float kMinProjectionSq = 1e-12f; ///< squared Gram-Schmidt remainder floor

[[nodiscard]] float Dot3(const Vector3& a, const Vector3& b) noexcept {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

[[nodiscard]] Vector3 Cross3(const Vector3& a, const Vector3& b) noexcept {
    return { a.y * b.z - a.z * b.y,
             a.z * b.x - a.x * b.z,
             a.x * b.y - a.y * b.x };
}

[[nodiscard]] bool IsFinite3(const Vector3& v) noexcept {
    return std::isfinite(v.x) && std::isfinite(v.y) && std::isfinite(v.z);
}

} // namespace

OrientedFrame BuildFrame(const BoundingBox& sceneBounds, const Vector3& normal) noexcept {
    OrientedFrame frame; // identity basis at the origin — also the degenerate fallback

    // Centroid = centre of the scene AABB. Guarded: a single non-finite box
    // coordinate must not poison the frame, because the frame feeds every
    // transform on the degenerate-input "never NaN geometry" path.
    const Vector3 centroid = {
        (sceneBounds.min.x + sceneBounds.max.x) * 0.5f,
        (sceneBounds.min.y + sceneBounds.max.y) * 0.5f,
        (sceneBounds.min.z + sceneBounds.max.z) * 0.5f };
    if (IsFinite3(centroid)) {
        frame.centroid = centroid;
    }

    // Sanitize BEFORE normalizing: sqrt() of a NaN/inf is still NaN/inf, so a
    // check after the fact could not repair anything. Zero / non-finite
    // normals are replaced with +Z — the identity orientation, which keeps
    // degenerate input behaving exactly like the unwrapped backend.
    Vector3 n = normal;
    if (!IsFinite3(n) || Dot3(n, n) < kMinNormalSq) {
        n = { 0.0f, 0.0f, 1.0f };
    }
    const float invLen = 1.0f / std::sqrt(Dot3(n, n));
    n = { n.x * invLen, n.y * invLen, n.z * invLen };

    // Pole-safe Gram-Schmidt: project whichever WORLD axis is least aligned
    // with n onto the plane perpendicular to n. For a unit n the least
    // aligned axis satisfies |n·axis| <= 1/sqrt(3), so the remainder is always
    // >= 0.816 long — unlike a fixed +Y reference, this construction cannot
    // go parallel to the normal at either pole.
    const Vector3 axes[3] = { { 1.0f, 0.0f, 0.0f },
                              { 0.0f, 1.0f, 0.0f },
                              { 0.0f, 0.0f, 1.0f } };
    const float align[3] = { std::fabs(n.x), std::fabs(n.y), std::fabs(n.z) };
    int refIdx = 0;
    if (align[1] < align[refIdx]) refIdx = 1;
    if (align[2] < align[refIdx]) refIdx = 2;
    const Vector3 ref = axes[refIdx];

    const float nDotRef = Dot3(n, ref);
    Vector3 t = { ref.x - n.x * nDotRef,
                  ref.y - n.y * nDotRef,
                  ref.z - n.z * nDotRef };
    float tLenSq = Dot3(t, t);
    if (!(tLenSq >= kMinProjectionSq)) {
        // Unreachable for finite unit n under the least-aligned-axis choice;
        // the `>=` form also rejects NaN, so no input can produce a NaN
        // basis. Backstop: use the longest cross product with a world axis
        // (any axis not parallel to n), else give up to the identity frame.
        const Vector3 candidates[3] = { Cross3(n, axes[0]), Cross3(n, axes[1]), Cross3(n, axes[2]) };
        int best = 0;
        float bestSq = Dot3(candidates[0], candidates[0]);
        for (int i = 1; i < 3; ++i) {
            const float s = Dot3(candidates[i], candidates[i]);
            if (s > bestSq) {
                bestSq = s;
                best = i;
            }
        }
        if (!(bestSq >= kMinProjectionSq)) {
            return OrientedFrame{};
        }
        t = candidates[best];
        tLenSq = bestSq;
    }
    const float invT = 1.0f / std::sqrt(tLenSq);
    t = { t.x * invT, t.y * invT, t.z * invT };

    frame.normal = n;
    frame.tangent = t;
    // bitangent = n x t closes a RIGHT-HANDED basis: for unit orthogonal t,n
    // we have t x (n x t) = n(t·t) - t(t·n) = n, so R = [tangent bitangent
    // normal] is a proper rotation (det +1) and R^T is exactly its inverse —
    // no matrix object is ever materialized, the rows are the basis vectors.
    frame.bitangent = Cross3(n, t);

    // Rotation headroom: angle to the NEAREST world axis (cos = the largest
    // |component| of the unit normal). 0 means axis-aligned; the theoretical
    // maximum is acos(1/sqrt(3)) ~ 54.74 deg, reached at a body diagonal.
    float maxAlign = align[0];
    if (align[1] > maxAlign) maxAlign = align[1];
    if (align[2] > maxAlign) maxAlign = align[2];
    if (maxAlign > 1.0f) maxAlign = 1.0f; // clamp: normalize() may overshoot by a ULP
    frame.rotationHeadroomRadians = std::acos(maxAlign);

    return frame;
}

Vector3 ToLocalPoint(const Vector3& worldPoint, const OrientedFrame& frame) noexcept {
    const Vector3 p = { worldPoint.x - frame.centroid.x,
                        worldPoint.y - frame.centroid.y,
                        worldPoint.z - frame.centroid.z };
    // R^T p with columns (tangent, bitangent, normal): the rows of R^T are
    // exactly the basis vectors, so the local coordinates are the three dots.
    return { Dot3(frame.tangent, p),
             Dot3(frame.bitangent, p),
             Dot3(frame.normal, p) };
}

Vector3 ToWorldPoint(const Vector3& localPoint, const OrientedFrame& frame) noexcept {
    // centroid + R q — inverse of ToLocalPoint for an orthonormal frame.
    return {
        frame.centroid.x + frame.tangent.x * localPoint.x +
            frame.bitangent.x * localPoint.y + frame.normal.x * localPoint.z,
        frame.centroid.y + frame.tangent.y * localPoint.x +
            frame.bitangent.y * localPoint.y + frame.normal.y * localPoint.z,
        frame.centroid.z + frame.tangent.z * localPoint.x +
            frame.bitangent.z * localPoint.y + frame.normal.z * localPoint.z };
}

BoundingBox ToLocalAabb(const BoundingBox& worldBox, const OrientedFrame& frame) noexcept {
    // Conservative enclosure over all 8 corners. A rotated world AABB becomes
    // an OBB in the frame, so the local AABB inflates — that inflation is the
    // EXPECTED cost of driving an axis-aligned backend in a rotated frame: it
    // can only ever produce extra inner candidates (dropped by the wrapper's
    // world-space exact recheck), never a missed object.
    BoundingBox out;
    const Vector3 first = ToLocalPoint({ worldBox.min.x, worldBox.min.y, worldBox.min.z }, frame);
    out.min = first;
    out.max = first;
    for (int corner = 1; corner < 8; ++corner) {
        const Vector3 world = {
            (corner & 1) ? worldBox.max.x : worldBox.min.x,
            (corner & 2) ? worldBox.max.y : worldBox.min.y,
            (corner & 4) ? worldBox.max.z : worldBox.min.z };
        const Vector3 local = ToLocalPoint(world, frame);
        out.min.x = std::min(out.min.x, local.x);
        out.min.y = std::min(out.min.y, local.y);
        out.min.z = std::min(out.min.z, local.z);
        out.max.x = std::max(out.max.x, local.x);
        out.max.y = std::max(out.max.y, local.y);
        out.max.z = std::max(out.max.z, local.z);
    }
    return out;
}

Frustum ToLocalFrustum(const Frustum& worldFrustum, const OrientedFrame& frame) noexcept {
    // Substituting x_world = centroid + R x_local into n·x + d = 0 gives
    //   (R^T n)·x_local + (d + n·centroid) = 0,
    // i.e. n_local = R^T n_world and d_local = d_world + n_world·centroid.
    // Point classification is therefore INVARIANT: n_local·x_local + d_local
    // == n·x_world + d for every point, so the sign of every signed distance
    // — and with it the p-vertex test — is preserved exactly.
    Frustum local{};
    for (int i = 0; i < 6; ++i) {
        const FrustumPlane& src = worldFrustum.planes[i];
        FrustumPlane& dst = local.planes[i];
        dst.normal = { Dot3(frame.tangent, src.normal),
                       Dot3(frame.bitangent, src.normal),
                       Dot3(frame.normal, src.normal) };
        dst.distance = src.distance + Dot3(src.normal, frame.centroid);
    }
    return local;
}

} // namespace nosp::spatial::detail

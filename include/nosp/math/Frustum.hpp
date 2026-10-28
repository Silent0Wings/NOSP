#pragma once

// View-frustum primitives (backlog entry `interface-header-split`).
//
// `FrustumPlane` and `Frustum` were defined in nosp/spatial/SpatialIndex.hpp. They
// are pure math: six inward-facing planes and the conservative AABB-vs-frustum
// test, with no dependency on any spatial structure. They live here so that
// render and camera code can use them without including the spatial module.
//
// nosp::spatial re-exports both names with using-declarations in
// SpatialIndex.hpp, so existing `spatial::Frustum` spellings keep compiling.
//
// Header-only: `Intersects` is a per-box hot-path test and is kept inline.
// Floating-point evaluation order is part of the contract: do not "simplify"
// an expression without re-running the frustum parity tests.

#include "nosp/Core.hpp"

namespace nosp::math {

struct FrustumPlane {
    Vector3 normal;
    float distance;

    [[nodiscard]] constexpr float SignedDistance(Vector3 point) const noexcept {
        return (normal.x * point.x + normal.y * point.y + normal.z * point.z) + distance;
    }
};

struct Frustum {
    FrustumPlane planes[6]; // Left, Right, Bottom, Top, Near, Far

    [[nodiscard]] bool Intersects(const BoundingBox& box) const noexcept {
        for (const auto& plane : planes) {
            // Compute positive vertex (p-vertex) in direction of plane normal
            Vector3 p = {
                (plane.normal.x >= 0.0f) ? box.max.x : box.min.x,
                (plane.normal.y >= 0.0f) ? box.max.y : box.min.y,
                (plane.normal.z >= 0.0f) ? box.max.z : box.min.z
            };

            // Written negated so a NaN distance (a box with a NaN coordinate)
            // is REJECTED instead of passing every plane: such a box has no
            // position and is never visible (robust-frustum-coherency).
            if (!(plane.SignedDistance(p) >= 0.0f)) {
                return false; // Entirely outside this plane
            }
        }
        return true;
    }
};

} // namespace nosp::math

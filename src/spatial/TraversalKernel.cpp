#include "nosp/spatial/TraversalKernel.hpp"

#include "nosp/math/Geometry.hpp"

namespace nosp::spatial {

namespace detail {

// Thin forwarders. The ray/box slab test and the double-sided Moller-Trumbore
// ray/triangle test live once, in nosp/math/Geometry.hpp (RaySlab and
// RayTriangle). The argument order and the floating-point expression sequence
// are unchanged from the pre-forwarding bodies, which are preserved verbatim as
// `ref::` in tests/math/test_geometry.cpp.

/// Single source of the determinant threshold: the shared constant, not a copy.
inline constexpr float kTriangleDetEpsilon = nosp::math::kTriangleDetEpsilon;

float SlabTestInv(const BoundingBox& box, const Ray& ray, const Vector3& invDir,
                  float tMax) {
    return nosp::math::RaySlab(ray.position, invDir, box, tMax);
}

float TriIntersect(const Triangle& tri, const Ray& ray) {
    return nosp::math::RayTriangle(ray.position, ray.direction, tri.v0, tri.v1, tri.v2);
}

} // namespace detail

TraversalStats TraceRaySet(const FlatBVH& bvh, std::span<const Triangle> tris,
                           std::span<const Ray> rays, std::span<RayHit> outHits) {
    TraversalStats total;
    for (std::size_t i = 0; i < rays.size(); ++i) {
        TraversalStats one;
        const RayHit hit = TraverseRay<true>(bvh, tris, rays[i], &one);
        total.boxTests += one.boxTests;
        total.triTests += one.triTests;
        if (one.maxDepth > total.maxDepth) total.maxDepth = one.maxDepth;
        if (i < outHits.size()) outHits[i] = hit;
    }
    return total;
}

} // namespace nosp::spatial

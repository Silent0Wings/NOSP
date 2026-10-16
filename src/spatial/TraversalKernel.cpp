#include "nosp/spatial/TraversalKernel.hpp"

namespace nosp::spatial {

namespace detail {

float SlabTestInv(const BoundingBox& box, const Ray& ray, const Vector3& invDir,
                  float tMax) {
    // IEEE-safe slab test using the precomputed reciprocal: a parallel axis
    // gives +-inf on both bounds, and the sign-based ordering below still
    // classifies correctly (no 0 * inf: only invDir multiplications occur).
    // The slab order is chosen by the sign of invDir, not of direction: a
    // direction component of -0.0f compares >= 0 but its reciprocal is -inf,
    // and ordering by direction then made every such ray miss any box it does
    // not straddle on that axis (found by the counted grid DDA oracle test,
    // 2026-10-16). For every non-zero component the two signs agree, so results
    // are bit-identical to before; only the signed-zero case changes.
    float enter, exit;

    const float bx0 = (box.min.x - ray.position.x) * invDir.x;
    const float bx1 = (box.max.x - ray.position.x) * invDir.x;
    enter = (invDir.x >= 0.0f) ? bx0 : bx1;
    exit  = (invDir.x >= 0.0f) ? bx1 : bx0;

    const float by0 = (box.min.y - ray.position.y) * invDir.y;
    const float by1 = (box.max.y - ray.position.y) * invDir.y;
    const float ey = (invDir.y >= 0.0f) ? by0 : by1;
    const float xy = (invDir.y >= 0.0f) ? by1 : by0;
    if (ey > enter) enter = ey;
    if (xy < exit) exit = xy;

    const float bz0 = (box.min.z - ray.position.z) * invDir.z;
    const float bz1 = (box.max.z - ray.position.z) * invDir.z;
    const float ez = (invDir.z >= 0.0f) ? bz0 : bz1;
    const float xz = (invDir.z >= 0.0f) ? bz1 : bz0;
    if (ez > enter) enter = ez;
    if (xz < exit) exit = xz;

    // Miss: separated slabs, box entirely behind the origin (exit < 0), or entry beyond tMax.
    if (exit < 0.0f || enter > exit || enter > tMax) return -1.0f;
    // Origin inside box (enter < 0): entry distance is 0.0f.
    return (enter < 0.0f) ? 0.0f : enter;
}

float TriIntersect(const Triangle& tri, const Ray& ray) {
    // Möller-Trumbore, double-sided.
    // Epsilon policy: kTiny (1e-8f) on the determinant rejects degenerate
    // (zero-area) triangles; t >= 0 uses no epsilon so a hit exactly at the
    // ray origin counts — brute-force parity uses the identical predicate.
    constexpr float kTiny = 1e-8f;

    const Vector3 e1 = { tri.v1.x - tri.v0.x, tri.v1.y - tri.v0.y, tri.v1.z - tri.v0.z };
    const Vector3 e2 = { tri.v2.x - tri.v0.x, tri.v2.y - tri.v0.y, tri.v2.z - tri.v0.z };

    // p = dir x e2
    const float px = ray.direction.y * e2.z - ray.direction.z * e2.y;
    const float py = ray.direction.z * e2.x - ray.direction.x * e2.z;
    const float pz = ray.direction.x * e2.y - ray.direction.y * e2.x;

    const float det = e1.x * px + e1.y * py + e1.z * pz;
    if (det > -kTiny && det < kTiny) return -1.0f; // double-sided: |det|
    const float invDet = 1.0f / det;

    const float tx = ray.position.x - tri.v0.x;
    const float ty = ray.position.y - tri.v0.y;
    const float tz = ray.position.z - tri.v0.z;

    const float u = (tx * px + ty * py + tz * pz) * invDet;
    if (u < 0.0f || u > 1.0f) return -1.0f;

    // q = t x e1
    const float qx = ty * e1.z - tz * e1.y;
    const float qy = tz * e1.x - tx * e1.z;
    const float qz = tx * e1.y - ty * e1.x;

    const float v = (ray.direction.x * qx + ray.direction.y * qy + ray.direction.z * qz) * invDet;
    if (v < 0.0f || u + v > 1.0f) return -1.0f;

    const float t = (e2.x * qx + e2.y * qy + e2.z * qz) * invDet;
    return (t >= 0.0f) ? t : -1.0f;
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

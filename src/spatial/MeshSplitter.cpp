#include "nosp/spatial/MeshSplitter.hpp"

#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <cstdio>

namespace nosp::spatial {

namespace {

/// Local dot product — repo R6 convention: plain POD types, no raylib
/// function calls anywhere in this file.
[[nodiscard]] inline float Dot(const Vector3& a, const Vector3& b) {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

/// One axis component of a vector (axis is validated to 0..2 by callers).
[[nodiscard]] inline float Component(const Vector3& v, int axis) {
    switch (axis) {
        case 0:  return v.x;
        case 1:  return v.y;
        default: return v.z;
    }
}

/// Exact vertex equality — only used to collapse clip duplicates.
[[nodiscard]] inline bool SamePoint(const Vector3& a, const Vector3& b) {
    return a.x == b.x && a.y == b.y && a.z == b.z;
}

/// Triangle centroid c = (v0 + v1 + v2) / 3 (arch section 3.2): summed in
/// double and cast once, per the repo's double-precision-then-cast style.
[[nodiscard]] inline Vector3 Centroid(const Triangle& t) {
    const double x = (double(t.v0.x) + double(t.v1.x) + double(t.v2.x)) / 3.0;
    const double y = (double(t.v0.y) + double(t.v1.y) + double(t.v2.y)) / 3.0;
    const double z = (double(t.v0.z) + double(t.v1.z) + double(t.v2.z)) / 3.0;
    return { float(x), float(y), float(z) };
}

/// Grow \p box to include \p v; the first valid vertex seeds the box.
/// Non-finite vertices are ignored: a single NaN would poison every min/max
/// comparison below with no way to recover, and an empty side must stay
/// zeroed. Finite triangles contribute all three vertices (classified vertex
/// sets, not clipped — arch section 3.2).
inline void ExpandByVertex(BoundingBox& box, bool& seen, const Vector3& v) {
    if (!std::isfinite(v.x) || !std::isfinite(v.y) || !std::isfinite(v.z)) return;
    if (!seen) {
        box.min = v;
        box.max = v;
        seen = true;
        return;
    }
    if (v.x < box.min.x) box.min.x = v.x;
    if (v.x > box.max.x) box.max.x = v.x;
    if (v.y < box.min.y) box.min.y = v.y;
    if (v.y > box.max.y) box.max.y = v.y;
    if (v.z < box.min.z) box.min.z = v.z;
    if (v.z > box.max.z) box.max.z = v.z;
}

/// Sutherland-Hodgman clip of one triangle's vertex polygon against h = 0.
/// \p keepPositive selects the h >= 0 half-space (false selects h < 0).
/// Writes at most 4 vertices (3 originals + 2 crossings) into \p out and
/// returns the count. Pure stack math: no heap allocation on the
/// per-candidate split path.
inline int ClipPolygon(const Vector3 in[3], const SplitPlane& plane,
                       bool keepPositive, Vector3 out[4]) {
    int n = 0;
    for (int i = 0; i < 3; ++i) {
        const Vector3& a = in[i];
        const Vector3& b = in[(i + 1) % 3];
        const float ha = plane.SignedDistance(a);
        const float hb = plane.SignedDistance(b);
        const bool insideA = keepPositive ? (ha >= 0.0f) : (ha < 0.0f);
        const bool insideB = keepPositive ? (hb >= 0.0f) : (hb < 0.0f);

        if (insideA) out[n++] = a;
        if (insideA != insideB) {
            // Endpoint-clamped crossing parameter: differing inside-status
            // guarantees ha - hb != 0, and the clamp reproduces an exactly
            // on-plane endpoint bit-for-bit so the dedupe below can see it.
            const float t = ha / (ha - hb);
            if (t <= 0.0f) {
                out[n++] = a;
            } else if (t >= 1.0f) {
                out[n++] = b;
            } else {
                out[n++] = { a.x + t * (b.x - a.x),
                             a.y + t * (b.y - a.y),
                             a.z + t * (b.z - a.z) };
            }
        }
    }

    // Collapse duplicates (an on-plane vertex emits twice, once as the
    // inside vertex and once as the clamped crossing) including the
    // wrap-around pair, so fan triangulation never yields a zero-area sliver.
    int m = 0;
    for (int i = 0; i < n; ++i) {
        if (m > 0 && SamePoint(out[m - 1], out[i])) continue;
        out[m++] = out[i];
    }
    while (m > 1 && SamePoint(out[0], out[m - 1])) --m;
    return m;
}

} // namespace

// --- SplitPlane ------------------------------------------------------------

SplitPlane SplitPlane::AxisAligned(int axis, const BoundingBox& box, float t) {
    // Contract: axis in [0, 2]. Assert in debug builds; clamp in release so
    // a bad axis can never index outside the box.
    assert(axis >= 0 && axis <= 2 && "SplitPlane::AxisAligned: axis must be 0..2");
    if (axis < 0 || axis > 2) {
        std::fprintf(stderr, "[MeshSplitter] AxisAligned: axis %d out of range [0,2]; clamped\n",
                     axis);
    }
    const int a = axis < 0 ? 0 : (axis > 2 ? 2 : axis);

    // Unit normal for the chosen axis.
    SplitPlane plane;
    plane.normal = { 0.0f, 0.0f, 0.0f };
    if (a == 0)      plane.normal.x = 1.0f;
    else if (a == 1) plane.normal.y = 1.0f;
    else             plane.normal.z = 1.0f;

    // d = b_min,axis + t * (b_max,axis - b_min,axis), computed in double and
    // cast once. t is a precondition of [0, 1] (header); it is applied
    // literally per the spec formula, so out-of-range t extrapolates beyond
    // the box instead of silently clamping.
    const double bMin = double(Component(box.min, a));
    const double bMax = double(Component(box.max, a));
    plane.d = float(bMin + double(t) * (bMax - bMin));
    return plane;
}

SplitPlane SplitPlane::Oriented(const Vector3& n, float d) {
    // Stored as given (contract): no normalization, no re-orientation —
    // callers own the "unit normal" precondition.
    SplitPlane plane;
    plane.normal = n;
    plane.d = d;
    return plane;
}

float SplitPlane::SignedDistance(const Vector3& x) const {
    // h = n . x - d (arch section 3.2).
    return Dot(normal, x) - d;
}

// --- Stage 1: classification ----------------------------------------------

void MeshSplitter::ClassifyTriangles(const SplitPlane& plane,
                                     std::span<const Triangle> tris,
                                     std::span<std::uint32_t> indices,
                                     std::uint32_t& leftCount) {
    // In-place, allocation-free partition: on return indices is [left |
    // right] with left = centroid h >= 0. A triangle's centroid decides its
    // side (plan stage 1, item 2), and NaN distances fail h >= 0, so NaN
    // centroids land on the right automatically.
    //
    // NOTE on "input order": std::partition is deterministic (identical
    // inputs give identical output) but NOT stable — relative order inside a
    // side may differ from input order. std::stable_partition would keep it
    // but may allocate a temporary buffer, which this per-candidate hot path
    // (~153 splits per view) forbids, so std::partition is the contract here.
    const auto mid = std::partition(indices.begin(), indices.end(),
                                    [&](std::uint32_t idx) -> bool {
        if (static_cast<std::size_t>(idx) >= tris.size()) {
            return false; // caller bug guard: like NaN, routed to the right
        }
        const Vector3 c = Centroid(tris[idx]);
        return plane.SignedDistance(c) >= 0.0f;
    });
    leftCount = static_cast<std::uint32_t>(mid - indices.begin());
}

// --- Stage 2: child bounds -------------------------------------------------

SplitStats MeshSplitter::ComputeStats(std::span<const Triangle> tris,
                                      std::span<const std::uint32_t> indices,
                                      std::uint32_t leftCount) {
    SplitStats stats;

    // Defensive clamp: leftCount beyond the span would underflow rightCount.
    if (static_cast<std::size_t>(leftCount) > indices.size()) {
        leftCount = static_cast<std::uint32_t>(indices.size());
    }

    // [0, leftCount) = left child (h >= 0), [leftCount, N) = right child.
    // Each child's AABB expands over all three vertices of its triangles
    // (classified vertex sets, no clipping); no allocation anywhere.
    bool leftSeen = false;
    bool rightSeen = false;
    for (std::size_t i = 0; i < indices.size(); ++i) {
        const std::uint32_t idx = indices[i];
        if (static_cast<std::size_t>(idx) >= tris.size()) continue; // caller bug guard
        const Triangle& t = tris[idx];
        const bool isLeft = i < static_cast<std::size_t>(leftCount);
        BoundingBox& box = isLeft ? stats.leftBox : stats.rightBox;
        bool& seen = isLeft ? leftSeen : rightSeen;
        ExpandByVertex(box, seen, t.v0);
        ExpandByVertex(box, seen, t.v1);
        ExpandByVertex(box, seen, t.v2);
    }

    // Empty side -> zeroed box + zero area (the box default-initializes to
    // the zeroed state; re-zeroing here makes the contract explicit).
    if (!leftSeen) {
        stats.leftBox = BoundingBox{};
        stats.leftArea = 0.0f;
    } else {
        stats.leftArea = SurfaceArea(stats.leftBox);
    }
    if (!rightSeen) {
        stats.rightBox = BoundingBox{};
        stats.rightArea = 0.0f;
    } else {
        stats.rightArea = SurfaceArea(stats.rightBox);
    }

    stats.leftCount = leftCount;
    stats.rightCount = static_cast<std::uint32_t>(indices.size()) - leftCount;
    stats.overlapVolume = OverlapVolume(stats.leftBox, stats.rightBox);
    return stats;
}

SplitReject MeshSplitter::ValidateSplit(std::uint32_t leftCount,
                                        std::uint32_t rightCount,
                                        float minRatio) {
    // Degenerate-split-guard, checked in the header's order: empty parent,
    // then either side empty, then either side below minRatio.
    const std::uint64_t total = std::uint64_t(leftCount) + std::uint64_t(rightCount);
    if (total == 0) return SplitReject::EmptyParent;
    if (leftCount == 0) return SplitReject::LeftEmpty;
    if (rightCount == 0) return SplitReject::RightEmpty;

    // Float division, not double: a child fraction exactly equal to
    // minRatio (e.g. 1/20 vs 0.05f) must compare EQUAL so it passes —
    // double(1)/double(20) < double(0.05f) would wrongly reject it, and the
    // spec rejects only ratios strictly below minRatio.
    if (float(leftCount) / float(total) < minRatio) return SplitReject::LeftTooSmall;
    if (float(rightCount) / float(total) < minRatio) return SplitReject::RightTooSmall;
    return SplitReject::None;
}

// --- Stage 2 (stretch): exact polygon clipping -----------------------------

int MeshSplitter::ClipTriangle(const Triangle& tri, const SplitPlane& plane, Triangle out[3]) {
    const Vector3 v[3] = { tri.v0, tri.v1, tri.v2 };
    const float h[3] = { plane.SignedDistance(v[0]), plane.SignedDistance(v[1]),
                         plane.SignedDistance(v[2]) };

    // Degenerate input: a NaN vertex (or an infinite coordinate) poisons
    // every comparison and intersection below. This is the ONLY path that
    // returns 0 — a triangle entirely on the h < 0 side is NOT dropped, it
    // returns 1 piece untouched (out[0] == input), per the header.
    for (int i = 0; i < 3; ++i) {
        if (!std::isfinite(h[i])) return 0;
    }

    // Epsilon policy: eps = 1e-6f * (1 + |d|) — scale-aware, so the
    // tolerance grows with the plane's distance from the origin instead of
    // being a fixed world-unit sliver. Vertices within eps of the plane are
    // treated as lying on it.
    const float eps = 1e-6f * (1.0f + std::fabs(plane.d));

    const bool allLeft = h[0] >= -eps && h[1] >= -eps && h[2] >= -eps;
    const bool allRight = h[0] <= eps && h[1] <= eps && h[2] <= eps;
    if (allLeft || allRight) {
        out[0] = tri; // untouched: the whole triangle belongs to one side
        return 1;
    }

    // True straddler: some vertex is clearly below -eps and some clearly
    // above +eps, so both half-space clips are non-empty and no crossing
    // denominator can vanish. Clip against h = 0 exactly, then fan each
    // convex result (triangle -> 1 piece, quad -> 2 pieces). A plane cuts a
    // triangle into one triangle + one quad, so at most 1 + 2 = 3 pieces;
    // an on-plane vertex can yield 2 pieces instead. Area is conserved:
    // sum(piece areas) == input area (within floating-point epsilon).
    //
    // The return value is only a COUNT: pieces may span BOTH sides (out[0]
    // holds the h >= 0 pieces, then the h < 0 pieces) — callers re-classify
    // every piece by its centroid's SignedDistance.
    Vector3 leftPoly[4];
    Vector3 rightPoly[4];
    const int nL = ClipPolygon(v, plane, /*keepPositive=*/true, leftPoly);
    const int nR = ClipPolygon(v, plane, /*keepPositive=*/false, rightPoly);

    int count = 0;
    const Vector3* polys[2] = { leftPoly, rightPoly };
    const int sizes[2] = { nL, nR };
    for (int p = 0; p < 2; ++p) {
        for (int i = 1; i + 1 < sizes[p]; ++i) {
            // Piece-count invariant: a triangle cut by a plane yields at
            // most 3 pieces (see above); assert guards the proof, the if
            // keeps the release build inside out[3].
            assert(count < 3 && "ClipTriangle: more than 3 pieces is impossible");
            if (count >= 3) return count;
            out[count++] = Triangle{ polys[p][0], polys[p][i], polys[p][i + 1] };
        }
    }
    return count;
}

// --- Convenience -----------------------------------------------------------

float MeshSplitter::SurfaceArea(const BoundingBox& box) {
    // SA = 2 * (dx*dy + dy*dz + dx*dz), computed in double and cast once.
    // A zero (or inverted) extent means the box is empty -> no surface.
    const double dx = double(box.max.x) - double(box.min.x);
    const double dy = double(box.max.y) - double(box.min.y);
    const double dz = double(box.max.z) - double(box.min.z);
    if (dx <= 0.0 || dy <= 0.0 || dz <= 0.0) return 0.0f;
    return float(2.0 * (dx * dy + dy * dz + dx * dz));
}

float MeshSplitter::OverlapVolume(const BoundingBox& a, const BoundingBox& b) {
    // Product of the positive extents of the intersection box; any axis
    // whose extents do not overlap contributes a non-positive extent -> 0
    // (disjoint boxes return 0).
    const double ex = std::min(double(a.max.x), double(b.max.x)) -
                      std::max(double(a.min.x), double(b.min.x));
    const double ey = std::min(double(a.max.y), double(b.max.y)) -
                      std::max(double(a.min.y), double(b.min.y));
    const double ez = std::min(double(a.max.z), double(b.max.z)) -
                      std::max(double(a.min.z), double(b.min.z));
    if (ex <= 0.0 || ey <= 0.0 || ez <= 0.0) return 0.0f;
    return float(ex * ey * ez);
}

} // namespace nosp::spatial

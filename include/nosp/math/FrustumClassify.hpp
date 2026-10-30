#pragma once

// Plane-coherent frustum tests and the three-way box classification
// (runtime-latency-zero-alloc-bridge `robust-frustum-coherency`, speed half).
//
// Two ideas, both RESULT-IDENTICAL to Frustum::Intersects:
//
//  1. Plane coherency. A box that was rejected by plane k is, for a spatially
//     coherent traversal, likely rejected by plane k again. The probe tests
//     the cached plane first and starts the plane loop there. "Rejected by
//     ANY plane" does not depend on the order planes are visited, so the
//     verdict is the same bit for bit; only the number of plane evaluations
//     changes. The cache is one int in the per-query probe (stack local, no
//     allocation).
//
//  2. Inside / Outside / Intersecting. Outside == !Frustum::Intersects(box).
//     Inside additionally requires the n-vertex (the box corner farthest
//     AGAINST each plane normal) to be on the inner side of all six planes,
//     i.e. the whole box is in the frustum. A subtree whose bounding box is
//     Inside holds only boxes that Frustum::Intersects accepts, so a caller
//     may emit all its ids without any per-box test.
//
// Why Inside is exact in floating point, not only in real arithmetic:
// SignedDistance is a chain of correctly rounded multiplies and adds, each
// monotone in its operand, and the p-/n-vertex selection picks the matching
// extreme coordinate per axis. So for a box C contained in a box N (per axis
// N.min <= C.min <= C.max <= N.max), SignedDistance(p-vertex of C) >=
// SignedDistance(n-vertex of N) >= 0 for every plane. NaN fails the negated
// comparison, so a NaN-bounded node is never Inside. Containment must hold
// per axis with C non-inverted (min <= max); the indices therefore disable
// the shortcut for any build that holds an inverted box (`allowInside`).
//
// Header-only; floating-point evaluation order matches Frustum::Intersects.

#include "nosp/math/Frustum.hpp"

#include <cstdint>

namespace nosp::math {

/// Optional test counters (a counter, never wall-clock): filled by a probe
/// when a stats pointer is attached. Not thread-shared: one per scratch.
struct FrustumQueryStats {
    std::uint64_t nodeTests = 0;      ///< node / cell classifications
    std::uint64_t boxTests = 0;       ///< per-object exact tests
    std::uint64_t planeTests = 0;     ///< plane evaluations (p- and n-vertex pairs count once)
    std::uint64_t insideSubtrees = 0; ///< nodes / cells emitted wholesale
    std::uint64_t idsWithoutTest = 0; ///< ids emitted with no per-box test
};

enum class FrustumClass : std::uint8_t { Outside, Intersecting, Inside };

/// Per-query frustum tester. `legacy` reproduces the pre-coherency behaviour
/// (Frustum::Intersects, no Inside) for A/B timing and parity.
struct FrustumProbe {
    const Frustum* frustum = nullptr;
    FrustumQueryStats* stats = nullptr;
    int cached = 0;            ///< plane that rejected last, tested first
    bool legacy = false;
    bool allowInside = true;   ///< false: Classify never returns Inside

    [[nodiscard]] static constexpr Vector3 PVertex(const FrustumPlane& pl,
                                                   const BoundingBox& b) noexcept {
        return { (pl.normal.x >= 0.0f) ? b.max.x : b.min.x,
                 (pl.normal.y >= 0.0f) ? b.max.y : b.min.y,
                 (pl.normal.z >= 0.0f) ? b.max.z : b.min.z };
    }
    [[nodiscard]] static constexpr Vector3 NVertex(const FrustumPlane& pl,
                                                   const BoundingBox& b) noexcept {
        return { (pl.normal.x >= 0.0f) ? b.min.x : b.max.x,
                 (pl.normal.y >= 0.0f) ? b.min.y : b.max.y,
                 (pl.normal.z >= 0.0f) ? b.min.z : b.max.z };
    }

    /// Exact per-object test; same verdict as Frustum::Intersects(box).
    [[nodiscard]] bool Visible(const BoundingBox& box) noexcept {
        if (stats != nullptr) ++stats->boxTests;
        return Pass(box);
    }

    /// Node / cell test: Outside iff !Intersects(box); Inside only when
    /// allowInside and the whole box is on the inner side of every plane.
    [[nodiscard]] FrustumClass Classify(const BoundingBox& box) noexcept {
        if (stats != nullptr) ++stats->nodeTests;
        if (legacy || !allowInside) {
            return Pass(box) ? FrustumClass::Intersecting : FrustumClass::Outside;
        }
        bool inside = true;
        int i = cached;
        for (int k = 0; k < 6; ++k, ++i) {
            if (i >= 6) i -= 6;
            const FrustumPlane& pl = frustum->planes[i];
            if (stats != nullptr) ++stats->planeTests;
            if (!(pl.SignedDistance(PVertex(pl, box)) >= 0.0f)) {
                cached = i;
                return FrustumClass::Outside;
            }
            if (inside && !(pl.SignedDistance(NVertex(pl, box)) >= 0.0f)) inside = false;
        }
        return inside ? FrustumClass::Inside : FrustumClass::Intersecting;
    }

private:
    [[nodiscard]] bool Pass(const BoundingBox& box) noexcept {
        if (legacy) {
            if (stats != nullptr) stats->planeTests += 6;
            return frustum->Intersects(box);
        }
        int i = cached;
        for (int k = 0; k < 6; ++k, ++i) {
            if (i >= 6) i -= 6;
            const FrustumPlane& pl = frustum->planes[i];
            if (stats != nullptr) ++stats->planeTests;
            if (!(pl.SignedDistance(PVertex(pl, box)) >= 0.0f)) {
                cached = i;
                return false;
            }
        }
        return true;
    }
};

} // namespace nosp::math

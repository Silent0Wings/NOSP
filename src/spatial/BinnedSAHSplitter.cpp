#include "nosp/spatial/BinnedSAHSplitter.hpp"

#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstdint>

namespace nosp::spatial {

namespace {

// Everything here is pure POD math — zero raylib function calls (repo R6) and
// zero heap allocation on the Evaluate(Scratch) path: the bin scratch is
// caller-owned, and the sweep keeps only running accumulators on the stack.

/// Bin-count clamp: two bins is the minimum that separates anything; 256 is
/// the largest count the fixed sweep arrays must ever hold.
constexpr std::uint32_t kMinBins = 2u;
constexpr std::uint32_t kMaxBins = 256u;

/// One axis component of a vector (axis validated to 0..2 by callers).
[[nodiscard]] inline float Component(const Vector3& v, std::uint32_t axis) {
    switch (axis) {
        case 0:  return v.x;
        case 1:  return v.y;
        default: return v.z;
    }
}

/// Centroid component c = (min + max) / 2, summed in double and returned in
/// double so the binning below never loses precision before the floor.
[[nodiscard]] inline double CentroidComponent(const BoundingBox& b, std::uint32_t axis) {
    return (double(Component(b.min, axis)) + double(Component(b.max, axis))) * 0.5;
}

/// True only when every corner is finite — a NaN/inf box would poison the
/// min/max folds and the SAH ratio, so it is dropped the same way
/// MeshSplitter/SplitConstrainedBuilder drop non-finite vertices.
[[nodiscard]] inline bool IsFiniteBox(const BoundingBox& b) {
    return std::isfinite(b.min.x) && std::isfinite(b.min.y) && std::isfinite(b.min.z) &&
           std::isfinite(b.max.x) && std::isfinite(b.max.y) && std::isfinite(b.max.z);
}

/// Grow \p dst to include \p src; the first contribution seeds it verbatim.
/// A zero-initialized box must never be treated as geometry at the origin
/// (that would inflate every parent/child area), hence the seen flag.
inline void GrowBox(BoundingBox& dst, bool& seen, const BoundingBox& src) {
    if (!seen) {
        dst = src;
        seen = true;
        return;
    }
    if (src.min.x < dst.min.x) dst.min.x = src.min.x;
    if (src.min.y < dst.min.y) dst.min.y = src.min.y;
    if (src.min.z < dst.min.z) dst.min.z = src.min.z;
    if (src.max.x > dst.max.x) dst.max.x = src.max.x;
    if (src.max.y > dst.max.y) dst.max.y = src.max.y;
    if (src.max.z > dst.max.z) dst.max.z = src.max.z;
}

/// Surface area 2*(dx*dy + dy*dz + dx*dz) in double, with the "any
/// non-positive extent -> 0" rule — identical semantics to
/// MeshSplitter::SurfaceArea so areas are comparable across the repo.
[[nodiscard]] inline double SurfaceArea(const BoundingBox& box) {
    const double dx = double(box.max.x) - double(box.min.x);
    const double dy = double(box.max.y) - double(box.min.y);
    const double dz = double(box.max.z) - double(box.min.z);
    if (dx <= 0.0 || dy <= 0.0 || dz <= 0.0) return 0.0;
    return 2.0 * (dx * dy + dy * dz + dx * dz);
}

/// Config after defensive normalization. Ct is allowed to be zero (and even
/// negative — it only shifts every cost equally); only non-finite Ct falls
/// back to 1.0. Ci must stay finite and positive because it scales the whole
/// area term, so 0/NaN/inf fall back to 1.2 (mirrors SplitConstrainedBuilder).
struct NormConfig {
    std::uint32_t binCount = 16;
    std::size_t leafSize = 8;
    double ct = 1.0;
    double ci = 1.2;
};

[[nodiscard]] inline NormConfig Normalize(const BinnedSAHSplitter::Config& cfg) {
    NormConfig c;
    c.binCount = std::clamp<std::uint32_t>(cfg.binCount, kMinBins, kMaxBins);
    c.leafSize = cfg.leafSize;
    c.ct = std::isfinite(cfg.traversalCost) ? double(cfg.traversalCost) : 1.0;
    c.ci = (std::isfinite(cfg.intersectionCost) && cfg.intersectionCost > 0.0f)
               ? double(cfg.intersectionCost)
               : 1.2;
    return c;
}

} // namespace

void BinnedSAHSplitter::Scratch::Resize(std::uint32_t binCount) {
    // Clamp so Resize(x) always sizes for exactly the bin count Evaluate
    // derives from the same clamp — Resize(cfg.binCount) before
    // Evaluate(cfg) can never undersize the buffers.
    const std::uint32_t k = std::clamp<std::uint32_t>(binCount, kMinBins, kMaxBins);
    const std::size_t sz = static_cast<std::size_t>(k);
    counts.resize(3u * sz);
    bins.resize(3u * sz);
    suffixArea.resize(sz);
}

BinnedSAHSplitter::Candidate BinnedSAHSplitter::Evaluate(std::span<const BoundingBox> boxes,
                                                         const Config& cfg) {
    // Convenience path: a fresh scratch is cheap and the allocation is
    // explicitly permitted here; the sweep itself stays allocation-free.
    Scratch scratch;
    scratch.Resize(cfg.binCount);
    return Evaluate(boxes, cfg, scratch);
}

BinnedSAHSplitter::Candidate BinnedSAHSplitter::Evaluate(std::span<const BoundingBox> boxes,
                                                         const Config& cfg, Scratch& scratch) {
    Candidate result;

    const NormConfig c = Normalize(cfg);
    const std::size_t n = boxes.size();
    if (n == 0) return result;             // empty span: nothing to split
    if (n <= c.leafSize) return result;    // at/below leaf size: no useful split

    const std::size_t K = c.binCount;
    // Caller contract: Resize(K) must have been called. Undersized scratch is
    // a caller bug; assert in debug, fall back to invalid in release so the
    // sweep can never index out of bounds.
    assert(scratch.counts.size() >= 3u * K && "Scratch::Resize(binCount) not called with the clamped bin count");
    if (scratch.counts.size() < 3u * K || scratch.bins.size() < 3u * K ||
        scratch.suffixArea.size() < K) {
        return result;
    }

    // Parent AABB = union of every finite box (order-independent min/max, so
    // descending / duplicated input orders produce the identical box).
    BoundingBox parent{};
    bool parentSeen = false;
    std::size_t finiteCount = 0;
    for (const BoundingBox& b : boxes) {
        if (!IsFiniteBox(b)) continue;
        GrowBox(parent, parentSeen, b);
        ++finiteCount;
    }
    if (!parentSeen) return result;

    // Degenerate flat/point parent: every area ratio would divide by zero.
    // Return invalid rather than inf/NaN (task requirement).
    const double parentArea = SurfaceArea(parent);
    if (!(parentArea > 0.0)) return result;

    const double invParentArea = 1.0 / parentArea;

    double bestCost = std::numeric_limits<double>::infinity();
    int bestAxis = -1;
    float bestPlane = 0.0f;
    std::size_t bestLeft = 0, bestRight = 0;
    float bestLeftArea = 0.0f, bestRightArea = 0.0f;

    for (std::uint32_t axis = 0; axis < 3; ++axis) {
        // Centroid range on this axis. The range is independent of K, which
        // is what makes 32 bins an exact refinement of 16 bins (the 32-bin
        // boundaries include every 16-bin boundary -> "more bins never worse").
        double lo = std::numeric_limits<double>::infinity();
        double hi = -std::numeric_limits<double>::infinity();
        for (const BoundingBox& b : boxes) {
            if (!IsFiniteBox(b)) continue;
            const double cc = CentroidComponent(b, axis);
            if (cc < lo) lo = cc;
            if (cc > hi) hi = cc;
        }
        const double extent = hi - lo;
        // Zero-extent axis (all centroids identical) has a single non-empty
        // bin: no boundary can separate the set, so skip the axis.
        if (!(extent > 0.0)) continue;

        const double invScale = double(K) / extent;

        // Reset only the live count prefix for this axis. The bin boxes are
        // NOT cleared: a bin's box is only ever read when its count > 0, and
        // a count > 0 bin is seeded (assigned verbatim) on its first primitive
        // this axis, so stale bytes are never observed.
        for (std::size_t b = 0; b < K; ++b) {
            scratch.counts[axis * K + b] = 0u;
        }

        // Bin every finite box by its centroid on this axis.
        for (const BoundingBox& b : boxes) {
            if (!IsFiniteBox(b)) continue;
            const double t = (CentroidComponent(b, axis) - lo) * invScale;
            // Clamp to [0, K-1]: a non-finite or out-of-range t (float
            // rounding can nudge a centroid past lo/hi) folds to an edge bin
            // instead of an unchecked float->int cast.
            std::uint32_t bi = 0;
            if (t >= 0.0 && t < double(K)) {
                bi = static_cast<std::uint32_t>(t); // floor into [0, K-1]
            } else if (t >= double(K)) {
                bi = static_cast<std::uint32_t>(K - 1u);
            } // else NaN or below lo -> bin 0

            BoundingBox& binBox = scratch.bins[axis * K + bi];
            std::uint32_t& cnt = scratch.counts[axis * K + bi];
            if (cnt == 0u) {
                binBox = b; // first primitive seeds the bin verbatim
            } else {
                // Union into the existing bin box. The count doubles as the
                // "seen" gate, so a zero-count bin is always re-seeded above
                // and never read as stale geometry.
                if (b.min.x < binBox.min.x) binBox.min.x = b.min.x;
                if (b.min.y < binBox.min.y) binBox.min.y = b.min.y;
                if (b.min.z < binBox.min.z) binBox.min.z = b.min.z;
                if (b.max.x > binBox.max.x) binBox.max.x = b.max.x;
                if (b.max.y > binBox.max.y) binBox.max.y = b.max.y;
                if (b.max.z > binBox.max.z) binBox.max.z = b.max.z;
            }
            ++cnt;
        }

        // Back-to-front suffix sweep: suffixArea[b] = area(union of bins
        // [b .. K-1]). Reuses the single per-axis buffer in Scratch.
        {
            BoundingBox run{};
            bool runSeen = false;
            for (std::size_t b = K; b-- > 0;) {
                if (scratch.counts[axis * K + b] > 0u) {
                    GrowBox(run, runSeen, scratch.bins[axis * K + b]);
                }
                scratch.suffixArea[b] = float(SurfaceArea(run));
            }
        }

        // Front-to-back prefix sweep over the K-1 bin boundaries. Ascending
        // boundary order combined with the strict '<' below is what makes
        // ties resolve to the lowest axis then the lowest plane (R6-style
        // determinism).
        BoundingBox leftBox{};
        bool leftSeen = false;
        std::size_t leftN = 0;
        for (std::size_t i = 0; i + 1 < K; ++i) {
            if (scratch.counts[axis * K + i] > 0u) {
                GrowBox(leftBox, leftSeen, scratch.bins[axis * K + i]);
            }
            leftN += scratch.counts[axis * K + i];
            const std::size_t rightN = finiteCount - leftN;
            if (leftN == 0 || rightN == 0) continue; // both sides must be non-empty

            const double saL = SurfaceArea(leftBox);
            const double saR = double(scratch.suffixArea[i + 1]);
            const double cost = c.ct + c.ci * ((saL * double(leftN) + saR * double(rightN)) * invParentArea);
            if (cost < bestCost) { // STRICT '<' -> first candidate wins ties
                bestCost = cost;
                bestAxis = static_cast<int>(axis);
                bestPlane = float(lo + double(i + 1) * (extent / double(K)));
                bestLeft = leftN;
                bestRight = rightN;
                bestLeftArea = float(saL);
                bestRightArea = float(saR);
            }
        }
    }

    if (bestAxis < 0) return result; // no axis produced a usable boundary

    result.axis = bestAxis;
    result.plane = bestPlane;
    result.leftCount = bestLeft;
    result.rightCount = bestRight;
    result.leftArea = bestLeftArea;
    result.rightArea = bestRightArea;
    result.cost = float(bestCost);
    return result;
}

} // namespace nosp::spatial

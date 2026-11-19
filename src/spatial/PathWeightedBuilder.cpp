#include "nosp/spatial/PathWeightedBuilder.hpp"

#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <immintrin.h> // SSE min/max unions: SAME fold as SplitConstrainedBuilder.cpp
#include <limits>
#include <vector>

namespace nosp::spatial {

namespace {

// Path-weighted binned-SAH builder (plan_path_specialized_partition.md Stage 1
// Item 2, Stage 2 Items 1-3).
//
// BIT-IDENTITY CONTRACT (alpha == 0 -> BuildDefaultSAH, node for node).
// SplitConstrainedBuilder.cpp keeps its machinery in an anonymous namespace, so
// this file MIRRORS it line for line rather than calling it:
//   - Centroid()            double sum / 3.0, cast once
//   - ExpandByVertex / PrimRec   per-primitive tight box + centroid records
//   - PadBox / ExpandByBox  SSE _mm_min_ps/_mm_max_ps unions (tie rules identical)
//   - AreaFrom / PadArea    double expression, "area > 0 else 0", float round trip
//   - TightBox              prim-ordered ExpandByBox fold
//   - FindBestSplit         adaptive bin count, per-axis reciprocal scale, merged
//                           3-axis binning with clamped bin index, occupied-bin
//                           scoring, strict '<' in (axis, boundary) order, leaf
//                           termination `!(cost < ci * N)`
//   - the cascade           count > leafSize && depth < maxDepth, std::partition
//                           on the packed bin triple, inherited sweep boxes
//   - uint16 halving rule   count > 0xFFFF below the depth cap
//   - emission              both child slots pushed back-to-back, then left, right
//   - cold cap (plan R2)    a cold node above leafSizeCold always gets a split
//                           attempt; if plain SAH declines, ForcedMedianSplit
// The ONLY change is the scoring line. When no ray term is active (alpha == 0, a
// cold node, or a node without rays) the LITERAL SAH expression
//     ct + ci * ((saL * nL + saR * nR) * invParentArea)
// is evaluated, so every comparison is identical to the baseline. When the ray
// term is active:
//     ct + ci * (alpha * rayTerm + (1 - alpha) * saTerm)
// where saTerm is that same SAH bracket and
//     rayTerm = (cL * nL + cR * nR) / R,   c* = #node rays entering the child box.
// This equals sum over children of p(child) * N(child) with
// p(child) = alpha * c/R + (1 - alpha) * SA(child)/SA(parent).

constexpr std::uint32_t kMaxLeafCount = 0xFFFFu;
constexpr std::uint32_t kMaxDepthHard = kMaxStackDepth - 1u;
constexpr std::uint16_t kColdLeafCap = 64; // plan R2

[[nodiscard]] inline float Component(const Vector3& v, std::uint32_t axis) {
    switch (axis) {
        case 0:  return v.x;
        case 1:  return v.y;
        default: return v.z;
    }
}

[[nodiscard]] inline Vector3 Centroid(const Triangle& t) {
    const double x = (double(t.v0.x) + double(t.v1.x) + double(t.v2.x)) / 3.0;
    const double y = (double(t.v0.y) + double(t.v1.y) + double(t.v2.y)) / 3.0;
    const double z = (double(t.v0.z) + double(t.v1.z) + double(t.v2.z)) / 3.0;
    return { float(x), float(y), float(z) };
}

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

struct PadBox {
    float mn[4];
    float mx[4];
};

inline void ExpandByBox(PadBox& dst, bool& dstSeen, const PadBox& src, bool srcSeen) {
    if (!srcSeen) return;
    if (!dstSeen) {
        dst = src;
        dstSeen = true;
        return;
    }
    _mm_storeu_ps(dst.mn, _mm_min_ps(_mm_loadu_ps(src.mn), _mm_loadu_ps(dst.mn)));
    _mm_storeu_ps(dst.mx, _mm_max_ps(_mm_loadu_ps(src.mx), _mm_loadu_ps(dst.mx)));
}

[[nodiscard]] inline double AreaFrom(const float* mn, const float* mx) {
    const double dx = std::max(0.0, double(mx[0]) - double(mn[0]));
    const double dy = std::max(0.0, double(mx[1]) - double(mn[1]));
    const double dz = std::max(0.0, double(mx[2]) - double(mn[2]));
    const double area = 2.0 * (dx * dy + dy * dz + dx * dz);
    if (!(area > 0.0)) return 0.0;
    return double(float(area));
}

[[nodiscard]] inline double SurfaceAreaSah(const BoundingBox& box) {
    return AreaFrom(&box.min.x, &box.max.x);
}

[[nodiscard]] inline double PadArea(const PadBox& box) {
    return AreaFrom(box.mn, box.mx);
}

[[nodiscard]] inline int DominantAxis(const BoundingBox& box) {
    const double dx = double(box.max.x) - double(box.min.x);
    const double dy = double(box.max.y) - double(box.min.y);
    const double dz = double(box.max.z) - double(box.min.z);
    if (dx >= dy && dx >= dz) return 0;
    if (dy >= dz) return 1;
    return 2;
}

/// Same normalization as SplitConstrainedBuilder's NormalizeConfig (the fields
/// the unforced SAH cascade reads).
struct SahConfig {
    std::uint32_t leafSize = 4;
    std::uint32_t binCount = 16;
    std::uint32_t maxDepth = 48;
    double ct = 1.0;
    double ci = 1.2;
};

[[nodiscard]] inline SahConfig NormalizeConfig(const BuildConfig& cfg) {
    SahConfig c;
    c.leafSize = std::max<std::uint32_t>(static_cast<std::uint32_t>(cfg.leafSize), 1u);
    c.binCount = std::clamp<std::uint32_t>(static_cast<std::uint32_t>(cfg.binCount), 2u, 64u);
    c.maxDepth = std::min<std::uint32_t>(static_cast<std::uint32_t>(cfg.maxDepth), kMaxDepthHard);
    c.ct = std::isfinite(cfg.traversalCost) ? double(cfg.traversalCost) : 1.0;
    c.ci = (std::isfinite(cfg.intersectionCost) && cfg.intersectionCost > 0.0f)
               ? double(cfg.intersectionCost)
               : 1.2;
    return c;
}

struct PrimRec {
    Vector3 centroid;
    PadBox box;
    bool seen;
};

/// Per-build state. Everything is a local of Build(): no thread_local buffers,
/// so this builder is independent of SplitConstrainedBuilder's non-reentrancy
/// precondition (the reference build has fully finished before this exists).
struct BuildCtx {
    std::span<const Triangle> tris;
    SahConfig cfg;
    BuildArena& arena;
    const PrimRec* recs;
    float alpha;
    std::uint32_t kMin;
    std::uint32_t leafCold;
    std::span<const Ray> rays;
    const float* tHit; ///< per ray: reference first-hit t (slightly inflated) or +inf
    PathBuildStats* stats;
    std::uint32_t* coldCapBreaches; ///< Diagnostic: cold leaves above leafSizeCold (not in PathBuildStats)
};

[[nodiscard]] inline BvhNode MakeNode(const BoundingBox& box, std::uint32_t leftOrFirst,
                                      std::uint32_t count, std::uint8_t axis) {
    assert(count <= kMaxLeafCount && "BvhNode::count is uint16");
    return BvhNode{ box, leftOrFirst, static_cast<std::uint16_t>(count), axis };
}

[[nodiscard]] BoundingBox TightBox(const BuildCtx& ctx, std::uint32_t first, std::uint32_t count) {
    const std::span<const std::uint32_t> indices(ctx.arena.indices);
    const std::size_t n = ctx.tris.size();
    PadBox fold{};
    bool seen = false;
    for (std::uint32_t i = first; i < first + count; ++i) {
        const std::uint32_t idx = indices[i];
        if (static_cast<std::size_t>(idx) >= n) continue;
        const PrimRec& rec = ctx.recs[idx];
        ExpandByBox(fold, seen, rec.box, rec.seen);
    }
    BoundingBox box{};
    if (seen) {
        box.min = { fold.mn[0], fold.mn[1], fold.mn[2] };
        box.max = { fold.mx[0], fold.mx[1], fold.mx[2] };
    }
    return box;
}

[[nodiscard]] inline BoundingBox ToBox(const PadBox& p) {
    BoundingBox b{};
    b.min = { p.mn[0], p.mn[1], p.mn[2] };
    b.max = { p.mx[0], p.mx[1], p.mx[2] };
    return b;
}

/// Number of the node's rays whose clipped segment enters \p box (unseen box ->
/// no primitive geometry -> 0).
[[nodiscard]] std::uint32_t CountEntering(const BuildCtx& ctx, const std::vector<std::uint32_t>& rayIdx,
                                          const PadBox& box, bool seen) {
    if (!seen) return 0;
    const BoundingBox b = ToBox(box);
    std::uint32_t c = 0;
    for (const std::uint32_t r : rayIdx) {
        if (PathWeightedBuilder::SegmentEntersBox(ctx.rays[r], ctx.tHit[r], b)) ++c;
    }
    return c;
}

struct SahSplit {
    bool valid = false;
    std::uint32_t axis = 0;
    std::uint32_t boundary = 0;
    double cost = 0.0;
    PadBox leftBox{};
    bool leftSeen = false;
    PadBox rightBox{};
    bool rightSeen = false;
};

/// FindBestSplit of SplitConstrainedBuilder.cpp with one extra input: when
/// \p useRay is true the scoring bracket blends in the ray term (see the file
/// header). Everything else, including loop order and tie-breaking, is
/// unchanged; with useRay == false this is the baseline function.
[[nodiscard]] SahSplit FindBestSplit(const BuildCtx& ctx, std::uint32_t first, std::uint32_t count,
                                     const BoundingBox& box, bool useRay,
                                     const std::vector<std::uint32_t>& rayIdx) {
    SahSplit best;
    best.cost = std::numeric_limits<double>::infinity();

    const double parentArea = SurfaceAreaSah(box);
    if (!(parentArea > 0.0)) return SahSplit{};

    const double leafCost = ctx.cfg.ci * double(count);
    const std::uint32_t binCount = (count < ctx.cfg.binCount) ? count : ctx.cfg.binCount;
    const std::span<const std::uint32_t> indices(ctx.arena.indices);
    const double invParentArea = 1.0 / parentArea;

    // Ray-term constants (unused unless useRay).
    const double alphaD = double(ctx.alpha);
    const double oneMinusAlpha = 1.0 - alphaD;
    const double invRays = useRay && !rayIdx.empty() ? 1.0 / double(rayIdx.size()) : 0.0;

    std::array<std::array<std::uint32_t, 64>, 3> binN;
    std::array<std::array<PadBox, 64>, 3> binBox;
    std::array<std::array<bool, 64>, 3> binSeen;

    double lo[3] = {};
    double invScale[3] = {};
    bool usable[3] = {};
    for (std::uint32_t axis = 0; axis < 3; ++axis) {
        lo[axis] = double(Component(box.min, axis));
        const double extent = double(Component(box.max, axis)) - lo[axis];
        usable[axis] = extent > 0.0;
        invScale[axis] = usable[axis] ? double(binCount) / extent : 0.0;
        if (!usable[axis]) continue;
        for (std::uint32_t b = 0; b < binCount; ++b) {
            binN[axis][b] = 0;
            binSeen[axis][b] = false;
        }
    }

    for (std::uint32_t i = first; i < first + count; ++i) {
        const std::uint32_t idx = indices[i];
        if (static_cast<std::size_t>(idx) >= ctx.tris.size()) continue;
        const PrimRec& rec = ctx.recs[idx];
        std::uint32_t packed = 0;
        for (std::uint32_t axis = 0; axis < 3; ++axis) {
            if (!usable[axis]) continue;
            const double t = (double(Component(rec.centroid, axis)) - lo[axis]) * invScale[axis];
            std::uint32_t b = 0;
            if (t >= 0.0 && t < double(binCount)) {
                b = static_cast<std::uint32_t>(t);
            } else if (t >= double(binCount)) {
                b = binCount - 1;
            }
            ++binN[axis][b];
            ExpandByBox(binBox[axis][b], binSeen[axis][b], rec.box, rec.seen);
            packed |= b << (6u * axis);
        }
        ctx.arena.centroidsOrder[idx] = packed;
    }

    for (std::uint32_t axis = 0; axis < 3; ++axis) {
        if (!usable[axis]) continue;

        std::array<std::uint32_t, 64> occ;
        std::uint32_t occN = 0;
        for (std::uint32_t b = 0; b < binCount; ++b) {
            if (binN[axis][b] != 0) occ[occN++] = b;
        }

        std::array<PadBox, 64> sufBox;
        std::array<bool, 64> sufSeen;
        std::array<double, 64> sufArea;
        {
            PadBox run{};
            bool runSeen = false;
            for (std::uint32_t k = occN; k-- > 0;) {
                sufBox[k] = run;
                sufSeen[k] = runSeen;
                sufArea[k] = PadArea(run);
                if (binSeen[axis][occ[k]]) ExpandByBox(run, runSeen, binBox[axis][occ[k]], true);
            }
        }

        PadBox leftBox{};
        bool leftSeen = false;
        std::uint32_t leftN = 0;
        for (std::uint32_t k = 0; k < occN; ++k) {
            const std::uint32_t b = occ[k];
            if (b + 1 >= binCount) break;

            if (binSeen[axis][b]) ExpandByBox(leftBox, leftSeen, binBox[axis][b], true);
            leftN += binN[axis][b];
            const std::uint32_t rightN = count - leftN;
            if (rightN == 0) continue;

            const double saL = PadArea(leftBox);
            const double saR = sufArea[k];
            double cost;
            if (!useRay) {
                // LITERAL baseline expression (alpha == 0 / cold / ray-less node).
                cost = ctx.cfg.ct +
                       ctx.cfg.ci * ((saL * double(leftN) + saR * double(rightN)) * invParentArea);
            } else {
                const double saTerm = (saL * double(leftN) + saR * double(rightN)) * invParentArea;
                const double cL = double(CountEntering(ctx, rayIdx, leftBox, leftSeen));
                const double cR = double(CountEntering(ctx, rayIdx, sufBox[k], sufSeen[k]));
                const double rayTerm = (cL * double(leftN) + cR * double(rightN)) * invRays;
                cost = ctx.cfg.ct + ctx.cfg.ci * (alphaD * rayTerm + oneMinusAlpha * saTerm);
            }
            if (cost < best.cost) {
                best.valid = true;
                best.axis = axis;
                best.boundary = b + 1;
                best.cost = cost;
                best.leftBox = leftBox;
                best.leftSeen = leftSeen;
                best.rightBox = sufBox[k];
                best.rightSeen = sufSeen[k];
            }
        }
    }

    if (best.valid && !(best.cost < leafCost)) best.valid = false;
    return best;
}

/// Sort key for ForcedMedianSplit: the centroid on \p axis, with non-finite values
/// mapped to +infinity so the comparator stays a strict weak order.
[[nodiscard]] inline float ForcedKey(const BuildCtx& ctx, std::uint32_t idx, std::uint32_t axis) {
    const float c = Component(ctx.recs[idx].centroid, axis);
    return std::isfinite(c) ? c : std::numeric_limits<float>::infinity();
}

/// R2 forced split (plan_path_specialized_partition.md §1.4, Risk R2) for a cold
/// node above leafSizeCold whose plain SAH split was declined (zero extent, no
/// valid bin boundary, or SAH prefers a leaf). Object median along the axis of
/// the largest finite centroid extent (first axis wins ties). The range is
/// stable-sorted by (centroid on that axis, primitive index), a total order, so
/// equal centroids have a fixed order; std::nth_element does not guarantee one.
/// Identical centroids on every axis therefore split by primitive index order.
/// Requires count >= 2. Returns the left count (count / 2) and writes the axis.
[[nodiscard]] std::uint32_t ForcedMedianSplit(const BuildCtx& ctx, std::uint32_t first, std::uint32_t count,
                                              std::uint32_t& axisOut) {
    assert(count >= 2 && "forced split needs two primitives");
    const std::span<const std::uint32_t> indices(ctx.arena.indices);
    double lo[3] = {};
    double hi[3] = {};
    bool any[3] = {};
    for (std::uint32_t i = first; i < first + count; ++i) {
        const std::uint32_t idx = indices[i];
        assert(static_cast<std::size_t>(idx) < ctx.tris.size() && "arena indices are a permutation");
        for (std::uint32_t axis = 0; axis < 3; ++axis) {
            const float c = Component(ctx.recs[idx].centroid, axis);
            if (!std::isfinite(c)) continue;
            const double d = double(c);
            if (!any[axis]) {
                lo[axis] = d;
                hi[axis] = d;
                any[axis] = true;
            } else {
                if (d < lo[axis]) lo[axis] = d;
                if (d > hi[axis]) hi[axis] = d;
            }
        }
    }

    std::uint32_t axis = 0;
    double bestExtent = -1.0;
    for (std::uint32_t a = 0; a < 3; ++a) {
        const double extent = any[a] ? hi[a] - lo[a] : 0.0;
        if (extent > bestExtent) {
            bestExtent = extent;
            axis = a;
        }
    }

    const auto beginIt = ctx.arena.indices.begin() + static_cast<std::ptrdiff_t>(first);
    const auto endIt = beginIt + static_cast<std::ptrdiff_t>(count);
    std::stable_sort(beginIt, endIt, [&ctx, axis](std::uint32_t a, std::uint32_t b) -> bool {
        const float ka = ForcedKey(ctx, a, axis);
        const float kb = ForcedKey(ctx, b, axis);
        if (ka != kb) return ka < kb;
        return a < b;
    });
    axisOut = axis;
    return count / 2;
}

/// Emits the subtree over arena.indices[first, first + count) into the
/// pre-pushed \p slot. \p parentRays holds the PARENT's rays (those entering the
/// parent box); this node filters them against its own box on entry, which also
/// covers children that have no sweep box (halving path). A ray may enter both
/// children, so ray index lists cannot be partitioned in place the way the
/// primitive range is; each node owns its own filtered list instead.
void EmitSubtree(const BuildCtx& ctx, std::uint32_t slot, std::uint32_t first, std::uint32_t count,
                 std::uint32_t depth, const std::vector<std::uint32_t>& parentRays,
                 const PadBox* inherited, bool inheritedSeen) {
    assert(count > 0 && "empty range must never reach the emitter");
    assert(slot < ctx.arena.nodes.size() && "slot must be pushed before emission");

    BoundingBox box{};
    if (inherited != nullptr && inheritedSeen) {
        box = ToBox(*inherited);
    } else {
        box = TightBox(ctx, first, count);
    }

    const bool trackRays = ctx.alpha > 0.0f;
    std::vector<std::uint32_t> rayIdx;
    if (trackRays) {
        rayIdx.reserve(parentRays.size());
        for (const std::uint32_t r : parentRays) {
            if (PathWeightedBuilder::SegmentEntersBox(ctx.rays[r], ctx.tHit[r], box)) rayIdx.push_back(r);
        }
    }

    // Cold rule (Stage 2 Item 3): fewer than kMin rays -> no cost-driven split.
    const bool cold = trackRays && rayIdx.size() < ctx.kMin;
    // A node with no rays at all (possible only for kMin == 0) has no p_ray to
    // normalise by: it falls back to plain SAH like a cold node, but is not
    // counted as cold.
    const bool useRay = trackRays && !cold && !rayIdx.empty();
    // Cold cap (plan R2): a cold node holds at most leafSizeCold primitives. A cold
    // node above that cap is never a leaf while it can still split: plain SAH is
    // tried first and, when it declines, ForcedMedianSplit is used.
    const bool coldOverCap = cold && count > ctx.leafCold;

    bool doSplit = false;
    std::uint32_t leftCount = 0;
    std::uint8_t splitAxis = 0;
    bool bestValidForChildren = false;
    PadBox childLeftBox{};
    bool childLeftSeen = false;
    PadBox childRightBox{};
    bool childRightSeen = false;

    // A cold node at or below the cap is a leaf (empty branch, falls through to the
    // emission below). A cold node above the cap at depth >= maxDepth also stays a
    // leaf: the hard depth limit wins over the cap. That leaf is counted as cold and
    // recorded in the coldCapBreaches diagnostic.
    if (cold && !coldOverCap) {
        // Cold leaf at or below the cap: no split.
    } else if ((count > ctx.cfg.leafSize || coldOverCap) && depth < ctx.cfg.maxDepth) {
        const SahSplit best = FindBestSplit(ctx, first, count, box, useRay, rayIdx);
        if (best.valid) {
            const auto beginIt = ctx.arena.indices.begin() + static_cast<std::ptrdiff_t>(first);
            const auto endIt = beginIt + static_cast<std::ptrdiff_t>(count);
            const std::uint32_t boundary = best.boundary;
            const std::uint32_t shift = 6u * best.axis;
            const auto mid = std::partition(beginIt, endIt, [&](std::uint32_t idx) -> bool {
                if (static_cast<std::size_t>(idx) >= ctx.tris.size()) return false;
                return ((ctx.arena.centroidsOrder[idx] >> shift) & 0x3Fu) < boundary;
            });
            const std::uint32_t lc = static_cast<std::uint32_t>(mid - beginIt);
            if (lc > 0 && lc < count) {
                doSplit = true;
                leftCount = lc;
                splitAxis = static_cast<std::uint8_t>(best.axis);
                bestValidForChildren = best.valid;
                childLeftBox = best.leftBox;
                childLeftSeen = best.leftSeen;
                childRightBox = best.rightBox;
                childRightSeen = best.rightSeen;
            }
        }
        // R2: plain SAH declined a cold node above the cap -> forced median split.
        if (!doSplit && coldOverCap && count >= 2) {
            std::uint32_t forcedAxis = 0;
            leftCount = ForcedMedianSplit(ctx, first, count, forcedAxis);
            splitAxis = static_cast<std::uint8_t>(forcedAxis);
            doSplit = true;
        }
    }

    // uint16 leaf-count overflow: halve (same rule as the baseline). Cold nodes
    // reach this only above the cap past the depth limit; halving still prevents
    // the uint16 count from dropping primitives.
    if (!doSplit && count > kMaxLeafCount && depth < kMaxDepthHard) {
        doSplit = true;
        leftCount = count / 2;
        splitAxis = static_cast<std::uint8_t>(DominantAxis(box));
    }

    if (!doSplit) {
        const std::uint32_t leafCount = std::min(count, kMaxLeafCount);
        ctx.arena.nodes[slot] =
            MakeNode(box, first, leafCount, static_cast<std::uint8_t>(DominantAxis(box)));
        // Every leaf of a cold node is a cold leaf. A cold leaf above the cap here
        // hit the depth limit (or has a single primitive under a cap of 0); it is
        // counted as cold in PathBuildStats and in the local diagnostic, since the
        // stats struct has no field for "cold and over the cap".
        if (coldOverCap) ++*ctx.coldCapBreaches;
        if (ctx.stats != nullptr) {
            if (cold) {
                ++ctx.stats->coldLeaves;
                ctx.stats->coldPrimitives += count;
            } else {
                ++ctx.stats->hotLeaves;
            }
        }
        return;
    }

    assert(leftCount > 0 && leftCount < count && "partition must leave both sides non-empty");
    const std::uint32_t leftSlot = static_cast<std::uint32_t>(ctx.arena.nodes.size());
    ctx.arena.nodes.push_back(BvhNode{});
    ctx.arena.nodes.push_back(BvhNode{});
    ctx.arena.nodes[slot] = MakeNode(box, leftSlot, 0, splitAxis);

    // Children see THIS node's ray list (already filtered to the node box).
    EmitSubtree(ctx, leftSlot, first, leftCount, depth + 1, rayIdx,
                bestValidForChildren ? &childLeftBox : nullptr, childLeftSeen);
    EmitSubtree(ctx, leftSlot + 1, first + leftCount, count - leftCount, depth + 1, rayIdx,
                bestValidForChildren ? &childRightBox : nullptr, childRightSeen);
}

} // namespace

bool PathWeightedBuilder::SegmentEntersBox(const Ray& ray, float tMax, const BoundingBox& box) noexcept {
    // Closed slab test in double. Rejects NaN tMax / negative tMax, non-finite
    // ray data and inverted boxes. A zero direction component is handled
    // explicitly (the origin must lie inside the slab) so no 0 * inf NaN arises.
    if (!(tMax >= 0.0f)) return false;
    const double o[3] = { ray.position.x, ray.position.y, ray.position.z };
    const double d[3] = { ray.direction.x, ray.direction.y, ray.direction.z };
    const double lo[3] = { box.min.x, box.min.y, box.min.z };
    const double hi[3] = { box.max.x, box.max.y, box.max.z };
    double t0 = 0.0;
    double t1 = double(tMax); // may be +infinity
    for (int a = 0; a < 3; ++a) {
        if (!std::isfinite(o[a]) || !std::isfinite(d[a])) return false;
        if (!(lo[a] <= hi[a])) return false;
        if (d[a] == 0.0) {
            if (!(o[a] >= lo[a] && o[a] <= hi[a])) return false;
            continue;
        }
        const double inv = 1.0 / d[a];
        double ta = (lo[a] - o[a]) * inv;
        double tb = (hi[a] - o[a]) * inv;
        if (ta > tb) std::swap(ta, tb);
        if (ta > t0) t0 = ta;
        if (tb < t1) t1 = tb;
        if (t0 > t1) return false;
    }
    return true;
}

bool PathWeightedBuilder::Build(std::span<const Triangle> tris, std::span<const Ray> trainingRays,
                                const PathBuildConfig& cfg, BuildArena& arena, FlatBVH& out,
                                std::string& err, PathBuildStats* stats) {
    out.nodes.clear();
    out.primIndices.clear();
    err.clear();
    if (stats != nullptr) *stats = PathBuildStats{};

    if (!(cfg.alpha >= 0.0f && cfg.alpha <= 1.0f)) {
        err = "PathWeightedBuilder: alpha must lie in [0, 1]";
        return false;
    }
    if (cfg.leafSizeCold > kColdLeafCap || cfg.leafSizeCold < cfg.base.leafSize) {
        err = "PathWeightedBuilder: leafSizeCold must lie in [base.leafSize, 64]";
        return false;
    }
    if (tris.empty()) {
        err = "PathWeightedBuilder: empty triangle set";
        return false;
    }

    // --- Reference tree + per-ray first hit (Stage 2 Item 1) -------------------
    // Completed BEFORE anything below runs: BuildDefaultSAH owns thread_local
    // buffers and forbids re-entrancy. It gets its own arena so the caller's
    // arena is untouched until our own recursion starts.
    std::vector<float> tHit(trainingRays.size(), std::numeric_limits<float>::infinity());
    if (!trainingRays.empty()) {
        BuildArena refArena;
        const FlatBVH ref = SplitConstrainedBuilder::BuildDefaultSAH(tris, cfg.base, refArena);
        std::vector<RayHit> hits(trainingRays.size());
        (void)TraceRaySet(ref, tris, trainingRays, std::span<RayHit>(hits));
        std::uint64_t nHit = 0;
        for (std::size_t i = 0; i < hits.size(); ++i) {
            if (hits[i].t >= 0.0f) {
                // Tiny relative inflation so a hit lying exactly on a child-box
                // face is not lost to float rounding in the slab test.
                tHit[i] = hits[i].t * (1.0f + 1e-5f) + 1e-6f;
                ++nHit;
            }
        }
        if (stats != nullptr) stats->referenceHits = nHit;
    }

    // --- Own build state (no thread_local use) ---------------------------------
    const std::size_t n = tris.size();
    arena.Reset();
    arena.Reserve(static_cast<std::uint32_t>(n));
    arena.indices.resize(n);
    arena.centroidsOrder.resize(n);

    std::vector<PrimRec> recs(n);
    for (std::size_t i = 0; i < n; ++i) {
        arena.indices[i] = static_cast<std::uint32_t>(i);
        PrimRec& rec = recs[i];
        rec.centroid = Centroid(tris[i]);
        BoundingBox bb{};
        bool bbSeen = false;
        ExpandByVertex(bb, bbSeen, tris[i].v0);
        ExpandByVertex(bb, bbSeen, tris[i].v1);
        ExpandByVertex(bb, bbSeen, tris[i].v2);
        rec.box.mn[0] = bb.min.x;
        rec.box.mn[1] = bb.min.y;
        rec.box.mn[2] = bb.min.z;
        rec.box.mn[3] = 0.0f;
        rec.box.mx[0] = bb.max.x;
        rec.box.mx[1] = bb.max.y;
        rec.box.mx[2] = bb.max.z;
        rec.box.mx[3] = 0.0f;
        rec.seen = bbSeen;
    }

    // Diagnostic: cold leaves above leafSizeCold (depth limit reached). Not exported
    // because PathBuildStats is fixed by the header; the tree is still valid.
    std::uint32_t coldCapBreaches = 0;
    const BuildCtx ctx{ tris,          NormalizeConfig(cfg.base), arena,
                        recs.data(),   cfg.alpha,                 cfg.kMin,
                        static_cast<std::uint32_t>(cfg.leafSizeCold),
                        trainingRays,  tHit.data(),               stats,
                        &coldCapBreaches };

    std::vector<std::uint32_t> allRays;
    if (cfg.alpha > 0.0f) {
        allRays.resize(trainingRays.size());
        for (std::size_t i = 0; i < allRays.size(); ++i) allRays[i] = static_cast<std::uint32_t>(i);
    }

    arena.nodes.push_back(BvhNode{}); // root slot
    EmitSubtree(ctx, 0, 0, static_cast<std::uint32_t>(n), 0, allRays, nullptr, false);

    out.nodes.assign(arena.nodes.begin(), arena.nodes.end());
    out.primIndices.assign(arena.indices.begin(), arena.indices.end());
    return true;
}

} // namespace nosp::spatial

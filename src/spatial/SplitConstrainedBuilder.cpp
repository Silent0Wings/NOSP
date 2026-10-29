#include "nosp/spatial/SplitConstrainedBuilder.hpp"

#include "nosp/spatial/MeshSplitter.hpp" // ClassifyTriangles, SurfaceArea

#include <algorithm>
#include <array>
#include <immintrin.h> // SSE min/max unions (baseline x86-64: SSE1 only)
#include <cassert>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <limits>
#include <type_traits>

namespace nosp::spatial {

namespace {

// Binned-SAH core + emission for SplitConstrainedBuilder
// (plan_split_constrained_bvh_builder.md sections 5.1/5.2/8; requirements
// R1-R6). Everything here is pure POD math — zero raylib function calls
// (repo R6), zero heap allocation on the build path: bin scratch is
// fixed-size stack data and all index/centroid storage lives in the arena.

// --- Shared constants -------------------------------------------------------

/// Largest primitive count representable in BvhNode::count (uint16).
constexpr std::uint32_t kMaxLeafCount = 0xFFFFu;

/// Hard depth cap: kMaxStackDepth - 1 (the kernel stack holds one entry per
/// tree level including the root, so a tree whose deepest node sits at depth
/// 63 exactly fills kMaxStackDepth = 64 entries — plan section 8).
constexpr std::uint32_t kMaxDepthHard = kMaxStackDepth - 1u;

// --- Small geometry helpers (double-then-cast house style) ------------------

/// One axis component of a vector (axis validated to 0..2 by callers).
[[nodiscard]] inline float Component(const Vector3& v, std::uint32_t axis) {
    switch (axis) {
        case 0:  return v.x;
        case 1:  return v.y;
        default: return v.z;
    }
}

/// Triangle centroid c = (v0 + v1 + v2) / 3: summed in double, cast once.
/// Identical formula to MeshSplitter.cpp, so SAH binning and
/// MeshSplitter::ClassifyTriangles always reason about the same points.
[[nodiscard]] inline Vector3 Centroid(const Triangle& t) {
    const double x = (double(t.v0.x) + double(t.v1.x) + double(t.v2.x)) / 3.0;
    const double y = (double(t.v0.y) + double(t.v1.y) + double(t.v2.y)) / 3.0;
    const double z = (double(t.v0.z) + double(t.v1.z) + double(t.v2.z)) / 3.0;
    return { float(x), float(y), float(z) };
}

/// Grow \p box to include \p v; the first finite vertex seeds the box.
/// Non-finite vertices are skipped — a single NaN would poison every min/max
/// comparison with no way to recover (same policy as MeshSplitter.cpp).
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

/// Box in the union-friendly padded layout: 4-wide lanes so SSE min/max can
/// process an entire corner pair per instruction. Lane 3 is a deterministic
/// scratch pad (kept 0 by the operations below) — it is NEVER read back as
/// geometry: every consumer (SurfaceArea, node emission) reads lanes 0..2.
/// Declared in the public header (detail::PadBox) so BuildArena can hold records.
using detail::PadBox;

/// Union of two boxes under the same seen-protocol: an unseen source
/// contributes nothing, an unseen destination adopts the source verbatim.
/// Needed because a zero-initialized box must never be treated as geometry
/// at the origin (that would inflate every parent/child area).
///
/// The six scalar compares are folded into two packed ops. Bit-identity of
/// min/max (the reason this is safe): _mm_min_ps/_mm_max_ps return the
/// SECOND operand on any tie — including +0/-0 ties — and when either
/// operand is NaN, which is exactly the scalar rule "update dst only when
/// src is strictly better" (ties and NaN keep dst). All sources are
/// finite-filtered anyway, so only the tie rule can differ, and it matches.
inline void ExpandByBox(PadBox& dst, bool& dstSeen,
                        const PadBox& src, bool srcSeen) {
    if (!srcSeen) return;
    if (!dstSeen) {
        dst = src;
        dstSeen = true;
        return;
    }
    _mm_storeu_ps(dst.mn, _mm_min_ps(_mm_loadu_ps(src.mn), _mm_loadu_ps(dst.mn)));
    _mm_storeu_ps(dst.mx, _mm_max_ps(_mm_loadu_ps(src.mx), _mm_loadu_ps(dst.mx)));
}

/// Surface area for the SAH sweep: reproduces MeshSplitter::SurfaceArea
/// BIT-EXACTLY (identical double expression, same float rounding on the way
/// out, same "any non-positive extent -> 0" rule) but inlines it. The sweep
/// calls this ~47k times per build and MeshSplitter lives in another TU
/// (no LTO), so the cross-TU call overhead was a measurable slice of the
/// budget (phase profile: "prefix"/"saOther"). MeshSplitter::SurfaceArea is
/// untouched — its public contract and every other consumer stay as-is.
[[nodiscard]] inline double AreaFrom(const float* mn, const float* mx) {
    // project-sah-weak-on-hdc (fixed 2026-10-17): this used to return 0 when ANY
    // extent was <= 0, so a FLAT box (triangles of one axis-aligned plane, one zero
    // extent) read as degenerate and FindBestSplit made it a leaf -- every leaf on
    // high_depth_complexity (32 stacked quads). A flat box has a real SAH area
    // (2 * dx * dz); only a line or a point (>= 2 zero extents) has none. Negative
    // extents (an empty / inverted box) clamp to 0.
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

/// Same expression over the padded layout (lanes 0..2 only), so sweep areas
/// stay bit-identical whether the box came from a fold or a SIMD union.
[[nodiscard]] inline double PadArea(const PadBox& box) {
    return AreaFrom(box.mn, box.mx);
}

/// Dominant extent axis of \p box; ties resolve to the LOWEST axis so the
/// choice is bit-deterministic (R6). Used as the axis hint for leaves (which
/// have no split of their own) and for the count-overflow midpoint split.
[[nodiscard]] inline int DominantAxis(const BoundingBox& box) {
    const double dx = double(box.max.x) - double(box.min.x);
    const double dy = double(box.max.y) - double(box.min.y);
    const double dz = double(box.max.z) - double(box.min.z);
    if (dx >= dy && dx >= dz) return 0;
    if (dy >= dz) return 1;
    return 2;
}

// --- Normalized configuration -----------------------------------------------

/// BuildConfig after the defensive local normalization documented in the
/// header. This is deliberately NOT PartitionConfig validation (that is the
/// separate partition-config-schema task): silent std::max/min clamps are the
/// contract here because a bad config value must never walk off the
/// fixed-size bin scratch or make the SAH math degenerate (plan section 8).
struct SahConfig {
    std::uint32_t leafSize = 4; ///< clamped to >= 1
    std::uint32_t binCount = 16; ///< clamped to [2, 64] (fixed scratch bound)
    std::uint32_t maxDepth = 48; ///< clamped to <= kMaxDepthHard (63)
    double ct = 1.0;             ///< traversal cost (finite)
    double ci = 1.2;             ///< intersection cost (finite and > 0)
    float minTriangleRatio = MeshSplitter::kDefaultMinTriangleRatio; ///< forced-tree degenerate guard
};

[[nodiscard]] inline SahConfig NormalizeConfig(const BuildConfig& cfg) {
    SahConfig c;
    // leafSize >= 1: 0 would forbid size-based leaves entirely.
    c.leafSize = std::max<std::uint32_t>(static_cast<std::uint32_t>(cfg.leafSize), 1u);
    // binCount in [2, 64]: two buckets is the minimum that separates
    // anything, and 64 is the compile-time scratch bound — bin scratch is a
    // fixed-size stack array, so an oversized config must clamp, never grow.
    c.binCount = std::clamp<std::uint32_t>(static_cast<std::uint32_t>(cfg.binCount), 2u, 64u);
    // maxDepth <= kMaxStackDepth - 1: deeper trees would overflow the
    // traversal kernel's fixed stack (plan section 8).
    c.maxDepth = std::min<std::uint32_t>(static_cast<std::uint32_t>(cfg.maxDepth), kMaxDepthHard);
    // Ct: 0 is legal and must survive (plan config-edge test: "Ct=0 behaves,
    // no NaN in SAH"); only non-finite input falls back to the spec default.
    c.ct = std::isfinite(cfg.traversalCost) ? double(cfg.traversalCost) : 1.0;
    // Ci: must stay positive AND finite — it scales both C_SAH and the
    // Ci * N leaf cost, so 0/NaN/inf would poison every termination decision
    // (spec 2.3). Non-positive or non-finite input falls back to 1.2f.
    c.ci = (std::isfinite(cfg.intersectionCost) && cfg.intersectionCost > 0.0f)
               ? double(cfg.intersectionCost)
               : 1.2;
    // Degenerate-split threshold: must stay a usable fraction in (0, 0.5]. A
    // non-finite or out-of-range value falls back to the frozen default rather
    // than disabling the guard (0 would accept a one-triangle child as a
    // "valid" split and reintroduce the degenerate trees the guard exists to
    // prevent). Only BuildWithSplitTree's forced nodes read this.
    c.minTriangleRatio = (std::isfinite(cfg.minTriangleRatio) &&
                          cfg.minTriangleRatio > 0.0f && cfg.minTriangleRatio <= 0.5f)
                             ? cfg.minTriangleRatio
                             : MeshSplitter::kDefaultMinTriangleRatio;
    return c;
}

// --- Forced-root plane orientation ------------------------------------------

/// Bounds a forced node's NODE-LOCAL normalized offset is clamped into before
/// the plane is derived. Shared with the labeler, the .nospdp writer and the
/// ONNX decoder (contract: node offsets live in [0.05, 0.95]), so a t = 0 or
/// t = 1 prediction is pulled back to a plane that can still divide a node
/// instead of producing a guaranteed one-sided split.
inline constexpr float kMinForcedPlaneT = 0.05f;
inline constexpr float kMaxForcedPlaneT = 0.95f;
/// Ordering axis for a FORCED root node: the dominant component of the plane
/// normal (ties resolve to the lowest axis). For an axis-aligned plane this is
/// exactly its axis; for an oriented root (R4) it is the axis along which the
/// kernel orders the two children.
///
/// WHY THIS MATTERS (forced-root-child-order, found 2026-10-06): the
/// traversal kernel visits the LEFT slot first whenever ray.direction[axis]
/// >= 0, i.e. it assumes the left slot holds the LOWER side along node.axis --
/// the layout every SAH node has. Child order never changes which triangle a
/// ray hits, but it changes how many boxes and triangles the ray tests before
/// the closest hit prunes the far child, and that count IS the labeler's cost.
/// The forced root used to put the h >= 0 side (the UPPER side for a +axis
/// normal) in the left slot and stamp oriented roots with axis 3 (folded to
/// Z), so every forced-root candidate visited its far child first: SAH's own
/// root partition, forced through this builder, measured +20% over SAH on the
/// bunny. See EmitSubtree's forced branch for the orientation fix.
/// (OrderingAxis itself lives in SplitConstrainedBuilder.hpp, shared with the
/// ordering-residual diagnostic.)

[[nodiscard]] inline float NormalComponent(const SplitPlane& plane, int axis) {
    return axis == 0 ? plane.normal.x : (axis == 1 ? plane.normal.y : plane.normal.z);
}

// --- One-shot diagnostics ----------------------------------------------------

/// Empty-side fallback for BuildWithSplit (plan section 8). The
/// ground-truth sweep invokes the builder once per candidate plane (~153
/// times), and t=0/t=1 candidates routinely leave one side empty — a
/// per-call log would bury real errors, so the first occurrence is the only
/// one (single-threaded builder, no synchronization needed yet).
void LogEmptyRootFallbackOnce(std::uint32_t count, std::uint32_t leftCount) {
    static bool logged = false;
    if (logged) return;
    logged = true;
    std::fprintf(stderr,
                 "[SplitConstrainedBuilder] forced root leaves an empty side "
                 "(N=%u, left=%u) -> single-leaf fallback\n",
                 static_cast<unsigned>(count), static_cast<unsigned>(leftCount));
}

/// One-shot log for the otherwise-impossible uint16 leaf-count clamp in
/// EmitSubtree: >65535 primitives parked in a single leaf at the depth cap.
void LogLeafCountClampOnce() {
    static bool logged = false;
    if (logged) return;
    logged = true;
    std::fprintf(stderr,
                 "[SplitConstrainedBuilder] leaf exceeded BvhNode::count range "
                 "(>65535 prims at the depth cap); clamping to 65535\n");
}

// --- Per-primitive build cache ------------------------------------------------

/// One primitive's precomputed record: its centroid (bit-identical to
/// Centroid() above — filled from the SAME Vector3 value) and the tight AABB
/// of its finite vertices, folded in exactly the ExpandByVertex(v0, v1, v2)
/// order with the same non-finite skip rule. Hot paths read this instead of
/// Triangle + per-vertex isfinite: the phase profile showed binning/TightBox
/// dominated the budget, most of it spent re-testing 9 isfinite() per prim
/// visit and re-reading the 36-byte Triangle — this record answers both once
/// per build.
///
/// Bit-identity argument (why pre-folding cannot change output): a sequential
/// strict-'<' min/max fold reaches exactly the state stored here after
/// finishing one primitive, so folding record R into a running box yields the
/// same bits as folding R's vertices one by one — including the +-0 tie rule
/// (first-encountered zero wins, and an equal-valued zero never satisfies
/// '<'). Ties and NaN behave identically because no arithmetic is involved,
/// only value selection over the same vertex set in the same relative order.
/// Fields: centroid is the same double-then-cast value as Centroid(); box is the
/// tight AABB of the finite vertices (v0, v1, v2 fold); seen is false when no
/// vertex is finite, in which case the record contributes nothing.
/// Storage: BuildArena::primRecs (declared in the public header).
using PrimRec = detail::PrimRecord;

/// Re-entrancy depth, per thread. A trivially destructible thread_local int is
/// safe at thread exit; only the non-trivial containers were a problem.
#ifndef NDEBUG
static thread_local int gBuildDepth = 0;
struct NestingScopeGuard {
    NestingScopeGuard() {
        assert(gBuildDepth == 0 && "SplitConstrainedBuilder must not be called re-entrantly on the same thread!");
        ++gBuildDepth;
    }
    ~NestingScopeGuard() {
        --gBuildDepth;
    }
};
#endif

/// Byte-exact snapshot of the triangle span the arena's records (primRecs) were
/// derived from (Triangle is the 36-byte POD from TraversalKernel.hpp — 3
/// Vector3, no padding). Stored as BuildArena::primRecsSrc; Build*() reserves
/// it at entry (Reserve), so the resize() in PrepareArena never allocates on a
/// warm arena. This snapshot is the cache's ENTIRE validity state; the span's
/// data pointer is deliberately NOT part of it (the records are a pure
/// function of span content, so the address the content lives at is
/// irrelevant).
///
/// Cache contract (mirrored in the public header): callers MAY mutate the
/// triangle span in place between builds. Validity is a byte-exact comparison
/// of the incoming span against this snapshot, so ANY change — in place or via
/// a fresh span at any address — misses and the records are recomputed. There
/// is no silent wrong-tree path for any caller.
///
/// Correctness argument (why a hit is provably valid, not merely likely):
/// identical bytes -> identical floats -> an identical derivation, so on a hit
/// the cached records are exactly the records this span would produce; any
/// changed byte (wherever it lives) makes the comparison nonzero -> miss. The
/// converse direction is conservative in the safe way: a MISS can also come
/// from bytes the derivation never reads (padding), costing one redundant
/// re-derivation — never a stale hit.
///
/// Trade-off (probe vs exhaustive — decided design): the guarded derivation is
/// O(N) with a heavy per-element constant (a 3-way double division + 9
/// isfinite() tests + an AABB fold per primitive), and a depth/axis sweep
/// re-enters the builder ~20x over the SAME span (the ground-truth sweep up to
/// 153x), so skipping it is worth guarding. Exact validation adds one O(N)
/// byte comparison per build — a single SIMD memcmp, a few cycles per element:
/// 1 heavy derivation + k cheap compares is still far below k heavy
/// derivations. The old heuristic fingerprint (roughly 64 strided samples per
/// build — constant-time in N, despite a stale comment calling it
/// "O(sqrt(N))-ish" — plus four quadrant probes) was cheaper still but only
/// PROBABLE: a mutation that left every probed triangle identical returned a
/// STALE hit, and the build silently emitted a tree for data it never saw.
/// Probability is the wrong currency for tree correctness, so the probe
/// fields, MakePrimRecKey and SameKey are gone in favour of the byte compare.
///
/// Cost: one O(N) byte comparison per build. Memory: one extra 36-byte-per-
/// triangle snapshot in the arena (BuildArena::primRecsSrc).
static_assert(std::is_trivially_copyable_v<Triangle> && sizeof(Triangle) == 36,
              "primRecsSrc snapshot assumes the 36-byte POD Triangle");

// --- Build context -----------------------------------------------------------

/// Per-build state threaded through the recursion. No globals: all mutable
/// state (index scratch, record cache, content snapshot) flows through the
/// arena reference (a reference member in a const context still designates
/// mutable storage). \p recs aliases arena.primRecs.data() for the current build.
struct BuildCtx {
    std::span<const Triangle> tris;
    const SahConfig cfg;
    BuildArena& arena;
    const PrimRec* recs;
};

/// Assemble a 32-byte BvhNode; \p count doubles as the leaf primitive count
/// (0 marks an internal node) and the pad member takes its default 0.
[[nodiscard]] inline BvhNode MakeNode(const BoundingBox& box, std::uint32_t leftOrFirst,
                                      std::uint32_t count, std::uint8_t axis) {
    assert(count <= kMaxLeafCount && "BvhNode::count is uint16");
    return BvhNode{ box, leftOrFirst, static_cast<std::uint16_t>(count), axis };
}

// --- Queries -----------------------------------------------------------------

/// Tight AABB of the primitive range [first, first + count): the union of
/// all three vertices of every triangle (vertex-set semantics, no clipping —
/// same policy as MeshSplitter). A range with no finite vertex at all yields
/// the zeroed box; its surface area is 0 and cannot poison SAH ratios.
[[nodiscard]] BoundingBox TightBox(const BuildCtx& ctx, std::uint32_t first,
                                   std::uint32_t count) {
    const std::span<const std::uint32_t> indices(ctx.arena.indices);
    const std::size_t n = ctx.tris.size();
    PadBox fold{};
    bool seen = false;
    for (std::uint32_t i = first; i < first + count; ++i) {
        const std::uint32_t idx = indices[i];
        if (static_cast<std::size_t>(idx) >= n) continue; // caller-bug guard
        const PrimRec& rec = ctx.recs[idx];
        ExpandByBox(fold, seen, rec.box, rec.seen); // same fold as v0,v1,v2 — see PrimRec
    }
    BoundingBox box{};
    if (seen) { // lanes 0..2 are the scalar-fold values; unseen == zeroed box
        box.min = { fold.mn[0], fold.mn[1], fold.mn[2] };
        box.max = { fold.mx[0], fold.mx[1], fold.mx[2] };
    }
    return box;
}

/// Result of the binned-SAH sweep: the cheapest (axis, boundary) split that
/// beats the leaf cost. \p boundary means "left child = centroid bin <
/// boundary", so a valid boundary lies in [1, binCount).
struct SahSplit {
    bool valid = false;
    std::uint32_t axis = 0;
    std::uint32_t boundary = 0;
    double cost = 0.0;
    // Child boxes at the winning boundary: the prefix box after bin
    // (boundary-1) and the suffix box from bin (boundary) — the EXACT box
    // pair the chosen partition produces. Returning them lets EmitSubtree
    // hand the children their boxes for free, skipping each child's own
    // TightBox range scan (phase profile: "tightbox" ~10% of the build).
    // Bit-identity note: a bin-grouped fold visits the same finite vertex
    // SET as the child's prim-ordered TightBox fold, and min/max over equal
    // values is order-independent, so only the sign of an exact zero corner
    // could differ — no consumer (area, traversal, tests) distinguishes it.
    PadBox leftBox{};
    bool leftSeen = false;
    PadBox rightBox{};
    bool rightSeen = false;
};

/// Binned SAH core (plan R1 / section 5.2): for every axis 0..2 the
/// primitives are binned by CENTROID into cfg.binCount buckets over the
/// parent box extent, then a prefix/suffix sweep scores each boundary with
///
///     C_SAH = Ct + Ci * (SA(L)/SA(P) * NL + SA(R)/SA(P) * NR)
///
/// and the leaf costs Ci * N (spec 2.3). A split is only considered when at
/// least one primitive lands on each side; the cheapest split must then be
/// strictly cheaper than the leaf or the node terminates.
///
/// Determinism (R6): candidates are scanned axis 0..2 OUTER and boundary
/// ASCENDING INNER, and the best is updated only on a STRICT '<'. An exact
/// cost tie therefore keeps the FIRST candidate in that (axis, boundary)
/// order — never change the loop order or use '<=' here, rebuilds must stay
/// bit-identical.
[[nodiscard]] SahSplit FindBestSplit(const BuildCtx& ctx, std::uint32_t first,
                                     std::uint32_t count, const BoundingBox& box) {
    SahSplit best;
    best.cost = std::numeric_limits<double>::infinity();

    // Degenerate parent box (no finite vertex extent at all): every area
    // ratio would divide by zero — no valid split exists (plan section 8).
    const double parentArea = SurfaceAreaSah(box);
    if (!(parentArea > 0.0)) return SahSplit{};

    const double leafCost = ctx.cfg.ci * double(count);
    // ADAPTIVE BIN COUNT: sweeping 16 bins for a 5-primitive node wastes
    // ~3/4 of every reset/scan/scoring pass — and the tree bottom (most of
    // the ~490 internal nodes) is exactly there. With eff = min(binCount,
    // count) a node can never use more bins than primitives (extra bins are
    // provably empty), so results can only lose candidates that were
    // duplicates-or-worse anyway: bin k and the empty run after it always
    // tie and the strict '< keeps the earlier boundary. Changing eff vs the
    // fixed-16 version CAN re-tie decisions differently in principle, but
    // determinism (R6) is same-binary repeatability — every run computes
    // the same eff — and the invariant tests (parity/quality/reachability)
    // are what pin correctness, not a golden tree.
    // Cascade precondition guarantees count >= leafSize + 1 >= 2, so eff >= 2
    // and the [2, 64] config contract holds.
    const std::uint32_t binCount =
        (count < ctx.cfg.binCount) ? count : ctx.cfg.binCount;
    const std::span<const std::uint32_t> indices(ctx.arena.indices);

    // One reciprocal per node instead of two divisions per scoring boundary
    // (phase profile: "score" = 40% of the build; a large slice of that was
    // the sa/parentArea divisions). The sweep only ever COMPARES costs, so
    // scaling all of them by the same reciprocal cannot change which
    // candidate wins unless two costs differ below double rounding — and
    // determinism (R6) is same-binary repeatability, which holds because
    // every run executes this identical instruction sequence.
    const double invParentArea = 1.0 / parentArea;

    // Per-axis bin scratch [axis][bin]: fixed-size value types (binCount <= 64
    // after normalization), so the sweep never allocates. Deliberately NOT
    // zero-initialized at declaration: only the first binCount elements of a
    // usable axis are ever touched (bin indices are clamped, sweeps stop at
    // binCount), and each usable axis resets exactly that live prefix before
    // binning — value-init of all 64 elements cost ~3.4 KB per FindBestSplit
    // call (phase profile: "reset"/declaration zeroing).
    std::array<std::array<std::uint32_t, 64>, 3> binN;
    std::array<std::array<PadBox, 64>, 3> binBox;
    std::array<std::array<bool, 64>, 3> binSeen;
    // (The old full-width suffixBox/suffixArea/suffixSeen arrays were folded
    // into the per-axis occupied-bin scoring below — 2.6 KB of stack per
    // call saved, and the O(binCount) write pass eliminated.)

    // Per-axis binning geometry, computed once — the parent box cannot
    // change mid-sweep. Zero extent means every centroid sits at one
    // coordinate on that axis, so no boundary there can separate the set
    // (degenerate axis): the same condition the three-pass version skipped
    // with continue, now decided up front.
    double lo[3] = {};      // value-init: silences -Wmaybe-uninitialized at -O3
    double invScale[3] = {}; // (the loop below always fills all three, but GCC
    bool usable[3] = {};     // cannot prove it across the dynamic subscript)
    for (std::uint32_t axis = 0; axis < 3; ++axis) {
        lo[axis] = double(Component(box.min, axis));
        const double extent = double(Component(box.max, axis)) - lo[axis];
        usable[axis] = extent > 0.0;
        // Bin scale as ONE division per axis: the binning scan multiplies by
        // this instead of dividing by extent per primitive (phase profile:
        // "binning" = 36% of the sweep; the division was its most expensive
        // single instruction). Deterministic: the same reciprocal multiplies
        // every prim on this axis in every run, and the packed-bin cache
        // keeps partition on the exact sweep-produced values regardless of
        // the expression that produced them.
        invScale[axis] = usable[axis] ? double(binCount) / extent : 0.0;
        if (!usable[axis]) continue;

        // Reset only the live prefix [0, binCount), and only the two arrays
        // whose values are READ as data: binN as counts, binSeen as the
        // adopt-gate. binBox is deliberately NOT cleared — ExpandByBox adopts
        // the source verbatim whenever dstSeen is false, so a bin's first
        // primitive overwrites whatever was there and no other read path
        // exists (suffix/prefix are both gated on binSeen). Bit-identical:
        // the fold result never depends on the stale bytes. Profile:
        // "reset" phase; dropping the 32-byte PadBox store removed most of it.
        for (std::uint32_t b = 0; b < binCount; ++b) {
            binN[axis][b] = 0;
            binSeen[axis][b] = false;
        }
    }

    // ONE merged scan bins all three axes together (plan R1): the three-pass
    // version re-read indices/centroids/records three times per node and was
    // 55% of the build (phase profile: "binning"). Bit-identity: within each
    // bin the primitives still arrive in ascending index order (the outer
    // loop over the range is unchanged and per-axis expansion happens at the
    // same prim position), so every binN/binBox value — and therefore every
    // boundary cost downstream — is identical to the pass-per-axis scan.
    // The packed per-prim bin triple is parked in centroidsOrder so the
    // partition below reuses it instead of re-running the division (the
    // cache holds the CLAMPED bin produced by this same expression, so it
    // equals a recomputation bit for bit).
    for (std::uint32_t i = first; i < first + count; ++i) {
        const std::uint32_t idx = indices[i];
        if (static_cast<std::size_t>(idx) >= ctx.tris.size()) continue; // caller-bug guard
        const PrimRec& rec = ctx.recs[idx];
        std::uint32_t packed = 0;
        for (std::uint32_t axis = 0; axis < 3; ++axis) {
            if (!usable[axis]) continue;
            const double t = (double(Component(rec.centroid, axis)) - lo[axis]) * invScale[axis];
            // Clamp the bin index to [0, binCount-1] (plan section 8): float
            // rounding can place a centroid marginally outside the parent
            // box, and a non-finite centroid must never reach an unchecked
            // float->int cast — it folds into bin 0, keeping the sweep
            // deterministic.
            std::uint32_t b = 0;
            if (t >= 0.0 && t < double(binCount)) {
                b = static_cast<std::uint32_t>(t); // floor into [0, binCount-1]
            } else if (t >= double(binCount)) {
                b = binCount - 1; // above the box, or +inf
            } // NaN or below the box stays in bin 0

            ++binN[axis][b];
            ExpandByBox(binBox[axis][b], binSeen[axis][b], rec.box, rec.seen); // v0,v1,v2 fold precomputed
            packed |= b << (6u * axis); // 6 bits/axis: bins live in [0, 63]
        }
        ctx.arena.centroidsOrder[idx] = packed;
    }

    for (std::uint32_t axis = 0; axis < 3; ++axis) {
        if (!usable[axis]) continue; // degenerate axis: no boundary exists

        // OCCUPIED-BIN SCORING (phase profile inside FindBestSplit: the
        // full-width suffix/prefix passes were ~70% of the sweep — 16 bins x
        // 3 axes of 32-byte box stores and area folds per node, nearly all
        // of it on EMPTY bins, because with leafSize=4 the tree bottom never
        // fills even half of binCount=16).
        //
        // Bit-identity argument (why evaluating only occupied boundaries
        // cannot change the winner):
        //  - A boundary after an empty bin has EXACTLY the same leftN,
        //    leftBox, suffix union and suffix area as the previous occupied
        //    boundary (an empty bin adds no count and joins no union), hence
        //    the same cost — and the strict '< tie-break keeps the FIRST
        //    (earlier) boundary of an equal-cost run, which is the occupied
        //    one. Skipping the duplicate therefore never wins a tie the
        //    original would have resolved differently.
        //  - Boundaries before the first occupied bin have leftN == 0 and
        //    were 'continue'd by the valid-boundary guard anyway.
        //  - The original loop stops at b + 1 < binCount, so the boundary
        //    after the LAST bin is never scored; occ[k] == binCount-1 is
        //    likewise skipped (and being the largest occupied bin, nothing
        //    after it could be scored either).
        // Relative order of surviving candidates is ascending-boundary in
        // both versions, so every strict-'<' update sees the same sequence.
        std::array<std::uint32_t, 64> occ;
        std::uint32_t occN = 0;
        for (std::uint32_t b = 0; b < binCount; ++b) {
            if (binN[axis][b] != 0) occ[occN++] = b;
        }

        // Right child of the boundary after occ[k] = union of the OCCUPIED
        // bins after k (bins between occupied ones are empty and join
        // nothing), accumulated in one descending pass — stored BEFORE
        // absorbing occ[k], so sufBox[k] = union of occupied bins > k.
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

        // Prefix sweep over occupied bins ascending (boundary order matches
        // the original's ascending scan — see the bit-identity note above).
        PadBox leftBox{};
        bool leftSeen = false;
        std::uint32_t leftN = 0;
        for (std::uint32_t k = 0; k < occN; ++k) {
            const std::uint32_t b = occ[k];
            // Original never scores the boundary after the final bin slot
            // (b + 1 < binCount); occ is ascending, so nothing follows.
            if (b + 1 >= binCount) break;

            if (binSeen[axis][b]) ExpandByBox(leftBox, leftSeen, binBox[axis][b], true);
            leftN += binN[axis][b];
            const std::uint32_t rightN = count - leftN;
            // Valid boundary: at least one primitive on EACH side (plan R1).
            // A set whose centroids all share a single bin therefore yields
            // no candidate at all — the degenerate-set guard.
            if (rightN == 0) continue; // leftN > 0: b is occupied

            const double saL = PadArea(leftBox);
            const double saR = sufArea[k];
            const double cost = ctx.cfg.ct +
                                ctx.cfg.ci * ((saL * double(leftN) +
                                               saR * double(rightN)) * invParentArea);
            if (cost < best.cost) { // STRICT '<' — tie-break note above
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

    // Leaf termination (spec 2.3): C_SAH >= Ci * N collapses to a leaf. The
    // inverted strict comparison also routes any stray non-finite cost to
    // the leaf instead of splitting on garbage.
    if (best.valid && !(best.cost < leafCost)) best.valid = false;
    return best;
}

// --- Emission ----------------------------------------------------------------

/// Fill the PRE-PUSHED slot \p slot with the subtree over the primitive
/// range [first, first + count) of arena.indices (plan section 5.1).
///
/// EMISSION LAYOUT. The kernel's hard contract is that every internal
/// node's two children are ADJACENT ("left at leftOrFirst, right at
/// leftOrFirst + 1"), which strict preorder cannot satisfy in general: in
/// preorder, a left child's own descendants sit between the two siblings,
/// so the right sibling would not be leftOrFirst + 1. The layout that does
/// satisfy it pushes BOTH child placeholders back-to-back first and only
/// then recurses:
///
///     EmitSubtree(slot):
///         box = TightBox(range); decide leaf | split
///         (partitioning [first, first+count) in place if splitting)
///         if leaf:  write leaf fields into slot; return
///         leftSlot = nodes.size(); push LEFT; push RIGHT   // adjacent
///         nodes[slot] = { box, leftOrFirst = leftSlot, count = 0, axis }
///         EmitSubtree(leftSlot,      left range)   // appends ITS children
///         EmitSubtree(leftSlot + 1,  right range)  // at the current end
///
/// Hand-verified on a 3-level tree — root R with internal children A and B
/// and leaves a1, a2, b1, b2 (7 nodes):
///
///     step  nodes pushed              array layout             leftOrFirst
///      1     R (caller)               [R]                        —
///      2     A, B                     [R, A, B]                  R = 1  -> children 1,2 adjacent
///      3     a1, a2                   [R, A, B, a1, a2]          A = 3  -> children 3,4 adjacent
///      4     — (a1, a2 filled)        [R, A, B, a1, a2]          leaves
///      5     b1, b2                   [R, A, B, a1, a2, b1, b2]  B = 5  -> children 5,6 adjacent
///      6     — (b1, b2 filled)        [R, A, B, a1, a2, b1, b2]  leaves
///
/// Invariant: a node pushes its two child slots back-to-back before either
/// child recurses, so every sibling pair is adjacent no matter how deep the
/// tree gets; grandchildren land strictly after all previously reserved
/// slots. Each partition permutes ONLY its own [first, first + count) range
/// (std::partition / MeshSplitter::ClassifyTriangles), so sibling ranges
/// stay disjoint and every input triangle appears in exactly one leaf —
/// R7 holds by construction. No post-pass or fixup list is needed.
void EmitSubtree(const BuildCtx& ctx, std::uint32_t slot, std::uint32_t first,
                 std::uint32_t count, std::uint32_t depth, const SplitPlane* forced,
                 const PadBox* inherited = nullptr, bool inheritedSeen = false,
                 const SplitConstrainedBuilder::PlaneNode* treePlanes = nullptr,
                 std::uint32_t treePlaneCount = 0, std::uint32_t treeIndex = 0) {
    assert(count > 0 && "empty range must never reach the emitter");
    assert(slot < ctx.arena.nodes.size() && "slot must be pushed before emission");
    assert((forced == nullptr || depth == 0) && "split plane is forced at the ROOT only (R2)");

    // Child box: prefer the box the parent's sweep already computed (phase
    // profile: "tightbox" ~10% of the build; every SAH child inherits its
    // exact box pair from SahSplit, so only the root and forced-root
    // children ever scan their range). The conversion reads lanes 0..2 —
    // lane 3 is scratch and never geometry.
    BoundingBox box{};
    if (inherited != nullptr && inheritedSeen) {
        box.min = { inherited->mn[0], inherited->mn[1], inherited->mn[2] };
        box.max = { inherited->mx[0], inherited->mx[1], inherited->mx[2] };
    } else if (inherited != nullptr) {
        box = TightBox(ctx, first, count); // inherited-but-unseen: fall back
    } else {
        box = TightBox(ctx, first, count);
    }

    // --- Forced TREE node (depth-and-plane-predictor, Model 3) --------------
    // A node-local (axis, t) is resolved against THIS node's OWN tight box,
    // never the parent's inherited SAH box: that is the convention the labeler
    // used to produce `t`, so resolving against anything else would replay the
    // label at the wrong world position. (The inherited box IS the tight box of
    // the same range for SAH parents, but recomputing makes the guarantee
    // unconditional rather than contingent on that coincidence.)
    SplitPlane treePlane{};
    const SplitPlane* effectiveForced = forced;
    bool forcedByTree = false;
    if (forced == nullptr && treePlanes != nullptr && treeIndex < treePlaneCount &&
        treePlanes[treeIndex].Active()) {
        box = TightBox(ctx, first, count);
        const SplitConstrainedBuilder::PlaneNode& pn = treePlanes[treeIndex];
        const float t = std::clamp(pn.t, kMinForcedPlaneT, kMaxForcedPlaneT);
        if (pn.axis < SplitConstrainedBuilder::kOrientedAxis) {
            treePlane = SplitPlane::AxisAligned(pn.axis, box, t);
            effectiveForced = &treePlane;
            forcedByTree = true;
        } else {
            // Explicit plane, resolved by the caller against this node's own
            // triangles (the node-local family plane).
            treePlane = SplitPlane::Oriented(pn.normal, pn.d);
            effectiveForced = &treePlane;
            forcedByTree = true;
        }
    }

    bool doSplit = false;
    std::uint32_t leftCount = 0;
    std::uint8_t splitAxis = 0;
    // Child boxes captured from the winning SAH boundary (nullptr path for
    // forced-root / halving splits, which have no sweep).
    bool bestValidForChildren = false;
    PadBox childLeftBox{};
    bool childLeftSeen = false;
    PadBox childRightBox{};
    bool childRightSeen = false;

    // The standard binned-SAH cascade. Extracted so a FORCED TREE node whose
    // plane degenerates can fall back to it in place rather than being demoted
    // to a leaf (which would delete the entire subtree beneath it). For every
    // pre-existing caller this lambda is the same code, reached by the same
    // path, with identical results.
    auto runSahCascade = [&]() {
        if (count > ctx.cfg.leafSize && depth < ctx.cfg.maxDepth) {
            // --- Standard cascade (plan 5.1): the size check and depth cap
            // --- are evaluated first; an unprofitable or degenerate sweep
            // --- falls out as !valid below (no valid boundary /
            // --- C_SAH >= Ci*N / all centroids identical on every axis).
            const SahSplit best = FindBestSplit(ctx, first, count, box);
            if (best.valid) {
                const auto beginIt = ctx.arena.indices.begin() + static_cast<std::ptrdiff_t>(first);
                const auto endIt = beginIt + static_cast<std::ptrdiff_t>(count);
                const std::uint32_t boundary = best.boundary;
                const std::uint32_t shift = 6u * best.axis;
                // In-place, zero-alloc partition: left = centroid bin < boundary.
                // The bin index comes from the sweep's packed cache in
                // centroidsOrder — written moments ago by the SAME clamped
                // expression on the SAME record centroids and parent box, so it
                // equals a recomputation bit for bit while saving a division per
                // primitive (phase profile: "partition"). Deterministic (R6):
                // identical predicate values => identical std::partition output
                // as recomputing.
                const auto mid = std::partition(beginIt, endIt,
                                                [&](std::uint32_t idx) -> bool {
                    if (static_cast<std::size_t>(idx) >= ctx.tris.size()) return false; // caller-bug guard
                    return ((ctx.arena.centroidsOrder[idx] >> shift) & 0x3Fu) < boundary;
                });
                const std::uint32_t lc = static_cast<std::uint32_t>(mid - beginIt);
                // The sweep guarantees a non-empty side on each; the demotion
                // is defense in depth so a mismatch could NEVER emit a
                // count==0 leaf (the kernel reads count==0 as an internal node).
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
        }
    };

    if (effectiveForced != nullptr) {
        // --- Forced split (R2/R4 at the root; any level on the tree path) ---
        // Partition by the candidate plane with MeshSplitter's exact
        // classification semantics (h >= 0 side vs h < 0 side; its
        // SignedDistance decides membership, NaN routes to the h < 0 side;
        // which side then occupies the LEFT slot is decided below by the
        // kernel's ordering contract, not by the sign of h), in place on
        // this build's index scratch: zero allocation, side assignment
        // byte-identical to every other consumer of SplitPlane. The forced
        // split deliberately bypasses the leafSize/depth cascade — forcing
        // it IS the contract; children pass nullptr below and run the
        // standard SAH cascade.
        std::uint32_t lc = 0;
        MeshSplitter::ClassifyTriangles(*effectiveForced, ctx.tris,
                                        std::span<std::uint32_t>(
                                            ctx.arena.indices.data() + first, count),
                                        lc);
        const bool oneSided = (lc == 0 || lc == count);
        // A tree-path node additionally honours the degenerate-ratio guard,
        // exactly as the labeler did when it chose (or refused) this plane.
        const bool tooSkewed =
            forcedByTree && !oneSided &&
            MeshSplitter::ValidateSplit(lc, count - lc,
                                        ctx.cfg.minTriangleRatio) != SplitReject::None;
        if (oneSided || tooSkewed) {
            if (forcedByTree) {
                // Advisory forcing: fall back to SAH HERE, keeping the subtree.
                runSahCascade();
            } else {
                // Empty side (e.g. a t=0/1 candidate): fall through to the leaf
                // path rather than emitting a childless internal node (plan 8).
                LogEmptyRootFallbackOnce(count, lc);
            }
        } else {
            doSplit = true;
            const int axis = OrderingAxis(*effectiveForced);
            splitAxis = static_cast<std::uint8_t>(axis);
            // ClassifyTriangles put the h >= 0 side first in the range. The
            // kernel's near-first ordering needs the LOWER side along `axis`
            // in the left slot: when the normal points toward +axis, h >= 0
            // is the upper side, so rotate it behind the lower side. Rotation
            // is deterministic and keeps each side's internal order.
            if (NormalComponent(*effectiveForced, axis) > 0.0f) {
                const auto beginIt = ctx.arena.indices.begin() + static_cast<std::ptrdiff_t>(first);
                std::rotate(beginIt, beginIt + static_cast<std::ptrdiff_t>(lc),
                            beginIt + static_cast<std::ptrdiff_t>(count));
                leftCount = count - lc;
            } else {
                leftCount = lc;
            }
        }
    } else {
        runSahCascade();
    }

    // BvhNode::count is uint16: a leaf can hold at most 65535 primitives.
    // If the cascade chose a leaf for a larger set (no valid boundary,
    // unprofitable split, or depth cap with a huge set), halve the range
    // instead of silently truncating — contiguous halves need no
    // permutation. Only reachable above 65535 primitives and strictly
    // below the depth cap, so the halving terminates with slack.
    if (!doSplit && count > kMaxLeafCount && depth < kMaxDepthHard) {
        doSplit = true;
        leftCount = count / 2;
        splitAxis = static_cast<std::uint8_t>(DominantAxis(box));
    }

    if (!doSplit) {
        // --- Leaf ------------------------------------------------------------
        std::uint32_t leafCount = count;
        if (leafCount > kMaxLeafCount) {
            // Depth cap already reached AND count > 65535: the range cannot
            // be represented in one node. Clamp so the kernel still sees a
            // well-formed tree (this needs >65535 primitives in one leaf at
            // depth 63 and cannot occur within the uint32 index budget's
            // realistic range; logged once).
            LogLeafCountClampOnce();
            leafCount = kMaxLeafCount;
        }
        // Leaves record their dominant box axis: always 0/1/2 (every node,
        // forced roots included, now carries a kernel ordering axis 0/1/2;
        // see OrderingAxis).
        ctx.arena.nodes[slot] = MakeNode(box, first, leafCount,
                                         static_cast<std::uint8_t>(DominantAxis(box)));
        return;
    }

    // --- Internal node: sibling-adjacent emission (layout contract above) ---
    assert(leftCount > 0 && leftCount < count && "partition must leave both sides non-empty");
    assert(ctx.arena.nodes.size() + 2 <= ctx.arena.nodes.capacity() &&
           "mid-build allocation: BuildArena::Reserve node bound (2N-1) violated");
    const std::uint32_t leftSlot = static_cast<std::uint32_t>(ctx.arena.nodes.size());
    ctx.arena.nodes.push_back(BvhNode{});
    ctx.arena.nodes.push_back(BvhNode{});
    ctx.arena.nodes[slot] = MakeNode(box, leftSlot, 0, splitAxis);

    // SAH children inherit their exact boxes from the sweep; the forced-split
    // and uint16-halving paths pass nullptr (no sweep produced boxes there).
    // A forced TREE parent must NOT hand its children inherited boxes either:
    // its children are resolved against their own tight boxes.
    const bool haveBoxes = (effectiveForced == nullptr) && bestValidForChildren;
    EmitSubtree(ctx, leftSlot, first, leftCount, depth + 1, nullptr,
                haveBoxes ? &childLeftBox : nullptr, childLeftSeen,
                treePlanes, treePlaneCount, treeIndex * 2u + 1u);
    EmitSubtree(ctx, leftSlot + 1, first + leftCount, count - leftCount, depth + 1, nullptr,
                haveBoxes ? &childRightBox : nullptr, childRightSeen,
                treePlanes, treePlaneCount, treeIndex * 2u + 2u);
}

// --- Entry-point prologue ----------------------------------------------------

/// Shared Build* prologue (R3): clear the arena while keeping capacity,
/// grow to the 2N-1 node / N index / 3N centroid bound, then fill the
/// per-build scratch (identity index permutation + centroids computed once).
/// Every resize lands on memory Reserve just guaranteed, so a warm arena
/// performs zero heap allocations for the whole build; the only allocation
/// is the deliberate FlatBVH copy made afterwards.
void PrepareArena(BuildArena& arena, std::span<const Triangle> tris) {
    arena.Reset();

    const std::size_t n = tris.size();
    assert(n <= std::numeric_limits<std::uint32_t>::max() &&
           "index space is uint32; meshes above 4G primitives are unsupported");
    arena.Reserve(static_cast<std::uint32_t>(n));
    // Debug check that the reserved node bound covers any full binary tree
    // over N primitives (2N-1 nodes); mid-build growth is asserted at the
    // push sites in EmitSubtree. The warm-vs-fresh capacity comparison
    // itself belongs to the tests, not this file.
    assert(arena.nodes.capacity() >= (n > 0 ? 2 * n - 1 : 0) &&
           "BuildArena::Reserve did not cover the 2N-1 node bound");

    arena.indices.resize(n);
    arena.centroids.resize(3 * n);
    // centroidsOrder is the header's spare "binning order" scratch: the
    // plan's zero-alloc std::partition path permutes arena.indices in place
    // and never needs it, but it stays reserved and reset alongside the
    // other buffers so its capacity semantics match (R3).
    arena.centroidsOrder.resize(n);

    // Per-primitive records (see PrimRec): same loop pass as the index and
    // centroid fill. Storage is arena-owned; Reserve() above already grew it to
    // n, so these resize() calls never allocate on a warm arena.
    //
    // The derivation below is a pure function of the triangle span's CONTENT,
    // NOT of the candidate plane, so a sweep that rebuilds once per candidate
    // over the same mesh would otherwise redo it 19-153 times. Validity is the
    // exact byte comparison against the primRecsSrc snapshot (contract above):
    // on a hit only arena.indices (the identity permutation) needs refilling.
    // The data pointer is not consulted — records depend on content, not on
    // where that content happens to live.
    const bool recordsValid =
        !tris.empty() && arena.primRecs.size() == n && arena.primRecsSrc.size() == n &&
        std::memcmp(tris.data(), arena.primRecsSrc.data(), n * sizeof(Triangle)) == 0;

    if (recordsValid) {
        for (std::size_t i = 0; i < n; ++i) {
            arena.indices[i] = static_cast<std::uint32_t>(i);
        }
        return;
    }

    arena.primRecs.resize(n);

    for (std::size_t i = 0; i < n; ++i) {
        arena.indices[i] = static_cast<std::uint32_t>(i);
        const Vector3 c = Centroid(tris[i]);
        // arena.centroids is NOT written: the read path is rec.centroid
        // (identical value — both come from this same Centroid() call), and
        // the member's resize/clear stays so its capacity contract (R3 test)
        // is unchanged. Profiling showed the 3N per-build float stores were
        // write-only dead weight.
        // Record AABB: the identical ExpandByVertex(v0, v1, v2) fold the hot
        // paths used to run per visit — hoisted to once per build. The xyz
        // lanes copy the scalar fold verbatim (bit-identical); pad lanes stay
        // 0 forever and are never read as geometry.
        PrimRec& rec = arena.primRecs[i];
        rec.centroid = c;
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

    // Publish the content snapshot only AFTER the records for THIS content are
    // fully written (publish-last ordering: a later build may only ever see the
    // snapshot alongside the records it validates). Raw byte copy so the
    // comparison sees exactly the bytes this build derived from — padding
    // included, which at worst costs one conservative miss (see the contract).
    arena.primRecsSrc.resize(n);
    if (n > 0) {
        std::memcpy(arena.primRecsSrc.data(), tris.data(), n * sizeof(Triangle));
    }
}

/// Package the arena contents as the returned FlatBVH.
///
/// DELIBERATE COPY (documented trade-off): FlatBVH owns std::vector members,
/// so it cannot alias the arena without changing the header contract. The
/// copy is O(N) — a few hundred to a few thousand 32-byte nodes, negligible
/// next to the build itself and far below the 153-build / 150ms budget —
/// and in exchange the arena keeps ALL of its capacity for the next build,
/// which is exactly what the reuse test measures (R3). Redesigning FlatBVH
/// around spans was rejected: it would ripple into the audited traversal
/// kernel for a saving we do not need.
[[nodiscard]] FlatBVH CopyOut(const BuildArena& arena) {
    FlatBVH out;
    out.nodes = arena.nodes;
    out.primIndices = arena.indices;
    return out;
}

} // namespace

// --- BuildArena --------------------------------------------------------------

void BuildArena::Reserve(std::uint32_t triangleCount) noexcept {
    const std::size_t n = triangleCount;
    // Node bound: every leaf owns at least one primitive, so the emitted
    // tree is a full binary tree with at most 2N-1 nodes (the uint16
    // overflow guard only subdivides leaves further). reserve() is called
    // only when capacity falls short — growth is monotonic and idempotent
    // (R3).
    const std::size_t nodeBound = (n > 0) ? (2 * n - 1) : 0;
    if (nodes.capacity() < nodeBound) nodes.reserve(nodeBound);
    if (indices.capacity() < n) indices.reserve(n);
    if (centroidsOrder.capacity() < n) centroidsOrder.reserve(n);
    if (centroids.capacity() < 3 * n) centroids.reserve(3 * n);
    // Record cache (PrepareArena resizes to n): grown here so the first build
    // of a fresh arena allocates at the same entry point as the scratch above.
    if (primRecs.capacity() < n) primRecs.reserve(n);
    if (primRecsSrc.capacity() < n) primRecsSrc.reserve(n);
}

void BuildArena::Reset() noexcept {
    // Drop contents, keep capacity — the reuse contract (R3): a second
    // build on a warm arena must not allocate. primRecs / primRecsSrc are NOT
    // cleared: they are the content-validated record cache, and keeping them
    // is what lets a repeat build over the same triangles skip the derivation.
    nodes.clear();
    indices.clear();
    centroidsOrder.clear();
    centroids.clear();
    coherenceProbe.clear();
}

// --- SplitConstrainedBuilder -------------------------------------------------

FlatBVH SplitConstrainedBuilder::BuildDefaultSAH(std::span<const Triangle> tris,
                                                 const BuildConfig& cfg,
                                                 BuildArena& arena) {
    FlatBVH out;
    BuildDefaultSAH(tris, cfg, arena, out);
    return out;
}

void SplitConstrainedBuilder::BuildDefaultSAH(std::span<const Triangle> tris,
                                              const BuildConfig& cfg,
                                              BuildArena& arena,
                                              FlatBVH& outBvh) {
#ifndef NDEBUG
    NestingScopeGuard nestingGuard;
#endif
    const SahConfig config = NormalizeConfig(cfg);
    PrepareArena(arena, tris);

    if (!tris.empty()) {
        const BuildCtx ctx{ tris, config, arena, arena.primRecs.data() };
        assert(arena.nodes.size() + 1 <= arena.nodes.capacity() &&
               "mid-build allocation: BuildArena::Reserve node bound (2N-1) violated");
        arena.nodes.push_back(BvhNode{}); // root slot, filled by EmitSubtree
        EmitSubtree(ctx, 0, 0, static_cast<std::uint32_t>(tris.size()), 0, nullptr);
    }
    // Empty input -> empty FlatBVH: the kernel short-circuits on
    // nodes.empty(), and a count==0 "leaf" would be indistinguishable from
    // an internal node under the kernel contract.

    outBvh.nodes.assign(arena.nodes.begin(), arena.nodes.end());
    outBvh.primIndices.assign(arena.indices.begin(), arena.indices.end());
}

void SplitConstrainedBuilder::BuildWithSplit(std::span<const Triangle> tris,
                                             const SplitPlane& rootPlane,
                                             const BuildConfig& cfg,
                                             BuildArena& arena,
                                             FlatBVH& outBvh) {
#ifndef NDEBUG
    NestingScopeGuard nestingGuard;
#endif
    const SahConfig config = NormalizeConfig(cfg);
    PrepareArena(arena, tris);

    if (!tris.empty()) {
        const BuildCtx ctx{ tris, config, arena, arena.primRecs.data() };
        assert(arena.nodes.size() + 1 <= arena.nodes.capacity() &&
               "mid-build allocation: BuildArena::Reserve node bound (2N-1) violated");
        arena.nodes.push_back(BvhNode{}); // root slot, filled by EmitSubtree
        // The plane is forced at the ROOT only (R2/R4): EmitSubtree
        // partitions via MeshSplitter::ClassifyTriangles and falls back to a
        // one-shot-logged single leaf if either side comes back empty.
        // Children receive nullptr and recurse with plain binned SAH.
        EmitSubtree(ctx, 0, 0, static_cast<std::uint32_t>(tris.size()), 0, &rootPlane);
    }

    outBvh.nodes.assign(arena.nodes.begin(), arena.nodes.end());
    outBvh.primIndices.assign(arena.indices.begin(), arena.indices.end());
}

FlatBVH SplitConstrainedBuilder::BuildWithSplit(std::span<const Triangle> tris,
                                                const SplitPlane& rootPlane,
                                                const BuildConfig& cfg,
                                                BuildArena& arena) {
    FlatBVH out;
    BuildWithSplit(tris, rootPlane, cfg, arena, out);
    return out;
}

FlatBVH SplitConstrainedBuilder::BuildWithSplitTree(std::span<const Triangle> tris,
                                                    std::span<const PlaneNode> preorderPlanes,
                                                    const BuildConfig& cfg,
                                                    BuildArena& arena) {
    // Fast exit for the documented "no forcing" case: an empty or all-inactive
    // table must be indistinguishable from BuildDefaultSAH, and skipping the
    // tree bookkeeping entirely is the most direct way to guarantee that
    // (rather than relying on every node independently deciding not to force).
    bool anyActive = false;
    for (const PlaneNode& p : preorderPlanes) {
        if (p.Active()) { anyActive = true; break; }
    }
    if (!anyActive) {
        // BuildDefaultSAH takes its own nesting guard; taking one here first
        // would trip the debug assert on this legitimate delegation.
        return BuildDefaultSAH(tris, cfg, arena);
    }
#ifndef NDEBUG
    NestingScopeGuard nestingGuard;
#endif

    const SahConfig config = NormalizeConfig(cfg);
    PrepareArena(arena, tris);

    if (!tris.empty()) {
        const BuildCtx ctx{ tris, config, arena, arena.primRecs.data() };
        assert(arena.nodes.size() + 1 <= arena.nodes.capacity() &&
               "mid-build allocation: BuildArena::Reserve node bound (2N-1) violated");
        arena.nodes.push_back(BvhNode{}); // root slot, filled by EmitSubtree
        // Root-only forcing is expressed through the SAME tree table (index 0)
        // as every deeper level, so `forced` stays nullptr here and the
        // root-forced parity with BuildWithSplit is structural, not a special
        // case. Inactive nodes recurse with plain binned SAH.
        EmitSubtree(ctx, 0, 0, static_cast<std::uint32_t>(tris.size()), 0, nullptr,
                    nullptr, false,
                    preorderPlanes.data(), static_cast<std::uint32_t>(preorderPlanes.size()), 0u);
    }

    return CopyOut(arena);
}

} // namespace nosp::spatial

#if defined(NOSP_NESTING_GUARD_DEATH_TEST) && !defined(NDEBUG)
// nesting-guard-positive-proof: a deliberate same-thread NESTED build. Compiled only
// into nosp_build_nesting_guard_death (CMakeLists.txt); every other target defines
// neither macro and is unchanged. Appended last so no line above it moves.
namespace nosp::spatial {
void NestedBuildForDeathTest(std::span<const Triangle> tris, BuildArena& arena) {
    const NestingScopeGuard outer; // an outer build is in progress on this thread...
    (void)SplitConstrainedBuilder::BuildDefaultSAH(tris, BuildConfig{}, arena); // ...so this must assert
}
} // namespace nosp::spatial
#endif

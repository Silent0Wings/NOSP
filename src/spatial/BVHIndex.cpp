// BVH adapter over madmann91/bvh v2 —
// plan_baseline_static_partitioner.md §3-§4 (`bvh-adapter`, todo L418,
// `update-semantics`, `memory-accounting`).
//
// Build: the library's BinnedSahBuilder over the object boxes with their
// CENTRES as the binning positions — exactly plan §4's "binned-SAH builder
// over box centres with box-size bounds" (bboxes + centres are separate
// spans, so node bounds are unions of the real boxes while bins key on
// centres, which keeps every node box a superset of its leaves and makes the
// shared plane test sound at every level). cfg.bucketSize -> min/max leaf
// size, cfg.binCount -> SAH bins, cfg.traversalCost/intersectionCost -> the
// SAH cost ratio.
//
// Two documented config deviations (library limits, not silent substitutions):
//   * cfg.binCount: BinCount is a TEMPLATE parameter of BinnedSahBuilder, so
//     the runtime value is dispatched to the nearest supported power of two
//     in [2, 256] (PartitionConfigSchema's range). Quality-only effect.
//   * cfg.maxDepth: bvh v2's TopDownSahBuilder::Config is
//     {sah, min_leaf_size, max_leaf_size} — it exposes no depth cap, and
//     leaves do not store prim ranges on inner nodes, so a depth cap cannot
//     be applied post-hoc without modifying the vendored library (out of
//     scope). Depth is implicitly bounded by SAH + midpoint fallback
//     splitting; the traversal stack reserve is sized from the built node
//     count instead. Also why this class does not store maxDepth_.
//
// Query: HAND-ROLLED iterative visitor with an explicit stack (plan L418
// "iterative frustum-vs-node visitor"; the library's traverse_top_down is
// bypassed because our shared p-vertex test + generation-stamp bookkeeping
// needs full control of the walk — the stack is reserved in Build(), so Query
// allocates nothing). Inner nodes: plane-test both child boxes and push only
// the accepted ones; leaves: exact-test each primitive box with the same
// Frustum::Intersects the oracle uses, emitting each id at its first test
// (unordered-query-production: no O(N) ascending sweep).
//
// Update semantics (exposed in Name()): REBUILD-ON-DIRTY — every Update
// rebuilds the BVH from the updated box array inside Update() itself (plan §3
// explicitly endorses the full rebuild as the KISS choice: "simpler: full
// rebuild — KISS: document honestly"). Update may allocate; Query stays clean.
//
// Degenerate inputs: leaves are clamped to 15 primitives because bvh's leaf
// index packs prim_count in 4 bits (Index::make_leaf asserts otherwise, and
// asserts are live in this build), and the binning path tolerates zero-extent
// boxes (its NaN bin positions are funnelled through robust_max, which lands
// them in bin 0).

#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/PlacementBoxes.hpp"
#include <atomic>
#include <type_traits>
#include "nosp/spatial/PartitionConfigSchema.hpp"

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <utility>
#include <vector>

// Vendored header last and under a diagnostic shield so its -Wall/-Wextra
// noise cannot leak into this TU (CMake also marks the include dir SYSTEM).
// The shield covers only the include; our code and the instantiations it
// triggers compile under the normal warning set.
#if defined(__GNUC__)
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wall"
#pragma GCC diagnostic ignored "-Wextra"
#endif
// MSVC raises C4702 (unreachable code) inside bvh/v2 from the optimizer,
// which /external:W0 does not cover; silence it for the vendored code only.
#if defined(_MSC_VER)
#pragma warning(push)
#pragma warning(disable : 4702)
#endif
#include <bvh/v2/binned_sah_builder.h>
#if defined(_MSC_VER)
#pragma warning(pop)
#endif
#if defined(__GNUC__)
#pragma GCC diagnostic pop
#endif

// Counted export (VendoredExporters.hpp). Included after the vendored shield so
// the vendored bvh headers are still the first thing parsed in this TU.
#include "nosp/spatial/VendoredExporters.hpp"

namespace nosp::spatial {
namespace {

/// Build serials (per backend class) for QueryScratch validation: every Build() and
/// every structure-changing Update() takes a fresh one.
std::atomic<std::uint64_t> gBuildSerial{ 0 };

/// Update-semantics tag for T6 (name-metadata): rebuild-on-dirty.
constexpr const char* kBvhName =
    "BVHIndex (madmann91/bvh binned-SAH; rebuild-on-dirty in Update)";

/// bvh leaf indices pack prim_count into 4 bits (max 15) and Index::make_leaf
/// asserts on overflow — assert is live in this build, so clamp the leaf size
/// derived from cfg.bucketSize (schema allows up to 1024).
constexpr std::size_t kMaxLeafPrims = 15; // (1u << Node::prim_count_bits) - 1

using NodeT = bvh::v2::Node<float, 3>;
using BvhT = bvh::v2::Bvh<NodeT>;
using BBoxT = bvh::v2::BBox<float, 3>;
using VecT = bvh::v2::Vec<float, 3>;
using SahConfig = bvh::v2::TopDownSahBuilder<NodeT>::Config;

[[nodiscard]] BBoxT ToBvhBox(const BoundingBox& b) noexcept {
    return BBoxT(VecT(b.min.x, b.min.y, b.min.z), VecT(b.max.x, b.max.y, b.max.z));
}

[[nodiscard]] BoundingBox FromBvhBox(const BBoxT& b) noexcept {
    return { { b.min[0], b.min[1], b.min[2] }, { b.max[0], b.max[1], b.max[2] } };
}

template <std::size_t BinCount>
[[nodiscard]] BvhT BuildWithBins(const std::span<const BBoxT>& bboxes,
                                 const std::span<const VecT>& centers,
                                 const SahConfig& config) {
    return bvh::v2::BinnedSahBuilder<NodeT, BinCount>::build(bboxes, centers, config);
}

/// Dispatch the runtime cfg.binCount to the nearest supported power of two
/// (see the file header: BinCount is a compile-time parameter of the library
/// builder). Geometric rounding: lo is the largest power of two <= binCount,
/// and we step up when binCount >= 1.5 * lo. Deterministic for a given value;
/// quality-only effect.
[[nodiscard]] BvhT BuildBinned(std::size_t binCount,
                               const std::span<const BBoxT>& bboxes,
                               const std::span<const VecT>& centers,
                               const SahConfig& config) {
    std::size_t lo = 2;
    while (lo <= 128 && lo * 2 <= binCount) {
        lo *= 2;
    }
    const std::size_t nearest = (binCount >= lo + lo / 2) ? std::min(lo * 2, std::size_t{ 256 }) : lo;

    switch (nearest) {
        case 2:   return BuildWithBins<2>(bboxes, centers, config);
        case 4:   return BuildWithBins<4>(bboxes, centers, config);
        case 8:   return BuildWithBins<8>(bboxes, centers, config);
        case 16:  return BuildWithBins<16>(bboxes, centers, config);
        case 32:  return BuildWithBins<32>(bboxes, centers, config);
        case 64:  return BuildWithBins<64>(bboxes, centers, config);
        case 128: return BuildWithBins<128>(bboxes, centers, config);
        default:  return BuildWithBins<256>(bboxes, centers, config);
    }
}

} // namespace

namespace detail {

struct BvhState {
    BvhT bvh;
    std::vector<::BoundingBox> boxes;   // id-ordered copy, exact-tested in Query
    std::vector<std::uint32_t> tested;  // per-id query generation stamp (dedupe)
    std::vector<NodeT::Index> stack;    // explicit traversal stack, reserved in Build
    std::vector<std::size_t> unplaced;  // ids with NaN/inf coordinates, exact-tested every query
    bool hasInverted = false;           // some box has min > max on an axis: the fully-inside
                                        // shortcut needs per-axis containment, so it is off
                                        // (recomputed on every build; FrustumClassify.hpp)
    std::uint32_t gen = 0;              // current query generation (0 = no query yet)
    std::uint64_t serial = 0;           // process-unique build serial (QueryScratch::build);
                                        // a heap address can be reused, a serial cannot

    /// Memory accounting (todo `memory-accounting`): CAPACITY of every buffer,
    /// ours as well as the two vectors the library filled inside this state —
    /// bvh::v2::Bvh exposes nodes/prim_ids directly, so no estimate is needed.
    /// Stable across Query() because Query() only reads the BVH.
    [[nodiscard]] std::size_t Bytes() const noexcept {
        std::size_t bytes = sizeof(BvhState);
        bytes += boxes.capacity() * sizeof(::BoundingBox);
        bytes += tested.capacity() * sizeof(std::uint32_t);
        bytes += stack.capacity() * sizeof(NodeT::Index);
        bytes += unplaced.capacity() * sizeof(std::size_t);
        bytes += bvh.nodes.capacity() * sizeof(NodeT);
        bytes += bvh.prim_ids.capacity() * sizeof(std::size_t);
        return bytes;
    }
};

} // namespace detail

namespace {

/// (Re)build `st.bvh` over `st.boxes` (fresh instance — Bvh is move-only and
/// build() returns a complete new tree either way).
void BuildBvhTree(detail::BvhState& st, std::size_t bucketSize, std::size_t binCount,
                  float traversalCost, float intersectionCost) {
    st.bvh = BvhT{};
    st.stack.clear();
    if (st.boxes.empty()) {
        st.stack.shrink_to_fit();
        return;
    }

    // Structure from the sanitized copy; the real boxes stay in st.boxes for
    // the exact test (PlacementBoxes.hpp).
    std::vector<::BoundingBox> placed;
    detail::SanitizeForPlacement(st.boxes, placed, st.unplaced);
    st.hasInverted = false;
    for (const ::BoundingBox& b : placed) {
        if (b.min.x > b.max.x || b.min.y > b.max.y || b.min.z > b.max.z) st.hasInverted = true;
    }
    std::vector<BBoxT> bboxes;
    std::vector<VecT> centers;
    bboxes.reserve(placed.size());
    centers.reserve(placed.size());
    for (const ::BoundingBox& b : placed) {
        bboxes.push_back(ToBvhBox(b));
        centers.push_back(VecT(0.5f * (b.min.x + b.max.x),
                               0.5f * (b.min.y + b.max.y),
                               0.5f * (b.min.z + b.max.z)));
    }

    const std::size_t leafSize = std::clamp<std::size_t>(bucketSize, 1, kMaxLeafPrims);
    SahConfig config;
    // Library doc: cost_ratio is "the ratio of the cost of intersecting a node
    // over the cost of intersecting a primitive" -> our traversal/intersection
    // costs. Guarded because the schema promises intersectionCost > 0 but Build
    // must stay NaN-free even if a caller bypasses validation.
    const float ratio = (intersectionCost > 0.0f) ? (traversalCost / intersectionCost) : 1.0f;
    config.sah = bvh::v2::SplitHeuristic<float>(0, ratio);
    config.min_leaf_size = leafSize;
    config.max_leaf_size = leafSize; // keeps leaves <= 15 prims (assert guard)

    const std::span<const BBoxT> bboxSpan(bboxes.data(), bboxes.size());
    const std::span<const VecT> centerSpan(centers.data(), centers.size());
    st.bvh = BuildBinned(binCount, bboxSpan, centerSpan, config);

    // Each node is pushed at most once during traversal (one parent), so the
    // node count bounds the stack exactly; reserved here so Query() never
    // allocates (also re-run after Update's rebuild).
    st.stack.reserve(st.bvh.nodes.size());
}

} // namespace

BVHIndex::BVHIndex() = default;

BVHIndex::BVHIndex(const PartitionConfig& cfg)
    : bucketSize_(cfg.bucketSize)
    , binCount_(cfg.binCount)
    , traversalCost_(cfg.traversalCost)
    , intersectionCost_(cfg.intersectionCost) {}

void BVHIndex::Build(std::span<const BoundingBox> objects) {
    // Swap-out first: Build({}) must leave MemoryUsage() == 0 (todo
    // `memory-accounting`), and a rebuild must not inherit stale scratch.
    state_.reset();
    if (objects.empty()) {
        return;
    }

    auto st = std::make_shared<detail::BvhState>();
    st->boxes.assign(objects.begin(), objects.end());
    st->tested.assign(st->boxes.size(), 0u);
    BuildBvhTree(*st, bucketSize_, binCount_, traversalCost_, intersectionCost_);
    st->serial = ++gBuildSerial;
    state_ = std::move(st);
}

void BVHIndex::Update(std::size_t id, const BoundingBox& bounds) {
    // Out-of-range ids are ignored, never an insert (suite contract, T7).
    if (!state_ || id >= state_->boxes.size()) {
        return;
    }
    detail::BvhState& st = *state_;
    st.boxes[id] = bounds;

    // Rebuild-on-dirty (documented in Name()): full binned-SAH rebuild inside
    // Update() so Query() stays allocation-free — plan §3's KISS choice.
    BuildBvhTree(st, bucketSize_, binCount_, traversalCost_, intersectionCost_);
    st.serial = ++gBuildSerial; // the tree changed: scratches must be re-prepared
}

namespace {

/// Stack element adapters: the index's own scratch stores bvh node handles,
/// a caller's QueryScratch stores their raw values.
[[nodiscard]] NodeT::Index ToIndex(NodeT::Index i) noexcept { return i; }
[[nodiscard]] NodeT::Index ToIndex(std::uint64_t v) noexcept {
    return NodeT::Index(static_cast<NodeT::Index::Type>(v));
}
template <class Elem>
[[nodiscard]] Elem FromIndex(NodeT::Index i) noexcept {
    if constexpr (std::is_same_v<Elem, NodeT::Index>) {
        return i;
    } else {
        return static_cast<Elem>(i.value);
    }
}

/// The one traversal both Query forms run. Reads `bvh` and `boxes` only; all
/// writes go to `tested`, `genCounter` and `stack`.
template <class Stack>
void TraverseBvh(const BvhT& bvh, const std::vector<::BoundingBox>& boxes,
                 const std::vector<std::size_t>& unplaced,
                 std::vector<std::uint32_t>& tested, std::uint32_t& genCounter, Stack& stack,
                 const Frustum& frustum, std::vector<std::size_t>& visibleOutput,
                 bool hasInverted, bool legacy = false,
                 nosp::math::FrustumQueryStats* stats = nullptr) {
    using Elem = typename Stack::value_type;
    // Fresh generation: stamps from older queries stop matching; wrapping
    // re-clears the stamp array with std::fill -- never an allocation.
    std::uint32_t gen = ++genCounter;
    if (gen == 0) {
        std::fill(tested.begin(), tested.end(), 0u);
        gen = ++genCounter;
    }

    nosp::math::FrustumProbe probe;
    probe.frustum = &frustum;
    probe.stats = stats;
    probe.legacy = legacy;
    probe.allowInside = !hasInverted;

    // Unplaceable boxes (NaN / infinite coordinates) are not in the structure
    // in any useful place: exact-test them first, on every query
    // (PlacementBoxes.hpp). The stamp is what lets a fully-inside subtree
    // emit its ids untested: their tree proxy box is a finite point, their
    // real box is not, and the stamp skips them there.
    for (const std::size_t id : unplaced) {
        if (tested[id] == gen) continue;
        tested[id] = gen;
        if (probe.Visible(boxes[id])) visibleOutput.push_back(id);
    }

    // Iterative (explicit-stack) frustum-vs-node visitor, plan L418: a node is
    // entered only when the shared p-vertex test accepts its box -- boxes are
    // unions of the real primitive boxes, so a rejected node cannot contain a
    // visible id. A node wholly inside the frustum (Inside) emits its whole
    // subtree with no per-box test; leaves otherwise exact-test their
    // primitives. Both the plane-coherent order and the Inside shortcut leave
    // the visible SET unchanged (FrustumClassify.hpp).
    stack.clear();
    const auto enter = [&](const NodeT& n) {
        const nosp::math::FrustumClass cls = probe.Classify(FromBvhBox(n.get_bbox()));
        if (cls == nosp::math::FrustumClass::Outside) return;
        if (cls == nosp::math::FrustumClass::Intersecting) {
            stack.push_back(FromIndex<Elem>(n.index));
            return;
        }
        if (stats != nullptr) ++stats->insideSubtrees;
        // Drain the subtree on the same stack above `base`: each node is
        // pushed once, so the node-count reserve still bounds it.
        const std::size_t base = stack.size();
        stack.push_back(FromIndex<Elem>(n.index));
        while (stack.size() > base) {
            const NodeT::Index sub = ToIndex(stack.back());
            stack.pop_back();
            if (sub.prim_count() == 0) {
                stack.push_back(FromIndex<Elem>(bvh.nodes[sub.first_id()].index));
                stack.push_back(FromIndex<Elem>(bvh.nodes[sub.first_id() + 1].index));
                continue;
            }
            const std::size_t f = sub.first_id();
            for (std::size_t k = f; k < f + sub.prim_count(); ++k) {
                const std::size_t id = bvh.prim_ids[k];
                if (tested[id] == gen) continue;
                tested[id] = gen;
                visibleOutput.push_back(id);
                if (stats != nullptr) ++stats->idsWithoutTest;
            }
        }
    };
    if (!bvh.nodes.empty()) {
        enter(bvh.nodes[0]);
    }
    while (!stack.empty()) {
        const NodeT::Index index = ToIndex(stack.back());
        stack.pop_back();

        if (index.prim_count() == 0) { // inner node: two children at first_id
            enter(bvh.nodes[index.first_id()]);
            enter(bvh.nodes[index.first_id() + 1]);
            continue;
        }

        const std::size_t first = index.first_id();
        const std::size_t last = first + index.prim_count();
        for (std::size_t i = first; i < last; ++i) {
            const std::size_t id = bvh.prim_ids[i];
            if (tested[id] == gen) {
                continue; // generation-stamp dedupe (todo L416): no std::set
            }
            tested[id] = gen;
            // Emit on the first exact test (unordered-query-production).
            if (probe.Visible(boxes[id])) visibleOutput.push_back(id);
        }
    }
}

} // namespace

void BVHIndex::Query(const Frustum& frustum,
                     std::vector<std::size_t>& visibleOutput) const {
    // Replace semantics: clear() keeps the caller's capacity (suite contract).
    visibleOutput.clear();
    if (!state_) {
        return;
    }
    detail::BvhState& st = *state_;
    TraverseBvh(st.bvh, st.boxes, st.unplaced, st.tested, st.gen, st.stack, frustum,
                visibleOutput, st.hasInverted);
}

void BVHIndex::PrepareScratch(QueryScratch& scratch) const {
    scratch.gen = 0;
    scratch.build = state_ ? state_->serial : 0;
    scratch.stack.clear();
    if (!state_) {
        scratch.tested.clear();
        return;
    }
    scratch.tested.assign(state_->boxes.size(), 0u);
    scratch.stack.reserve(state_->stack.capacity()); // the depth bound Build reserved
}

void BVHIndex::Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput,
                     QueryScratch& scratch) const {
    visibleOutput.clear();
    if (!state_ || scratch.build != state_->serial ||
        scratch.tested.size() != state_->boxes.size()) {
        return; // unprepared, or prepared for another build: no stale read
    }
    const detail::BvhState& st = *state_;
    TraverseBvh(st.bvh, st.boxes, st.unplaced, scratch.tested, scratch.gen, scratch.stack, frustum,
                visibleOutput, st.hasInverted, scratch.legacyFrustumTest,
                scratch.countTests ? &scratch.stats : nullptr);
}

std::size_t BVHIndex::MemoryUsage() const {
    return state_ ? state_->Bytes() : 0u;
}

const char* BVHIndex::Name() const noexcept {
    return kBvhName;
}

void BVHIndex::SetQueryGenerationForTest(std::uint32_t generation) noexcept {
    if (state_) state_->gen = generation;
}

} // namespace nosp::spatial

// ---------------------------------------------------------------------------
// Counted export: madmann91/bvh node set -> CountedTree
// (plan_per_view_structure_selection.md Stage 2 Item 2)
//
// Translation only. Node boxes are the library's own float bounds copied
// exactly; leaf primitive sets are the library's prim_ids mapped to caller-space
// object ids (BVHIndex::Build keeps the caller's order, so prim_ids are indices
// into the boxes passed to Build). bvh v2 stores no split axis, so axis stays 0.
// Children of each inner node are allocated as an adjacent pair when the parent
// is emitted, which is the layout ValidateCountedTree requires (child index is
// always greater than its parent's index).
// ---------------------------------------------------------------------------

namespace nosp::spatial {
namespace {

[[nodiscard]] ExportResult ExportOk() {
    return ExportResult{ ExportStatus::Ok, {} };
}

[[nodiscard]] ExportResult ExportUncounted(std::string reason) {
    return ExportResult{ ExportStatus::Uncounted, std::move(reason) };
}

} // namespace

ExportResult ExportBvhIndex(const BVHIndex& index, CountedTree& out) {
    out.nodes.clear();
    out.primIndices.clear();
    out.maxChildren = 0;
    out.maxDepth = 0;

    const detail::BvhState* st = index.state_.get();
    if (st == nullptr) {
        return ExportUncounted("BVHIndex has no build; call Build() before exporting");
    }
    const std::vector<NodeT>& src = st->bvh.nodes;
    const std::vector<std::size_t>& primIds = st->bvh.prim_ids;
    if (src.empty()) {
        return ExportUncounted("BVHIndex build produced no nodes; nothing to traverse");
    }
    if (!st->unplaced.empty()) {
        return ExportUncounted(
            std::to_string(st->unplaced.size()) +
            " object(s) have NaN or infinite boxes and are not placed in the bvh structure; "
            "a counted tree must reach every object");
    }
    const std::size_t objectCount = st->boxes.size();
    if (primIds.size() != objectCount) {
        return ExportUncounted("bvh primitive list does not match the object count");
    }

    // Explicit-stack walk from the root. Each entry names a library node and the
    // already-allocated slot it is written to, plus its depth (root = 1, matching
    // the counting convention of ValidateCountedTree / MeasureDepth).
    struct Work {
        std::size_t src;
        std::size_t dst;
        std::uint32_t depth;
    };
    std::vector<Work> stack;
    out.nodes.resize(1);
    stack.push_back(Work{ 0, 0, 1u });

    std::uint32_t deepest = 0;
    while (!stack.empty()) {
        const Work work = stack.back();
        stack.pop_back();
        deepest = std::max(deepest, work.depth);

        const NodeT& node = src[work.src];
        out.nodes[work.dst].box = FromBvhBox(node.get_bbox());
        out.nodes[work.dst].axis = 0;  // set by AssignNearFirstHints once the pair exists
        out.nodes[work.dst].pad = 0;

        const NodeT::Index idx = node.index;
        const std::size_t first = static_cast<std::size_t>(idx.first_id());
        if (node.is_leaf()) {
            const std::size_t count = static_cast<std::size_t>(idx.prim_count());
            if (first + count > primIds.size()) {
                out = CountedTree{};
                return ExportUncounted("malformed bvh: leaf primitive range past prim_ids");
            }
            const std::size_t primBegin = out.primIndices.size();
            for (std::size_t k = 0; k < count; ++k) {
                const std::size_t id = primIds[first + k];
                if (id >= objectCount) {
                    out = CountedTree{};
                    return ExportUncounted("malformed bvh: leaf references an object id out of range");
                }
                out.primIndices.push_back(static_cast<std::uint32_t>(id));
            }
            CountedNode& dst = out.nodes[work.dst];
            dst.childCount = 0;
            dst.firstChild = 0;
            dst.firstPrim = static_cast<std::uint32_t>(primBegin);
            dst.primCount = static_cast<std::uint32_t>(count);
        } else {
            if (first + 1 >= src.size()) {
                out = CountedTree{};
                return ExportUncounted("malformed bvh: inner node child range past nodes");
            }
            const std::size_t firstChild = out.nodes.size();
            out.nodes.resize(firstChild + 2);
            CountedNode& dst = out.nodes[work.dst];
            dst.childCount = 2;
            dst.firstChild = static_cast<std::uint32_t>(firstChild);
            dst.firstPrim = 0;
            dst.primCount = 0;
            stack.push_back(Work{ first, firstChild, work.depth + 1u });
            stack.push_back(Work{ first + 1, firstChild + 1, work.depth + 1u });
        }
    }

    out.maxChildren = 2;
    out.maxDepth = deepest;
    AssignNearFirstHints(out);
    return ExportOk();
}

ExportResult BuildCountedBvhIndex(const ExportInputs& in, CountedTree& out) {
    if (in.objectBoxes.empty()) {
        return ExportUncounted("no objects; nothing for the bvh builder to partition");
    }
    PartitionConfig cfg{};
    cfg.bucketSize = in.bucketSize;
    cfg.maxDepth = in.maxDepth;
    cfg.binCount = in.binCount;
    cfg.traversalCost = in.traversalCost;
    cfg.intersectionCost = in.intersectionCost;
    BVHIndex index(cfg);
    index.Build(in.objectBoxes);
    return ExportBvhIndex(index, out);
}

} // namespace nosp::spatial

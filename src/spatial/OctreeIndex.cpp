// Box-octree adapter over attcs/OrthoTree —
// plan_baseline_static_partitioner.md §3-§4 (`orthotree-octree-adapter`,
// todo L417, `update-semantics`, `memory-accounting`).
//
// Construction: OrthoTree's box-octree alias (OrthoTreeBoxND<3, loose, float>)
// — the box octree with MBR node storage. With MBR storage Create() computes
// every node's geometry as the tight union of its subtree's entity boxes
// (InitializeSubtreeMinimalNodeGeometry), which is exactly the soundness
// invariant the shared plane test needs: if a node's box fails
// Frustum::Intersects, every entity below it fails too, so pruning at a node
// can never drop a visible id. cfg.maxDepth -> tree depth (clamped to
// OrthoTree's 3-D morton limit), cfg.bucketSize -> leaf capacity.
//
// Traversal: HAND-ROLLED, explicit stack, no recursion — the library's own
// TraverseNodesDepthFirst/TraverseEntities* helpers allocate a local
// std::vector stack per call, which the suite's zero-allocation Query rule
// forbids (plan §4's "frustum/traverse facility" is therefore bypassed, per
// the standing guidance: keep the library for construction, own the
// traversal). ORTHOTREE__PUBLIC_NODE_INTERFACE is the library's documented
// switch for exposing the node accessors; without it they are protected. The
// shared p-vertex test runs at every node; entities are exact-tested wherever
// they live (a box octree parks oversized entities at internal nodes, not
// only at leaves — plan §3's "exact test at leaves" becomes "exact test at
// whichever node owns the entity"). The stack is reserved to the node count
// in Build()/Update(), so Query() cannot allocate.
//
// Update semantics (exposed in Name()): REFIT — OrthoTree's native
// Update() erases the id (reverse map), re-places it into the existing
// structure (InsertIntoLeaf) and cascades the MBR refit upward through
// UpdateMinimalNodeGeometry. It may allocate (new node, pooled entity
// segment) — allowed for Update, Query stays clean. If the library ever
// refuses the incremental update, we fall back to a full rebuild so parity
// with the oracle cannot silently degrade.
//
// Determinism: the output SET is fixed by the geometry; its ORDER is the
// traversal order (ids are emitted at their first exact test, no O(N)
// ascending sweep -- unordered-query-production), deterministic for one build.

#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/PlacementBoxes.hpp"
#include "nosp/spatial/PartitionConfigSchema.hpp"

#include <algorithm>
#include <atomic>
#include <type_traits>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <span>
#include <vector>

// Expose OrthoTree's node interface (see the header note): must precede the
// include. Access specifiers are not part of the type, so defining it in this
// TU only — while other TUs see the default protected interface — is safe.
#define ORTHOTREE__PUBLIC_NODE_INTERFACE

// Vendored header last and under a diagnostic shield so its -Wall/-Wextra
// noise cannot leak into this TU (CMake also marks the include dir SYSTEM).
// -Wsign-compare is named explicitly: GCC evaluates template-body warnings
// with the diagnostic state at the DEFINITION point (inside this shield), and
// the "-Wextra" group ignore does not cover a flag the command line enabled
// explicitly. The shield covers only the include; our code and the
// instantiations it triggers compile under the normal warning set.
#if defined(__GNUC__)
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wall"
#pragma GCC diagnostic ignored "-Wextra"
#pragma GCC diagnostic ignored "-Wsign-compare"
#endif
#include <orthotree/octree.h>
#if defined(__GNUC__)
#pragma GCC diagnostic pop
#endif

namespace nosp::spatial {
namespace {

/// Build serials (per backend class) for QueryScratch validation: every Build()
/// and every Update() takes a fresh one.
std::atomic<std::uint64_t> gBuildSerial{ 0 };

/// Update-semantics tag for T6 (name-metadata): leaf re-place + MBR refit.
constexpr const char* kOctreeName =
    "OctreeIndex (OrthoTree box octree; refit: leaf re-place + MBR refit upward)";

/// OrthoTree InitBase() terminates the process for maxDepthID < 1 or
/// maxDepthID > MAX_ALLOWED_DEPTH_ID (19 for its 3-D morton grid) and for
/// maxElementNo == 0, while PartitionConfigSchema allows maxDepth up to 64 —
/// clamp before the library sees the values (Build must never crash on
/// degenerate configuration, plan §3 degenerate-input rule).
constexpr std::size_t kOctreeMaxDepthLimit = 19;

using TreeBox = OrthoTree::BoundingBoxND<3, float>;

[[nodiscard]] TreeBox ToTreeBox(const BoundingBox& b) noexcept {
    return { { b.min.x, b.min.y, b.min.z }, { b.max.x, b.max.y, b.max.z } };
}

[[nodiscard]] BoundingBox FromTreeBox(const TreeBox& b) noexcept {
    return { { b.Min[0], b.Min[1], b.Min[2] }, { b.Max[0], b.Max[1], b.Max[2] } };
}

} // namespace

namespace detail {

struct OctreeState {
    using Tree = OrthoTree::OrthoTreeBoxND<3, true, float>;

    Tree tree;
    std::vector<::BoundingBox> boxes;   // id-ordered copy, exact-tested in Query
    std::vector<std::uint32_t> tested;  // per-id query generation stamp (dedupe)
    std::vector<Tree::NodeValue> stack; // explicit traversal stack, reserved in Build
    std::vector<std::size_t> unplaced;  // ids with NaN/inf coordinates, exact-tested every query
    bool hasInverted = false;           // some box has min > max on an axis: the fully-inside
                                        // shortcut needs per-axis containment, so it is off
                                        // (monotone until the next Build; FrustumClassify.hpp)
    std::uint32_t gen = 0;              // current query generation (0 = no query yet)
    std::uint64_t serial = 0;           // process-unique build serial (QueryScratch::build)

    /// Memory accounting (todo `memory-accounting`): CAPACITY of every buffer
    /// we own. OrthoTree's node map and pooled entity segments expose no
    /// capacity(), so the library heap is a documented size-based ESTIMATE:
    /// one node entry (key + up-to-8 inline child ids + MBR geometry + entity
    /// segment header) per node plus one id per tracked entity. Stable across
    /// Query() because Query() only reads the tree.
    [[nodiscard]] std::size_t Bytes() const noexcept {
        constexpr std::size_t kNodeEntryEstimate =
            2 * sizeof(Tree::NodeID) + 8 * sizeof(Tree::NodeID) +
            6 * sizeof(float) + 4 * sizeof(std::size_t);
        std::size_t bytes = sizeof(OctreeState);
        bytes += boxes.capacity() * sizeof(::BoundingBox);
        bytes += tested.capacity() * sizeof(std::uint32_t);
        bytes += stack.capacity() * sizeof(Tree::NodeValue);
        bytes += unplaced.capacity() * sizeof(std::size_t);
        bytes += tree.GetNodeCount() * kNodeEntryEstimate;
        bytes += boxes.size() * sizeof(std::size_t); // pooled entity ids
        return bytes;
    }
};

} // namespace detail

namespace {

/// (Re)build `st.tree` over `st.boxes`. Always on a FRESH tree instance:
/// OrthoTree's Create() assumes an empty node map (its InitBase() guards
/// against re-initialising a built tree), so a stale instance must be replaced
/// rather than re-Create()d.
void BuildOctree(detail::OctreeState& st, std::size_t maxDepth, std::size_t bucketSize) {
    using Tree = detail::OctreeState::Tree;

    st.tree = Tree{};
    if (st.boxes.empty()) {
        st.stack.clear();
        st.stack.shrink_to_fit();
        return;
    }

    const auto depth = static_cast<OrthoTree::depth_t>(
        std::clamp<std::size_t>(maxDepth, 1, kOctreeMaxDepthLimit));
    const std::size_t bucket = std::max<std::size_t>(bucketSize, 1);

    // Convert the SANITIZED object set (PlacementBoxes.hpp); the real boxes
    // stay in st.boxes for the exact test. Build may allocate freely.
    std::vector<::BoundingBox> placed;
    detail::SanitizeForPlacement(st.boxes, placed, st.unplaced);
    st.hasInverted = false;
    for (const ::BoundingBox& b : placed) {
        if (b.min.x > b.max.x || b.min.y > b.max.y || b.min.z > b.max.z) st.hasInverted = true;
    }
    std::vector<TreeBox> tboxes;
    tboxes.reserve(placed.size());
    float min0[3] = { 1.0e30f, 1.0e30f, 1.0e30f };
    float max0[3] = { -1.0e30f, -1.0e30f, -1.0e30f };
    for (const ::BoundingBox& b : placed) {
        tboxes.push_back(ToTreeBox(b));
        min0[0] = std::min(min0[0], b.min.x); max0[0] = std::max(max0[0], b.max.x);
        min0[1] = std::min(min0[1], b.min.y); max0[1] = std::max(max0[1], b.max.y);
        min0[2] = std::min(min0[2], b.min.z); max0[2] = std::max(max0[2], b.max.z);
    }

    // Explicit model-space box, padded strictly around the scene: the pad (a)
    // keeps every entity strictly inside the space so none can be dropped or
    // routed through out-of-space handling at build time, and (b) makes even a
    // single-point scene produce a non-degenerate space for the morton grid.
    const float dx = max0[0] - min0[0];
    const float dy = max0[1] - min0[1];
    const float dz = max0[2] - min0[2];
    const float diag = std::sqrt(dx * dx + dy * dy + dz * dz);
    const float pad = std::max(diag, 1.0f) * 1.0e-3f;
    const TreeBox space{ { min0[0] - pad, min0[1] - pad, min0[2] - pad },
                         { max0[0] + pad, max0[1] + pad, max0[2] + pad } };

    const std::span<const TreeBox> entities(tboxes.data(), tboxes.size());
    // Sequential build (ARE_LOCATIONS_SORTED is a parallel-only concept) and
    // ARE_ENTITIES_SURELY_IN_MODELSPACE = true: true by construction thanks to
    // the padded space, and it routes Create() to the full tight-MBR
    // initialisation of every node.
    st.tree.Create<OrthoTree::SeqExec, true>(entities, depth, space, bucket);

    // One push per node max during traversal => node count is an exact upper
    // bound on stack depth; reserved here so Query() never grows it.
    st.stack.clear();
    st.stack.reserve(st.tree.GetNodeCount());
}

} // namespace

OctreeIndex::OctreeIndex() = default;

OctreeIndex::OctreeIndex(const PartitionConfig& cfg)
    : maxDepth_(cfg.maxDepth)
    , bucketSize_(cfg.bucketSize) {}

void OctreeIndex::Build(std::span<const BoundingBox> objects) {
    // Swap-out first: Build({}) must leave MemoryUsage() == 0 (todo
    // `memory-accounting`), and a rebuild must not inherit stale scratch.
    state_.reset();
    if (objects.empty()) {
        return;
    }

    auto st = std::make_shared<detail::OctreeState>();
    st->boxes.assign(objects.begin(), objects.end());
    st->tested.assign(st->boxes.size(), 0u);
    BuildOctree(*st, maxDepth_, bucketSize_);
    st->serial = ++gBuildSerial;
    state_ = std::move(st);
}

void OctreeIndex::Update(std::size_t id, const BoundingBox& bounds) {
    // Out-of-range ids are ignored, never an insert (suite contract, T7).
    if (!state_ || id >= state_->boxes.size()) {
        return;
    }
    detail::OctreeState& st = *state_;
    const bool hostile = !detail::IsPlaceable(bounds) || !detail::IsPlaceable(st.boxes[id]);
    st.boxes[id] = bounds;
    if (hostile) {
        // A NaN/inf box (new or old) changes the placement set: rebuild from
        // the sanitized boxes rather than re-placing it incrementally.
        BuildOctree(st, maxDepth_, bucketSize_);
        st.serial = ++gBuildSerial;
        return;
    }

    if (bounds.min.x > bounds.max.x || bounds.min.y > bounds.max.y || bounds.min.z > bounds.max.z) {
        st.hasInverted = true;
    }

    // Refit (documented in Name()): erase + re-place into the existing
    // structure + cascade MBR refit upward. May allocate (new node / pooled
    // segment) — permitted for Update (todo `update-semantics`).
    const auto treeId = static_cast<detail::OctreeState::Tree::EntityID>(id);
    if (!st.tree.Update(treeId, ToTreeBox(bounds))) {
        // The library refused the incremental update (erase miss or
        // out-of-space edge): full rebuild instead — parity with the oracle
        // must not silently degrade.
        BuildOctree(st, maxDepth_, bucketSize_);
        st.serial = ++gBuildSerial; // scratches must be re-prepared
        return;
    }
    // Update may have created nodes; refresh the reserve here so the Query
    // contract (nothing reserved inside Query) keeps holding after updates.
    st.stack.reserve(st.tree.GetNodeCount());
    st.serial = ++gBuildSerial; // nodes may have changed: re-prepare scratches
}

namespace {

using OctNode = detail::OctreeState::Tree::NodeValue;
static_assert(std::is_pointer_v<OctNode> && sizeof(OctNode) <= sizeof(std::uint64_t),
              "QueryScratch stores octree node handles as integers");

[[nodiscard]] OctNode ToNode(OctNode n) noexcept { return n; }
[[nodiscard]] OctNode ToNode(std::uint64_t v) noexcept {
    return reinterpret_cast<OctNode>(static_cast<std::uintptr_t>(v));
}
template <class Elem>
[[nodiscard]] Elem FromNode(OctNode n) noexcept {
    if constexpr (std::is_same_v<Elem, OctNode>) {
        return n;
    } else {
        return static_cast<Elem>(reinterpret_cast<std::uintptr_t>(n));
    }
}

/// The one traversal both Query forms run. Reads `tree` and `boxes` only; all
/// writes go to `tested`, `genCounter` and `stack` (thread-safe-scratch-and-wrap).
template <class Stack>
void TraverseOctree(const detail::OctreeState::Tree& tree,
                    const std::vector<::BoundingBox>& boxes,
                    const std::vector<std::size_t>& unplaced, std::vector<std::uint32_t>& tested,
                    std::uint32_t& genCounter, Stack& stack, const Frustum& frustum,
                    std::vector<std::size_t>& visibleOutput, bool hasInverted,
                    bool legacy = false, nosp::math::FrustumQueryStats* stats = nullptr) {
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
    // (PlacementBoxes.hpp). The stamp is what lets a fully-inside node emit
    // its subtree untested: their tree proxy box is a finite point, their
    // real box is not, and the stamp skips them there.
    for (const std::size_t id : unplaced) {
        if (tested[id] == gen) continue;
        tested[id] = gen;
        if (probe.Visible(boxes[id])) visibleOutput.push_back(id);
    }

    // Explicit-stack DFS (no recursion, no library traversal helper): push the
    // root, plane-test each node with the shared p-vertex test, exact-test the
    // node's own entities, and expand only through accepted nodes. Node boxes
    // are tight MBRs over their subtrees, so rejecting a node cannot hide a
    // visible entity (see the file header).
    stack.clear();
    stack.push_back(FromNode<Elem>(tree.GetRootNodeValue()));
    while (!stack.empty()) {
        const OctNode node = ToNode(stack.back());
        stack.pop_back();

        // OrthoTree stores a node MBR as (min, size) and returns min + size, which
        // can round 1 ulp BELOW the true max: widen by one ulp each way so the box
        // stays a superset (an Inside verdict must hold for every entity below;
        // an Outside verdict only gets more conservative).
        BoundingBox nodeBox = FromTreeBox(tree.GetNodeBox(node));
        nodeBox.min = { std::nextafter(nodeBox.min.x, -INFINITY), std::nextafter(nodeBox.min.y, -INFINITY),
                        std::nextafter(nodeBox.min.z, -INFINITY) };
        nodeBox.max = { std::nextafter(nodeBox.max.x, INFINITY), std::nextafter(nodeBox.max.y, INFINITY),
                        std::nextafter(nodeBox.max.z, INFINITY) };
        const nosp::math::FrustumClass cls = probe.Classify(nodeBox);
        if (cls == nosp::math::FrustumClass::Outside) {
            continue;
        }

        if (cls == nosp::math::FrustumClass::Inside) {
            // The node box is the tight MBR of its subtree (file header), so
            // every entity below sits inside it, and the node box is wholly
            // inside the frustum: each passes Frustum::Intersects. Emit the
            // whole subtree with no per-box test (FrustumClassify.hpp). Drain
            // on the same stack above `base`: every node is pushed once, so
            // the node-count reserve still bounds it.
            if (stats != nullptr) ++stats->insideSubtrees;
            const std::size_t base = stack.size();
            stack.push_back(FromNode<Elem>(node));
            while (stack.size() > base) {
                const OctNode sub = ToNode(stack.back());
                stack.pop_back();
                for (const auto entity : tree.GetNodeEntities(sub)) {
                    const std::size_t idx = static_cast<std::size_t>(entity);
                    if (tested[idx] == gen) continue;
                    tested[idx] = gen;
                    visibleOutput.push_back(idx);
                    if (stats != nullptr) ++stats->idsWithoutTest;
                }
                for (const auto& childId : tree.GetNodeChildren(sub)) {
                    stack.push_back(FromNode<Elem>(tree.GetNodeValue(childId)));
                }
            }
            continue;
        }

        for (const auto entity : tree.GetNodeEntities(node)) {
            const std::size_t idx = static_cast<std::size_t>(entity);
            if (tested[idx] == gen) {
                continue; // generation-stamp dedupe (todo L416): no std::set
            }
            tested[idx] = gen;
            // Emit on the first exact test (unordered-query-production).
            if (probe.Visible(boxes[idx])) visibleOutput.push_back(idx);
        }

        for (const auto& childId : tree.GetNodeChildren(node)) {
            stack.push_back(FromNode<Elem>(tree.GetNodeValue(childId)));
        }
    }
}

} // namespace

void OctreeIndex::Query(const Frustum& frustum,
                        std::vector<std::size_t>& visibleOutput) const {
    // Replace semantics: clear() keeps the caller's capacity (suite contract).
    visibleOutput.clear();
    if (!state_) {
        return;
    }
    detail::OctreeState& st = *state_;
    TraverseOctree(st.tree, st.boxes, st.unplaced, st.tested, st.gen, st.stack, frustum,
                   visibleOutput, st.hasInverted);
}

void OctreeIndex::PrepareScratch(QueryScratch& scratch) const {
    scratch.gen = 0;
    scratch.build = state_ ? state_->serial : 0;
    scratch.stack.clear();
    if (!state_) {
        scratch.tested.clear();
        return;
    }
    scratch.tested.assign(state_->boxes.size(), 0u);
    scratch.stack.reserve(state_->stack.capacity()); // the node-count bound Build reserved
}

void OctreeIndex::Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput,
                        QueryScratch& scratch) const {
    visibleOutput.clear();
    if (!state_ || scratch.build != state_->serial ||
        scratch.tested.size() != state_->boxes.size()) {
        return; // unprepared, or prepared for another build: no stale read
    }
    const detail::OctreeState& st = *state_;
    TraverseOctree(st.tree, st.boxes, st.unplaced, scratch.tested, scratch.gen, scratch.stack,
                   frustum,
                   visibleOutput, st.hasInverted, scratch.legacyFrustumTest,
                   scratch.countTests ? &scratch.stats : nullptr);
}

std::size_t OctreeIndex::MemoryUsage() const {
    return state_ ? state_->Bytes() : 0u;
}

const char* OctreeIndex::Name() const noexcept {
    return kOctreeName;
}

} // namespace nosp::spatial

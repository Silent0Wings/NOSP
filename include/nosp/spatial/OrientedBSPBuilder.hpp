#pragma once

// OrientedBSPBuilder -- todo `oriented-bsp-builder`, Stages 1 and 2
// (plan .ignore/implementation/plan_oriented_bsp_builder.md; spec decision
// .ignore/todo/ambiguity/ambiguity_oriented_split_strategy.md: OBVH mode is the
// default, zero geometry duplication, zero heap allocation after Reserve()).
//
// Turns PREDICTED per-node parameters (normal n, offset d, split probability
// p_split) into a valid tree. The predictor is never trusted: every proposal
// passes through SanitizeSplitParams(), and the builder enforces four
// guarantees BY CONSTRUCTION (not by asserting on predictor output):
//
//   G1 valid split positions  : n is unit length with canonical sign; the plane
//                               offset is finite and lies inside the node's
//                               projected extent along n.
//   G2 non-empty children     : a predicted split must leave every child with at
//                               least MinChildCount primitives; otherwise the
//                               median along n is used instead (counted).
//   G3 depth and memory caps  : depth <= maxDepth; the node pool is fixed at
//                               OrientedNodePoolCapacity() and never grows.
//   G4 conservative bounds    : every node box is the exact union of the
//                               primitive boxes beneath it.
//
// Parameter addressing: params[i] is the proposal for pool node id i. Ids are
// assigned at split time (root = 0; the two children of a node take the next
// two ids), so a proposal always describes the node that carries that id. A
// node with no proposal (i >= params.size()) uses the default split: median
// along the node's dominant extent axis, which never stops early.
//
// DECISION Q1 (does the predicted offset d drive the split in OBVH mode?):
// YES, d drives the split; the median is the fallback. Each primitive goes to
// the left child when its centroid projected on the sanitized n is strictly
// below the world-space plane offset; if that leaves a child below the minimum
// ratio (including an empty child) the node falls back to the median along n.
// This is the ambiguous option of the plan (its recommended option (a)) and is
// recorded as such; flipping to median-only means ignoring
// OrientedSplitParams::offset in RebuildTree.
//
// DECISION Q2 (BSP mode): OrientedBuildMode::Bsp is reserved. Build() with it
// returns a report with valid == false and builds NO tree (no silent OBVH
// fallback). Clipping-based BSP is rejected by the ambiguity decision.
//
// DECISION Q3: a new class (plan option a), not a mode of SplitConstrainedBuilder.
// DECISION Q4: pool = min(2^D - 1, 2N - 1). 2^D - 1 bounds any tree of depth D,
// 2N - 1 bounds any tree whose leaves hold >= 1 primitive, and the guaranteed
// splits keep leaves non-empty. A PoolFull leaf exists only as a guard and
// cannot be reached under these bounds.
// DECISION Q5: p_split is a field of OrientedSplitParams; the predictor struct
// PredictedSplitPlane is not changed, so the builder is testable with synthetic
// and default proposals only.
// DECISION Q6: no oriented boxes are stored (OBVH), so the 1.20 AABB-inflation
// trigger and the 15-degree refit rule are not implemented here.
// DECISION Q7: the offset contract is a FRACTION in [0, 1] of the node's
// projected extent (clamped here); the controller's [0.05, 0.95] and the
// predictor's [0.01, 0.99] ranges are left untouched in their own files.
// DECISION (sanitizer fallback normal): the plan asks for a PCA fallback. The
// builder uses the node's dominant extent axis instead, which needs no
// eigen-solver and is deterministic. Recorded as a deviation.

#include "nosp/spatial/PartitionConfigSchema.hpp"
#include "nosp/spatial/SpatialIndex.hpp"

#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>

namespace nosp::spatial {

/// One node's predicted split (the neural predictor's output). Untrusted:
/// every field may be zero, NaN, infinite or out of range.
struct OrientedSplitParams {
    Vector3 normal{ 0.0f, 0.0f, 1.0f };  ///< need not be unit; zero / non-finite -> fallback axis
    float offset = 0.5f;                 ///< fraction in [0, 1] of the node's projected extent along normal
    float splitProbability = 1.0f;       ///< p_split; below OrientedBuildLimits::stopThreshold -> leaf
};

/// Splitting plane n . x = offset, world units. Stored per internal node.
struct OrientedPlane {
    Vector3 normal{ 0.0f, 0.0f, 0.0f };
    float offset = 0.0f;
};

enum class OrientedBuildMode : std::uint8_t {
    Obvh = 0, ///< primitive splitting, zero duplication (the only implemented mode)
    Bsp = 1,  ///< reserved (Q2): rejected, reports valid == false
};

/// Why a node is a leaf. None marks internal nodes.
enum class OrientedLeafReason : std::uint8_t {
    None = 0,
    Bucket = 1,    ///< count <= bucketSize
    DepthCap = 2,  ///< depth reached maxDepth; may exceed bucketSize
    Stop = 3,      ///< p_split < stopThreshold; may exceed bucketSize
    PoolFull = 4,  ///< guard only, unreachable under the pool bound (Q4)
};

/// Limits, sanitized by SanitizeBuildLimits() on construction.
struct OrientedBuildLimits {
    std::size_t bucketSize = 8;   ///< leaf capacity; clamped to >= 1
    std::size_t maxDepth = 12;    ///< clamped to [1, 64]; the root is depth 1
    float stopThreshold = 0.5f;   ///< clamped to [0, 1]; non-finite -> 0.5
    float minChildRatio = 0.1f;   ///< clamped to [0, 0.5]; NaN -> 0
};

[[nodiscard]] OrientedBuildLimits SanitizeBuildLimits(const OrientedBuildLimits& in) noexcept;

/// Result of sanitizing one proposal for one node.
struct SanitizedSplit {
    Vector3 normal{ 0.0f, 0.0f, 1.0f };  ///< unit length, first non-zero component positive
    float planeOffset = 0.0f;            ///< world-space d of n . x = d, inside the node extent
    float splitProbability = 0.0f;       ///< in [0, 1]; NaN -> 0 (stop: the conservative choice)
    bool normalFellBack = false;         ///< zero / non-finite / tiny n replaced by the fallback axis
    bool offsetFellBack = false;         ///< non-finite offset replaced by the midpoint (or plane unrepresentable)
    bool offsetClamped = false;          ///< finite offset outside [0, 1] clamped
    bool probabilityClamped = false;     ///< p_split outside [0, 1] or NaN clamped
};

/// Guarantee G1 for one proposal. noexcept, total: any input yields a unit
/// normal and a finite plane offset inside the node's projected extent.
/// \p fallbackNormal must be a unit world axis; it is used when n is unusable.
[[nodiscard]] SanitizedSplit SanitizeSplitParams(const OrientedSplitParams& in,
                                                 const BoundingBox& nodeBounds,
                                                 const Vector3& fallbackNormal) noexcept;

/// Maximum node count for \p primitiveCount objects and depth cap \p maxDepth
/// (clamped to [1, 64]): min(2^maxDepth - 1, 2N - 1), 0 for an empty input.
[[nodiscard]] std::size_t OrientedNodePoolCapacity(std::size_t primitiveCount,
                                                   std::size_t maxDepth) noexcept;

/// One node of the pool. Internal: count == 0 and childOrFirst is the left
/// child id (right = left + 1). Leaf: count > 0 and childOrFirst is the first
/// slot in PrimIndices(). Same convention as PCAOrientedIndex::Node.
struct OrientedBSPNode {
    BoundingBox box{};             ///< exact union of every primitive below this node
    std::uint32_t childOrFirst = 0;
    std::uint32_t count = 0;
    std::uint8_t axis = 0;         ///< internal: dominant world axis of the plane normal
    OrientedLeafReason reason = OrientedLeafReason::None;
    OrientedPlane plane{};         ///< internal: the plane that was applied; leaves: zero
};

/// Per-build telemetry. Every counter is a running total since the last build
/// (Build, Update and Configure-style rebuilds all reset it).
struct OrientedBuildReport {
    bool valid = false;                    ///< tree produced in the requested mode and no pool overflow
    std::size_t primitiveCount = 0;
    std::size_t nodeCount = 0;
    std::size_t leafCount = 0;
    std::size_t maxDepthReached = 0;
    std::size_t poolCapacity = 0;
    std::size_t objectsPerLeafMax = 0;
    std::size_t normalFallbacks = 0;       ///< sanitizer: n replaced by the fallback axis
    std::size_t offsetFallbacks = 0;       ///< sanitizer: non-finite offset replaced
    std::size_t offsetClamps = 0;          ///< sanitizer: offset outside [0, 1] clamped
    std::size_t probabilityClamps = 0;     ///< sanitizer: p_split clamped / NaN -> 0
    std::size_t predictedSplits = 0;       ///< splits applied exactly as predicted
    std::size_t defaultSplits = 0;         ///< nodes without a proposal (median along the extent axis)
    std::size_t medianFallbacks = 0;       ///< predicted splits replaced by the median (G2)
    std::size_t emptyChildRecoveries = 0;  ///< predicted splits that would have left a child empty
    std::size_t bucketLeaves = 0;
    std::size_t depthCapLeaves = 0;
    std::size_t stopLeaves = 0;
    std::size_t poolFullLeaves = 0;
};

/// Per-node proposal source (Stage 2 wiring): a predictor that needs the node's own
/// primitives, which a params array cannot express because node ids and ranges only
/// exist once the parent has split. Called once per node that may split, in build
/// order; \p primIds are the node's primitives, valid only during the call. Whatever
/// it returns passes the same sanitizer as any proposal. noexcept so a throwing
/// predictor cannot leave a half-built tree: return a NaN proposal to stop the node.
/// A virtual call, not a std::function, so Build stays free of allocation.
class OrientedSplitProposer {
public:
    virtual ~OrientedSplitProposer() = default;
    [[nodiscard]] virtual OrientedSplitParams Propose(std::uint32_t nodeId,
                                                      std::span<const std::uint32_t> primIds,
                                                      const BoundingBox& nodeBox) noexcept = 0;
};

/// Guarantee-enforcing oriented builder. Derives from SpatialIndex so the same
/// oracle parity harness can drive it: the SpatialIndex::Build override builds
/// with the default proposals; the overload below takes predicted parameters.
///
/// Query() is the PCAOrientedIndex traversal: node-level Frustum::Intersects
/// prune, exact per-object test at leaves, ascending output. It performs zero
/// heap allocations after Reserve() + one warm-up call (the caller's output
/// vector must already hold its capacity, as for every SpatialIndex).
///
/// Update() overwrites the box and rebuilds the whole tree with the stored
/// proposals (rebuild-on-update, same policy as PCAOrientedIndex, since Query()
/// is const and cannot repair the tree lazily).
class OrientedBSPBuilder final : public SpatialIndex {
public:
    OrientedBSPBuilder();
    explicit OrientedBSPBuilder(const OrientedBuildLimits& limits);
    /// Consumes PartitionConfig::bucketSize and maxDepth; the rest are inert here.
    explicit OrientedBSPBuilder(const PartitionConfig& cfg);

    /// Sizes every buffer for \p primitiveCount objects so that the next
    /// Build()/Update() with at most that many objects allocates nothing.
    void Reserve(std::size_t primitiveCount);

    /// Builds from predicted parameters. params[i] addresses pool node id i
    /// (see the file header); excess entries are ignored. Returns the report.
    OrientedBuildReport Build(std::span<const BoundingBox> prims,
                              std::span<const OrientedSplitParams> params,
                              OrientedBuildMode mode = OrientedBuildMode::Obvh);

    /// Builds with proposals asked per node. The answers are stored by node id, so
    /// Update() rebuilds from them without calling \p proposer again (a node id that
    /// was never asked falls back to its extent axis there). The proposer is not kept.
    OrientedBuildReport Build(std::span<const BoundingBox> prims,
                              OrientedSplitProposer& proposer,
                              OrientedBuildMode mode = OrientedBuildMode::Obvh);

    /// SpatialIndex contract: builds with no proposals (median along the extent axis).
    void Build(std::span<const BoundingBox> objects) override;
    void Update(std::size_t id, const BoundingBox& bounds) override;
    void Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const override;
    [[nodiscard]] std::size_t MemoryUsage() const override;
    [[nodiscard]] const char* Name() const noexcept override;

    [[nodiscard]] const OrientedBuildLimits& Limits() const noexcept { return limits_; }
    [[nodiscard]] const OrientedBuildReport& Report() const noexcept { return report_; }

    /// Read-only introspection for the invariant tests: pool nodes in use and the
    /// primitive-id ranges leaves index into.
    [[nodiscard]] std::span<const OrientedBSPNode> Nodes() const noexcept {
        return { nodes_.data(), nodeUsed_ };
    }
    [[nodiscard]] std::span<const std::uint32_t> PrimIndices() const noexcept { return primIndices_; }

private:
    /// Builds nodes_/primIndices_/report_ from boxes_ and params_. The single
    /// place the tree is created; Build and Update both funnel here.
    void RebuildTree();

    OrientedBuildLimits limits_{};
    std::vector<BoundingBox> boxes_;            ///< authoritative object set
    std::vector<OrientedSplitParams> params_;   ///< stored proposals, truncated to the pool size
    std::vector<OrientedBSPNode> nodes_;        ///< fixed pool; only the first nodeUsed_ are live
    std::size_t nodeUsed_ = 0;
    std::vector<std::uint32_t> primIndices_;
    std::vector<float> projection_;             ///< per-primitive projection, indexed by primitive id
    OrientedSplitProposer* proposer_ = nullptr; ///< set only during Build(prims, proposer)
    OrientedBuildReport report_{};
};

} // namespace nosp::spatial

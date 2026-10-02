#pragma once

#include "nosp/spatial/PartitionConfigSchema.hpp"
#include "nosp/spatial/SpatialIndex.hpp"

#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>

namespace nosp::spatial {

/// PCA-median oriented partitioner (todo `pca-oriented-partitioner`).
///
/// Non-neural O(N log N) benchmark backend and the strong non-axis-aligned
/// baseline the neural predictors are measured against. Every node derives
/// its split direction from the principal axis of its primitives' centroid
/// covariance (`covariance-eigen-solver`: self-contained cyclic Jacobi on the
/// symmetric 3x3 matrix, no Eigen), splits at the MEDIAN of the centroids
/// projected onto that direction (`oriented-halfspace-split` — never at
/// n*pBar, which does not balance skewed distributions), and stores children
/// in a preallocated node pool of ids (`recursive-node-builder` — no per-node
/// heap allocation mid-build). Traversal prunes with the shared
/// `Frustum::Intersects` at node level and exact-tests objects at leaves
/// (`oriented-frustum-traversal`).
///
/// Update semantics are REBUILD-ON-UPDATE: `Update(id, bounds)` overwrites
/// the stored box and rebuilds the whole tree immediately, because `Query()`
/// is const and contractually allocation-free — a lazy repair inside Query()
/// would have to allocate there. `Name()` states the same policy, and
/// `Configure()` likewise rebuilds an already-built index so `Stats()`
/// never describes a tree built under a different config.
///
/// Consumed PartitionConfig fields: `bucketSize` (leaf capacity, clamped
/// up to >= 1 so a 0 config can never emit a non-progressing split) and
/// `maxDepth` (depth ceiling clamped to [1,64]; the root counts as depth 1).
/// `splitAngleRadians` and the SAH/cost fields are intentionally inert here:
/// orientation comes from the data's own principal axes, and this builder
/// performs no SAH binning — wiring them in would invent behaviour no other
/// backend guarantees either.
///
/// Test/tooling note: `Nodes()` / `PrimIndices()` expose the built tree
/// read-only so the structure tests (leaf caps, depth cap, box containment)
/// can be asserted from outside; they are not part of `SpatialIndex`.
class PCAOrientedIndex final : public SpatialIndex, public IConfigurable {
public:
    /// Per-Build telemetry; reset by every Build/Update/Configure rebuild.
    struct BuildStats {
        std::size_t nodeCount = 0;
        std::size_t leafCount = 0;
        std::size_t maxDepthReached = 0;       ///< Root is depth 1; 0 when empty
        std::size_t degenerateAxisFallbacks = 0; ///< Nodes where lambda1 ~= lambda2 forced the largest-extent axis fallback
        std::size_t objectsPerLeafMax = 0;
    };

    /// One node of the flattened pool. Layout follows the TraversalKernel
    /// BvhNode convention (count == 0 -> internal, else leaf) but is an
    /// independent type: this tree partitions BOXES over the SpatialIndex
    /// contract, not triangles for ray traversal.
    struct Node {
        BoundingBox box;               ///< Conservative union of every primitive in this subtree
        std::uint32_t childOrFirst;    ///< Internal: left child id (right = left + 1); leaf: first slot in PrimIndices()
        std::uint32_t count;           ///< >0: leaf primitive count; 0: internal. 32-bit (not 16) because a depth-capped root may hold far more than 65535 objects
        std::uint8_t axis;             ///< Internal: world axis (0/1/2) most aligned with the chosen split direction (diagnostic; leaves carry 0)
    };

    PCAOrientedIndex();
    explicit PCAOrientedIndex(const PartitionConfig& cfg);

    void Build(std::span<const BoundingBox> objects) override;
    void Update(std::size_t id, const BoundingBox& bounds) override;
    void Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const override;
    [[nodiscard]] std::size_t MemoryUsage() const override;
    [[nodiscard]] const char* Name() const noexcept override;

    void Configure(const PartitionConfig& config) override;
    [[nodiscard]] PartitionConfig GetConfig() const override;

    /// Telemetry for the most recent build (see class docs for when it refreshes).
    [[nodiscard]] const BuildStats& Stats() const noexcept { return stats_; }

    /// Read-only introspection into the built tree: preorder node pool plus
    /// the primitive-id ranges leaves index into.
    [[nodiscard]] std::span<const Node> Nodes() const noexcept { return nodes_; }
    [[nodiscard]] std::span<const std::uint32_t> PrimIndices() const noexcept { return primIndices_; }

private:
    /// Rebuilds nodes_/primIndices_/stats_ from boxes_ under config_.
    /// The only place the tree is created; Build/Update/Configure all funnel
    /// here so rebuild-on-update cannot drift from build-on-build.
    void RebuildTree();

    PartitionConfig config_{};
    std::vector<BoundingBox> boxes_;  ///< Authoritative object set (the rebuild source)
    std::vector<Node> nodes_;         ///< Preallocated pool; ids, not pointers
    std::vector<std::uint32_t> primIndices_;
    BuildStats stats_{};

    /// Query scratch, reserved to the object count in RebuildTree so the
    /// gather phase cannot allocate regardless of the caller's vector;
    /// results are sorted here (std::sort does not allocate) and copied out.
    /// Visible objects occur in exactly one leaf (object splits, no
    /// duplication), so no generation-stamp dedupe is needed.
    mutable std::vector<std::size_t> visibleScratch_;
};

} // namespace nosp::spatial

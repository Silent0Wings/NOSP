#pragma once

// PartitionerBucket — the cached set of spatial partitioning structures a domain
// is labeled and predicted over (plan_partitioner_gradient.md Stage 1 Item 1).
//
// "Bucket" is the user's own word: for one domain (here, the whole mesh) keep
// every candidate structure, built ONCE at load, and let the per-view label pick
// one of them. Two properties are load-bearing:
//
//   * Build once. Every structure is view-independent, so labeling N poses costs
//     exactly one build per slot. Nothing is rebuilt per pose, per view or per
//     frame; the per-view work is counting (offline) or an index swap (runtime).
//   * Every slot is a REAL structure. A backend that cannot be exported into the
//     counted form gets an entry with `status != Ok` and a reason, and NO slot.
//     Substituting a look-alike would put a number in the table for a structure
//     that was never measured.
//
// One backend may contribute MORE than one slot when a parameter sweep is part
// of the entrant table (the binned-SAH leaf size here; the uniform grid's cell
// size in the parent plan). Each such variant is its own labeled slot, so the
// sweep is visible in the results instead of averaged away.

#include "nosp/Core.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/PartitionConfigSchema.hpp"
#include "nosp/spatial/StructureExporters.hpp"
#include "nosp/spatial/TraversalKernel.hpp" // Triangle

#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {

/// One requested bucket slot, before the build.
struct BucketSlotSpec {
    std::uint16_t entrantId = 0; ///< Frozen `EntrantId`
    std::size_t bucketSize = 8;  ///< Leaf size for SAH-building entrants; ignored otherwise
    std::string label;           ///< Unique display label, e.g. "flatbvh-sah-leaf8"
    /// Build depth for this slot (a depth-ladder rung, partitioner-gradient-algorithm-depth
    /// `pair-collection`). 0 = use `PartitionConfig::maxDepth`, so every existing spec
    /// builds exactly as before.
    std::size_t maxDepth = 0;
};

/// One slot's outcome: always present in the table, whether or not it got a slot.
struct BucketEntry {
    std::uint16_t entrantId = 0;
    std::string label;
    ExportStatus status = ExportStatus::Uncounted;
    std::string reason;         ///< Non-empty unless `status == Ok`
    std::size_t memoryBytes = 0;///< Exported counted form (nodes + primitive indices)
    double buildMs = 0.0;       ///< Diagnostic only; never a selection criterion
};

/// Default number of bytes an exported tree occupies.
[[nodiscard]] std::size_t CountedTreeMemoryBytes(const CountedTree& tree) noexcept;

class PartitionerBucket {
public:
    /// Build every slot in \p specs over \p domainTris.
    ///
    /// Slots are numbered in the order they come out `Ok`, so slot index == row
    /// index in `Trees()`. `Entries()` keeps one row per spec, in spec order, so
    /// the excluded backends and their reasons stay in the published table.
    [[nodiscard]] static PartitionerBucket Build(std::span<const Triangle> domainTris,
                                                 std::span<const BucketSlotSpec> specs,
                                                 const PartitionConfig& cfg);

    /// The frozen default slot table for a whole-mesh domain: every frozen
    /// entrant id attempted once, plus the binned-SAH leaf-size sweep (4 / 8 /
    /// 16). Entrants the current exporters cannot reach come back `Uncounted`
    /// with their reason and cost nothing.
    [[nodiscard]] static std::span<const BucketSlotSpec> DefaultSpecs();

    /// Number of `Ok` slots — the number of structures that can be labeled.
    [[nodiscard]] std::uint16_t Size() const noexcept {
        return static_cast<std::uint16_t>(trees_.size());
    }

    /// One row per spec (not per slot): the full bucket table, exclusions included.
    [[nodiscard]] std::span<const BucketEntry> Entries() const noexcept { return entries_; }

    /// Slot -> exported tree. `slot < Size()`.
    [[nodiscard]] std::span<const CountedTree> Trees() const noexcept { return trees_; }

    [[nodiscard]] const CountedTree* Tree(std::uint16_t slot) const noexcept {
        return (slot < trees_.size()) ? &trees_[slot] : nullptr;
    }

    /// Slot -> frozen entrant id, for the bucket table and the model metadata.
    [[nodiscard]] std::span<const std::uint16_t> EntrantIds() const noexcept { return slotEntrants_; }

    /// Slot -> display label.
    [[nodiscard]] std::span<const std::string> Labels() const noexcept { return slotLabels_; }

    /// Every object box in mesh order: the shared build input of every slot AND
    /// the object list the culling workload tests. One list, so a slot cannot be
    /// measured against a different object set than its neighbours.
    [[nodiscard]] std::span<const BoundingBox> ObjectBoxes() const noexcept { return objectBoxes_; }

    /// The union of every object box.
    [[nodiscard]] const BoundingBox& DomainBounds() const noexcept { return domainBounds_; }

    /// Summed memory of the exported counted forms over `Ok` slots.
    [[nodiscard]] std::size_t TotalMemoryBytes() const noexcept { return totalMemoryBytes_; }

    /// Longest traversal stack any slot needs, so a scratch can be sized once for
    /// the whole bucket instead of per slot.
    [[nodiscard]] std::size_t MaxNodeCount() const noexcept { return maxNodeCount_; }

    /// Widest node in any slot (2 for binary trees, 8 for an octree export).
    /// Sizing a shared child-ordering buffer needs this, not a hardcoded 2: a
    /// buffer that is too small makes the kernel fall back to raw child order,
    /// which changes the counts without changing the tree.
    [[nodiscard]] std::size_t MaxChildCount() const noexcept { return maxChildCount_; }

private:
    std::vector<BucketEntry> entries_;
    std::vector<CountedTree> trees_;
    std::vector<std::uint16_t> slotEntrants_;
    std::vector<std::string> slotLabels_;
    std::vector<BoundingBox> objectBoxes_;
    BoundingBox domainBounds_{};
    std::size_t totalMemoryBytes_ = 0;
    std::size_t maxNodeCount_ = 0;
    std::size_t maxChildCount_ = 0;
};

} // namespace nosp::spatial

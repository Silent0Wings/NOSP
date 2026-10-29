// PartitionerBucket — see PartitionerBucket.hpp for the contract.

#include "nosp/spatial/PartitionerBucket.hpp"

#include <chrono>
#include <string>
#include <utility>

namespace nosp::spatial {
namespace {

/// The default slot table, built once as a function-local static so
/// `DefaultSpecs()` can hand out a stable span. Order matters only for the
/// published table; slot numbering follows the order the specs come out `Ok`.
const std::vector<BucketSlotSpec>& DefaultSpecTable() {
    static const std::vector<BucketSlotSpec> table = [] {
        std::vector<BucketSlotSpec> specs;
        specs.push_back({ static_cast<std::uint16_t>(EntrantId::BruteForce), 0, "bruteforce" });
        specs.push_back({ static_cast<std::uint16_t>(EntrantId::FlatBvhSah), 4, "flatbvh-sah-leaf4" });
        specs.push_back({ static_cast<std::uint16_t>(EntrantId::FlatBvhSah), 8, "flatbvh-sah-leaf8" });
        specs.push_back({ static_cast<std::uint16_t>(EntrantId::FlatBvhSah), 16, "flatbvh-sah-leaf16" });
        // The PCA-oriented tree. Real entrant or not, it is a genuinely different
        // split rule (the data's own principal axes) rather than another setting
        // of the same builder, so it is the first slot that can say something
        // about partitioner CHOICE and not only about leaf size.
        specs.push_back({ static_cast<std::uint16_t>(EntrantId::PcaOriented), 0, "pca-oriented" });
        // The vendored library entrants. Listed even though today's exporters
        // cannot reach their nodes: the published bucket table must show that
        // they were CONSIDERED and why they are absent, not quietly omit them.
        specs.push_back({ static_cast<std::uint16_t>(EntrantId::BvhIndex), 0, "bvh-index" });
        specs.push_back({ static_cast<std::uint16_t>(EntrantId::TinyBvh), 0, "tinybvh" });
        specs.push_back({ static_cast<std::uint16_t>(EntrantId::Octree), 0, "octree" });
        specs.push_back({ static_cast<std::uint16_t>(EntrantId::UniformGrid), 0, "uniform-grid" });
        specs.push_back({ static_cast<std::uint16_t>(EntrantId::KdTree), 0, "kdtree" });
        specs.push_back({ static_cast<std::uint16_t>(EntrantId::RTree), 0, "rtree" });
        specs.push_back({ static_cast<std::uint16_t>(EntrantId::PcaOriented), 0, "pca-oriented" });
        specs.push_back({ static_cast<std::uint16_t>(EntrantId::NospOracle), 0, "nosp-oracle" });
        specs.push_back({ static_cast<std::uint16_t>(EntrantId::Quadtree), 0, "quadtree" });
        return specs;
    }();
    return table;
}

} // namespace

std::size_t CountedTreeMemoryBytes(const CountedTree& tree) noexcept {
    return tree.nodes.size() * sizeof(CountedNode) +
           tree.primIndices.size() * sizeof(std::uint32_t);
}

std::span<const BucketSlotSpec> PartitionerBucket::DefaultSpecs() {
    return std::span<const BucketSlotSpec>(DefaultSpecTable());
}

PartitionerBucket PartitionerBucket::Build(std::span<const Triangle> domainTris,
                                           std::span<const BucketSlotSpec> specs,
                                           const PartitionConfig& cfg) {
    PartitionerBucket bucket;

    ComputeTriangleBounds(domainTris, bucket.objectBoxes_);

    if (bucket.objectBoxes_.empty()) {
        bucket.domainBounds_.min = { 0.0f, 0.0f, 0.0f };
        bucket.domainBounds_.max = { 0.0f, 0.0f, 0.0f };
    } else {
        bucket.domainBounds_.min = bucket.objectBoxes_[0].min;
        bucket.domainBounds_.max = bucket.objectBoxes_[0].max;
        for (const BoundingBox& box : bucket.objectBoxes_) {
            bucket.domainBounds_.min = { std::min(bucket.domainBounds_.min.x, box.min.x),
                                         std::min(bucket.domainBounds_.min.y, box.min.y),
                                         std::min(bucket.domainBounds_.min.z, box.min.z) };
            bucket.domainBounds_.max = { std::max(bucket.domainBounds_.max.x, box.max.x),
                                         std::max(bucket.domainBounds_.max.y, box.max.y),
                                         std::max(bucket.domainBounds_.max.z, box.max.z) };
        }
    }

    ExportInputs inputs{};
    inputs.triangles = domainTris;
    inputs.objectBoxes = bucket.objectBoxes_;
    inputs.maxDepth = cfg.maxDepth;
    inputs.binCount = cfg.binCount;
    inputs.traversalCost = cfg.traversalCost;
    inputs.intersectionCost = cfg.intersectionCost;

    bucket.entries_.reserve(specs.size());

    for (const BucketSlotSpec& spec : specs) {
        BucketEntry entry{};
        entry.entrantId = spec.entrantId;
        entry.label = spec.label;

        CountedTree tree;
        inputs.bucketSize = (spec.bucketSize == 0) ? cfg.bucketSize : spec.bucketSize;
        inputs.maxDepth = (spec.maxDepth == 0) ? cfg.maxDepth : spec.maxDepth;

        const auto t0 = std::chrono::steady_clock::now();
        ExportResult result = BuildCountedEntrant(spec.entrantId, inputs, tree);
        const auto t1 = std::chrono::steady_clock::now();

        // A tree that exports but does not validate is worse than one that does
        // not export: it would produce real-looking numbers from a structure
        // nothing else can reproduce. Downgrade it and keep the validator's why.
        if (result.ok()) {
            std::string why;
            if (!ValidateCountedTree(tree, bucket.objectBoxes_.size(), &why)) {
                result.status = ExportStatus::Uncounted;
                result.reason = "exported tree failed validation: " + why;
            }
        }

        entry.status = result.status;
        entry.reason = result.reason;
        if (result.ok()) {
            // Assign the slot index this entry will occupy BEFORE the move, so
            // the table can be printed in spec order with slot numbers.
            entry.memoryBytes = CountedTreeMemoryBytes(tree);
            entry.buildMs = std::chrono::duration<double, std::milli>(t1 - t0).count();
            bucket.totalMemoryBytes_ += entry.memoryBytes;
            if (tree.nodes.size() > bucket.maxNodeCount_) bucket.maxNodeCount_ = tree.nodes.size();
            for (const CountedNode& node : tree.nodes) {
                if (node.childCount > bucket.maxChildCount_) {
                    bucket.maxChildCount_ = node.childCount;
                }
            }
            bucket.slotEntrants_.push_back(spec.entrantId);
            bucket.slotLabels_.push_back(spec.label);
            bucket.trees_.push_back(std::move(tree));
        }
        bucket.entries_.push_back(std::move(entry));
    }

    return bucket;
}

} // namespace nosp::spatial

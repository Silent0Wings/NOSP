#pragma once

// RefittingPCAIndex: OBVH mode for the PCA partitioner (backlog `obvh-mode-hardening`).
//
// PCAOrientedIndex rebuilds its whole tree on every Update. This wrapper keeps that tree's
// partition and only refits boxes when an object moves, walking from its leaf to the root.
// The total leaf volume is tracked against its value at the last PCA build; when it grows
// past the tolerance (default 20 %), the PCA build runs again and the tracking restarts.
//
// "Volume inflation" is not defined further by the backlog. Here it is the sum of leaf box
// volumes over that sum at the last build. Leaf boxes are what a query's exact tests are
// gated by, and internal boxes grow with them.
//
// Visible sets never depend on the tolerance: every box stays conservative, and leaves test
// each object exactly, so a query equals BruteForceIndex's at any inflation. The tolerance
// only trades query work against rebuilds.
//
// Allocation: Update without a rebuild and Query allocate nothing. Build sizes every table.
// A triggered rebuild goes through PCAOrientedIndex::Build and then copies its tree into
// tables already at capacity for this object set; the test states what it measures there.
//
// Header-only and outside nosp_core's sources, so adding it relinks no recorded binary.

#include "nosp/spatial/PCAOrientedIndex.hpp"
#include "nosp/spatial/SpatialIndex.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <span>
#include <vector>

namespace nosp::spatial {

class RefittingPCAIndex final : public SpatialIndex {
public:
    static constexpr double kDefaultInflationTolerance = 0.20;

    struct RefitStats {
        std::size_t updates = 0;   ///< Update calls on a valid id, since Build
        std::size_t refits = 0;    ///< of those, the ones answered by refitting alone
        std::size_t rebuilds = 0;  ///< PCA rebuilds triggered by the tolerance
    };

    explicit RefittingPCAIndex(const PartitionConfig& cfg = PartitionConfig{},
                               double inflationTolerance = kDefaultInflationTolerance)
        : inner_(cfg), tolerance_(inflationTolerance) {}

    void Build(std::span<const BoundingBox> objects) override {
        boxes_.assign(objects.begin(), objects.end());
        stats_ = RefitStats{};
        LoadFromInner();
    }

    void Update(std::size_t id, const BoundingBox& bounds) override {
        // Out-of-range ids are ignored, as in PCAOrientedIndex and BruteForceIndex.
        if (id >= boxes_.size()) return;
        boxes_[id] = bounds;
        ++stats_.updates;

        const std::uint32_t leaf = leafOfPrim_[id];
        Node& n = nodes_[leaf];
        leafVolume_ -= Volume(n.box);
        n.box = UnionOfLeaf(n);
        leafVolume_ += Volume(n.box);

        for (std::uint32_t at = parent_[leaf]; at != kNoNode; at = parent_[at]) {
            const std::uint32_t left = nodes_[at].childOrFirst;
            nodes_[at].box = Union(nodes_[left].box, nodes_[left + 1u].box);
        }

        if (WithinTolerance()) {
            ++stats_.refits;
        } else {
            ++stats_.rebuilds;
            LoadFromInner();
        }
    }

    void Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const override {
        visibleOutput.clear();
        if (nodes_.empty()) return;
        scratch_.clear();
        std::size_t top = 0u;
        stack_[top++] = 0u;
        while (top > 0u) {
            const Node& n = nodes_[stack_[--top]];
            if (!frustum.Intersects(n.box)) continue;
            if (n.count > 0u) {
                for (std::uint32_t i = 0; i < n.count; ++i) {
                    const std::uint32_t id = prims_[n.childOrFirst + i];
                    if (frustum.Intersects(boxes_[id])) scratch_.push_back(id);
                }
            } else {
                stack_[top++] = n.childOrFirst;
                stack_[top++] = n.childOrFirst + 1u;
            }
        }
        std::sort(scratch_.begin(), scratch_.end());
        visibleOutput.insert(visibleOutput.end(), scratch_.begin(), scratch_.end());
    }

    [[nodiscard]] std::size_t MemoryUsage() const override {
        return inner_.MemoryUsage() + boxes_.capacity() * sizeof(BoundingBox) + nodes_.capacity() * sizeof(Node) +
               prims_.capacity() * sizeof(std::uint32_t) + parent_.capacity() * sizeof(std::uint32_t) +
               leafOfPrim_.capacity() * sizeof(std::uint32_t) + stack_.capacity() * sizeof(std::uint32_t) +
               scratch_.capacity() * sizeof(std::size_t);
    }

    [[nodiscard]] const char* Name() const noexcept override {
        return "RefittingPCAIndex (PCA median split, box refit, rebuild past the volume tolerance)";
    }

    /// Leaf volume sum over its value at the last PCA build; 1 right after a build.
    [[nodiscard]] double Inflation() const noexcept {
        return baselineVolume_ > 0.0 ? leafVolume_ / baselineVolume_ : (leafVolume_ > 0.0 ? kInfinity : 1.0);
    }
    [[nodiscard]] const RefitStats& Stats() const noexcept { return stats_; }

    /// Tree introspection for tests, in the same layout as PCAOrientedIndex.
    using Node = PCAOrientedIndex::Node;
    [[nodiscard]] std::span<const Node> Nodes() const noexcept { return nodes_; }
    [[nodiscard]] std::span<const std::uint32_t> PrimIndices() const noexcept { return prims_; }

private:
    static constexpr std::uint32_t kNoNode = 0xFFFFFFFFu;
    static constexpr double kInfinity = std::numeric_limits<double>::infinity();

    [[nodiscard]] static double Volume(const BoundingBox& b) noexcept {
        const double dx = static_cast<double>(b.max.x) - static_cast<double>(b.min.x);
        const double dy = static_cast<double>(b.max.y) - static_cast<double>(b.min.y);
        const double dz = static_cast<double>(b.max.z) - static_cast<double>(b.min.z);
        return std::max(dx, 0.0) * std::max(dy, 0.0) * std::max(dz, 0.0);
    }

    [[nodiscard]] static BoundingBox Union(const BoundingBox& a, const BoundingBox& b) noexcept {
        return BoundingBox{ Vector3{ std::min(a.min.x, b.min.x), std::min(a.min.y, b.min.y), std::min(a.min.z, b.min.z) },
                            Vector3{ std::max(a.max.x, b.max.x), std::max(a.max.y, b.max.y), std::max(a.max.z, b.max.z) } };
    }

    [[nodiscard]] BoundingBox UnionOfLeaf(const Node& leaf) const noexcept {
        BoundingBox u = boxes_[prims_[leaf.childOrFirst]];
        for (std::uint32_t i = 1; i < leaf.count; ++i) u = Union(u, boxes_[prims_[leaf.childOrFirst + i]]);
        return u;
    }

    /// Written as a negated comparison, so a NaN volume counts as out of tolerance.
    [[nodiscard]] bool WithinTolerance() const noexcept {
        if (baselineVolume_ <= 0.0) return !(leafVolume_ > 0.0);
        return leafVolume_ <= baselineVolume_ * (1.0 + tolerance_);
    }

    void LoadFromInner() {
        inner_.Build(boxes_);
        const std::span<const Node> nodes = inner_.Nodes();
        const std::span<const std::uint32_t> prims = inner_.PrimIndices();
        nodes_.assign(nodes.begin(), nodes.end());
        prims_.assign(prims.begin(), prims.end());
        parent_.assign(nodes_.size(), kNoNode);
        leafOfPrim_.assign(boxes_.size(), kNoNode);
        // A traversal pushes two children per pop, so the stack never exceeds the node count.
        stack_.resize(nodes_.size() + 1u);
        scratch_.reserve(boxes_.size());
        leafVolume_ = 0.0;
        for (std::uint32_t i = 0; i < nodes_.size(); ++i) {
            const Node& n = nodes_[i];
            if (n.count > 0u) {
                leafVolume_ += Volume(n.box);
                for (std::uint32_t k = 0; k < n.count; ++k) leafOfPrim_[prims_[n.childOrFirst + k]] = i;
            } else {
                parent_[n.childOrFirst] = i;
                parent_[n.childOrFirst + 1u] = i;
            }
        }
        baselineVolume_ = leafVolume_;
    }

    PCAOrientedIndex inner_;
    double tolerance_;
    std::vector<BoundingBox> boxes_;
    std::vector<Node> nodes_;
    std::vector<std::uint32_t> prims_;
    std::vector<std::uint32_t> parent_;
    std::vector<std::uint32_t> leafOfPrim_;
    mutable std::vector<std::uint32_t> stack_;
    mutable std::vector<std::size_t> scratch_;
    double leafVolume_ = 0.0;
    double baselineVolume_ = 0.0;
    RefitStats stats_{};
};

} // namespace nosp::spatial

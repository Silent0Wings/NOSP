#pragma once

#include "nosp/spatial/SpatialIndex.hpp"
#include <functional>
#include <vector>
#include <cstddef>
#include <cstdint>

namespace nosp::spatial {

struct TinyBVHStats {
    std::size_t nodesVisited = 0;
    std::size_t leavesVisited = 0;
    std::size_t objectsTested = 0;
};

namespace detail {
struct TinyBVHState;
}

/// SpatialIndex adapter wrapping tinybvh (Jacco Bikker's binned-SAH BVH).
///
/// Features:
/// - jbikker/tinybvh 1.9.0 (vendored: external/tinybvh/VENDOR.md) BuildAABB binned SAH, compile-time
///   BVHBINS bins; the PartitionConfig bucket / bin values are accepted but not mapped.
/// - Iterative stack-based frustum query traversing node bounding volumes.
/// - Zero dynamic allocations in Query() hot paths via pre-allocated traversal scratch and stamps.
/// - Oracle parity with BruteForceIndex is asserted by CTest `tinybvh_index`.
class TinyBVHIndex final : public SpatialIndex {
public:
    TinyBVHIndex();
    explicit TinyBVHIndex(const PartitionConfig& cfg);
    ~TinyBVHIndex() override;

    void Build(std::span<const BoundingBox> objects) override;
    void Update(std::size_t id, const BoundingBox& bounds) override;
    void Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const override;
    [[nodiscard]] std::size_t MemoryUsage() const override;
    [[nodiscard]] const char* Name() const noexcept override;

    // Hierarchy inspection (Additive API for demo)
    [[nodiscard]] std::size_t MaxDepth() const;
    void ForEachNodeAtDepth(std::size_t depth, std::function<void(const BoundingBox&, bool isLeaf)> callback) const;
    
    // Telemetry from last Query()
    [[nodiscard]] TinyBVHStats LastQueryStats() const;

private:
    std::shared_ptr<detail::TinyBVHState> state_;
    std::size_t bucketSize_ = 8;
    std::size_t binCount_ = 16;

    /// Read-only node export (VendoredExporters.hpp, defined in TinyBVHIndex.cpp).
    friend ExportResult ExportTinyBvh(const TinyBVHIndex& index, CountedTree& out);
};

} // namespace nosp::spatial

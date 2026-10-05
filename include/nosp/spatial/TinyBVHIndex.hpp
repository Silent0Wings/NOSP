#pragma once

#include "nosp/spatial/SpatialIndex.hpp"
#include <memory>
#include <span>
#include <vector>
#include <cstddef>

namespace nosp::spatial {

namespace detail {
struct TinyBVHState;
}

/// SpatialIndex adapter wrapping tinybvh (Jacco Bikker's binned-SAH BVH).
///
/// Features:
/// - High-performance binned SAH construction with configurable bin counts and leaf limits.
/// - Iterative stack-based frustum query traversing node bounding volumes.
/// - Zero dynamic allocations in Query() hot paths via pre-allocated traversal scratch and stamps.
/// - 100% mathematical oracle parity with BruteForceIndex.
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

private:
    std::shared_ptr<detail::TinyBVHState> state_;
    std::size_t bucketSize_ = 8;
    std::size_t binCount_ = 16;
};

} // namespace nosp::spatial

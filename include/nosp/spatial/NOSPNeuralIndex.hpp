#pragma once

#include "nosp/Core.hpp"
#include "nosp/spatial/SpatialIndex.hpp"

#include <vector>
#include <cstdint>
#include <span>

namespace nosp::spatial {

/// Interface for view-dependent spatial acceleration structures whose
/// partitioning adapts dynamically to the camera viewpoint or neural predictions.
class IViewDependent {
public:
    virtual ~IViewDependent() = default;

    /// Update view camera pose
    virtual void SetView(const Camera3D& camera) = 0;

    /// Update active partitioning split plane directly
    virtual void SetSplit(const SpatialSplit& split) = 0;
};

/// Neural Optimal Spatial Partitioning (NOSP) View-Dependent Spatial Index.
///
/// Features:
/// - Implements both `SpatialIndex` and `IViewDependent`.
/// - Partitions scene geometry into view-adaptive dual sub-volumes ($V_L$ and $V_R$) along the optimal axis.
/// - Hierarchical frustum culling: rejects entire sub-volume with a single 6-plane AABB intersection test.
/// - Generation-stamp deduplication ensures zero heap allocations during `Query()`.
/// - 100% mathematical oracle parity with `BruteForceIndex`.
class NOSPNeuralIndex final : public SpatialIndex, public IViewDependent {
public:
    NOSPNeuralIndex();
    explicit NOSPNeuralIndex(const PartitionConfig& cfg);
    ~NOSPNeuralIndex() override = default;

    // SpatialIndex interface overrides
    void Build(std::span<const BoundingBox> objects) override;
    void Update(std::size_t id, const BoundingBox& bounds) override;
    void Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const override;
    [[nodiscard]] std::size_t MemoryUsage() const override;
    [[nodiscard]] const char* Name() const noexcept override;

    // IViewDependent interface overrides
    void SetView(const Camera3D& camera) override;
    void SetSplit(const SpatialSplit& split) override;

    // Telemetry and inspector queries
    [[nodiscard]] const SpatialSplit& GetActiveSplit() const noexcept { return split_; }
    [[nodiscard]] const BoundingBox& GetSceneBounds() const noexcept { return sceneBounds_; }
    [[nodiscard]] const BoundingBox& GetLeftBounds() const noexcept { return boundsLeft_; }
    [[nodiscard]] const BoundingBox& GetRightBounds() const noexcept { return boundsRight_; }
    [[nodiscard]] std::size_t GetLeftCount() const noexcept { return indicesLeft_.size(); }
    [[nodiscard]] std::size_t GetRightCount() const noexcept { return indicesRight_.size(); }
    [[nodiscard]] std::size_t GetTotalObjects() const noexcept { return boxes_.size(); }

private:
    void RecomputeSubVolumes();

    std::vector<BoundingBox> boxes_;
    BoundingBox sceneBounds_{};
    SpatialSplit split_{ 0, 0.5f };

    // Sub-volume hierarchical bounds and object index lists
    BoundingBox boundsLeft_{};
    BoundingBox boundsRight_{};
    std::vector<std::size_t> indicesLeft_;
    std::vector<std::size_t> indicesRight_;

    // Generation-stamp deduplication buffer for zero-alloc query
    mutable std::vector<std::uint32_t> stamps_;
    mutable std::uint32_t currentStamp_ = 1;
};

} // namespace nosp::spatial

#pragma once

#include "nosp/Core.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "nosp/spatial/ViewAlignedSplitter.hpp"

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
/// - Optional view-aligned depth mode (see below); OFF by default, so every
///   pre-existing behaviour is bit-identical unless a caller opts in.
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

    // Cost accounting. Repartition cost is the wall time of the most recent
    // SetView() call (the view-driven re-partition), in microseconds; 0 until
    // the first SetView(). It is written outside Query(), so it adds no clock
    // read to the query path. Query time is NOT recorded here: the caller
    // times Query() itself, so it stays separate from the repartition figure.
    // There is no learned inference step in this index yet (the split is
    // closed-form), so no inference field exists.
    [[nodiscard]] double GetLastRepartitionUs() const noexcept { return lastRepartitionUs_; }

    // --- View-aligned depth mode (view-aligned-depth-slicing) ----------------
    //
    // When enabled, the object set is additionally partitioned by the frozen
    // view-aligned splitter: a plane whose normal is -viewForward, placed at the
    // camera-relative distance `t` of ComputeViewDepthInterval(camera,
    // sceneBounds). Query() then culls the NEAR and FAR child sub-boxes
    // independently and submits the survivors NEAR-first.
    //
    // INVARIANT (the reason this mode is safe to switch on at runtime): the
    // returned visible candidate ID SET is exactly BruteForceIndex's for the
    // same frustum. View-depth partitioning changes traversal and submission
    // ORDER only -- never membership. The disabled path still sorts ascending,
    // so switching the mode off restores the historical sequence bit-for-bit.
    void SetViewDepthEnabled(bool enabled);
    [[nodiscard]] bool IsViewDepthEnabled() const noexcept { return viewDepthEnabled_; }

    /// Normalized depth slider for the split position. Clamped to
    /// [kMinViewDepthT, kMaxViewDepthT] by ClampViewDepthT, so non-finite input
    /// lands on the band midpoint instead of poisoning the plane. No effect
    /// while the mode is disabled (it is stored and applied on enable).
    void SetViewDepthT(float tDepth);
    /// Effective (clamped) slider value currently in use.
    [[nodiscard]] float GetViewDepthT() const noexcept { return viewDepthT_; }

    /// Camera-relative depth band the partition was built against. Degenerate
    /// (`interval.degenerate`) when no camera has been supplied yet or the scene
    /// has no depth extent; every object then stays on the NEAR side.
    [[nodiscard]] const ViewDepthInterval& GetViewDepthInterval() const noexcept { return viewInterval_; }
    /// Full partition result: side counts, child boxes, plane and split distance.
    [[nodiscard]] const ViewDepthPartitionResult& GetViewDepthPartition() const noexcept { return viewPartition_; }

    /// Tight NEAR/FAR child boxes the view-depth query culls against.
    [[nodiscard]] const BoundingBox& GetNearBounds() const noexcept { return boundsNear_; }
    [[nodiscard]] const BoundingBox& GetFarBounds() const noexcept { return boundsFar_; }
    [[nodiscard]] std::size_t GetNearCount() const noexcept { return viewPartition_.stats.leftCount; }
    [[nodiscard]] std::size_t GetFarCount() const noexcept { return viewPartition_.stats.rightCount; }
    /// Objects whose box the plane cut on the last recompute (each placed on
    /// its centre's side).
    [[nodiscard]] std::size_t GetStraddleCount() const noexcept { return straddleCount_; }

private:
    void RecomputeSubVolumes();
    /// Rebuild the view-depth permutation, split plane and child boxes from the
    /// stored camera, slider and scene bounds. Outside Query(), so the O(N)
    /// passes it performs are allowed to exceed the zero-allocation budget --
    /// but they still allocate nothing, which keeps the buffer set constant.
    void RecomputeViewDepth();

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

    // View-aligned depth scratch: `depthIndices_` is the [NEAR | FAR]
    // permutation of object ids, classified by each object's REAL box
    // (ClassifyViewDepthBox; a straddler goes to its centre's side, owner
    // decision 2026-10-15). It is sized in
    // Build() and only rewritten afterwards, so enabling the mode, sliding the
    // plane or moving the camera stays allocation-free and Query() inherits
    // that. (Until 2026-10-15 a second buffer held one degenerate "centre
    // proxy" triangle per object for the triangle partitioner, which put a
    // straddling box wholly on its centre's side.)
    bool viewDepthEnabled_ = false;
    float viewDepthT_ = 0.5f;
    Camera3D viewCamera_{};
    ViewDepthInterval viewInterval_{};
    ViewDepthPartitionResult viewPartition_{};
    std::vector<std::uint32_t> depthIndices_;
    std::size_t straddleCount_ = 0; ///< objects the plane cut on the last recompute
    BoundingBox boundsNear_{};
    BoundingBox boundsFar_{};

    double lastRepartitionUs_ = 0.0; ///< wall time of the last SetView(), microseconds
};

} // namespace nosp::spatial

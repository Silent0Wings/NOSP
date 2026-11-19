#pragma once

// oriented-bsp-builder Stage 2: the wiring between the neural side and
// OrientedBSPBuilder (plan_oriented_bsp_builder.md). Off by default: nothing here runs
// unless a caller creates one of these objects, so a controller or predictor that does
// not opt in behaves as it did.
//
//   ViewPredictorProposer   ViewParameterPredictor -> one proposal per node
//   OrientedBSPController   DynamicPartitionController's accepted axis split -> an
//                           oriented tree beside the controller's FlatBVH
//
// Scope decision (plan Q5 and the owner's Stage 1 answer): the predictor struct is not
// changed. The controller's split stays axis + offset, so its tree differs from the
// FlatBVH only in the builder used; orientation arrives through the proposer.

#include "nosp/neural/DynamicPartitionController.hpp"
#include "nosp/neural/ViewParameterPredictor.hpp"
#include "nosp/spatial/OrientedBSPBuilder.hpp"

#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>

namespace nosp::neural {

/// The builder's untrusted proposal for one predicted plane. Field by field: the
/// predictor's offset is already a fraction of the node's extent along the normal.
[[nodiscard]] nosp::spatial::OrientedSplitParams ToOrientedParams(const PredictedSplitPlane& plane) noexcept;

/// Asks a ViewParameterPredictor once per node, on that node's own primitives, for one
/// camera. Both the predictor and \p prims are borrowed and must outlive the build.
/// A predictor that throws makes that node a Stop leaf; the count is kept in
/// FailedPredictions(). Reserve(n) makes Propose allocation-free for up to n primitives.
class ViewPredictorProposer final : public nosp::spatial::OrientedSplitProposer {
public:
    ViewPredictorProposer(const ViewParameterPredictor& predictor, const Camera3D& camera,
                          std::span<const BoundingBox> prims);

    void Reserve(std::size_t primitiveCount) { scratch_.reserve(primitiveCount); }

    [[nodiscard]] nosp::spatial::OrientedSplitParams Propose(std::uint32_t nodeId,
                                                             std::span<const std::uint32_t> primIds,
                                                             const BoundingBox& nodeBox) noexcept override;

    [[nodiscard]] std::uint64_t FailedPredictions() const noexcept { return failedPredictions_; }

private:
    const ViewParameterPredictor& predictor_;
    Camera3D camera_;
    std::span<const BoundingBox> prims_;
    std::vector<BoundingBox> scratch_;
    std::uint64_t failedPredictions_ = 0;
};

/// Builds an OrientedBSPBuilder tree over the triangles' AABBs each time the controller
/// accepts a neural split: the split decides the root, the median below it. Attach with
/// DynamicPartitionController::SetAcceptedSplitSink; the controller's own tree and stats
/// do not change. Reserve(n) makes OnAcceptedSplit allocation-free for up to n triangles.
class OrientedBSPController final : public AcceptedSplitSink {
public:
    OrientedBSPController() = default;
    explicit OrientedBSPController(const nosp::spatial::OrientedBuildLimits& limits);

    void Reserve(std::size_t triangleCount);

    void OnAcceptedSplit(std::span<const nosp::spatial::Triangle> triangles, int axis,
                         float offset) noexcept override;

    /// The tree of the last accepted split. Serves SpatialIndex::Query over triangle ids.
    [[nodiscard]] const nosp::spatial::OrientedBSPBuilder& Tree() const noexcept { return builder_; }
    [[nodiscard]] std::uint64_t BuildCount() const noexcept { return buildCount_; }
    /// Builds lost to an exception (memory only); Tree() still holds the previous one.
    [[nodiscard]] std::uint64_t FailedBuildCount() const noexcept { return failedBuildCount_; }

private:
    nosp::spatial::OrientedBSPBuilder builder_;
    std::vector<BoundingBox> boxes_;
    std::uint64_t buildCount_ = 0;
    std::uint64_t failedBuildCount_ = 0;
};

} // namespace nosp::neural

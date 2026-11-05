// oriented-bsp-builder Stage 2 wiring (the header carries the scope decision).

#include "nosp/neural/OrientedBSPWiring.hpp"

#include <algorithm>
#include <array>
#include <exception>
#include <limits>

namespace nosp::neural {

using nosp::spatial::OrientedBuildLimits;
using nosp::spatial::OrientedBuildMode;
using nosp::spatial::OrientedSplitParams;
using nosp::spatial::Triangle;

nosp::spatial::OrientedSplitParams ToOrientedParams(const PredictedSplitPlane& plane) noexcept {
    OrientedSplitParams params;
    params.normal = plane.normal;
    params.offset = plane.offset;
    params.splitProbability = plane.splitProbability;
    return params;
}

ViewPredictorProposer::ViewPredictorProposer(const ViewParameterPredictor& predictor, const Camera3D& camera,
                                             std::span<const BoundingBox> prims)
    : predictor_(predictor), camera_(camera), prims_(prims) {}

OrientedSplitParams ViewPredictorProposer::Propose(std::uint32_t nodeId, std::span<const std::uint32_t> primIds,
                                                   const BoundingBox& nodeBox) noexcept {
    (void)nodeId;
    (void)nodeBox;
    try {
        scratch_.clear();
        for (const std::uint32_t id : primIds) scratch_.push_back(prims_[id]);
        return ToOrientedParams(predictor_.Predict(camera_, scratch_));
    } catch (const std::exception&) {
        ++failedPredictions_;
    } catch (...) {
        ++failedPredictions_;
    }
    OrientedSplitParams stop; // p_split NaN sanitizes to 0: the node becomes a Stop leaf
    stop.splitProbability = std::numeric_limits<float>::quiet_NaN();
    return stop;
}

OrientedBSPController::OrientedBSPController(const OrientedBuildLimits& limits) : builder_(limits) {}

void OrientedBSPController::Reserve(std::size_t triangleCount) {
    boxes_.reserve(triangleCount);
    builder_.Reserve(triangleCount);
}

void OrientedBSPController::OnAcceptedSplit(std::span<const Triangle> triangles, int axis, float offset) noexcept {
    try {
        boxes_.clear();
        for (const Triangle& t : triangles) {
            BoundingBox box{ t.v0, t.v0 };
            for (const Vector3& v : { t.v1, t.v2 }) {
                box.min = { std::min(box.min.x, v.x), std::min(box.min.y, v.y), std::min(box.min.z, v.z) };
                box.max = { std::max(box.max.x, v.x), std::max(box.max.y, v.y), std::max(box.max.z, v.z) };
            }
            boxes_.push_back(box);
        }
        OrientedSplitParams root;
        root.normal = Vector3{ axis == 0 ? 1.0f : 0.0f, axis == 1 ? 1.0f : 0.0f, axis == 2 ? 1.0f : 0.0f };
        root.offset = offset;
        root.splitProbability = 1.0f;
        const std::array<OrientedSplitParams, 1> params{ root };
        (void)builder_.Build(boxes_, params, OrientedBuildMode::Obvh);
        ++buildCount_;
    } catch (const std::exception&) {
        ++failedBuildCount_;
    } catch (...) {
        ++failedBuildCount_;
    }
}

} // namespace nosp::neural

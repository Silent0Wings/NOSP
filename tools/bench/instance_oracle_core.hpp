#pragma once

// Instance-culling oracle headroom from a .nospinst label set (backlog
// `oracle-predictor-and-benchmark`). Shared by nosp_instance_oracle_bench and its test.
//
// "Self" prices each pose's own argmin, the ceiling. "Held-out" labels only the even
// poses and answers each odd pose through OracleSplitPredictor, which picks the nearest
// labelled pose's argmin, so it is what a lookup could really reach between its poses.
// Costs are the labeler's own counts (AABB tests + returned instances).

#include "nosp/neural/PoseTensorEncoder.hpp"
#include "nosp/spatial/InstanceCullingLabeler.hpp"
#include "nosp/spatial/OracleSplitPredictor.hpp"

#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <vector>

namespace nosp::bench {

struct HeadroomRow {
    std::size_t poses = 0u;
    double oracleSelf = 0.0;     ///< mean cost, own argmin
    double oracleHeldOut = 0.0;  ///< mean cost on the odd poses, answered from the even ones
    double dominantOnOdd = 0.0;  ///< mean dominant-axis cost on those same odd poses
    double dominant = 0.0;       ///< mean dominant-axis cost
    std::size_t oddPoses = 0u;
    std::size_t axisDisagreements = 0u;

    [[nodiscard]] double SelfHeadroomPct() const noexcept {
        return dominant > 0.0 ? 100.0 * (dominant - oracleSelf) / dominant : 0.0;
    }
    [[nodiscard]] double HeldOutHeadroomPct() const noexcept {
        return dominantOnOdd > 0.0 ? 100.0 * (dominantOnOdd - oracleHeldOut) / dominantOnOdd : 0.0;
    }
};

/// The dominant-axis baseline: largest |view component|, ties to Y then Z, offset 0.5.
[[nodiscard]] inline int DominantAxisOf(const Camera3D& camera) noexcept {
    const float fx = std::fabs(camera.target.x - camera.position.x);
    const float fy = std::fabs(camera.target.y - camera.position.y);
    const float fz = std::fabs(camera.target.z - camera.position.z);
    if (fy >= fx && fy >= fz) return 1;
    if (fz >= fx && fz >= fy) return 2;
    return 0;
}

[[nodiscard]] inline HeadroomRow ComputeHeadroom(const spatial::InstanceLabelSet& labels) {
    HeadroomRow row;
    row.poses = labels.poses.size();
    if (labels.poses.empty()) return row;

    auto even = std::make_shared<spatial::InstanceLabelSet>();
    even->sceneFingerprint = labels.sceneFingerprint;
    even->instanceCount = labels.instanceCount;
    even->sphere = labels.sphere;
    even->frustum = labels.frustum;
    for (std::size_t i = 0; i < labels.poses.size(); i += 2u) even->poses.push_back(labels.poses[i]);
    spatial::OracleSplitPredictor predictor(even);

    std::array<float, neural::PoseTensorEncoder::kBaseFeatureDim> features{};
    double selfSum = 0.0;
    double domSum = 0.0;
    double heldSum = 0.0;
    double domOddSum = 0.0;
    for (std::size_t i = 0; i < labels.poses.size(); ++i) {
        const spatial::PoseLabel& p = labels.poses[i];
        const std::size_t best = spatial::ArgminCandidate(p);
        const int domAxis = DominantAxisOf(p.pose);
        const double dom = static_cast<double>(
            spatial::CandidateCost(p, spatial::CandidateIndex(domAxis, nosp::kSplitOffsetSteps / 2)));
        selfSum += static_cast<double>(spatial::CandidateCost(p, best));
        domSum += dom;
        if (spatial::CandidateAxis(best) != domAxis) ++row.axisDisagreements;

        if ((i % 2u) == 1u) {
            neural::PoseTensorEncoder::Encode(p.pose, labels.sphere, features, false);
            neural::SplitPrediction out;
            if (!predictor.Predict(features, out)) continue;
            const auto step = static_cast<std::uint32_t>(std::lround(out.offset * static_cast<float>(nosp::kSplitOffsetSteps)));
            heldSum += static_cast<double>(spatial::CandidateCost(p, spatial::CandidateIndex(out.axis, step)));
            domOddSum += dom;
            ++row.oddPoses;
        }
    }
    const double n = static_cast<double>(labels.poses.size());
    row.oracleSelf = selfSum / n;
    row.dominant = domSum / n;
    if (row.oddPoses > 0u) {
        row.oracleHeldOut = heldSum / static_cast<double>(row.oddPoses);
        row.dominantOnOdd = domOddSum / static_cast<double>(row.oddPoses);
    }
    return row;
}

} // namespace nosp::bench

#pragma once

// Outcome-space k-medoids prototypes (onion-kmedoids-prototype-solver,
// plan_onion_kmedoids_prototype_solver.md section 3, playground idea 36, a variant of idea 32).
//
// Anchors are clustered on their MEASURED cost vectors with spatial::KMedoids. The
// dissimilarity reads how much anchor s loses by using the plane of anchor i:
//   d(i, s) = 1 - clamp(rho_s(winner_i), 0, 1),  rho = neural::EffectiveRetention
// It is not symmetric, and KMedoids takes it as "candidate i serving item s".
//
// A runtime query has a pose and no cost vector, and one cluster can be scattered across
// pose space. So each cluster is split into pose-connected components (a and b of one
// cluster are connected when either is among the other's graphNeighbours nearest poses,
// over all anchors), and each component gives one prototype: the member with the lowest
// total loss over that component (ties: lowest anchor).

#include "nosp/neural/KnnConfidenceGate.hpp"
#include "nosp/neural/PoseKnnIndex.hpp"

#include <array>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::onionkm {

using Costs = std::array<float, neural::kKnnGateCandidates>;

inline constexpr std::uint32_t kNoCluster = 0xFFFFFFFFu;

struct ClusterConfig {
    std::uint32_t clusters = 16;         ///< K of the k-medoids step
    std::uint32_t graphNeighbours = 8;   ///< Pose neighbours per anchor in the connectivity graph
    float epsilonFlat = 0.005f;
    float retention = 0.97f;
};

struct PrototypePick {
    std::uint32_t anchor = 0;         ///< Index into the input spans
    std::uint32_t cluster = 0;        ///< Position of the k-medoids cluster
    std::uint32_t componentSize = 0;  ///< Anchors the prototype stands for
};

struct ClusterResult {
    std::vector<PrototypePick> prototypes;  ///< Ascending anchor
    std::vector<std::uint32_t> clusterOf;   ///< Per input anchor; kNoCluster when excluded
    std::uint32_t excludedNoPlane = 0;      ///< Anchors without a valid plane
    std::uint32_t clustersUsed = 0;         ///< Clusters with at least one member
    double pamCost = 0.0;                   ///< Summed loss to the nearest k-medoid
};

/// N x N dissimilarity d[i * N + s] (see the file comment). The diagonal is 0. A candidate
/// without a valid plane serves nobody (loss 1 off the diagonal).
[[nodiscard]] std::vector<double> BuildServingLoss(std::span<const Costs> costs, std::span<const float> sah,
                                                   float epsilonFlat, float retention);

/// Deterministic. Returns false with `err` set on a size mismatch, clusters == 0,
/// graphNeighbours == 0, or more clusters than anchors with a valid plane.
[[nodiscard]] bool ClusterOutcomes(std::span<const neural::PoseKey> keys, std::span<const Costs> costs,
                                   std::span<const float> sah, const ClusterConfig& cfg, ClusterResult& out,
                                   std::string& err);

} // namespace nosp::onionkm

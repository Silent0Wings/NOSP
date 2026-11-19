#pragma once
// k-means Bucket Gate (idea 35), Stage 1 Item 3: deterministic Lloyd with k-means++ seeding.
//
// Seeding : first centre = rows[rng() % n]; each next centre by D^2 sampling. Raw mt19937_64 words are mapped to
//           U[0,1) as (w >> 11) * 2^-53; std:: distributions are never used (they are not portable).
// Lloyd   : assign (ties -> lowest centroid id), recompute means, stop when no assignment changes or at maxIterations.
// Empty   : an empty cluster is re-seeded with the row farthest from its centroid (ties -> lowest row index).
// Restarts: seeds seed + r for r in 0..restarts-1; lowest inertia wins, ties -> lowest r.
#include "nosp/kbg/GateFeatures.hpp"

#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::kbg {

struct KMeansConfig {
    std::uint32_t k = 8;
    std::uint32_t restarts = 8;
    std::uint32_t maxIterations = 100;
    std::uint64_t seed = 35;
};

struct KMeansResult {
    std::vector<GateFeatures> centroids;     // size k
    std::vector<std::uint32_t> assignment;   // size rows.size()
    std::vector<double> memberDistance;      // size rows.size(): Euclidean distance to the assigned centroid
    double inertia = 0;                      // sum of squared distances
    std::uint32_t iterations = 0;            // Lloyd iterations of the winning restart
    std::uint32_t bestRestart = 0;
};

/// False + err when rows is empty, k == 0, k > rows.size() or restarts == 0.
[[nodiscard]] bool FitKMeans(std::span<const GateFeatures> rows, const KMeansConfig& cfg, KMeansResult& out,
                             std::string& err);

/// Brute force over the centroids; ties -> lowest id. `dist` is the Euclidean distance. No allocation.
/// Precondition: centroids is non-empty.
[[nodiscard]] std::uint32_t NearestCentroid(std::span<const GateFeatures> centroids, const GateFeatures& x,
                                            double& dist) noexcept;

} // namespace nosp::kbg

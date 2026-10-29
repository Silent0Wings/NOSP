#pragma once

// OccClusterBuckets - per-direction presorted 64-triangle clusters, so the near
// set M+ of a depth cut is ONE contiguous prefix range with no per-frame index
// rebuild. Contract owner: plan_occlusion_aware_near_far_split.md Stage 3 /
// Phase III, item `occ-cluster-buckets`.
//
// BUILD (load time, allocates):
//   1. kBinLevel = 2 icosphere -> 162 unit directions (nosp::math::
//      IcosphereFullSphere, the same grid as the U2b envelope bins).
//   2. For every bin b with direction w_b, the clusters are stably sorted by
//      proj_b(c) = dot(w_b, cluster centroid) ascending (ties -> smaller cluster
//      index). Order(b) is the cluster ids in that order, Depth(b) the sorted
//      proj values. Memory: 162 * nClusters * 8 bytes (+ a triangle prefix sum).
//
// RUNTIME (zero allocation, noexcept):
//   BinOf(dir)   the bin with the largest dot(w_b, dir); ties -> lowest index.
//   Near(fwd, eye, d)  for the view forward axis and an eye-relative depth cut
//        d (near iff depth <= d, the ExactDepthCut convention d = -tau), the
//        bin depth is proj_b(c) - dot(w_b, eye), so near = {proj_b <= d +
//        dot(w_b, eye)}: a binary search gives count k and the near set is
//        Order(b)[0, k) -- a prefix of the bin's draw order.
//
// APPROXIMATION (what OccBucketFidelityCheck measures): (a) the view forward is
// snapped to the nearest of 162 bins; (b) the cut is taken on the cluster
// centroid, not per triangle. Neither can produce a wrong picture -- the far set
// is the complement -- but S / P of the cluster cut differ from the exact
// per-triangle cut.

#include "nosp/Core.hpp"
#include "nosp/spatial/NearFarSplitScore.hpp"
#include "nosp/spatial/OcclusionSplitOracle.hpp"
#include "nosp/spatial/TriangleClusterSet.hpp"
#include "nosp/spatial/ViewpointMetricProfiler.hpp" // ViewFrame

#include <cstdint>
#include <span>
#include <vector>

namespace nosp::spatial {

struct OccBucketRange {
    std::uint32_t bin = 0;
    std::uint32_t first = 0; ///< always 0: near is a prefix of Order(bin)
    std::uint32_t count = 0; ///< number of near clusters
};

class OccClusterBuckets {
public:
    static constexpr std::uint32_t kBinLevel = 2;
    static constexpr std::uint32_t kBinCount = 162;

    /// Load-time build. Throws std::invalid_argument on an empty cluster set.
    [[nodiscard]] static OccClusterBuckets Build(const TriangleClusterSet& clusters);

    [[nodiscard]] std::uint32_t BinCount() const noexcept { return kBinCount; }
    [[nodiscard]] std::uint32_t ClusterCount() const noexcept { return clusterCount_; }
    [[nodiscard]] Vector3 BinDirection(std::uint32_t bin) const noexcept { return dirs_[bin]; }

    /// Cluster ids of bin `bin`, ascending view depth (nearest first).
    [[nodiscard]] std::span<const std::uint32_t> Order(std::uint32_t bin) const noexcept {
        return { order_.data() + std::size_t(bin) * clusterCount_, clusterCount_ };
    }
    /// proj_b of the clusters of Order(bin) (ascending).
    [[nodiscard]] std::span<const float> Depth(std::uint32_t bin) const noexcept {
        return { depth_.data() + std::size_t(bin) * clusterCount_, clusterCount_ };
    }

    [[nodiscard]] std::uint32_t BinOf(Vector3 direction) const noexcept;

    /// Near prefix for the eye-relative depth cut `depthCut` (near iff depth <= cut).
    [[nodiscard]] OccBucketRange Near(Vector3 forward, Vector3 eye, float depthCut) const noexcept;

    /// Near prefix of an explicit bin with the cut already in proj_b units.
    [[nodiscard]] OccBucketRange NearInBin(std::uint32_t bin, float projCut) const noexcept;

    /// Triangles covered by the first `count` clusters of bin `bin`.
    [[nodiscard]] std::uint32_t NearTriangleCount(std::uint32_t bin, std::uint32_t count) const noexcept {
        return triPrefix_[std::size_t(bin) * (clusterCount_ + 1) + count];
    }

private:
    std::vector<Vector3> dirs_;
    std::vector<std::uint32_t> order_;     ///< kBinCount x clusterCount
    std::vector<float> depth_;             ///< kBinCount x clusterCount
    std::vector<std::uint32_t> triPrefix_; ///< kBinCount x (clusterCount + 1)
    std::uint32_t clusterCount_ = 0;
};

/// Caller-owned scratch for Compare(); sizes: keys/sort/triNear = triangle count,
/// clusterNear = cluster count.
struct OccBucketFidelityScratch {
    std::span<float> keys;
    std::span<std::uint32_t> sort;
    std::span<std::uint8_t> triNear;
    std::span<std::uint8_t> clusterNear;
};

/// Cluster prefix vs the exact per-triangle depth cut, one view.
struct OccBucketFidelity {
    KeyCut exact{};                   ///< ExactDepthCut at the budget
    OccBucketRange atExactCut{};      ///< bucket prefix at the exact cut's depth
    NearFarScore clusterAtExactCut{}; ///< scored at that same depth
    OccBucketRange atBudget{};        ///< smallest prefix with P <= B
    NearFarScore clusterAtBudget{};
    float dSAtExactCut = 0.0f;        ///< S_cluster - S_exact
    float dPAtExactCut = 0.0f;        ///< P_cluster - P_exact
    float dSAtBudget = 0.0f;
    float dPAtBudget = 0.0f;
    bool degenerate = false;          ///< exact cut degenerate (no covered pixel / empty T_FF)
};

class OccBucketFidelityCheck {
public:
    /// stats are the per-TRIANGLE view stats (NearFarSplitScore::Gather). Zero
    /// allocation: all work is in `scratch`.
    [[nodiscard]] static OccBucketFidelity Compare(const OccClusterBuckets& buckets,
                                                   const TriangleClusterSet& clusters,
                                                   std::span<const TriangleViewStats> stats,
                                                   const ViewFrame& frame, float pixelBudget,
                                                   const OccBucketFidelityScratch& scratch) noexcept;
};

} // namespace nosp::spatial

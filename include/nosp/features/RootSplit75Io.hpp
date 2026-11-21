// Winner 75's inputs, its kNN pick and its 153 root-split trees, read only (batch 2, owner 2026-11-21). Shared by the
// feature of 75 (and 81, its timed walk). Nothing here draws; the feature file does the rays and the panel.
//
// The winner (winning_ideas/75_root_split_bvh_index/cpp/src/nosp_x75_root_bvh.cpp, and its flow scripts/run_flow.py
// and scripts/root_core.py) joins, for each of 153 axis planes, two bvh-index subtrees under one root. Per view a
// fair kNN lookup (playground/76_fair_knn_lookup/scripts/knn_core.py, fit_predict) picks one plane from the costs
// of the other views; a rejected plane costs the plain bvh-index tree. The bunny's tuned setting is k = 1,
// beta = 0.5, lam = 0.5 (75's score file, playground/_output/75_root_split_bvh_index/full/03_score/scores.json).
//
// Inputs (repo-relative, read only; a missing or wrong input is an error, never a stand-in):
//   playground/_output/72_baseline_panel/full/02_measure/bunny/poses.csv       idea 72's 1440 poses: keys and cameras
//   playground/_output/72_baseline_panel/full/02_measure/bunny/costs.npz       dataset_sah: default SAH counted cost per view
//   winning_ideas/_output/75_root_split_bvh_index/full/02_measure/bunny/x75_costs.bin   1440 x 153 joined costs (NaN = rejected)
//   winning_ideas/_output/75_root_split_bvh_index/full/02_measure/bunny/x75_plain.csv   plain bvh-index counted cost per view
//   playground/_output/80_root_bvh_retime/full/02_picks/bunny/picks.npz        the 216 held-out views (cap) and the picks
//                                                                             recorded by idea 80 (the reference)
// View v = shell * 240 + direction (shell 0..5). The path is the 216 held-out views (cap_holdout), in view order; the
// fit rows are the other 1224 views, as the winner's kNN uses them (training views only).
#pragma once

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/spatial/CountedTree.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include "raylib.h"

#include <cstddef>
#include <cstdint>
#include <functional>
#include <span>
#include <string>
#include <vector>

namespace nosp::features::root75 {

inline constexpr std::size_t kPlanes = 153;      ///< AxisFamily(50): 3 * (50 + 1)
inline constexpr std::size_t kViews = 1440;      ///< 240 directions x 6 shells
inline constexpr std::uint32_t kRays = 64;       ///< 64 x 64 rays per view (the winner's jitter 0)
inline constexpr std::size_t kBucket = 4;        ///< bucket size of every tree (the winner's --bucket 4)
inline constexpr std::size_t kBins = 16;         ///< binned-SAH bins (--bins 16)
inline constexpr std::size_t kMaxDepth = 48;     ///< the exporter's depth for the SAH and bvh-index trees
inline constexpr float kCt = 1.0f;               ///< traversal weight (--ct 1.0)
inline constexpr float kCi = 1.2f;               ///< intersection weight (--ci 1.2)
inline constexpr double kBeta = 0.5;             ///< kNN key weight of the log radius (bunny's tuned beta)
inline constexpr double kLambda = 0.5;           ///< kNN shrinkage towards the pooled constant (bunny's tuned lam)

/// The winner's inputs for the bunny, as the feature reads them.
struct Inputs {
    std::vector<camera::OrbitPose> poses;   ///< kViews, view order (cameras for the rays)
    std::vector<double> keyDirection;       ///< kViews x 3: unit(eye - target)
    std::vector<double> keyLogRadius;       ///< kViews: log(radius) - log(radius of the same direction on shell 2)
    std::vector<double> sah;                ///< kViews: default SAH counted cost (dataset_sah)
    std::vector<double> plain;              ///< kViews: plain bvh-index counted cost (x75_plain.csv)
    std::vector<double> costs;              ///< kViews x kPlanes, NaN where the plane is rejected
    std::vector<std::uint32_t> path;        ///< the 216 held-out views, view order (idea 80's cap)
    std::vector<std::uint32_t> fit;         ///< the other views, ascending (the kNN's fit rows)
    std::vector<std::int32_t> recordedPicks; ///< idea 80's pick for each path view (the reference)
};

/// Read every input above. False with \p error on the first missing or inconsistent file.
[[nodiscard]] bool LoadInputs(Inputs& out, std::string& error);

/// The kNN pick of idea 76's fit_predict with k = 1 (the bunny's setting), priced as the winner prices it: a rejected
/// plane costs the plain bvh-index tree. Built once from the fit rows; Pick reads no held-out cost.
class Picker {
public:
    /// Precompute the fit rows' keys, ratios and pooled constants.
    void Build(const Inputs& in);
    /// The plane (0 .. kPlanes-1) picked for a view with key (direction, log radius). Ties go to the lowest index.
    [[nodiscard]] std::uint32_t Pick(const double direction[3], double logRadius) const;
    /// Bytes this picker keeps (its fit rows, ratios and constants).
    [[nodiscard]] std::size_t Bytes() const noexcept;

private:
    std::vector<double> fitDir_;     ///< fit rows x 3
    std::vector<double> fitLogR_;    ///< fit rows
    std::vector<double> ratio_;      ///< fit rows x kPlanes: priced cost / SAH
    std::vector<double> constant_;   ///< kPlanes: pooled priced cost / pooled SAH over the fit rows
};

/// The trees of the winner: one per plane (empty where rejected), the plain bvh-index tree, and the default SAH tree.
struct Trees {
    std::vector<spatial::CountedTree> planes; ///< kPlanes; a rejected plane has no tree
    std::vector<std::uint8_t> rejected;       ///< kPlanes: 1 = rejected (no tree)
    spatial::CountedTree plain;
    spatial::CountedTree sah;
    double buildSeconds = 0.0;                ///< wall time of all of them (CPU, steady clock)
    std::size_t bytes = 0;                    ///< node and index bytes of every tree
};

/// Build the 153 joined trees, the plain tree and the default SAH tree of \p tris (the winner's build, bucket 4).
/// \p progress(done, total) is called per plane. False with \p error if a tree fails its own validation.
[[nodiscard]] bool BuildTrees(std::span<const spatial::Triangle> tris, Trees& out, std::string& error,
                              const std::function<void(std::size_t, std::size_t)>& progress);

/// Counted composite cost of a set of rays on a tree: sum of Ct * boxTests + Ci * triTests (TraverseCountedTree<true>).
[[nodiscard]] double CountedCost(const spatial::CountedTree& tree, std::span<const spatial::Triangle> tris,
                                 std::span<const Ray> rays, spatial::CountedScratch& scratch);

} // namespace nosp::features::root75

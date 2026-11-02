#pragma once
// k-means Bucket Gate (idea 35), Stage 1 Item 5: leave-one-base-out calibration of the gate.
//
// For each (k, thresholds) setting and each held base: fit scaler + k-means + labels on the other bases, apply the gate
// to the held base's rows, and measure regret on skipped rows (T0: staticRay / winnerRay - 1, T1: ray(c) / winnerRay - 1).
// T2 rows contribute no regret: a Model D cost is not measured for every row, and the model has seen these rows.
// Clusterings depend only on (fold, k), so they are computed once and reused across thresholds.
// Feasible: pooled regret (ratio of sums over skipped rows, all folds) <= pooledRegretMax and every fold's regret
// <= worstFoldRegretMax. A fold with no skipped row has regret 0.
// Chosen: highest skip rate among feasible rows; ties -> smaller k, then lower staticGainMax, then lower paramRegretMax,
// then lower radiusQuantile.
#include "nosp/kbg/ClusterLabels.hpp"
#include "nosp/kbg/KMeans.hpp"
#include "nosp/kbg/KbgFile.hpp"

#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::kbg {

struct CalibrationGrid {
    std::vector<std::uint32_t> k;
    std::vector<double> staticGainMax, paramRegretMax, radiusQuantile;
};

struct CalibrationConstraint {
    double pooledRegretMax = 0.0075;
    double worstFoldRegretMax = 0.01;
};

struct CalibrationRow {
    std::uint32_t k = 0;
    GateThresholds th{};
    double skipRate = 0, pooledRegret = 0, worstFoldRegret = 0;
    std::uint32_t t0 = 0, t1 = 0, t2 = 0;
    bool feasible = false;
};

struct CalibrationResult {
    std::vector<CalibrationRow> rows;   // fixed grid order: k, staticGainMax, paramRegretMax, radiusQuantile
    bool anyFeasible = false;
    CalibrationRow chosen{};            // only meaningful when anyFeasible
};

/// Drops "@E" rows and returns pointers into `ds`. False + err when any row's id is S08, S09 or S10 (with or without
/// "@E"), or when a remaining id has no valid base. No fit may ever see a held-out scene.
[[nodiscard]] bool SelectTrainRows(const dsb::DsbDataset& ds, std::vector<const dsb::DsbRow*>& out, std::string& err);

/// Output is identical at any thread count. `minRows` / `minBases` of every row's thresholds come from `baseThresholds`.
/// False + err with fewer than 2 distinct bases or an empty grid dimension. A setting whose k exceeds a fold's row
/// count is recorded as infeasible, not an error.
[[nodiscard]] bool Calibrate(std::span<const dsb::DsbRow* const> rows, const CalibrationGrid& grid,
                             const CalibrationConstraint& constraint, const KMeansConfig& kmeansBase,
                             const GateThresholds& baseThresholds, unsigned threads, CalibrationResult& out,
                             std::string& err);

/// Final fit on all rows with k and th. Fills scaler, centroids and clusters of `out` (the hashes are the caller's).
/// forceAllRunModel sets every cluster to T2 (the nothing-feasible gate, which skips nothing).
[[nodiscard]] bool FitFinalGate(std::span<const dsb::DsbRow* const> rows, std::uint32_t k, const GateThresholds& th,
                                const KMeansConfig& kmeansBase, bool forceAllRunModel, KbgModel& out, std::string& err);

} // namespace nosp::kbg

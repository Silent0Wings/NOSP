#pragma once

// HeadroomAuditStats -- OPT-IN audit-side statistics layered on HeadroomAudit
// (backlog: multi-distance-orbit-sampling / group-by-radius-log-uniform-
// degeneracy, learnable-verdict-confidence-interval, agreement-metric-is-tie-
// sensitive, framing-fraction-per-shell; orbit-target-fov-roll-sweeps /
// stage2-core audit bullet; plan_orbit_target_fov_roll_sweeps.md §2.3-2.5).
//
// Separate header ON PURPOSE: HeadroomAudit.hpp is included by DepthPlaneAudit.hpp,
// i.e. by nosp_depthplane_datagen, so touching it would relink that tool. This
// header only ADDS declarations; the definitions live in HeadroomAudit.cpp (a TU
// of nosp_headroom_audit, its tests and nosp_eval only). Nothing here changes the
// behaviour or output of AuditHeadroom / GroupByRadius / the default CLI run.

#include "nosp/Core.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/HeadroomAudit.hpp"

#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {

// ---------------------------------------------------------------- grouping --

/// One group of records plus its key (mean radius for radius groupings).
struct RecordGroup {
    double key = 0.0;
    std::string label;
    std::vector<DatasetRecord> records;
};

/// Same partition GroupByRadius audits (sort by distance from \p center, chain
/// while r[k] <= r[k-1]*(1+relTol)), but returning the records. Group order and
/// membership are identical to GroupByRadius.
[[nodiscard]] std::vector<RecordGroup> PartitionByRadius(std::span<const DatasetRecord> records,
                                                         Vector3 center, double relTol = 1e-3);

/// `radius-decade`: bins by floor(log_base(r / rRef)) (default base 2, i.e. the
/// plan's floor(log2(r / r_auto)); pass base 10 for true decades). Fixes the
/// LogUniform degeneracy where the chaining rule merges a near-continuous ladder
/// into one group. A pure grouping function, not a learnability claim. Groups
/// ascend by bin; key = mean radius of the group; empty bins produce no group.
[[nodiscard]] std::vector<RecordGroup> PartitionByRadiusDecade(std::span<const DatasetRecord> records,
                                                               Vector3 center, double rRef = 1.0,
                                                               double base = 2.0);

/// AuditHeadroom over each group (config / sceneBounds as in GroupByRadius).
[[nodiscard]] std::vector<RadiusGroup> AuditGroups(const std::vector<RecordGroup>& groups,
                                                   const AuditConfig& config,
                                                   const BoundingBox* sceneBounds = nullptr);

// ------------------------------------------------------------ bootstrap CI --

struct BootstrapConfig {
    std::size_t samples = 2000;  ///< B
    std::uint64_t seed = 1337;
};

/// Bootstrap interval of the "oracle gain vs best constant cell" statistic, in
/// percent of C_SAH -- the SAME quantity AuditReport::oracleGainVsConstPct
/// reports and the verdict thresholds. Views are resampled with replacement and
/// the best constant cell is RE-SELECTED on every resample (cells finite on
/// every original view), so winner's-curse optimism is inside the interval.
struct GainCI {
    bool valid = false;         ///< false when no cell is finite on every view / no records
    double gainPct = 0.0;       ///< point estimate (== report.oracleGainVsConstPct)
    double ciLowPct = 0.0;      ///< 2.5th percentile of the resampled gains
    double ciHighPct = 0.0;     ///< 97.5th percentile
    std::size_t samples = 0;
    std::uint64_t seed = 0;
    bool learnableByCi = false; ///< ciLowPct >= minHeadroomPct (and oracle beats SAH point-wise)
};

[[nodiscard]] GainCI BootstrapGainCI(std::span<const DatasetRecord> records, const AuditConfig& config,
                                     const BootstrapConfig& boot = {});

// ---------------------------------------------------------- transfer regret --

/// rho_AB = mean_v[ C(cell*_A(v) | B, v) / C(cell*_B(v) | B, v) ] - 1, where
/// cell*_X(v) is view v's lowest-cost cell (lowest index on ties) in group X.
/// matrix[a * groups + b] = rho_AB (apply A's choice to B's view). Views are
/// paired by RANK of viewpointId inside each group (shell datasets: pose id =
/// shell*N + direction, so rank == direction). Groups of different size cannot
/// be paired: their entries are NaN with n = 0. A view is dropped (counted in
/// `dropped`) when A has no finite cell, A's cell is rejected (+inf) in B, or
/// B's own best is non-positive. The diagonal is exactly 0.
struct TransferRegret {
    std::size_t groups = 0;
    std::vector<double> matrix;       ///< groups*groups, row = A (chooser), col = B (evaluated)
    std::vector<std::size_t> n;       ///< views contributing to each entry
    std::vector<std::size_t> dropped; ///< views dropped from each entry
};

[[nodiscard]] TransferRegret ComputeTransferRegret(const std::vector<RecordGroup>& groups);

// ---------------------------------------------------------- framing fraction --

/// Fraction of \p points (triangle centroids) strictly inside the perspective
/// view frustum of a camera at \p eye aiming at \p target: depth along the view
/// axis > 0 and |x| <= depth*tan(fovy/2)*aspect, |y| <= depth*tan(fovy/2).
/// Near/far planes and occlusion are ignored (this is "is it in the picture",
/// not "is it visible"). Roll is irrelevant for aspect 1 and, because \p up only
/// fixes the screen axes, only matters for aspect != 1. Degenerate input
/// (eye == target, no points, fovy not in (0,180)) returns 0.
[[nodiscard]] double FramingFraction(std::span<const Vector3> points, Vector3 eye, Vector3 target,
                                     Vector3 up, double fovyDeg, double aspect);

/// Per-record framing fraction for a ring/orbit dataset: eye = record position,
/// aim = \p target (scene centre -- valid for roll-0, pan-0 orbits only), up =
/// world +Y falling back to +Z within ~2.5 degrees of the pole, fovy = the
/// record's pose.fov when > 0 else \p fovyFallbackDeg, aspect as given (<= 0 -> 1).
[[nodiscard]] std::vector<double> FramingPerView(std::span<const DatasetRecord> records,
                                                 std::span<const Vector3> centroids, Vector3 target,
                                                 double fovyFallbackDeg, double aspect);

struct FramingStats {
    std::size_t n = 0;
    double mean = 0.0;
    double p10 = 0.0;
    double min = 0.0;
};

[[nodiscard]] FramingStats SummarizeFraming(const std::vector<double>& phi);

} // namespace nosp::spatial

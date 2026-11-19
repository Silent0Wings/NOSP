#pragma once
// k-means Bucket Gate (idea 35), Stage 1 Item 4: per-cluster measured statistics and the tier of each cluster.
//
// Definitions (plan 1.3, all on P_L costs stored in .nospdsb):
//   gain   g_i     = 1 - winnerRay_i / staticRay_i
//   regret r_i(c)  = ray_i(c) / winnerRay_i - 1
// T1's candidate is chosen ONLY among the 15 Sah Stage A candidates, which every row measured. Forced-root candidates
// are excluded: Stage B runs at each row's own best (alpha, leaf), so they are measured on only some rows.
#include "nosp/dsb/DsbDatasetFile.hpp"

#include <cstdint>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace nosp::kbg {

enum class Tier : std::uint8_t { ReuseStatic = 0, CentroidParams = 1, RunModel = 2 };

inline constexpr std::uint32_t kStaticCandidateId = 1;   // {Sah, alpha 0, leaf 4}
inline constexpr std::uint32_t kStageACount = 15;        // ids where rootMode == Sah
inline constexpr double kT1CullRatioMax = 1.01;

struct GateThresholds {
    double staticGainMax = 0.01;    // T0: gainP90 must not exceed this
    double paramRegretMax = 0.01;   // T1: regretP90 of the stored candidate must not exceed this
    double radiusQuantile = 0.95;   // member-distance quantile that defines "inside the cluster"
    std::uint32_t minRows = 12;     // smaller clusters are T2
    std::uint32_t minBases = 2;     // a cluster built from one base scene is memorisation -> T2
};

struct ClusterRecord {
    std::uint32_t rows = 0, bases = 0;
    double radius = 0;
    Tier tier = Tier::RunModel;
    std::uint32_t candidateId = kStaticCandidateId;   // stored parameters; only meaningful for T0 / T1
    double gainMean = 0, gainP90 = 0, regretP90 = 0, cullRatioMean = 0;
};

/// Base scene number: the two digits after the first letter ("S03" -> 3, "V03_07" -> 3, "S03@E" -> 3); -1 if malformed.
/// dsb::BaseNumberOf is NOT usable: it concatenates every digit, so "V03_07" gives 307.
[[nodiscard]] int BaseOfSceneId(std::string_view id) noexcept;

/// The scene id of a row as a string_view (the char[16] may lack a terminator).
[[nodiscard]] std::string_view SceneIdOf(const dsb::DsbRow& row) noexcept;

/// Cost of `candidateId` on the row. False when it was not searched or was refused.
[[nodiscard]] bool RowCandidateCost(const dsb::DsbRow& row, std::uint32_t candidateId, double& ray, double& cull) noexcept;

/// Quantile with method "lower": sorted[floor(q * (n - 1))]. Sorts `values` in place. 0 on empty input.
[[nodiscard]] double QuantileLower(std::vector<double>& values, double q);

/// Labels clusters 0..k-1. rows, assignment and memberDist have the same length. Tier rule, in order:
///   rows < minRows or bases < minBases                -> T2
///   gainP90 <= staticGainMax                          -> T0 (candidateId = kStaticCandidateId)
///   regretP90 <= paramRegretMax and cull <= 1.01      -> T1
///   otherwise                                         -> T2
/// The candidate is the eligible Stage A id with the lowest mean ray_i(c) / staticRay_i (ties -> lowest id). A candidate
/// refused or missing on any member is ineligible; if none is eligible the cluster cannot be T1.
/// An empty cluster gets a default record (T2). False + err on a length mismatch or a row with an unusable winner.
[[nodiscard]] bool LabelClusters(std::span<const dsb::DsbRow* const> rows, std::span<const std::uint32_t> assignment,
                                 std::span<const double> memberDist, std::uint32_t k, const GateThresholds& th,
                                 std::vector<ClusterRecord>& out, std::string& err);

} // namespace nosp::kbg

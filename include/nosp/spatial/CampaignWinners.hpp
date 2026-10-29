#pragma once

// Per-pose winners and the optional timing probe for `nosp_collect` (backlog
// `collection-campaign-runner`, stage 2: `winners-table`, `timing-probe`;
// plan_collection_campaign_runner.md Stage 2 items 4 and 5).
//
// Implemented in src/tools/CampaignWinners.cpp.
//
// WINNERS. DeriveWinners reads ONLY the stored files of one mesh: the .nospds
// (axis cost vector, SAH baseline, pose) and its .nospfam sidecar (every other
// plane family's cost vector and per-view summary). Nothing from the collector's
// memory is used, so a rerun or a resume derives the same table from the same
// bytes. The rules, all taken from the existing code:
//   * composite cost: the stored cost is already Ct*boxTests + Ci*triTests
//     (the one shared scorer; OptimalSliceEvaluator::ScoreFixedPlane doc).
//   * best per category: argmin over the FINITE costs of that category's cost
//     vector, first minimum wins (the same strict-less rule ScoreFamilyCandidates
//     uses, so the sidecar's bestIndex must agree; a disagreement is an error).
//   * overall best: the lowest category best (first in registry order on an
//     exact tie). ties: the OTHER categories whose best is within 0.1 % relative
//     of the overall best, double(c) <= double(best) * (1 + 0.001), the rule
//     FamilyCompare (CompareFamilies, tieRel 0.001) uses.
//   * 5 % guard: MeshSplitter::ValidateSplit rejects a split whose either side
//     holds less than kDefaultMinTriangleRatio (0.05) of the triangles, and the
//     scorer stores such a candidate as +inf. A winner is taken only from finite
//     costs, so every winner passed the guard. The sidecar's own bestIndex and
//     bestCost are checked against the argmin, which asserts the scorer's guard
//     result on what was stored. The guard is a triangle share, not a SAH margin.
//   * cross-check: the per-view winner is also derived through CompareFamilies
//     (FamilyCompare.hpp); a mismatch is an error, never written.
//   * axis params are derived from the candidate index (AxisFamily layout:
//     index = axis * 51 + step, offset = step / 50); plane families use the
//     family's stored bestParams, which exist exactly for the family's own best.
//   * structures: unavailable (owner per-view-structure-selection). The best
//     structure columns are left empty and the header names the owner.
//
// TIMING. WriteTimingCsv replays the OVERALL winner of every pose, single-threaded,
// after labelling. The timed call is OptimalSliceEvaluator::ScoreFixedPlane on the
// winning plane: BuildWithSplit (build) plus ViewpointMetricProfiler::ProfileViewpoint
// (trace) over the pose's own M x M ray grid, the same scorer the collector uses.
// The plane comes from ISplitFamily::PlaneFromParams with the stored params.
// Each pose runs `warmup` untimed calls, then `repeats` timed calls with
// steady_clock. Median, MAD (median of |t - median|, unscaled) and min are written
// in microseconds. Timing never reads or writes the labels or winners.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/spatial/TraversalKernel.hpp" // Triangle

#include <array>
#include <cstdint>
#include <filesystem>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {

/// One category's best candidate for one pose.
struct WinnerCell {
    std::string name;              ///< category name: axis, view_depth, camera_frame, free_oriented, pca
    bool found = false;            ///< false when no candidate of this category is finite
    std::uint32_t index = 0;       ///< candidate index in the category's cost vector (valid when found)
    double cost = 0.0;             ///< stored composite cost of that candidate (valid when found)
    std::array<float, 4> params{}; ///< family params of that candidate (valid when found)
};

/// One pose: the position recorded in the .nospds, every category's best, and the
/// overall best. `overall` indexes WinnerPoseRow::cells (-1 when no category has a
/// finite candidate). `ties` indexes cells that tie with the overall best (empty
/// when the overall best is unique).
struct WinnerPoseRow {
    float posX = 0.0f, posY = 0.0f, posZ = 0.0f;
    double sahCost = 0.0;
    std::vector<WinnerCell> cells;
    int overall = -1;
    std::vector<std::uint32_t> ties;
};

/// The winners of one mesh. `categories` lists the category names in cell order
/// (axis first, then the sidecar families in descriptor order, zero-candidate
/// families dropped).
struct WinnersTable {
    std::vector<std::string> categories;
    std::vector<WinnerPoseRow> rows;
};

/// Derives the winners from the stored files of `dataset` (the .nospds) and its
/// `dataset + ".nospfam"` sidecar. With `requireSidecar`, a missing sidecar is an
/// error (the campaign collected extra families); without it, a missing sidecar
/// means an axis-only table. False with `err` on any read, consistency or
/// cross-check failure. Reads nothing else.
[[nodiscard]] bool DeriveWinners(const std::filesystem::path& dataset, bool requireSidecar,
                                 WinnersTable& out, std::string& err);

/// Writes the winners table as CSV (header comment lines start with '#') and
/// returns the SHA-256 of the written bytes in \p sha256Out.
[[nodiscard]] bool WriteWinnersCsv(const std::filesystem::path& csvPath, const WinnersTable& table,
                                   std::string& sha256Out, std::string& err);

/// Settings for the timing probe. They mirror the collector's evaluation config
/// (DatasetGenConfig::gridSteps, rayGrid, aspectRatio); nothing else is used.
struct TimingConfig {
    std::uint32_t repeats = 0;     ///< timed calls per pose (the caller passes > 0)
    std::uint32_t warmup = 2;      ///< untimed calls per pose before the timed ones
    std::uint32_t gridSteps = 50;  ///< DatasetGenConfig::gridSteps
    std::uint32_t rayGrid = 64;    ///< DatasetGenConfig::rayGrid
    float aspectRatio = 1.0f;      ///< DatasetGenConfig::aspectRatio
};

/// Times the overall winner of every pose (see the TIMING paragraph above) and
/// writes one row per pose to \p csvPath. `poses` must be the collector's poses,
/// one per table row, in order. A pose without a winner gets an empty row. False
/// with `err` on a size mismatch, an unknown family, or a winner that cannot be
/// replayed (a stored finite cost that does not rebuild is an error, never a
/// silent skip).
[[nodiscard]] bool WriteTimingCsv(const std::filesystem::path& csvPath, const WinnersTable& table,
                                  std::span<const Triangle> tris,
                                  std::span<const camera::OrbitPose> poses, const TimingConfig& cfg,
                                  std::string& err);

} // namespace nosp::spatial

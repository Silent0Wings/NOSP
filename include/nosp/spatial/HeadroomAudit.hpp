#pragma once

// HeadroomAudit — measure what is learnable in a dataset BEFORE training
// (backlog `headroom-ceiling-precheck`, plan_headroom_ceiling_precheck.md).
//
// Pure functions over dataset records: no model, no I/O. All ratios are
// C / C_SAH per view, averaged over views (the convention of the published
// M2 re-scope, build/m2_rescope_metrics.py), with non-finite rows dropped
// from a row's statistics and counted.
//
// Rows reported for one candidate family (today: the 153-cell axis grid):
//   oracle         -- per-view best cell (the ceiling of ANY grid predictor)
//   best constant  -- the single cell with the lowest mean ratio among cells
//                     finite on EVERY view (a model that ignores the pose)
//   spatial median -- largest-extent axis at t = 0.50 (needs scene bounds)
//   random         -- a uniformly drawn FINITE cell per view (seeded)
// Verdict: LEARNABLE iff the oracle beats SAH AND the best constant cell by at
// least `minHeadroomPct` on the mean; otherwise NOTHING TO LEARN.

#include "nosp/Core.hpp"
#include "nosp/spatial/DatasetSchema.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <span>
#include <string>

namespace nosp::spatial {

struct AuditConfig {
    float minHeadroomPct = 1.0f;     ///< verdict threshold, percent of C_SAH
    std::uint64_t randomSeed = 1337; ///< random-baseline seed (recorded in the report)
};

/// Distribution of C/C_SAH over the views where the row is finite.
struct RatioStats {
    std::size_t n = 0;               ///< views with a finite ratio
    std::size_t nonFinite = 0;       ///< views dropped (cell rejected as +inf)
    double mean = 0.0;
    double median = 0.0;
    double p10 = 0.0;
    double p90 = 0.0;
    double beatsSahPct = 0.0;        ///< % of finite views with ratio <= 1
    double beatsSahBy1PctPct = 0.0;  ///< % of finite views with ratio <= 0.99
};

struct CellRow {
    bool valid = false;
    std::uint32_t index = 0;         ///< axis * 51 + offsetIndex
    int axis = 0;
    float t = 0.0f;
    RatioStats stats;
};

struct AuditReport {
    std::size_t views = 0;
    RatioStats oracle;
    CellRow bestConstant;
    std::uint32_t cellsFiniteEverywhere = 0;
    CellRow spatialMedian;           ///< valid only when scene bounds were supplied
    RatioStats random;
    double nearTiePct = 0.0;
    std::array<double, 3> infPctPerAxis{};
    double oracleGainVsSahPct = 0.0;   ///< (1 - oracle.mean) * 100
    double oracleGainVsConstPct = 0.0; ///< (bestConstant.mean - oracle.mean) * 100
    bool learnable = false;
    std::string verdictReason;
    AuditConfig config;
};

/// Ratio statistics of one grid cell over \p records.
[[nodiscard]] RatioStats CellRatioStats(std::span<const DatasetRecord> records, std::uint32_t cellIndex);

/// Ratio statistics of the per-view oracle (min over finite cells).
[[nodiscard]] RatioStats OracleRatioStats(std::span<const DatasetRecord> records);

/// Full audit. \p sceneBounds may be null (spatial-median row then invalid).
[[nodiscard]] AuditReport AuditHeadroom(std::span<const DatasetRecord> records,
                                        const AuditConfig& config,
                                        const BoundingBox* sceneBounds = nullptr);

/// Markdown body (tables + computed verdict) for a report.
[[nodiscard]] std::string FormatAuditMarkdown(const AuditReport& report);

} // namespace nosp::spatial

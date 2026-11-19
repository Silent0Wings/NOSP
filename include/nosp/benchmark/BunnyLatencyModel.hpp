#pragma once
// bunny-latency-rows (runtime-latency-zero-alloc-bridge): the pure break-even
// arithmetic over the four BM_BunnyLatency_* rows in BenchmarkMain.cpp.
// Header-only on purpose: BenchmarkMain.cpp owns main() and is excluded from
// the core library, so a tested function cannot live there.

#include "nosp/neural/DynamicPartitionController.hpp"

#include <cstdint>
#include <limits>

namespace nosp::benchmark {

/// Measured rows, all in microseconds per iteration (as the benchmark reports
/// with kMicrosecond; BM_BunnyLatency_Build reports ms, convert before filling).
struct BunnyLatencyRows {
    double inferUs = 0.0;    ///< BM_BunnyLatency_Infer
    double buildUs = 0.0;    ///< BM_BunnyLatency_Build
    double copyOutUs = 0.0;  ///< BM_BunnyLatency_CopyOut
    double queryPassUs = 0.0;///< BM_BunnyLatency_Query/i, one pass of queryFrusta frusta
    std::uint32_t queryFrusta = 16; ///< "frusta" counter of that row
};

/// One pass of BM_BunnyLatency_TreeQuery: the time to trace \p views ray grids.
/// Arg 0 is the fresh tree (built for each view), arg 1 the stale baseline (the tree
/// from the last refit pose, owner decision 2026-11-05).
struct BunnyTreeQueryRow {
    double passUs = 0.0;       ///< BM_BunnyLatency_TreeQuery/i, one pass of views
    std::uint32_t views = 16;  ///< "views" counter of that row
};

/// Refit cost in microseconds: T_infer + T_build + T_copyout.
[[nodiscard]] inline double RefitCostUs(const BunnyLatencyRows& r) noexcept {
    return r.inferUs + r.buildUs + r.copyOutUs;
}

/// Per-query time of a row (pass time / frusta); NaN when frusta == 0.
[[nodiscard]] inline double PerQueryUs(const BunnyLatencyRows& r) noexcept {
    return r.queryFrusta == 0 ? std::numeric_limits<double>::quiet_NaN() : r.queryPassUs / static_cast<double>(r.queryFrusta);
}

/// N_break-even: queries a refit must serve before its cost is repaid when the
/// refit lowers the per-query time from \p stale to \p refit (e.g. a stale-tree
/// row vs a fresh-tree row). The saving is stale - refit per query; a
/// non-positive or non-finite saving yields UINT64_MAX (never pays off).
/// Delegates to DynamicPartitionController::BreakEvenQueries so the rounding
/// rule lives in one place.
[[nodiscard]] inline std::uint64_t BreakEvenFromRows(const BunnyLatencyRows& refitRows,
                                                     double staleQueryUs) noexcept {
    const double gainUs = staleQueryUs - PerQueryUs(refitRows);
    const double toMs = 1e-3;
    return nosp::neural::DynamicPartitionController::BreakEvenQueries(
        static_cast<float>(refitRows.inferUs * toMs),
        static_cast<float>((refitRows.buildUs + refitRows.copyOutUs) * toMs), gainUs);
}

/// N_break-even from the measured pair of tree rows: the refit's cost comes from
/// \p refitRows, the per-query saving from stale - fresh on the same views and rays.
/// \p refitRows' own query fields are not read. views == 0 yields UINT64_MAX.
[[nodiscard]] inline std::uint64_t BreakEvenFromTreeRows(const BunnyLatencyRows& refitRows,
                                                         const BunnyTreeQueryRow& fresh,
                                                         const BunnyTreeQueryRow& stale) noexcept {
    if (fresh.views == 0 || stale.views == 0) return UINT64_MAX;
    BunnyLatencyRows rows = refitRows;
    rows.queryPassUs = fresh.passUs;
    rows.queryFrusta = fresh.views;
    return BreakEvenFromRows(rows, stale.passUs / static_cast<double>(stale.views));
}

} // namespace nosp::benchmark

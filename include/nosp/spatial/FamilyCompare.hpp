#pragma once

// Split-family comparison (family-comparison-report): which split orientation
// is best, per view and overall, at full AND equal candidate budget.
//
// Inputs are per-view cost vectors, one table per family, all scored by the ONE
// shared scorer (composite traversal cost Ct*boxTests + Ci*triTests, the same
// number the collector writes; never a box-test count alone). +inf marks an
// unscoreable candidate. Everything here is deterministic and allocation is
// confined to the report objects.

#include <cstdint>
#include <filesystem>
#include <string>
#include <vector>

namespace nosp::spatial {

struct FamilyCostTable {
    std::string name;
    std::uint32_t candidates = 0;
    std::vector<float> costs; ///< views x candidates, row-major; +inf = unscoreable
};

struct FamilyCompareInput {
    std::uint32_t views = 0;
    std::vector<float> sahCost;            ///< per view, the SAH baseline
    std::vector<FamilyCostTable> families; ///< all with the same view count
};

struct FamilyStats {
    std::string name;
    std::uint32_t candidates = 0;     ///< candidates used (the budget)
    std::uint32_t validViews = 0;     ///< views with at least one finite candidate
    double meanOracle = 0.0;          ///< mean per-view best cost over valid views
    double meanHeadroomPct = 0.0;     ///< mean (sah - best) / sah * 100 over valid views
    std::uint32_t wins = 0;           ///< views this family wins outright
    std::uint32_t ties = 0;           ///< views it shares the win within the tie tolerance
    std::uint32_t bestConstIndex = 0; ///< candidate with the lowest mean cost over all views
    double meanBestConst = 0.0;       ///< that candidate's mean cost (views where it is finite)
    double viewDependencePct = 0.0;   ///< (meanBestConst - meanOracle) / meanBestConst * 100
};

struct FamilyCompareReport {
    std::uint32_t views = 0;
    std::uint32_t equalBudget = 0;           ///< smallest family's candidate count
    double tieRel = 0.001;                   ///< ties: within this relative tolerance of the view best
    std::vector<FamilyStats> full;           ///< every candidate
    std::vector<FamilyStats> equal;          ///< deterministic subsample to equalBudget
    std::vector<int> perViewWinnerFull;      ///< family index, -1 = tie, -2 = no valid family
    std::vector<int> perViewWinnerEqual;
    std::vector<std::string> verdicts;       ///< sentences built only from the numbers above
};

/// Deterministic evenly spaced subsample of `candidates` down to `budget`:
/// index_k = floor((k + 0.5) * candidates / budget), k = 0..budget-1. Returns
/// 0..candidates-1 when budget >= candidates.
[[nodiscard]] std::vector<std::uint32_t> EqualBudgetIndices(std::uint32_t candidates,
                                                            std::uint32_t budget);

/// Compute the full report. Families with 0 candidates are skipped.
[[nodiscard]] FamilyCompareReport CompareFamilies(const FamilyCompareInput& input,
                                                  double tieRel = 0.001);

/// Markdown report: tables first, then the verdict lines.
[[nodiscard]] std::string FormatFamilyCompareMarkdown(const FamilyCompareReport& report,
                                                      const std::string& source);

/// Load a collected dataset: the 153 axis costs and SAH baseline from the main
/// .nospds, every other family from its PATH.nospfam sidecar. Returns false
/// (with `err`) when either file is missing or unreadable.
[[nodiscard]] bool LoadFamilyCompareInput(const std::filesystem::path& dataset,
                                          FamilyCompareInput& out, std::string& err);

} // namespace nosp::spatial

#pragma once

// FamilyCompareChecks.hpp -- family-comparison-report, the two parts that need
// more than the cost tables (plan_family_comparison_report.md):
//
//  * guard assertion (`compare-library`): every per-view WINNER of every family
//    is rebuilt as a plane at its regenerated pose, re-classified, and must pass
//    the dataset's own degenerate-split guard (MeshSplitter::ValidateSplit with
//    the provenance minTriangleRatio). A winner that violates it -- e.g. an
//    injected sliver candidate with a finite cost -- fails the report (the CLI
//    exits 4). Only winners are re-classified: they are the numbers the report
//    is built from; re-classifying every finite candidate costs one full
//    classification per candidate per view.
//  * per-level hierarchical wins: from a mixed-family `.hier` (v2), how often
//    each family wins the internal nodes at each depth, and its mean gap to the
//    node best where it has a finite best.

#include "nosp/spatial/TraversalKernel.hpp"

#include <array>
#include <cstdint>
#include <filesystem>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {

struct GuardViolation {
    std::uint32_t view = 0;
    std::string family;
    std::uint32_t candidate = 0;
    std::uint32_t leftCount = 0;
    std::uint32_t rightCount = 0;
};

struct FamilyGuardReport {
    std::uint32_t views = 0;
    std::uint32_t winnersChecked = 0;
    float minTriangleRatio = 0.0f;
    std::vector<GuardViolation> violations;
};

/// Re-classify every family's per-view winner of `dataset` (axis from the
/// .nospds cost vector, first minimum; the others from PATH.nospfam's
/// bestIndex) on `tris`. Returns false only on an input error (`err`); guard
/// violations are reported in `out.violations`.
[[nodiscard]] bool CheckFamilyWinnersGuard(const std::filesystem::path& dataset, std::span<const Triangle> tris,
                                           FamilyGuardReport& out, std::string& err);

[[nodiscard]] std::string FormatFamilyGuardMarkdown(const FamilyGuardReport& report);

inline constexpr std::uint32_t kLevelFamilies = 5; ///< family ids 0..4

struct FamilyLevelWins {
    std::uint32_t views = 0;
    std::uint16_t version = 0; ///< .hier version (1: axis only)
    /// Per depth (0 = root): internal nodes, wins per family id, and per family
    /// the nodes with a finite best and the summed (best_f - node best) / node best.
    std::vector<std::uint32_t> internalNodes;
    std::vector<std::array<std::uint32_t, kLevelFamilies>> wins;
    std::vector<std::array<std::uint32_t, kLevelFamilies>> finite;
    std::vector<std::array<double, kLevelFamilies>> gapSumPct;
};

/// Count per-depth winners in a .hier file. Version 1 files count every
/// internal node as an axis win (they carry no other family).
[[nodiscard]] bool ComputeHierLevelWins(const std::filesystem::path& hier, FamilyLevelWins& out, std::string& err);

[[nodiscard]] std::string FormatFamilyLevelMarkdown(const FamilyLevelWins& wins, const std::string& source);

} // namespace nosp::spatial

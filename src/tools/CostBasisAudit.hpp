#pragma once

// nosp_cost_basis_audit's library (headroom-cost-basis-audit `wall-clock-correlation`,
// plan_headroom_cost_basis_audit.md section 4 stage 2, and what `verdict-sensitivity`
// needs: a dataset re-priced under fitted weights).
//
// Every reported number so far is the proxy Ct*boxTests + Ci*triTests. This measures how
// that proxy relates to time: for sampled (view, candidate) pairs of each split family it
// builds the forced tree the labeler builds, counts one traversal of the ray grid, and
// times the same rays on the same tree with the uncounted kernel.

#include "nosp/Core.hpp"
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/MeshSplitter.hpp" // Triangle
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/TraversalKernel.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <span>
#include <string>
#include <vector>

namespace nosp::tools {

/// Headroom bands of the plan: the same edges as HeadroomEvaluator::ComputeEtaConditioning.
inline constexpr std::array<const char*, 5> kHeadroomBandNames = {
    "headroom <= 0 %", "0 < headroom <= 0.5 %", "0.5 < headroom <= 1 %", "1 < headroom <= 5 %", "headroom > 5 %",
};
inline constexpr int kUnlabelledBand = -1; ///< --smoke-views poses carry no stored headroom

/// Band index of a stored headroom; a non-finite value is kUnlabelledBand.
[[nodiscard]] int HeadroomBand(float headroomPct) noexcept;

struct AuditView {
    Camera3D camera{};
    float headroomPct = 0.0f;
    int band = kUnlabelledBand;
    std::uint32_t recordIndex = 0;
    const float* storedAxisCosts = nullptr; ///< the record's costVector; null without a dataset
};

struct AuditOptions {
    std::uint32_t pairsPerFamily = 200;
    std::uint32_t repeats = 50;
    std::uint32_t warmup = 20;
    std::uint64_t seed = 1337;
    std::uint32_t rayGrid = 64;
    float aspectRatio = 1.0f;
    nosp::spatial::EvaluatorConfig evalCfg{};
    std::vector<std::string> families{ "axis", "view_depth", "camera_frame", "free_oriented", "pca" };
};

struct AuditSample {
    std::string family;
    std::uint32_t view = 0;      ///< index into the view list
    std::uint32_t candidate = 0;
    int band = kUnlabelledBand;
    std::uint64_t boxTests = 0;
    std::uint64_t triTests = 0;
    double proxy = 0.0;          ///< Ct*boxTests + Ci*triTests, the label's measure
    double medianNs = 0.0;       ///< one traversal of the whole ray grid
    double p10Ns = 0.0;
    double p90Ns = 0.0;
    bool storedChecked = false;  ///< axis family with a dataset: compared with costVector
    bool storedMatches = false;  ///< float(proxy) == stored cost, bit for bit
};

struct AuditRun {
    std::vector<AuditSample> samples;
    std::uint64_t scorerMismatches = 0; ///< tree counts != ScoreFixedPlane's: this tool left the labeler
};

/// Stratified sampling of views over the non-empty bands, then the family's candidates:
/// a pair the scorer refuses as degenerate is skipped and redrawn. All of it is a pure
/// function of `seed`. Timing is the only non-deterministic column.
[[nodiscard]] AuditRun RunCostBasisAudit(std::span<const nosp::spatial::Triangle> tris,
                                         const std::vector<AuditView>& views, const AuditOptions& opts);

struct LinearFit {
    double nsPerBoxTest = 0.0; ///< fitted Ct, in ns
    double nsPerTriTest = 0.0; ///< fitted Ci, in ns
    double ciOverCt = 0.0;     ///< 0 when the fit is not usable
    double r2 = 0.0;
    bool ok = false;           ///< a positive Ct and Ci were found
};

[[nodiscard]] double PearsonCorrelation(std::span<const double> x, std::span<const double> y) noexcept;
/// Pearson over ranks, ties sharing their average rank.
[[nodiscard]] double SpearmanCorrelation(std::span<const double> x, std::span<const double> y);
/// Least squares through the origin: ns = Ct*boxTests + Ci*triTests.
[[nodiscard]] LinearFit FitWeights(std::span<const AuditSample> samples) noexcept;

struct FamilyRow {
    std::string family;
    std::size_t pairs = 0;
    double pearson = 0.0;
    double spearman = 0.0;
    LinearFit fit{};
    std::array<std::size_t, kHeadroomBandNames.size()> pairsPerBand{};
    std::size_t unlabelledPairs = 0;
};

/// One row per family in `samples`' first-seen order, then "all families".
[[nodiscard]] std::vector<FamilyRow> SummarizeByFamily(std::span<const AuditSample> samples);

/// What a report needs to state whether it may be cited.
struct ReportContext {
    std::string source;      ///< dataset path, or "--smoke-views N"
    int powerAtStart = -1;   ///< AcLineStatus(): 1 AC, 0 battery, -1 unknown
    int powerAtEnd = -1;
    double seconds = 0.0;
    bool fromDataset = false;
};

/// Reasons this report may not be cited; empty = reportable. The entry's minimums: >= 200
/// pairs per family over the headroom bands, median of 50 repeats, on AC power.
[[nodiscard]] std::vector<std::string> NotReportableReasons(const AuditRun& run, const AuditOptions& opts,
                                                            const ReportContext& ctx);

[[nodiscard]] std::string AuditCsv(const AuditRun& run);
/// Every number carries its basis ("proxy" or "wall-clock"), as the plan requires.
[[nodiscard]] std::string AuditMarkdown(const AuditRun& run, const AuditOptions& opts, const ReportContext& ctx);

/// verdict-sensitivity's input: `records` re-priced as Ct = 1, Ci = ciOverCt from recounted
/// box and triangle tests, since a dataset stores only the composite. The result keeps the
/// schema, so nosp_headroom_audit and nosp_eval --allow-unbound-forensics read it unchanged.
/// Costs 153 builds per view plus one SAH build. `poses` and `records` must line up. A
/// refused candidate stays +inf; viewDepth* fields are copied, not re-priced. False + err
/// when a re-priced candidate disagrees in validity with the stored record.
[[nodiscard]] bool RepriceRecords(std::span<const nosp::spatial::Triangle> tris, std::span<const AuditView> views,
                                  std::span<const nosp::spatial::DatasetRecord> records, const AuditOptions& opts,
                                  float ciOverCt, std::vector<nosp::spatial::DatasetRecord>& out, std::string& err);

} // namespace nosp::tools

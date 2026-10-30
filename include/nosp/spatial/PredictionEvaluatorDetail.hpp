#pragma once

// Internal helpers shared by the nosp_pred_eval evaluators (root / tree in
// PredictionEvaluator.cpp, side_budget in SideBudgetEvaluator.cpp). One
// definition of the pooled / per-view statistics, the label-context loading and
// the SAH parity guard. Not a public API.

#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/OptimalSliceEvaluator.hpp"
#include "nosp/spatial/PredictionEvaluator.hpp"

#include <vector>

namespace nosp::spatial::detail {

struct ReportAcc {
    std::vector<double> etas;
    std::vector<double> etasB;
    double sumSahMinusPred = 0.0, sumSahMinusOpt = 0.0, sumPred = 0.0, sumSah = 0.0, sumOpt = 0.0;

    void Add(ViewScore& s, const PredEvalOptions& opts, PredEvalReport& report);
    void Finish(PredEvalReport& report, std::size_t views, const PredEvalOptions& opts) const;
};

/// Labels + provenance + poses + config shared by all modes.
struct LabelContext {
    DatasetHeader hdr{};
    std::vector<DatasetRecord> recs;
    DatasetProvenance prov;
    std::vector<camera::OrbitPose> poses;
    EvaluatorConfig cfg{};
};

[[nodiscard]] PredEvalStatus LoadLabelContext(const std::filesystem::path& labels, std::span<const Triangle> tris,
                                              LabelContext& lc, std::string& err);

/// SAH parity for one view (stored label vs rebuilt); false + err naming the view.
[[nodiscard]] bool CheckSahParity(ViewScore& s, const PredEvalOptions& opts, PredEvalReport& report,
                                  std::string& err);

} // namespace nosp::spatial::detail

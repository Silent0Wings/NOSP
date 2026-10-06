// -----------------------------------------------------------------------------
// nosp_eval - M2 offline hypothesis check ("M2 - Offline hypothesis check").
//
// Computes the efficiency ratio
//     eta = (C_SAH - C_pred) / (C_SAH - C_opt)
// averaged over held-out camera views and gates the run at
//     mean eta >= --required-eta (default 0.85).
//
// It joins a HEADERLESS predictions CSV (viewId,axis,offset) against the binary
// ground-truth dataset and reports TWO populations, because the measured
// headroom in this dataset is very thin and a single mean would hide it:
//   (a) ALL matched held-out views, no exclusion  <- the M2 gate population
//   (b) only views with headroom >= --min-headroom-pct
// plus the raw headroom distribution over the evaluated views.
//
// Exit codes:
//   0  population (a) passes the gate
//   1  population (a) fails the gate (the report file is still written)
//   2  usage error (missing / unknown / malformed argument)
//   3  I/O or parse failure - dataset refused, predictions unparsable, report
//      not writable, or zero matched views (no gate could be computed)
// -----------------------------------------------------------------------------

#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/HeadroomEvaluator.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>

namespace {

using nosp::spatial::DatasetFile;
using nosp::spatial::DatasetHeader;
using nosp::spatial::DatasetRecord;
using nosp::spatial::GroundTruthViewRecord;
using nosp::spatial::HeadroomEvaluator;
using nosp::spatial::HeadroomMetrics;
using nosp::spatial::PredictionRecord;

constexpr float kDefaultRequiredEta = 0.85f;
constexpr float kDefaultMinHeadroomPct = 1.0f;

struct Options {
    std::string dataset;
    std::string predictions;
    std::string out;
    std::string splitName;
    float requiredEta = kDefaultRequiredEta;
    float minHeadroomPct = kDefaultMinHeadroomPct;
};

void PrintUsage() {
    std::cerr <<
        "usage: nosp_eval --dataset <path.nospds> --predictions <path.csv> --out <path.md>\n"
        "                 [--required-eta <float>] [--min-headroom-pct <float>] [--split-name <label>]\n"
        "\n"
        "  --dataset            ground-truth dataset (schema v2 .nospds)\n"
        "  --predictions        HEADERLESS CSV, one 'viewId,axis,offset' row per held-out view\n"
        "  --out                markdown report path; written even when the gate fails\n"
        "  --required-eta       gate on mean eta (default 0.85)\n"
        "  --min-headroom-pct   headroom filter for population (b) in percent (default 1.0)\n"
        "  --split-name         free-text label recorded in the report\n"
        "\n"
        "exit codes: 0 gate pass, 1 gate fail, 2 usage error, 3 I/O or parse failure\n";
}

bool ParseFloatArg(const std::string& text, float& out) {
    if (text.empty()) return false;
    try {
        std::size_t pos = 0;
        const float value = std::stof(text, &pos);
        if (pos != text.size()) return false;
        if (!std::isfinite(value)) return false;
        out = value;
        return true;
    } catch (...) {
        return false;
    }
}

/// Returns 0 on success, 2 on any usage problem.
int ParseArgs(int argc, char** argv, Options& opts) {
    auto takeValue = [&](int& i, std::string& dst) -> bool {
        if (i + 1 >= argc) return false;
        dst = argv[++i];
        return !dst.empty();
    };

    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--dataset") {
            if (!takeValue(i, opts.dataset)) return 2;
        } else if (arg == "--predictions") {
            if (!takeValue(i, opts.predictions)) return 2;
        } else if (arg == "--out") {
            if (!takeValue(i, opts.out)) return 2;
        } else if (arg == "--split-name") {
            if (!takeValue(i, opts.splitName)) return 2;
        } else if (arg == "--required-eta") {
            std::string value;
            if (!takeValue(i, value) || !ParseFloatArg(value, opts.requiredEta)) return 2;
        } else if (arg == "--min-headroom-pct") {
            std::string value;
            if (!takeValue(i, value) || !ParseFloatArg(value, opts.minHeadroomPct)) return 2;
        } else {
            // Unknown flag, stray value, or --help: usage to stderr, exit 2.
            return 2;
        }
    }

    if (opts.dataset.empty() || opts.predictions.empty() || opts.out.empty()) {
        return 2;
    }
    return 0;
}

std::string Fixed(float value, int precision) {
    std::ostringstream ss;
    ss << std::fixed << std::setprecision(precision) << value;
    return ss.str();
}

/// Relative headroom of a view in percent: (C_SAH - C_opt) / C_SAH * 100.
/// Computed from the costs rather than trusting the stored headroomPct field.
float HeadroomPctOf(const GroundTruthViewRecord& gt) {
    if (gt.sahCost <= 1e-6f) return 0.0f;
    return (gt.sahCost - gt.optCost) / gt.sahCost * 100.0f;
}

struct Distribution {
    std::size_t count = 0;
    float min = 0.0f;
    float p10 = 0.0f;
    float median = 0.0f;
    float mean = 0.0f;
    float p90 = 0.0f;
    float max = 0.0f;
    std::size_t positiveCount = 0;    // headroom > 0
    std::size_t atLeast1PctCount = 0; // headroom >= 1%
};

/// Nearest-rank percentile: index = ceil(p/100 * n) - 1, clamped to [0, n-1].
std::size_t NearestRankIndex(std::size_t n, double pct) {
    if (n == 0) return 0;
    if (pct <= 0.0) return 0;
    const auto rank = static_cast<std::size_t>(std::ceil(pct / 100.0 * static_cast<double>(n)));
    return std::min(n - 1, rank - 1);
}

Distribution SummarizeHeadroom(std::vector<float> values) {
    Distribution d;
    d.count = values.size();
    if (values.empty()) return d;

    for (float v : values) {
        if (v > 0.0f) d.positiveCount++;
        if (v >= 1.0f) d.atLeast1PctCount++;
    }

    std::sort(values.begin(), values.end());
    double sum = 0.0;
    for (float v : values) sum += static_cast<double>(v);

    d.min = values.front();
    d.max = values.back();
    d.mean = static_cast<float>(sum / static_cast<double>(values.size()));
    d.p10 = values[NearestRankIndex(values.size(), 10.0)];
    d.median = values[NearestRankIndex(values.size(), 50.0)];
    d.p90 = values[NearestRankIndex(values.size(), 90.0)];
    return d;
}

/// Number of prediction rows in this population whose 153-slot candidate grid
/// lookup returns a non-finite cost. The dataset stores rejected candidates as
/// +inf, and LookupCandidateCost happily returns them, so those rows score
/// eta = -inf and drag meanEta to -inf. The count is reported next to every
/// mean so a non-finite average is never a mystery.
std::size_t CountRejectedCandidateHits(const std::vector<GroundTruthViewRecord>& groundTruth,
                                       const std::vector<PredictionRecord>& predictions) {
    std::unordered_map<std::uint32_t, const GroundTruthViewRecord*> byId;
    byId.reserve(groundTruth.size());
    for (const auto& gt : groundTruth) {
        byId[gt.viewId] = &gt;
    }

    std::size_t hits = 0;
    for (const auto& pred : predictions) {
        const auto it = byId.find(pred.viewId);
        if (it == byId.end()) continue;
        const float cost =
            HeadroomEvaluator::LookupCandidateCost(it->second->candidateCosts, pred.axis, pred.offset);
        if (!std::isfinite(cost)) {
            ++hits;
        }
    }
    return hits;
}

GroundTruthViewRecord ToGroundTruth(const DatasetRecord& record) {
    GroundTruthViewRecord gt;
    gt.viewId = record.pose.viewpointId;
    gt.sahCost = record.sahCost;
    gt.optCost = record.bestCost;
    gt.optAxis = static_cast<int>(record.bestAxis);
    gt.optOffset = record.bestT;
    std::copy_n(record.costVector, nosp::spatial::kCandidateCount, gt.candidateCosts.begin());
    return gt;
}

std::string PopulationMarkdown(const std::string& title, const HeadroomMetrics& m, float requiredEta,
                               bool isGatePopulation) {
    std::ostringstream ss;
    ss << "## " << title << "\n\n";
    if (m.totalViews == 0) {
        ss << "This population contains **0 views**, so no efficiency ratio is reported: an eta "
              "averaged over zero views would be meaningless.";
        if (!isGatePopulation) {
            ss << " The M2 gate itself is decided by population (a).";
        } else {
            ss << " With 0 matched views the gate could not be computed at all (exit code 3).";
        }
        ss << "\n";
        return ss.str();
    }

    ss << "| Metric | Value |\n";
    ss << "|---|---:|\n";
    ss << "| totalViews | " << m.totalViews << " |\n";
    ss << "| meanEta | " << Fixed(m.meanEta, 4) << " |\n";
    ss << "| medianEta | " << Fixed(m.medianEta, 4) << " |\n";
    ss << "| p10Eta | " << Fixed(m.p10Eta, 4) << " |\n";
    ss << "| p90Eta | " << Fixed(m.p90Eta, 4) << " |\n";
    ss << "| regressionCount | " << m.regressionCount << " |\n";
    ss << "| regressionPct | " << Fixed(m.regressionPct, 2) << " % |\n";
    ss << "| meanCostReductionPct | " << Fixed(m.meanCostReductionPct, 4) << " % |\n";
    ss << "| requiredEta | " << Fixed(requiredEta, 4) << " |\n";
    ss << "| verdict | " << (m.passesGate ? "PASS" : "FAIL") << " (meanEta "
       << (m.passesGate ? ">=" : "<") << " requiredEta) |\n";
    return ss.str();
}

void PrintPopulation(std::ostream& os, const std::string& title, const HeadroomMetrics& m,
                     float requiredEta) {
    os << title << "\n";
    if (m.totalViews == 0) {
        os << "  (0 views - no eta reported; averaging over zero views would be meaningless)\n";
        return;
    }
    os << "  totalViews     : " << m.totalViews << "\n"
       << "  meanEta        : " << Fixed(m.meanEta, 4) << "\n"
       << "  medianEta      : " << Fixed(m.medianEta, 4) << "\n"
       << "  p10Eta         : " << Fixed(m.p10Eta, 4) << "\n"
       << "  p90Eta         : " << Fixed(m.p90Eta, 4) << "\n"
       << "  regressionCount: " << m.regressionCount << " (" << Fixed(m.regressionPct, 2) << " %)\n"
       << "  verdict        : " << (m.passesGate ? "PASS" : "FAIL") << " (meanEta "
       << (m.passesGate ? ">=" : "<") << " requiredEta " << Fixed(requiredEta, 4) << ")\n";
}

} // namespace

int main(int argc, char** argv) {
    Options opts;
    if (ParseArgs(argc, argv, opts) != 0) {
        PrintUsage();
        return 2;
    }

    // --- Ground truth (schema v2 .nospds), refused verbatim on failure. -----
    DatasetHeader header{};
    std::vector<DatasetRecord> records;
    std::string readError;
    if (!DatasetFile::Read(opts.dataset, header, records, &readError)) {
        std::cerr << "nosp_eval: dataset refused: " << readError << "\n"
                  << "nosp_eval: file: " << opts.dataset << "\n";
        return 3;
    }

    // --- Predictions (HEADERLESS CSV: viewId,axis,offset). ------------------
    std::ifstream predFile(opts.predictions, std::ios::binary);
    if (!predFile.is_open()) {
        std::cerr << "nosp_eval: cannot open predictions file: " << opts.predictions << "\n";
        return 3;
    }
    std::ostringstream predBuffer;
    predBuffer << predFile.rdbuf();
    predFile.close();

    std::vector<PredictionRecord> predictions;
    try {
        predictions = HeadroomEvaluator::ParsePredictionsCsv(predBuffer.str());
    } catch (const std::exception& e) {
        std::cerr << "nosp_eval: predictions CSV parse failure in " << opts.predictions
                  << ": " << e.what() << "\n"
                  << "nosp_eval: expected headerless rows of viewId,axis,offset\n";
        return 3;
    } catch (...) {
        std::cerr << "nosp_eval: predictions CSV parse failure in " << opts.predictions
                  << ": unknown error\n";
        return 3;
    }

    // --- Population (a): keep ONLY dataset records whose viewId appears in
    // the predictions file. HeadroomEvaluator::Evaluate silently skips unknown
    // viewIds, so the join is driven here. When a viewId repeats in the dataset
    // the LAST record wins, which is exactly the collision rule Evaluate applies
    // to its own viewId -> record map. ------------------------------------------
    std::unordered_set<std::uint32_t> predictedIds;
    predictedIds.reserve(predictions.size());
    for (const auto& pred : predictions) {
        predictedIds.insert(pred.viewId);
    }

    std::unordered_map<std::uint32_t, std::size_t> lastIndexByViewId;
    lastIndexByViewId.reserve(predictedIds.size());
    for (std::size_t i = 0; i < records.size(); ++i) {
        const std::uint32_t viewId = records[i].pose.viewpointId;
        if (predictedIds.count(viewId) != 0) {
            lastIndexByViewId[viewId] = i;
        }
    }

    std::vector<std::size_t> matchedIndices;
    matchedIndices.reserve(lastIndexByViewId.size());
    for (const auto& entry : lastIndexByViewId) {
        matchedIndices.push_back(entry.second);
    }
    std::sort(matchedIndices.begin(), matchedIndices.end());

    std::vector<GroundTruthViewRecord> populationA;
    populationA.reserve(matchedIndices.size());
    for (std::size_t idx : matchedIndices) {
        populationA.push_back(ToGroundTruth(records[idx]));
    }

    // --- Population (b): only views with real headroom. ----------------------
    std::vector<GroundTruthViewRecord> populationB;
    for (const auto& gt : populationA) {
        if (HeadroomPctOf(gt) >= opts.minHeadroomPct) {
            populationB.push_back(gt);
        }
    }

    HeadroomEvaluator evaluatorA(opts.requiredEta);
    evaluatorA.SetGroundTruth(populationA);
    const HeadroomMetrics metricsA = evaluatorA.Evaluate(predictions);

    HeadroomEvaluator evaluatorB(opts.requiredEta);
    evaluatorB.SetGroundTruth(populationB);
    const HeadroomMetrics metricsB = evaluatorB.Evaluate(predictions);

    const std::size_t rejectedHitsA = CountRejectedCandidateHits(populationA, predictions);
    const std::size_t rejectedHitsB = CountRejectedCandidateHits(populationB, predictions);

    // --- Raw headroom distribution over the evaluated views. -----------------
    std::vector<float> headroomPct;
    headroomPct.reserve(populationA.size());
    for (const auto& gt : populationA) {
        headroomPct.push_back(HeadroomPctOf(gt));
    }
    const Distribution headroom = SummarizeHeadroom(std::move(headroomPct));

    // --- Human-readable summary on stdout. -----------------------------------
    const std::string splitLabel = opts.splitName.empty() ? std::string("(not specified)")
                                                          : opts.splitName;
    std::cout << "nosp_eval - M2 offline hypothesis check\n"
              << "  dataset       : " << opts.dataset << "\n"
              << "  predictions   : " << opts.predictions << "  (headerless CSV: viewId,axis,offset)\n"
              << "  report        : " << opts.out << "\n"
              << "  split label   : " << splitLabel << "\n"
              << "  required eta  : " << Fixed(opts.requiredEta, 4) << "\n"
              << "  min headroom  : " << Fixed(opts.minHeadroomPct, 3) << " %\n"
              << "dataset: " << records.size() << " records read (schema v"
              << header.version << ", record size " << header.recordSize << " bytes)\n"
              << "predictions: " << predictions.size() << " rows parsed\n"
              << "matched: " << populationA.size() << " unique held-out viewIds shared by both inputs"
              << " (" << metricsA.totalViews << " prediction rows evaluated)\n"
              << "population (b) filter: headroom >= " << Fixed(opts.minHeadroomPct, 3)
              << " % -> " << populationB.size() << " views\n\n";

    const std::string titleA =
        "Population (a) - ALL matched held-out views, no exclusion (n = " +
        std::to_string(metricsA.totalViews) + ")";
    const std::string titleB =
        "Population (b) - only views with headroom >= " + Fixed(opts.minHeadroomPct, 3) +
        " % (n = " + std::to_string(metricsB.totalViews) + ")";
    PrintPopulation(std::cout, titleA, metricsA, opts.requiredEta);
    std::cout << "\n";
    PrintPopulation(std::cout, titleB, metricsB, opts.requiredEta);

    std::cout << "\nRejected-candidate diagnostic: " << rejectedHitsA << " / " << metricsA.totalViews
              << " prediction rows in population (a) and " << rejectedHitsB << " / "
              << metricsB.totalViews
              << " in population (b) landed on a grid slot whose stored cost is +inf (rejected "
                 "candidate); each of those rows scores eta = -inf and drags meanEta to -inf.\n";

    std::cout << "\nHeadroom distribution over the evaluated views (population (a), n = "
              << headroom.count << ")\n"
              << "  min / P10 / median / mean / P90 / max (%): "
              << Fixed(headroom.min, 4) << " / " << Fixed(headroom.p10, 4) << " / "
              << Fixed(headroom.median, 4) << " / " << Fixed(headroom.mean, 4) << " / "
              << Fixed(headroom.p90, 4) << " / " << Fixed(headroom.max, 4) << "\n"
              << "  headroom > 0  : " << headroom.positiveCount << " / " << headroom.count << "\n"
              << "  headroom >= 1%: " << headroom.atLeast1PctCount << " / " << headroom.count
              << "\n";

    // --- Markdown report (written even when the gate fails). -----------------
    std::ostringstream md;
    const std::string modelName =
        "Model 1 Generalizer; split=" + splitLabel +
        "; requiredEta=" + Fixed(opts.requiredEta, 4) +
        "; predictions=" + opts.predictions;
    md << HeadroomEvaluator::FormatMarkdownReport(metricsA, modelName);
    md << "\n\n---\n\n";

    md << "## Run Parameters\n\n";
    md << "| Parameter | Value |\n";
    md << "|---|---|\n";
    md << "| dataset | `" << opts.dataset << "` |\n";
    md << "| predictions | `" << opts.predictions << "` |\n";
    md << "| report | `" << opts.out << "` |\n";
    md << "| split name | " << splitLabel << " |\n";
    md << "| required eta (authoritative M2 gate) | " << Fixed(opts.requiredEta, 4) << " |\n";
    md << "| min headroom pct (population b filter) | " << Fixed(opts.minHeadroomPct, 3) << " |\n";
    md << "| dataset schema version | " << header.version << " |\n";
    md << "| dataset record size | " << header.recordSize << " bytes |\n";
    md << "| dataset records | " << records.size() << " |\n";
    md << "| cost weights ct / ci | " << Fixed(header.ct, 3) << " / " << Fixed(header.ci, 3) << " |\n";
    md << "| prediction rows parsed | " << predictions.size() << " |\n";
    md << "| unique matched held-out views | " << populationA.size() << " |\n";
    md << "| prediction rows evaluated (population a) | " << metricsA.totalViews << " |\n";
    md << "| population b views | " << populationB.size() << " |\n";
    md << "| prediction rows on a rejected (+inf) candidate slot, population (a) | " << rejectedHitsA
       << " / " << metricsA.totalViews << " |\n";
    md << "| prediction rows on a rejected (+inf) candidate slot, population (b) | " << rejectedHitsB
       << " / " << metricsB.totalViews << " |\n\n";

    md << PopulationMarkdown(titleA, metricsA, opts.requiredEta, /*isGatePopulation=*/true) << "\n\n";
    md << PopulationMarkdown(titleB, metricsB, opts.requiredEta, /*isGatePopulation=*/false) << "\n\n";

    md << "## Headroom distribution over the evaluated views (population (a))\n\n";
    md << "Headroom in percent: (C_SAH - C_opt) / C_SAH * 100, computed from the record costs.\n\n";
    md << "| Statistic | Value (%) |\n";
    md << "|---|---:|\n";
    md << "| views | " << headroom.count << " |\n";
    md << "| min | " << Fixed(headroom.min, 4) << " |\n";
    md << "| P10 | " << Fixed(headroom.p10, 4) << " |\n";
    md << "| median | " << Fixed(headroom.median, 4) << " |\n";
    md << "| mean | " << Fixed(headroom.mean, 4) << " |\n";
    md << "| P90 | " << Fixed(headroom.p90, 4) << " |\n";
    md << "| max | " << Fixed(headroom.max, 4) << " |\n";
    md << "| count with headroom > 0 | " << headroom.positiveCount << " / " << headroom.count << " |\n";
    md << "| count with headroom >= 1% | " << headroom.atLeast1PctCount << " / " << headroom.count
       << " |\n\n";

    md << "## Notes and caveats\n\n";
    md << "1. Efficiency ratio: eta = (C_SAH - C_pred) / (C_SAH - C_opt). C_pred is looked up on the "
          "153-entry candidate grid (3 axes x 51 offsets, step 0.02) via "
          "HeadroomEvaluator::LookupCandidateCost.\n";
    md << "2. Degenerate denominator: when C_SAH - C_opt <= 1e-6 (no measurable headroom) the "
          "evaluator defines eta = 1.0 if C_pred <= C_SAH, else 0.0. In this run "
       << (headroom.count - headroom.positiveCount) << " of " << headroom.count
       << " evaluated views have headroom <= 0 and therefore vote eta 1.0 whenever the prediction "
          "does not regress, which pulls the mean upward. Read population (b) alongside population "
          "(a) for that reason.\n";
    md << "3. The headroom table above is the raw data behind that caveat: " << headroom.positiveCount
       << " / " << headroom.count << " views have any headroom at all and "
       << headroom.atLeast1PctCount << " / " << headroom.count << " clear 1%.\n";
    md << "4. Rejected candidates: the dataset stores rejected grid candidates as +inf, and the "
          "evaluator's grid lookup returns them unchanged, so a prediction that lands on one scores "
          "eta = -inf and makes meanEta non-finite. This run: " << rejectedHitsA << " / "
       << metricsA.totalViews << " rows in population (a), " << rejectedHitsB << " / "
       << metricsB.totalViews << " in population (b). A non-finite meanEta is reported as-is, never "
          "silently clipped.\n";
    if (headroom.min < 0.0f) {
        md << "5. The minimum is negative (" << Fixed(headroom.min, 4)
           << " %), i.e. some records carry C_opt > C_SAH in the raw dataset; those views are kept, "
              "not clamped.\n";
    }
    md << "\n";
    md << "Reference: on this dataset population (b) is expected to be small - on the order of ~67 "
          "views for an interleaved test split and ~1 for a cap-holdout test split at a 1% "
          "threshold. A small count is a property of the data, not a bug in this tool.\n";
    md << "\n";
    md << "The gate table emitted by HeadroomEvaluator::FormatMarkdownReport hardcodes its reference "
          "targets (0.85 / 0.80 / 0.50) inside the library; the authoritative M2 gate for this run "
          "is the required eta in Run Parameters above.\n";

    std::ofstream out(opts.out, std::ios::trunc);
    if (!out.is_open()) {
        std::cerr << "nosp_eval: cannot open report file for writing: " << opts.out << "\n";
        return 3;
    }
    out << md.str();
    out.close();
    if (!out) {
        std::cerr << "nosp_eval: failed to write report file: " << opts.out << "\n";
        return 3;
    }
    std::cout << "\nreport written: " << opts.out << "\n";

    // --- Verdict / exit code. ------------------------------------------------
    if (metricsA.totalViews == 0) {
        std::cerr << "nosp_eval: no prediction row matched any dataset viewId - the gate could not "
                     "be computed (check that the predictions CSV uses dataset viewIds and that it "
                     "is headerless)\n";
        return 3;
    }

    const bool passes = metricsA.passesGate;
    std::cout << "M2 GATE (population a, required eta " << Fixed(opts.requiredEta, 4)
              << "): " << (passes ? "PASS" : "FAIL") << "  (exit code " << (passes ? 0 : 1) << ")\n";
    if (!passes) {
        std::cout << "NOTE: population (b) mean eta = "
                  << (metricsB.totalViews > 0 ? Fixed(metricsB.meanEta, 4) : std::string("n/a"))
                  << " over " << metricsB.totalViews
                  << " views with headroom >= " << Fixed(opts.minHeadroomPct, 3) << " %\n";
    }
    if (!std::isfinite(metricsA.meanEta)) {
        std::cout << "NOTE: meanEta is non-finite because " << rejectedHitsA
                  << " prediction row(s) landed on a rejected (+inf) candidate slot - see the "
                     "rejected-candidate diagnostic above.\n";
    }
    return passes ? 0 : 1;
}

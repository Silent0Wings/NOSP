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
// Best constant (headroom baseline): with --train-views <file> the constant
// cell is chosen on the TRAINING views only and then scored on the evaluated
// (held-out) views, reported as best_const_train. The old in-sample choice (the
// constant chosen on the evaluated views, which flatters the baseline) is always
// printed as best_const_in_sample. Without --train-views the in-sample constant
// is used, with a warning line.
//
// Exit codes:
//   0  population (a) passes the gate
//   1  population (a) fails the gate (the report file is still written)
//   2  usage error (missing / unknown / malformed argument)
//   3  I/O or parse failure - dataset refused, predictions unparsable, report
//      not writable, or zero matched views (no gate could be computed)
// -----------------------------------------------------------------------------

#include "nosp/spatial/DatasetProvenance.hpp" // ComputeFileSha256Hex
#include "nosp/spatial/DatasetSchema.hpp"
#include "nosp/spatial/HeadroomAudit.hpp"
#include "nosp/spatial/HeadroomEvaluator.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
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
    std::string trainViews;  ///< --train-views: training viewIds (one per line or first CSV field)
    float requiredEta = kDefaultRequiredEta;
    float minHeadroomPct = kDefaultMinHeadroomPct;
    float etaFlatRelTol = 0.0f;  ///< eta-gate-conditioning: 0 = legacy absolute 1e-6 flat guard
    bool allowUnboundForensics = false;
};

// Exit codes. 4 and 6 come from dataset-fingerprint-chain: a gate result is
// only meaningful when the predictions were made by a checkpoint trained on
// the very dataset being evaluated.
constexpr int kExitGatePass = 0;
constexpr int kExitGateFail = 1;
constexpr int kExitUsage = 2;
constexpr int kExitIo = 3;
constexpr int kExitFingerprintMismatch = 4;
constexpr int kExitForensic = 6;

void PrintUsage() {
    std::cerr <<
        "usage: nosp_eval --dataset <path.nospds> --predictions <path.csv> --out <path.md>\n"
        "                 [--required-eta <float>] [--min-headroom-pct <float>] [--split-name <label>]\n"
        "                 [--train-views <path>]\n"
        "\n"
        "  --dataset            ground-truth dataset (schema v2 .nospds)\n"
        "  --predictions        HEADERLESS CSV, one 'viewId,axis,offset' row per held-out view\n"
        "  --out                markdown report path; written even when the gate fails\n"
        "  --required-eta       gate on mean eta (default 0.85)\n"
        "  --min-headroom-pct   headroom filter for population (b) in percent (default 1.0)\n"
        "  --eta-flat-rel-tol   per-view eta treats a view as flat when C_SAH - C_opt <=\n"
        "                       max(1e-6, tol * C_SAH) (default 0 = legacy absolute 1e-6)\n"
        "  --split-name         free-text label recorded in the report\n"
        "  --train-views        text file of TRAINING viewIds, one per line (first CSV field, '#' lines\n"
        "                       skipped). The best constant baseline is chosen on these views and scored\n"
        "                       on the evaluated views. Without it the constant is in-sample (warned).\n"
        "  --allow-unbound-forensics\n"
        "                       evaluate even when the predictions are not fingerprint-bound to\n"
        "                       --dataset; the report is stamped FORENSIC and the exit code is 6,\n"
        "                       never a gate pass\n"
        "\n"
        "The predictions CSV must carry '# train_dataset_sha256=<hex>' and\n"
        "'# eval_dataset_sha256=<hex>' comment lines (written by export_predictions.py);\n"
        "both must equal the SHA-256 of --dataset.\n"
        "\n"
        "exit codes: 0 gate pass, 1 gate fail, 2 usage error, 3 I/O or parse failure,\n"
        "            4 fingerprint mismatch (predictions not bound to --dataset),\n"
        "            6 forensic run (--allow-unbound-forensics; never a gate result)\n";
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
        } else if (arg == "--train-views") {
            if (!takeValue(i, opts.trainViews)) return 2;
        } else if (arg == "--required-eta") {
            std::string value;
            if (!takeValue(i, value) || !ParseFloatArg(value, opts.requiredEta)) return 2;
        } else if (arg == "--min-headroom-pct") {
            std::string value;
            if (!takeValue(i, value) || !ParseFloatArg(value, opts.minHeadroomPct)) return 2;
        } else if (arg == "--eta-flat-rel-tol") {
            std::string value;
            if (!takeValue(i, value) || !ParseFloatArg(value, opts.etaFlatRelTol) || opts.etaFlatRelTol < 0.0f) return 2;
        } else if (arg == "--allow-unbound-forensics") {
            opts.allowUnboundForensics = true;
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
    ss << "| etaPooled | " << Fixed(static_cast<float>(m.etaPooled), 4) << " |\n";
    ss << "| costRatio | " << Fixed(static_cast<float>(m.costRatio), 5) << " |\n";
    ss << "| oracleCostRatio | " << Fixed(static_cast<float>(m.oracleCostRatio), 5) << " |\n";
    ss << "| meanEta | " << Fixed(m.meanEta, 4) << " |\n";
    ss << "| medianEta | " << Fixed(m.medianEta, 4) << " |\n";
    ss << "| p10Eta | " << Fixed(m.p10Eta, 4) << " |\n";
    ss << "| p90Eta | " << Fixed(m.p90Eta, 4) << " |\n";
    ss << "| fractionNegativeEta | " << Fixed(m.fractionNegativeEta * 100.0f, 2) << " % |\n";
    ss << "| regressionCount | " << m.regressionCount << " |\n";
    ss << "| regressionPct | " << Fixed(m.regressionPct, 2) << " % |\n";
    ss << "| meanCostReductionPct | " << Fixed(m.meanCostReductionPct, 4) << " % |\n";
    if (m.negativeHeadroomCount > 0) {
        ss << "| negativeHeadroomCount | " << m.negativeHeadroomCount << " |\n";
    }
    ss << "| requiredEta | " << Fixed(requiredEta, 4) << " |\n";
    ss << "| verdict | " << (m.passesGate ? "PASS" : "FAIL") << " (etaPooled "
       << (m.etaPooled >= static_cast<double>(requiredEta) ? ">=" : "<") << " requiredEta && costRatio "
       << (m.costRatio < 1.0 ? "<" : ">=") << " 1.0) |\n";
    return ss.str();
}

void PrintPopulation(std::ostream& os, const std::string& title, const HeadroomMetrics& m,
                     float requiredEta) {
    os << title << "\n";
    if (m.totalViews == 0) {
        os << "  (0 views - no eta reported; averaging over zero views would be meaningless)\n";
        return;
    }
    os << "  totalViews          : " << m.totalViews << "\n"
       << "  etaPooled (GATE)    : " << Fixed(static_cast<float>(m.etaPooled), 4)
       << " (required >= " << Fixed(requiredEta, 4) << ")\n"
       << "  costRatio (GATE)    : " << Fixed(static_cast<float>(m.costRatio), 5)
       << " (required < 1.00000)\n"
       << "  oracleCostRatio     : " << Fixed(static_cast<float>(m.oracleCostRatio), 5) << "\n"
       << "  meanEta (diagnostic): " << Fixed(m.meanEta, 4) << "\n"
       << "  medianEta (diag)    : " << Fixed(m.medianEta, 4) << "\n"
       << "  p10Eta (diag)       : " << Fixed(m.p10Eta, 4) << "\n"
       << "  fractionNegEta(diag): " << Fixed(m.fractionNegativeEta * 100.0f, 2) << " %\n"
       << "  regressionCount     : " << m.regressionCount << " (" << Fixed(m.regressionPct, 2) << " %)\n"
       << "  verdict             : " << (m.passesGate ? "PASS" : "FAIL") << " (etaPooled "
       << (m.etaPooled >= static_cast<double>(requiredEta) ? ">=" : "<") << " requiredEta && costRatio "
       << (m.costRatio < 1.0 ? "<" : ">=") << " 1.0)\n";
}

/// Value of a `key=value` token found in the CSV's '#' comment lines, or "".
std::string CommentValue(const std::string& csv, const std::string& key) {
    std::istringstream in(csv);
    std::string line;
    const std::string needle = key + "=";
    while (std::getline(in, line)) {
        if (line.empty() || line[0] != '#') continue;
        std::istringstream tokens(line.substr(1));
        std::string tok;
        while (tokens >> tok) {
            if (tok.rfind(needle, 0) == 0) return tok.substr(needle.size());
        }
    }
    return {};
}

/// Training viewIds from --train-views: the first comma/space-separated field of
/// each non-blank, non-'#' line. Returns false when the file cannot be opened or
/// a field is not an unsigned 32-bit integer.
bool LoadTrainViewIds(const std::string& path, std::unordered_set<std::uint32_t>& ids) {
    std::ifstream in(path);
    if (!in.is_open()) return false;
    std::string line;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#') continue;
        for (char& c : line) {
            if (c == ',') c = ' ';
        }
        std::istringstream tokens(line);
        std::string tok;
        if (!(tokens >> tok)) continue;
        try {
            std::size_t pos = 0;
            const unsigned long value = std::stoul(tok, &pos);
            if (pos != tok.size() || value > 0xFFFFFFFFul) return false;
            ids.insert(static_cast<std::uint32_t>(value));
        } catch (...) {
            return false;
        }
    }
    return true;
}

/// Fingerprint binding between a predictions file and the evaluated dataset.
struct Binding {
    std::string datasetSha;  ///< SHA-256 of --dataset, computed here
    std::string trainSha;    ///< from '# train_dataset_sha256=' (checkpoint's training data)
    std::string evalSha;     ///< from '# eval_dataset_sha256=' (what the exporter evaluated on)
    std::string status;      ///< MATCH | UNBOUND | MISMATCH
    std::string reason;
};

Binding CheckBinding(const std::string& datasetSha, const std::string& csv) {
    Binding b;
    b.datasetSha = datasetSha;
    b.trainSha = CommentValue(csv, "train_dataset_sha256");
    b.evalSha = CommentValue(csv, "eval_dataset_sha256");
    if (b.trainSha.empty() || b.evalSha.empty()) {
        b.status = "UNBOUND";
        b.reason = "predictions CSV carries no train_dataset_sha256 / eval_dataset_sha256 comment "
                   "lines (exported before dataset-fingerprint-chain, or by another tool)";
    } else if (b.evalSha != datasetSha) {
        b.status = "MISMATCH";
        b.reason = "predictions were exported against a different dataset (eval_dataset_sha256 != "
                   "SHA-256 of --dataset)";
    } else if (b.trainSha != datasetSha) {
        b.status = "MISMATCH";
        b.reason = "the checkpoint was trained on a different dataset (train_dataset_sha256 != "
                   "SHA-256 of --dataset)";
    } else {
        b.status = "MATCH";
    }
    return b;
}

std::string ProvenanceMarkdown(const Binding& b) {
    std::ostringstream ss;
    ss << "## Provenance (dataset-fingerprint-chain)\n\n";
    ss << "| Field | SHA-256 |\n|---|---|\n";
    ss << "| evaluated dataset (computed) | `" << b.datasetSha << "` |\n";
    ss << "| checkpoint training dataset (CSV) | `" << (b.trainSha.empty() ? "(absent)" : b.trainSha) << "` |\n";
    ss << "| exporter evaluation dataset (CSV) | `" << (b.evalSha.empty() ? "(absent)" : b.evalSha) << "` |\n";
    ss << "| **fingerprint** | **" << b.status << "** |\n";
    if (!b.reason.empty()) ss << "\n" << b.reason << "\n";
    return ss.str();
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

    // --- Fingerprint binding (dataset-fingerprint-chain). -------------------
    // Refuse to produce a gate result unless the predictions were made by a
    // checkpoint trained on, and exported against, THIS dataset file.
    std::string datasetSha;
    std::string shaError;
    if (!nosp::spatial::ComputeFileSha256Hex(opts.dataset, datasetSha, &shaError)) {
        std::cerr << "nosp_eval: cannot hash dataset: " << shaError << "\n";
        return kExitIo;
    }
    const Binding binding = CheckBinding(datasetSha, predBuffer.str());
    const bool forensic = binding.status != "MATCH";
    if (forensic && !opts.allowUnboundForensics) {
        std::cerr << "nosp_eval: FINGERPRINT " << binding.status << ": " << binding.reason << "\n"
                  << "nosp_eval:   dataset sha256         " << binding.datasetSha << "\n"
                  << "nosp_eval:   train_dataset_sha256   "
                  << (binding.trainSha.empty() ? "(absent)" : binding.trainSha) << "\n"
                  << "nosp_eval:   eval_dataset_sha256    "
                  << (binding.evalSha.empty() ? "(absent)" : binding.evalSha) << "\n"
                  << "nosp_eval: no gate result produced (exit " << kExitFingerprintMismatch
                  << "); --allow-unbound-forensics evaluates anyway as a FORENSIC run\n";
        std::ofstream out(opts.out, std::ios::trunc);
        if (out.is_open()) {
            out << "# NOSP Offline Headroom Evaluation Report\n\n"
                << "**Exit Gate Status:** FINGERPRINT " << binding.status
                << " - no gate result was computed.\n\n"
                << ProvenanceMarkdown(binding) << "\n";
        }
        return kExitFingerprintMismatch;
    }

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
    evaluatorA.SetFlatRelTol(opts.etaFlatRelTol);
    evaluatorA.SetGroundTruth(populationA);
    const HeadroomMetrics metricsA = evaluatorA.Evaluate(predictions);

    HeadroomEvaluator evaluatorB(opts.requiredEta);
    evaluatorB.SetFlatRelTol(opts.etaFlatRelTol);
    evaluatorB.SetGroundTruth(populationB);
    const HeadroomMetrics metricsB = evaluatorB.Evaluate(predictions);

    const std::size_t rejectedHitsA = CountRejectedCandidateHits(populationA, predictions);
    const std::size_t rejectedHitsB = CountRejectedCandidateHits(populationB, predictions);

    // --- Baseline rows on the SAME views (headroom-ceiling-precheck). --------
    // The model's C/C_SAH next to oracle / best constant / random, so a gate
    // report can never again hide that a constant split beats the model.
    std::vector<DatasetRecord> popRecords;
    popRecords.reserve(matchedIndices.size());
    for (std::size_t idx : matchedIndices) popRecords.push_back(records[idx]);
    const nosp::spatial::AuditReport baselines =
        nosp::spatial::AuditHeadroom(popRecords, nosp::spatial::AuditConfig{});

    // --- Best constant cell: in-sample (reported only) vs chosen on training views.
    // baselines.bestConstant is chosen on the evaluated views (in-sample). It is kept
    // as best_const_in_sample. With --train-views the constant used downstream is
    // chosen on the training views and only scored on the evaluated views.
    const nosp::spatial::CellRow inSampleConst = baselines.bestConstant;
    nosp::spatial::CellRow activeConst = inSampleConst;
    bool constFromTrain = false;
    std::size_t trainViewCount = 0;
    std::size_t trainOverlapCount = 0;
    if (!opts.trainViews.empty()) {
        std::unordered_set<std::uint32_t> trainIds;
        if (!LoadTrainViewIds(opts.trainViews, trainIds)) {
            std::cerr << "nosp_eval: cannot read or parse --train-views file: " << opts.trainViews
                      << " (expected one unsigned integer viewId per line)\n";
            return kExitIo;
        }
        std::vector<DatasetRecord> trainRecords;
        for (const auto& rec : records) {
            if (trainIds.count(rec.pose.viewpointId) != 0) trainRecords.push_back(rec);
        }
        for (std::size_t idx : matchedIndices) {
            if (trainIds.count(records[idx].pose.viewpointId) != 0) ++trainOverlapCount;
        }
        trainViewCount = trainRecords.size();
        if (trainRecords.empty()) {
            std::cerr << "nosp_eval: --train-views matched no dataset record; no training constant can be chosen\n";
            return kExitIo;
        }
        const nosp::spatial::AuditReport trainAudit =
            nosp::spatial::AuditHeadroom(trainRecords, nosp::spatial::AuditConfig{});
        if (!trainAudit.bestConstant.valid) {
            std::cerr << "nosp_eval: no grid cell is finite on every training view; no training constant can be chosen\n";
            return kExitIo;
        }
        activeConst = trainAudit.bestConstant;
        activeConst.stats = nosp::spatial::CellRatioStats(popRecords, activeConst.index);
        constFromTrain = true;
        if (trainOverlapCount > 0) {
            std::cerr << "nosp_eval WARNING: " << trainOverlapCount
                      << " evaluated views also appear in --train-views (not held out)\n";
        }
    } else {
        std::cerr << "nosp_eval WARNING: in-sample best constant (no training split given); the constant "
                     "baseline is chosen on the evaluated views and is flattered. Pass --train-views <file>.\n";
    }

    std::vector<double> modelRatios;
    std::size_t modelNonFinite = 0;
    double modelMean = 0.0;

    // --- Outlier & degenerate view diagnostic (per-view eta symptom analysis) ---
    struct OutlierView {
        std::uint32_t viewId = 0;
        float sahCost = 0.0f;
        float optCost = 0.0f;
        float predCost = 0.0f;
        float headroom = 0.0f;
        float eta = 0.0f;
    };
    std::vector<OutlierView> outliers;
    std::size_t negativeHeadroomViews = 0;

    // eta-gate-conditioning: per-view costs for the headroom-band table.
    std::vector<float> condSah, condOpt, condPred, condConst;
    const int constIdx = activeConst.valid
        ? activeConst.axis * 51 + std::clamp(int(std::lround(double(activeConst.t) * 50.0)), 0, 50)
        : -1;

    {
        std::unordered_map<std::uint32_t, std::size_t> byId;
        for (std::size_t idx : matchedIndices) byId[records[idx].pose.viewpointId] = idx;
        for (const auto& pred : predictions) {
            const auto it = byId.find(pred.viewId);
            if (it == byId.end()) continue;
            const DatasetRecord& r = records[it->second];
            const int axis = std::clamp(int(pred.axis), 0, 2);
            const int off = std::clamp(int(std::lround(double(pred.offset) * 50.0)), 0, 50);
            const float c = r.costVector[axis * 51 + off];
            if (!std::isfinite(c) || !(r.sahCost > 0.0f)) { ++modelNonFinite; continue; }
            modelRatios.push_back(double(c) / double(r.sahCost));
            condSah.push_back(r.sahCost);
            condOpt.push_back(r.bestCost);
            condPred.push_back(c);
            condConst.push_back(constIdx >= 0 ? r.costVector[std::size_t(constIdx)]
                                              : std::numeric_limits<float>::quiet_NaN());

            const float head = r.sahCost - r.bestCost;
            if (head < -1e-5f) {
                ++negativeHeadroomViews;
            }
            const float eta = HeadroomEvaluator::ComputeEta(r.sahCost, r.bestCost, c);
            if (eta < -10.0f || (head <= 1e-4f && c > r.sahCost + 1e-4f)) {
                outliers.push_back({r.pose.viewpointId, r.sahCost, r.bestCost, c, head, eta});
            }
        }
    }
    modelMean = 0.0;
    for (double v : modelRatios) modelMean += v;
    if (!modelRatios.empty()) modelMean /= double(modelRatios.size());

    std::sort(outliers.begin(), outliers.end(), [](const OutlierView& a, const OutlierView& b) {
        return a.eta < b.eta;
    });

    if (negativeHeadroomViews > 0) {
        std::cerr << "nosp_eval WARNING: " << negativeHeadroomViews
                  << " views have C_SAH < C_opt (negative headroom)!\n";
    }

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

    if (!outliers.empty()) {
        std::cout << "\nOutlier / Degenerate Views Diagnostic (top "
                  << std::min<std::size_t>(outliers.size(), 5) << "):\n";
        for (std::size_t i = 0; i < std::min<std::size_t>(outliers.size(), 5); ++i) {
            const auto& o = outliers[i];
            std::cout << "  viewId " << o.viewId << ": C_SAH=" << Fixed(o.sahCost, 4)
                      << ", C_opt=" << Fixed(o.optCost, 4)
                      << ", C_pred=" << Fixed(o.predCost, 4)
                      << ", headroom=" << Fixed(o.headroom, 6)
                      << ", per-view eta=" << Fixed(o.eta, 2) << "\n";
        }
    }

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

    if (inSampleConst.valid) {
        std::cout << "best_const_in_sample: mean C/C_SAH " << Fixed(float(inSampleConst.stats.mean), 5)
                  << " (chosen on the evaluated views; reported only)\n";
    }
    if (constFromTrain) {
        std::cout << "best_const_train: chosen on " << trainViewCount
                  << " training views, mean C/C_SAH " << Fixed(float(activeConst.stats.mean), 5)
                  << " on the evaluated views (used as the constant baseline)\n";
    } else {
        std::cout << "in-sample best constant (no training split given) - the constant baseline is in-sample\n";
    }

    // --- Markdown report (written even when the gate fails). -----------------
    std::ostringstream md;
    const std::string modelName =
        "Model 1 Generalizer; split=" + splitLabel +
        "; requiredEta=" + Fixed(opts.requiredEta, 4) +
        "; predictions=" + opts.predictions;
    if (forensic) {
        md << "> **FORENSIC RUN - NOT A GATE RESULT.** The predictions are not fingerprint-bound "
              "to the evaluated dataset (" << binding.status << "); every number below describes "
              "a checkpoint graded on data it was not trained on.\n\n";
    }
    md << HeadroomEvaluator::FormatMarkdownReport(metricsA, modelName);
    md << "\n\n---\n\n";
    md << ProvenanceMarkdown(binding) << "\n";

    md << "## Run Parameters\n\n";
    md << "| Parameter | Value |\n";
    md << "|---|---|\n";
    md << "| dataset | `" << opts.dataset << "` |\n";
    md << "| predictions | `" << opts.predictions << "` |\n";
    md << "| report | `" << opts.out << "` |\n";
    md << "| split name | " << splitLabel << " |\n";
    md << "| required eta (authoritative M2 gate) | " << Fixed(opts.requiredEta, 4) << " |\n";
    md << "| min headroom pct (population b filter) | " << Fixed(opts.minHeadroomPct, 3) << " |\n";
    md << "| train views (best constant chosen on) | "
       << (constFromTrain ? "`" + opts.trainViews + "` (" + std::to_string(trainViewCount) + " records)"
                          : std::string("(none: in-sample constant)"))
       << " |\n";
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

    md << "## Baselines on the same views (headroom-ceiling-precheck)\n\n";
    md << "Mean C / C_SAH over population (a) (1.00000 = SAH, lower is better).\n\n";
    md << "| row | mean C/C_SAH | views |\n|---|---:|---:|\n";
    md << "| **model predictions** | **" << Fixed(float(modelMean), 5) << "** | " << modelRatios.size()
       << (modelNonFinite ? " (+" + std::to_string(modelNonFinite) + " on rejected cells)" : std::string())
       << " |\n";
    md << "| oracle (per-view best cell) | " << Fixed(float(baselines.oracle.mean), 5) << " | "
       << baselines.oracle.n << " |\n";
    const char* axisName[3] = { "X", "Y", "Z" };
    if (inSampleConst.valid) {
        md << "| best_const_in_sample (reported only; chosen on the evaluated views) ("
           << axisName[inSampleConst.axis] << ", t=" << Fixed(inSampleConst.t, 2) << ") | "
           << Fixed(float(inSampleConst.stats.mean), 5) << " | " << inSampleConst.stats.n << " |\n";
    }
    if (constFromTrain && activeConst.valid) {
        md << "| **best_const_train** (chosen on " << trainViewCount << " training views; scored on the "
              "evaluated views) (" << axisName[activeConst.axis] << ", t=" << Fixed(activeConst.t, 2) << ") | "
           << Fixed(float(activeConst.stats.mean), 5) << " | " << activeConst.stats.n << " |\n";
    }
    md << "| random finite cell (seed " << baselines.config.randomSeed << ") | "
       << Fixed(float(baselines.random.mean), 5) << " | " << baselines.random.n << " |\n";
    md << "| SAH | 1.00000 | " << popRecords.size() << " |\n\n";
    if (!constFromTrain) {
        md << "**Warning: in-sample best constant (no training split given).** The constant baseline above "
              "was chosen on the evaluated views, which flatters it. Earlier reports used this same "
              "in-sample constant.\n\n";
    }
    if (activeConst.valid && !modelRatios.empty()) {
        const double delta = (modelMean - activeConst.stats.mean) * 100.0;
        md << "**Model vs best constant cell (" << (constFromTrain ? "best_const_train" : "in-sample") << "):** "
           << (delta < 0.0 ? "BETTER" : "WORSE") << " by "
           << Fixed(float(std::fabs(delta)), 4) << " % of C_SAH. "
           << (delta < 0.0 ? "The model captures view-dependent headroom a fixed split cannot."
                           : "A pose-independent split does at least as well as the model.")
           << "\n\n";
    }

    md << HeadroomEvaluator::FormatEtaConditioning(
              HeadroomEvaluator::ComputeEtaConditioning(condSah, condOpt, condPred, condConst,
                                                        opts.etaFlatRelTol))
       << "\n";
    md << "Flat-view guard: relative tolerance " << opts.etaFlatRelTol
       << (opts.etaFlatRelTol > 0.0f ? "" : " (legacy absolute 1e-6)") << "; "
       << metricsA.flatGuardedCount << " / " << metricsA.totalViews
       << " population (a) views treated as flat (eta = 1 if C_pred <= C_SAH, else 0)";
    if (!metricsA.flatGuardedViews.empty()) {
        md << ". View ids";
        const std::size_t shown = std::min<std::size_t>(metricsA.flatGuardedViews.size(), 20);
        for (std::size_t i = 0; i < shown; ++i) md << (i ? ", " : ": ") << metricsA.flatGuardedViews[i];
        if (metricsA.flatGuardedViews.size() > shown) {
            md << " (+" << (metricsA.flatGuardedViews.size() - shown) << " more)";
        }
    }
    md << ".\n\n";

    md << PopulationMarkdown(titleA, metricsA, opts.requiredEta, /*isGatePopulation=*/true) << "\n\n";
    md << PopulationMarkdown(titleB, metricsB, opts.requiredEta, /*isGatePopulation=*/false) << "\n\n";

    if (!outliers.empty()) {
        md << "### Outlier / Degenerate Views Diagnostic\n\n";
        md << "Top views with severe negative eta or degenerate near-zero headroom causing arithmetic per-view mean instability:\n\n";
        md << "| viewId | C_SAH | C_opt | C_pred | headroom (C_SAH - C_opt) | per-view eta |\n";
        md << "|---|---:|---:|---:|---:|---:|\n";
        for (std::size_t i = 0; i < std::min<std::size_t>(outliers.size(), 10); ++i) {
            const auto& o = outliers[i];
            md << "| " << o.viewId << " | " << Fixed(o.sahCost, 4) << " | " << Fixed(o.optCost, 4)
               << " | " << Fixed(o.predCost, 4) << " | " << Fixed(o.headroom, 6) << " | "
               << Fixed(o.eta, 2) << " |\n";
        }
        md << "\n";
    }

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
    md << "1. Gate metric: Pooled efficiency ratio etaPooled = sum(C_SAH - C_pred) / sum(C_SAH - C_opt) "
          "and costRatio = sum(C_pred) / sum(C_SAH) < 1.0. This aggregates total work across views, "
          "avoiding Cauchy-like distortion from thin denominators in per-view ratios.\n";
    md << "2. Diagnostic per-view eta: Evaluated on population (b) (headroom >= "
       << Fixed(opts.minHeadroomPct, 3) << "%). Reported as median and P10 worst-decile rather than "
          "unclamped arithmetic mean.\n";
    md << "3. Degenerate views: Views where C_SAH - C_opt <= 1e-6 have virtually zero headroom; a tiny "
          "prediction offset can create extreme per-view ratios (e.g. -84,000). The outlier table above logs these cases.\n";
    md << "4. Rejected candidates: the dataset stores rejected grid candidates as +inf, and the "
          "evaluator's grid lookup returns them unchanged, so a prediction that lands on one scores "
          "eta = -inf and makes costRatio = +inf. This run: " << rejectedHitsA << " / "
       << metricsA.totalViews << " rows in population (a), " << rejectedHitsB << " / "
       << metricsB.totalViews << " in population (b).\n";
    if (negativeHeadroomViews > 0) {
        md << "5. Negative headroom: " << negativeHeadroomViews << " views have C_SAH < C_opt in the raw dataset.\n";
    }
    md << "\n";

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

    if (forensic) {
        std::cout << "FORENSIC RUN (fingerprint " << binding.status
                  << ") - not a gate result (exit code " << kExitForensic << ")\n";
        return kExitForensic;
    }

    const bool passes = metricsA.passesGate;
    std::cout << "M2 GATE (population a, required eta " << Fixed(opts.requiredEta, 4)
              << "): " << (passes ? "PASS" : "FAIL") << "  (exit code " << (passes ? 0 : 1) << ")\n";
    std::cout << "  etaPooled = " << Fixed(static_cast<float>(metricsA.etaPooled), 4)
              << " (required >= " << Fixed(opts.requiredEta, 4) << ")\n";
    std::cout << "  costRatio = " << Fixed(static_cast<float>(metricsA.costRatio), 5)
              << " (required < 1.00000)\n";
    std::cout << "  oracleCostRatio = " << Fixed(static_cast<float>(metricsA.oracleCostRatio), 5) << "\n";
    if (!passes) {
        std::cout << "NOTE: population (b) median eta = "
                  << (metricsB.totalViews > 0 ? Fixed(metricsB.medianEta, 4) : std::string("n/a"))
                  << ", P10 = "
                  << (metricsB.totalViews > 0 ? Fixed(metricsB.p10Eta, 4) : std::string("n/a"))
                  << " over " << metricsB.totalViews
                  << " views with headroom >= " << Fixed(opts.minHeadroomPct, 3) << " %\n";
    }
    if (!std::isfinite(metricsA.meanEta)) {
        std::cout << "NOTE: meanEta is non-finite because " << rejectedHitsA
                  << " prediction row(s) landed on a rejected (+inf) candidate slot - see the "
                     "rejected-candidate diagnostic above.\n";
    }
    return passes ? kExitGatePass : kExitGateFail;
}

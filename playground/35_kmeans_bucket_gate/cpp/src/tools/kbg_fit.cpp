// k-means Bucket Gate (idea 35), Stage 2 Item 8: fit tool.
//
//   kbg_fit --train train.nospdsb --config gate.json --grid full|quick --out-dir DIR [--threads T]
//
// Reads the training dataset only (SelectTrainRows refuses held-out scenes S08, S09, S10). Runs the calibration on the
// named grid and the k = 1 control on the "control" grid. A nothing-feasible grid still writes a gate, with
// forceAllRunModel = true, the grid's smallest k and median thresholds.
//
// Outputs in DIR (all deterministic): gate.nospkbg, gate_k1.nospkbg, calibration.csv, calibration_k1.csv,
// clusters.csv, calibration.json.
// Exit codes: 0 ok, 1 error or usage.
#include "nosp/dsb/DsbDatasetFile.hpp"
#include "nosp/kbg/ClusterLabels.hpp"
#include "nosp/kbg/GateCalibration.hpp"
#include "nosp/kbg/KMeans.hpp"
#include "nosp/kbg/KbgFile.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"

#include <nlohmann/json.hpp>

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <exception>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <map>
#include <span>
#include <sstream>
#include <string>
#include <thread>
#include <utility>
#include <vector>

namespace fs = std::filesystem;
using namespace nosp;
using namespace nosp::kbg;

namespace {

// ---------------------------------------------------------------------------------------------
// Arguments
// ---------------------------------------------------------------------------------------------
struct Args {
    std::map<std::string, std::string> kv;
    bool Has(const std::string& k) const { return kv.count(k) != 0; }
    std::string Get(const std::string& k, const std::string& d = "") const {
        const auto it = kv.find(k);
        return it == kv.end() ? d : it->second;
    }
};

bool Parse(int argc, char** argv, Args& a, std::string& err) {
    static const char* const kKnown[] = {"config", "grid", "out-dir", "threads", "train"};
    for (int i = 1; i < argc; ++i) {
        const std::string k = argv[i];
        if (k.rfind("--", 0) != 0 || i + 1 >= argc) { err = "bad argument: " + k; return false; }
        // Unknown flags are refused, as dsb_bench does: a mistyped one would otherwise be ignored silently.
        const std::string key = k.substr(2);
        if (std::find(std::begin(kKnown), std::end(kKnown), key) == std::end(kKnown)) { err = "unknown flag: " + k; return false; }
        a.kv[key] = argv[++i];
    }
    return true;
}

int Fail(const std::string& m) {
    std::fprintf(stderr, "kbg_fit: %s\n", m.c_str());
    return 1;
}

// Same number format as dsb_bench.
std::string Num(double v) {
    if (std::isinf(v)) return v > 0 ? "inf" : "-inf";   // an unbounded regret on an infeasible calibration row
    if (!std::isfinite(v)) return "nan";
    char b[48];
    std::snprintf(b, sizeof b, "%.12g", v);
    return b;
}

bool WriteFile(const fs::path& p, const std::string& text, std::string& err) {
    std::ofstream f(p, std::ios::binary | std::ios::trunc);
    if (!f) { err = "cannot write " + p.string(); return false; }
    f << text;
    if (!f) { err = "write failed: " + p.string(); return false; }
    return true;
}

// ---------------------------------------------------------------------------------------------
// Config (strict: every key must exist)
// ---------------------------------------------------------------------------------------------
struct Config {
    KMeansConfig km;
    GateThresholds labels;
    CalibrationConstraint constraint;
    CalibrationGrid full, quick, control;
};

bool ReadGrid(const nlohmann::json& g, CalibrationGrid& out) {
    out.k = g.at("k").get<std::vector<std::uint32_t>>();
    out.staticGainMax = g.at("static_gain_max").get<std::vector<double>>();
    out.paramRegretMax = g.at("param_regret_max").get<std::vector<double>>();
    out.radiusQuantile = g.at("radius_quantile").get<std::vector<double>>();
    return !out.k.empty() && !out.staticGainMax.empty() && !out.paramRegretMax.empty() && !out.radiusQuantile.empty();
}

bool LoadConfig(const fs::path& path, Config& cfg, std::string& err) {
    std::ifstream f(path);
    if (!f) { err = "cannot open config " + path.string(); return false; }
    const nlohmann::json root = nlohmann::json::parse(f, nullptr, false);
    if (root.is_discarded()) { err = "config is not valid JSON: " + path.string(); return false; }
    try {
        if (root.at("schema").get<std::string>() != "kbg-gate-config-v1") { err = "config schema is not kbg-gate-config-v1"; return false; }
        const nlohmann::json& km = root.at("kmeans");
        cfg.km.restarts = km.at("restarts").get<std::uint32_t>();
        cfg.km.maxIterations = km.at("max_iterations").get<std::uint32_t>();
        cfg.km.seed = km.at("seed").get<std::uint64_t>();
        const nlohmann::json& lb = root.at("labels");
        cfg.labels.minRows = lb.at("min_rows").get<std::uint32_t>();
        cfg.labels.minBases = lb.at("min_bases").get<std::uint32_t>();
        const nlohmann::json& cs = root.at("constraint");
        cfg.constraint.pooledRegretMax = cs.at("pooled_regret_max").get<double>();
        cfg.constraint.worstFoldRegretMax = cs.at("worst_fold_regret_max").get<double>();
        const nlohmann::json& grids = root.at("grid");
        if (!ReadGrid(grids.at("full"), cfg.full)) { err = "grid.full has an empty dimension"; return false; }
        if (!ReadGrid(grids.at("quick"), cfg.quick)) { err = "grid.quick has an empty dimension"; return false; }
        if (!ReadGrid(grids.at("control"), cfg.control)) { err = "grid.control has an empty dimension"; return false; }
    } catch (const std::exception& e) {
        err = std::string("config: ") + e.what();
        return false;
    }
    return true;
}

// ---------------------------------------------------------------------------------------------
// Fit
// ---------------------------------------------------------------------------------------------
double MedianOf(std::vector<double> v) { return QuantileLower(v, 0.5); }

// Calibrated gate when something is feasible; otherwise the nothing-feasible gate (all T2, smallest k, median thresholds).
bool FitGate(std::span<const dsb::DsbRow* const> rows, const CalibrationGrid& grid, const Config& cfg, unsigned threads,
             KbgModel& out, CalibrationResult& cal, std::string& err) {
    if (!Calibrate(rows, grid, cfg.constraint, cfg.km, cfg.labels, threads, cal, err)) return false;
    if (cal.anyFeasible) return FitFinalGate(rows, cal.chosen.k, cal.chosen.th, cfg.km, false, out, err);
    if (grid.k.empty()) { err = "empty grid"; return false; }
    GateThresholds th = cfg.labels;
    th.staticGainMax = MedianOf(grid.staticGainMax);
    th.paramRegretMax = MedianOf(grid.paramRegretMax);
    th.radiusQuantile = MedianOf(grid.radiusQuantile);
    const std::uint32_t k = *std::min_element(grid.k.begin(), grid.k.end());
    return FitFinalGate(rows, k, th, cfg.km, true, out, err);
}

bool ReadFileBytes(const fs::path& p, std::vector<std::uint8_t>& out) {
    std::ifstream f(p, std::ios::binary);
    if (!f) return false;
    out.assign(std::istreambuf_iterator<char>(f), std::istreambuf_iterator<char>());
    return true;
}

// SHA-256 of the file bytes, hex -> 32 bytes (the same hex-to-bytes as dsb::HashText, applied to the digest itself).
bool ShaOfBytes(const std::vector<std::uint8_t>& bytes, std::array<std::uint8_t, 32>& out, std::string& err) {
    const std::string hex = spatial::ComputeSha256Hex(std::span<const std::uint8_t>(bytes.data(), bytes.size()));
    if (hex.size() != 64) { err = "SHA-256 digest has the wrong length"; return false; }
    for (std::size_t i = 0; i < 32; ++i)
        out[i] = static_cast<std::uint8_t>(std::stoul(hex.substr(2 * i, 2), nullptr, 16));
    return true;
}

// ---------------------------------------------------------------------------------------------
// Outputs
// ---------------------------------------------------------------------------------------------
std::string CalibrationCsv(const CalibrationResult& r) {
    std::ostringstream f;
    f << "k,static_gain_max,param_regret_max,radius_quantile,skip_rate,pooled_regret,worst_fold_regret,t0,t1,t2,feasible\n";
    for (const CalibrationRow& row : r.rows) {
        f << row.k << ',' << Num(row.th.staticGainMax) << ',' << Num(row.th.paramRegretMax) << ','
          << Num(row.th.radiusQuantile) << ',' << Num(row.skipRate) << ',' << Num(row.pooledRegret) << ','
          << Num(row.worstFoldRegret) << ',' << row.t0 << ',' << row.t1 << ',' << row.t2 << ','
          << (row.feasible ? 1 : 0) << '\n';
    }
    return f.str();
}

void AppendClusters(std::ostringstream& f, const char* gate, const KbgModel& m) {
    for (std::size_t i = 0; i < m.clusters.size(); ++i) {
        const ClusterRecord& c = m.clusters[i];
        f << gate << ',' << i << ',' << c.rows << ',' << c.bases << ',' << Num(c.radius) << ',' << int(c.tier) << ','
          << c.candidateId << ',' << Num(c.gainMean) << ',' << Num(c.gainP90) << ',' << Num(c.regretP90) << ','
          << Num(c.cullRatioMean) << '\n';
    }
}

nlohmann::json ChosenJson(const CalibrationRow& r) {
    nlohmann::json j;
    j["k"] = r.k;
    j["static_gain_max"] = r.th.staticGainMax;
    j["param_regret_max"] = r.th.paramRegretMax;
    j["radius_quantile"] = r.th.radiusQuantile;
    j["skip_rate"] = r.skipRate;
    j["pooled_regret"] = r.pooledRegret;
    j["worst_fold_regret"] = r.worstFoldRegret;
    return j;
}

} // namespace

int main(int argc, char** argv) {
    try {
        Args a;
        std::string err;
        if (!Parse(argc, argv, a, err)) return Fail(err);
        for (const char* k : {"train", "config", "grid", "out-dir"})
            if (!a.Has(k)) return Fail(std::string("--") + k + " is required");
        const std::string gridName = a.Get("grid");
        if (gridName != "full" && gridName != "quick") return Fail("--grid takes full or quick");

        const unsigned hw = std::max(1u, std::thread::hardware_concurrency());
        const unsigned threads = a.Has("threads") ? std::max(1u, static_cast<unsigned>(std::stoul(a.Get("threads"))))
                                                  : std::min(hw, 2u);

        Config cfg;
        if (!LoadConfig(a.Get("config"), cfg, err)) return Fail(err);
        const CalibrationGrid& sel = gridName == "full" ? cfg.full : cfg.quick;

        const fs::path trainPath = a.Get("train");
        std::vector<std::uint8_t> bytes;
        if (!ReadFileBytes(trainPath, bytes)) return Fail("cannot read " + trainPath.string());
        std::array<std::uint8_t, 32> sha{};
        if (!ShaOfBytes(bytes, sha, err)) return Fail(err);

        dsb::DsbDataset ds;
        if (!dsb::LoadDsbDataset(trainPath, ds, err)) return Fail(trainPath.string() + ": " + err);
        std::vector<const dsb::DsbRow*> rows;
        if (!SelectTrainRows(ds, rows, err)) return Fail(err);
        const std::span<const dsb::DsbRow* const> rowSpan(rows);

        const fs::path outDir = a.Get("out-dir");
        fs::create_directories(outDir);

        KbgModel gate, control;
        CalibrationResult calGate, calControl;
        if (!FitGate(rowSpan, sel, cfg, threads, gate, calGate, err)) return Fail("gate: " + err);
        if (!FitGate(rowSpan, cfg.control, cfg, threads, control, calControl, err)) return Fail("control: " + err);
        gate.trainDatasetSha256 = sha;
        gate.trainConfigHash = ds.configHash;
        control.trainDatasetSha256 = sha;
        control.trainConfigHash = ds.configHash;

        if (!SaveKbg(outDir / "gate.nospkbg", gate, err)) return Fail(err);
        if (!SaveKbg(outDir / "gate_k1.nospkbg", control, err)) return Fail(err);
        if (!WriteFile(outDir / "calibration.csv", CalibrationCsv(calGate), err)) return Fail(err);
        if (!WriteFile(outDir / "calibration_k1.csv", CalibrationCsv(calControl), err)) return Fail(err);

        std::ostringstream clusters;
        clusters << "gate,cluster,rows,bases,radius,tier,candidate_id,gain_mean,gain_p90,regret_p90,cull_ratio_mean\n";
        AppendClusters(clusters, "gate", gate);
        AppendClusters(clusters, "k1", control);
        if (!WriteFile(outDir / "clusters.csv", clusters.str(), err)) return Fail(err);

        nlohmann::json j;
        j["schema"] = "kbg-fit-v1";
        j["any_feasible"] = calGate.anyFeasible;
        j["chosen"] = calGate.anyFeasible ? ChosenJson(calGate.chosen) : nlohmann::json(nullptr);
        j["control_any_feasible"] = calControl.anyFeasible;
        j["control_chosen"] = calControl.anyFeasible ? ChosenJson(calControl.chosen) : nlohmann::json(nullptr);
        j["train_rows"] = rows.size();
        if (!WriteFile(outDir / "calibration.json", j.dump(2) + "\n", err)) return Fail(err);

        std::printf("kbg_fit: train_rows=%zu any_feasible=%d control_any_feasible=%d threads=%u -> %s\n", rows.size(),
                    calGate.anyFeasible ? 1 : 0, calControl.anyFeasible ? 1 : 0, threads, outDir.string().c_str());
        return 0;
    } catch (const std::exception& e) {
        return Fail(e.what());
    }
}

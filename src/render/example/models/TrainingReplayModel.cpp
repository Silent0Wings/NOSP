// TrainingReplayModel -- see include/nosp/render/example/models/TrainingReplayModel.hpp.
//
// REAL FILES ONLY. Everything this model reports comes from disk:
//   * `config.yaml`, `manifest.json`, `summary.json` of the run directory;
//   * `metrics.csv` when the run has one (the per-epoch series);
//   * `.ignore/benchmark_results/m2_predictions_*.csv` (held-out predictions,
//     matched to the run by the `# checkpoint=` comment) and the `.nospds`
//     dataset those predictions were made on (ground-truth labels);
//   * `assets/neural/nosp_model2_lut.onnx` (its SHA-256 and its `nosp.*` stamps).
// No number is invented: a missing series is reported as an explicit
// "unavailable" state, never replaced by a fabricated curve.

#include "nosp/render/example/models/TrainingReplayModel.hpp"
#include "nosp/neural/OnnxMetadata.hpp"

#include "nosp/render/example/FileUtil.hpp"

#include "nosp/render/MeshAsset.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"

#include <algorithm>
#include <vector>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <limits>
#include <ostream>
#include <span>
#include <sstream>
#include <string_view>
#include <system_error>

namespace nosp::render::example {
namespace {

using nosp::spatial::DatasetRecord;

std::string Trim(std::string_view text) {
    std::size_t begin = 0;
    std::size_t end = text.size();
    while (begin < end && (text[begin] == ' ' || text[begin] == '\t')) ++begin;
    while (end > begin && (text[end - 1] == ' ' || text[end - 1] == '\t' || text[end - 1] == '\r')) {
        --end;
    }
    return std::string(text.substr(begin, end - begin));
}

std::string Unquote(const std::string& text) {
    if (text.size() >= 2 &&
        ((text.front() == '"' && text.back() == '"') ||
         (text.front() == '\'' && text.back() == '\''))) {
        return text.substr(1, text.size() - 2);
    }
    return text;
}

std::string ReplaceBackslashes(std::string text) {
    for (char& c : text) {
        if (c == '\\') c = '/';
    }
    return text;
}

/// Repository-relative DIRECTORY resolution: `ResolveAssetPath` accepts only
/// regular files, and a run root is a directory. Walks up from the working
/// directory, exactly as `ResolveAssetPath` does, and returns "" when no ancestor
/// holds the directory.
std::string ResolveRepoDirectory(const std::string& relativePath) {
    if (relativePath.empty()) return {};
    std::error_code ec;
    std::filesystem::path dir = std::filesystem::current_path(ec);
    if (ec) return {};
    for (;;) {
        const std::filesystem::path candidate = dir / relativePath;
        if (std::filesystem::is_directory(candidate, ec)) return candidate.string();
        ec.clear();
        const std::filesystem::path parent = dir.parent_path();
        if (parent.empty() || parent == dir) break;
        dir = parent;
    }
    return {};
}

/// True when `haystack` contains `needle` is not needed here; see the small
/// helpers above.

// ---------------------------------------------------------------------------
// A deliberately small reader for the two JSON files a run directory carries.
// The repository has no JSON library in C++; these helpers read ONE named value
// out of a flat key and never guess: a missing key leaves the output untouched.
// ---------------------------------------------------------------------------

std::size_t SkipWhitespace(const std::string& text, std::size_t pos) {
    while (pos < text.size() &&
           (text[pos] == ' ' || text[pos] == '\t' || text[pos] == '\n' || text[pos] == '\r')) {
        ++pos;
    }
    return pos;
}

/// Position of the value that follows `"key" :`, or npos.
std::size_t FindJsonValue(const std::string& text, const std::string& key) {
    const std::string needle = "\"" + key + "\"";
    std::size_t pos = 0;
    while ((pos = text.find(needle, pos)) != std::string::npos) {
        std::size_t cursor = SkipWhitespace(text, pos + needle.size());
        if (cursor < text.size() && text[cursor] == ':') {
            return SkipWhitespace(text, cursor + 1);
        }
        pos += needle.size();
    }
    return std::string::npos;
}

bool ExtractJsonString(const std::string& text, const std::string& key, std::string& out) {
    const std::size_t value = FindJsonValue(text, key);
    if (value == std::string::npos || value >= text.size() || text[value] != '"') return false;
    std::string result;
    std::size_t cursor = value + 1;
    while (cursor < text.size()) {
        const char c = text[cursor];
        if (c == '\\' && cursor + 1 < text.size()) {
            result.push_back(text[cursor + 1]);
            cursor += 2;
            continue;
        }
        if (c == '"') {
            out = result;
            return true;
        }
        result.push_back(c);
        ++cursor;
    }
    return false;
}

bool ExtractJsonBool(const std::string& text, const std::string& key, bool& out) {
    const std::size_t value = FindJsonValue(text, key);
    if (value == std::string::npos) return false;
    if (text.compare(value, 4, "true") == 0) {
        out = true;
        return true;
    }
    if (text.compare(value, 5, "false") == 0) {
        out = false;
        return true;
    }
    return false;
}

bool ExtractJsonNumber(const std::string& text, const std::string& key, double& out) {
    const std::size_t value = FindJsonValue(text, key);
    if (value == std::string::npos || value >= text.size()) return false;
    char* end = nullptr;
    const double parsed = std::strtod(text.c_str() + value, &end);
    if (end == text.c_str() + value) return false;
    out = parsed;
    return true;
}

/// The substring of the OBJECT that follows `"key" :`, braces balanced and
/// string literals respected, or an empty string.
std::string ExtractJsonObject(const std::string& text, const std::string& key) {
    const std::size_t value = FindJsonValue(text, key);
    if (value == std::string::npos || value >= text.size() || text[value] != '{') return {};
    int depth = 0;
    bool inString = false;
    for (std::size_t cursor = value; cursor < text.size(); ++cursor) {
        const char c = text[cursor];
        if (inString) {
            if (c == '\\') {
                ++cursor;
            } else if (c == '"') {
                inString = false;
            }
            continue;
        }
        if (c == '"') {
            inString = true;
        } else if (c == '{') {
            ++depth;
        } else if (c == '}') {
            --depth;
            if (depth == 0) return text.substr(value, cursor - value + 1);
        }
    }
    return {};
}

// ---------------------------------------------------------------------------
// A deliberately small reader for the resolved training config's YAML echo.
// ---------------------------------------------------------------------------

struct YamlEntry {
    std::string key;   ///< dotted path, e.g. "data.dataset"
    std::string value;
};

std::vector<YamlEntry> ParseYaml(const std::string& text) {
    std::vector<YamlEntry> entries;
    std::vector<std::pair<int, std::string>> stack; // (indent, key)
    std::istringstream in(text);
    std::string line;
    while (std::getline(in, line)) {
        std::string cleaned = line;
        if (!cleaned.empty() && cleaned.back() == '\r') cleaned.pop_back();
        std::size_t firstNonSpace = 0;
        while (firstNonSpace < cleaned.size() && cleaned[firstNonSpace] == ' ') ++firstNonSpace;
        if (firstNonSpace >= cleaned.size() || cleaned[firstNonSpace] == '#') continue;
        const std::size_t colon = cleaned.find(':', firstNonSpace);
        if (colon == std::string::npos) continue;
        const int indent = static_cast<int>(firstNonSpace);
        const std::string key = Trim(std::string_view(cleaned).substr(firstNonSpace,
                                                                     colon - firstNonSpace));
        const std::string value = Trim(std::string_view(cleaned).substr(colon + 1));
        if (key.empty()) continue;

        while (!stack.empty() && stack.back().first >= indent) stack.pop_back();
        std::string dotted;
        for (const auto& frame : stack) {
            if (!dotted.empty()) dotted.push_back('.');
            dotted += frame.second;
        }
        if (!dotted.empty()) dotted.push_back('.');
        dotted += key;

        if (value.empty()) {
            stack.emplace_back(indent, key);
        } else {
            entries.push_back(YamlEntry{ dotted, Unquote(value) });
        }
    }
    return entries;
}

std::string YamlLookup(const std::vector<YamlEntry>& entries, const std::string& key) {
    for (const YamlEntry& entry : entries) {
        if (entry.key == key) return entry.value;
    }
    return {};
}

int ToInt(const std::string& text, int fallback = 0) {
    if (text.empty()) return fallback;
    char* end = nullptr;
    const long value = std::strtol(text.c_str(), &end, 10);
    if (end == text.c_str()) return fallback;
    return static_cast<int>(value);
}

std::uint64_t ToU64(const std::string& text, std::uint64_t fallback = 0) {
    if (text.empty()) return fallback;
    char* end = nullptr;
    const unsigned long long value = std::strtoull(text.c_str(), &end, 10);
    if (end == text.c_str()) return fallback;
    return static_cast<std::uint64_t>(value);
}

double ToDouble(const std::string& text, double fallback = 0.0) {
    if (text.empty()) return fallback;
    char* end = nullptr;
    const double value = std::strtod(text.c_str(), &end);
    if (end == text.c_str()) return fallback;
    return value;
}

std::vector<std::string> SplitCsvLine(const std::string& line) {
    std::vector<std::string> fields;
    std::string current;
    for (const char c : line) {
        if (c == ',') {
            fields.push_back(current);
            current.clear();
        } else if (c != '\r') {
            current.push_back(c);
        }
    }
    fields.push_back(current);
    return fields;
}

/// The `key=value` tokens of a `#`-comment line, e.g. `checkpoint=...`.
std::vector<std::pair<std::string, std::string>> CommentTokens(const std::string& line) {
    std::vector<std::pair<std::string, std::string>> tokens;
    std::istringstream in(line);
    std::string token;
    while (in >> token) {
        const std::size_t eq = token.find('=');
        if (eq == std::string::npos) continue;
        tokens.emplace_back(token.substr(0, eq), token.substr(eq + 1));
    }
    return tokens;
}

// ReadOnnxMetadataStamp: nosp/neural/OnnxMetadata.hpp (shared with nosp_runtime_replay).
using nosp::neural::ReadOnnxMetadataStamp;

/// The trailing `YYYYMMDD-HHMMSS` of a run directory name, or "" when the name
/// does not end with one.
std::string RunTimestamp(const std::string& name) {
    constexpr std::size_t kLen = 15;
    if (name.size() < kLen) return {};
    const std::string stamp = name.substr(name.size() - kLen);
    for (std::size_t i = 0; i < kLen; ++i) {
        const char c = stamp[i];
        if (i == 8 ? c != '-' : (c < '0' || c > '9')) return {};
    }
    return stamp;
}

bool IsPredictionCsvName(const std::string& name) {
    return name.rfind("m2_predictions_", 0) == 0 && name.size() > 4 &&
           name.compare(name.size() - 4, 4, ".csv") == 0;
}

} // namespace

// ---------------------------------------------------------------------------
// Configuration
// ---------------------------------------------------------------------------

bool TrainingReplayModel::SetRunDirectory(std::string path) {
    if (path.empty()) return false;
    std::error_code ec;
    if (!std::filesystem::is_directory(path, ec)) return false;
    runDir_ = std::move(path);
    runName_ = std::filesystem::path(runDir_).filename().string();
    return true;
}

// ---------------------------------------------------------------------------
// IStepModel -- levels and navigation
// ---------------------------------------------------------------------------

std::size_t TrainingReplayModel::StepCount(std::uint32_t level) const {
    if (level == kLevelPerEpoch) {
        return epochSeriesAvailable_ ? std::max<std::size_t>(1, epochRows_.size()) : 1;
    }
    if (level == kLevelPerHeldOutView) {
        // Test seam (`HeldOutAbsenceFault::ExtraStep`): the unavailable level
        // lies about its step count, which `e09_held_out_absence_is_honest`
        // must catch.
        if (!heldOutAvailable_ && absenceFault_ == HeldOutAbsenceFault::ExtraStep) return 2;
        return heldOutAvailable_ ? std::max<std::size_t>(1, heldOut_.size()) : 1;
    }
    return 0;
}

std::string_view TrainingReplayModel::LevelName(std::uint32_t level) const {
    return (level == kLevelPerHeldOutView) ? std::string_view("per-held-out-view")
                                           : std::string_view("per-epoch");
}

void TrainingReplayModel::Reset() {
    level_ = kLevelPerEpoch;
    step_ = 0;
    revealedEpochs_ = 0;
    revealedHeldOut_ = 0;
}

void TrainingReplayModel::Apply(std::uint32_t level, std::size_t k) {
    level_ = level;
    step_ = k;
    // Each level is a function of its step alone. The held-out predictions come
    // from the FINISHED model, so on that level the whole curve is shown; on the
    // epoch level no prediction is shown yet. (Each level used to keep whatever
    // the other left behind: started on the held-out level, the curve was empty
    // and `e09_replay_reaches_last_epoch` went red with "0 of 49 epochs".)
    if (level == kLevelPerHeldOutView) {
        revealedHeldOut_ =
            heldOutAvailable_ ? std::min(k + 1, heldOut_.size()) : std::size_t{ 0 };
        revealedEpochs_ = epochSeriesAvailable_ ? epochRows_.size() : std::size_t{ 0 };
        return;
    }
    revealedHeldOut_ = 0;
    revealedEpochs_ =
        epochSeriesAvailable_ ? std::min(k + 1, epochRows_.size()) : std::size_t{ 0 };
}

std::int64_t TrainingReplayModel::CanonicalIndexOf(std::uint32_t level,
                                                   std::size_t k) const noexcept {
    (void)level;
    return static_cast<std::int64_t>(k);
}

StepInfo TrainingReplayModel::Describe(std::uint32_t level, std::size_t k) const {
    (void)k;
    if (level == kLevelPerHeldOutView) {
        return StepInfo{ "export",
                         "TrainingReplayModel::ReplayHeldOutView (exported predictions vs labels)",
                         level };
    }
    return StepInfo{ "train", "TrainingReplayModel::ReplayEpoch (metrics.csv row)", level };
}

// ---------------------------------------------------------------------------
// IExampleHost
// ---------------------------------------------------------------------------

bool TrainingReplayModel::SetMesh(nosp::render::MeshData&& mesh, std::string_view resolvedPath) {
    (void)mesh;
    meshFile_ = std::filesystem::path(std::string(resolvedPath)).filename().string();
    Load();
    return true;
}

void TrainingReplayModel::SetSeed(std::uint64_t seed) { seed_ = seed; }

// ---------------------------------------------------------------------------
// Loading
// ---------------------------------------------------------------------------

void TrainingReplayModel::Load() {
    loaded_ = false;

    if (runDir_.empty()) {
        // The newest run under the default root, by the `YYYYMMDD-HHMMSS`
        // timestamp the run names END with. Comparing whole names (as this used
        // to) let the config prefix decide: "model1_soft_ce_20261006-..." sorted
        // after "model1_cost_aware_20261009-..." and the older run was shown.
        const std::string root = ResolveRepoDirectory(kDefaultRunRoot);
        std::string best;
        std::string bestStamp;
        std::error_code ec;
        if (!root.empty()) {
            for (const auto& entry : std::filesystem::directory_iterator(root, ec)) {
                if (!entry.is_directory()) continue;
                const std::string name = entry.path().filename().string();
                const std::string stamp = RunTimestamp(name);
                if (stamp.empty()) continue;
                if (stamp > bestStamp || (stamp == bestStamp && name > best)) {
                    best = name;
                    bestStamp = stamp;
                }
            }
            if (!best.empty()) runDir_ = root + "/" + best;
        }
        if (!runDir_.empty()) {
            runName_ = std::filesystem::path(runDir_).filename().string();
        }
    }

    LoadRunFiles();
    LoadEpochSeries();
    LoadFingerprintChain();
    LoadHeldOutPredictions();
    ApplyHeldOutAbsenceFaultForTest();
    ComputeCurveRange();
    loaded_ = true;
    Reset();
}

void TrainingReplayModel::LoadRunFiles() {
    configStatus_ = "not read";
    summaryStatusLoad_ = "not read";
    manifestStatus_ = "not read";
    configName_.clear();
    datasetSpec_.clear();
    modelKind_.clear();
    monitor_.clear();
    summaryStatus_.clear();
    summaryConfigSha_.clear();
    summaryMonitor_.clear();
    summaryEpochsRun_ = 0;
    manifestDatasetPath_.clear();
    manifestSaysDatasetExists_ = false;
    manifestRecordsDatasetHash_ = false;
    manifestDatasetSha_.clear();
    createdUtc_.clear();
    if (runDir_.empty()) {
        configStatus_ = "no run directory";
        return;
    }

    // --- config.yaml (the resolved config echo) -----------------------------
    std::string configText;
    if (!ReadTextFile(runDir_ + "/config.yaml", configText)) {
        configStatus_ = "config.yaml missing";
    } else {
        const std::vector<YamlEntry> entries = ParseYaml(configText);
        configName_ = YamlLookup(entries, "name");
        configSeed_ = ToU64(YamlLookup(entries, "seed"));
        datasetSpec_ = YamlLookup(entries, "data.dataset");
        modelKind_ = YamlLookup(entries, "model.kind");
        hiddenWidth_ = ToInt(YamlLookup(entries, "model.hidden_width"));
        depth_ = ToInt(YamlLookup(entries, "model.depth"));
        fourierL_ = ToInt(YamlLookup(entries, "model.fourier_L"));
        lossKind_ = YamlLookup(entries, "loss.kind");
        configEpochs_ = ToInt(YamlLookup(entries, "optim.epochs"));
        patience_ = ToInt(YamlLookup(entries, "optim.patience"));
        monitor_ = YamlLookup(entries, "optim.monitor");
        configStatus_ = "loaded (" + std::to_string(entries.size()) + " keys)";
    }

    // --- summary.json -------------------------------------------------------
    std::string summaryText;
    if (!ReadTextFile(runDir_ + "/summary.json", summaryText)) {
        summaryStatusLoad_ = "summary.json missing";
    } else {
        std::string status;
        if (ExtractJsonString(summaryText, "status", status)) summaryStatus_ = status;
        std::string configSha;
        if (ExtractJsonString(summaryText, "config_sha256", configSha)) {
            summaryConfigSha_ = configSha;
        }
        std::string summaryMonitorText;
        if (ExtractJsonString(summaryText, "monitor", summaryMonitorText)) {
            summaryMonitor_ = summaryMonitorText;
        }
        double epochsRun = 0.0;
        if (ExtractJsonNumber(summaryText, "epochs_run", epochsRun)) {
            summaryEpochsRun_ = static_cast<std::size_t>(epochsRun < 0.0 ? 0.0 : epochsRun);
        }
        summaryStatusLoad_ = "loaded";
    }

    // --- manifest.json ------------------------------------------------------
    std::string manifestText;
    if (!ReadTextFile(runDir_ + "/manifest.json", manifestText)) {
        manifestStatus_ = "manifest.json missing";
    } else {
        const std::string dataset = ExtractJsonObject(manifestText, "dataset");
        if (dataset.empty()) {
            manifestStatus_ = "manifest.json carries no dataset object";
        } else {
            std::string path;
            if (ExtractJsonString(dataset, "path", path)) manifestDatasetPath_ = path;
            bool exists = false;
            if (ExtractJsonBool(dataset, "exists", exists)) manifestSaysDatasetExists_ = exists;
            std::string sha;
            if (ExtractJsonString(dataset, "sha256", sha) && sha.size() == 64) {
                manifestRecordsDatasetHash_ = true;
                manifestDatasetSha_ = sha;
            }
            manifestStatus_ = "loaded";
        }
        std::string created;
        if (ExtractJsonString(manifestText, "created_utc", created)) createdUtc_ = created;
    }
}

void TrainingReplayModel::LoadEpochSeries() {
    epochSeriesAvailable_ = false;
    epochRows_.clear();
    metricsColumns_.clear();
    epochUnavailableReason_ = kEpochUnavailable;
    metricsPath_ = runDir_.empty() ? std::string{} : runDir_ + "/metrics.csv";

    std::string text;
    if (metricsPath_.empty() || !ReadTextFile(metricsPath_, text)) {
        epochUnavailableReason_ = kEpochUnavailable;
        return;
    }

    std::istringstream in(text);
    std::string line;
    bool headerSeen = false;
    std::vector<std::size_t> columnIndex;
    while (std::getline(in, line)) {
        if (line.empty()) continue;
        const std::vector<std::string> fields = SplitCsvLine(line);
        if (!headerSeen) {
            metricsColumns_ = fields;
            headerSeen = true;
            const char* wanted[5] = { "epoch", "train_loss", "val_loss", "val_axis_accuracy",
                                      "val_expected_cost_ratio" };
            for (const char* name : wanted) {
                std::size_t index = metricsColumns_.size();
                for (std::size_t c = 0; c < metricsColumns_.size(); ++c) {
                    if (metricsColumns_[c] == name) {
                        index = c;
                        break;
                    }
                }
                columnIndex.push_back(index);
            }
            continue;
        }
        if (fields.size() < metricsColumns_.size()) continue;
        EpochRow row;
        row.epoch = static_cast<std::size_t>(ToDouble(fields[columnIndex[0]]));
        row.trainLoss = ToDouble(fields[columnIndex[1]]);
        row.valLoss = ToDouble(fields[columnIndex[2]]);
        row.valAxisAccuracy = ToDouble(fields[columnIndex[3]]);
        row.valExpectedCostRatio = ToDouble(fields[columnIndex[4]]);
        epochRows_.push_back(row);
    }

    if (epochRows_.empty()) {
        epochUnavailableReason_ = "unavailable: metrics.csv holds no epoch rows";
        return;
    }
    epochSeriesAvailable_ = true;
    epochUnavailableReason_.clear();
}

void TrainingReplayModel::LoadFingerprintChain() {
    chainStatus_ = ChainStatus::Unbound;
    chainReason_.clear();
    datasetPath_.clear();
    datasetSha_.clear();
    configEchoSha_.clear();
    checkpointStatus_ = "no checkpoint";
    onnxPath_ = nosp::render::ResolveAssetPath(kOnnxPath);
    onnxSha_.clear();
    onnxStatus_ = "not read";
    onnxStamp_.clear();

    if (runDir_.empty()) {
        chainReason_ = "no run directory";
        return;
    }

    // --- link 1: the run's config echo --------------------------------------
    std::string configBytes;
    if (ReadTextFile(runDir_ + "/config.yaml", configBytes)) {
        configEchoSha_ = nosp::spatial::ComputeSha256Hex(std::span<const std::uint8_t>(
            reinterpret_cast<const std::uint8_t*>(configBytes.data()), configBytes.size()));
    }

    // --- link 0: the dataset the run names ---------------------------------
    if (!datasetSpec_.empty()) {
        const std::string resolved = nosp::render::ResolveAssetPath(ReplaceBackslashes(datasetSpec_));
        datasetPath_ = resolved.empty() ? ReplaceBackslashes(datasetSpec_) : resolved;
        std::string shaError;
        if (!nosp::spatial::ComputeFileSha256Hex(datasetPath_, datasetSha_, &shaError)) {
            datasetSha_.clear();
            chainReason_ = "the dataset this run names does not resolve: " + datasetPath_;
        }
    }

    // --- link 3: the checkpoint, when the run has one -----------------------
    const std::string checkpointMeta = runDir_ + "/checkpoints/best.meta.json";
    std::string checkpointText;
    if (ReadTextFile(checkpointMeta, checkpointText)) {
        std::string checkpointConfigSha;
        if (ExtractJsonString(checkpointText, "config_sha256", checkpointConfigSha)) {
            if (!configEchoSha_.empty() && checkpointConfigSha != configEchoSha_) {
                checkpointStatus_ = "config echo MISMATCH";
            } else {
                checkpointStatus_ = "config echo matches";
            }
        } else {
            checkpointStatus_ = "no config_sha256 recorded";
        }
    }

    // --- link 4: the exported ONNX artifact ---------------------------------
    std::string onnxBytes;
    if (onnxPath_.empty() || !ReadTextFile(onnxPath_, onnxBytes)) {
        onnxStatus_ = "missing";
    } else {
        onnxSha_ = nosp::spatial::ComputeSha256Hex(std::span<const std::uint8_t>(
            reinterpret_cast<const std::uint8_t*>(onnxBytes.data()), onnxBytes.size()));
        onnxStamp_ = ReadOnnxMetadataStamp(onnxBytes, "nosp.dataset_sha256");
        onnxStatus_ = onnxStamp_.empty() ? "hashed, no nosp.dataset_sha256 stamp"
                                         : "hashed, stamped";
    }

    // --- the verdict --------------------------------------------------------
    if (configEchoSha_.empty()) {
        chainStatus_ = ChainStatus::Unbound;
        if (chainReason_.empty()) chainReason_ = "the run carries no config.yaml to bind its echo";
        return;
    }
    if (summaryStatusLoad_ != "loaded" || summaryConfigSha_.empty()) {
        chainStatus_ = ChainStatus::Unbound;
        chainReason_ = "summary.json records no config_sha256, so the run cannot be bound";
        return;
    }
    if (summaryConfigSha_ != configEchoSha_) {
        chainStatus_ = ChainStatus::Mismatch;
        chainReason_ = "summary.json config_sha256 disagrees with config.yaml";
        return;
    }
    if (checkpointStatus_ == "config echo MISMATCH") {
        chainStatus_ = ChainStatus::Mismatch;
        chainReason_ = "checkpoints/best.meta.json config_sha256 disagrees with the run";
        return;
    }
    if (datasetSha_.empty()) {
        chainStatus_ = ChainStatus::Unbound;
        if (chainReason_.empty()) {
            chainReason_ = "the run names no dataset that exists on disk";
        }
        return;
    }
    if (manifestRecordsDatasetHash_ && manifestDatasetSha_ != datasetSha_) {
        chainStatus_ = ChainStatus::Mismatch;
        chainReason_ = "manifest.json records a dataset sha256 that is not the dataset's";
        return;
    }

    if (manifestRecordsDatasetHash_) {
        chainStatus_ = ChainStatus::MatchRecorded;
        chainReason_ = "manifest.json records the dataset hash and it equals the live one";
    } else {
        // A run that recorded no dataset hash is UNBOUND, whatever file carries
        // the dataset's name today: a hash computed now cannot prove which
        // bytes the run trained on -- the exact failure that let the M2
        // checkpoint trained on v1 be graded on v2. export_predictions.py
        // refuses such runs (exit 4) and .ignore/training_runs/UNBOUND_RUNS.md
        // lists them; this example must agree (audit_20261006-182259, B4).
        chainStatus_ = ChainStatus::Unbound;
        chainReason_ =
            "manifest.json records no dataset hash, so the run is unbound (the file now named "
            "by data.dataset cannot prove what the run trained on; see UNBOUND_RUNS.md)";
        return;
    }
    if (!onnxStamp_.empty() && onnxStamp_ != datasetSha_) {
        chainReason_ += "; NOTE: the ONNX stamp names a different dataset";
    } else if (onnxStamp_.empty()) {
        chainReason_ += "; NOTE: the checked-in ONNX carries no nosp.dataset_sha256 stamp";
    }
}

void TrainingReplayModel::LoadHeldOutPredictions() {
    heldOutAvailable_ = false;
    heldOut_.clear();
    heldOutUnavailableReason_ = kHeldOutUnavailable;
    predictionsPath_.clear();
    predictionsBinding_ = "none";
    predictionsTrainSha_.clear();
    predictionsEvalSha_.clear();
    labelRecords_.clear();
    labelIndexByViewId_.clear();
    labelMaxViewId_ = 0;
    heldOutAxisMatches_ = 0;

    if (runName_.empty()) return;

    // Where predictions live: the run's own directory first (a run that
    // exported its own held-out predictions, e.g. the bound fixture), then the
    // shared .ignore/benchmark_results. Each directory in sorted name order, so
    // the first match never depends on the file system's listing order.
    std::vector<std::filesystem::path> candidates;
    for (const std::string& directory :
         { runDir_, ResolveRepoDirectory(".ignore/benchmark_results") }) {
        if (directory.empty()) continue;
        std::vector<std::filesystem::path> here;
        std::error_code ec;
        for (const auto& entry : std::filesystem::directory_iterator(directory, ec)) {
            std::error_code isFileError;
            if (!std::filesystem::is_regular_file(entry.path(), isFileError)) continue;
            if (IsPredictionCsvName(entry.path().filename().string())) here.push_back(entry.path());
        }
        std::sort(here.begin(), here.end());
        candidates.insert(candidates.end(), here.begin(), here.end());
    }

    std::string matched;
    for (const std::filesystem::path& candidate : candidates) {
        std::string text;
        if (!ReadTextFile(candidate.string(), text)) continue;
        // The predictions carry the checkpoint they were exported from; that is
        // how a prediction file is matched to a run, not by guessing a name.
        std::istringstream in(text);
        std::string line;
        std::string checkpoint;
        std::string datasetComment;
        std::string bindingLocal;
        std::string trainShaLocal;
        std::string evalShaLocal;
        while (std::getline(in, line)) {
            if (line.empty() || line[0] != '#') continue;
            for (const auto& token : CommentTokens(line)) {
                if (token.first == "checkpoint") checkpoint = token.second;
                if (token.first == "dataset") datasetComment = token.second;
                if (token.first == "binding") bindingLocal = token.second;
                if (token.first == "train_dataset_sha256") trainShaLocal = token.second;
                if (token.first == "eval_dataset_sha256") evalShaLocal = token.second;
            }
        }
        if (checkpoint.empty()) continue;
        if (ReplaceBackslashes(checkpoint).find("/" + runName_ + "/") == std::string::npos) {
            continue;
        }
        matched = candidate.string();
        predictionsPath_ = matched;
        predictionsBinding_ = bindingLocal;
        predictionsTrainSha_ = trainShaLocal;
        predictionsEvalSha_ = evalShaLocal;

        // Ground-truth labels for the views the predictions cover.
        const std::string labelPath = datasetComment.empty() ? datasetPath_ : datasetComment;
        nosp::spatial::DatasetHeader header{};
        std::string readError;
        if (!labelPath.empty() &&
            nosp::spatial::DatasetFile::Read(labelPath, header, labelRecords_, &readError)) {
            for (const DatasetRecord& record : labelRecords_) {
                labelMaxViewId_ = std::max(labelMaxViewId_, record.pose.viewpointId);
            }
            // A lookup table is worth it only for a sane id range; a bogus id
            // would otherwise ask for a huge allocation.
            if (labelMaxViewId_ < 4u * 1024u * 1024u) {
                labelIndexByViewId_.assign(static_cast<std::size_t>(labelMaxViewId_) + 1, -1);
                for (std::size_t i = 0; i < labelRecords_.size(); ++i) {
                    const std::uint32_t viewId = labelRecords_[i].pose.viewpointId;
                    if (viewId <= labelMaxViewId_ && labelIndexByViewId_[viewId] < 0) {
                        labelIndexByViewId_[viewId] = static_cast<std::int32_t>(i);
                    }
                }
            } else {
                labelMaxViewId_ = 0;
                labelRecords_.clear();
            }
        }

        // The prediction rows: HEADERLESS `viewId,axis,offset`.
        std::istringstream rows(text);
        while (std::getline(rows, line)) {
            if (line.empty() || line[0] == '#') continue;
            const std::vector<std::string> fields = SplitCsvLine(line);
            if (fields.size() < 3) continue;
            HeldOutView view;
            view.viewId = static_cast<std::uint32_t>(std::strtoul(fields[0].c_str(), nullptr, 10));
            view.predictedAxis = static_cast<int>(std::strtol(fields[1].c_str(), nullptr, 10));
            view.predictedOffset = static_cast<float>(std::strtod(fields[2].c_str(), nullptr));
            if (view.viewId <= labelMaxViewId_ && !labelIndexByViewId_.empty()) {                const std::int32_t index = labelIndexByViewId_[view.viewId];
                if (index >= 0) {
                    const DatasetRecord& record = labelRecords_[static_cast<std::size_t>(index)];
                    view.labelResolved = true;
                    view.labelAxis = static_cast<int>(record.bestAxis);
                    view.labelOffset = record.bestT;
                    view.position[0] = record.pose.posX;
                    view.position[1] = record.pose.posY;
                    view.position[2] = record.pose.posZ;
                    if (view.predictedAxis == view.labelAxis) ++heldOutAxisMatches_;
                }
            }
            heldOut_.push_back(view);
        }
        if (!heldOut_.empty()) {
            heldOutAvailable_ = true;
            heldOutUnavailableReason_.clear();
            // The radar's centre: the mean of the held-out camera positions, so
            // every direction is measured from the orbit the views sit on.
            double cx = 0.0;
            double cy = 0.0;
            double cz = 0.0;
            for (const HeldOutView& view : heldOut_) {
                cx += view.position[0];
                cy += view.position[1];
                cz += view.position[2];
            }
            const double count = static_cast<double>(heldOut_.size());
            cx /= count;
            cy /= count;
            cz /= count;
            for (HeldOutView& view : heldOut_) {
                const double dx = view.position[0] - cx;
                const double dy = view.position[1] - cy;
                const double dz = view.position[2] - cz;
                const double length = std::sqrt(dx * dx + dy * dy + dz * dz);
                if (length > 1e-12) {
                    view.direction[0] = static_cast<float>(dx / length);
                    view.direction[1] = static_cast<float>(dy / length);
                    view.direction[2] = static_cast<float>(dz / length);
                }
            }
            // An empty binding (a CSV with no binding= line) is unbound too: it
            // used to print as a blank "predictions binding =" row.
            if (predictionsBinding_ == "none" || predictionsBinding_.empty()) {
                predictionsBinding_ = "unbound (no train/eval sha256 comments in the CSV)";
            }
        }
        return;
    }
}

void TrainingReplayModel::ApplyHeldOutAbsenceFaultForTest() {
    // The seam for `e09_held_out_absence_is_honest`. With no fault set - which
    // is every real run - this does nothing at all, so the honest state the
    // model loaded from disk is left untouched.
    if (heldOutAvailable_ || absenceFault_ == HeldOutAbsenceFault::None) return;
    switch (absenceFault_) {
    case HeldOutAbsenceFault::None:
        break;
    case HeldOutAbsenceFault::StrayRow: {
        // A regression that keeps a held-out row although no prediction file
        // matched the run.
        HeldOutView stray;
        stray.viewId = 0;
        stray.labelResolved = true;
        heldOut_.push_back(stray);
        break;
    }
    case HeldOutAbsenceFault::ExtraStep:
        // `StepCount` reports the extra step; see the override there.
        break;
    case HeldOutAbsenceFault::ClobberedReason:
        // A regression that stops naming the missing file.
        heldOutUnavailableReason_ = "held-out predictions: none";
        break;
    }
}

void TrainingReplayModel::ComputeCurveRange() {
    curveMin_ = 0.0;
    curveMax_ = 0.0;
    if (epochRows_.empty()) return;
    curveMin_ = std::numeric_limits<double>::infinity();
    curveMax_ = -std::numeric_limits<double>::infinity();
    for (const EpochRow& row : epochRows_) {
        const double value = MonitorValue(row);
        curveMin_ = std::min(curveMin_, value);
        curveMax_ = std::max(curveMax_, value);
    }
    if (!std::isfinite(curveMin_) || !std::isfinite(curveMax_)) {
        curveMin_ = 0.0;
        curveMax_ = 1.0;
    }
    if (curveMax_ - curveMin_ < 1e-12) curveMax_ = curveMin_ + 1e-12;
}

double TrainingReplayModel::MonitorValue(const EpochRow& row) const noexcept {
    if (monitor_ == "train_loss") return row.trainLoss;
    if (monitor_ == "val_loss") return row.valLoss;
    if (monitor_ == "val_axis_accuracy") return row.valAxisAccuracy;
    if (monitor_ == "val_expected_cost_ratio") return row.valExpectedCostRatio;
    return row.valExpectedCostRatio;
}

const char* TrainingReplayModel::StatusName() const noexcept {
    switch (chainStatus_) {
        case ChainStatus::MatchRecorded: return "MATCH_RECORDED";
        case ChainStatus::Mismatch: return "MISMATCH";
        case ChainStatus::Unbound: return "UNBOUND";
    }
    return "UNBOUND";
}

// ---------------------------------------------------------------------------
// Narration
// ---------------------------------------------------------------------------

void TrainingReplayModel::Narrate(NarrationSink& out) const {
    const StepInfo info = Describe(level_, step_);
    out.Field("stage", info.stage);
    out.Field("function", info.function);
    out.Field("run dir", runDir_);
    out.Field("run name", runName_);
    out.Field("config", configStatus_);
    out.Field("summary", summaryStatusLoad_);
    out.Field("manifest", manifestStatus_);
    out.FieldF("config name", "%s", configName_.c_str());
    out.FieldF("model", "%s w=%d depth=%d fourier_L=%d", modelKind_.c_str(), hiddenWidth_, depth_,
               fourierL_);
    out.FieldF("loss", "%s", lossKind_.c_str());
    out.FieldF("seed", "%llu", static_cast<unsigned long long>(configSeed_));
    out.FieldF("configured epochs / patience", "%d / %d", configEpochs_, patience_);
    out.Field("monitor", monitor_);
    out.FieldF("summary status / epochs_run", "%s / %zu", summaryStatus_.c_str(),
               summaryEpochsRun_);

    if (epochSeriesAvailable_) {
        out.FieldF("metrics.csv", "%zu epochs (%s)", epochRows_.size(), EpochSeriesPath().c_str());
        out.FieldF("revealed epochs", "%zu / %zu", revealedEpochs_, epochRows_.size());
        if (revealedEpochs_ > 0) {
            const EpochRow& row = epochRows_[revealedEpochs_ - 1];
            out.FieldF("last epoch", "%zu  monitor %.9f", row.epoch, MonitorValue(row));
            out.FieldF("train / val loss", "%.9f / %.9f", row.trainLoss, row.valLoss);
            out.FieldF("val axis accuracy", "%.6f", row.valAxisAccuracy);
        }
    } else {
        out.Field("metrics.csv", epochUnavailableReason_);
    }

    out.FieldF("fingerprint", "%s", StatusName());
    // Short: the full reason is in the badge and the invariant row; the long
    // sentence overflowed the 96-char narration line ([truncated]).
    out.Field("dataset hash recorded", manifestRecordsDatasetHash_ ? "yes" : "no");
    out.Field("chain dataset sha", datasetSha_.empty() ? "(unresolved)" : datasetSha_);
    out.Field("chain run echo sha", configEchoSha_.empty() ? "(unresolved)" : configEchoSha_);
    out.FieldF("manifest dataset hash", "%s",
               manifestRecordsDatasetHash_ ? manifestDatasetSha_.c_str()
                                           : "(absent; exists flag says false)");
    out.Field("checkpoint link", checkpointStatus_);
    out.Field("onnx", onnxStatus_);
    out.FieldF("onnx sha", "%s", onnxSha_.c_str());
    out.FieldF("onnx stamp", "%s",
               onnxStamp_.empty() ? "(no nosp.dataset_sha256 stamp)" : onnxStamp_.c_str());

    if (heldOutAvailable_) {
        // The file name only: the absolute path overflowed the narration line.
        out.Field("predictions", std::filesystem::path(predictionsPath_).filename().string());
        out.FieldF("predictions binding", "%s", predictionsBinding_.c_str());
        out.FieldF("held-out views", "%zu / %zu", revealedHeldOut_, heldOut_.size());
        // Counted over the views SHOWN (it used to print the all-500 total next
        // to "0 / 500 shown"); the all-views total follows in brackets.
        std::size_t shownMatches = 0;
        for (std::size_t i = 0; i < revealedHeldOut_ && i < heldOut_.size(); ++i) {
            if (heldOut_[i].labelResolved && heldOut_[i].predictedAxis == heldOut_[i].labelAxis) ++shownMatches;
        }
        out.FieldF("axis matches", "%zu / %zu shown (%zu / %zu all)", shownMatches, revealedHeldOut_,
                   heldOutAxisMatches_, heldOut_.size());
        if (revealedHeldOut_ > 0) {
            const HeldOutView& view = heldOut_[revealedHeldOut_ - 1];
            out.FieldF("last held-out view", "view %u  pred label=%d t=%.4f  dataset label=%d "
                                             "t=%.4f",
                       view.viewId, view.predictedAxis,
                       static_cast<double>(view.predictedOffset), view.labelAxis,
                       static_cast<double>(view.labelOffset));
        }
    } else {
        out.Field("predictions", heldOutUnavailableReason_);
    }
}

// ---------------------------------------------------------------------------
// Invariants
// ---------------------------------------------------------------------------

void TrainingReplayModel::RegisterInvariants(InvariantRegistry& reg) {
    // 1. The per-epoch curve IS the run's metrics.csv, or there is no curve.
    reg.Add("e09_curve_equals_run_data",
            [this]() -> CheckResult {
                if (!epochSeriesAvailable_) {
                    if (!epochRows_.empty()) {
                        return CheckResult::Fail(
                            "no series is available yet the model holds epoch rows");
                    }
                    if (EpochSeriesPath().empty() || std::filesystem::exists(EpochSeriesPath())) {
                        return CheckResult::Fail(
                            "no series is available but metrics.csv exists at " +
                            EpochSeriesPath());
                    }
                    if (StepCount(kLevelPerEpoch) != 1) {
                        return CheckResult::Fail(
                            "the unavailable per-epoch state must be exactly one step");
                    }
                    if (EpochUnavailableReason() != kEpochUnavailable) {
                        return CheckResult::Fail("unavailable state does not name the missing "
                                                 "file: " +
                                                 EpochUnavailableReason());
                    }
                    return CheckResult::NotApplicable("no per-epoch series in this run: " +
                                                      std::string(kEpochUnavailable));
                }

                // Re-read the file and compare every row: the curve the example
                // draws is the bytes on disk, not a value carried in memory.
                std::string text;
                if (!ReadTextFile(metricsPath_, text)) {
                    return CheckResult::Fail("metrics.csv can no longer be read: " + metricsPath_);
                }
                std::istringstream in(text);
                std::string line;
                std::size_t index = 0;
                bool headerSeen = false;
                while (std::getline(in, line)) {
                    if (line.empty()) continue;
                    if (!headerSeen) {
                        headerSeen = true;
                        continue;
                    }
                    const std::vector<std::string> fields = SplitCsvLine(line);
                    if (fields.size() < 5) continue;
                    if (index >= epochRows_.size()) {
                        return CheckResult::Fail("metrics.csv has more rows than the loaded curve");
                    }
                    const EpochRow& row = epochRows_[index];
                    const double epoch = ToDouble(fields[0]);
                    const double trainLoss = ToDouble(fields[1]);
                    const double valLoss = ToDouble(fields[2]);
                    const double axisAccuracy = ToDouble(fields[3]);
                    const double costRatio = ToDouble(fields[4]);
                    if (static_cast<double>(row.epoch) != epoch || row.trainLoss != trainLoss ||
                        row.valLoss != valLoss || row.valAxisAccuracy != axisAccuracy ||
                        row.valExpectedCostRatio != costRatio) {
                        char detail[192];
                        std::snprintf(detail, sizeof(detail),
                                      "row %zu differs: file (%.9f, %.9f) vs curve (%.9f, %.9f)",
                                      index, epoch, valLoss, static_cast<double>(row.epoch),
                                      row.valLoss);
                        return CheckResult::Fail(detail);
                    }
                    ++index;
                }
                if (index != epochRows_.size()) {
                    char detail[192];
                    std::snprintf(detail, sizeof(detail), "curve holds %zu rows, file has %zu",
                                  epochRows_.size(), index);
                    return CheckResult::Fail(detail);
                }
                char detail[192];
                std::snprintf(detail, sizeof(detail),
                              "%zu epochs re-read from %s and equal the curve exactly",
                              epochRows_.size(), metricsPath_.c_str());
                return CheckResult::Pass(detail);
            });

    // 2a. With predictions: the held-out level is the real prediction file.
    if (heldOutAvailable_) {
        reg.Add("e09_held_out_state_is_honest",
                [this]() -> CheckResult {
                    if (heldOut_.empty()) {
                        return CheckResult::Fail("predictions matched but hold no rows");
                    }
                    for (const HeldOutView& view : heldOut_) {
                        if (view.predictedAxis < 0 || view.predictedAxis > 2) {
                            char detail[192];
                            std::snprintf(detail, sizeof(detail), "view %u predicts axis %d",
                                          view.viewId, view.predictedAxis);
                            return CheckResult::Fail(detail);
                        }
                        if (!(view.predictedOffset >= 0.0f && view.predictedOffset <= 1.0f)) {
                            char detail[192];
                            std::snprintf(detail, sizeof(detail), "view %u predicts offset %.6f",
                                          view.viewId, static_cast<double>(view.predictedOffset));
                            return CheckResult::Fail(detail);
                        }
                        if (!view.labelResolved) {
                            char detail[192];
                            std::snprintf(detail, sizeof(detail),
                                          "view %u has no ground-truth label in the dataset",
                                          view.viewId);
                            return CheckResult::Fail(detail);
                        }
                    }
                    char detail[192];
                    std::snprintf(detail, sizeof(detail),
                                  "%zu held-out views from %s, %zu axis matches", heldOut_.size(),
                                  std::filesystem::path(predictionsPath_).filename().string().c_str(),
                                  heldOutAxisMatches_);
                    return CheckResult::Pass(detail);
                });
    } else {
        // 2b. Without predictions: the absent state is itself a real state, so
        //     this is a genuine always-applicable check and not a vacuous one.
        //     It restores the three honest-absence checks that were lost when
        //     the populated invariant was made conditional
        //     (plan_invariant_not_applicable_status.md §3.4): the absent state
        //     must hold no rows, be exactly one step, and name the missing file.
        reg.Add("e09_held_out_absence_is_honest",
                [this]() -> CheckResult {
                    if (!heldOut_.empty()) {
                        char detail[192];
                        std::snprintf(detail, sizeof(detail),
                                      "no prediction file matched yet %zu held-out view(s) are "
                                      "loaded",
                                      heldOut_.size());
                        return CheckResult::Fail(detail);
                    }
                    if (StepCount(kLevelPerHeldOutView) != 1) {
                        char detail[192];
                        std::snprintf(detail, sizeof(detail),
                                      "the unavailable held-out level must be exactly one step, "
                                      "not %zu",
                                      StepCount(kLevelPerHeldOutView));
                        return CheckResult::Fail(detail);
                    }
                    if (HeldOutUnavailableReason() != kHeldOutUnavailable) {
                        return CheckResult::Fail(
                            "the unavailable held-out state does not name the missing file: " +
                            HeldOutUnavailableReason());
                    }
                    return CheckResult::Pass(std::string("held-out absent and reported: ") +
                                             kHeldOutUnavailable);
                });
    }

    // 3. The fingerprint chain: MATCH for a bound run, red otherwise (HTP
    //    `e09_unbound_run_red`).
    reg.Add("e09_fingerprint_chain",
            [this]() -> CheckResult {
                // Only a hash RECORDED by the run binds it (B4).
                const bool green = chainStatus_ == ChainStatus::MatchRecorded;
                char detail[192];
                std::snprintf(detail, sizeof(detail), "%s: %s", StatusName(), ChainReason().c_str());
                if (!green) return CheckResult::Fail(detail);
                return CheckResult::Pass(detail);
            });

    // 4. The exported model artifact resolves and is hashed.
    reg.Add("e09_onnx_artifact_resolves",
            [this]() -> CheckResult {
                if (onnxSha_.size() != 64) {
                    return CheckResult::Fail("no ONNX artifact hashed at " +
                                             (onnxPath_.empty() ? std::string("(unresolved)")
                                                                : onnxPath_));
                }
                char detail[192];
                std::snprintf(detail, sizeof(detail), "sha256 %s; %s", onnxSha_.c_str(),
                              onnxStatus_.c_str());
                return CheckResult::Pass(detail);
            });

    // 5. The run's identity was actually read (no empty run).
    reg.Add("e09_run_identity_read",
            [this]() -> CheckResult {
                if (runDir_.empty()) return CheckResult::Fail("no run directory was selected");
                if (configStatus_.rfind("loaded", 0) != 0) {
                    return CheckResult::Fail("config.yaml: " + configStatus_);
                }
                if (summaryStatusLoad_ != "loaded") {
                    return CheckResult::Fail("summary.json: " + summaryStatusLoad_);
                }
                if (manifestStatus_ != "loaded") {
                    return CheckResult::Fail("manifest.json: " + manifestStatus_);
                }
                char detail[192];
                std::snprintf(detail, sizeof(detail), "%s (%s, seed %llu, monitor %s)",
                              runName_.c_str(), configName_.c_str(),
                              static_cast<unsigned long long>(configSeed_), monitor_.c_str());
                return CheckResult::Pass(detail);
            });

    // 6. The curve at the last step covers every recorded epoch.
    reg.Add("e09_replay_reaches_last_epoch",
            [this]() -> CheckResult {
                if (!epochSeriesAvailable_) {
                    return CheckResult::NotApplicable("no per-epoch series to run to the end");
                }
                if (step_ + 1 < epochRows_.size() && level_ == kLevelPerEpoch) {
                    char detail[192];
                    std::snprintf(detail, sizeof(detail), "epoch %zu of %zu revealed", step_ + 1,
                                  epochRows_.size());
                    return CheckResult::Pass(detail);
                }
                if (revealedEpochs_ != epochRows_.size()) {
                    char detail[192];
                    std::snprintf(detail, sizeof(detail), "%zu of %zu epochs revealed",
                                  revealedEpochs_, epochRows_.size());
                    return CheckResult::Fail(detail);
                }
                char detail[192];
                std::snprintf(detail, sizeof(detail), "all %zu epochs revealed; final %s = %.9f",
                              epochRows_.size(), monitor_.c_str(),
                              MonitorValue(epochRows_.back()));
                return CheckResult::Pass(detail);
            });
}

void TrainingReplayModel::WriteSnapshotJson(std::ostream& os) const {
    auto writeDouble = [](std::ostream& stream, double value) {
        if (!std::isfinite(value)) {
            stream << "null";
            return;
        }
        char buffer[64];
        std::snprintf(buffer, sizeof(buffer), "%.9g", value);
        stream << buffer;
    };

    os << "{";
    os << "\"run_dir\": \"" << runDir_ << "\", ";
    os << "\"run_name\": \"" << runName_ << "\", ";
    os << "\"example_seed\": " << seed_ << ", ";
    os << "\"config_name\": \"" << configName_ << "\", ";
    os << "\"model_kind\": \"" << modelKind_ << "\", ";
    os << "\"seed\": " << configSeed_ << ", ";
    os << "\"hidden_width\": " << hiddenWidth_ << ", ";
    os << "\"depth\": " << depth_ << ", ";
    os << "\"fourier_L\": " << fourierL_ << ", ";
    os << "\"configured_epochs\": " << configEpochs_ << ", ";
    os << "\"monitor\": \"" << monitor_ << "\", ";
    os << "\"summary_status\": \"" << summaryStatus_ << "\", ";
    os << "\"summary_epochs_run\": " << summaryEpochsRun_ << ", ";
    os << "\"level\": " << level_ << ", ";
    os << "\"step\": " << step_ << ", ";
    os << "\"epochs_available\": " << (epochSeriesAvailable_ ? "true" : "false") << ", ";
    os << "\"epoch_rows\": " << epochRows_.size() << ", ";
    os << "\"revealed_epochs\": " << revealedEpochs_ << ", ";
    os << "\"epoch_unavailable_reason\": \"" << epochUnavailableReason_ << "\", ";
    os << "\"curve_min\": ";
    writeDouble(os, curveMin_);
    os << ", ";
    os << "\"curve_max\": ";
    writeDouble(os, curveMax_);
    os << ", ";
    os << "\"held_out_available\": " << (heldOutAvailable_ ? "true" : "false") << ", ";
    os << "\"held_out_views\": " << heldOut_.size() << ", ";
    os << "\"revealed_held_out\": " << revealedHeldOut_ << ", ";
    os << "\"held_out_axis_matches\": " << heldOutAxisMatches_ << ", ";
    os << "\"held_out_unavailable_reason\": \"" << heldOutUnavailableReason_ << "\", ";
    os << "\"predictions_binding\": \"" << predictionsBinding_ << "\", ";
    os << "\"chain_status\": \"" << StatusName() << "\", ";
    os << "\"chain_reason\": \"" << chainReason_ << "\", ";
    os << "\"dataset_sha256\": \"" << datasetSha_ << "\", ";
    os << "\"config_echo_sha256\": \"" << configEchoSha_ << "\", ";
    os << "\"summary_config_sha256\": \"" << summaryConfigSha_ << "\", ";
    os << "\"manifest_records_dataset_hash\": "
       << (manifestRecordsDatasetHash_ ? "true" : "false") << ", ";
    os << "\"manifest_dataset_sha256\": \"" << manifestDatasetSha_ << "\", ";
    os << "\"checkpoint_status\": \"" << checkpointStatus_ << "\", ";
    os << "\"onnx_status\": \"" << onnxStatus_ << "\", ";
    os << "\"onnx_sha256\": \"" << onnxSha_ << "\", ";
    os << "\"onnx_stamp\": \"" << onnxStamp_ << "\"";

    // The revealed curve, point by point (deterministic, fixed formatting).
    os << ", \"curve\": [";
    for (std::size_t i = 0; i < revealedEpochs_ && i < epochRows_.size(); ++i) {
        if (i != 0) os << ", ";
        os << "{ \"epoch\": " << epochRows_[i].epoch << ", \"monitor_value\": ";
        writeDouble(os, MonitorValue(epochRows_[i]));
        os << ", \"val_loss\": ";
        writeDouble(os, epochRows_[i].valLoss);
        os << ", \"val_axis_accuracy\": ";
        writeDouble(os, epochRows_[i].valAxisAccuracy);
        os << " }";
    }
    os << "], \"held_out\": [";
    for (std::size_t i = 0; i < revealedHeldOut_ && i < heldOut_.size(); ++i) {
        if (i != 0) os << ", ";
        os << "{ \"view_id\": " << heldOut_[i].viewId << ", \"predicted_axis\": "
           << heldOut_[i].predictedAxis << ", \"predicted_offset\": ";
        writeDouble(os, static_cast<double>(heldOut_[i].predictedOffset));
        os << ", \"label_axis\": " << heldOut_[i].labelAxis << ", \"label_offset\": ";
        writeDouble(os, static_cast<double>(heldOut_[i].labelOffset));
        os << ", \"label_resolved\": " << (heldOut_[i].labelResolved ? "true" : "false") << " }";
    }
    os << "]}";
}

} // namespace nosp::render::example

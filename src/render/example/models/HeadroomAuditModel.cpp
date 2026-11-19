// HeadroomAuditModel -- see include/nosp/render/example/models/HeadroomAuditModel.hpp.
//
// REAL CODE PATH: `nosp::spatial::AuditHeadroom` -- exactly what
// `src/tools/HeadroomAuditMain.cpp` runs for `nosp_headroom_audit`. The model
// never computes a ratio statistic itself: the per-row running accumulation is
// built once per view from the audit's own exported primitives
// (`OracleRatioStats` / `CellRatioStats` on a one-record span), and the report it
// checks against the CSV comes from `AuditHeadroom` unchanged.

#include "nosp/render/example/models/HeadroomAuditModel.hpp"

#include "nosp/render/example/FileUtil.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <limits>
#include <ostream>
#include <span>
#include <sstream>
#include <string_view>
#include <utility>

namespace nosp::render::example {
namespace {

using nosp::spatial::AuditReport;
using nosp::spatial::DatasetRecord;
using nosp::spatial::RatioStats;

/// The reference CSV is printed by `nosp_headroom_audit` with `std::fixed <<
/// setprecision(6)`: half a printing step is the tightest bound a correct
/// recomputation can meet on the RAW value, and the values compared at the
/// tool's own precision must be equal to 1e-9.
constexpr double kCsvPrintQuantum = 5.0e-7;
constexpr double kCsvRoundedTolerance = 1e-9;
/// The four row names `nosp_headroom_audit` writes, in file order.
constexpr const char* kRowNames[4] = { "oracle", "best_constant", "spatial_median", "random" };

/// The 6 real camera-distance shells of `.ignore/benchmark_results/radius_sweep/`.
constexpr const char* kShellNames[6] = { "0.4x", "0.6x", "1.0x", "2.0x", "4.0x", "8.0x" };

void WriteJsonDouble(std::ostream& os, double value) {
    if (!std::isfinite(value)) {
        os << "null";
        return;
    }
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.9g", value);
    os << buffer;
}

std::string FormatDouble(double value, int precision) {
    if (!std::isfinite(value)) return "inf";
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.*f", precision, value);
    return buffer;
}

std::string FormatPercent(double value) {
    if (!std::isfinite(value)) return "inf";
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%.4f", value);
    return buffer;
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

bool ParseDouble(const std::string& text, double& out) {
    if (text.empty()) return false;
    char* end = nullptr;
    const double value = std::strtod(text.c_str(), &end);
    if (end == text.c_str() || end == nullptr || *end != '\0') return false;
    out = value;
    return true;
}

/// Parse a `nosp_headroom_audit` CSV (header + one row per baseline). Unknown
/// rows are ignored; a row that does not parse is recorded as a failure, never
/// silently dropped.
AuditReference ParseReferenceCsv(const std::string& path) {
    AuditReference reference;
    reference.path = path;
    std::string text;
    if (!ReadTextFile(path, text)) {
        reference.status = "unreadable";
        return reference;
    }
    // nosp_headroom_audit writes its CSV through a text-mode ofstream (CRLF on
    // Windows); the comparison below renders LF-only text, so line endings are
    // normalised here and nowhere else (audit_20261006-182259, B3).
    text = StripCarriageReturns(std::move(text));
    reference.fileText = text;
    std::istringstream in(text);
    std::string line;
    bool headerSeen = false;
    while (std::getline(in, line)) {
        if (line.empty()) continue;
        const std::vector<std::string> fields = SplitCsvLine(line);
        if (!headerSeen && !fields.empty() && fields[0] == "row") {
            headerSeen = true;
            continue;
        }
        if (fields.size() < 6) {
            reference.status = "malformed row: " + line;
            reference.rows.clear();
            return reference;
        }
        AuditReferenceRow row;
        row.name = fields[0];
        double axis = 0.0;
        double t = 0.0;
        double mean = 0.0;
        double n = 0.0;
        if (!ParseDouble(fields[1], axis) || !ParseDouble(fields[2], t) ||
            !ParseDouble(fields[3], n) || !ParseDouble(fields[5], mean)) {
            reference.status = "malformed row: " + line;
            reference.rows.clear();
            return reference;
        }
        row.axis = static_cast<int>(axis);
        row.t = t;
        row.n = static_cast<std::size_t>(n);
        row.mean = mean;
        reference.rows.push_back(std::move(row));
    }
    if (!headerSeen) {
        reference.status = "missing header";
        reference.rows.clear();
        return reference;
    }
    reference.status = "loaded";
    return reference;
}

/// The reference CSV is written by `nosp_headroom_audit` with `std::fixed <<
/// setprecision(6)`, so every mean it carries is quantised to 10^-6: the biggest
/// disagreement a correct recomputation can show is half a step, 5e-7. The
/// model therefore checks BOTH facts, and reports which is which:
///   * the raw difference is inside the CSV's own printing quantum, and
///   * the recomputed mean rounded to the six decimals the tool writes equals
///     the CSV value exactly (1e-9).
/// A 1e-9 tolerance on the RAW means is not achievable against this file and is
/// not claimed anywhere; the raw figure is always printed next to it.
double RoundToPrintedDecimals(double value) {
    return std::round(value * 1e6) / 1e6;
}

/// The report's mean for `name`, or NaN when the row is absent.
double ReportRowMean(const AuditReport& report, const char* name) {
    if (std::string_view(name) == "oracle") return report.oracle.mean;
    if (std::string_view(name) == "random") return report.random.mean;
    if (std::string_view(name) == "best_constant") {
        return report.bestConstant.valid ? report.bestConstant.stats.mean
                                         : std::numeric_limits<double>::quiet_NaN();
    }
    if (std::string_view(name) == "spatial_median") {
        return report.spatialMedian.valid ? report.spatialMedian.stats.mean
                                          : std::numeric_limits<double>::quiet_NaN();
    }
    return std::numeric_limits<double>::quiet_NaN();
}

/// |report row mean - reference row mean|, or a negative sentinel when either
/// side lacks the row (which is a failure the invariants report explicitly).
double RowMeanDiff(const AuditReport& report, const AuditReference& reference,
                   const char* name) {
    const AuditReferenceRow* referenceRow = reference.Find(name);
    if (referenceRow == nullptr) return -1.0;
    const double mine = ReportRowMean(report, name);
    if (!std::isfinite(mine)) return -1.0;
    return std::fabs(mine - referenceRow->mean);
}

double MaxRowMeanDiff(const AuditReport& report, const AuditReference& reference) {
    double worst = 0.0;
    for (const char* name : kRowNames) {
        const double diff = RowMeanDiff(report, reference, name);
        if (diff < 0.0) return -1.0;
        worst = std::max(worst, diff);
    }
    return worst;
}

/// True when every row is (a) within the CSV's own printing quantum and (b)
/// exactly equal to the CSV once rounded to the decimals the tool prints.
bool AllRowsMatchPrintedReference(const AuditReport& report, const AuditReference& reference,
                                  double& worstRawDiffOut) {
    worstRawDiffOut = 0.0;
    for (const char* name : kRowNames) {
        const AuditReferenceRow* referenceRow = reference.Find(name);
        if (referenceRow == nullptr) return false;
        const double mine = ReportRowMean(report, name);
        if (!std::isfinite(mine)) return false;
        const double raw = std::fabs(mine - referenceRow->mean);
        worstRawDiffOut = std::max(worstRawDiffOut, raw);
        if (!(raw <= kCsvPrintQuantum)) return false;
        if (std::fabs(RoundToPrintedDecimals(mine) - referenceRow->mean) > kCsvRoundedTolerance) {
            return false;
        }
    }
    return true;
}

/// `Fx` from `src/tools/HeadroomAuditMain.cpp`: fixed notation, `precision`
/// decimals. Reproduced so the example can re-serialise the report in the tool's
/// own output format and compare it to the reference file byte for byte.
std::string Fx(double value, int precision) {
    std::ostringstream ss;
    ss << std::fixed << std::setprecision(precision) << value;
    return ss.str();
}

/// The exact byte sequence `nosp_headroom_audit` writes for one report
/// (`src/tools/HeadroomAuditMain.cpp`, the `--out PREFIX` CSV branch). Comparing
/// the recomputed report THIS way checks every printed column of every row --
/// far stronger than a tolerance on four means, and it is the comparison the
/// plan's `e08_matches_audit_csv` really wants. A tolerance of 1e-9 on the RAW
/// means is unattainable against a file printed at 6 decimals.
std::string FormatToolCsv(const AuditReport& report) {
    std::ostringstream ss;
    ss << "row,axis,t,n,non_finite,mean,median,p10,p90,beats_sah_pct,beats_sah_by1_pct\n";
    const auto line = [&ss](const std::string& name, int axis, double t, const RatioStats& s) {
        ss << name << "," << axis << "," << Fx(t, 2) << "," << s.n << "," << s.nonFinite << ","
           << Fx(s.mean, 6) << "," << Fx(s.median, 6) << "," << Fx(s.p10, 6) << ","
           << Fx(s.p90, 6) << "," << Fx(s.beatsSahPct, 3) << "," << Fx(s.beatsSahBy1PctPct, 3)
           << "\n";
    };
    line("oracle", -1, -1.0, report.oracle);
    if (report.bestConstant.valid) {
        line("best_constant", report.bestConstant.axis, double(report.bestConstant.t),
             report.bestConstant.stats);
    }
    if (report.spatialMedian.valid) {
        line("spatial_median", report.spatialMedian.axis, 0.5, report.spatialMedian.stats);
    }
    line("random", -1, -1.0, report.random);
    return ss.str();
}

/// True when the recomputed report re-serialises to exactly the reference file's
/// bytes, line endings excepted (the reference text is stored LF-normalised).
/// The reference text without `cell,` rows. Since 2026-10-28 (batch 40)
/// nosp_headroom_audit also writes the 153-cell fixed-cell cost surface as `cell`
/// rows; E08 re-serialises the summary rows only, so those are compared and the
/// cell rows are left to the tool's own headroom_audit test. A reference written
/// before the cell rows existed is unchanged by this filter.
std::string WithoutCellRows(const std::string& text) {
    std::string out;
    out.reserve(text.size());
    std::size_t pos = 0;
    while (pos < text.size()) {
        std::size_t end = text.find('\n', pos);
        const std::size_t next = (end == std::string::npos) ? text.size() : end + 1;
        if (text.compare(pos, 5, "cell,") != 0) out.append(text, pos, next - pos);
        pos = next;
    }
    return out;
}

bool CsvIsByteIdentical(const AuditReport& report, const AuditReference& reference) {
    if (reference.status != "loaded" || reference.fileText.empty()) return false;
    return FormatToolCsv(report) == WithoutCellRows(reference.fileText);
}

} // namespace



const AuditReferenceRow* AuditReference::Find(const std::string& name) const noexcept {
    for (const AuditReferenceRow& row : rows) {
        if (row.name == name) return &row;
    }
    return nullptr;
}

// ---------------------------------------------------------------------------
// IStepModel -- levels and navigation
// ---------------------------------------------------------------------------

std::size_t HeadroomAuditModel::StepCount(std::uint32_t level) const {
    if (level == kLevelPerView) {
        return std::max<std::size_t>(1, (records_.size() + kViewsPerStep - 1) / kViewsPerStep);
    }
    if (level == kLevelPerShell) return std::max<std::size_t>(1, shells_.size());
    return 0;
}

std::string_view HeadroomAuditModel::LevelName(std::uint32_t level) const {
    return (level == kLevelPerShell) ? std::string_view("distance shells")
                                     : std::string_view("views");
}

void HeadroomAuditModel::Reset() {
    level_ = kLevelPerView;
    step_ = 0;
    view_ = 0;
    shellIndex_ = 0;
    viewsApplied_ = 0;
    running_.fill(RunningRow{});
    shellsApplied_ = 0;
}

void HeadroomAuditModel::Apply(std::uint32_t level, std::size_t k) {
    level_ = level;
    step_ = k;
    if (level == kLevelPerShell) {
        shellIndex_ = shells_.empty() ? 0 : std::min(k, shells_.size() - 1);
        shellsApplied_ = shells_.empty() ? 0 : std::min(k + 1, shells_.size());
        // A function of the step alone: the per-view accumulation is not part
        // of this level (it used to keep whatever the views level left behind).
        view_ = 0;
        viewsApplied_ = 0;
        running_.fill(RunningRow{});
        return;
    }

    // Level 0: a pure function of the step. The running table holds one entry per
    // accumulated view, so `Apply(k)` needs no replay, however far the user jumps.
    shellIndex_ = 0;
    shellsApplied_ = 0;
    viewsApplied_ = records_.empty() ? 0 : std::min((k + 1) * kViewsPerStep, records_.size());
    view_ = viewsApplied_ == 0 ? 0 : viewsApplied_ - 1;
    if (!runningTable_.empty() && viewsApplied_ > 0) {
        running_ = runningTable_[viewsApplied_ - 1];
    } else {
        running_.fill(RunningRow{});
    }
}

std::int64_t HeadroomAuditModel::CanonicalIndexOf(std::uint32_t level,
                                                std::size_t k) const noexcept {
    // Views level: the last view the step accumulates; shells level: the shell.
    if (level == kLevelPerView) {
        if (records_.empty()) return 0;
        return static_cast<std::int64_t>(std::min((k + 1) * kViewsPerStep, records_.size()) - 1);
    }
    return static_cast<std::int64_t>(k);
}

StepInfo HeadroomAuditModel::Describe(std::uint32_t level, std::size_t k) const {
    (void)k;
    if (level == kLevelPerShell) {
        return StepInfo{ "audit",
                         "nosp::spatial::AuditHeadroom (one camera-distance shell)",
                         level };
    }
    return StepInfo{ "audit", "nosp::spatial::AuditHeadroom (accumulating 100 views)", level };
}

// ---------------------------------------------------------------------------
// IExampleHost
// ---------------------------------------------------------------------------

bool HeadroomAuditModel::SetMesh(nosp::render::MeshData&& mesh, std::string_view resolvedPath) {
    // The audit reads a dataset, not geometry. The shell has already validated
    // the real mesh (there is no synthetic fallback anywhere); the example keeps
    // the file name for the snapshot and deliberately does not use the mesh.
    (void)mesh;
    meshFile_ = std::filesystem::path(std::string(resolvedPath)).filename().string();
    Load();
    // An explicit override is never replaced by the default (exit 2 via the shell).
    if (!datasetOverride_.empty() && datasetStatus_ != "loaded") {
        std::fprintf(stderr, "headroom_audit: --dataset '%s': %s (no fallback to the default dataset)\n",
                     datasetOverride_.c_str(), datasetStatus_.c_str());
        return false;
    }
    if (!auditCsvOverride_.empty() && canonicalReference_.status != "loaded") {
        std::fprintf(stderr, "headroom_audit: --audit-csv '%s': %s (no fallback to the default CSV)\n",
                     auditCsvOverride_.c_str(), canonicalReference_.status.c_str());
        return false;
    }
    return true;
}

void HeadroomAuditModel::SetSeed(std::uint64_t seed) {
    seed_ = seed;
    // The audit's random baseline seed is part of the recorded config, exactly as
    // the CLI records it; `--seed` does not silently change the audit's seed.
}

// ---------------------------------------------------------------------------
// Loading the real data
// ---------------------------------------------------------------------------

void HeadroomAuditModel::Load() {
    dataLoaded_ = false;
    records_.clear();
    shells_.clear();
    runningTable_.clear();
    prefixCheckpointViews_.clear();
    prefixReports_.clear();
    prefixComputed_.clear();
    canonicalMaxAbsDiff_ = -1.0;
    canonicalRoundedExact_ = false;
    canonicalCsvByteIdentical_ = false;
    shellWorstAbsDiff_ = -1.0;
    shellRoundedExact_ = false;
    shellCsvByteIdentical_ = false;

    // --- the canonical bunny dataset (E08's ground truth) -------------------
    const char* envDataset = std::getenv("NOSP_E08_DATASET");
    if (!datasetOverride_.empty()) {
        datasetPath_ = datasetOverride_;
    } else if (envDataset != nullptr && *envDataset != '\0') {
        datasetPath_ = envDataset;
    } else {
        datasetPath_ = nosp::render::ResolveAssetPath(
            ".ignore/benchmark_results/bunny_dataset_5000.nospds");
    }

    nosp::spatial::DatasetHeader header{};
    std::string readError;
    if (datasetPath_.empty() ||
        !nosp::spatial::DatasetFile::Read(datasetPath_, header, records_, &readError)) {
        datasetStatus_ = datasetPath_.empty() ? "not found" : ("unreadable: " + readError);
        Reset();
        return;
    }
    datasetStatus_ = "loaded";

    nosp::spatial::DatasetProvenance prov;
    std::string provError;
    haveBounds_ = nosp::spatial::ReadProvenance(nosp::spatial::ProvenancePathFor(datasetPath_),
                                                prov, &provError);
    if (haveBounds_) sceneBounds_ = prov.sceneBounds;

    // The config the reference CSV was produced with: the CLI's recorded
    // `--min-headroom-pct 1.000 --seed 1337`.
    config_ = nosp::spatial::AuditConfig{};
    config_.minHeadroomPct = 1.0f;
    config_.randomSeed = 1337;

    fullReport_ = nosp::spatial::AuditHeadroom(records_, config_, haveBounds_ ? &sceneBounds_
                                                                            : nullptr);

    canonicalReference_ = ParseReferenceCsv(
        auditCsvOverride_.empty() ? nosp::render::ResolveAssetPath(kCanonicalReferenceCsv)
                                  : auditCsvOverride_);
    canonicalMaxAbsDiff_ = MaxRowMeanDiff(fullReport_, canonicalReference_);
    canonicalRoundedExact_ =
        canonicalReference_.status == "loaded" &&
        AllRowsMatchPrintedReference(fullReport_, canonicalReference_, canonicalMaxAbsDiff_);
    canonicalCsvByteIdentical_ = CsvIsByteIdentical(fullReport_, canonicalReference_);

    BuildRunningTable();

    // --- the real camera-distance shells (per-distance-shell level) ---------
    for (const char* shellName : kShellNames) {
        ShellEntry entry;
        entry.name = shellName;
        entry.datasetPath = nosp::render::ResolveAssetPath(
            std::string(".ignore/benchmark_results/radius_sweep/shell_") + shellName +
            ".nospds");
        nosp::spatial::DatasetHeader shellHeader{};
        std::string shellError;
        if (entry.datasetPath.empty() ||
            !nosp::spatial::DatasetFile::Read(entry.datasetPath, shellHeader, entry.records,
                                              &shellError)) {
            entry.datasetStatus =
                entry.datasetPath.empty() ? "not found" : ("unreadable: " + shellError);
            shells_.push_back(std::move(entry));
            continue;
        }
        entry.datasetStatus = "loaded";
        nosp::spatial::DatasetProvenance shellProv;
        std::string shellProvError;
        entry.haveBounds = nosp::spatial::ReadProvenance(
            nosp::spatial::ProvenancePathFor(entry.datasetPath), shellProv, &shellProvError);
        if (entry.haveBounds) entry.bounds = shellProv.sceneBounds;
        entry.report = nosp::spatial::AuditHeadroom(
            entry.records, config_, entry.haveBounds ? &entry.bounds : nullptr);
        entry.reference = ParseReferenceCsv(
            nosp::render::ResolveAssetPath(
                std::string(".ignore/benchmark_results/radius_sweep/shell_") + shellName +
                "_audit.csv"));
        entry.maxAbsDiff = MaxRowMeanDiff(entry.report, entry.reference);
        entry.roundedExact =
            entry.reference.status == "loaded" &&
            AllRowsMatchPrintedReference(entry.report, entry.reference, entry.maxAbsDiff);
        entry.csvByteIdentical = CsvIsByteIdentical(entry.report, entry.reference);
        shells_.push_back(std::move(entry));
    }
    double worst = 0.0;
    bool any = false;
    bool allExact = true;
    bool allByteIdentical = true;
    for (const ShellEntry& shell : shells_) {
        if (shell.datasetStatus != "loaded" || shell.maxAbsDiff < 0.0) {
            allExact = false;
            allByteIdentical = false;
            continue;
        }
        any = true;
        worst = std::max(worst, shell.maxAbsDiff);
        if (!shell.roundedExact) allExact = false;
        if (!shell.csvByteIdentical) allByteIdentical = false;
    }
    shellWorstAbsDiff_ = any ? worst : -1.0;
    shellRoundedExact_ = any && allExact;
    shellCsvByteIdentical_ = any && allByteIdentical;

    dataLoaded_ = true;

    // Prefix checkpoints at k * N / 5 views (k = 1..4), rounded down to a whole
    // step so a level-1 step can land on them: { 1000, 2000, 3000, 4000 } for the
    // canonical 5,000-view dataset, { 100, 200, 300 } for a 400-view --dataset.
    prefixCheckpointViews_.clear();
    for (std::size_t k = 1; k <= 4; ++k) {
        const std::size_t views = (k * records_.size() / 5) / kViewsPerStep * kViewsPerStep;
        if (views == 0 || views >= records_.size()) continue;
        if (!prefixCheckpointViews_.empty() && prefixCheckpointViews_.back() == views) continue;
        prefixCheckpointViews_.push_back(views);
    }
    // A dataset too small for any proper prefix (under ~2 steps, e.g. the pipeline
    // e2e run) still gets one check: the running means against the audit of the
    // whole set at the last step, instead of an invariant that can never apply.
    if (prefixCheckpointViews_.empty() && !records_.empty()) prefixCheckpointViews_.push_back(records_.size());
    prefixReports_.assign(prefixCheckpointViews_.size(), AuditReport{});
    prefixComputed_.assign(prefixCheckpointViews_.size(), false);

    Reset();
}

void HeadroomAuditModel::BuildRunningTable() {
    runningTable_.clear();
    running_.fill(RunningRow{});
    if (records_.empty()) return;

    const std::size_t views = records_.size();
    runningTable_.resize(views);

    RunningRow oracle;
    RunningRow bestConstant;
    RunningRow spatialMedian;

    // The rows the COMPLETED audit reports: the per-view oracle, and the two
    // fixed cells the audit chose (best constant cell, largest-extent axis at
    // t = 0.50). Each view's contribution is read from the audit's own exported
    // primitive on a one-record span, so the accumulation is the audit's
    // arithmetic in the audit's order -- and therefore bit-identical.
    const std::uint32_t bestCell =
        fullReport_.bestConstant.valid ? fullReport_.bestConstant.index : 0u;
    const std::uint32_t medianCell =
        fullReport_.spatialMedian.valid ? fullReport_.spatialMedian.index : 0u;

    for (std::size_t k = 0; k < views; ++k) {
        const std::span<const DatasetRecord> one(records_.data() + k, 1);

        const RatioStats oracleStats = nosp::spatial::OracleRatioStats(one);
        if (oracleStats.n == 1) {
            ++oracle.n;
            oracle.sum += oracleStats.mean; // n == 1, so mean IS the view's ratio
        } else {
            ++oracle.nonFinite;
        }

        if (fullReport_.bestConstant.valid) {
            const RatioStats stats = nosp::spatial::CellRatioStats(one, bestCell);
            if (stats.n == 1) {
                ++bestConstant.n;
                bestConstant.sum += stats.mean;
            } else {
                ++bestConstant.nonFinite;
            }
        }

        if (fullReport_.spatialMedian.valid) {
            const RatioStats stats = nosp::spatial::CellRatioStats(one, medianCell);
            if (stats.n == 1) {
                ++spatialMedian.n;
                spatialMedian.sum += stats.mean;
            } else {
                ++spatialMedian.nonFinite;
            }
        }

        runningTable_[k] = std::array<RunningRow, kRunCount>{ oracle, bestConstant, spatialMedian };
    }
    running_ = runningTable_.back();
}

void HeadroomAuditModel::ComputePrefixCheckpoint(std::size_t prefixViews) {
    for (std::size_t i = 0; i < prefixCheckpointViews_.size(); ++i) {
        if (prefixCheckpointViews_[i] != prefixViews) continue;
        if (prefixComputed_[i]) return;
        if (prefixViews > records_.size()) return;
        const std::span<const DatasetRecord> prefix(records_.data(), prefixViews);
        // A REAL audit over the prefix -- the strongest available cross-check of
        // the cheap accumulation, and it costs one audit per checkpoint.
        prefixReports_[i] = nosp::spatial::AuditHeadroom(
            prefix, config_, haveBounds_ ? &sceneBounds_ : nullptr);
        prefixComputed_[i] = true;
        return;
    }
}

std::size_t HeadroomAuditModel::NextPrefixCheckpoint() const noexcept {
    const std::size_t next = viewsApplied_ + 1; // the next view index to accumulate
    for (const std::size_t checkpoint : prefixCheckpointViews_) {
        if (checkpoint >= next) return checkpoint;
    }
    return static_cast<std::size_t>(-1);
}

// ---------------------------------------------------------------------------
// Running accessors
// ---------------------------------------------------------------------------

double HeadroomAuditModel::RunningOracleMean() const noexcept {
    if (RunningN() == 0) return 0.0;
    return running_[kRunOracle].Mean();
}

double HeadroomAuditModel::RunningBestConstantMean() const noexcept {
    if (RunningN() == 0) return 0.0;
    return running_[kRunBestConstant].Mean();
}

double HeadroomAuditModel::RunningSpatialMedianMean() const noexcept {
    if (RunningN() == 0) return 0.0;
    return running_[kRunSpatialMedian].Mean();
}

double HeadroomAuditModel::RunningOracleGainVsSahPct() const noexcept {
    return (1.0 - RunningOracleMean()) * 100.0;
}

double HeadroomAuditModel::RunningOracleGainVsConstPct() const noexcept {
    return (RunningBestConstantMean() - RunningOracleMean()) * 100.0;
}

bool HeadroomAuditModel::RunningLearnable() const noexcept {
    if (RunningN() == 0) return false;
    const double threshold = static_cast<double>(config_.minHeadroomPct);
    if (RunningOracleGainVsSahPct() < threshold) return false;
    if (RunningOracleGainVsConstPct() < threshold) return false;
    return true;
}

std::string HeadroomAuditModel::DatasetName() const {
    std::string name = std::filesystem::path(datasetPath_).filename().string();
    const std::size_t dot = name.find('.');
    if (dot != std::string::npos) name.resize(dot);
    return name.empty() ? std::string("dataset") : name;
}

const AuditReference& HeadroomAuditModel::ShellReference(std::size_t index) const noexcept {
    static const AuditReference empty{};
    if (index >= shells_.size()) return empty;
    return shells_[index].reference;
}

const AuditReport& HeadroomAuditModel::ShellReport(std::size_t index) const noexcept {
    static const AuditReport empty{};
    if (index >= shells_.size()) return empty;
    return shells_[index].report;
}

double HeadroomAuditModel::ShellMaxAbsDiff(std::size_t index) const noexcept {
    if (index >= shells_.size()) return -1.0;
    return shells_[index].maxAbsDiff;
}

bool HeadroomAuditModel::ShellRoundedExact(std::size_t index) const noexcept {
    if (index >= shells_.size()) return false;
    return shells_[index].roundedExact;
}

bool HeadroomAuditModel::ShellCsvByteIdentical(std::size_t index) const noexcept {
    if (index >= shells_.size()) return false;
    return shells_[index].csvByteIdentical;
}

bool HeadroomAuditModel::ShellLearnable(std::size_t index) const noexcept {
    if (index >= shells_.size()) return false;
    return shells_[index].report.learnable;
}

const std::string& HeadroomAuditModel::ShellName(std::size_t index) const noexcept {
    static const std::string empty{};
    if (index >= shells_.size()) return empty;
    return shells_[index].name;
}

// ---------------------------------------------------------------------------
// Narration
// ---------------------------------------------------------------------------

void HeadroomAuditModel::Narrate(NarrationSink& out) const {
    const StepInfo info = Describe(level_, step_);
    out.Field("stage", info.stage);
    out.Field("function", info.function);
    out.Field("dataset", datasetStatus_);
    out.Field("dataset file", DatasetPath());
    out.FieldF("threshold", "%.3f %%", static_cast<double>(config_.minHeadroomPct));
    out.FieldF("random seed", "%llu", static_cast<unsigned long long>(config_.randomSeed));

    // The running numbers belong to the views level only (the shells level
    // used to print them as zeros).
    if (level_ == kLevelPerView) {
        // What the audit can and cannot show: only the 153 root axis cuts of each
        // view (the dataset costVector), not view-depth, other families or deeper cuts.
        out.Field("claim", "a network can at best pick each view's cheapest axis plane "
                           "(153 X/Y/Z cuts, oracle)");
        out.FieldF("views", "%zu / %zu", viewsApplied_, records_.size());
        out.FieldF("oracle mean", "%s", FormatDouble(RunningOracleMean(), 6).c_str());
        out.FieldF("best constant mean", "%s", FormatDouble(RunningBestConstantMean(), 6).c_str());
        out.FieldF("spatial median mean", "%s", FormatDouble(RunningSpatialMedianMean(), 6).c_str());
        out.FieldF("random mean (full)", "%s", FormatDouble(RunningRandomMean(), 6).c_str());
        out.FieldF("oracle gain vs SAH", "%s %%", FormatPercent(RunningOracleGainVsSahPct()).c_str());
        out.FieldF("oracle gain vs constant", "%s %%",
                   FormatPercent(RunningOracleGainVsConstPct()).c_str());
        if (AccumulationComplete()) {
            out.Field("verdict", VerdictReason());
        } else {
            out.Field("verdict", RunningLearnable() ? "provisional LEARNABLE (accumulating)"
                                                    : "provisional NOTHING TO LEARN (accumulating)");
        }
    }

    if (!canonicalReference_.path.empty()) {
        out.FieldF("reference csv", "%s", canonicalReference_.status.c_str());
        if (canonicalMaxAbsDiff_ >= 0.0) {
            out.FieldF("max |report - csv|", "%.3e", canonicalMaxAbsDiff_);
            out.FieldF("csv exact at printed precision", "%s (%.6f precision)",
                       canonicalRoundedExact_ ? "yes" : "no", 1e-6);
            out.FieldF("csv byte-identical to the tool", "%s",
                       canonicalCsvByteIdentical_ ? "yes" : "no");
        } else {
            out.Field("max |report - csv|", "not comparable (row missing)");
        }
    }

    if (level_ == kLevelPerShell && !shells_.empty()) {
        const ShellEntry& shell = shells_[shellIndex_];
        out.FieldF("shell", "%s", shell.name.c_str());
        out.FieldF("shell dataset", "%s", shell.datasetStatus.c_str());
        out.FieldF("shell views", "%zu", shell.records.size());
        out.FieldF("shell oracle mean", "%s", FormatDouble(shell.report.oracle.mean, 6).c_str());
        out.FieldF("shell verdict", "%s", shell.report.learnable ? "LEARNABLE" : "NOTHING TO LEARN");
        out.FieldF("shell max |report - csv|", "%s",
                   shell.maxAbsDiff < 0.0 ? "not comparable"
                                          : FormatDouble(shell.maxAbsDiff, 12).c_str());
        out.FieldF("shell csv exact at printed precision", "%s",
                   shell.roundedExact ? "yes" : "no");
        out.FieldF("shell csv byte-identical", "%s",
                   shell.csvByteIdentical ? "yes" : "no");
        out.FieldF("shell reference csv", "%s", shell.reference.status.c_str());
    } else {
        out.FieldF("shells loaded", "%zu", shells_.size());
        out.FieldF("shell worst |report - csv|", "%s",
                   shellWorstAbsDiff_ < 0.0 ? "not comparable"
                                            : FormatDouble(shellWorstAbsDiff_, 12).c_str());
        out.FieldF("shells csv exact at printed precision", "%s",
                   shellRoundedExact_ ? "yes" : "no");
        out.FieldF("shells csv byte-identical", "%s", shellCsvByteIdentical_ ? "yes" : "no");
    }
}

// ---------------------------------------------------------------------------
// Invariants -- the on-screen rows are the `--verify` rows
// ---------------------------------------------------------------------------

void HeadroomAuditModel::RegisterInvariants(InvariantRegistry& reg) {
    reg.Add("e08_matches_audit_csv",
            [this]() -> CheckResult {
                if (!dataLoaded_) {
                    return CheckResult::Fail("dataset not loaded: " + datasetStatus_);
                }
                if (canonicalReference_.status != "loaded") {
                    return CheckResult::Fail("reference CSV " + canonicalReference_.path + ": " +
                                             canonicalReference_.status);
                }
                char detail[256];
                for (const char* name : kRowNames) {
                    const double diff = RowMeanDiff(fullReport_, canonicalReference_, name);
                    if (diff < 0.0) {
                        std::snprintf(detail, sizeof(detail),
                                      "row '%s' missing from the report or the reference CSV",
                                      name);
                        return CheckResult::Fail(detail);
                    }
                    if (!(diff <= kCsvPrintQuantum)) {
                        std::snprintf(detail, sizeof(detail),
                                      "row '%s' differs from the CSV by %.6e, beyond the CSV's own "
                                      "printing quantum %.1e",
                                      name, diff, kCsvPrintQuantum);
                        return CheckResult::Fail(detail);
                    }
                    const AuditReferenceRow* referenceRow = canonicalReference_.Find(name);
                    const double rounded = RoundToPrintedDecimals(ReportRowMean(fullReport_, name));
                    if (referenceRow == nullptr ||
                        std::fabs(rounded - referenceRow->mean) > kCsvRoundedTolerance) {
                        std::snprintf(detail, sizeof(detail),
                                      "row '%s' does not equal the CSV at the tool's own "
                                      "precision: %.6f",
                                      name, rounded);
                        return CheckResult::Fail(detail);
                    }
                }
                if (!canonicalCsvByteIdentical_) {
                    return CheckResult::Fail(
                        "the report re-serialised in nosp_headroom_audit's output format is not "
                        "byte-identical to " +
                        canonicalReference_.path);
                }
                std::snprintf(detail, sizeof(detail),
                              "byte-identical to nosp_headroom_audit's CSV; all 4 means equal the "
                              "CSV at its printed precision (<= %.0e), raw |diff| %.3e = the CSV's "
                              "own 6-decimal rounding",
                              kCsvRoundedTolerance, canonicalMaxAbsDiff_);
                return CheckResult::Pass(detail);
            });

    reg.Add("e08_shell_rows_match_reference_csv",
            [this]() -> CheckResult {
                if (shells_.empty()) {
                    return CheckResult::Fail("no camera-distance shell dataset was loaded");
                }
                char detail[256];
                for (const ShellEntry& shell : shells_) {
                    if (shell.datasetStatus != "loaded") {
                        std::snprintf(detail, sizeof(detail), "shell %s: %s", shell.name.c_str(),
                                      shell.datasetStatus.c_str());
                        return CheckResult::Fail(detail);
                    }
                    if (shell.reference.status != "loaded") {
                        std::snprintf(detail, sizeof(detail), "shell %s reference CSV: %s",
                                      shell.name.c_str(), shell.reference.status.c_str());
                        return CheckResult::Fail(detail);
                    }
                    if (shell.maxAbsDiff < 0.0) {
                        std::snprintf(detail, sizeof(detail),
                                      "shell %s: a row is missing from the report or the CSV",
                                      shell.name.c_str());
                        return CheckResult::Fail(detail);
                    }
                    if (!shell.roundedExact || !(shell.maxAbsDiff <= kCsvPrintQuantum) ||
                        !shell.csvByteIdentical) {
                        std::snprintf(detail, sizeof(detail),
                                      "shell %s differs from its CSV (raw %.6e, printing quantum "
                                      "%.1e, byte-identical %s)",
                                      shell.name.c_str(), shell.maxAbsDiff, kCsvPrintQuantum,
                                      shell.csvByteIdentical ? "yes" : "no");
                        return CheckResult::Fail(detail);
                    }
                }
                std::snprintf(detail, sizeof(detail),
                              "%zu shells are byte-identical to their nosp_headroom_audit CSVs; "
                              "worst raw |diff| %.3e",
                              shells_.size(), shellWorstAbsDiff_);
                return CheckResult::Pass(detail);
            });

    reg.Add("e08_running_means_match_prefix_audit",
            [this]() -> CheckResult {
                char detail[192];
                if (!dataLoaded_) {
                    return CheckResult::Fail("dataset not loaded: " + datasetStatus_);
                }
                if (level_ != kLevelPerView) {
                    return CheckResult::NotApplicable("checked on level 1/2 'views' only");
                }
                const std::size_t views = viewsApplied_;
                for (std::size_t i = 0; i < prefixCheckpointViews_.size(); ++i) {
                    if (prefixCheckpointViews_[i] != views) continue;
                    ComputePrefixCheckpoint(views);
                    const AuditReport& prefix = prefixReports_[i];
                    const double oracleDiff =
                        std::fabs(prefix.oracle.mean - RunningOracleMean());
                    const double medianDiff =
                        std::fabs(prefix.spatialMedian.stats.mean - RunningSpatialMedianMean());
                    if (!(oracleDiff == 0.0) || !(medianDiff == 0.0)) {
                        std::snprintf(detail, sizeof(detail),
                                      "prefix %zu: oracle off by %.3e, spatial median off by %.3e",
                                      views, oracleDiff, medianDiff);
                        return CheckResult::Fail(detail);
                    }
                    if (prefix.oracle.n != views || prefix.spatialMedian.stats.n != views) {
                        std::snprintf(detail, sizeof(detail),
                                      "prefix %zu: audit counted %zu / %zu finite views", views,
                                      prefix.oracle.n, prefix.spatialMedian.stats.n);
                        return CheckResult::Fail(detail);
                    }
                    std::snprintf(detail, sizeof(detail),
                                  "prefix %zu views: accumulated oracle and spatial median equal a "
                                  "real AuditHeadroom exactly",
                                  views);
                    return CheckResult::Pass(detail);
                }
                const std::size_t next = NextPrefixCheckpoint();
                if (next == static_cast<std::size_t>(-1)) {
                    std::snprintf(detail, sizeof(detail),
                                  "%zu views accumulated; final check runs at the last view",
                                  views);
                } else {
                    std::snprintf(detail, sizeof(detail),
                                  "%zu views accumulated; next prefix audit at %zu views", views,
                                  next);
                }
                return CheckResult::NotApplicable(detail);
            });

    reg.Add("e08_running_means_reach_full_audit",
            [this]() -> CheckResult {
                if (!dataLoaded_) {
                    return CheckResult::Fail("dataset not loaded: " + datasetStatus_);
                }
                if (level_ != kLevelPerView) {
                    return CheckResult::NotApplicable("checked on level 1/2 'views' only");
                }
                if (!AccumulationComplete()) {
                    char detail[192];
                    std::snprintf(detail, sizeof(detail),
                                  "%zu of %zu views accumulated; equality is checked at the last "
                                  "view",
                                  viewsApplied_, records_.size());
                    return CheckResult::NotApplicable(detail);
                }
                const double oracleDiff = std::fabs(fullReport_.oracle.mean - RunningOracleMean());
                const double constantDiff =
                    std::fabs(fullReport_.bestConstant.stats.mean - RunningBestConstantMean());
                const double medianDiff =
                    std::fabs(fullReport_.spatialMedian.stats.mean - RunningSpatialMedianMean());
                if (!(oracleDiff == 0.0) || !(constantDiff == 0.0) || !(medianDiff == 0.0)) {
                    char detail[192];
                    std::snprintf(detail, sizeof(detail),
                                  "oracle %.3e, best constant %.3e, spatial median %.3e off the "
                                  "production report",
                                  oracleDiff, constantDiff, medianDiff);
                    return CheckResult::Fail(detail);
                }
                char detail[192];
                std::snprintf(detail, sizeof(detail),
                              "all %zu views accumulated; oracle, best constant and spatial median "
                              "means are bit-equal to AuditHeadroom",
                              viewsApplied_);
                return CheckResult::Pass(detail);
            });

    reg.Add("e08_verdict_matches_audit",
            [this]() -> CheckResult {
                if (!dataLoaded_) {
                    return CheckResult::Fail("dataset not loaded: " + datasetStatus_);
                }
                if (level_ != kLevelPerView) {
                    return CheckResult::NotApplicable("checked on level 1/2 'views' only");
                }
                if (!AccumulationComplete()) {
                    char detail[192];
                    std::snprintf(detail, sizeof(detail),
                                  "provisional: oracle %s %% vs SAH, %s %% vs the constant cell",
                                  FormatPercent(RunningOracleGainVsSahPct()).c_str(),
                                  FormatPercent(RunningOracleGainVsConstPct()).c_str());
                    return CheckResult::NotApplicable(detail);
                }
                const double gainSahDiff =
                    std::fabs(fullReport_.oracleGainVsSahPct - RunningOracleGainVsSahPct());
                const double gainConstDiff =
                    std::fabs(fullReport_.oracleGainVsConstPct - RunningOracleGainVsConstPct());
                if (gainSahDiff > 1e-12 || gainConstDiff > 1e-12) {
                    char detail[192];
                    std::snprintf(detail, sizeof(detail),
                                  "gain vs SAH off by %.3e, gain vs constant off by %.3e",
                                  gainSahDiff, gainConstDiff);
                    return CheckResult::Fail(detail);
                }
                if (RunningLearnable() != fullReport_.learnable) {
                    char detail[192];
                    std::snprintf(detail, sizeof(detail),
                                  "running verdict %s but AuditHeadroom says %s",
                                  RunningLearnable() ? "LEARNABLE" : "NOTHING TO LEARN",
                                  fullReport_.learnable ? "LEARNABLE" : "NOTHING TO LEARN");
                    return CheckResult::Fail(detail);
                }
                char detail[192];
                std::snprintf(detail, sizeof(detail), "verdict %s matches AuditHeadroom (%s)",
                              fullReport_.learnable ? "LEARNABLE" : "NOTHING TO LEARN",
                              fullReport_.verdictReason.c_str());
                return CheckResult::Pass(detail);
            });

    reg.Add("e08_view_and_row_counts",
            [this]() -> CheckResult {
                if (!dataLoaded_) {
                    return CheckResult::Fail("dataset not loaded: " + datasetStatus_);
                }
                if (records_.size() != static_cast<std::size_t>(fullReport_.views)) {
                    char detail[192];
                    std::snprintf(detail, sizeof(detail), "report covers %zu of %zu records",
                                  fullReport_.views, records_.size());
                    return CheckResult::Fail(detail);
                }
                if (fullReport_.oracle.n + fullReport_.oracle.nonFinite != records_.size()) {
                    char detail[192];
                    std::snprintf(detail, sizeof(detail),
                                  "oracle counted %zu finite + %zu non-finite of %zu views",
                                  fullReport_.oracle.n, fullReport_.oracle.nonFinite,
                                  records_.size());
                    return CheckResult::Fail(detail);
                }
                if (RunningN() > records_.size()) {
                    char detail[192];
                    std::snprintf(detail, sizeof(detail), "accumulated %zu views of %zu", RunningN(),
                                  records_.size());
                    return CheckResult::Fail(detail);
                }
                char detail[192];
                std::snprintf(detail, sizeof(detail), "%zu views, report covers all of them",
                              records_.size());
                return CheckResult::Pass(detail);
            });
}

void HeadroomAuditModel::WriteSnapshotJson(std::ostream& os) const {
    os << "{";
    os << "\"dataset_status\": \"" << datasetStatus_ << "\", ";
    os << "\"dataset_path\": \"" << datasetPath_ << "\", ";
    os << "\"seed\": " << seed_ << ", ";
    os << "\"min_headroom_pct\": ";
    WriteJsonDouble(os, static_cast<double>(config_.minHeadroomPct));
    os << ", ";
    os << "\"random_seed\": " << config_.randomSeed << ", ";
    os << "\"level\": " << level_ << ", ";
    os << "\"step\": " << step_ << ", ";
    os << "\"views_total\": " << records_.size() << ", ";
    os << "\"views_accumulated\": " << viewsApplied_ << ", ";
    os << "\"running_n\": " << RunningN() << ", ";
    os << "\"running_oracle_mean\": ";
    WriteJsonDouble(os, RunningOracleMean());
    os << ", ";
    os << "\"running_best_constant_mean\": ";
    WriteJsonDouble(os, RunningBestConstantMean());
    os << ", ";
    os << "\"running_spatial_median_mean\": ";
    WriteJsonDouble(os, RunningSpatialMedianMean());
    os << ", ";
    os << "\"running_random_mean_full\": ";
    WriteJsonDouble(os, RunningRandomMean());
    os << ", ";
    os << "\"running_oracle_gain_vs_sah_pct\": ";
    WriteJsonDouble(os, RunningOracleGainVsSahPct());
    os << ", ";
    os << "\"running_oracle_gain_vs_const_pct\": ";
    WriteJsonDouble(os, RunningOracleGainVsConstPct());
    os << ", ";
    os << "\"running_learnable\": " << (RunningLearnable() ? "true" : "false") << ", ";
    os << "\"accumulation_complete\": " << (AccumulationComplete() ? "true" : "false") << ", ";
    os << "\"report_views\": " << fullReport_.views << ", ";
    os << "\"report_oracle_mean\": ";
    WriteJsonDouble(os, fullReport_.oracle.mean);
    os << ", ";
    os << "\"report_best_constant_mean\": ";
    WriteJsonDouble(os, fullReport_.bestConstant.stats.mean);
    os << ", ";
    os << "\"report_best_constant_axis\": " << (fullReport_.bestConstant.valid
                                                    ? fullReport_.bestConstant.axis
                                                    : -1)
       << ", ";
    os << "\"report_best_constant_t\": ";
    WriteJsonDouble(os, static_cast<double>(fullReport_.bestConstant.t));
    os << ", ";
    os << "\"report_spatial_median_mean\": ";
    WriteJsonDouble(os, fullReport_.spatialMedian.stats.mean);
    os << ", ";
    os << "\"report_random_mean\": ";
    WriteJsonDouble(os, fullReport_.random.mean);
    os << ", ";
    os << "\"report_learnable\": " << (fullReport_.learnable ? "true" : "false") << ", ";
    os << "\"report_oracle_gain_vs_sah_pct\": ";
    WriteJsonDouble(os, fullReport_.oracleGainVsSahPct);
    os << ", ";
    os << "\"report_oracle_gain_vs_const_pct\": ";
    WriteJsonDouble(os, fullReport_.oracleGainVsConstPct);
    os << ", ";
    os << "\"canonical_max_abs_diff\": ";
    WriteJsonDouble(os, canonicalMaxAbsDiff_);
    os << ", ";
    os << "\"canonical_rounded_exact\": " << (canonicalRoundedExact_ ? "true" : "false") << ", ";
    os << "\"canonical_csv_byte_identical\": "
       << (canonicalCsvByteIdentical_ ? "true" : "false") << ", ";
    os << "\"shell_worst_abs_diff\": ";
    WriteJsonDouble(os, shellWorstAbsDiff_);
    os << ", ";
    os << "\"shell_rounded_exact\": " << (shellRoundedExact_ ? "true" : "false") << ", ";
    os << "\"shell_csv_byte_identical\": " << (shellCsvByteIdentical_ ? "true" : "false")
       << ", ";
    os << "\"shell_index\": " << shellIndex_ << ", ";
    os << "\"shells_applied\": " << shellsApplied_ << ", ";
    os << "\"shells\": [";
    for (std::size_t i = 0; i < shells_.size(); ++i) {
        if (i != 0) os << ", ";
        os << "{ \"name\": \"" << shells_[i].name << "\", \"status\": \""
           << shells_[i].datasetStatus << "\", \"views\": " << shells_[i].records.size()
           << ", \"oracle_mean\": ";
        WriteJsonDouble(os, shells_[i].report.oracle.mean);
        os << ", \"learnable\": " << (shells_[i].report.learnable ? "true" : "false")
           << ", \"max_abs_diff\": ";
        WriteJsonDouble(os, shells_[i].maxAbsDiff);
        os << ", \"rounded_exact\": " << (shells_[i].roundedExact ? "true" : "false")
           << ", \"csv_byte_identical\": " << (shells_[i].csvByteIdentical ? "true" : "false")
           << " }";
    }
    os << "]}";
}

} // namespace nosp::render::example

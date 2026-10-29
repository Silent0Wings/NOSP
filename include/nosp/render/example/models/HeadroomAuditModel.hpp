#pragma once

// E08 -- the headroom audit that runs BEFORE training
// (plan_pipeline_stage_examples.md 1.2, row `nosp_ex_headroom_audit`).
//
// This model is the window-free half of the example. It calls the REAL audit --
// `nosp::spatial::AuditHeadroom`, the same function `nosp_headroom_audit`
// (`src/tools/HeadroomAuditMain.cpp`) calls -- and exposes its rows one
// accumulated view at a time, so the view can grow the per-view bars, the
// running means and the verdict line.
//
// STEP LEVELS (reworked 2026-10-17 for the owner's visual confirmation)
//   * level 1/2 "views": one step per `kViewsPerStep` (100) views of the
//     canonical bunny dataset (5000 views = 50 steps). It used to be one step
//     per view: 5000 steps, ~42 minutes at the default delay before the verdict
//     appeared. The prefix checkpoints (1000..4000) are multiples of 100, so every
//     cross-check still lands on a step.
//   * level 2/2 "distance shells": one step per real camera-distance shell
//     (`radius_sweep/shell_<s>x.nospds`, 6 shells, 1000 views each). This is the
//     "per distance shell where supported" part of the plan: the shell datasets
//     exist, so they are used; nothing is synthesised. Its state is a function of
//     the step alone: it used to inherit the per-view sums left by whatever was
//     walked before (empty when started on this level: bars at 0 and "oracle gain
//     vs SAH 100 %"); the per-view checks are now n/a on this level.
//
// GROUND TRUTH (plan HTP row `e08_matches_audit_csv`)
//   `.ignore/benchmark_results/headroom_audit_bunny.csv` is the reference output
//   of `nosp_headroom_audit --dataset .ignore/benchmark_results/
//   bunny_dataset_5000.nospds --min-headroom-pct 1.000 --seed 1337`. The model
//   reads that CSV and checks every row mean of its own `AuditHeadroom` report
//   against it to 1e-9. Each of the 6 shells has its own reference
//   `shell_<s>x_audit.csv`, checked the same way.
//
// HOW THE RUNNING MEANS STAY BOTH CHEAP AND REAL
//   Re-running `AuditHeadroom` over every prefix would be quadratic (the audit
//   sorts per percentile), so the per-view accumulation is built from the audit's
//   own exported per-row primitives -- `OracleRatioStats` and `CellRatioStats`
//   on a ONE-RECORD span -- once per view, in record order. That is the same
//   arithmetic `Summarize` performs, in the same order, so the accumulated means
//   are bit-identical to the production report's. The model PROVES that rather
//   than asserting it:
//     * at four prefix checkpoints it compares the accumulated oracle and
//       spatial-median means against a real `AuditHeadroom` run over that prefix;
//     * at the final view it compares all three accumulated means against the
//       full production report exactly.
//   The `random` row is drawn from the production report itself: its per-view
//   cell is drawn from a seeded stream private to `HeadroomAudit.cpp`, and
//   re-implementing that draw would be a second implementation of production
//   logic. The example therefore shows the production row and says so.
//
// LIVE INVARIANTS (the same ones `--verify` evaluates)
//   * `e08_matches_audit_csv`: every row mean of the full report equals the
//     reference CSV to 1e-9;
//   * `e08_shell_rows_match_reference_csv`: every shell report equals its own
//     reference CSV to 1e-9;
//   * `e08_running_means_match_prefix_audit`: at each checkpoint the running
//     oracle / spatial-median means equal a real prefix `AuditHeadroom` exactly;
//   * `e08_running_means_reach_full_audit`: at the last view the running means
//     equal the full report's exactly;
//   * `e08_verdict_matches_audit`: at the last view the running gains and the
//     provisional verdict equal the production report's.

#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/StepModel.hpp"
#include "nosp/spatial/DatasetProvenance.hpp"
#include "nosp/spatial/HeadroomAudit.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace nosp::render::example {

/// One reference row parsed from a `nosp_headroom_audit` CSV.
struct AuditReferenceRow {
    std::string name;   ///< "oracle" / "best_constant" / "spatial_median" / "random"
    int axis = -1;
    double t = -1.0;
    double mean = 0.0;
    std::size_t n = 0;
};

/// The reference CSV for one dataset (its 4 rows, in file order).
struct AuditReference {
    std::string path;
    std::string status;    ///< "loaded" or the failure reason
    std::string fileText;  ///< the file's bytes, for a byte-for-byte comparison
    std::vector<AuditReferenceRow> rows;

    [[nodiscard]] const AuditReferenceRow* Find(const std::string& name) const noexcept;
};

/// The running accumulator for one audit row.
struct RunningRow {
    std::size_t n = 0;
    std::size_t nonFinite = 0;
    double sum = 0.0;

    [[nodiscard]] double Mean() const noexcept { return n == 0 ? 0.0 : sum / static_cast<double>(n); }
};

class HeadroomAuditModel final : public IStepModel, public IExampleHost {
public:
    // --- declared step levels ---------------------------------------------
    static constexpr std::uint32_t kLevelPerView = 0;
    static constexpr std::uint32_t kLevelPerShell = 1;
    static constexpr std::uint32_t kLevelCount = 2;
    /// Views accumulated per level-1 step.
    static constexpr std::size_t kViewsPerStep = 100;

    /// The plan's ground-truth CSV for the canonical bunny dataset.
    static constexpr const char* kCanonicalReferenceCsv =
        ".ignore/benchmark_results/headroom_audit_bunny.csv";

    // --- IStepModel -------------------------------------------------------
    [[nodiscard]] std::size_t StepCount(std::uint32_t level) const override;
    [[nodiscard]] std::uint32_t LevelCount() const override { return kLevelCount; }
    [[nodiscard]] std::string_view LevelName(std::uint32_t level) const override;
    void Reset() override;
    void Apply(std::uint32_t level, std::size_t k) override;
    [[nodiscard]] bool Rewindable() const noexcept override { return true; }
    void Narrate(NarrationSink& out) const override;
    void RegisterInvariants(InvariantRegistry& reg) override;
    void WriteSnapshotJson(std::ostream& os) const override;
    [[nodiscard]] StepInfo Describe(std::uint32_t level, std::size_t k) const override;
    [[nodiscard]] std::int64_t CanonicalIndexOf(std::uint32_t level,
                                                std::size_t k) const noexcept override;

    // --- IExampleHost -----------------------------------------------------
    /// The audit needs no geometry: it reads a dataset file. The shell has
    /// already resolved and validated the real mesh by the time this is called,
    /// and the example accepts it without using it (never a synthetic stand-in).
    bool SetMesh(nosp::render::MeshData&& mesh, std::string_view resolvedPath) override;
    void SetSeed(std::uint64_t seed) override;

    // --- artifact overrides (section-i-examples-closure-gate) ---------------
    /// `--dataset PATH`: audit THIS .nospds as the canonical dataset instead of
    /// the default bunny_dataset_5000 (it also beats NOSP_E08_DATASET). Call
    /// before `SetMesh`. With an override, a missing / unreadable / CRC-bad file
    /// makes `SetMesh` return false (the shell exits 2) and never falls back.
    void SetDatasetOverride(std::string path) { datasetOverride_ = std::move(path); }
    /// `--audit-csv PATH`: compare the audit against THIS nosp_headroom_audit CSV
    /// instead of `kCanonicalReferenceCsv`. A missing / malformed file exits 2.
    /// (A well-formed CSV that disagrees with the audit is a red invariant, exit 1.)
    void SetAuditCsvOverride(std::string path) { auditCsvOverride_ = std::move(path); }
    [[nodiscard]] const std::string& DatasetOverride() const noexcept { return datasetOverride_; }
    [[nodiscard]] const std::string& AuditCsvOverride() const noexcept { return auditCsvOverride_; }

    // --- ground truth accessors -------------------------------------------
    [[nodiscard]] bool DataLoaded() const noexcept { return dataLoaded_; }
    [[nodiscard]] const std::string& DatasetPath() const noexcept { return datasetPath_; }
    [[nodiscard]] const std::string& DatasetStatus() const noexcept { return datasetStatus_; }
    [[nodiscard]] std::size_t ViewCount() const noexcept { return records_.size(); }
    [[nodiscard]] std::size_t ShellCount() const noexcept { return shells_.size(); }
    [[nodiscard]] std::size_t CurrentView() const noexcept { return view_; }   ///< last applied view
    [[nodiscard]] std::size_t AppliedViews() const noexcept { return viewsApplied_; }
    [[nodiscard]] std::size_t CurrentShell() const noexcept { return shellIndex_; }
    [[nodiscard]] std::uint32_t CurrentLevel() const noexcept { return level_; }
    /// The dataset's file name without directory or extension (e.g.
    /// "bunny_dataset_5000"): every verdict on screen names it, because the
    /// verdict is about THIS dataset, not about the technique in general.
    [[nodiscard]] std::string DatasetName() const;

    [[nodiscard]] const nosp::spatial::AuditReport& FullReport() const noexcept {
        return fullReport_;
    }
    [[nodiscard]] const AuditReference& CanonicalReference() const noexcept {
        return canonicalReference_;
    }
    /// Maximum |report mean - reference mean| over the 4 canonical rows; < 0 when
    /// a row is missing from either side. NOTE: `nosp_headroom_audit` prints the
    /// reference means with `%.6f`, so this raw figure is bounded by the CSV's own
    /// 5e-7 printing quantum for a correct recomputation.
    [[nodiscard]] double CanonicalMaxAbsDiff() const noexcept { return canonicalMaxAbsDiff_; }
    /// True when every canonical row equals the reference CSV exactly once both
    /// sides are rounded to the six decimals the tool prints (tolerance 1e-9).
    [[nodiscard]] bool CanonicalRoundedExact() const noexcept { return canonicalRoundedExact_; }
    /// True when the report re-serialised in `nosp_headroom_audit`'s own output
    /// format is BYTE-IDENTICAL to the reference file. This is the strongest
    /// available form of "the final rows equal the real tool's output": the CSV is
    /// printed with `%.6f`, so a 1e-9 comparison on raw means is not attainable.
    [[nodiscard]] bool CanonicalCsvByteIdentical() const noexcept {
        return canonicalCsvByteIdentical_;
    }

    /// Running means of the accumulated rows at the current view.
    [[nodiscard]] double RunningOracleMean() const noexcept;
    [[nodiscard]] double RunningBestConstantMean() const noexcept;
    /// The `random` row: the production report's value (see the header note).
    [[nodiscard]] double RunningRandomMean() const noexcept { return fullReport_.random.mean; }
    [[nodiscard]] double RunningSpatialMedianMean() const noexcept;
    [[nodiscard]] std::size_t RunningN() const noexcept { return viewsApplied_; }

    /// Running gains / provisional verdict, from the accumulated means.
    [[nodiscard]] double RunningOracleGainVsSahPct() const noexcept;
    [[nodiscard]] double RunningOracleGainVsConstPct() const noexcept;
    [[nodiscard]] bool RunningLearnable() const noexcept;
    /// True once every view has been accumulated.
    [[nodiscard]] bool AccumulationComplete() const noexcept {
        return dataLoaded_ && viewsApplied_ >= records_.size();
    }
    /// The production verdict text; only meaningful once complete.
    [[nodiscard]] const std::string& VerdictReason() const noexcept {
        return fullReport_.verdictReason;
    }

    // --- shell (distance sweep) accessors ----------------------------------
    [[nodiscard]] std::size_t ShellAppliedCount() const noexcept { return shellsApplied_; }
    [[nodiscard]] const AuditReference& ShellReference(std::size_t index) const noexcept;
    [[nodiscard]] const nosp::spatial::AuditReport& ShellReport(std::size_t index) const noexcept;
    [[nodiscard]] double ShellMaxAbsDiff(std::size_t index) const noexcept;
    [[nodiscard]] bool ShellRoundedExact(std::size_t index) const noexcept;
    [[nodiscard]] bool ShellCsvByteIdentical(std::size_t index) const noexcept;
    [[nodiscard]] bool ShellLearnable(std::size_t index) const noexcept;
    [[nodiscard]] const std::string& ShellName(std::size_t index) const noexcept;
    [[nodiscard]] double ShellWorstAbsDiff() const noexcept { return shellWorstAbsDiff_; }
    [[nodiscard]] bool AllShellsRoundedExact() const noexcept { return shellRoundedExact_; }
    [[nodiscard]] bool AllShellsCsvByteIdentical() const noexcept {
        return shellCsvByteIdentical_;
    }

    /// The config the audit ran with (recorded, never a default guess).
    [[nodiscard]] const nosp::spatial::AuditConfig& Config() const noexcept { return config_; }

private:
    /// The running rows the model accumulates. `random` is deliberately NOT one
    /// of them: its per-view cell comes from a seeded stream private to
    /// `HeadroomAudit.cpp`, and re-implementing that draw would be a second
    /// implementation of production logic. The production row is shown instead.
    enum RunningRowIndex : int {
        kRunOracle = 0,
        kRunBestConstant = 1,
        kRunSpatialMedian = 2,
        kRunCount = 3
    };

    struct ShellEntry {
        std::string name;      ///< e.g. "0.4x"
        std::string datasetPath;
        std::string datasetStatus;
        std::vector<nosp::spatial::DatasetRecord> records;
        BoundingBox bounds{};
        bool haveBounds = false;
        nosp::spatial::AuditReport report;
        AuditReference reference;
        double maxAbsDiff = 0.0;
        bool roundedExact = false;
        bool csvByteIdentical = false;
    };

    void Load();
    void BuildRunningTable();
    void ComputePrefixCheckpoint(std::size_t prefixViews);

    std::string meshFile_{};
    std::uint64_t seed_ = 0;
    std::string datasetOverride_{};
    std::string auditCsvOverride_{};

    bool dataLoaded_ = false;
    std::string datasetPath_{};
    std::string datasetStatus_{};
    std::vector<nosp::spatial::DatasetRecord> records_{};
    BoundingBox sceneBounds_{};
    bool haveBounds_ = false;
    nosp::spatial::AuditConfig config_{};
    nosp::spatial::AuditReport fullReport_{};
    AuditReference canonicalReference_{};
    double canonicalMaxAbsDiff_ = -1.0;
    bool canonicalRoundedExact_ = false;
    bool canonicalCsvByteIdentical_ = false;

    // Running accumulation. `runningTable_[k]` is the state after accumulating
    // views 0..k, so `Apply(level, k)` is O(1) and the model is fully rewindable;
    // `running_` is the entry the accessors read. `viewsApplied_` is how many
    // views are in it.
    std::vector<std::array<RunningRow, kRunCount>> runningTable_{};
    std::array<RunningRow, kRunCount> running_{};
    std::size_t viewsApplied_ = 0;

    // Prefix cross-checks: a real `AuditHeadroom` over the first
    // `kPrefixCheckpointViews` views, cached when that step is reached.
    static constexpr std::size_t kPrefixCheckpointCount = 4;
    std::vector<std::size_t> prefixCheckpointViews_{}; ///< {1000, 2000, 3000, 4000}
    std::vector<nosp::spatial::AuditReport> prefixReports_{};
    std::vector<bool> prefixComputed_{};
    /// The next checkpoint step at or after the current view (size_t max = none).
    [[nodiscard]] std::size_t NextPrefixCheckpoint() const noexcept;

    std::vector<ShellEntry> shells_{};
    double shellWorstAbsDiff_ = -1.0;
    bool shellRoundedExact_ = false;
    bool shellCsvByteIdentical_ = false;
    std::size_t shellsApplied_ = 0;

    // Current step state.
    std::uint32_t level_ = kLevelPerView;
    std::size_t step_ = 0;
    std::size_t view_ = 0;
    std::size_t shellIndex_ = 0;
};

} // namespace nosp::render::example

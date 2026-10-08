#pragma once

// E09 -- training + export replay (plan_pipeline_stage_examples.md 1.2, row
// `nosp_ex_training_replay`).
//
// WHAT IS ACTUALLY READ. The plan names a run's `metrics.csv`; the run
// directories under `tools/training/runs/` contain only `config.yaml`,
// `manifest.json` and `summary.json` (they are dry runs: `epochs_run: 0`), so
// there is genuinely NO per-epoch series there and the model says so. The older
// runs under `.ignore/training_runs/` DO carry a real `metrics.csv`
// (`epoch,train_loss,val_loss,val_axis_accuracy,val_expected_cost_ratio`), and
// the example drives the per-epoch curve from those rows when the configured run
// has them. Nothing is ever synthesised: with no series the per-epoch level is a
// single explicit "unavailable: no per-epoch metrics in this run" step.
//
// The held-out-view level is driven by the real `m2_predictions_*.csv` files in
// `.ignore/benchmark_results/`, matched to the run by the `# checkpoint=` comment
// they carry, and compared against the ground-truth labels of the dataset those
// predictions were made on.
//
// FINGERPRINT CHAIN (dataset -> run -> ONNX), read from real files:
//   * dataset   -- the dataset named by the run's `config.yaml` (`data.dataset`),
//                  resolved repository-relative; its live SHA-256 is computed;
//   * run       -- `summary.json.config_sha256` against the live SHA-256 of the
//                  run's `config.yaml` (the repository's "config echo");
//   * checkpoint-- `checkpoints/best.meta.json.config_sha256` when a checkpoint
//                  exists, against the run's config echo;
//   * ONNX      -- `assets/neural/nosp_model2_lut.onnx`: its live SHA-256 plus
//                  the `nosp.dataset_sha256` stamp when the graph carries one.
// Statuses: MATCH_RECORDED (the manifest records the dataset hash AND it equals
// the live one) -- the only green status; UNBOUND (the chain does not resolve:
// missing binding files, missing dataset, a config-echo mismatch, OR a manifest
// that records no dataset hash -- a hash computed today cannot prove what such
// a run trained on, so it agrees with export_predictions.py and
// .ignore/training_runs/UNBOUND_RUNS.md; audit_20261006-182259 B4 removed the
// former MATCH_LIVE status) and MISMATCH (a recorded fingerprint disagrees).
// UNBOUND and MISMATCH are red and make `--verify` exit 1 (HTP
// `e09_unbound_run_red`).
//
// STEP LEVELS
//   * level 0 "per-epoch": one step per epoch of the real `metrics.csv` series
//     (one explicit unavailable step when the run has no series). `--verify`
//     walks this level.
//   * level 1 "per-held-out-view": one step per row of the matched real
//     predictions CSV (one explicit unavailable step when none matches).

#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/StepModel.hpp"
#include "nosp/spatial/DatasetSchema.hpp"

#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::render::example {

/// One row of a run's real `metrics.csv`.
struct EpochRow {
    std::size_t epoch = 0;
    double trainLoss = 0.0;
    double valLoss = 0.0;
    double valAxisAccuracy = 0.0;
    double valExpectedCostRatio = 0.0;
};

/// One held-out view: the model's prediction and the dataset's ground-truth label.
struct HeldOutView {
    std::uint32_t viewId = 0;
    int predictedAxis = 0;
    float predictedOffset = 0.0f;
    int labelAxis = 0;
    float labelOffset = 0.0f;
    float position[3] = { 0.0f, 0.0f, 0.0f };
    float direction[3] = { 0.0f, 0.0f, 1.0f }; ///< unit, from the orbit centre
    bool labelResolved = false;
};

class TrainingReplayModel final : public IStepModel, public IExampleHost {
public:
    // --- declared step levels ---------------------------------------------
    static constexpr std::uint32_t kLevelPerEpoch = 0;
    static constexpr std::uint32_t kLevelPerHeldOutView = 1;
    static constexpr std::uint32_t kLevelCount = 2;

    /// Default run root: the newest directory under it is chosen when no
    /// `--run-dir` is given.
    static constexpr const char* kDefaultRunRoot = "tools/training/runs";
    static constexpr const char* kOnnxPath = "assets/neural/nosp_model2_lut.onnx";
    static constexpr const char* kEpochUnavailable =
        "unavailable: no per-epoch metrics in this run";
    static constexpr const char* kHeldOutUnavailable =
        "unavailable: no held-out predictions for this run";

    // --- configuration (before ExampleShell::Run) --------------------------
    /// Point the model at a run directory. Returns false and keeps the previous
    /// choice when the path is not a directory.
    bool SetRunDirectory(std::string path);
    /// The run directory in use (after `SetRunDirectory`, or the newest default
    /// once loaded). Empty before either.
    [[nodiscard]] const std::string& RunDirectory() const noexcept { return runDir_; }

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
    bool SetMesh(nosp::render::MeshData&& mesh, std::string_view resolvedPath) override;
    void SetSeed(std::uint64_t seed) override;

    // --- run summary accessors --------------------------------------------
    [[nodiscard]] bool Loaded() const noexcept { return loaded_; }
    [[nodiscard]] const std::string& RunName() const noexcept { return runName_; }
    [[nodiscard]] const std::string& ConfigName() const noexcept { return configName_; }
    [[nodiscard]] const std::string& ModelKind() const noexcept { return modelKind_; }
    [[nodiscard]] std::uint64_t ConfigSeed() const noexcept { return configSeed_; }
    [[nodiscard]] int ConfigHiddenWidth() const noexcept { return hiddenWidth_; }
    [[nodiscard]] int ConfigDepth() const noexcept { return depth_; }
    [[nodiscard]] int ConfigFourierL() const noexcept { return fourierL_; }
    [[nodiscard]] int ConfigEpochs() const noexcept { return configEpochs_; }
    [[nodiscard]] int ConfigPatience() const noexcept { return patience_; }
    [[nodiscard]] const std::string& Monitor() const noexcept { return monitor_; }
    [[nodiscard]] const std::string& SummaryStatus() const noexcept { return summaryStatus_; }
    [[nodiscard]] std::size_t SummaryEpochsRun() const noexcept { return summaryEpochsRun_; }
    [[nodiscard]] const std::string& CreatedUtc() const noexcept { return createdUtc_; }
    [[nodiscard]] const std::string& ConfigLoadStatus() const noexcept { return configStatus_; }
    [[nodiscard]] const std::string& SummaryLoadStatus() const noexcept { return summaryStatusLoad_; }
    [[nodiscard]] const std::string& ManifestLoadStatus() const noexcept {
        return manifestStatus_;
    }

    // --- the real per-epoch series ----------------------------------------
    [[nodiscard]] bool EpochSeriesAvailable() const noexcept { return epochSeriesAvailable_; }
    [[nodiscard]] const std::string& EpochSeriesPath() const noexcept { return metricsPath_; }
    [[nodiscard]] const std::string& EpochUnavailableReason() const noexcept {
        return epochUnavailableReason_;
    }
    [[nodiscard]] std::span<const EpochRow> Epochs() const noexcept { return epochRows_; }
    /// How many epochs the current step has revealed.
    [[nodiscard]] std::size_t RevealedEpochs() const noexcept { return revealedEpochs_; }
    [[nodiscard]] double MonitorValue(const EpochRow& row) const noexcept;
    [[nodiscard]] double CurveMin() const noexcept { return curveMin_; }
    [[nodiscard]] double CurveMax() const noexcept { return curveMax_; }

    // --- the real held-out predictions ------------------------------------
    [[nodiscard]] bool HeldOutAvailable() const noexcept { return heldOutAvailable_; }
    [[nodiscard]] const std::string& PredictionsPath() const noexcept { return predictionsPath_; }
    [[nodiscard]] const std::string& HeldOutUnavailableReason() const noexcept {
        return heldOutUnavailableReason_;
    }
    [[nodiscard]] std::span<const HeldOutView> HeldOut() const noexcept { return heldOut_; }
    [[nodiscard]] std::size_t RevealedHeldOut() const noexcept { return revealedHeldOut_; }
    [[nodiscard]] std::size_t HeldOutAxisMatches() const noexcept { return heldOutAxisMatches_; }
    [[nodiscard]] const std::string& PredictionsBinding() const noexcept {
        return predictionsBinding_;
    }

    /// Test-only fault seam for `e09_held_out_absence_is_honest`: the shell
    /// never calls it, and `None` is the honest state. Setting a fault makes
    /// `Load()` corrupt the honest-absence state exactly the way a regression
    /// would, so the negative tests can break each of the three checks on
    /// purpose and prove the invariant goes red.
    enum class HeldOutAbsenceFault : std::uint8_t {
        None,            ///< the honest state
        StrayRow,        ///< held-out rows exist although no prediction file matched
        ExtraStep,       ///< the unavailable held-out level reports two steps, not one
        ClobberedReason, ///< the reason no longer names the missing file
    };
    void SetHeldOutAbsenceFaultForTest(HeldOutAbsenceFault fault) noexcept {
        absenceFault_ = fault;
    }
    [[nodiscard]] HeldOutAbsenceFault HeldOutAbsenceFaultForTest() const noexcept {
        return absenceFault_;
    }

    // --- the fingerprint chain (dataset -> run -> ONNX) -------------------
    enum class ChainStatus { MatchRecorded, Unbound, Mismatch };
    [[nodiscard]] ChainStatus Status() const noexcept { return chainStatus_; }
    [[nodiscard]] const char* StatusName() const noexcept;
    [[nodiscard]] const std::string& ChainReason() const noexcept { return chainReason_; }
    [[nodiscard]] const std::string& DatasetPath() const noexcept { return datasetPath_; }
    [[nodiscard]] const std::string& DatasetSha256() const noexcept { return datasetSha_; }
    [[nodiscard]] const std::string& ConfigEchoSha256() const noexcept { return configEchoSha_; }
    [[nodiscard]] const std::string& SummaryConfigSha256() const noexcept {
        return summaryConfigSha_;
    }
    [[nodiscard]] bool ManifestRecordsDatasetHash() const noexcept {
        return manifestRecordsDatasetHash_;
    }
    [[nodiscard]] const std::string& ManifestDatasetSha256() const noexcept {
        return manifestDatasetSha_;
    }
    [[nodiscard]] bool ManifestSaysDatasetExists() const noexcept {
        return manifestSaysDatasetExists_;
    }
    [[nodiscard]] const std::string& CheckpointStatus() const noexcept {
        return checkpointStatus_;
    }
    [[nodiscard]] const std::string& OnnxPath() const noexcept { return onnxPath_; }
    [[nodiscard]] const std::string& OnnxSha256() const noexcept { return onnxSha_; }
    [[nodiscard]] const std::string& OnnxStatus() const noexcept { return onnxStatus_; }
    [[nodiscard]] const std::string& OnnxStampDatasetSha256() const noexcept {
        return onnxStamp_;
    }

private:
    void Load();
    void LoadRunFiles();
    void LoadEpochSeries();
    void LoadFingerprintChain();
    void LoadHeldOutPredictions();
    void ComputeCurveRange();
    void ApplyHeldOutAbsenceFaultForTest();

    std::string runDir_{};
    std::string runName_{};
    bool loaded_ = false;

    // config.yaml
    std::string configStatus_{ "not read" };
    std::string configName_{};
    std::uint64_t configSeed_ = 0;
    std::string datasetSpec_{};
    std::string modelKind_{};
    int hiddenWidth_ = 0;
    int depth_ = 0;
    int fourierL_ = 0;
    std::string lossKind_{};
    int configEpochs_ = 0;
    int patience_ = 0;
    std::string monitor_{};

    // summary.json / manifest.json
    std::string summaryStatusLoad_{ "not read" };
    std::string summaryStatus_{};
    std::string summaryConfigSha_{};
    std::size_t summaryEpochsRun_ = 0;
    std::string summaryMonitor_{};
    std::string manifestStatus_{ "not read" };
    std::string createdUtc_{};
    std::string manifestDatasetPath_{};
    bool manifestSaysDatasetExists_ = false;
    bool manifestRecordsDatasetHash_ = false;
    std::string manifestDatasetSha_{};

    // fingerprint chain
    ChainStatus chainStatus_ = ChainStatus::Unbound;
    std::string chainReason_{};
    std::string datasetPath_{};
    std::string datasetSha_{};
    std::string configEchoSha_{};
    std::string checkpointStatus_{ "no checkpoint" };
    std::string onnxPath_{};
    std::string onnxSha_{};
    std::string onnxStatus_{ "not read" };
    std::string onnxStamp_{};

    // per-epoch series
    bool epochSeriesAvailable_ = false;
    std::string metricsPath_{};
    std::string epochUnavailableReason_{ kEpochUnavailable };
    std::vector<EpochRow> epochRows_{};
    std::vector<std::string> metricsColumns_{};
    std::size_t revealedEpochs_ = 0;
    double curveMin_ = 0.0;
    double curveMax_ = 0.0;

    // held-out predictions
    bool heldOutAvailable_ = false;
    std::string predictionsPath_{};
    std::string heldOutUnavailableReason_{ kHeldOutUnavailable };
    std::vector<HeldOutView> heldOut_{};
    std::size_t revealedHeldOut_ = 0;
    std::size_t heldOutAxisMatches_ = 0;
    std::string predictionsBinding_{ "none" };
    std::string predictionsTrainSha_{};
    std::string predictionsEvalSha_{};
    std::vector<nosp::spatial::DatasetRecord> labelRecords_{};
    std::vector<std::int32_t> labelIndexByViewId_{};
    std::uint32_t labelMaxViewId_ = 0;
    /// Test-only fault state; see `SetHeldOutAbsenceFaultForTest`.
    HeldOutAbsenceFault absenceFault_ = HeldOutAbsenceFault::None;

    // step state
    std::uint32_t level_ = kLevelPerEpoch;
    std::size_t step_ = 0;
    std::uint64_t seed_ = 0;
    std::string meshFile_{};
};

} // namespace nosp::render::example

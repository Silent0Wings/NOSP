#pragma once
// online-retraining-trigger, plan Stage 2 Items 1-3: the non-blocking state
// machine that turns drift into a hot-reloadable model.
//
//   Monitoring --(DriftMonitor triggers)--> flush the buffered poses to a CSV,
//       launch `datagen <prefix> --poses CSV --out SHARD --rays N [--mesh M]`
//   Labeling   --(datagen exit 0)--> launch `trainer <prefix> --dataset SHARD --out-onnx TMP`
//   Training   --(trainer exit 0)--> rename TMP over the watched model path
//                                    (ModelHotReload picks it up)
//   AwaitingSwap --(NotifyModelSwapped)--> Rebaseline the monitor, back to Monitoring
//
// Any child that exits non-zero (or cannot start) counts a failed retrain and
// returns to Monitoring with the old model left active. Tick() only polls
// children (ProcessLauncher::Poll never waits), so it may run on the frame
// thread or on a worker; OnScoredView never allocates once the buffer is reserved.

#include "nosp/neural/ProcessLauncher.hpp"
#include "nosp/neural/RetrainShard.hpp"
#include "nosp/neural/RetrainTrigger.hpp"

#include <cstdint>
#include <filesystem>
#include <string>
#include <vector>

namespace nosp::neural {

struct RetrainCommands {
    std::filesystem::path datagenExe;          ///< nosp_datagen (labels the shard)
    std::vector<std::string> datagenPrefix;    ///< arguments placed before the shard arguments
    std::filesystem::path trainerExe;          ///< e.g. the venv python
    std::vector<std::string> trainerPrefix;    ///< e.g. { "tools/training/train_model1.py", "--epochs", "5" }
    std::filesystem::path workDir;             ///< shards, poses CSVs, logs and the temporary ONNX
    std::filesystem::path modelPath;           ///< the file ModelHotReload watches
    int rays = 64;
    std::filesystem::path mesh;                ///< empty: the collector's default (canonical bunny)
};

enum class RetrainState : std::uint8_t { Monitoring, Labeling, Training, AwaitingSwap };

class RetrainCoordinator {
public:
    RetrainCoordinator(DriftConfig drift, RetrainCommands cmds, std::size_t shardCapacity);

    /// One live view re-scored by brute force: feeds the drift monitor and the
    /// shard buffer. Ignored outside Monitoring (a retrain is already running).
    void OnScoredView(const camera::OrbitPose& pose, double predCost, double optCost) noexcept;

    /// Advance the state machine; never blocks.
    void Tick();

    /// The hot reloader swapped the new model in: the next window re-baselines.
    void NotifyModelSwapped() noexcept;

    [[nodiscard]] RetrainState State() const noexcept { return state_; }
    [[nodiscard]] std::uint64_t RetrainsStarted() const noexcept { return started_; }
    [[nodiscard]] std::uint64_t RetrainsSucceeded() const noexcept { return succeeded_; }
    [[nodiscard]] std::uint64_t RetrainsFailed() const noexcept { return failed_; }
    [[nodiscard]] const std::string& LastError() const noexcept { return lastError_; }
    [[nodiscard]] const DriftMonitor& Monitor() const noexcept { return monitor_; }
    [[nodiscard]] const std::filesystem::path& LastShard() const noexcept { return shard_; }

private:
    void StartLabeling();
    void Fail(std::string why);

    DriftMonitor monitor_;
    RetrainCommands cmds_;
    RetrainSampleBuffer buffer_;
    ProcessLauncher child_;
    RetrainState state_ = RetrainState::Monitoring;
    bool pendingTrigger_ = false;
    std::uint64_t started_ = 0;
    std::uint64_t succeeded_ = 0;
    std::uint64_t failed_ = 0;
    std::string lastError_;
    std::filesystem::path shard_;
    std::filesystem::path tmpOnnx_;
};

} // namespace nosp::neural

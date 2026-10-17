#include "nosp/neural/RetrainCoordinator.hpp"

#include <system_error>
#include <utility>

namespace nosp::neural {

RetrainCoordinator::RetrainCoordinator(DriftConfig drift, RetrainCommands cmds, std::size_t shardCapacity)
    : monitor_(drift), cmds_(std::move(cmds)), buffer_(shardCapacity) {}

void RetrainCoordinator::OnScoredView(const camera::OrbitPose& pose, double predCost, double optCost) noexcept {
    if (state_ != RetrainState::Monitoring) return;
    buffer_.Add(pose); // a full buffer drops (and counts) the pose; the window still closes
    if (monitor_.AddSample(predCost, optCost) == DriftEvent::Triggered) pendingTrigger_ = true;
}

void RetrainCoordinator::NotifyModelSwapped() noexcept {
    if (state_ != RetrainState::AwaitingSwap) return;
    monitor_.Rebaseline();
    state_ = RetrainState::Monitoring;
}

void RetrainCoordinator::Fail(std::string why) {
    ++failed_;
    lastError_ = std::move(why);
    state_ = RetrainState::Monitoring; // the old model stays active
}

void RetrainCoordinator::StartLabeling() {
    std::error_code ec;
    std::filesystem::create_directories(cmds_.workDir, ec);
    const std::string stem = "shard_" + std::to_string(started_);
    const std::filesystem::path posesCsv = cmds_.workDir / (stem + ".poses.csv");
    shard_ = cmds_.workDir / (stem + ".nospds");
    tmpOnnx_ = cmds_.workDir / (stem + ".onnx.tmp");
    ++started_;

    std::string err;
    if (!buffer_.Flush(posesCsv, "online-retraining-trigger " + stem, err)) {
        Fail("flush: " + err);
        return;
    }
    std::vector<std::string> args = cmds_.datagenPrefix;
    const std::vector<std::string> shardArgs = ShardDatagenArgs(posesCsv, shard_, cmds_.rays, cmds_.mesh);
    args.insert(args.end(), shardArgs.begin(), shardArgs.end());
    if (!child_.Launch(cmds_.datagenExe, args, cmds_.workDir / (stem + ".datagen.log"))) {
        Fail("datagen launch: " + child_.LastError());
        return;
    }
    state_ = RetrainState::Labeling;
}

void RetrainCoordinator::Tick() {
    switch (state_) {
    case RetrainState::Monitoring:
        if (pendingTrigger_) {
            pendingTrigger_ = false;
            StartLabeling();
        }
        return;
    case RetrainState::Labeling: {
        const ProcessState s = child_.Poll();
        if (s == ProcessState::Running) return;
        if (s != ProcessState::Exited || child_.ExitCode() != 0) {
            Fail("datagen exited " + std::to_string(child_.ExitCode()));
            return;
        }
        std::vector<std::string> args = cmds_.trainerPrefix;
        args.insert(args.end(), { "--dataset", shard_.string(), "--out-onnx", tmpOnnx_.string() });
        if (!child_.Launch(cmds_.trainerExe, args, cmds_.workDir / (shard_.stem().string() + ".trainer.log"))) {
            Fail("trainer launch: " + child_.LastError());
            return;
        }
        state_ = RetrainState::Training;
        return;
    }
    case RetrainState::Training: {
        const ProcessState s = child_.Poll();
        if (s == ProcessState::Running) return;
        if (s != ProcessState::Exited || child_.ExitCode() != 0) {
            Fail("trainer exited " + std::to_string(child_.ExitCode()));
            return;
        }
        std::error_code ec;
        std::filesystem::rename(tmpOnnx_, cmds_.modelPath, ec); // atomic replace: the watcher sees a whole file
        if (ec) {
            Fail("publish model: " + ec.message());
            return;
        }
        ++succeeded_;
        state_ = RetrainState::AwaitingSwap;
        return;
    }
    case RetrainState::AwaitingSwap:
        return;
    }
}

} // namespace nosp::neural

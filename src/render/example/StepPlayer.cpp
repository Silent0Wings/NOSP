// StepPlayer -- see include/nosp/render/example/StepPlayer.hpp.
//
// Pure logic: this translation unit makes no Raylib call and opens no window.

#include "nosp/render/example/StepPlayer.hpp"

#include "nosp/render/example/InvariantPanel.hpp"
#include "nosp/render/example/NarrationPanel.hpp"
#include "nosp/render/example/StepModel.hpp"
#include <algorithm>
#include <cmath>
#include <istream>
#include <ostream>
#include <sstream>

namespace nosp::render::example {

StepPlayer::StepPlayer(IStepModel& model) : model_(&model) {}

// ---------------------------------------------------------------------------
// Navigation
// ---------------------------------------------------------------------------

void StepPlayer::Restart() {
    model_->Reset();
    checkpoints_.clear();
    accumulatorMs_ = 0.0;
    failedStep_ = kNoStep;
    replayCount_ = 0;
    step_ = 0;
    stateValid_ = false;
    if (StepCount() > 0) {
        ApplyAt(0);
    } else {
        RefreshInvariants();
    }
}

void StepPlayer::SeekTo(std::size_t k) {
    const std::size_t count = StepCount();
    if (count == 0) {
        model_->Reset();
        step_ = 0;
        stateValid_ = false;
        RefreshInvariants();
        return;
    }
    if (k >= count) k = count - 1;
    if (k == step_ && stateValid_) {
        // Already there: still re-evaluate, so a caller that seeks to the
        // current step (the --verify loop) sees results for this step.
        RefreshInvariants();
        return;
    }
    if (model_->Rewindable()) {
        // Apply(k) determines the state from k alone.
        ApplyAt(k);
        return;
    }
    ReplayTo(k);
}

void StepPlayer::StepForward() {
    const std::size_t count = StepCount();
    if (count == 0 || step_ + 1 >= count) return;
    if (model_->Rewindable() || !stateValid_) {
        SeekTo(step_ + 1);
        return;
    }
    // Accumulating model, valid state: step k is applied exactly once after
    // 0..k-1, which is exactly the model's contract.
    ApplyAt(step_ + 1);
}

void StepPlayer::StepBack() {
    if (step_ == 0) return;
    SeekTo(step_ - 1);
}

std::size_t StepPlayer::Tick(double dtMs) {
    if (paused_) return 0;

    const std::size_t count = StepCount();
    if (count == 0 || step_ + 1 >= count) {
        accumulatorMs_ = 0.0;
        return 0;
    }
    // `!(x > 0)` also rejects NaN and infinity is then clamped below.
    if (!(dtMs > 0.0)) return 0;
    if (dtMs > 1.0e9) dtMs = 1.0e9; // a pathological delta must not overflow

    if (delayMs_ <= 0.0) {
        // Delay 0: advance as fast as one frame is allowed to, never unbounded.
        std::size_t applied = 0;
        while (applied < kMaxStepsPerTick && step_ + 1 < count) {
            StepForward();
            ++applied;
        }
        return applied;
    }

    accumulatorMs_ += dtMs;
    std::size_t applied = 0;
    while (accumulatorMs_ >= delayMs_ && applied < kMaxStepsPerTick && step_ + 1 < count) {
        accumulatorMs_ -= delayMs_;
        StepForward();
        ++applied;
    }
    // Banked time is capped: a huge dt must not turn into an unbounded advance
    // on the following frames.
    const double bankLimit = delayMs_ * static_cast<double>(kMaxStepsPerTick);
    if (accumulatorMs_ > bankLimit) accumulatorMs_ = bankLimit;
    return applied;
}

// ---------------------------------------------------------------------------
// Delay
// ---------------------------------------------------------------------------

void StepPlayer::SetDelayMs(double delayMs) {
    if (!std::isfinite(delayMs)) delayMs = kDefaultDelayMs;
    delayMs_ = std::clamp(delayMs, kMinDelayMs, kMaxDelayMs);
}

void StepPlayer::NudgeDelay(int direction) {
    if (direction > 0) {
        // Halving lands on "as fast as possible" (0 ms) instead of on a
        // denormal, and 0 ms stays 0 ms.
        const double half = delayMs_ * 0.5;
        SetDelayMs(half < kSmallestNudgedDelayMs ? 0.0 : half);
    } else if (direction < 0) {
        // 0 x 2 is still 0: step back onto the ladder instead, or `-` could never
        // undo a run of `+` presses.
        SetDelayMs(delayMs_ <= 0.0 ? kSmallestNudgedDelayMs : delayMs_ * 2.0);
    }
}

// ---------------------------------------------------------------------------
// Level
// ---------------------------------------------------------------------------

void StepPlayer::SetLevel(std::uint32_t level) {
    if (level == level_) return;
    if (level >= model_->LevelCount()) return;

    const std::int64_t canonical = model_->CanonicalIndexOf(level_, step_);
    const std::size_t newCount = model_->StepCount(level);

    std::size_t target = ProgressTarget(level);
    if (canonical >= 0 && newCount > 0) {
        // Exact: land on the step of the new level that shows the same
        // underlying object, wherever the progress estimate pointed.
        for (std::size_t k = 0; k < newCount; ++k) {
            if (model_->CanonicalIndexOf(level, k) == canonical) {
                target = k;
                break;
            }
        }
    }

    level_ = level;
    checkpoints_.clear();
    accumulatorMs_ = 0.0;
    stateValid_ = false;
    SeekTo(target);
}

std::uint32_t StepPlayer::LevelCount() const noexcept {
    return model_->LevelCount();
}

std::string_view StepPlayer::LevelName() const {
    return model_->LevelName(level_);
}

std::size_t StepPlayer::ProgressTarget(std::uint32_t newLevel) const noexcept {
    const std::size_t count = model_->StepCount(newLevel);
    if (count == 0) return 0;
    const double progress = Progress();
    const double scaled = progress * static_cast<double>(count - 1);
    if (!(scaled > 0.0)) return 0;
    std::size_t target = static_cast<std::size_t>(scaled + 0.5);
    if (target >= count) target = count - 1;
    return target;
}

// ---------------------------------------------------------------------------
// Position / description
// ---------------------------------------------------------------------------

std::size_t StepPlayer::StepCount() const noexcept {
    return model_->StepCount(level_);
}

double StepPlayer::Progress() const noexcept {
    const std::size_t count = StepCount();
    if (count <= 1) return 1.0;
    return static_cast<double>(step_) / static_cast<double>(count - 1);
}

bool StepPlayer::Finished() const noexcept {
    const std::size_t count = StepCount();
    return count == 0 || step_ + 1 >= count;
}

bool StepPlayer::Rewindable() const noexcept {
    return model_->Rewindable();
}

StepInfo StepPlayer::Describe() const {
    return model_->Describe(level_, step_);
}

void StepPlayer::Narrate(NarrationSink& out) const {
    // The sink is owned by the shell and reused every frame: clear it here so a
    // model only ever appends and the line count cannot grow without bound.
    out.Clear();
    model_->Narrate(out);
}

// ---------------------------------------------------------------------------
// Invariants
// ---------------------------------------------------------------------------

void StepPlayer::RefreshInvariants() {
    if (invariants_ == nullptr) {
        failedStep_ = kNoStep;
        return;
    }
    invariants_->EvaluateAll(step_);
    if (invariants_->AllPass()) {
        failedStep_ = kNoStep;
        pausedOnRed_.clear();
        return;
    }
    // Keep the earliest red step so the banner does not drift while the user
    // walks forward through the failure.
    if (failedStep_ == kNoStep || step_ < failedStep_) {
        failedStep_ = step_;
    }
    // Auto-pause ONCE per red invariant. It used to pause on every red step, so
    // an invariant that stays red by design (E09 on an unbound run: the
    // fingerprint is red on all 49 epochs) re-paused after every Space and the
    // level could not be played at all. A DIFFERENT red invariant, or the same
    // one turning red again after a green step, still pauses.
    //
    // A red already present at the FIRST step (step 0) is not something the
    // replay ran into, so it does not pause: the banner and the red row still
    // show it, and playback runs on. It is recorded as the paused-on invariant
    // so it cannot pause later while it stays red from the start.
    const InvariantResult* first = invariants_->FirstFailure();
    const std::string_view name = (first != nullptr) ? first->name : std::string_view{};
    if (name != pausedOnRed_) {
        if (step_ != 0) paused_ = true;
        pausedOnRed_.assign(name.data(), name.size());
    }
}

const InvariantResult* StepPlayer::Failure() const noexcept {
    if (invariants_ == nullptr || failedStep_ == kNoStep) return nullptr;
    return invariants_->FirstFailure();
}

// ---------------------------------------------------------------------------
// Apply / replay
// ---------------------------------------------------------------------------

void StepPlayer::ApplyAt(std::size_t k) {
    model_->Apply(level_, k);
    step_ = k;
    stateValid_ = true;
    RefreshInvariants();
}

void StepPlayer::ReplayTo(std::size_t target) {
    ++replayCount_;
    model_->Reset();

    std::size_t start = 0; // number of steps already applied after the reset
    if (model_->SupportsStateCheckpoints() && !checkpoints_.empty()) {
        // checkpoints_[m - 1] holds the state after step kCheckpointInterval*m-1.
        std::size_t m = (target + 1) / kCheckpointInterval;
        if (m > checkpoints_.size()) m = checkpoints_.size();
        while (m > 0) {
            const std::string& blob = checkpoints_[m - 1];
            if (!blob.empty()) {
                std::istringstream in(blob);
                model_->LoadState(in);
                start = m * kCheckpointInterval;
                break;
            }
            --m;
        }
    }

    for (std::size_t k = start; k <= target; ++k) {
        model_->Apply(level_, k);
        if (model_->SupportsStateCheckpoints() && (k + 1) % kCheckpointInterval == 0) {
            StoreCheckpoint(k);
        }
    }
    step_ = target;
    stateValid_ = true;
    RefreshInvariants();
}

void StepPlayer::StoreCheckpoint(std::size_t k) {
    const std::size_t index = (k + 1) / kCheckpointInterval; // 1-based
    if (index == 0) return;
    std::ostringstream out;
    model_->SaveState(out);
    if (checkpoints_.size() < index) {
        checkpoints_.resize(index);
    }
    checkpoints_[index - 1] = out.str();
}

} // namespace nosp::render::example

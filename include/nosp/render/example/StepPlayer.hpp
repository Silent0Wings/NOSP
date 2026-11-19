#pragma once

// StepPlayer -- pure logic that drives an IStepModel from a millisecond clock.
//
// No Raylib call, no window, no GPU resource: the entire delay/step/level state
// machine is unit-testable headlessly (tests/render/test_step_player.cpp).
//
// STEP SEMANTICS
// --------------
//   * `IStepModel::Reset()` returns the model to the state BEFORE step 0.
//   * `IStepModel::Apply(level, k)` brings the model to the state reached by
//     applying steps 0, 1, ..., k of `level`, in order. Applying k after
//     0..k-1 is the model's determinism contract.
//   * `StepIndex()` is the step currently on screen and runs 0..StepCount()-1.
//
// STEP-BACK
// ---------
//   * A rewindable model (`Rewindable() == true`) declares that `Apply(level, k)`
//     fully determines the state from k, so the player applies k directly.
//   * A non-rewindable model accumulates state, so stepping back replays
//     deterministically. When the model supports state round-tripping
//     (`SupportsStateCheckpoints()`) the player keeps a checkpoint after every
//     `kCheckpointInterval` steps and replays from the nearest one; otherwise it
//     replays from step 0. Either way the resulting state is identical, which
//     `test_step_player`'s `step_back_equals_replay` compares byte for byte
//     through the model's snapshot JSON.
//
// Invariants are evaluated by the player after every step it applies, through
// the SAME registry the on-screen panel draws, so a red invariant auto-pauses
// auto-advance on the step that broke it and `--verify` cannot disagree with the
// screen.

#include "nosp/render/example/StepInfo.hpp"

#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>
#include <vector>

namespace nosp::render::example {

class IStepModel;
class InvariantRegistry;
struct InvariantResult;
class NarrationSink;

class StepPlayer {
public:
    static constexpr double kMinDelayMs = 0.0;
    static constexpr double kMaxDelayMs = 10000.0;
    static constexpr double kDefaultDelayMs = 500.0;
    /// The smallest non-zero delay `NudgeDelay` lands on: the default halved six
    /// times. Halving below it snaps to 0 ms, and doubling from 0 ms returns to
    /// it, so `+` and `-` walk the same ladder in both directions.
    static constexpr double kSmallestNudgedDelayMs = kDefaultDelayMs / 64.0;

    /// Hard ceiling on how many steps a single `Tick` may apply. It bounds both
    /// delay 0 and a huge frame delta, so no frame can wedge the process in the
    /// step loop; unspent time stays in the accumulator instead of being lost.
    static constexpr std::size_t kMaxStepsPerTick = 64;

    /// A replay checkpoint is stored every this many steps (when the model
    /// supports it).
    static constexpr std::size_t kCheckpointInterval = 64;

    /// "No step" sentinel: `FailedStep()` before anything broke.
    static constexpr std::size_t kNoStep = static_cast<std::size_t>(-1);

    explicit StepPlayer(IStepModel& model);

    StepPlayer(const StepPlayer&) = delete;
    StepPlayer& operator=(const StepPlayer&) = delete;

    // -----------------------------------------------------------------------
    // Navigation
    // -----------------------------------------------------------------------

    /// `Home`: reset the model and show step 0 of the current level.
    void Restart();

    /// Bring the model to step `k` of the current level, clamping to the last
    /// step. Deterministic for both rewindable and accumulating models.
    void SeekTo(std::size_t k);

    /// `N` / `->`: one step forward. Does nothing at the last step.
    void StepForward();

    /// `B` / `<-`: one step back. Does nothing at step 0.
    void StepBack();

    /// Advance the clock by `dtMs` milliseconds and apply at most
    /// `kMaxStepsPerTick` steps. Returns the number of steps applied. Returns 0
    /// while paused (pause holds) and 0 at the last step.
    std::size_t Tick(double dtMs);

    // -----------------------------------------------------------------------
    // Delay
    // -----------------------------------------------------------------------

    /// Delay between auto-advanced steps, clamped to [0, 10000] ms. A non-finite
    /// value falls back to the 500 ms default.
    void SetDelayMs(double delayMs);
    [[nodiscard]] double DelayMs() const noexcept { return delayMs_; }

    /// `+` (direction > 0) halves the delay (faster), `-` (direction < 0) doubles
    /// it (slower), both clamped to [0, 10000]. Halving below
    /// `kSmallestNudgedDelayMs` gives 0 ms; doubling 0 ms gives
    /// `kSmallestNudgedDelayMs`, so 0 ms is never a dead end.
    void NudgeDelay(int direction);

    // -----------------------------------------------------------------------
    // Pause / level
    // -----------------------------------------------------------------------

    void SetPaused(bool paused) noexcept { paused_ = paused; }
    void TogglePaused() noexcept { paused_ = !paused_; }
    [[nodiscard]] bool Paused() const noexcept { return paused_; }

    /// Switch step granularity. The step index is re-derived so the same
    /// underlying object stays under the cursor: the model's
    /// `CanonicalIndexOf()` is matched exactly when it is available, and the
    /// normalised progress fraction is preserved otherwise. An out-of-range
    /// level is ignored. No-op for the current level.
    void SetLevel(std::uint32_t level);

    [[nodiscard]] std::uint32_t Level() const noexcept { return level_; }
    [[nodiscard]] std::uint32_t LevelCount() const noexcept;
    [[nodiscard]] std::string_view LevelName() const;

    // -----------------------------------------------------------------------
    // Position / description
    // -----------------------------------------------------------------------

    [[nodiscard]] std::size_t StepIndex() const noexcept { return step_; }
    [[nodiscard]] std::size_t StepCount() const noexcept;
    /// 0 at the first step, 1 at the last; 1 for a single-step model.
    [[nodiscard]] double Progress() const noexcept;
    [[nodiscard]] bool Finished() const noexcept;
    [[nodiscard]] bool Rewindable() const noexcept;
    [[nodiscard]] StepInfo Describe() const;
    /// Regenerate the model's narration into `out` for the current step.
    void Narrate(NarrationSink& out) const;

    // -----------------------------------------------------------------------
    // Invariants
    // -----------------------------------------------------------------------

    /// Bind the registry the panel draws. The player then evaluates it after
    /// every step it applies and auto-pauses on the first red result that
    /// APPEARS during the replay. A red already present at step 0 does not
    /// pause (the banner and the red row still show it).
    void BindInvariants(InvariantRegistry& registry) noexcept { invariants_ = &registry; }
    [[nodiscard]] const InvariantRegistry* Invariants() const noexcept { return invariants_; }

    /// Evaluate the bound registry at the current step and apply the auto-pause
    /// rule. Called automatically after every `Apply`; call it directly only if
    /// the model changed without the player moving.
    void RefreshInvariants();

    /// Step at which the current red state was first reached, or `kNoStep`.
    [[nodiscard]] std::size_t FailedStep() const noexcept { return failedStep_; }
    /// The first red result at the current step, or nullptr when all are green.
    [[nodiscard]] const InvariantResult* Failure() const noexcept;
    /// True while the player is paused because of a red invariant.
    [[nodiscard]] bool AutoPausedOnFailure() const noexcept {
        return paused_ && failedStep_ != kNoStep;
    }

    // -----------------------------------------------------------------------
    // Diagnostics (used by tests and the narration panel)
    // -----------------------------------------------------------------------

    /// How many times the player had to replay (non-rewindable back-step).
    [[nodiscard]] std::size_t ReplayCount() const noexcept { return replayCount_; }
    /// How many checkpoints the replay cache currently holds.
    [[nodiscard]] std::size_t CheckpointCount() const noexcept { return checkpoints_.size(); }

private:
    void ApplyAt(std::size_t k);
    void ReplayTo(std::size_t target);
    void StoreCheckpoint(std::size_t k);
    [[nodiscard]] std::size_t ProgressTarget(std::uint32_t newLevel) const noexcept;

    IStepModel* model_ = nullptr;
    InvariantRegistry* invariants_ = nullptr;
    std::vector<std::string> checkpoints_;
    double delayMs_ = kDefaultDelayMs;
    double accumulatorMs_ = 0.0;
    std::uint32_t level_ = 0;
    std::size_t step_ = 0;
    std::size_t replayCount_ = 0;
    std::size_t failedStep_ = kNoStep;
    /// The red invariant the player already auto-paused on (empty when green):
    /// while that same invariant stays red the user's resume is honoured.
    std::string pausedOnRed_;
    bool paused_ = false;
    bool stateValid_ = false;
};

} // namespace nosp::render::example

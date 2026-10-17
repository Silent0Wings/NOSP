// test_step_player.cpp -- unit tests for the delay/step/level state machine.
//
// Everything here is headless: StepPlayer makes no Raylib call and this suite
// never creates a window. The model is a deterministic toy ("accumulating" and
// "rewindable" variants) whose snapshot JSON is the state fingerprint the
// step-back tests compare byte for byte.

#include "nosp/render/example/StepModel.hpp"
#include "nosp/render/example/StepPlayer.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdint>
#include <iosfwd>
#include <limits>
#include <sstream>
#include <string>
#include <string_view>

using nosp::render::example::CheckResult;
using nosp::render::example::InvariantRegistry;
using nosp::render::example::IStepModel;
using nosp::render::example::NarrationSink;
using nosp::render::example::StepInfo;
using nosp::render::example::StepPlayer;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                     \
    do {                                                                                \
        ++g_checks;                                                                     \
        if (!(cond)) {                                                                  \
            ++g_failures;                                                               \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);        \
        }                                                                               \
    } while (0)

#define CHECK_EQ(actual, expected)                                                      \
    do {                                                                                \
        ++g_checks;                                                                     \
        const auto a_ = (actual);                                                       \
        const auto e_ = (expected);                                                     \
        if (!(a_ == e_)) {                                                              \
            ++g_failures;                                                               \
            std::fprintf(stderr, "FAIL %s:%d: %s == %s (got %lld, want %lld)\n",        \
                         __FILE__, __LINE__, #actual, #expected,                        \
                         static_cast<long long>(a_), static_cast<long long>(e_));       \
        }                                                                               \
    } while (0)

/// A deterministic toy model. `CanonicalIndexOf` maps both levels onto the same
/// underlying object so a level change can be checked for position preservation.
class ToyModel final : public IStepModel {
public:
    ToyModel(std::size_t level0Count, std::size_t level1Count, bool rewindable,
             bool checkpoints, bool canonicalMapping = true)
        : level0Count_(level0Count),
          level1Count_(level1Count),
          rewindable_(rewindable),
          checkpoints_(checkpoints),
          canonicalMapping_(canonicalMapping) {}

    [[nodiscard]] std::size_t StepCount(std::uint32_t level) const override {
        return (level == 1) ? level1Count_ : level0Count_;
    }
    [[nodiscard]] std::uint32_t LevelCount() const override { return 2; }
    [[nodiscard]] std::string_view LevelName(std::uint32_t level) const override {
        return (level == 1) ? std::string_view("fine") : std::string_view("coarse");
    }

    void Reset() override {
        sum_ = 0.0;
        applied_ = 0;
        level_ = 0;
        step_ = 0;
    }

    void Apply(std::uint32_t level, std::size_t k) override {
        level_ = level;
        step_ = k;
        if (rewindable_) {
            // Pure function of (level, k): recompute from scratch.
            double total = 0.0;
            for (std::size_t j = 0; j <= k; ++j) total += Increment(level, j);
            sum_ = total;
            applied_ = k + 1;
        } else {
            sum_ += Increment(level, k);
            applied_ = k + 1;
        }
    }

    [[nodiscard]] bool Rewindable() const noexcept override { return rewindable_; }

    void Narrate(NarrationSink& out) const override {
        out.FieldF("sum", "%.17g", sum_);
        out.FieldF("applied", "%zu", applied_);
    }

    void RegisterInvariants(InvariantRegistry& reg) override {
        reg.Add("applied count matches the step", [this]() -> CheckResult {
            if (applied_ != step_ + 1) return CheckResult::Fail("applied != step + 1");
            return CheckResult::Pass("ok");
        });
    }

    void WriteSnapshotJson(std::ostream& os) const override {
        char buffer[256];
        std::snprintf(buffer, sizeof(buffer),
                      "{\"level\":%u,\"step\":%zu,\"applied\":%zu,\"canonical\":%lld,"
                      "\"sum\":%.17g}",
                      level_, step_, applied_,
                      static_cast<long long>(CanonicalIndexOf(level_, step_)), sum_);
        os << buffer;
    }

    [[nodiscard]] StepInfo Describe(std::uint32_t level, std::size_t k) const override {
        (void)k;
        return StepInfo{ "candidates", "ToyModel::Apply", level };
    }

    [[nodiscard]] std::int64_t CanonicalIndexOf(std::uint32_t level,
                                                std::size_t k) const noexcept override {
        if (!canonicalMapping_) return -1;
        if (level == 1) {
            const std::size_t divisor = (level0Count_ > 1) ? (level1Count_ - 1) / (level0Count_ - 1) : 1;
            const std::size_t canonical = (divisor == 0) ? k : k / divisor;
            return static_cast<std::int64_t>(std::min(canonical, level0Count_ - 1));
        }
        return static_cast<std::int64_t>(k);
    }

    [[nodiscard]] bool SupportsStateCheckpoints() const noexcept override { return checkpoints_; }

    void SaveState(std::ostream& os) const override {
        char buffer[160];
        std::snprintf(buffer, sizeof(buffer), "%u %zu %zu %.17g", level_, step_, applied_, sum_);
        os << buffer;
    }

    void LoadState(std::istream& is) override {
        is >> level_ >> step_ >> applied_ >> sum_;
    }

private:
    [[nodiscard]] static double Increment(std::uint32_t level, std::size_t k) {
        return 1.0 / static_cast<double>(k + 1) + 0.5 * static_cast<double>(level);
    }

    std::size_t level0Count_ = 0;
    std::size_t level1Count_ = 0;
    bool rewindable_ = false;
    bool checkpoints_ = false;
    bool canonicalMapping_ = true;
    double sum_ = 0.0;
    std::size_t applied_ = 0;
    std::uint32_t level_ = 0;
    std::size_t step_ = 0;
};

std::string SnapshotOf(const IStepModel& model) {
    std::ostringstream os;
    model.WriteSnapshotJson(os);
    return os.str();
}

/// The state reached by applying steps 0..k directly, with no player involved.
std::string FreshReplayJson(ToyModel& model, std::uint32_t level, std::size_t k) {
    model.Reset();
    for (std::size_t j = 0; j <= k; ++j) model.Apply(level, j);
    return SnapshotOf(model);
}

std::size_t DriveForTenSeconds(StepPlayer& player) {
    constexpr double kDtMs = 16.0;
    constexpr int kTicks = 625; // 625 * 16 ms = 10 s exactly
    std::size_t applied = 0;
    for (int i = 0; i < kTicks; ++i) applied += player.Tick(kDtMs);
    return applied;
}

void TestDelayDrivesExactStepCount() {
    ToyModel model(4096, 4096, false, false);
    StepPlayer player(model);
    player.SetPaused(false);

    struct Case {
        double delayMs;
        std::size_t expected;
    };
    const Case cases[] = { { 50.0, 200 }, { 500.0, 20 }, { 2000.0, 5 } };
    for (const Case& testCase : cases) {
        player.Restart();
        player.SetDelayMs(testCase.delayMs);
        CHECK_EQ(player.StepIndex(), 0u);
        const std::size_t applied = DriveForTenSeconds(player);
        CHECK_EQ(applied, testCase.expected);
        CHECK_EQ(player.StepIndex(), testCase.expected);
    }
}

void TestDelayZeroIsBudgeted() {
    ToyModel model(4096, 4096, false, false);
    StepPlayer player(model);
    player.SetPaused(false);
    player.Restart();
    player.SetDelayMs(0.0);

    std::size_t total = 0;
    for (int i = 0; i < 300; ++i) {
        const std::size_t applied = player.Tick(16.0);
        CHECK(applied <= StepPlayer::kMaxStepsPerTick);
        total += applied;
    }
    CHECK(total > 0);
    CHECK(total <= 300u * StepPlayer::kMaxStepsPerTick);

    // A single pathological delta must still be bounded.
    player.Restart();
    const std::size_t burst = player.Tick(1.0e9);
    CHECK(burst <= StepPlayer::kMaxStepsPerTick);
    CHECK(burst > 0);

    // And with a real delay, a huge delta cannot advance without bound either.
    player.Restart();
    player.SetDelayMs(500.0);
    const std::size_t bounded = player.Tick(1.0e9);
    CHECK(bounded <= StepPlayer::kMaxStepsPerTick);
    CHECK(bounded > 0);
}

void TestPauseHolds() {
    ToyModel model(64, 64, false, false);
    StepPlayer player(model);
    player.Restart();
    player.SeekTo(3);
    player.SetPaused(true);
    CHECK_EQ(player.Tick(100000.0), 0u);
    CHECK_EQ(player.StepIndex(), 3u);

    // A manual step still works while paused, and pause survives it.
    player.StepForward();
    CHECK_EQ(player.StepIndex(), 4u);
    CHECK(player.Paused());
    CHECK_EQ(player.Tick(100000.0), 0u);
    player.TogglePaused();
    CHECK(!player.Paused());
}

void TestSingleStepMovesExactlyOne() {
    ToyModel model(64, 64, false, true);
    StepPlayer player(model);
    player.SetPaused(true);
    player.Restart();
    player.SeekTo(10);
    player.StepForward();
    CHECK_EQ(player.StepIndex(), 11u);
    player.StepBack();
    CHECK_EQ(player.StepIndex(), 10u);
    player.StepBack();
    CHECK_EQ(player.StepIndex(), 9u);
}

void TestStepBackEqualsReplay() {
    ToyModel model(1024, 1024, /*rewindable*/ false, /*checkpoints*/ true);
    StepPlayer player(model);
    player.SetPaused(true);

    const std::size_t targets[] = { 1, 7, 63, 64, 65, 500 };
    for (const std::size_t k : targets) {
        const std::string fresh = FreshReplayJson(model, 0, k);

        // (a) step back once from k+1.
        player.Restart();
        player.SeekTo(k + 1);
        CHECK_EQ(player.StepIndex(), k + 1);
        player.StepBack();
        CHECK_EQ(player.StepIndex(), k);
        if (SnapshotOf(model) != fresh) {
            ++g_failures;
            std::fprintf(stderr, "FAIL step-back from %zu: json\n  got  %s\n  want %s\n", k + 1,
                         SnapshotOf(model).c_str(), fresh.c_str());
        }
        ++g_checks;

        // (b) walk back from far above, which forces the checkpoint cache to be
        // built, read and trimmed.
        player.Restart();
        player.SeekTo(700);
        for (std::size_t index = 700; index > k; --index) player.StepBack();
        CHECK_EQ(player.StepIndex(), k);
        if (SnapshotOf(model) != fresh) {
            ++g_failures;
            std::fprintf(stderr, "FAIL checkpoint replay to %zu: json\n  got  %s\n  want %s\n", k,
                         SnapshotOf(model).c_str(), fresh.c_str());
        }
        ++g_checks;
    }
    CHECK(player.ReplayCount() > 0);
    CHECK(model.SupportsStateCheckpoints());
}

void TestRewindableModelSeeksDirectly() {
    ToyModel model(1024, 1024, /*rewindable*/ true, /*checkpoints*/ false);
    StepPlayer player(model);
    player.SetPaused(true);

    const std::size_t targets[] = { 1, 7, 63, 64, 65, 500 };
    for (const std::size_t k : targets) {
        const std::string fresh = FreshReplayJson(model, 0, k);
        player.Restart();
        player.SeekTo(k + 1);
        player.StepBack();
        CHECK_EQ(player.StepIndex(), k);
        CHECK(SnapshotOf(model) == fresh);
    }
    CHECK_EQ(player.ReplayCount(), 0u);
}

void TestDelayClampAndNudge() {
    ToyModel model(64, 64, false, false);
    StepPlayer player(model);

    player.SetDelayMs(-5.0);
    CHECK(player.DelayMs() == 0.0);
    player.SetDelayMs(99999.0);
    CHECK(player.DelayMs() == StepPlayer::kMaxDelayMs);
    player.SetDelayMs(std::numeric_limits<double>::quiet_NaN());
    CHECK(player.DelayMs() == StepPlayer::kDefaultDelayMs);

    player.SetDelayMs(500.0);
    player.NudgeDelay(+1);
    CHECK(player.DelayMs() == 250.0);
    player.NudgeDelay(+1);
    CHECK(player.DelayMs() == 125.0);
    player.NudgeDelay(-1);
    CHECK(player.DelayMs() == 250.0);
    player.NudgeDelay(-1);
    CHECK(player.DelayMs() == 500.0);
    player.NudgeDelay(-1);
    CHECK(player.DelayMs() == 1000.0);

    player.SetDelayMs(0.0);
    player.NudgeDelay(+1);
    CHECK(player.DelayMs() == 0.0);

    // 0 ms is not a dead end: `-` climbs back (the old code doubled 0 into 0).
    player.SetDelayMs(0.0);
    player.NudgeDelay(-1);
    CHECK(player.DelayMs() == StepPlayer::kSmallestNudgedDelayMs);

    // `+` and `-` walk the same ladder: 500 -> 0 in seven presses, back in seven.
    player.SetDelayMs(StepPlayer::kDefaultDelayMs);
    for (int i = 0; i < 6; ++i) player.NudgeDelay(+1);
    CHECK(player.DelayMs() == StepPlayer::kSmallestNudgedDelayMs);
    player.NudgeDelay(+1);
    CHECK(player.DelayMs() == 0.0);
    for (int i = 0; i < 7; ++i) player.NudgeDelay(-1);
    CHECK(player.DelayMs() == StepPlayer::kDefaultDelayMs);

    // A delay set off the ladder (e.g. --delay-ms 1500) still reaches 0 and
    // comes back to a non-zero delay.
    player.SetDelayMs(1500.0);
    for (int i = 0; i < 16; ++i) player.NudgeDelay(+1);
    CHECK(player.DelayMs() == 0.0);
    player.NudgeDelay(-1);
    CHECK(player.DelayMs() > 0.0);

    player.SetDelayMs(StepPlayer::kMaxDelayMs);
    player.NudgeDelay(-1);
    CHECK(player.DelayMs() == StepPlayer::kMaxDelayMs);
}

void TestLevelChangePreservesPosition() {
    ToyModel model(11, 101, false, true);
    StepPlayer player(model);
    player.SetPaused(true);
    player.Restart();

    player.SeekTo(5);
    CHECK_EQ(player.Level(), 0u);
    CHECK_EQ(player.StepIndex(), 5u);

    player.SetLevel(1);
    CHECK_EQ(player.Level(), 1u);
    CHECK_EQ(player.StepIndex(), 50u); // the fine step that shows coarse object 5

    player.SetLevel(0);
    CHECK_EQ(player.Level(), 0u);
    CHECK_EQ(player.StepIndex(), 5u);

    // Out-of-range levels are ignored rather than wrapping.
    player.SetLevel(7);
    CHECK_EQ(player.Level(), 0u);

    // Without a canonical mapping the normalised progress is preserved instead:
    // step 5 of 11 is 0.5 through, which is step 50 of 101.
    ToyModel plain(11, 101, false, true, /*canonicalMapping*/ false);
    StepPlayer plainPlayer(plain);
    plainPlayer.Restart();
    plainPlayer.SeekTo(5);
    plainPlayer.SetLevel(1);
    CHECK_EQ(plainPlayer.StepIndex(), 50u);
}

void TestRestartAndEnd() {
    ToyModel model(32, 32, false, true);
    StepPlayer player(model);
    player.SetPaused(true);
    player.SeekTo(20);
    player.Restart();
    CHECK_EQ(player.StepIndex(), 0u);
    CHECK(SnapshotOf(model) == FreshReplayJson(model, 0, 0));

    player.SeekTo(999999);
    CHECK_EQ(player.StepIndex(), 31u);
    CHECK(player.Finished());
    player.StepForward();
    CHECK_EQ(player.StepIndex(), 31u);
    CHECK_EQ(player.Tick(10000.0), 0u);
    player.SeekTo(0);
    CHECK(!player.Finished());
    CHECK(player.Progress() == 0.0);
    player.SeekTo(31);
    CHECK(player.Progress() == 1.0);
}

void TestDescribeAndNarration() {
    ToyModel model(32, 32, false, false);
    StepPlayer player(model);
    player.Restart();
    player.SeekTo(4);

    const StepInfo info = player.Describe();
    CHECK(info.stage == "candidates");
    CHECK(info.function == "ToyModel::Apply");
    CHECK_EQ(info.level, 0u);
    CHECK(player.LevelName() == "coarse");
    CHECK_EQ(player.LevelCount(), 2u);
    CHECK(!player.Rewindable());

    NarrationSink sink;
    player.Narrate(sink);
    CHECK(sink.LineCount() == 2);
    CHECK(!sink.Truncated());
    player.Narrate(sink); // must replace, not append
    CHECK(sink.LineCount() == 2);
}

} // namespace

int main() {
    TestDelayDrivesExactStepCount();
    TestDelayZeroIsBudgeted();
    TestPauseHolds();
    TestSingleStepMovesExactlyOne();
    TestStepBackEqualsReplay();
    TestRewindableModelSeeksDirectly();
    TestDelayClampAndNudge();
    TestLevelChangePreservesPosition();
    TestRestartAndEnd();
    TestDescribeAndNarration();

    std::printf("step_player: %d checks, %d failures\n", g_checks, g_failures);
    return (g_failures == 0) ? 0 : 1;
}

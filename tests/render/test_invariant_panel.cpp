// test_invariant_panel.cpp -- the auto-pause rule and the headless `--verify`
// exit codes.
//
// The framework's central claim is that the red invariant the user sees and the
// red invariant `--verify` fails on are the same code path. This suite pins that
// twice: once through `StepPlayer` (auto-pause at the exact step that broke it)
// and once through `ExampleShell::RunWithStreams` with `--verify` (exit 1 and the
// invariant's name, step and value in the output).

#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/StepModel.hpp"

#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <initializer_list>
#include <iostream>
#include <sstream>
#include <string>
#include <string_view>
#include <vector>

using nosp::render::example::CheckResult;
using nosp::render::example::CheckStatus;
using nosp::render::example::ExampleShell;
using nosp::render::example::ExampleShellConfig;
using nosp::render::example::IExampleHost;
using nosp::render::example::InvariantRegistry;
using nosp::render::example::InvariantResult;
using nosp::render::example::IStepModel;
using nosp::render::example::IStepView;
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

constexpr std::size_t kSteps = 24;
constexpr std::size_t kInjectedFailureStep = 13;
constexpr const char* kInjectedName = "every candidate scored exactly once";

/// A tiny rewindable model. Two invariants: one that always holds and one that
/// can be told to go red from `failFrom` on (default `kInjectedFailureStep`; 0 =
/// red already at the first step).
class PanelModel final : public IStepModel, public IExampleHost {
public:
    explicit PanelModel(bool injectFailure, std::size_t failFrom = kInjectedFailureStep)
        : injectFailure_(injectFailure), failFrom_(failFrom) {}

    [[nodiscard]] std::size_t StepCount(std::uint32_t) const override { return kSteps; }
    [[nodiscard]] std::uint32_t LevelCount() const override { return 1; }
    [[nodiscard]] std::string_view LevelName(std::uint32_t) const override {
        return "per-candidate";
    }

    void Reset() override { step_ = 0; }
    void Apply(std::uint32_t, std::size_t k) override { step_ = k; }
    [[nodiscard]] bool Rewindable() const noexcept override { return true; }

    void Narrate(NarrationSink& out) const override { out.FieldF("candidate", "%zu", step_ + 1); }

    void RegisterInvariants(InvariantRegistry& reg) override {
        reg.Add("partition is complete", [this]() -> CheckResult {
            const std::size_t left = step_ + 1;
            const std::size_t right = kSteps - left;
            if (left + right != kSteps) {
                char detail[96];
                std::snprintf(detail, sizeof(detail), "left %zu + right %zu != %zu", left, right,
                              kSteps);
                return CheckResult::Fail(detail);
            }
            return CheckResult::Pass("left + right = 24 of 24");
        });

        reg.Add(kInjectedName, [this]() -> CheckResult {
            if (injectFailure_ && step_ >= failFrom_) {
                char detail[96];
                std::snprintf(detail, sizeof(detail), "candidate %zu is out of order", step_ + 1);
                return CheckResult::Fail(detail);
            }
            return CheckResult::Pass("all candidates in order");
        });
    }

    void WriteSnapshotJson(std::ostream& os) const override {
        os << "{\"candidate\": " << step_ << "}";
    }

    [[nodiscard]] StepInfo Describe(std::uint32_t level, std::size_t k) const override {
        (void)k;
        return StepInfo{ "candidates", "PanelModel::Apply", level };
    }

    bool SetMesh(nosp::render::MeshData&&, std::string_view) override { return true; }

private:
    bool injectFailure_ = false;
    std::size_t failFrom_ = kInjectedFailureStep;
    std::size_t step_ = 0;
};

class NullView final : public IStepView {
public:
    void Draw(const IStepModel&, const StepPlayer&, const NarrationSink&,
              const InvariantRegistry&) override {}
};

/// A model whose registry holds one Pass and one n/a: the player must never
/// auto-pause on the n/a result (plan §4 Stage 1).
class NaModel final : public IStepModel, public IExampleHost {
public:
    [[nodiscard]] std::size_t StepCount(std::uint32_t) const override { return 8; }
    [[nodiscard]] std::uint32_t LevelCount() const override { return 1; }
    [[nodiscard]] std::string_view LevelName(std::uint32_t) const override { return "per-step"; }
    void Reset() override {}
    void Apply(std::uint32_t, std::size_t k) override { step_ = k; }
    [[nodiscard]] bool Rewindable() const noexcept override { return true; }
    void Narrate(NarrationSink& out) const override { out.FieldF("step", "%zu", step_ + 1); }
    void RegisterInvariants(InvariantRegistry& reg) override {
        reg.Add("passes", []() { return CheckResult::Pass("holds"); });
        reg.Add("not applicable", []() { return CheckResult::NotApplicable("no data"); });
    }
    void WriteSnapshotJson(std::ostream& os) const override {
        os << "{\"step\": " << step_ << "}";
    }
    [[nodiscard]] StepInfo Describe(std::uint32_t level, std::size_t) const override {
        return StepInfo{ "na", "NaModel::Apply", level };
    }
    bool SetMesh(nosp::render::MeshData&&, std::string_view) override { return true; }

private:
    std::size_t step_ = 0;
};

/// A model with an invariant that is n/a on every step of every level, to pin
/// the vacuity rule (plan §4 Stage 2 Item 3 / HTP `G`).
class VacuityModel final : public IStepModel, public IExampleHost {
public:
    [[nodiscard]] std::size_t StepCount(std::uint32_t) const override { return 4; }
    [[nodiscard]] std::uint32_t LevelCount() const override { return 2; }
    [[nodiscard]] std::string_view LevelName(std::uint32_t level) const override {
        return (level == 0) ? std::string_view("level-a") : std::string_view("level-b");
    }
    void Reset() override {}
    void Apply(std::uint32_t, std::size_t) override {}
    [[nodiscard]] bool Rewindable() const noexcept override { return true; }
    void Narrate(NarrationSink& out) const override { out.Field("stage", "vacuity"); }
    void RegisterInvariants(InvariantRegistry& reg) override {
        reg.Add("always passes", []() { return CheckResult::Pass("holds"); });
        reg.Add("always n/a", []() { return CheckResult::NotApplicable("never applies"); });
    }
    void WriteSnapshotJson(std::ostream& os) const override { os << "{}"; }
    [[nodiscard]] StepInfo Describe(std::uint32_t level, std::size_t) const override {
        return StepInfo{ "vacuity", "VacuityModel::Apply", level };
    }
    bool SetMesh(nosp::render::MeshData&&, std::string_view) override { return true; }
};

/// `argv` needs `char*`, and every literal here is read-only: build the vector
/// once instead of const_cast-ing a `const char*[]` in place.
int RunShell(std::initializer_list<const char*> args, IStepModel& model, IStepView& view,
             const ExampleShellConfig& config, IExampleHost* host, std::ostream& out,
             std::ostream& err) {
    std::vector<char*> argv;
    argv.reserve(args.size());
    for (const char* arg : args) argv.push_back(const_cast<char*>(arg));
    return ExampleShell::RunWithStreams(static_cast<int>(argv.size()), argv.data(), model, view,
                                        config, host, out, err);
}

int ParseArgs(std::initializer_list<const char*> args, ExampleShell::Options& options,
              std::string& error) {
    std::vector<char*> argv;
    argv.reserve(args.size());
    for (const char* arg : args) argv.push_back(const_cast<char*>(arg));
    return ExampleShell::ParseArgs(static_cast<int>(argv.size()), argv.data(), options, error);
}

struct VerifyRun {
    int exitCode = 0;
    std::string output;
    std::string errors;
};

VerifyRun RunVerifyOn(PanelModel& model, NullView& view) {
    ExampleShellConfig config{};
    config.exampleId = "panel_test";
    config.title = "Panel Test";

    std::ostringstream out;
    std::ostringstream err;
    VerifyRun run;
    run.exitCode = RunShell({ "panel_test", "--verify" }, model, view, config, &model, out, err);
    run.output = out.str();
    run.errors = err.str();
    return run;
}

void TestRedInvariantAutoPausesAtTheBreakingStep() {
    PanelModel model(/*injectFailure*/ true);
    InvariantRegistry invariants;
    model.RegisterInvariants(invariants);

    StepPlayer player(model);
    player.BindInvariants(invariants);
    player.SetDelayMs(500.0);
    player.SetPaused(false);
    player.Restart();

    int ticks = 0;
    while (!player.Paused() && ticks < 100) {
        player.Tick(500.0);
        ++ticks;
    }

    CHECK(player.Paused());
    CHECK(player.AutoPausedOnFailure());
    CHECK_EQ(player.StepIndex(), kInjectedFailureStep);
    CHECK_EQ(player.FailedStep(), kInjectedFailureStep);
    CHECK_EQ(invariants.FailureCount(), 1u);
    CHECK_EQ(invariants.EvaluatedStep(), kInjectedFailureStep);

    const InvariantResult* failure = player.Failure();
    CHECK(failure != nullptr);
    if (failure != nullptr) {
        CHECK(failure->name == kInjectedName);
        CHECK(!failure->ok());
        CHECK_EQ(failure->step, kInjectedFailureStep);
        CHECK(failure->detail.find("candidate 14") != std::string_view::npos);
    }

    // Once paused, auto-advance holds: exactly the step that broke it is shown.
    CHECK_EQ(player.Tick(100000.0), 0u);
    CHECK_EQ(player.StepIndex(), kInjectedFailureStep);

    // Stepping back before the failure clears the red state: the checks are
    // state-driven, not sticky. The pause itself stays until the user resumes.
    player.StepBack();
    CHECK(invariants.AllPass());
    CHECK_EQ(player.FailedStep(), StepPlayer::kNoStep);
    CHECK(player.Failure() == nullptr);
}

// A red invariant pauses ONCE: after the user resumes, the same invariant
// staying red does not re-pause every step (it used to: E09 on an unbound run
// could not play its epoch level at all). Turning green clears it, so a new red
// pauses again.
void TestPersistentRedPausesOnce() {
    PanelModel model(/*injectFailure*/ true);
    InvariantRegistry invariants;
    model.RegisterInvariants(invariants);

    StepPlayer player(model);
    player.BindInvariants(invariants);
    player.SetDelayMs(500.0);
    player.SetPaused(false);
    player.Restart();

    int ticks = 0;
    while (!player.Paused() && ticks < 100) {
        player.Tick(500.0);
        ++ticks;
    }
    CHECK(player.AutoPausedOnFailure());
    CHECK_EQ(player.StepIndex(), kInjectedFailureStep);

    // Resume: the model stays red from step 13 to the end, and playback must
    // run through all of it (it used to re-pause on every step).
    player.SetPaused(false);
    for (int i = 0; i < 100 && player.StepIndex() + 1 < kSteps; ++i) player.Tick(500.0);
    CHECK_EQ(player.StepIndex(), kSteps - 1);
    CHECK(!player.Paused());
    CHECK(!invariants.AllPass());
    CHECK_EQ(player.FailedStep(), kInjectedFailureStep); // the banner still says where it began

    // Back to a green step clears it; red again -> pauses again.
    player.SeekTo(kInjectedFailureStep - 1);
    CHECK(invariants.AllPass());
    CHECK(!player.Paused());
    player.StepForward();
    CHECK(!invariants.AllPass());
    CHECK(player.Paused());
}

// A red that is already present at the FIRST step is not something the replay
// ran into: it does not auto-pause (E09 on an unbound run opened paused on a
// red banner, read as "all broken"). The banner and the red row still show it,
// and playback runs to the end with no keypress. Stepping back to step 0 does
// not pause either.
void TestRedAtStartDoesNotAutoPause() {
    PanelModel model(/*injectFailure*/ true, /*failFrom*/ 0);
    InvariantRegistry invariants;
    model.RegisterInvariants(invariants);

    StepPlayer player(model);
    player.BindInvariants(invariants);
    player.SetDelayMs(0.0);
    player.SetPaused(false);
    player.Restart();

    CHECK(!player.Paused());
    CHECK(!invariants.AllPass());
    CHECK_EQ(player.StepIndex(), 0u);
    CHECK_EQ(player.FailedStep(), 0u); // the banner still says red since step 0
    CHECK(player.Failure() != nullptr);

    for (int i = 0; i < 100 && player.StepIndex() + 1 < kSteps; ++i) player.Tick(16.0);
    CHECK_EQ(player.StepIndex(), kSteps - 1);
    CHECK(!player.Paused());
    CHECK_EQ(player.FailedStep(), 0u);

    player.SeekTo(0);
    CHECK(!player.Paused());
    CHECK_EQ(player.FailedStep(), 0u);
}

void TestGreenInvariantsNeverPause() {
    PanelModel model(/*injectFailure*/ false);
    InvariantRegistry invariants;
    model.RegisterInvariants(invariants);

    StepPlayer player(model);
    player.BindInvariants(invariants);
    player.SetDelayMs(50.0);
    player.SetPaused(false);
    player.Restart();

    for (int i = 0; i < 100; ++i) player.Tick(16.0);
    CHECK(!player.Paused());
    CHECK_EQ(player.FailedStep(), StepPlayer::kNoStep);
    CHECK(invariants.AllPass());
    CHECK_EQ(invariants.FailureCount(), 0u);
}

void TestVerifyFailsAndNamesTheInvariant() {
    PanelModel model(/*injectFailure*/ true);
    NullView view;
    const VerifyRun run = RunVerifyOn(model, view);

    CHECK_EQ(run.exitCode, ExampleShell::kExitVerifyFailed);
    CHECK(run.output.find(kInjectedName) != std::string::npos);
    CHECK(run.output.find("FAIL invariant") != std::string::npos);
    CHECK(run.output.find("at level 0 step 13") != std::string::npos); // RunVerify names the level (audit B5)
    CHECK(run.output.find("candidate 14 is out of order") != std::string::npos);
    CHECK(run.output.find("VERIFY OK") == std::string::npos);
    CHECK(run.output.find("VERIFY FAILED") != std::string::npos);

    // Echo the captured failure text so a CI log shows exactly what the CLI
    // contract requires on the red path.
    const std::size_t firstFailure = run.output.find("FAIL invariant");
    if (firstFailure != std::string::npos) {
        std::printf("---- captured --verify failure text ----\n%s----\n",
                    run.output.substr(firstFailure).c_str());
    }
}

void TestVerifyPassesWhenGreen() {
    PanelModel model(/*injectFailure*/ false);
    NullView view;
    const VerifyRun run = RunVerifyOn(model, view);

    CHECK_EQ(run.exitCode, ExampleShell::kExitOk);
    CHECK(run.output.find("VERIFY OK (24 steps, 48 checks: 48 pass, 0 red, 0 n/a, 1 level(s))") != std::string::npos);
    CHECK(run.output.find("FAIL invariant") == std::string::npos);
    // Every registered invariant is in the table: the headless check and the
    // on-screen panel read one registry.
    CHECK(run.output.find("partition is complete") != std::string::npos);
    CHECK(run.output.find(kInjectedName) != std::string::npos);
}

void TestBadCliValues() {
    ExampleShell::Options options;
    std::string error;

    CHECK_EQ(ParseArgs({ "prog", "--delay-ms", "99999" }, options, error),
             ExampleShell::kExitBadCli);
    CHECK(error.find("--delay-ms") != std::string::npos);
    CHECK(error.find("99999") != std::string::npos);

    CHECK_EQ(ParseArgs({ "prog", "--delay-ms", "-1" }, options, error),
             ExampleShell::kExitBadCli);

    CHECK_EQ(ParseArgs({ "prog", "--not-a-flag" }, options, error), ExampleShell::kExitBadCli);
    CHECK(error.find("--not-a-flag") != std::string::npos);

    CHECK_EQ(ParseArgs({ "prog", "--mesh" }, options, error), ExampleShell::kExitBadCli);

    // --window WxH: at least 960x600 (the window's minimum size), nothing
    // trailing, no missing half.
    for (const char* bad : { "800x600", "1280x500", "1280", "1280x", "x720", "1280x720junk",
                             "1280*720", "-1280x720", "99999x720" }) {
        CHECK_EQ(ParseArgs({ "prog", "--window", bad }, options, error),
                 ExampleShell::kExitBadCli);
        CHECK(error.find("--window") != std::string::npos);
    }
    CHECK_EQ(ParseArgs({ "prog", "--window" }, options, error), ExampleShell::kExitBadCli);
    ExampleShell::Options windowed;
    CHECK_EQ(ParseArgs({ "prog", "--window", "2560x1440" }, windowed, error),
             ExampleShell::kExitOk);
    CHECK_EQ(windowed.windowWidth, 2560);
    CHECK_EQ(windowed.windowHeight, 1440);
    ExampleShell::Options defaults;
    CHECK_EQ(ParseArgs({ "prog" }, defaults, error), ExampleShell::kExitOk);
    CHECK_EQ(defaults.windowWidth, 0); // 0 = the example's configured size

    ExampleShell::Options parsed;
    CHECK_EQ(ParseArgs({ "prog", "--smoke", "30", "--delay-ms", "250", "--step-level", "0",
                         "--start-step", "3", "--seed", "7", "--snapshot-dir", "snaps" },
                       parsed, error),
             ExampleShell::kExitOk);
    CHECK_EQ(parsed.smokeSteps, 30);
    CHECK(parsed.delayMs == 250.0);
    CHECK_EQ(parsed.startStep, 3u);
    CHECK_EQ(parsed.seed, 7u);
    CHECK(parsed.snapshotDir == "snaps");
}

void TestStartStepPastTheEndExitsThree() {
    PanelModel model(/*injectFailure*/ false);
    NullView view;
    ExampleShellConfig config{};
    config.exampleId = "panel_test";

    std::ostringstream out;
    std::ostringstream err;
    const int rc = RunShell({ "panel_test", "--verify", "--start-step", "999999" }, model, view,
                            config, nullptr, out, err);
    CHECK_EQ(rc, ExampleShell::kExitBadCli);
    CHECK(err.str().find("--start-step") != std::string::npos);
    CHECK(err.str().find("999999") != std::string::npos);
}

void TestUnknownLevelExitsThree() {
    PanelModel model(/*injectFailure*/ false);
    NullView view;
    ExampleShellConfig config{};
    config.exampleId = "panel_test";

    std::ostringstream out;
    std::ostringstream err;
    const int rc = RunShell({ "panel_test", "--verify", "--step-level", "5" }, model, view, config,
                            nullptr, out, err);
    CHECK_EQ(rc, ExampleShell::kExitBadCli);
    CHECK(err.str().find("--step-level") != std::string::npos);
}

void TestMissingMeshExitsTwoWithoutFallback() {
    PanelModel model(/*injectFailure*/ false);
    NullView view;
    ExampleShellConfig config{};
    config.exampleId = "panel_test";

    std::ostringstream out;
    std::ostringstream err;
    const int rc = RunShell({ "panel_test", "--verify", "--mesh", "does_not_exist.obj" }, model,
                            view, config, nullptr, out, err);
    CHECK_EQ(rc, ExampleShell::kExitMeshUnavailable);
    CHECK(err.str().find("does_not_exist.obj") != std::string::npos);
    CHECK(err.str().find("synthetic") != std::string::npos);
    CHECK(out.str().find("VERIFY OK") == std::string::npos);

    CHECK(!ExampleShell::LoadRequestedMesh("does_not_exist.obj").ok);
    CHECK(ExampleShell::LoadRequestedMesh("").ok); // the canonical bunny is present
}

void TestTriStateCounts() {
    InvariantRegistry registry;
    registry.Add("passes", []() { return CheckResult::Pass("holds"); });
    registry.Add("fails", []() { return CheckResult::Fail("does not hold"); });
    registry.Add("not applicable", []() { return CheckResult::NotApplicable("no data"); });
    registry.EvaluateAll(0);

    CHECK_EQ(registry.PassCount(), 1u);
    CHECK_EQ(registry.FailureCount(), 1u);
    CHECK_EQ(registry.NotApplicableCount(), 1u);
    CHECK(!registry.AllPass()); // the Fail is a failure, the n/a is not
    const InvariantResult* failure = registry.FirstFailure();
    CHECK(failure != nullptr);
    if (failure != nullptr) CHECK(failure->name == "fails");
    CHECK_EQ(registry.Result(2).status, CheckStatus::NotApplicable);
    CHECK(registry.Result(0).ok());
    CHECK(!registry.Result(1).ok());
    CHECK(!registry.Result(2).ok()); // n/a is not a pass
}

void TestEmptyReasonNaBecomesFail() {
    const CheckResult empty = CheckResult::NotApplicable("");
    CHECK_EQ(empty.status, CheckStatus::Fail);
    CHECK(empty.detail == "n/a without a reason");

    const CheckResult real = CheckResult::NotApplicable("level 0 only");
    CHECK_EQ(real.status, CheckStatus::NotApplicable);
    CHECK(real.detail == "level 0 only");
}

void TestNaDoesNotAutoPause() {
    NaModel model;
    InvariantRegistry invariants;
    model.RegisterInvariants(invariants);

    StepPlayer player(model);
    player.BindInvariants(invariants);
    player.SetDelayMs(0.0);
    player.SetPaused(false);
    player.Restart();

    for (int i = 0; i < 16; ++i) player.Tick(16.0);
    CHECK(!player.Paused());
    CHECK_EQ(player.FailedStep(), StepPlayer::kNoStep);
    CHECK(player.Failure() == nullptr);
    CHECK(invariants.AllPass());
    CHECK_EQ(invariants.PassCount(), 1u);
    CHECK_EQ(invariants.NotApplicableCount(), 1u);
    CHECK_EQ(invariants.FailureCount(), 0u);
}

void TestVacuityRuleAllLevels() {
    VacuityModel model;
    NullView view;
    ExampleShellConfig config{};
    config.exampleId = "vacuity_test";

    std::ostringstream out;
    std::ostringstream err;
    const int rc = RunShell({ "vacuity_test", "--verify-all-levels" }, model, view, config, &model,
                            out, err);
    CHECK_EQ(rc, ExampleShell::kExitVerifyFailed);
    CHECK(out.str().find("never applicable") != std::string::npos);
    CHECK(out.str().find("always n/a") != std::string::npos);
    CHECK(out.str().find("VERIFY OK") == std::string::npos);
    CHECK(out.str().find("VERIFY FAILED") != std::string::npos);
}

void TestVacuityRuleSingleLevelWarns() {
    VacuityModel model;
    NullView view;
    ExampleShellConfig config{};
    config.exampleId = "vacuity_test";

    std::ostringstream out;
    std::ostringstream err;
    const int rc = RunShell({ "vacuity_test", "--verify", "--step-level", "0" }, model, view,
                            config, &model, out, err);
    CHECK_EQ(rc, ExampleShell::kExitOk);
    CHECK(out.str().find("WARN invariant") != std::string::npos);
    CHECK(out.str().find("not applicable at level 0") != std::string::npos);
    CHECK(out.str().find("VERIFY OK") != std::string::npos);
}

} // namespace

int main() {
    TestRedInvariantAutoPausesAtTheBreakingStep();
    TestPersistentRedPausesOnce();
    TestRedAtStartDoesNotAutoPause();
    TestGreenInvariantsNeverPause();
    TestVerifyFailsAndNamesTheInvariant();
    TestVerifyPassesWhenGreen();
    TestBadCliValues();
    TestStartStepPastTheEndExitsThree();
    TestUnknownLevelExitsThree();
    TestMissingMeshExitsTwoWithoutFallback();
    TestTriStateCounts();
    TestEmptyReasonNaBecomesFail();
    TestNaDoesNotAutoPause();
    TestVacuityRuleAllLevels();
    TestVacuityRuleSingleLevelWarns();

    std::printf("invariant_panel: %d checks, %d failures\n", g_checks, g_failures);
    return (g_failures == 0) ? 0 : 1;
}

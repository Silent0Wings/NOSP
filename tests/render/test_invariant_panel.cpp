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
/// can be told to go red from `kInjectedFailureStep` on.
class PanelModel final : public IStepModel, public IExampleHost {
public:
    explicit PanelModel(bool injectFailure) : injectFailure_(injectFailure) {}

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
            if (injectFailure_ && step_ >= kInjectedFailureStep) {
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
    std::size_t step_ = 0;
};

class NullView final : public IStepView {
public:
    void Draw(const IStepModel&, const StepPlayer&, const NarrationSink&,
              const InvariantRegistry&) override {}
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
        CHECK(!failure->ok);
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
    CHECK(run.output.find("VERIFY OK") != std::string::npos);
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

} // namespace

int main() {
    TestRedInvariantAutoPausesAtTheBreakingStep();
    TestGreenInvariantsNeverPause();
    TestVerifyFailsAndNamesTheInvariant();
    TestVerifyPassesWhenGreen();
    TestBadCliValues();
    TestStartStepPastTheEndExitsThree();
    TestUnknownLevelExitsThree();
    TestMissingMeshExitsTwoWithoutFallback();

    std::printf("invariant_panel: %d checks, %d failures\n", g_checks, g_failures);
    return (g_failures == 0) ? 0 : 1;
}

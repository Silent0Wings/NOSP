// test_training_replay_model.cpp -- E09 model unit test (no window).
//
// Covers the three live invariants the plan names for E09:
//   * the curve equals the real run data that was loaded (`metrics.csv`);
//   * the fingerprint chain reports MATCH for a bound run;
//   * an UNBOUND run directory turns the fingerprint invariant red (the plan's
//     `e09_unbound_run_red`).
// The unbound case is a real directory on disk that carries no run binding --
// the failure comes out of the model's own file reads, not out of a flag.
//
// It also covers the honest-absence side of the held-out axis. A run with no
// matching predictions file registers `e09_held_out_absence_is_honest` instead
// of `e09_held_out_state_is_honest`, and that invariant must hold on EVERY step
// -- no held-out view, exactly one step on the held-out level, and
// `kHeldOutUnavailable` as the stated reason -- rather than degrade to the
// vacuous n/a that `--verify-all-levels` rejects. Three negative tests run
// against a copy of the BOUND fixture run (`argv[1]`) with its predictions file
// removed (since 2026-10-17 the fixture exports its own held-out predictions):
// each injects exactly one dishonest-absence fault (a stray held-out row, a
// second step, a blanked reason) and requires both the registry walk and the
// real `--verify-all-levels` shell path to go red naming the absence invariant.

#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/StepPlayer.hpp"
#include "nosp/render/example/models/TrainingReplayModel.hpp"

#include <cstdio>
#include <filesystem>
#include <sstream>
#include <string>
#include <string_view>
#include <utility>

using nosp::render::example::CheckStatus;
using nosp::render::example::ExampleShell;
using nosp::render::example::ExampleShellConfig;
using nosp::render::example::InvariantRegistry;
using nosp::render::example::InvariantResult;
using nosp::render::example::IStepView;
using nosp::render::example::StepPlayer;
using nosp::render::example::TrainingReplayModel;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                              \
    do {                                                                         \
        ++g_checks;                                                              \
        if (!(cond)) {                                                           \
            ++g_failures;                                                        \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
        }                                                                        \
    } while (0)

/// `.ignore/training_runs/<name>`: a real run with a metrics.csv series and a
/// matching exported predictions file.
constexpr const char* kRunWithSeries = ".ignore/training_runs/model1_generalizer_20261002-211128";
/// A real directory that carries no run binding at all.
constexpr const char* kUnboundDirectory = "tools/training/runs";

bool WalkLevel0(TrainingReplayModel& model, InvariantRegistry& invariants,
                std::size_t& redSteps) {
    StepPlayer player(model);
    player.BindInvariants(invariants);
    player.Restart();
    redSteps = 0;
    const std::size_t steps = model.StepCount(0);
    for (std::size_t k = 0; k < steps; ++k) {
        player.SeekTo(k);
        if (!invariants.AllPass()) ++redSteps;
    }
    return steps > 0;
}

/// A step view that draws nothing: the headless `--verify` path never calls it.
class NullView final : public IStepView {
public:
    void Draw(const nosp::render::example::IStepModel&, const nosp::render::example::StepPlayer&,
              const nosp::render::example::NarrationSink&,
              const nosp::render::example::InvariantRegistry&) override {}
};

/// Index of the evaluated result whose name is `name`, or kNotFound.
constexpr std::size_t kNotFound = static_cast<std::size_t>(-1);
std::size_t InvariantIndex(const InvariantRegistry& registry, std::string_view name) {
    for (std::size_t i = 0; i < registry.ResultCount(); ++i) {
        if (registry.Result(i).name == name) return i;
    }
    return kNotFound;
}

/// Walk every step of level 0 (per-epoch) and report whether the registry is
/// red on ALL of them. False for an empty level.
bool WalkLevel0AllRed(TrainingReplayModel& model, InvariantRegistry& invariants) {
    StepPlayer player(model);
    player.BindInvariants(invariants);
    player.Restart();
    const std::size_t steps = model.StepCount(0);
    if (steps == 0) return false;
    for (std::size_t k = 0; k < steps; ++k) {
        player.SeekTo(k);
        if (invariants.AllPass()) return false;
    }
    return true;
}

/// Run the real headless `--verify-all-levels` path over `model` and return the
/// shell's exit code, leaving the printed report in `out`.
int RunVerifyAllLevels(TrainingReplayModel& model, std::ostringstream& out,
                       std::ostringstream& err) {
    static NullView view;
    ExampleShellConfig config{};
    config.title = "E09 Training Replay";
    config.exampleId = "training_replay";
    char arg0[] = "nosp_ex_training_replay";
    char arg1[] = "--verify-all-levels";
    char* argv[] = { arg0, arg1 };
    return ExampleShell::RunWithStreams(2, argv, model, view, config, &model, out, err);
}

/// One negative case for `e09_held_out_absence_is_honest` (plan Stage 3 item 2):
/// inject exactly ONE dishonest-absence fault into the BOUND fixture run and
/// prove both that the registry walk goes red naming the absence invariant, and
/// that the real shell's `--verify-all-levels` exits 1 naming it. `what` names
/// the check that was broken.
void AbsenceFaultIsCaught(const std::string& runDir,
                          TrainingReplayModel::HeldOutAbsenceFault fault, const char* what) {
    // (a) The registry walk. The fault must be set BEFORE SetMesh because Load()
    //     is what applies it, exactly as the shell's own SetMesh would.
    nosp::render::MeshLoadResult bunny = nosp::render::LoadBunnyMesh();
    CHECK(bunny.ok);
    if (!bunny.ok) return;
    const std::string meshPath = bunny.path;

    TrainingReplayModel model;
    CHECK(model.SetRunDirectory(runDir));
    model.SetHeldOutAbsenceFaultForTest(fault);
    CHECK(model.SetMesh(std::move(bunny.mesh), meshPath));
    CHECK(!model.HeldOutAvailable());

    InvariantRegistry invariants;
    model.RegisterInvariants(invariants);
    CHECK(invariants.Count() == 6);
    CHECK(WalkLevel0AllRed(model, invariants));
    const InvariantResult* failure = invariants.FirstFailure();
    const std::string redName = failure ? std::string(failure->name) : std::string();
    CHECK(redName == "e09_held_out_absence_is_honest");

    // (b) The real headless verify path walks the same registry level by level.
    //     The un-injected baseline checked by the caller is green, so exit 1
    //     here is attributable to the injected fault alone.
    TrainingReplayModel shellModel;
    CHECK(shellModel.SetRunDirectory(runDir));
    shellModel.SetHeldOutAbsenceFaultForTest(fault);
    std::ostringstream out;
    std::ostringstream err;
    const int rc = RunVerifyAllLevels(shellModel, out, err);
    CHECK(rc == ExampleShell::kExitVerifyFailed);
    CHECK(out.str().find("e09_held_out_absence_is_honest") != std::string::npos);
    std::printf("  absence fault %-16s -> red '%s', --verify-all-levels exit %d\n",
                what, redName.c_str(), rc);
}

} // namespace

int main(int argc, char** argv) {
    nosp::render::MeshLoadResult mesh = nosp::render::LoadBunnyMesh();
    CHECK(mesh.ok);
    if (!mesh.ok || mesh.mesh.Empty()) {
        std::printf("training_replay_model: %d checks, %d failures (mesh unavailable)\n",
                    g_checks, g_failures);
        return 1;
    }

    // =======================================================================
    // A bound run with a real per-epoch series and matching predictions
    // =======================================================================
    // .ignore/training_runs/ is git-ignored, so a fresh clone has no such run: a
    // missing directory is reported as SKIP, not as a failure of the replay code.
    if (!std::filesystem::is_directory(kRunWithSeries)) {
        std::printf("SKIP real-run block: %s not present (git-ignored local data)\n", kRunWithSeries);
    } else {
        TrainingReplayModel model;
        CHECK(model.SetRunDirectory(kRunWithSeries));
        CHECK(model.SetMesh(std::move(mesh.mesh), mesh.path));

        CHECK(model.Loaded());
        CHECK(model.RunName() == "model1_generalizer_20261002-211128");
        CHECK(model.ConfigLoadStatus().rfind("loaded", 0) == 0);
        CHECK(model.SummaryLoadStatus() == "loaded");
        CHECK(model.ManifestLoadStatus() == "loaded");
        CHECK(model.Monitor() == "val_loss");
        CHECK(model.ConfigSeed() == 1337);

        // The per-epoch series is the run's real metrics.csv.
        CHECK(model.EpochSeriesAvailable());
        CHECK(model.EpochSeriesPath().find("metrics.csv") != std::string::npos);
        CHECK(model.Epochs().size() == 49); // the run recorded epochs_run = 49
        CHECK(model.SummaryEpochsRun() == 49);
        CHECK(model.StepCount(0) == 49);

        // The held-out level is the real exported predictions file.
        CHECK(model.HeldOutAvailable());
        CHECK(model.PredictionsPath().find("m2_predictions_interleaved.csv") != std::string::npos);
        CHECK(model.HeldOut().size() == 500); // test_indices=500
        CHECK(model.StepCount(1) == 500);

        // This is the 2026-10-02 M2 run: its manifest records no dataset hash
        // (UNBOUND_RUNS.md), so the chain must be UNBOUND even though a file
        // with the dataset's name exists today (audit_20261006-182259, B4).
        CHECK(model.Status() == TrainingReplayModel::ChainStatus::Unbound);
        CHECK(model.DatasetSha256().size() == 64);
        CHECK(model.ConfigEchoSha256().size() == 64);
        CHECK(model.SummaryConfigSha256() == model.ConfigEchoSha256());
        CHECK(model.OnnxSha256().size() == 64);

        InvariantRegistry invariants;
        model.RegisterInvariants(invariants);
        CHECK(!invariants.Overflowed());
        CHECK(invariants.Count() >= 6);

        // Unbound => the fingerprint invariant is red on every epoch step.
        std::size_t redSteps = 0;
        CHECK(WalkLevel0(model, invariants, redSteps));
        CHECK(redSteps == model.StepCount(0));

        std::printf("e09 M2 run (unbound): %s\n", model.RunDirectory().c_str());
        std::printf("  files parsed: config.yaml (%s), manifest.json (%s), summary.json (%s), "
                    "metrics.csv (%zu epochs), %s (%zu held-out views)\n",
                    model.ConfigLoadStatus().c_str(), model.ManifestLoadStatus().c_str(),
                    model.SummaryLoadStatus().c_str(), model.Epochs().size(),
                    model.PredictionsPath().c_str(), model.HeldOut().size());
        std::printf("  fingerprint %s: dataset %s / run echo %s / onnx %s\n", model.StatusName(),
                    model.DatasetSha256().substr(0, 16).c_str(),
                    model.ConfigEchoSha256().substr(0, 16).c_str(),
                    model.OnnxSha256().substr(0, 16).c_str());
        std::printf("  held-out axis matches: %zu / %zu (predictions binding: %s)\n",
                    model.HeldOutAxisMatches(), model.HeldOut().size(),
                    model.PredictionsBinding().c_str());

        // The window path, as the shell drives it: start, the fingerprint is
        // already red at step 0 (unbound run) and that red is NOT auto-paused
        // on (it was not reached by the replay); the banner still shows it. The
        // player must play to the last epoch with no Space at all (it used to
        // re-pause on every step, then once at step 0).
        {
            StepPlayer live(model);
            live.BindInvariants(invariants);
            live.SetDelayMs(150.0);
            live.SetPaused(false);
            live.Restart();
            CHECK(!live.Paused());         // red from step 0: no auto-pause
            CHECK(live.StepIndex() == 0);
            CHECK(live.FailedStep() == 0); // the banner still says red since step 0
            for (int frame = 0; frame < 2000 && live.StepIndex() + 1 < live.StepCount(); ++frame) {
                live.Tick(16.7);
            }
            CHECK(live.StepIndex() + 1 == live.StepCount());
            CHECK(!live.Paused());
            std::printf("  live replay of the unbound run: reached epoch %zu / %zu with no Space\n",
                        live.StepIndex() + 1, live.StepCount());
        }

        // Narration names the real files it read.
        nosp::render::example::NarrationSink narration;
        StepPlayer player(model);
        player.Narrate(narration);
        bool namesMetrics = false;
        for (std::size_t i = 0; i < narration.LineCount(); ++i) {
            if (narration.Line(i).find("metrics.csv") != std::string_view::npos) {
                namesMetrics = true;
            }
        }
        CHECK(namesMetrics);

        // Snapshot determinism (framework contract).
        player.SeekTo(7);
        std::ostringstream a;
        std::ostringstream b;
        model.WriteSnapshotJson(a);
        player.SeekTo(41);
        player.SeekTo(7);
        model.WriteSnapshotJson(b);
        CHECK(a.str() == b.str());
    }

    // =======================================================================
    // The default run: the NEWEST run under tools/training/runs, by the
    // YYYYMMDD-HHMMSS its name ends with. The model used to compare whole
    // names, so the config prefix decided ("model1_soft_ce_20261006-..." beat
    // the newer "model1_cost_aware_20261009-..."); the expected run is found
    // here independently, by scanning the timestamps.
    // =======================================================================
    {
        std::string expected;
        std::string expectedStamp;
        {
            std::error_code ec;
            for (const auto& entry : std::filesystem::directory_iterator(kUnboundDirectory, ec)) {
                if (!entry.is_directory()) continue;
                const std::string name = entry.path().filename().string();
                if (name.size() < 15) continue;
                const std::string stamp = name.substr(name.size() - 15);
                if (stamp[8] != '-') continue;
                if (stamp > expectedStamp) {
                    expectedStamp = stamp;
                    expected = name;
                }
            }
        }
        CHECK(!expected.empty());

        TrainingReplayModel model;
        nosp::render::MeshLoadResult mesh2 = nosp::render::LoadBunnyMesh();
        CHECK(mesh2.ok);
        CHECK(model.SetMesh(std::move(mesh2.mesh), mesh2.path));
        CHECK(!model.RunDirectory().empty());
        const std::filesystem::path selected(model.RunDirectory());
        CHECK(selected.parent_path().filename().string() == "runs");
        CHECK(selected.filename().string() == expected);

        // The curve is there exactly when the run has a metrics.csv.
        const bool hasMetrics = std::filesystem::is_regular_file(selected / "metrics.csv");
        CHECK(model.EpochSeriesAvailable() == hasMetrics);
        if (!hasMetrics) {
            CHECK(model.StepCount(0) == 1);
            CHECK(model.EpochUnavailableReason() == TrainingReplayModel::kEpochUnavailable);
        }
        // Every checked-in run is unbound (its manifest records no dataset hash),
        // so the fingerprint invariant is red on every step (B4): the example
        // must agree with export_predictions.py, which refuses such runs (exit 4).
        CHECK(model.Status() == TrainingReplayModel::ChainStatus::Unbound);

        InvariantRegistry invariants;
        model.RegisterInvariants(invariants);
        std::size_t redSteps = 0;
        (void)WalkLevel0(model, invariants, redSteps);
        CHECK(redSteps == model.StepCount(0));
        CHECK(invariants.Count() == 6);
        std::printf("e09 default run: %s (%s, %zu epochs)\n", model.RunDirectory().c_str(),
                    model.StatusName(), model.Epochs().size());
    }

    // =======================================================================
    // An UNBOUND run directory: a red fingerprint invariant (HTP
    // `e09_unbound_run_red`). Real directory, real missing binding files.
    // =======================================================================
    {
        TrainingReplayModel model;
        nosp::render::MeshLoadResult mesh3 = nosp::render::LoadBunnyMesh();
        CHECK(mesh3.ok);
        CHECK(model.SetRunDirectory(kUnboundDirectory));
        CHECK(model.SetMesh(std::move(mesh3.mesh), mesh3.path));

        CHECK(model.Status() == TrainingReplayModel::ChainStatus::Unbound);
        CHECK(model.ConfigEchoSha256().empty());

        InvariantRegistry invariants;
        model.RegisterInvariants(invariants);
        std::size_t redSteps = 0;
        const std::size_t steps = model.StepCount(0);
        WalkLevel0(model, invariants, redSteps);
        CHECK(redSteps == steps);
        const auto* failure = invariants.FirstFailure();
        CHECK(failure != nullptr);
        const std::string firstName = failure ? std::string(failure->name) : std::string();
        CHECK(firstName == "e09_fingerprint_chain");

        // The absence invariant is registered here too and is green: an unbound
        // run is not a run with held-out rows.
        const std::size_t absence = InvariantIndex(invariants, "e09_held_out_absence_is_honest");
        CHECK(absence != kNotFound);
        if (absence != kNotFound) {
            CHECK(invariants.Result(absence).status == CheckStatus::Pass);
        }
        // The absence check sits before the fingerprint check, so a red absence
        // invariant would have been reported first: this pins the order.
        CHECK(invariants.FirstFailure() != nullptr);
        std::printf("e09 unbound run: %s -> status %s, red invariant '%s' (%s)\n",
                    model.RunDirectory().c_str(), model.StatusName(), firstName.c_str(),
                    failure ? std::string(failure->detail).c_str() : "");
    }

    // =======================================================================
    // A genuinely BOUND run (audit_20261006-182259, B4): argv[1] is the run
    // produced by tools/training/make_bound_run_fixture.py (real bunny datagen +
    // real training; its manifest records the dataset sha256). It must be the
    // ONLY kind of run that is green.
    // =======================================================================
    if (argc > 1) {
        nosp::render::MeshLoadResult meshBound = nosp::render::LoadBunnyMesh();
        TrainingReplayModel model;
        model.SetRunDirectory(argv[1]);
        CHECK(meshBound.ok);
        CHECK(model.SetMesh(std::move(meshBound.mesh), meshBound.path));
        CHECK(model.Status() == TrainingReplayModel::ChainStatus::MatchRecorded);
        CHECK(model.EpochSeriesAvailable());
        CHECK(model.StepCount(0) == model.Epochs().size());
        CHECK(model.StepCount(0) > 0);

        InvariantRegistry invariants;
        model.RegisterInvariants(invariants);
        std::size_t redSteps = 0;
        CHECK(WalkLevel0(model, invariants, redSteps));
        CHECK(redSteps == 0);

        // Since 2026-10-17 the fixture exports its own held-out predictions
        // (make_bound_run_fixture.py step 4) into the run directory, bound to
        // the same dataset hash: the radar has real predictions vs labels.
        CHECK(model.HeldOutAvailable());
        CHECK(model.HeldOut().size() == 40); // 400 views, interleaved test = i % 10 == 5
        CHECK(model.StepCount(1) == 40);
        CHECK(std::filesystem::path(model.PredictionsPath()).parent_path() ==
              std::filesystem::path(argv[1]));
        CHECK(model.PredictionsBinding() == "MATCH");
        CHECK(invariants.Count() == 6);
        const std::size_t state = InvariantIndex(invariants, "e09_held_out_state_is_honest");
        CHECK(state != kNotFound);
        if (state != kNotFound) {
            CHECK(invariants.Result(state).status == CheckStatus::Pass);
        }
        CHECK(invariants.NotApplicableCount() == 0);
        std::printf("e09 bound fixture run: %s -> status %s, %zu epochs, %zu red steps\n",
                    model.RunDirectory().c_str(), model.StatusName(), model.Epochs().size(),
                    redSteps);

        // The whole bound run verifies green on both levels: 12 epochs + 40
        // held-out views = 52 steps x 6 invariants.
        {
            TrainingReplayModel full;
            CHECK(full.SetRunDirectory(argv[1]));
            std::ostringstream fullOut;
            std::ostringstream fullErr;
            CHECK(RunVerifyAllLevels(full, fullOut, fullErr) == ExampleShell::kExitOk);
            CHECK(fullOut.str().find("VERIFY OK (52 steps, 312 checks: 312 pass, 0 red, 0 n/a, 2 level(s))") !=
                  std::string::npos);
        }

        // -------------------------------------------------------------------
        // Negative tests: break each of the three honest-absence checks on
        // purpose and require the invariant to catch it. They need a bound run
        // WITHOUT predictions: a copy of the fixture with its predictions file
        // removed. The baseline below is green with no fault, so each exit code
        // 1 is caused by the fault.
        // -------------------------------------------------------------------
        {
            const std::filesystem::path source(argv[1]);
            const std::filesystem::path copy = source.parent_path() / "bound_run_no_predictions";
            std::error_code ec;
            std::filesystem::remove_all(copy, ec);
            std::filesystem::copy(source, copy, std::filesystem::copy_options::recursive, ec);
            CHECK(!ec);
            for (const auto& entry : std::filesystem::directory_iterator(copy, ec)) {
                const std::string name = entry.path().filename().string();
                if (name.rfind("m2_predictions_", 0) == 0) std::filesystem::remove(entry.path(), ec);
            }
            const std::string runDir = copy.string();
            TrainingReplayModel baseline;
            CHECK(baseline.SetRunDirectory(runDir));
            std::ostringstream baseOut;
            std::ostringstream baseErr;
            const int baseRc = RunVerifyAllLevels(baseline, baseOut, baseErr);
            CHECK(baseRc == ExampleShell::kExitOk);
            CHECK(baseOut.str().find("VERIFY OK") != std::string::npos);
            // Pinned P/F/A: 12 epochs + 1 honest "unavailable" held-out step =
            // 13 steps x 6 invariants, 0 n/a (measured 2026-10-17 on the
            // 400-view / 12-epoch fixture; was 3 + 1 steps on the 40 / 3 one).
            CHECK(baseOut.str().find("VERIFY OK (13 steps, 78 checks: 78 pass, 0 red, 0 n/a, 2 level(s))") != std::string::npos);
            if (baseRc != ExampleShell::kExitOk) {
                std::fprintf(stderr, "baseline verify stdout:\n%s\nbaseline verify stderr:\n%s\n",
                             baseOut.str().c_str(), baseErr.str().c_str());
            }

            AbsenceFaultIsCaught(
                runDir, TrainingReplayModel::HeldOutAbsenceFault::StrayRow, "held-out rows");
            AbsenceFaultIsCaught(
                runDir, TrainingReplayModel::HeldOutAbsenceFault::ExtraStep, "two steps");
            AbsenceFaultIsCaught(
                runDir, TrainingReplayModel::HeldOutAbsenceFault::ClobberedReason,
                "nameless reason");
        }
    }

    std::printf("training_replay_model: %d checks, %d failures\n", g_checks, g_failures);
    return (g_failures == 0) ? 0 : 1;
}

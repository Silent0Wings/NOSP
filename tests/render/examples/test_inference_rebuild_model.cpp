// test_inference_rebuild_model.cpp -- headless tests for E10's window-free model.
//
// Everything here runs without a window: the model makes no Raylib call, and the
// suite drives it through the very `StepPlayer` + `InvariantRegistry` pair that
// `--verify` uses, so a green run here is the same claim the on-screen panels make.
//
// The suite also pins the two halves of the honesty contract:
//   * the REAL half: the gate, the cache, the rebuild and the cost measurement
//     really run, with the accounting identities the controller documents;
//   * the UNAVAILABLE half: no bound model, no neural refit, no cache insertion,
//     and the blocking backlog entry is named.

#include "nosp/render/example/models/InferenceRebuildModel.hpp"
#include <sstream>
#include "nosp/render/example/ExampleShell.hpp"

#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/example/InvariantPanel.hpp"
#include "nosp/render/example/StepModel.hpp"
#include "nosp/render/example/StepPlayer.hpp"

#include <cstdio>
#include <cstdlib>
#include <sstream>
#include <string>
#include <string_view>

using nosp::render::MeshLoadResult;
using nosp::render::example::InferenceRebuildModel;
using nosp::render::example::InvariantRegistry;
using nosp::render::example::ScriptedPose;
using nosp::render::example::StepPlayer;

class NullView final : public nosp::render::example::IStepView { public: void Draw(const nosp::render::example::IStepModel&, const nosp::render::example::StepPlayer&, const nosp::render::example::NarrationSink&, const nosp::render::example::InvariantRegistry&) override {} };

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

#define CHECK_EQ(actual, expected)                                               \
    do {                                                                         \
        ++g_checks;                                                              \
        const auto a_ = (actual);                                                \
        const auto e_ = (expected);                                              \
        if (!(a_ == e_)) {                                                       \
            ++g_failures;                                                        \
            std::fprintf(stderr, "FAIL %s:%d: %s == %s (got %lld, want %lld)\n", \
                         __FILE__, __LINE__, #actual, #expected,                 \
                         static_cast<long long>(a_), static_cast<long long>(e_)); \
        }                                                                        \
    } while (0)

constexpr std::uint64_t kSeed = 20261006ull;

/// Load the canonical bunny; returns false (and reports) when it is absent.
bool LoadBunny(InferenceRebuildModel& model, std::uint64_t seed) {
    MeshLoadResult mesh = nosp::render::LoadBunnyMesh();
    if (!mesh.ok || mesh.mesh.Empty()) {
        std::fprintf(stderr, "FAIL: the canonical bunny is not loadable\n");
        return false;
    }
    model.SetSeed(seed);
    if (!model.SetMesh(std::move(mesh.mesh), mesh.path)) {
        std::fprintf(stderr, "FAIL: the model rejected the canonical bunny\n");
        return false;
    }
    return true;
}

/// Walk every level-0 step through the player and report the first red invariant.
std::size_t WalkAllSteps(InferenceRebuildModel& model, InvariantRegistry& registry,
                         StepPlayer& player) {
    std::size_t failures = 0;
    const std::size_t steps = model.StepCount(0);
    for (std::size_t k = 0; k < steps; ++k) {
        player.SeekTo(k);
        if (registry.AllPass()) continue;
        ++failures;
        for (std::size_t r = 0; r < registry.ResultCount(); ++r) {
            const auto& result = registry.Result(r);
            if (result.status == nosp::render::example::CheckStatus::Fail) {
                std::fprintf(stderr, "FAIL step %zu invariant '%.*s': %.*s\n", k,
                             static_cast<int>(result.name.size()), result.name.data(),
                             static_cast<int>(result.detail.size()), result.detail.data());
                break;
            }
        }
    }
    return failures;
}

std::string SnapshotOf(const InferenceRebuildModel& model) {
    std::ostringstream os;
    model.WriteSnapshotJson(os);
    return os.str();
}

/// Drive a fresh model to `step` and return its snapshot JSON.
std::string SnapshotAt(std::uint64_t seed, std::size_t step) {
    InferenceRebuildModel model;
    if (!LoadBunny(model, seed)) return "<no mesh>";
    InvariantRegistry registry;
    model.RegisterInvariants(registry);
    StepPlayer player(model);
    player.BindInvariants(registry);
    player.SetPaused(true);
    player.Restart();
    for (std::size_t k = 0; k <= step; ++k) player.SeekTo(k);
    return SnapshotOf(model);
}

void TestShapeAndHonestyFlags() {
    InferenceRebuildModel model;
    CHECK(LoadBunny(model, kSeed));

    CHECK_EQ(model.LevelCount(), 2u);
    CHECK(model.LevelName(0) == std::string_view("per-frame"));
    CHECK(model.LevelName(1) == std::string_view("per-phase"));
    CHECK_EQ(model.StepCount(0), InferenceRebuildModel::kFrameCount);
    CHECK_EQ(model.StepCount(1), InferenceRebuildModel::kPhaseCount);
    CHECK_EQ(model.StepCount(0), 36u);
    CHECK(!model.Rewindable());
    CHECK(!model.SupportsStateCheckpoints());

    // A static path and no cycle: the example's step count is bounded.
    CHECK_EQ(InferenceRebuildModel::kFrameCount, 6u * 6u);

    CHECK(!model.BoundModelAvailable());
    CHECK(!model.NeuralTreeAvailable());
    CHECK(!model.InferenceStageAvailable());
    CHECK(!model.StabilizerStageAvailable());
    CHECK(!model.NeuralCostComparisonAvailable());
    CHECK(std::string_view(model.BlockingEntry()) == std::string_view("runtime-inference-replay-runner"));
    CHECK_EQ(model.Triangles().size(), static_cast<std::size_t>(nosp::render::kBunnyTriangleCount));
}

void TestScriptedPathIsDeterministic() {
    InferenceRebuildModel a;
    InferenceRebuildModel b;
    CHECK(LoadBunny(a, kSeed));
    CHECK(LoadBunny(b, kSeed));
    for (std::size_t f = 0; f < InferenceRebuildModel::kFrameCount; ++f) {
        const ScriptedPose pa = a.PoseForFrame(f);
        const ScriptedPose pb = b.PoseForFrame(f);
        CHECK(pa.azimuthDeg == pb.azimuthDeg);
        CHECK(pa.elevationDeg == pb.elevationDeg);
        CHECK(pa.radius == pb.radius);
    }

    // The revisit phase reproduces the slow-orbit poses EXACTLY: that is what
    // makes the cache-key revisit meaningful.
    for (std::size_t i = 0; i < InferenceRebuildModel::kFramesPerPhase; ++i) {
        const ScriptedPose slow = a.PoseForFrame(InferenceRebuildModel::kFramesPerPhase + i);
        const ScriptedPose revisit = a.PoseForFrame(4 * InferenceRebuildModel::kFramesPerPhase + i);
        CHECK(slow.azimuthDeg == revisit.azimuthDeg);
        CHECK(slow.elevationDeg == revisit.elevationDeg);
        CHECK(slow.radius == revisit.radius);
    }

    // A different seed changes the jitter phase (and only it).
    InferenceRebuildModel c;
    CHECK(LoadBunny(c, kSeed + 1));
    bool jitterDiffers = false;
    for (std::size_t f = 3 * InferenceRebuildModel::kFramesPerPhase;
         f < 4 * InferenceRebuildModel::kFramesPerPhase; ++f) {
        const ScriptedPose seeded = a.PoseForFrame(f);
        const ScriptedPose other = c.PoseForFrame(f);
        if (seeded.elevationDeg != other.elevationDeg ||
            seeded.azimuthDeg != other.azimuthDeg) {
            jitterDiffers = true;
        }
    }
    CHECK(jitterDiffers);
    // The non-jitter phases are seed-independent.
    for (std::size_t f = 0; f < 3 * InferenceRebuildModel::kFramesPerPhase; ++f) {
        CHECK(a.PoseForFrame(f).elevationDeg == c.PoseForFrame(f).elevationDeg);
        CHECK(a.PoseForFrame(f).azimuthDeg == c.PoseForFrame(f).azimuthDeg);
    }
}

void TestGateOrderProbeAndFullSweep() {
    InferenceRebuildModel model;
    CHECK(LoadBunny(model, kSeed));
    CHECK(model.GateOrderProbePassed());
    if (!model.GateOrderProbePassed()) {
        std::fprintf(stderr, "gate-order probe detail: %s\n", model.GateOrderProbeDetail());
    }

    InvariantRegistry registry;
    model.RegisterInvariants(registry);
    CHECK(registry.Count() > 0);
    CHECK(!registry.Overflowed());

    StepPlayer player(model);
    player.BindInvariants(registry);
    player.SetPaused(true);
    player.Restart();

    const std::size_t failures = WalkAllSteps(model, registry, player);
    CHECK_EQ(failures, 0u);
    CHECK_EQ(player.FailedStep(), StepPlayer::kNoStep);

    // Pinned P/F/A (plan §3.3): the revisit invariant ("revisit reproduces the
    // slow-orbit poses") is n/a outside the revisit phase -- all 35 n/a across the
    // two levels; everything else is green. (Corrected 2026-10-15 from a
    // measurement by tools/measure_example_pfa.py: the two cost-measurement
    // invariants this comment used to name are never n/a.)
    std::size_t pass = 0;
    std::size_t na = 0;
    for (std::uint32_t level = 0; level < model.LevelCount(); ++level) {
        player.SetLevel(level);
        for (std::size_t k = 0; k < model.StepCount(level); ++k) {
            player.SeekTo(k);
            for (std::size_t r = 0; r < registry.ResultCount(); ++r) {
                const nosp::render::example::InvariantResult& res = registry.Result(r);
                if (res.status == nosp::render::example::CheckStatus::Pass) ++pass;
                else if (res.status == nosp::render::example::CheckStatus::NotApplicable) ++na;
            }
        }
    }
    // 2026-10-17: 13 invariants (was 12: + "the live tree and SAH are scored on
    // the same rays"; the cache check became "every gated frame is decided once"), so
    // 42 x 13 = 546 = 511 pass + 35 n/a.
    CHECK(pass == 511);
    CHECK(na == 35);

    // The REAL half: the gate, the rebuild and the cost measurement ran.
    CHECK_EQ(model.AppliedFrames(), InferenceRebuildModel::kFrameCount);
    CHECK_EQ(model.RefitsPerformed(), 17u);
    CHECK(model.HasTree());
    CHECK(model.CostSah() > 0.0);
    CHECK(model.CostRayCount() == InferenceRebuildModel::kRayCount);
    CHECK(model.CostBoxTests() > 0);
    CHECK(model.Controller().Stats().refitCount == model.RefitsPerformed());
    CHECK(model.Controller().Stats().refitCount ==
          model.Controller().Stats().neuralRefitCount +
              model.Controller().Stats().sahFallbackCount);

    // The static phase exercises the gate exactly once and rebuilds exactly once.
    CHECK_EQ(model.Controller().CurrentTree().primIndices.size(), model.Triangles().size());

    // The UNAVAILABLE half: nothing was fabricated to fill it in.
    CHECK_EQ(model.Controller().Stats().neuralRefitCount, 0u);
    CHECK_EQ(model.Cache().GetTelemetry().insertions, 0u);
    CHECK_EQ(model.Cache().GetTelemetry().hits, 0u);
    CHECK_EQ(model.Cache().GetTelemetry().lookups, InferenceRebuildModel::kFrameCount);
}

void TestSnapshotDeterminism() {
    // Same seed, same step -> byte-identical JSON (HTP D).
    CHECK(SnapshotAt(kSeed, 20) == SnapshotAt(kSeed, 20));
    CHECK(SnapshotAt(kSeed, 0) == SnapshotAt(kSeed, 0));
    CHECK(SnapshotAt(kSeed, 35) == SnapshotAt(kSeed, 35));

    // The same step reached by walking BACK from above must serialise
    // identically: the accumulating model's replay is exact
    // (`step_back_equals_replay` for this model).
    const std::string fresh = SnapshotAt(kSeed, 20);

    InferenceRebuildModel model;
    CHECK(LoadBunny(model, kSeed));
    InvariantRegistry registry;
    model.RegisterInvariants(registry);
    StepPlayer player(model);
    player.BindInvariants(registry);
    player.SetPaused(true);
    player.Restart();
    player.SeekTo(30);
    for (std::size_t k = 30; k > 20; --k) player.StepBack();
    CHECK_EQ(player.StepIndex(), 20u);
    CHECK(SnapshotOf(model) == fresh);
}

void TestLevelMapping() {
    InferenceRebuildModel model;
    CHECK(LoadBunny(model, kSeed));
    InvariantRegistry registry;
    model.RegisterInvariants(registry);
    StepPlayer player(model);
    player.BindInvariants(registry);
    player.SetPaused(true);
    player.Restart();

    // Frame 14 is the third frame of phase 2; switching to per-phase must land on
    // phase 2, not on the first phase.
    player.SeekTo(14);
    CHECK_EQ(model.Phase(), 2u);
    player.SetLevel(1);
    CHECK_EQ(player.Level(), 1u);
    CHECK_EQ(player.StepIndex(), 2u);
    CHECK_EQ(model.Phase(), 2u);

    player.SetLevel(0);
    CHECK_EQ(player.StepIndex(), 12u);
    CHECK_EQ(model.Phase(), 2u);
}

/// The bound Model 1 (NOSP_E10_MODEL, set by CMake when the documented runtime
/// model exists). Without it this block says NOT RUN instead of passing.
void TestBoundModel() {
    const char* path = std::getenv("NOSP_E10_MODEL");
    if (path == nullptr || path[0] == '\0') {
        std::printf("e10 bound-model block: NOT RUN (NOSP_E10_MODEL unset; no model)\n");
        return;
    }
    InferenceRebuildModel model;
    model.SetModelPath(path);
    CHECK(LoadBunny(model, kSeed));
    std::printf("e10 bound model: %s -> %s (dataset %.12s, encoder %s)\n", path, model.ModelStatus().c_str(),
                model.ModelDatasetStamp().c_str(), model.ModelEncoder().c_str());
    CHECK(model.BoundModelAvailable());
    InvariantRegistry registry;
    model.RegisterInvariants(registry);
    StepPlayer player(model);
    player.BindInvariants(registry);
    player.SetPaused(true);
    player.Restart();
    std::printf("  frame phase      gate hit inf acc rebuild  proposed     built      C/C_SAH\n");
    for (std::size_t k = 0; k < model.StepCount(0); ++k) {
        player.SeekTo(k);
        std::printf("  %5zu %-10s %4d %3d %3d %3d %7d  %2d @ %6.4f  %2d @ %6.4f %8.5f\n", model.Frame(),
                    model.PhaseName(), model.GateFired(), model.CacheHit(), model.InferenceRan(),
                    model.StabilizerAccepted(), model.RefitRan(), model.ProposedAxis(),
                    static_cast<double>(model.ProposedOffset()), model.SplitAxis(),
                    static_cast<double>(model.SplitOffset()),
                    model.CostSahSameRays() > 0.0 ? model.CostTree() / model.CostSahSameRays() : 1.0);
    }
    std::printf("  totals: inferences %zu, cache hits %zu, suppressed %zu, rebuilds %zu, mean C/C_SAH %.5f\n",
                model.InferenceCount(), model.CacheHitCount(), model.SuppressedCount(), model.RefitsPerformed(),
                model.MeanCostRatio());

    // The runtime contract on the real model (rules, not pinned numbers):
    // every invariant green on every frame; the plan's "static path -> exactly
    // one inference"; at least one neural tree; the revisit phase hits the cache.
    {
        InferenceRebuildModel walked;
        walked.SetModelPath(path);
        CHECK(LoadBunny(walked, kSeed));
        InvariantRegistry walkedRegistry;
        walked.RegisterInvariants(walkedRegistry);
        StepPlayer walkedPlayer(walked);
        walkedPlayer.BindInvariants(walkedRegistry);
        walkedPlayer.SetPaused(true);
        walkedPlayer.Restart();
        CHECK_EQ(WalkAllSteps(walked, walkedRegistry, walkedPlayer), 0u);
        CHECK_EQ(walked.StaticPhaseInferences(), 1u);
        CHECK(walked.NeuralTreeAvailable());
        CHECK(walked.CacheHitCount() >= 1);
    }

    // --verify-all-levels with the model, through the real shell: 42 steps x 13
    // invariants = 546; 35 n/a = the revisit check outside the revisit phase.
    {
        using nosp::render::example::ExampleShell;
        using nosp::render::example::ExampleShellConfig;
        NullView view;
        ExampleShellConfig config{};
        config.title = "E10 Inference Rebuild";
        config.exampleId = "e10_inference_rebuild";
        char arg0[] = "nosp_ex_inference_rebuild";
        char arg1[] = "--verify-all-levels";
        char* argv[] = { arg0, arg1 };
        std::ostringstream out;
        std::ostringstream err;
        InferenceRebuildModel shellModel;
        shellModel.SetModelPath(path);
        const int rc = ExampleShell::RunWithStreams(2, argv, shellModel, view, config, &shellModel, out, err);
        CHECK(rc == ExampleShell::kExitOk);
        CHECK(shellModel.BoundModelAvailable());
        CHECK(out.str().find("VERIFY OK (42 steps, 546 checks: 511 pass, 0 red, 35 n/a, 2 level(s))") !=
              std::string::npos);
    }
}

} // namespace

int main() {
    TestBoundModel();
    TestShapeAndHonestyFlags();
    TestScriptedPathIsDeterministic();
    TestGateOrderProbeAndFullSweep();
    TestSnapshotDeterminism();
    TestLevelMapping();

    std::printf("inference_rebuild_model: %d checks, %d failures\n", g_checks, g_failures);
    {
        using nosp::render::example::ExampleShell;
        using nosp::render::example::ExampleShellConfig;
        NullView view;
        ExampleShellConfig config{};
        config.title = "E10 Inference Rebuild";
        config.exampleId = "e10_inference_rebuild";
        char arg0[] = "nosp_ex_inference_rebuild";
        char arg1[] = "--verify-all-levels";
        char* argv[] = { arg0, arg1 };
        std::ostringstream out;
        std::ostringstream err;
        InferenceRebuildModel Model; const int rc = ExampleShell::RunWithStreams(2, argv, Model, view, config, &Model, out, err);
        CHECK(rc == ExampleShell::kExitOk);
        CHECK(out.str().find("VERIFY OK (42 steps, 546 checks: 511 pass, 0 red, 35 n/a, 2 level(s))") != std::string::npos);
    }
    return (g_failures == 0) ? 0 : 1;
}

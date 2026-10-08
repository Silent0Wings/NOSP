// test_collection_loop_model.cpp -- E06 model unit test (no window).
//
// Covers the plan's HTP row `e06_live_equals_collector`: the live record the model
// rebuilds must memcmp-equal the record `BatchDataCollector::Collect` produced, for
// 8 poses; the pose reconstruction must round-trip to within 1e-6; and the running
// CRC must equal the file's payload CRC at the end.

#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/example/StepPlayer.hpp"
#include "nosp/render/example/models/CollectionLoopModel.hpp"
#include "nosp/render/example/ExampleShell.hpp"

#include <cstdio>
#include <sstream>
#include <string>
#include <string_view>
#include <utility>

using nosp::render::example::CollectionLoopModel;
using nosp::render::example::InvariantRegistry;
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

} // namespace

int main() {
    nosp::render::MeshLoadResult mesh = nosp::render::LoadBunnyMesh();
    CHECK(mesh.ok);
    CHECK(!mesh.mesh.Empty());
    if (!mesh.ok || mesh.mesh.Empty()) {
        std::printf("collection_loop_model: %d checks, %d failures (mesh unavailable)\n", g_checks,
                    g_failures);
        return 1;
    }

    CollectionLoopModel model;
    CHECK(model.SetMesh(std::move(mesh.mesh), mesh.path));
    CHECK(model.CollectorOk());
    if (!model.CollectorOk()) {
        std::fprintf(stderr, "collector failed: %s\n", model.CollectorError().c_str());
    }
    std::printf("collector: %s -> %s (file CRC 0x%08X)\n",
                model.CollectorOk() ? "ok" : "FAILED", model.OutputPath().c_str(),
                model.FilePayloadCrc());

    CHECK(model.LevelCount() == 2);
    CHECK(model.StepCount(0) ==
          CollectionLoopModel::kPoseCount * CollectionLoopModel::kSubStepsPerPose);
    CHECK(model.StepCount(1) == CollectionLoopModel::kPoseCount);
    CHECK(model.CollectorRecordCount() == CollectionLoopModel::kPoseCount);

    InvariantRegistry invariants;
    model.RegisterInvariants(invariants);
    CHECK(!invariants.Overflowed());

    StepPlayer player(model);
    player.BindInvariants(invariants);
    player.Restart();

    // --- level 0: every sub-step of every pose (the `--verify` walk) -------
    std::size_t red0 = 0;
    std::size_t pass = 0;
    std::size_t na = 0;
    for (std::size_t k = 0; k < model.StepCount(0); ++k) {
        player.SeekTo(k);
        if (!invariants.AllPass()) {
            if (red0 == 0) {
                const auto* failure = invariants.FirstFailure();
                std::fprintf(stderr, "level 0 first red at step %zu: %s -- %s\n", k,
                             failure ? std::string(failure->name).c_str() : "?",
                             failure ? std::string(failure->detail).c_str() : "?");
            }
            ++red0;
        }
        for (std::size_t r = 0; r < invariants.ResultCount(); ++r) {
            const nosp::render::example::InvariantResult& res = invariants.Result(r);
            if (res.status == nosp::render::example::CheckStatus::Pass) ++pass;
            else if (res.status == nosp::render::example::CheckStatus::NotApplicable) ++na;
        }
    }
    CHECK(red0 == 0);

    // --- e06_live_equals_collector ----------------------------------------
    CHECK(model.RecordsCompared() == CollectionLoopModel::kPoseCount);
    CHECK(model.RecordsIdentical() == model.RecordsCompared());
    std::printf("e06_live_equals_collector: %zu/%zu poses byte-identical (%zu bytes/record)\n",
                model.RecordsIdentical(), model.RecordsCompared(),
                sizeof(nosp::spatial::DatasetRecord));

    // --- running CRC == file CRC ------------------------------------------
    CHECK(model.CrcComplete());
    CHECK(model.RunningCrc() == model.FilePayloadCrc());
    std::printf("crc: running 0x%08X == file 0x%08X\n", model.RunningCrc(),
                model.FilePayloadCrc());

    // --- pose reconstruction ----------------------------------------------
    CHECK(model.PoseReconstructionsChecked() == CollectionLoopModel::kPoseCount);
    CHECK(model.MaxReconstructionError() <= 1e-6f);
    std::printf("pose reconstruction: max error %.3g over %zu poses\n",
                static_cast<double>(model.MaxReconstructionError()),
                model.PoseReconstructionsChecked());

    // --- replay dataset ----------------------------------------------------
    std::printf("replay: %s\n", model.ReplayDatasetStatus().c_str());

    // --- level 1 ----------------------------------------------------------
    player.SetLevel(1);
    CHECK(player.Level() == 1);
    std::size_t red1 = 0;
    for (std::size_t p = 0; p < model.StepCount(1); ++p) {
        player.SeekTo(p);
        if (!invariants.AllPass()) ++red1;
        for (std::size_t r = 0; r < invariants.ResultCount(); ++r) {
            const nosp::render::example::InvariantResult& res = invariants.Result(r);
            if (res.status == nosp::render::example::CheckStatus::Pass) ++pass;
            else if (res.status == nosp::render::example::CheckStatus::NotApplicable) ++na;
        }
    }
    CHECK(red1 == 0);
    // Pinned P/F/A (plan §3.3): the running-CRC invariant is n/a on every step
    // before the chain completes (31 across the two levels); everything else
    // evaluates green.
    CHECK(pass == 169);
    CHECK(na == 31);

    // --- snapshot determinism ---------------------------------------------
    player.SetLevel(0);
    player.SeekTo(6);
    std::ostringstream a;
    std::ostringstream b;
    model.WriteSnapshotJson(a);
    player.SeekTo(17);
    player.SeekTo(6);
    model.WriteSnapshotJson(b);
    CHECK(a.str() == b.str());

    nosp::render::example::NarrationSink narration;
    player.Narrate(narration);
    CHECK(narration.LineCount() > 0);
    CHECK(!narration.Truncated());

    // --- per-sub-step state is what the plan describes ---------------------
    // NOTE: the evaluation cache deliberately survives Reset (it is a
    // deterministic function of mesh + poses + collector config), so after the
    // full level-0 walk above every pose is already evaluated. What is checked
    // here is the sub-step MAPPING: rays at 0, the SAH baseline at 1, the
    // assembled record at 3.
    player.SeekTo(0); // pose 0, sub-step 0 (rays)
    CHECK(model.PoseIndex() == 0);
    CHECK(model.SubStepIndex() == CollectionLoopModel::kSubRays);
    CHECK(model.CurrentRayCount() ==
          static_cast<std::size_t>(CollectionLoopModel::kRayGrid) * CollectionLoopModel::kRayGrid);
    player.SeekTo(1); // pose 0, sub-step 1 (SAH baseline)
    CHECK(model.SubStepIndex() == CollectionLoopModel::kSubSahBaseline);
    CHECK(model.PoseEvaluated(0));
    CHECK(model.PoseSahCost(0) > 0.0f);
    player.SeekTo(3); // pose 0, sub-step 3 (record)
    CHECK(model.SubStepIndex() == CollectionLoopModel::kSubRecord);
    CHECK(model.PoseAssembled(0));
    CHECK(model.LiveRecord(0) != nullptr);
    player.SeekTo(5); // pose 1, sub-step 1
    CHECK(model.PoseIndex() == 1);
    CHECK(model.SubStepIndex() == CollectionLoopModel::kSubSahBaseline);

    std::printf("collection_loop_model: %d checks, %d failures, %zu level-0 steps walked\n",
                g_checks, g_failures, model.StepCount(0));
    {
        using nosp::render::example::ExampleShell;
        using nosp::render::example::ExampleShellConfig;
        NullView view;
        ExampleShellConfig config{};
        config.title = "E06 Collection Loop";
        config.exampleId = "e06_collection_loop";
        char arg0[] = "nosp_ex_collection_loop";
        char arg1[] = "--verify-all-levels";
        char* argv[] = { arg0, arg1 };
        std::ostringstream out;
        std::ostringstream err;
        const int rc = ExampleShell::RunWithStreams(2, argv, model, view, config, &model, out, err);
        CHECK(rc == ExampleShell::kExitOk);
        CHECK(out.str().find("VERIFY OK (40 steps, 200 checks: 169 pass, 0 red, 31 n/a, 2 level(s))") != std::string::npos);
    }
    return (g_failures == 0) ? 0 : 1;
}

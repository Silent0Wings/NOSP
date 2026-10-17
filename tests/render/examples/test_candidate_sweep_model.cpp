// test_candidate_sweep_model.cpp -- E04 model unit test (no window).
//
// Covers the plan's HTP row `e04_cost_equals_dataset`: every candidate cost the
// model recomputes must equal the `.nospds` record's `costVector[k]` for the 16
// bunny poses, bit for bit -- plus the live invariants the example shows on
// screen (candidate count, +infinity <=> guard rejection, best == argmin) and the
// snapshot determinism the framework requires.

#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/example/StepPlayer.hpp"
#include "nosp/render/example/models/CandidateSweepModel.hpp"
#include "nosp/render/example/ExampleShell.hpp"

#include <cstdio>
#include <limits>
#include <sstream>
#include <string>
#include <string_view>
#include <utility>

using nosp::render::example::CandidateSweepModel;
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
            std::fprintf(stderr, "CHECK %s:%d: %s\n", __FILE__, __LINE__, #cond); \
        }                                                                        \
    } while (0)

} // namespace

int main() {
    nosp::render::MeshLoadResult mesh = nosp::render::LoadBunnyMesh();
    CHECK(mesh.ok);
    CHECK(!mesh.mesh.Empty());
    if (!mesh.ok || mesh.mesh.Empty()) {
        std::printf("candidate_sweep_model: %d checks, %d failures (mesh unavailable)\n", g_checks,
                    g_failures);
        return 1;
    }
    CHECK(mesh.mesh.TriangleCount() == nosp::render::kBunnyTriangleCount);

    CandidateSweepModel model;
    CHECK(model.SetMesh(std::move(mesh.mesh), mesh.path));

    CHECK(model.LevelCount() == 2);
    CHECK(model.StepCount(0) == CandidateSweepModel::kPoseCount *
                                    CandidateSweepModel::kCandidatesPerPose);
    CHECK(model.StepCount(1) == CandidateSweepModel::kPoseCount);
    CHECK(CandidateSweepModel::kAxisCandidates == 153);
    CHECK(CandidateSweepModel::kDepthCandidates == 19);
    CHECK(CandidateSweepModel::kCandidatesPerPose == 172);

    InvariantRegistry invariants;
    model.RegisterInvariants(invariants);
    CHECK(!invariants.Overflowed());
    CHECK(invariants.Count() >= 5);

    StepPlayer player(model);
    player.BindInvariants(invariants);
    player.Restart();

    // --- level 0: every candidate of every pose (the `--verify` walk) -------
    const std::size_t steps0 = model.StepCount(0);
    std::size_t redSteps = 0;
    for (std::size_t k = 0; k < steps0; ++k) {
        player.SeekTo(k);
        if (!invariants.AllPass()) {
            if (redSteps == 0) {
                const auto* failure = invariants.FirstFailure();
                std::fprintf(stderr, "first red at step %zu: %s -- %s\n", k,
                             failure ? std::string(failure->name).c_str() : "?",
                             failure ? std::string(failure->detail).c_str() : "?");
            }
            ++redSteps;
        }
    }
    CHECK(redSteps == 0);

    // The candidate count must be exactly the provider's enumeration.
    CHECK(model.AppliedCandidates() == CandidateSweepModel::kCandidatesPerPose);

    // --- dataset cross-check (HTP `e04_cost_equals_dataset`, 16 poses) ------
    if (model.DatasetLoaded() && model.DatasetComparisonActive()) {
        std::printf("dataset: %s\n", model.DatasetPath().c_str());
        CHECK(model.DatasetPosesMatched() == CandidateSweepModel::kPoseCount);
        CHECK(model.DatasetPosesCompared() == CandidateSweepModel::kPoseCount);
        CHECK(model.DatasetCostMatchedPoses() == CandidateSweepModel::kPoseCount);
        CHECK(model.DatasetCostsCompared() ==
              CandidateSweepModel::kPoseCount * CandidateSweepModel::kAxisCandidates);
        CHECK(model.DatasetCostMismatches() == 0);
        std::printf("e04_cost_equals_dataset: %zu/%zu poses, %zu/%zu axis costs bit-equal, "
                    "%zu mismatches\n",
                    model.DatasetCostMatchedPoses(), CandidateSweepModel::kPoseCount,
                    model.DatasetCostsCompared() - model.DatasetCostMismatches(),
                    model.DatasetCostsCompared(), model.DatasetCostMismatches());
    } else {
        std::printf("e04_cost_equals_dataset: NOT EVALUATED -- dataset status '%s' path '%s'\n",
                    model.DatasetStatus().c_str(), model.DatasetPath().c_str());
    }

    // --- level 1: one step per pose ----------------------------------------
    player.SetLevel(1);
    CHECK(player.Level() == 1);
    CHECK(player.StepCount() == CandidateSweepModel::kPoseCount);
    std::size_t redPoseSteps = 0;
    for (std::size_t p = 0; p < model.StepCount(1); ++p) {
        player.SeekTo(p);
        if (!invariants.AllPass()) ++redPoseSteps;
    }
    CHECK(redPoseSteps == 0);
    CHECK(model.AppliedCandidates() == CandidateSweepModel::kCandidatesPerPose);

    // --- best == argmin, checked against the model's own accessors ----------
    player.SetLevel(0);
    player.SeekTo(0);
    for (std::size_t k : { std::size_t{0}, std::size_t{7}, std::size_t{152}, std::size_t{153},
                           std::size_t{171} }) {
        player.SeekTo(k);
        std::size_t argmin = static_cast<std::size_t>(-1);
        float best = std::numeric_limits<float>::infinity();
        for (std::size_t c = 0; c < model.AppliedCandidates(); ++c) {
            const float cost = model.CandidateCost(c);
            if (cost < best) {
                best = cost;
                argmin = c;
            }
        }
        CHECK(model.BestSeenIndex() == argmin);
    }

    // --- snapshot determinism (framework contract) -------------------------
    player.SeekTo(100);
    std::ostringstream a;
    std::ostringstream b;
    model.WriteSnapshotJson(a);
    player.SeekTo(300);
    player.SeekTo(100);
    model.WriteSnapshotJson(b);
    CHECK(a.str() == b.str());

    // --- narration is populated and names the swept families ---------------
    nosp::render::example::NarrationSink narration;
    player.Narrate(narration);
    CHECK(narration.LineCount() > 0);
    CHECK(!narration.Truncated());
    bool namesFamilies = false;
    bool claimsUnavailable = false;
    for (std::size_t i = 0; i < narration.LineCount(); ++i) {
        if (narration.Line(i).find("axis + view_depth (registry default)") !=
            std::string_view::npos) {
            namesFamilies = true;
        }
        // The registry landed: E04 must never again claim it is missing.
        if (narration.Line(i).find("unavailable: split-family-registry") !=
            std::string_view::npos) {
            claimsUnavailable = true;
        }
    }
    CHECK(namesFamilies);
    CHECK(!claimsUnavailable);

    // --- every scored plane is the registry's plane (all 16 poses) ----------
    // The walk above visited every pose, so the cross-check has run on each.
    CHECK(model.RegistryCandidateCount() == CandidateSweepModel::kCandidatesPerPose);
    CHECK(model.RegistryPlanesCompared() ==
          CandidateSweepModel::kCandidatesPerPose * model.PoseCount());
    CHECK(model.RegistryPlaneMismatches() == 0u);
    std::printf("  registry cross-check: %zu planes compared over %zu poses, %zu differ\n",
                model.RegistryPlanesCompared(), model.PoseCount(),
                model.RegistryPlaneMismatches());

    std::printf("candidate_sweep_model: %d checks, %d failures, %zu level-0 steps walked\n",
                g_checks, g_failures, steps0);
    {
        using nosp::render::example::ExampleShell;
        using nosp::render::example::ExampleShellConfig;
        NullView view;
        ExampleShellConfig config{};
        config.title = "E04 Candidate Sweep";
        config.exampleId = "e04_candidate_sweep";
        char arg0[] = "nosp_ex_candidate_sweep";
        char arg1[] = "--verify-all-levels";
        char* argv[] = { arg0, arg1 };
        std::ostringstream out;
        std::ostringstream err;
        const int rc = ExampleShell::RunWithStreams(2, argv, model, view, config, &model, out, err);
        CHECK(rc == ExampleShell::kExitOk);
        CHECK(out.str().find("VERIFY OK") != std::string::npos);
        CHECK(out.str().find("VERIFY OK (2768 steps, 13840 checks: 13840 pass, 0 red, 0 n/a, 2 level(s))") != std::string::npos);
    }
    return (g_failures == 0) ? 0 : 1;
}

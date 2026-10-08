// test_split_gallery_model.cpp -- E07 model unit test (no window).
//
// Covers the plan's HTP row `unavailable_not_substituted`: with
// `split-family-registry` absent, the example must name it and draw NO
// substitute family -- zero registry entries, zero tiles, and no storage in the
// model that could hold one. It also walks every step of both levels through the
// same invariant registry the on-screen panel draws, and pins the ranking, the
// argmin and the snapshot determinism the framework requires.

#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/example/StepPlayer.hpp"
#include "nosp/render/example/models/SplitGalleryModel.hpp"
#include "nosp/render/example/ExampleShell.hpp"

#include <cmath>
#include <cstdio>
#include <limits>
#include <sstream>
#include <string>
#include <string_view>
#include <utility>

using nosp::render::example::InvariantRegistry;
using nosp::render::example::SplitGalleryModel;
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
        std::printf("split_gallery_model: %d checks, %d failures (mesh unavailable)\n", g_checks,
                    g_failures);
        return 1;
    }
    CHECK(mesh.mesh.TriangleCount() == nosp::render::kBunnyTriangleCount);

    SplitGalleryModel model;
    CHECK(model.SetMesh(std::move(mesh.mesh), mesh.path));

    // --- the honest dependency state (HTP `unavailable_not_substituted`) ----
    CHECK(!SplitGalleryModel::SplitFamiliesAvailable());
    CHECK(model.SplitFamilyCount() == 0);
    CHECK(model.TileCount() == 0);
    CHECK(model.DrawnTileCount() == 0);
    CHECK(SplitGalleryModel::UnavailableFeature() == "unavailable: split-family-registry");

    // --- levels -------------------------------------------------------------
    CHECK(model.LevelCount() == 2);
    CHECK(model.StepCount(0) == SplitGalleryModel::kPoseCount);
    CHECK(model.StepCount(1) == 1);
    CHECK(SplitGalleryModel::kAxisCandidates == 153);
    CHECK(SplitGalleryModel::kDepthCandidates == 19);
    CHECK(SplitGalleryModel::kCandidatesPerPose == 172);

    InvariantRegistry invariants;
    model.RegisterInvariants(invariants);
    CHECK(!invariants.Overflowed());
    CHECK(invariants.Count() >= 4);

    StepPlayer player(model);
    player.BindInvariants(invariants);
    player.Restart();

    // --- level 0: every pose (the `--verify` walk) ---------------------------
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
    CHECK(model.PoseIndex() == steps0 - 1);

    // The ranking is ascending by finite cost, and the marked best is rank 0.
    player.SeekTo(0);
    CHECK(model.RankingSize() == SplitGalleryModel::kCandidatesPerPose);
    float previous = -std::numeric_limits<float>::infinity();
    for (std::size_t r = 0; r < model.RankingSize(); ++r) {
        const std::size_t candidate = model.RankedCandidate(r);
        const float cost = model.CandidateCost(candidate);
        if (!std::isfinite(cost)) break;
        CHECK(cost >= previous);
        previous = cost;
    }
    CHECK(model.BestValid());
    CHECK(model.RankedCandidate(0) == model.BestIndex());

    // --- level 1: the family gallery step ------------------------------------
    player.SetLevel(1);
    CHECK(player.Level() == 1);
    CHECK(player.StepCount() == 1);
    player.SeekTo(0);
    CHECK(invariants.AllPass());

    // --- narration names the unavailable feature and draws no tile ----------
    nosp::render::example::NarrationSink narration;
    player.Narrate(narration);
    CHECK(narration.LineCount() > 0);
    CHECK(!narration.Truncated());
    bool namesUnavailable = false;
    bool reportsZeroFamilies = false;
    for (std::size_t i = 0; i < narration.LineCount(); ++i) {
        const std::string_view line = narration.Line(i);
        if (line.find("unavailable: split-family-registry") != std::string_view::npos) {
            namesUnavailable = true;
        }
        if (line.find("families registered") != std::string_view::npos &&
            line.find("0") != std::string_view::npos) {
            reportsZeroFamilies = true;
        }
    }
    CHECK(namesUnavailable);
    CHECK(reportsZeroFamilies);

    // --- snapshot determinism (framework contract) --------------------------
    player.SetLevel(0);
    player.SeekTo(3);
    std::ostringstream a;
    std::ostringstream b;
    model.WriteSnapshotJson(a);
    player.SeekTo(11);
    player.SeekTo(3);
    model.WriteSnapshotJson(b);
    CHECK(a.str() == b.str());

    std::printf("split_gallery_model: %d checks, %d failures, %zu pose steps + 1 family step\n",
                g_checks, g_failures, steps0);
    {
        using nosp::render::example::ExampleShell;
        using nosp::render::example::ExampleShellConfig;
        NullView view;
        ExampleShellConfig config{};
        config.title = "E09 Split Gallery";
        config.exampleId = "e09_split_gallery";
        char arg0[] = "nosp_ex_split_gallery";
        char arg1[] = "--verify-all-levels";
        char* argv[] = { arg0, arg1 };
        std::ostringstream out;
        std::ostringstream err;
        const int rc = ExampleShell::RunWithStreams(2, argv, model, view, config, &model, out, err);
        CHECK(rc == ExampleShell::kExitOk);
        CHECK(out.str().find("VERIFY OK (17 steps, 68 checks: 68 pass, 0 red, 0 n/a, 2 level(s))") != std::string::npos);
    }
    return (g_failures == 0) ? 0 : 1;
}

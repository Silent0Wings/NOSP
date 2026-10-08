// test_forced_build_model.cpp -- E05 model unit test (no window).
//
// Covers the plan's HTP row `e05_slot_contract_visible`: for every internal node
// of the forced tree the near (left) child is the lower side on that node's axis,
// and forcing SAH's own root partition reproduces the SAH tree -- node for node
// and ray for ray. Also pins the closest-hit parity against the brute-force
// oracle and the walkthrough's counters against the production kernel.

#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/example/StepPlayer.hpp"
#include "nosp/render/example/models/ForcedBuildTraverseModel.hpp"
#include "nosp/render/example/ExampleShell.hpp"

#include <cstdio>
#include <sstream>
#include <string>
#include <string_view>
#include <utility>

using nosp::render::example::ForcedBuildTraverseModel;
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
        std::printf("forced_build_model: %d checks, %d failures (mesh unavailable)\n", g_checks,
                    g_failures);
        return 1;
    }

    ForcedBuildTraverseModel model;
    CHECK(model.SetMesh(std::move(mesh.mesh), mesh.path));

    CHECK(model.LevelCount() == 2);
    CHECK(model.StepCount(0) > 1);
    CHECK(model.StepCount(1) >= 1);
    CHECK(model.ForcedTree().nodes.size() >= 2);
    CHECK(model.SahRootPlaneDerived());
    std::printf("sah-root plane: %s\n", model.SahRootPlaneNote().c_str());

    // --- e05_slot_contract_visible ----------------------------------------
    CHECK(model.SlotContractNodesChecked() > 0);
    CHECK(model.SlotContractViolations() == 0);
    std::printf("e05_slot_contract_visible: %zu/%zu internal nodes satisfy near == lower side\n",
                model.SlotContractNodesChecked() - model.SlotContractViolations(),
                model.SlotContractNodesChecked());

    // --- forced SAH-root parity -------------------------------------------
    CHECK(model.ParityNodesMatched() == model.ParityNodesTotal());
    CHECK(model.RaysIdentical() == model.RaysCompared());
    std::printf("forced-sah-root parity: %zu/%zu nodes, %zu/%zu rays\n",
                model.ParityNodesMatched(), model.ParityNodesTotal(), model.RaysIdentical(),
                model.RaysCompared());

    // --- closest hit == brute force, counters == kernel --------------------
    const bool walkMiss = model.WalkHitT() < 0.0f;
    const bool bruteMiss = model.BruteForceHitT() < 0.0f;
    CHECK(walkMiss == bruteMiss);
    if (!walkMiss) {
        CHECK(model.WalkHitPrim() == model.BruteForceHitPrim());
    }
    CHECK(model.WalkBoxTests() == model.KernelBoxTests());
    CHECK(model.WalkTriTests() == model.KernelTriTests());
    std::printf("traversal: %zu visits, walk %u/%u box/tri == kernel %u/%u, hit t=%.6f prim=%u\n",
                model.VisitCount(), model.WalkBoxTests(), model.WalkTriTests(),
                model.KernelBoxTests(), model.KernelTriTests(),
                static_cast<double>(model.WalkHitT()), model.WalkHitPrim());

    // --- invariants over every step of both levels -------------------------
    InvariantRegistry invariants;
    model.RegisterInvariants(invariants);
    CHECK(!invariants.Overflowed());
    CHECK(invariants.Count() == 4);

    StepPlayer player(model);
    player.BindInvariants(invariants);
    player.Restart();

    std::size_t red0 = 0;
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
    }
    CHECK(red0 == 0);

    player.SetLevel(1);
    CHECK(player.Level() == 1);
    std::size_t red1 = 0;
    for (std::size_t b = 0; b < model.StepCount(1); ++b) {
        player.SeekTo(b);
        if (!invariants.AllPass()) ++red1;
    }
    CHECK(red1 == 0);

    // Every node must be revealed by the last build level.
    player.SeekTo(model.StepCount(1) - 1);
    CHECK(model.RevealedNodes() == model.ForcedTree().nodes.size());

    // --- snapshot determinism ---------------------------------------------
    player.SetLevel(0);
    player.SeekTo(3);
    std::ostringstream a;
    std::ostringstream b;
    model.WriteSnapshotJson(a);
    player.SeekTo(9);
    player.SeekTo(3);
    model.WriteSnapshotJson(b);
    CHECK(a.str() == b.str());

    nosp::render::example::NarrationSink narration;
    player.Narrate(narration);
    CHECK(narration.LineCount() > 0);
    CHECK(!narration.Truncated());

    std::printf("forced_build_model: %d checks, %d failures, %zu traversal steps, %zu build levels\n",
                g_checks, g_failures, model.StepCount(0), model.StepCount(1));
    {
        using nosp::render::example::ExampleShell;
        using nosp::render::example::ExampleShellConfig;
        NullView view;
        ExampleShellConfig config{};
        config.title = "E05 Forced Build";
        config.exampleId = "e05_forced_build";
        char arg0[] = "nosp_ex_forced_build_and_traverse";
        char arg1[] = "--verify-all-levels";
        char* argv[] = { arg0, arg1 };
        std::ostringstream out;
        std::ostringstream err;
        const int rc = ExampleShell::RunWithStreams(2, argv, model, view, config, &model, out, err);
        CHECK(rc == ExampleShell::kExitOk);
        CHECK(out.str().find("VERIFY OK (60 steps, 240 checks: 240 pass, 0 red, 0 n/a, 2 level(s))") != std::string::npos);
    }
    return (g_failures == 0) ? 0 : 1;
}

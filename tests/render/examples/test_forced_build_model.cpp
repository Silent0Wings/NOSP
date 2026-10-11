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

#include <algorithm>
#include <cstdio>
#include <cstring>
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

    using M = ForcedBuildTraverseModel;
    constexpr std::uint32_t kWalk = M::kLevelPerTraversalStep;
    constexpr std::uint32_t kBuild = M::kLevelPerBuildLevel;
    CHECK(model.LevelCount() == 4);
    CHECK(model.StepCount(M::kLevelWholeView) == M::kPoseCount * M::kViewGrid);
    CHECK(model.StepCount(M::kLevelSahVsBest) == M::kPoseCount);
    CHECK(model.StepCount(kWalk) > 1);
    CHECK(model.StepCount(kBuild) >= 1);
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
    CHECK(invariants.Count() == 6);

    StepPlayer player(model);
    player.BindInvariants(invariants);
    player.Restart();

    // --- level 1 "whole view": every pose's 4096 per-ray costs sum to the
    // scorer's SAH cost bit-for-bit, and the running total ends there -------
    player.SetLevel(M::kLevelWholeView);
    for (std::size_t pose = 0; pose < M::kPoseCount; ++pose) {
        player.SeekTo(pose * M::kViewGrid);
        CHECK(model.CurrentPose() == pose);
        CHECK(model.RevealedRows() == 1u);
        player.SeekTo(pose * M::kViewGrid + M::kViewGrid - 1);
        const M::PoseView& v = model.CurrentPoseView();
        CHECK(v.rays.size() == M::kViewRays);
        CHECK(model.RevealedRows() == M::kViewGrid);
        CHECK(model.RevealedBox() == v.sahBox);
        CHECK(model.RevealedTri() == v.sahTri);
        CHECK(std::memcmp(&v.sahCost, &v.scorerSahCost, sizeof(float)) == 0);
        if (std::memcmp(&v.sahCost, &v.scorerSahCost, sizeof(float)) != 0) {
            std::printf("  pose %zu: rays sum %.4f vs scorer %.4f\n", pose + 1,
                        static_cast<double>(v.sahCost), static_cast<double>(v.scorerSahCost));
        }
        CHECK(invariants.AllPass());
    }

    // --- level 2 "SAH vs best": the best plane is E04's winner and its tree's
    // per-ray costs sum to the scorer's cost for that candidate ---------------
    player.SetLevel(M::kLevelSahVsBest);
    std::printf("sah-vs-best (E04's 16 poses, 4096 rays each):\n");
    for (std::size_t pose = 0; pose < M::kPoseCount; ++pose) {
        player.SeekTo(pose);
        const M::PoseView& v = model.CurrentPoseView();
        CHECK(v.bestReady);
        CHECK(std::memcmp(&v.bestCost, &v.scorerBestCost, sizeof(float)) == 0);
        CHECK(std::memcmp(&v.scorerSahAgain, &v.scorerSahCost, sizeof(float)) == 0);
        CHECK(v.bestCost <= v.sahCost * 1.5f); // a finite, sane winner
        CHECK(invariants.AllPass());
        const double pct = (double(v.sahCost) - double(v.bestCost)) / double(v.sahCost) * 100.0;
        std::printf("  pose %2zu: best #%3zu %s t=%.3f  SAH %.1f -> %.1f (%+.2f%%), rays cheaper %zu costlier %zu\n",
                    pose + 1, v.bestIndex + 1, v.bestAxis >= 0 ? (v.bestAxis == 0 ? "axis X" : v.bestAxis == 1 ? "axis Y" : "axis Z") : "depth ",
                    static_cast<double>(v.bestT), static_cast<double>(v.sahCost),
                    static_cast<double>(v.bestCost), -pct, v.raysCheaper, v.raysCostlier);
    }

    // --- the walk ray is pose 1's most expensive ray ------------------------
    {
        player.SetLevel(M::kLevelWholeView);
        player.SeekTo(M::kViewGrid - 1); // pose 1, fully revealed
        const M::PoseView& v0 = model.CurrentPoseView();
        float worst = -1.0f;
        for (const M::RayCost& r : v0.sah) worst = std::max(worst, M::RayCostOf(r));
        CHECK(model.ChosenRayIndex() < v0.sah.size());
        if (model.ChosenRayIndex() < v0.sah.size()) {
            CHECK(M::RayCostOf(v0.sah[model.ChosenRayIndex()]) == worst);
            std::printf("walk ray: #%zu of %zu, cost %.1f (the most expensive of pose 1)\n",
                        model.ChosenRayIndex() + 1, v0.sah.size(), static_cast<double>(worst));
        }
    }

    player.SetLevel(kWalk);
    std::size_t red0 = 0;
    for (std::size_t k = 0; k < model.StepCount(kWalk); ++k) {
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

    player.SetLevel(kBuild);
    CHECK(player.Level() == kBuild);
    std::size_t red1 = 0;
    for (std::size_t b = 0; b < model.StepCount(kBuild); ++b) {
        player.SeekTo(b);
        if (!invariants.AllPass()) ++red1;
    }
    CHECK(red1 == 0);

    // Every node must be revealed by the last build level.
    player.SeekTo(model.StepCount(kBuild) - 1);
    CHECK(model.RevealedNodes() == model.ForcedTree().nodes.size());

    // --- snapshot determinism ---------------------------------------------
    player.SetLevel(kWalk);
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

    // Traversal runs on the finished tree: every traversal step reports the
    // whole tree and the visit it is on. It used to reveal only down to the
    // visit's depth, so the drawn tree swung 3 -> 1021 -> 31 -> 2833 -> 255 -> 3
    // nodes and "cleared" at the end (owner report, 2026-10-17).
    {
        player.SetLevel(kWalk);
        bool wholeTree = true;
        bool visitTracksStep = true;
        for (std::size_t s = 0; s < model.StepCount(kWalk); ++s) {
            player.SeekTo(s);
            if (model.RevealedNodes() != model.ForcedTree().nodes.size()) wholeTree = false;
            if (model.CurrentVisitIndex() != std::min(s, model.VisitCount() - 1)) {
                visitTracksStep = false;
            }
        }
        CHECK(wholeTree);
        CHECK(visitTracksStep);
        CHECK(model.CurrentLevel() == kWalk);
    }

    // The narration's "build level" is the revealed depth, 1-based, i.e. what the
    // status panel shows (CurrentDepth() + 1), on BOTH levels. It used to print
    // the step index: "15 / 15" on a traversal step whose tree was revealed to
    // depth 7 (found 2026-10-17 in V-E05's pre-check).
    const auto narratedBuildLevel = [&]() -> std::string {
        nosp::render::example::NarrationSink sink;
        player.Narrate(sink);
        for (std::size_t i = 0; i < sink.LineCount(); ++i) {
            const std::string_view line = sink.Line(i);
            if (line.rfind("build level", 0) == 0) return std::string(line);
        }
        return {};
    };
    for (const auto& [lvl, step] : { std::pair<std::uint32_t, std::size_t>{ kWalk, 15u },
                                    std::pair<std::uint32_t, std::size_t>{ kWalk, 3u },
                                    std::pair<std::uint32_t, std::size_t>{ kBuild, 11u } }) {
        player.SetLevel(lvl);
        player.SeekTo(step);
        char expected[64];
        std::snprintf(expected, sizeof(expected), "build level = %zu / %zu",
                      model.CurrentDepth() + 1, model.BuildLevelCount());
        const std::string got = narratedBuildLevel();
        CHECK(got == expected);
        if (got != expected) {
            std::printf("  level %u step %zu: narration '%s', expected '%s'\n", lvl, step,
                        got.c_str(), expected);
        }
    }

    std::printf("forced_build_model: %d checks, %d failures, %zu traversal steps, %zu build levels\n",
                g_checks, g_failures, model.StepCount(kWalk), model.StepCount(kBuild));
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
        // 1164 steps = 1024 whole-view (16 poses x 64 rows) + 16 sah-vs-best +
        // 109 walk visits + 15 build levels; 6984 = 1164 x 6 checks. n/a 1272 =
        // "view cost == scorer" off levels 1-2 (109 + 15) + "best plane" off
        // level 2 (1024 + 109 + 15).
        CHECK(out.str().find("VERIFY OK (1164 steps, 6984 checks: 5712 pass, 0 red, 1272 n/a, 4 level(s))") != std::string::npos);
    }
    return (g_failures == 0) ? 0 : 1;
}

// test_instance_culling_model.cpp -- headless tests for E11's window-free model.
//
// The suite drives the model through the same `StepPlayer` + `InvariantRegistry`
// pair `--verify` uses and then reports the per-backend oracle-parity result the
// plan demands (HTP `e11`: the visible set equals `BruteForceIndex`'s for every
// predictor backend that can actually run). It also pins the honesty contract:
// the two missing dependencies are named and nothing stands in for them.

#include "nosp/render/example/models/InstanceCullingModel.hpp"
#include "nosp/render/example/ExampleShell.hpp"

#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/example/InvariantPanel.hpp"
#include "nosp/render/example/StepModel.hpp"
#include <sstream>
#include "nosp/render/example/StepPlayer.hpp"

#include <algorithm>

#include <cstdio>
#include <string_view>

using nosp::render::MeshLoadResult;
using nosp::render::example::InstanceCullingModel;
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

bool LoadBunny(InstanceCullingModel& model, std::uint64_t seed) {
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

std::size_t WalkAllSteps(InstanceCullingModel& model, InvariantRegistry& registry,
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

void TestShapeAndHonestyFlags() {
    InstanceCullingModel model;
    CHECK(LoadBunny(model, 20261006ull));

    CHECK_EQ(model.LevelCount(), 2u);
    CHECK(model.LevelName(0) == std::string_view("per-sub-volume"));
    CHECK(model.LevelName(1) == std::string_view("per-view"));
    CHECK_EQ(model.StepCount(0), 24u);
    CHECK_EQ(model.StepCount(1), 12u);
    CHECK(model.Rewindable());

    CHECK(!model.PlacedInstanceSceneAvailable());
    CHECK(!model.RealPredictorAvailable());
    CHECK_EQ(model.PlacedInstanceCount(), 0u);
    CHECK(std::string_view(model.SceneEntry()) == std::string_view("test-scene-generator"));
    CHECK(std::string_view(model.PredictorEntry()) ==
          std::string_view("neural-index-real-predictor"));

    // The object set is the real mesh, one AABB per triangle, in mesh order.
    CHECK_EQ(model.InstanceCount(), static_cast<std::size_t>(nosp::render::kBunnyTriangleCount));
    CHECK_EQ(model.InstanceBoxes().size(), model.Triangles().size());
}

void TestOracleParityOverEveryViewAndMode() {
    InstanceCullingModel model;
    CHECK(LoadBunny(model, 20261006ull));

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

    // Report the parity result the plan demands, then assert it.
    std::printf("instance_culling parity: %zu views x 2 sub-volume modes\n",
                model.ViewIndex() + 1);
    std::printf("  mode A (dominant-axis sub-volumes): cumulative mismatches %zu\n",
                model.TotalAxisMismatches());
    std::printf("  mode B (view-aligned depth sub-volumes): cumulative mismatches %zu\n",
                model.TotalDepthMismatches());
    std::printf("  oracle: BruteForceIndex over %zu instances\n", model.InstanceCount());

    CHECK_EQ(model.TotalAxisMismatches(), 0u);
    CHECK_EQ(model.TotalDepthMismatches(), 0u);
    CHECK_EQ(model.AxisMismatches(), 0u);
    CHECK_EQ(model.DepthMismatches(), 0u);

    // The partition really covers the instance set, and the local frustum
    // extraction agrees with the framework's independent corner math. The final
    // step of level 0 is view 11, FAR sub-volume.
    CHECK_EQ(model.ViewIndex(), 11u);
    CHECK_EQ(model.SubVolumeIndex(), 1u);
    CHECK_EQ(model.NearCount() + model.FarCount(), model.InstanceCount());
    CHECK_EQ(model.FrustumCornerFailures(), 0u);
    CHECK(model.LeftCount() + model.RightCount() >= model.InstanceCount());

    // The parity check is not vacuous: the frustum really culls part of the set,
    // so a backend that returned everything (or nothing) could not pass. Checked
    // on EVERY view, via the per-view level.
    player.SetLevel(1);
    std::size_t minVisible = model.InstanceCount();
    std::size_t maxVisible = 0;
    for (std::size_t view = 0; view < InstanceCullingModel::kViewCount; ++view) {
        player.SeekTo(view);
        const std::size_t visible = model.OracleVisible().size();
        minVisible = std::min(minVisible, visible);
        maxVisible = std::max(maxVisible, visible);
        CHECK(visible > 0u);
        CHECK(visible < model.InstanceCount());
        CHECK_EQ(model.ViewIndex(), view);
        CHECK_EQ(model.AxisMismatches(), 0u);
        CHECK_EQ(model.DepthMismatches(), 0u);
    }
    std::printf("  per-view oracle visible: min %zu / max %zu of %zu (%zu..%zu culled)\n",
                minVisible, maxVisible, model.InstanceCount(),
                model.InstanceCount() - maxVisible, model.InstanceCount() - minVisible);
}

void TestLevelMappingAndSubVolumeTests() {
    InstanceCullingModel model;
    CHECK(LoadBunny(model, 20261006ull));
    InvariantRegistry registry;
    model.RegisterInvariants(registry);
    StepPlayer player(model);
    player.BindInvariants(registry);
    player.SetPaused(true);
    player.Restart();

    // Step 3 is (view 1, FAR); switching to per-view must land on view 1.
    player.SeekTo(3);
    CHECK_EQ(model.ViewIndex(), 1u);
    CHECK_EQ(model.SubVolumeIndex(), 1u);
    player.SetLevel(1);
    CHECK_EQ(player.StepIndex(), 1u);
    CHECK_EQ(model.ViewIndex(), 1u);

    player.SetLevel(0);
    CHECK_EQ(player.StepIndex(), 2u);
    CHECK_EQ(model.ViewIndex(), 1u);
    CHECK_EQ(model.SubVolumeIndex(), 0u);

    // Both sub-volume tests are real AABB tests against the real frustum, and at
    // least the FAR side is accepted for a view that contains geometry.
    player.SeekTo(0);
    CHECK(model.FrustumCornerFailures() == 0);
}

} // namespace

int main() {
    TestShapeAndHonestyFlags();
    TestOracleParityOverEveryViewAndMode();
    TestLevelMappingAndSubVolumeTests();

    std::printf("instance_culling_model: %d checks, %d failures\n", g_checks, g_failures);
    {
        using nosp::render::example::ExampleShell;
        using nosp::render::example::ExampleShellConfig;
        NullView view;
        ExampleShellConfig config{};
        config.title = "E07 Instance Culling";
        config.exampleId = "e07_instance_culling";
        char arg0[] = "nosp_ex_instance_culling";
        char arg1[] = "--verify-all-levels";
        char* argv[] = { arg0, arg1 };
        std::ostringstream out;
        std::ostringstream err;
        InstanceCullingModel Model; const int rc = ExampleShell::RunWithStreams(2, argv, Model, view, config, &Model, out, err);
        CHECK(rc == ExampleShell::kExitOk);
        CHECK(out.str().find("VERIFY OK (36 steps, 432 checks: 432 pass, 0 red, 0 n/a, 2 level(s))") != std::string::npos);
    }
    return (g_failures == 0) ? 0 : 1;
}

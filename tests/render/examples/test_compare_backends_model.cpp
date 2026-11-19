// test_compare_backends_model.cpp -- headless tests for E12's window-free model.
//
// The suite drives the model through the same `StepPlayer` + `InvariantRegistry`
// pair `--verify` uses, then reports and asserts the two checks the plan demands:
// every backend sees the IDENTICAL view set, and every backend agrees with the
// `BruteForceIndex` oracle. It also pins the honesty contract: the missing
// `comparison-harness` scenario catalogue is named and nothing stands in for it.

#include "nosp/render/example/models/CompareBackendsModel.hpp"
#include <sstream>
#include "nosp/render/example/ExampleShell.hpp"

#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/example/InvariantPanel.hpp"
#include "nosp/render/example/StepModel.hpp"
#include "nosp/render/example/StepPlayer.hpp"

#include <algorithm>

#include <cstdio>
#include <cstring>
#include <string_view>

using nosp::render::MeshLoadResult;
using nosp::render::example::CompareBackendsModel;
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

bool LoadBunny(CompareBackendsModel& model, std::uint64_t seed) {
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

std::size_t WalkAllSteps(CompareBackendsModel& model, InvariantRegistry& registry,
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
    CompareBackendsModel model;
    CHECK(LoadBunny(model, 20261006ull));

    CHECK_EQ(model.LevelCount(), 2u);
    CHECK(model.LevelName(0) == std::string_view("per-backend"));
    CHECK(model.LevelName(1) == std::string_view("per-view"));
    CHECK_EQ(CompareBackendsModel::kBackendCount, 5u);
    CHECK_EQ(model.StepCount(0), 60u);
    CHECK_EQ(model.StepCount(1), 12u);
    CHECK(model.Rewindable());

    CHECK(!model.ScenarioCatalogueAvailable());
    CHECK_EQ(model.ScenarioCount(), 0u);
    CHECK(std::string_view(model.ScenarioEntry()) == std::string_view("comparison-harness"));

    CHECK_EQ(model.InstanceCount(), static_cast<std::size_t>(nosp::render::kBunnyTriangleCount));
    CHECK(model.ObjectSetHash() != 0u);

    // The oracle is the brute-force backend, and every backend was built over the
    // one shared object span.
    CHECK(std::strstr(model.BackendName(0), "brute-force") != nullptr);
    // Backend 4 is the view-dependent DominantAxisIndex (the NOSPNeuralIndex baseline).
    CHECK(std::strstr(model.BackendName(4), "DominantAxisIndex") != nullptr);
    CHECK(std::string_view(CompareBackendsModel::ShortBackendName(4)) ==
          std::string_view("DominantAxis"));
    for (std::size_t b = 0; b < CompareBackendsModel::kBackendCount; ++b) {
        CHECK(model.MemoryUsage(b) > 0u);
        CHECK(model.BackendName(b) != nullptr);
        CHECK(model.BackendName(b)[0] != '\0');
    }
}

void TestIdenticalViewsAndOracleParity() {
    CompareBackendsModel model;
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

    std::printf("compare_backends: %zu views x %zu backends = %zu steps\n",
                CompareBackendsModel::kViewCount, CompareBackendsModel::kBackendCount,
                CompareBackendsModel::kViewCount * CompareBackendsModel::kBackendCount);
    for (std::size_t b = 0; b < CompareBackendsModel::kBackendCount; ++b) {
        std::printf("  %-12s visible %5zu  view mismatches %zu  cumulative mismatches %zu  "
                    "memory %zu B\n",
                    CompareBackendsModel::ShortBackendName(b), model.BackendVisible(b).size(),
                    model.ViewMismatches(b), model.TotalMismatches(b), model.MemoryUsage(b));
        CHECK_EQ(model.ViewMismatches(b), 0u);
        CHECK_EQ(model.TotalMismatches(b), 0u);
    }

    // Identical view set: each view's ONE stored frustum was fed to all five
    // backends, for every view seen so far.
    for (std::size_t view = 0; view < CompareBackendsModel::kViewCount; ++view) {
        CHECK_EQ(model.FrustumUseCount(view), CompareBackendsModel::kBackendCount);
    }

    // Every backend returned exactly the oracle's SET on the final step. Sorted
    // copies: Query's order is unspecified (unordered-query-production).
    std::vector<std::size_t> oracleSorted = model.BackendVisible(0);
    std::sort(oracleSorted.begin(), oracleSorted.end());
    for (std::size_t b = 1; b < CompareBackendsModel::kBackendCount; ++b) {
        std::vector<std::size_t> sorted = model.BackendVisible(b);
        std::sort(sorted.begin(), sorted.end());
        CHECK(sorted == oracleSorted);
    }
    // Parity for the view-dependent NOSPNeuralIndex, named explicitly.
    CHECK_EQ(model.ViewMismatches(4), 0u);
    CHECK_EQ(model.TotalMismatches(4), 0u);
    {
        std::vector<std::size_t> neuralSorted = model.BackendVisible(4);
        std::sort(neuralSorted.begin(), neuralSorted.end());
        CHECK(neuralSorted == oracleSorted);
    }

    // The parity check is not vacuous: the shared view set really culls part of
    // the object set, so a backend that returned everything could not pass.
    // Checked on EVERY view, via the per-view level.
    player.SetLevel(1);
    std::size_t minVisible = model.InstanceCount();
    std::size_t maxVisible = 0;
    for (std::size_t view = 0; view < CompareBackendsModel::kViewCount; ++view) {
        player.SeekTo(view);
        const std::size_t visible = model.OracleVisible().size();
        minVisible = std::min(minVisible, visible);
        maxVisible = std::max(maxVisible, visible);
        CHECK(visible > 0u);
        CHECK(visible < model.InstanceCount());
        CHECK_EQ(model.ViewIndex(), view);
        for (std::size_t b = 1; b < CompareBackendsModel::kBackendCount; ++b) {
            CHECK_EQ(model.ViewMismatches(b), 0u);
        }
    }
    std::printf("  per-view oracle visible: min %zu / max %zu of %zu (%zu..%zu culled)\n",
                minVisible, maxVisible, model.InstanceCount(),
                model.InstanceCount() - maxVisible, model.InstanceCount() - minVisible);
}

void TestLevelMapping() {
    CompareBackendsModel model;
    CHECK(LoadBunny(model, 20261006ull));
    InvariantRegistry registry;
    model.RegisterInvariants(registry);
    StepPlayer player(model);
    player.BindInvariants(registry);
    player.SetPaused(true);
    player.Restart();

    // Step 7 is (view 1, backend 2 = Octree) with five backends per view; switching
    // to per-view must land on view 1.
    player.SeekTo(7);
    CHECK_EQ(model.ViewIndex(), 1u);
    CHECK_EQ(model.FocusedBackend(), 2u);
    CHECK(std::string_view(CompareBackendsModel::ShortBackendName(2)) ==
          std::string_view("Octree"));

    player.SetLevel(1);
    CHECK_EQ(player.StepIndex(), 1u);
    CHECK_EQ(model.ViewIndex(), 1u);

    player.SetLevel(0);
    CHECK_EQ(player.StepIndex(), 5u);
    CHECK_EQ(model.ViewIndex(), 1u);
    CHECK_EQ(model.FocusedBackend(), 0u);
}

} // namespace

int main() {
    TestShapeAndHonestyFlags();
    TestIdenticalViewsAndOracleParity();
    TestLevelMapping();

    std::printf("compare_backends_model: %d checks, %d failures\n", g_checks, g_failures);
    {
        using nosp::render::example::ExampleShell;
        using nosp::render::example::ExampleShellConfig;
        NullView view;
        ExampleShellConfig config{};
        config.title = "E12 Compare Backends";
        config.exampleId = "e12_compare_backends";
        char arg0[] = "nosp_ex_compare_backends";
        char arg1[] = "--verify-all-levels";
        char* argv[] = { arg0, arg1 };
        std::ostringstream out;
        std::ostringstream err;
        CompareBackendsModel Model; const int rc = ExampleShell::RunWithStreams(2, argv, Model, view, config, &Model, out, err);
        CHECK(rc == ExampleShell::kExitOk);
        // 5 backends: level 0 = 12 views x 5 = 60 steps, level 1 = 12 views; 10 invariants each.
        CHECK(out.str().find("VERIFY OK (72 steps, 720 checks: 720 pass, 0 red, 0 n/a, 2 level(s))") != std::string::npos);
    }
    return (g_failures == 0) ? 0 : 1;
}

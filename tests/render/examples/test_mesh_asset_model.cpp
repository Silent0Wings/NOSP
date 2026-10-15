// test_mesh_asset_model.cpp -- unit tests for MeshAssetModel (E01).
//
// Headless: no Raylib window is ever created. The suite drives the window-free
// model through every step of every level, asserts the model's own invariants at
// each step, pins the snapshot JSON's determinism, and finally runs the real
// `--verify` CLI contract through ExampleShell with captured streams, so the
// claim the user watches on screen and the CTest claim are the same code path.

#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/StepPlayer.hpp"
#include "nosp/render/example/models/MeshAssetModel.hpp"

#include <cmath>
#include <cstdio>
#include <cstdint>
#include <sstream>
#include <string>
#include <utility>

using nosp::render::MeshLoadResult;
using nosp::render::example::ExampleShell;
using nosp::render::example::ExampleShellConfig;
using nosp::render::example::InvariantRegistry;
using nosp::render::example::InvariantResult;
using nosp::render::example::IStepModel;
using nosp::render::example::IStepView;
using nosp::render::example::MeshAssetModel;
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
            std::fprintf(stderr, "FAIL %s:%d: %s == %s\n", __FILE__, __LINE__, #actual, \
                         #expected);                                                    \
        }                                                                               \
    } while (0)

#define CHECK_STR_EQ(actual, expected)                                                  \
    do {                                                                                \
        ++g_checks;                                                                     \
        const std::string a_ = (actual);                                                \
        const std::string e_ = (expected);                                              \
        if (a_ != e_) {                                                                 \
            ++g_failures;                                                               \
            std::fprintf(stderr, "FAIL %s:%d: %s != %s (%s vs %s)\n", __FILE__,         \
                         __LINE__, #actual, #expected, a_.c_str(), e_.c_str());         \
        }                                                                               \
    } while (0)

/// A view that draws nothing: the headless `--verify` path never calls Draw, but
/// ExampleShell still needs an IStepView.
class NullView final : public IStepView {
public:
    void Draw(const IStepModel&, const StepPlayer&,
              const nosp::render::example::NarrationSink&,
              const nosp::render::example::InvariantRegistry&) override {}
};

/// Loaded once: the canonical bunny is the pin every invariant is written against.
MeshLoadResult LoadBunny() {
    return nosp::render::LoadBunnyMesh();
}

std::string SnapshotAt(MeshAssetModel& model, std::size_t step) {
    model.Apply(0, step);
    std::ostringstream out;
    model.WriteSnapshotJson(out);
    return out.str();
}

void TestLevelsAndModelState(MeshAssetModel& model) {
    CHECK_EQ(model.LevelCount(), 2u);
    CHECK_STR_EQ(std::string(model.LevelName(0)), "per-stage");
    CHECK_STR_EQ(std::string(model.LevelName(1)), "whole-load");
    CHECK_EQ(model.StepCount(0), MeshAssetModel::kStageCount);
    CHECK_EQ(model.StepCount(1), std::size_t{ 1 });
    CHECK(model.Rewindable());

    // CanonicalIndexOf maps every level onto the same underlying stage.
    for (std::size_t k = 0; k < MeshAssetModel::kStageCount; ++k) {
        CHECK_EQ(model.CanonicalIndexOf(0, k), static_cast<std::int64_t>(k));
    }
    CHECK_EQ(model.CanonicalIndexOf(1, 0),
             static_cast<std::int64_t>(MeshAssetModel::kStageCount - 1));
}

void TestRealLoadValues(MeshAssetModel& model) {
    // The values the real loader produced, reported (not assumed) by the test.
    std::printf("  observed vertices  %zu\n", model.VertexCount());
    std::printf("  observed triangles %zu\n", model.TriangleCount());
    std::printf("  observed sha256    %s\n", model.Sha256Hex().c_str());
    std::printf("  observed aabb min  %.6f %.6f %.6f\n", static_cast<double>(model.Bounds().min.x),
                static_cast<double>(model.Bounds().min.y),
                static_cast<double>(model.Bounds().min.z));
    std::printf("  observed sphere r  %.6f\n", static_cast<double>(model.SphereRadius()));

    CHECK(model.CanonicalBunny());
    CHECK_EQ(model.VertexCount(), std::size_t{ nosp::render::kBunnyVertexCount });
    CHECK_EQ(model.TriangleCount(), std::size_t{ nosp::render::kBunnyTriangleCount });
    CHECK_STR_EQ(model.Sha256Hex(), std::string(nosp::render::kBunnyAssetSha256));
    CHECK(model.Sha256MatchesPin());
    CHECK(model.StagedMatchesShell());
    CHECK(model.FileByteCount() > 0);
    CHECK_EQ(model.RejectedFaces(), std::size_t{ 0 });
    CHECK_EQ(model.VertexRecords(), model.VertexCount());
}

void TestEveryStepIsGreen(MeshAssetModel& model) {
    InvariantRegistry invariants;
    model.RegisterInvariants(invariants);
    CHECK(invariants.Count() > 0);
    CHECK(!invariants.Overflowed());

    StepPlayer player(model);
    player.BindInvariants(invariants);

    const std::size_t levels = model.LevelCount();
    for (std::uint32_t level = 0; level < levels; ++level) {
        player.SetLevel(level);
        player.Restart();
        const std::size_t steps = model.StepCount(level);
        CHECK(steps > 0);
        std::size_t narrationLines = 0;
        for (std::size_t k = 0; k < steps; ++k) {
            player.SeekTo(k);
            for (std::size_t r = 0; r < invariants.ResultCount(); ++r) {
                const InvariantResult& result = invariants.Result(r);
                if (result.status == nosp::render::example::CheckStatus::Fail) {
                    std::fprintf(stderr, "FAIL level %u step %zu invariant '%.*s': %.*s\n", level,
                                 k, static_cast<int>(result.name.size()), result.name.data(),
                                 static_cast<int>(result.detail.size()), result.detail.data());
                    ++g_failures;
                }
                ++g_checks;
            }
            nosp::render::example::NarrationSink sink;
            player.Narrate(sink);
            CHECK(!sink.Truncated());
            // The narration grows as stages are revealed; never shrinks.
            if (k > 0) CHECK(sink.LineCount() >= narrationLines);
            narrationLines = sink.LineCount();
        }
        CHECK(invariants.AllPass());
    }
}

void TestSnapshotDeterminism(MeshAssetModel& model) {
    for (std::size_t k = 0; k < model.StepCount(0); ++k) {
        const std::string first = SnapshotAt(model, k);
        const std::string second = SnapshotAt(model, k);
        CHECK_STR_EQ(first, second);

        // A back-step followed by the same seek must reproduce the bytes.
        if (k > 0) {
            model.Apply(0, k - 1);
            const std::string afterBackStep = SnapshotAt(model, k);
            CHECK_STR_EQ(afterBackStep, first);
        }
    }
}

void TestVerifyCliContract() {
    MeshAssetModel model;
    NullView view;
    ExampleShellConfig config{};
    config.title = "E01 Mesh Asset";
    config.exampleId = "e01_mesh_asset";

    char arg0[] = "nosp_ex_mesh_asset";
    // --verify-all-levels, the mode CTest's verify_nosp_ex_mesh_asset and the
    // other pinned examples use (example-pfa-counts-pinned-all `reconcile-e01`:
    // the old pin "5 steps, 25 checks ... 1 level(s)" was correct for --verify;
    // the "contradiction" with the reference count was a mode mismatch).
    char arg1[] = "--verify-all-levels";
    char* argv[] = { arg0, arg1 };
    std::ostringstream out;
    std::ostringstream err;
    const int rc = ExampleShell::RunWithStreams(2, argv, model, view, config, &model, out, err);
    CHECK_EQ(rc, ExampleShell::kExitOk);
    CHECK(out.str().find("VERIFY OK") != std::string::npos);
    CHECK(out.str().find("VERIFY OK (6 steps, 30 checks: 30 pass, 0 red, 0 n/a, 2 level(s))") != std::string::npos);
    if (rc != ExampleShell::kExitOk) {
        std::fprintf(stderr, "verify stdout:\n%s\nverify stderr:\n%s\n", out.str().c_str(),
                     err.str().c_str());
    }

    // An unknown flag is a CLI error (exit 3), before any mesh or window work.
    char bad[] = "--nope";
    char* badArgv[] = { arg0, bad };
    std::ostringstream badOut;
    std::ostringstream badErr;
    MeshAssetModel model2;
    const int badRc =
        ExampleShell::RunWithStreams(2, badArgv, model2, view, config, &model2, badOut, badErr);
    CHECK_EQ(badRc, ExampleShell::kExitBadCli);
}

} // namespace

int main() {
    MeshLoadResult result = LoadBunny();
    if (!result.ok) {
        std::fprintf(stderr,
                     "FAIL: the canonical bunny is missing, so E01 cannot verify anything "
                     "(run scripts/setup_dependencies.ps1)\n");
        return 1;
    }

    MeshAssetModel model;
    const std::string path = result.path;
    CHECK(model.SetMesh(std::move(result.mesh), path));

    std::printf("mesh_asset_model: staged load of '%s'\n", path.c_str());
    TestLevelsAndModelState(model);
    model.Apply(0, MeshAssetModel::kStageCount - 1); // reveal every stage first
    TestRealLoadValues(model);
    TestEveryStepIsGreen(model);
    TestSnapshotDeterminism(model);
    TestVerifyCliContract();

    std::printf("mesh_asset_model: %d checks, %d failures\n", g_checks, g_failures);
    return (g_failures == 0) ? 0 : 1;
}

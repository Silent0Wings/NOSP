// test_split_gallery_model.cpp -- E07 model unit test (no window).
//
// Covers split-gallery-viewer's HTP rows `U tile costs bit-equal to the
// registry` and `N an unavailable family shows as unavailable`: level 1 holds one
// tile per registry family, each equal to an independent EvaluateFamilies run on
// the same pose and rays, ranked with unavailable tiles last. It also walks every
// step of both levels through the same invariant registry the on-screen panel
// draws, and pins the ranking, the argmin and the snapshot determinism.

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/example/StepPlayer.hpp"
#include "nosp/render/example/models/SplitGalleryModel.hpp"
#include "nosp/render/example/ExampleShell.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <vector>
#include <cstring>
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

    // --- the family gallery: nothing is evaluated before level 1 ------------
    CHECK(model.SplitFamilyCount() == 5);
    CHECK(model.TileCount() == 0);

    // --- levels -------------------------------------------------------------
    CHECK(model.LevelCount() == 2);
    CHECK(model.StepCount(0) == SplitGalleryModel::kPoseCount);
    CHECK(model.StepCount(1) == SplitGalleryModel::kPoseCount);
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

    // --- level 2 "candidates": the per-camera ranking, no family tiles --------
    player.SetLevel(SplitGalleryModel::kLevelPerPose);
    CHECK(player.StepCount() == SplitGalleryModel::kPoseCount);
    // The 16 cameras are spread over the orbit (they used to be its first 16
    // poses, all under the mesh): each is the middle pose of its 1/16 slice, and
    // together they climb from well below the mesh to well above it.
    float minElevation = 90.0f;
    float maxElevation = -90.0f;
    std::printf("E07 cameras (orbit pose, elevation):");
    for (std::size_t k = 0; k < SplitGalleryModel::kPoseCount; ++k) {
        player.SeekTo(k);
        CHECK(invariants.AllPass());
        CHECK(model.TileCount() == 0);
        CHECK(model.PoseOrbitIndex() == SplitGalleryModel::OrbitIndexOf(k));
        CHECK(model.CanonicalIndexOf(SplitGalleryModel::kLevelPerPose, k) ==
              static_cast<std::int64_t>(SplitGalleryModel::OrbitIndexOf(k)));
        minElevation = std::min(minElevation, model.PoseElevationDeg());
        maxElevation = std::max(maxElevation, model.PoseElevationDeg());
        std::printf("  %zu:%+.0f", model.PoseOrbitIndex(), static_cast<double>(model.PoseElevationDeg()));
    }
    std::printf("\n");
    CHECK(SplitGalleryModel::OrbitIndexOf(0) == 156);
    CHECK(SplitGalleryModel::OrbitIndexOf(SplitGalleryModel::kPoseCount - 1) == 4843);
    CHECK(minElevation < -45.0f);
    CHECK(maxElevation > 45.0f);

    // --- level 1 "families": every camera has 5 tiles; the scoreboard over all
    // 16 cameras counts each camera's winner once, or a tie once (no win) -------
    player.SetLevel(SplitGalleryModel::kLevelFamilies);
    player.SeekTo(SplitGalleryModel::kPoseCount - 1);
    CHECK(model.TileCount() == 5);
    {
        const auto& sb = model.Scoreboard();
        std::size_t wins = 0;
        for (const std::size_t w : sb.wins) wins += w;
        CHECK(sb.cameras == SplitGalleryModel::kPoseCount);
        // A tied camera is no family's win: wins + tied cameras covers every camera.
        CHECK(wins + sb.tiedCameras == SplitGalleryModel::kPoseCount);
        // The tie count, and each family's tie column, recounted from each
        // camera's ranked tiles (a tie: the two cheapest valid costs are equal).
        std::size_t ties = 0;
        std::array<std::size_t, 5> tiesPerFamily{};
        for (std::size_t k = 0; k < SplitGalleryModel::kPoseCount; ++k) {
            player.SeekTo(k);
            const auto rank = model.TileRanking();
            const auto tiles = model.Tiles();
            if (rank.size() > 1 && tiles[rank[1]].valid && tiles[rank[1]].cost == tiles[rank[0]].cost) {
                ++ties;
                for (std::size_t i = 0; i < 5; ++i) {
                    if (tiles[i].valid && tiles[i].cost == tiles[rank[0]].cost) ++tiesPerFamily[i];
                }
            }
        }
        player.SeekTo(SplitGalleryModel::kPoseCount - 1);
        CHECK(model.Scoreboard().tiedCameras == ties);
        for (std::size_t i = 0; i < 5; ++i) CHECK(sb.ties[i] == tiesPerFamily[i]);
        std::printf("E07 scoreboard over %zu cameras (%zu tied):", sb.cameras, sb.tiedCameras);
        for (std::size_t i = 0; i < 5; ++i) {
            std::printf("  %s %zu wins / %zu ties / mean %.2f%%",
                        SplitGalleryModel::FamilyDescription(static_cast<std::uint16_t>(i)),
                        sb.wins[i], sb.ties[i], sb.meanSavingPct[i]);
        }
        std::printf("\n");
    }

    // Tiles equal an independent registry evaluation on the same rays, for two
    // cameras (1 = far below the mesh, 7 = near its equator). All 16 would add
    // ~50 s; the live invariant already rebuilds every tile's plane per camera.
    for (const std::size_t pose : { std::size_t{ 0 }, std::size_t{ 6 } }) {
        player.SeekTo(pose);
        CHECK(model.PoseIndex() == pose);
        nosp::spatial::SplitFamilyRegistry reg;
        for (std::uint16_t id = 0; id < 5; ++id) reg.Register(nosp::spatial::MakeSplitFamilyById(id));
        std::vector<Ray> rays;
        nosp::camera::ViewpointMetricProfiler::GenerateRayGrid(model.PoseCamera(), SplitGalleryModel::kRayGrid, 1.0f,
                                                               rays, 0);
        std::vector<nosp::spatial::RayHit> hits(rays.size());
        std::vector<std::uint32_t> idx(model.Triangles().size());
        nosp::spatial::BuildArena arena;
        nosp::spatial::EvaluatorConfig cfg{};
        cfg.stepCount = SplitGalleryModel::kGridSteps;
        cfg.rayGridResolution = SplitGalleryModel::kRayGrid;
        cfg.aspectRatio = 1.0f;
        const auto ref = nosp::spatial::OptimalSliceEvaluator::EvaluateFamilies(
            model.Triangles(), model.PoseCamera(), model.Bounds(), rays, hits, idx, arena, cfg, reg, model.FamilySahCost());
        CHECK(ref.size() == model.Tiles().size());
        for (std::size_t i = 0; i < ref.size() && i < model.Tiles().size(); ++i) {
            const auto& t = model.Tiles()[i];
            CHECK(t.familyId == ref[i].familyId);
            CHECK(t.valid == ref[i].valid);
            if (ref[i].valid) CHECK(std::memcmp(&t.cost, &ref[i].bestCost, sizeof(float)) == 0);
            else CHECK(!std::isfinite(t.cost));
        }
        // ranking: valid ascending, unavailable last
        const auto rank = model.TileRanking();
        for (std::size_t r = 1; r < rank.size(); ++r) {
            const auto& a = model.Tiles()[rank[r - 1]];
            const auto& b = model.Tiles()[rank[r]];
            CHECK(!(b.valid && !a.valid));
            if (a.valid && b.valid) CHECK(a.cost <= b.cost);
        }
        std::printf("E07 tiles (camera %zu):", pose + 1);
        for (const auto r : rank) {
            const auto& t = model.Tiles()[r];
            std::printf("  %s=%s", t.name.c_str(), t.valid ? std::to_string(t.cost).c_str() : "unavailable");
        }
        std::printf("\n");
    }

    // --- narration lists every family ------------------------------------------
    nosp::render::example::NarrationSink narration;
    player.Narrate(narration);
    CHECK(narration.LineCount() > 0);
    CHECK(!narration.Truncated());
    // One cost row per family ("<name> = <cost> (plane i/n)").
    int familyRows = 0;
    for (const auto& t : model.Tiles()) {
        const std::string prefix = t.name + " = ";
        for (std::size_t i = 0; i < narration.LineCount(); ++i) {
            if (narration.Line(i).starts_with(prefix)) {
                ++familyRows;
                break;
            }
        }
    }
    CHECK(familyRows == 5);

    // --- the families level is a function of the step (Rewindable) ----------
    {
        player.SetLevel(SplitGalleryModel::kLevelFamilies);
        const std::size_t n = model.StepCount(SplitGalleryModel::kLevelFamilies);
        std::vector<std::string> forward(n);
        for (std::size_t k = 0; k < n; ++k) {
            player.SeekTo(k);
            std::ostringstream os;
            model.WriteSnapshotJson(os);
            forward[k] = os.str();
        }
        std::size_t mismatches = 0;
        for (std::size_t i = 0; i < n; ++i) {
            const std::size_t k = (i * 5 + 3) % n; // every step once (5 is coprime to 16)
            player.SeekTo(k);
            std::ostringstream os;
            model.WriteSnapshotJson(os);
            if (os.str() != forward[k]) ++mismatches;
        }
        CHECK(mismatches == 0);
    }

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

    std::printf("split_gallery_model: %d checks, %d failures, %zu cameras per level\n",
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
        const bool pinned =
            // 32 steps x 5 invariants: families level 16 x 5 pass; candidates
            // level 16 x 3 pass + 16 x 2 family-only n/a.
            out.str().find("VERIFY OK (32 steps, 160 checks: 128 pass, 0 red, 32 n/a, 2 level(s))") != std::string::npos;
        CHECK(pinned);
        if (!pinned) std::printf("verify output:\n%s\n", out.str().c_str());
    }
    return (g_failures == 0) ? 0 : 1;
}

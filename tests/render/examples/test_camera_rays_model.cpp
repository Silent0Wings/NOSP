// test_camera_rays_model.cpp -- unit tests for CameraRaysModel (E03).
//
// Headless. The central claim of E03 is ORACLE PARITY: the hit set the example
// displays comes from the production BVH traversal and must equal the brute-force
// oracle's hit set exactly (and the frustum-visible set the production
// BruteForceIndex reports). This suite asserts that for every ray of the grid,
// pins the snapshot JSON, and runs the real `--verify` CLI contract.

#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/StepPlayer.hpp"
#include "nosp/render/example/models/CameraRaysModel.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdint>
#include <sstream>
#include <string>
#include <utility>
#include <vector>

using nosp::render::MeshLoadResult;
using nosp::render::example::CameraRaysModel;
using nosp::render::example::ExampleShell;
using nosp::render::example::ExampleShellConfig;
using nosp::render::example::InvariantRegistry;
using nosp::render::example::InvariantResult;
using nosp::render::example::IStepModel;
using nosp::render::example::IStepView;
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
            std::fprintf(stderr, "FAIL %s:%d: %s == %s (got %lld, want %lld)\n",         \
                         __FILE__, __LINE__, #actual, #expected,                        \
                         static_cast<long long>(a_), static_cast<long long>(e_));       \
        }                                                                               \
    } while (0)

#define CHECK_NEAR(actual, expected, tolerance)                                         \
    do {                                                                                \
        ++g_checks;                                                                     \
        const double a_ = (actual);                                                     \
        const double e_ = (expected);                                                   \
        const double t_ = (tolerance);                                                  \
        if (!(std::abs(a_ - e_) <= t_)) {                                               \
            ++g_failures;                                                               \
            std::fprintf(stderr, "FAIL %s:%d: |%f - %f| > %f\n", __FILE__, __LINE__, a_, \
                         e_, t_);                                                       \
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

class NullView final : public IStepView {
public:
    void Draw(const IStepModel&, const StepPlayer&,
              const nosp::render::example::NarrationSink&,
              const nosp::render::example::InvariantRegistry&) override {}
};

void TestLevels(CameraRaysModel& model) {
    CHECK_EQ(model.LevelCount(), 2u);
    CHECK_STR_EQ(std::string(model.LevelName(0)), "per-ray");
    CHECK_STR_EQ(std::string(model.LevelName(1)), "per-row");
    CHECK_EQ(model.StepCount(0), CameraRaysModel::RayCount());
    CHECK_EQ(model.StepCount(1), static_cast<std::size_t>(CameraRaysModel::kGridResolution));
    CHECK(model.Rewindable());
}

void TestRealRayData(CameraRaysModel& model) {
    model.Apply(0, model.StepCount(0) - 1); // reveal every ray
    CHECK(model.Ready());

    const std::size_t rayCount = model.Rays().size();
    CHECK_EQ(rayCount, CameraRaysModel::RayCount());
    CHECK_EQ(rayCount, static_cast<std::size_t>(CameraRaysModel::kGridResolution) *
                           CameraRaysModel::kGridResolution);

    std::printf("  grid                %u x %u = %zu rays\n", CameraRaysModel::kGridResolution,
                CameraRaysModel::kGridResolution, rayCount);
    std::printf("  camera position     %.6f %.6f %.6f\n",
                static_cast<double>(model.Camera().position.x),
                static_cast<double>(model.Camera().position.y),
                static_cast<double>(model.Camera().position.z));
    std::printf("  hits / misses       %zu / %zu\n", model.HitCount(), model.MissCount());
    std::printf("  hit coverage        %.4f\n", static_cast<double>(model.Metrics().hitCoverage));
    std::printf("  bvh nodes           %zu\n", model.BvhNodeCount());
    std::printf("  box / tri tests     %llu / %llu\n",
                static_cast<unsigned long long>(model.TraversalStatsRef().boxTests),
                static_cast<unsigned long long>(model.TraversalStatsRef().triTests));
    std::printf("  primary cost        %.1f\n", model.Metrics().primaryCost);
    std::printf("  visible triangles   %zu\n", model.VisibleTriangles().size());

    // The grid must actually straddle the bunny: hits AND misses.
    CHECK(model.HitCount() > 0);
    CHECK(model.MissCount() > 0);
    CHECK_NEAR(model.Metrics().hitCoverage,
               static_cast<double>(model.HitCount()) / static_cast<double>(rayCount), 1e-6);

    // Every ray origin equals the camera position (the re-originated set)...
    for (const Ray& ray : model.CameraOriginRays()) {
        CHECK(ray.position.x == model.Camera().position.x);
        CHECK(ray.position.y == model.Camera().position.y);
        CHECK(ray.position.z == model.Camera().position.z);
    }
    // ... and every production ray origin lies on the near plane: the axial
    // distance is kNearPlane and the in-plane offset fits the near rectangle.
    const double tanHalfFovyOrigin =
        std::tan(model.Camera().fovy * 0.5f * 0.017453292519943295f);
    const double nearLimitX = static_cast<double>(CameraRaysModel::kAspectRatio) *
                              tanHalfFovyOrigin * static_cast<double>(CameraRaysModel::kNearPlane);
    const double nearLimitY =
        tanHalfFovyOrigin * static_cast<double>(CameraRaysModel::kNearPlane);
    for (const Ray& ray : model.Rays()) {
        const double ox = static_cast<double>(ray.position.x - model.Camera().position.x);
        const double oy = static_cast<double>(ray.position.y - model.Camera().position.y);
        const double oz = static_cast<double>(ray.position.z - model.Camera().position.z);
        const double axial = ox * static_cast<double>(model.Forward().x) +
                             oy * static_cast<double>(model.Forward().y) +
                             oz * static_cast<double>(model.Forward().z);
        CHECK_NEAR(axial, static_cast<double>(CameraRaysModel::kNearPlane), 1e-4);
        const double inX = ox * static_cast<double>(model.Right().x) +
                           oy * static_cast<double>(model.Right().y) +
                           oz * static_cast<double>(model.Right().z);
        const double inY = ox * static_cast<double>(model.Up().x) +
                           oy * static_cast<double>(model.Up().y) +
                           oz * static_cast<double>(model.Up().z);
        CHECK(std::abs(inX) <= nearLimitX * 1.001);
        CHECK(std::abs(inY) <= nearLimitY * 1.001);
    }

    // Every direction is a unit vector inside the frustum.
    const float tanHalfFovy = std::tan(model.Camera().fovy * 0.5f * 0.017453292519943295f);
    for (const Ray& ray : model.Rays()) {
        const double length = std::sqrt(static_cast<double>(ray.direction.x) *
                                            static_cast<double>(ray.direction.x) +
                                        static_cast<double>(ray.direction.y) *
                                            static_cast<double>(ray.direction.y) +
                                        static_cast<double>(ray.direction.z) *
                                            static_cast<double>(ray.direction.z));
        CHECK_NEAR(length, 1.0, 1e-3);
        const double z = static_cast<double>(ray.direction.x) *
                             static_cast<double>(model.Forward().x) +
                         static_cast<double>(ray.direction.y) *
                             static_cast<double>(model.Forward().y) +
                         static_cast<double>(ray.direction.z) *
                             static_cast<double>(model.Forward().z);
        const double x = static_cast<double>(ray.direction.x) *
                             static_cast<double>(model.Right().x) +
                         static_cast<double>(ray.direction.y) *
                             static_cast<double>(model.Right().y) +
                         static_cast<double>(ray.direction.z) *
                             static_cast<double>(model.Right().z);
        const double y = static_cast<double>(ray.direction.x) * static_cast<double>(model.Up().x) +
                         static_cast<double>(ray.direction.y) * static_cast<double>(model.Up().y) +
                         static_cast<double>(ray.direction.z) * static_cast<double>(model.Up().z);
        CHECK(z > 0.0);
        CHECK(std::abs(x) / z <= static_cast<double>(tanHalfFovy) * CameraRaysModel::kAspectRatio *
                                        1.001 + 1e-4);
        CHECK(std::abs(y) / z <= static_cast<double>(tanHalfFovy) * 1.001 + 1e-4);
    }

    // ORACLE PARITY, ray by ray, for the whole grid.
    const std::span<const nosp::spatial::RayHit> bvh = model.Hits();
    const std::span<const nosp::spatial::RayHit> brute = model.BruteForceHits();
    const std::span<const nosp::spatial::RayHit> eye = model.CameraOriginHits();
    CHECK_EQ(bvh.size(), rayCount);
    CHECK_EQ(brute.size(), rayCount);
    CHECK_EQ(eye.size(), rayCount);
    std::size_t differences = 0;
    std::size_t hitPointDifferences = 0;
    for (std::size_t i = 0; i < rayCount; ++i) {
        const bool bvhHit = bvh[i].t >= 0.0f;
        if (bvhHit != (brute[i].t >= 0.0f)) ++differences;
        if (bvhHit != (eye[i].t >= 0.0f)) ++differences;
        if (bvhHit && brute[i].t >= 0.0f) {
            if (std::abs(bvh[i].t - brute[i].t) > 1e-5f) ++differences;
        }
        // The camera-origin ray is the same line with its origin 0.01 closer, so
        // its `t` differs by exactly that; the hit POINT must coincide.
        if (bvhHit && eye[i].t >= 0.0f) {
            const double ax = static_cast<double>(model.Rays()[i].position.x) +
                              static_cast<double>(model.Rays()[i].direction.x) *
                                  static_cast<double>(bvh[i].t);
            const double ay = static_cast<double>(model.Rays()[i].position.y) +
                              static_cast<double>(model.Rays()[i].direction.y) *
                                  static_cast<double>(bvh[i].t);
            const double az = static_cast<double>(model.Rays()[i].position.z) +
                              static_cast<double>(model.Rays()[i].direction.z) *
                                  static_cast<double>(bvh[i].t);
            const double bx = static_cast<double>(model.CameraOriginRays()[i].position.x) +
                              static_cast<double>(model.CameraOriginRays()[i].direction.x) *
                                  static_cast<double>(eye[i].t);
            const double by = static_cast<double>(model.CameraOriginRays()[i].position.y) +
                              static_cast<double>(model.CameraOriginRays()[i].direction.y) *
                                  static_cast<double>(eye[i].t);
            const double bz = static_cast<double>(model.CameraOriginRays()[i].position.z) +
                              static_cast<double>(model.CameraOriginRays()[i].direction.z) *
                                  static_cast<double>(eye[i].t);
            const double offset =
                std::sqrt((ax - bx) * (ax - bx) + (ay - by) * (ay - by) + (az - bz) * (az - bz));
            if (offset > 1e-5) ++hitPointDifferences;
        }
    }
    CHECK_EQ(differences, std::size_t{ 0 });
    CHECK_EQ(hitPointDifferences, std::size_t{ 0 });
    CHECK(model.HitSetMatchesOracle());
    CHECK(model.HitSetMatchesCameraOrigin());

    // Every hit triangle is in the BruteForceIndex visible set.
    std::vector<std::uint8_t> visible(model.TriangleCount(), 0);
    for (const std::size_t index : model.VisibleTriangles()) {
        CHECK(index < visible.size());
        visible[index] = 1;
    }
    CHECK(!model.VisibleTriangles().empty());
    std::size_t culledHits = 0;
    for (const nosp::spatial::RayHit& hit : bvh) {
        if (hit.t < 0.0f) continue;
        if (hit.prim >= visible.size() || visible[hit.prim] == 0) ++culledHits;
    }
    CHECK_EQ(culledHits, std::size_t{ 0 });

    // The production profiler agrees with the traversal the example displays.
    CHECK_EQ(static_cast<std::size_t>(model.Metrics().hitCount), model.HitCount());
    CHECK(model.GridDeterministic());
}

void TestEveryStepIsGreen(CameraRaysModel& model) {
    InvariantRegistry invariants;
    model.RegisterInvariants(invariants);
    CHECK(invariants.Count() > 0);
    CHECK(!invariants.Overflowed());

    StepPlayer player(model);
    player.BindInvariants(invariants);

    for (std::uint32_t level = 0; level < model.LevelCount(); ++level) {
        player.SetLevel(level);
        player.Restart();
        const std::size_t steps = model.StepCount(level);
        CHECK(steps > 0);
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
        }
        CHECK(invariants.AllPass());
    }
}

void TestSnapshotDeterminism(CameraRaysModel& model) {
    const std::size_t steps = model.StepCount(0);
    for (std::size_t k = 0; k < steps; k += 37) {
        model.Apply(0, k);
        std::ostringstream first;
        model.WriteSnapshotJson(first);
        model.Apply(0, k + (k + 1 < steps ? 1 : 0));
        model.Apply(0, k);
        std::ostringstream second;
        model.WriteSnapshotJson(second);
        CHECK_STR_EQ(first.str(), second.str());
    }
}

void TestVerifyCliContract() {
    MeshLoadResult bunny = nosp::render::LoadBunnyMesh();
    if (!bunny.ok) {
        std::fprintf(stderr, "FAIL: canonical bunny missing for the --verify contract check\n");
        ++g_failures;
        return;
    }
    CameraRaysModel model;
    const std::string path = bunny.path;
    CHECK(model.SetMesh(std::move(bunny.mesh), path));

    NullView view;
    ExampleShellConfig config{};
    config.title = "E03 Camera Rays";
    config.exampleId = "e03_camera_rays";
    char arg0[] = "nosp_ex_camera_rays";
    // --verify-all-levels, matching CTest's verify_nosp_ex_camera_rays.
    char arg1[] = "--verify-all-levels";
    char* argv[] = { arg0, arg1 };
    std::ostringstream out;
    std::ostringstream err;
    const int rc = ExampleShell::RunWithStreams(2, argv, model, view, config, &model, out, err);
    CHECK_EQ(rc, ExampleShell::kExitOk);
    CHECK(out.str().find("VERIFY OK") != std::string::npos);
    // Pinned P/F/A (example-pfa-counts-pinned-all `pin-e03-e11`), measured 2026-10-15.
    CHECK(out.str().find("VERIFY OK (272 steps, 2720 checks: 2720 pass, 0 red, 0 n/a, 2 level(s))") != std::string::npos);
    if (rc != ExampleShell::kExitOk) {
        std::fprintf(stderr, "verify stdout:\n%s\nverify stderr:\n%s\n", out.str().c_str(),
                     err.str().c_str());
    }

    // An unknown step level is a CLI error, and it does not open a window.
    char bad[] = "--step-level";
    char badValue[] = "9";
    char* badArgv[] = { arg0, bad, badValue };
    std::ostringstream badOut;
    std::ostringstream badErr;
    CameraRaysModel model2;
    const int badRc =
        ExampleShell::RunWithStreams(3, badArgv, model2, view, config, &model2, badOut, badErr);
    CHECK_EQ(badRc, ExampleShell::kExitBadCli);
}

} // namespace

int main() {
    MeshLoadResult bunny = nosp::render::LoadBunnyMesh();
    if (!bunny.ok) {
        std::fprintf(stderr,
                     "FAIL: the canonical bunny is missing, so E03 has no scene to trace "
                     "(run scripts/setup_dependencies.ps1)\n");
        return 1;
    }

    std::printf("camera_rays_model: ray generation over the canonical bunny\n");
    CameraRaysModel model;
    const std::string path = bunny.path;
    CHECK(model.SetMesh(std::move(bunny.mesh), path));

    TestLevels(model);
    TestRealRayData(model);
    TestEveryStepIsGreen(model);
    TestSnapshotDeterminism(model);
    TestVerifyCliContract();

    std::printf("camera_rays_model: %d checks, %d failures\n", g_checks, g_failures);
    return (g_failures == 0) ? 0 : 1;
}

// test_fibonacci_orbit_model.cpp -- unit tests for FibonacciOrbitModel (E02).
//
// Headless. Covers the plan's HTP row U `e02_tour_order_and_timing`: the tour
// visits poses 0..N-1 in order and, at a 500 ms delay, 10 s of simulated time
// advances exactly 20 poses. It also pins the sphere / elevation / spacing /
// determinism invariants at every step of every level and runs the real
// `--verify` CLI contract through ExampleShell with captured streams.

#include "nosp/render/MeshAsset.hpp"
#include "nosp/render/example/ExampleShell.hpp"
#include "nosp/render/example/StepPlayer.hpp"
#include "nosp/render/example/models/FibonacciOrbitModel.hpp"

#include <cmath>
#include <cstdio>
#include <cstdint>
#include <sstream>
#include <string>
#include <utility>

using nosp::camera::OrbitPose;
using nosp::render::MeshLoadResult;
using nosp::render::example::ExampleShell;
using nosp::render::example::ExampleShellConfig;
using nosp::render::example::FibonacciOrbitModel;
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

bool SamePosition(const Vector3& a, const Vector3& b) {
    return a.x == b.x && a.y == b.y && a.z == b.z;
}

/// Builds a model with the canonical bunny and the requested seed. Each call
/// loads its own copy, because MeshData is moved into the model.
bool Prepare(FibonacciOrbitModel& model, std::uint64_t seed) {
    MeshLoadResult bunny = nosp::render::LoadBunnyMesh();
    if (!bunny.ok) return false;
    model.SetSeed(seed);
    return model.SetMesh(std::move(bunny.mesh), bunny.path);
}

void TestLevels(FibonacciOrbitModel& model) {
    CHECK_EQ(model.LevelCount(), 3u);
    CHECK_STR_EQ(std::string(model.LevelName(0)), "per-pose");
    CHECK_STR_EQ(std::string(model.LevelName(1)), "per-relax-iteration");
    CHECK_STR_EQ(std::string(model.LevelName(2)), "per-pose-tour");
    CHECK_EQ(model.StepCount(0), static_cast<std::size_t>(FibonacciOrbitModel::kPoseCount));
    CHECK_EQ(model.StepCount(1),
             static_cast<std::size_t>(FibonacciOrbitModel::kRelaxSteps) + 1);
    CHECK_EQ(model.StepCount(2), static_cast<std::size_t>(FibonacciOrbitModel::kPoseCount));
    CHECK(model.Rewindable());
    // The shell feature this example must NOT fake.
    CHECK(!FibonacciOrbitModel::MultiDistanceShellsAvailable());
}

void TestRealSamplingNumbers(FibonacciOrbitModel& model) {
    model.Apply(1, static_cast<std::size_t>(FibonacciOrbitModel::kRelaxSteps));
    std::printf("  radius R            %.6f\n", static_cast<double>(model.Radius()));
    std::printf("  raw min spacing     %.6f deg\n", model.RawMinSpacingDeg());
    std::printf("  raw mean spacing    %.6f deg\n", model.RawMeanSpacingDeg());
    std::printf("  relaxed min spacing %.6f deg\n", model.RelaxedMinSpacingDeg());
    std::printf("  relaxed mean spacing %.6f deg\n", model.RelaxedMeanSpacingDeg());
    std::printf("  effective relax seed %llu\n",
                static_cast<unsigned long long>(model.RelaxSeed()));

    CHECK(model.Ready());
    CHECK(model.Prepared());
    CHECK(model.DeterministicReplay());
    CHECK_EQ(model.PoseCount(), static_cast<std::size_t>(FibonacciOrbitModel::kPoseCount));
    CHECK(model.Radius() > 0.0f);

    // Every relaxed pose is on the sphere, | ||p-c|| - R | < 1e-5 R.
    const double tolerance = 1e-5 * static_cast<double>(model.Radius());
    const Vector3 center = model.Center();
    for (const OrbitPose& pose : model.RelaxedPoses()) {
        const double dx = static_cast<double>(pose.position.x - center.x);
        const double dy = static_cast<double>(pose.position.y - center.y);
        const double dz = static_cast<double>(pose.position.z - center.z);
        CHECK_NEAR(std::sqrt(dx * dx + dy * dy + dz * dz), static_cast<double>(model.Radius()),
                   tolerance);
        CHECK(pose.elevationDeg >= FibonacciOrbitModel::kElevMinDeg - 1e-3f);
        CHECK(pose.elevationDeg <= FibonacciOrbitModel::kElevMaxDeg + 1e-3f);
    }

    // Relaxation must not reduce the minimum nearest-neighbour spacing.
    CHECK(model.RelaxedMinSpacingDeg() >= model.RawMinSpacingDeg() - 1e-9);
    CHECK(model.RelaxedMeanSpacingDeg() > 0.0);

    // The per-iteration history is one real measurement per relaxation step.
    CHECK_EQ(model.IterationMinSpacing().size(),
             static_cast<std::size_t>(FibonacciOrbitModel::kRelaxSteps) + 1);
    CHECK_NEAR(model.IterationMinSpacing().front(), model.RawMinSpacingDeg(), 1e-9);
    CHECK_NEAR(model.IterationMinSpacing().back(), model.RelaxedMinSpacingDeg(), 1e-9);
}

// The level-1 view draws pose i's path through iterations 0..k. That is only
// truthful if pose i is the same pose at every iteration, so check it: at every
// iteration, pose i's nearest pose in the previous iteration is pose i itself.
void TestRelaxPathCorrespondence(FibonacciOrbitModel& model) {
    const std::size_t steps = static_cast<std::size_t>(FibonacciOrbitModel::kRelaxSteps);
    const auto distance = [](const OrbitPose& a, const OrbitPose& b) {
        const double dx = static_cast<double>(a.position.x - b.position.x);
        const double dy = static_cast<double>(a.position.y - b.position.y);
        const double dz = static_cast<double>(a.position.z - b.position.z);
        return std::sqrt(dx * dx + dy * dy + dz * dz);
    };

    // The ends of the history are the raw and the final relaxed sets.
    CHECK_EQ(model.IterationPoses(0).size(), model.RawPoses().size());
    CHECK_EQ(model.IterationPoses(steps).size(), model.RelaxedPoses().size());
    CHECK(model.IterationPoses(steps + 1).empty());
    for (std::size_t i = 0; i < model.RawPoses().size(); ++i) {
        CHECK(distance(model.IterationPoses(0)[i], model.RawPoses()[i]) == 0.0);
        CHECK(distance(model.IterationPoses(steps)[i], model.RelaxedPoses()[i]) == 0.0);
    }

    std::size_t mismatches = 0;
    for (std::size_t k = 1; k <= steps; ++k) {
        const auto from = model.IterationPoses(k - 1);
        const auto to = model.IterationPoses(k);
        CHECK_EQ(from.size(), to.size());
        for (std::size_t i = 0; i < to.size(); ++i) {
            std::size_t nearest = 0;
            for (std::size_t j = 1; j < from.size(); ++j) {
                if (distance(to[i], from[j]) < distance(to[i], from[nearest])) nearest = j;
            }
            if (nearest != i) ++mismatches;
        }
    }
    CHECK_EQ(mismatches, std::size_t{ 0 });

    // Why the view draws the whole path: the last iteration's step is tiny
    // next to the total drift from the seed.
    model.Apply(FibonacciOrbitModel::kLevelPerRelaxIteration, steps);
    const double radius = static_cast<double>(model.Radius());
    const double lastStep = model.CurrentMaxDisplacement() / radius;
    const double drift = model.CurrentMaxDriftFromRaw() / radius;
    std::printf("  relax path: last-iteration max step %.6f R, max drift from raw %.6f R\n",
                lastStep, drift);
    CHECK(drift > lastStep);
    model.Apply(FibonacciOrbitModel::kLevelPerRelaxIteration, 0);
    CHECK(model.CurrentMaxDriftFromRaw() == 0.0);
    model.Apply(FibonacciOrbitModel::kLevelPerPose, 5);
    CHECK(model.CurrentMaxDriftFromRaw() == 0.0);
}

void TestEveryStepIsGreen(FibonacciOrbitModel& model) {
    InvariantRegistry invariants;
    model.RegisterInvariants(invariants);
    CHECK(invariants.Count() > 0);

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

void TestSnapshotDeterminism(FibonacciOrbitModel& model) {
    for (std::uint32_t level = 0; level < model.LevelCount(); ++level) {
        const std::size_t steps = model.StepCount(level);
        for (std::size_t k = 0; k < steps; k += (steps / 8) + 1) {
            model.Apply(level, k);
            std::ostringstream first;
            model.WriteSnapshotJson(first);
            model.Apply(level, k);
            std::ostringstream second;
            model.WriteSnapshotJson(second);
            CHECK_STR_EQ(first.str(), second.str());
        }
    }
}

void TestDeterministicReplayAcrossInstances() {
    FibonacciOrbitModel a;
    FibonacciOrbitModel b;
    CHECK(Prepare(a, 1337));
    CHECK(Prepare(b, 1337));
    a.Apply(1, static_cast<std::size_t>(FibonacciOrbitModel::kRelaxSteps));
    b.Apply(1, static_cast<std::size_t>(FibonacciOrbitModel::kRelaxSteps));

    CHECK_EQ(a.RelaxedPoses().size(), b.RelaxedPoses().size());
    for (std::size_t i = 0; i < a.RelaxedPoses().size(); ++i) {
        CHECK(SamePosition(a.RelaxedPoses()[i].position, b.RelaxedPoses()[i].position));
    }

    // A different seed must actually change the relaxed lattice.
    FibonacciOrbitModel c;
    CHECK(Prepare(c, 424242));
    c.Apply(1, static_cast<std::size_t>(FibonacciOrbitModel::kRelaxSteps));
    bool differs = false;
    for (std::size_t i = 0; i < c.RelaxedPoses().size(); ++i) {
        if (!SamePosition(a.RelaxedPoses()[i].position, c.RelaxedPoses()[i].position)) {
            differs = true;
            break;
        }
    }
    CHECK(differs);
}

/// HTP row U: `e02_tour_order_and_timing`.
///
/// The tour visits poses 0..N-1 in order, and at a 500 ms delay 10 s of
/// simulated time advances exactly 20 poses.
void TestTourOrderAndTiming(FibonacciOrbitModel& model) {
    const std::uint32_t tourLevel = FibonacciOrbitModel::kLevelPerPoseTour;
    const std::size_t poseCount = model.StepCount(tourLevel);

    StepPlayer player(model);
    player.SetDelayMs(500.0);
    player.SetLevel(tourLevel);
    player.Restart();

    CHECK_EQ(player.StepIndex(), std::size_t{ 0 });
    CHECK_EQ(model.TourIndex(), std::size_t{ 0 });
    CHECK(SamePosition(model.TourCamera().position, model.RelaxedPoses()[0].position));

    // Twenty 500 ms ticks == 10,000 ms of simulated time == 20 poses.
    std::size_t advances = 0;
    for (int tick = 0; tick < 20; ++tick) {
        advances += player.Tick(500.0);
        CHECK_EQ(model.TourIndex(), player.StepIndex());
        CHECK(SamePosition(model.TourCamera().position,
                           model.RelaxedPoses()[player.StepIndex()].position));
    }
    CHECK_EQ(advances, std::size_t{ 20 });
    CHECK_EQ(player.StepIndex(), std::size_t{ 20 });
    CHECK_EQ(model.TourIndex(), std::size_t{ 20 });

    // The same statement in one tick: 10 s at 500 ms is 20 poses, not 19 or 21.
    StepPlayer whole(model);
    whole.SetDelayMs(500.0);
    whole.SetLevel(tourLevel);
    whole.Restart();
    const std::size_t oneShot = whole.Tick(10000.0);
    CHECK_EQ(oneShot, std::size_t{ 20 });
    CHECK_EQ(whole.StepIndex(), std::size_t{ 20 });

    // ... and the whole tour ends at the last pose, in order.
    StepPlayer full(model);
    full.SetDelayMs(0.0);
    full.SetLevel(tourLevel);
    full.Restart();
    std::size_t visited = 1;
    while (!full.Finished()) {
        const std::size_t before = full.StepIndex();
        full.StepForward();
        if (full.StepIndex() != before + 1) break;
        CHECK_EQ(model.TourIndex(), full.StepIndex());
        ++visited;
    }
    CHECK_EQ(visited, poseCount);
    CHECK_EQ(full.StepIndex(), poseCount - 1);
}

void TestVerifyCliContract() {
    MeshLoadResult bunny = nosp::render::LoadBunnyMesh();
    if (!bunny.ok) {
        std::fprintf(stderr, "FAIL: canonical bunny missing for the --verify contract check\n");
        ++g_failures;
        return;
    }
    FibonacciOrbitModel model;
    const std::string path = bunny.path;
    CHECK(model.SetMesh(std::move(bunny.mesh), path));

    NullView view;
    ExampleShellConfig config{};
    config.title = "E02 Fibonacci Orbit";
    config.exampleId = "e02_fibonacci_orbit";
    char arg0[] = "nosp_ex_fibonacci_orbit";
    char arg1[] = "--verify-all-levels";
    char* argv[] = { arg0, arg1 };
    std::ostringstream out;
    std::ostringstream err;
    const int rc = ExampleShell::RunWithStreams(2, argv, model, view, config, &model, out, err);
    CHECK_EQ(rc, ExampleShell::kExitOk);
    CHECK(out.str().find("VERIFY OK") != std::string::npos);
    // Pinned P/F/A counts (plan §3.3): the tour invariant is n/a on every
    // non-tour step -- 179 steps minus the 64 tour steps = 115 -- and everything
    // else evaluates green.
    CHECK(out.str().find("179 steps, 1074 checks: 959 pass, 0 red, 115 n/a") !=
          std::string::npos);
    if (rc != ExampleShell::kExitOk) {
        std::fprintf(stderr, "verify stdout:\n%s\nverify stderr:\n%s\n", out.str().c_str(),
                     err.str().c_str());
    }
}

} // namespace

int main() {
    MeshLoadResult bunny = nosp::render::LoadBunnyMesh();
    if (!bunny.ok) {
        std::fprintf(stderr,
                     "FAIL: the canonical bunny is missing, so E02 has no orbit bounds "
                     "(run scripts/setup_dependencies.ps1)\n");
        return 1;
    }

    std::printf("fibonacci_orbit_model: orbit sampling over the canonical bunny\n");
    FibonacciOrbitModel model;
    const std::string path = bunny.path;
    model.SetSeed(1337);
    CHECK(model.SetMesh(std::move(bunny.mesh), path));

    TestLevels(model);
    TestRealSamplingNumbers(model);
    TestRelaxPathCorrespondence(model);
    TestEveryStepIsGreen(model);
    TestSnapshotDeterminism(model);
    TestTourOrderAndTiming(model);
    TestDeterministicReplayAcrossInstances();
    TestVerifyCliContract();

    std::printf("fibonacci_orbit_model: %d checks, %d failures\n", g_checks, g_failures);
    return (g_failures == 0) ? 0 : 1;
}

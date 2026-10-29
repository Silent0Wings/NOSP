// Tests for nosp::benchmark::ComparisonHarness (todo comparison-harness).
//
// Headless: no window, no GPU. Scene is ~500 seeded boxes; views are 24 orbit
// cameras from OrbitRig. No wall-clock value is asserted (lint
// no_wallclock_budget_lint); timing is checked only by sample COUNT.

#include "nosp/benchmark/ComparisonHarness.hpp"

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/spatial/SpatialIndex.hpp"

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <memory>
#include <numeric>
#include <random>
#include <span>
#include <stdexcept>
#include <vector>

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

using nosp::benchmark::AffinityStatus;
using nosp::benchmark::BackendFactory;
using nosp::benchmark::HarnessConfig;
using nosp::benchmark::HarnessReport;
using nosp::benchmark::ParityFailure;
using nosp::benchmark::RegisterDefaultBackends;
using nosp::benchmark::RunComparison;
using nosp::benchmark::ShuffledBackendOrder;
using nosp::spatial::BruteForceIndex;
using nosp::spatial::Frustum;
using nosp::spatial::SpatialIndex;

constexpr std::size_t kObjects = 500;
constexpr std::size_t kViews = 24;

std::vector<BoundingBox> MakeScene() {
    std::mt19937 rng(0xC0FFEEu);
    std::uniform_real_distribution<float> centre(-10.0f, 10.0f);
    std::uniform_real_distribution<float> half(0.05f, 0.6f);
    std::vector<BoundingBox> boxes;
    boxes.reserve(kObjects);
    for (std::size_t i = 0; i < kObjects; ++i) {
        const Vector3 c{ centre(rng), centre(rng), centre(rng) };
        const Vector3 h{ half(rng), half(rng), half(rng) };
        boxes.push_back(BoundingBox{ Vector3{ c.x - h.x, c.y - h.y, c.z - h.z },
                                     Vector3{ c.x + h.x, c.y + h.y, c.z + h.z } });
    }
    return boxes;
}

BoundingBox UnionBounds(std::span<const BoundingBox> boxes) {
    BoundingBox out = boxes.front();
    for (const BoundingBox& box : boxes) {
        out.min.x = std::min(out.min.x, box.min.x);
        out.min.y = std::min(out.min.y, box.min.y);
        out.min.z = std::min(out.min.z, box.min.z);
        out.max.x = std::max(out.max.x, box.max.x);
        out.max.y = std::max(out.max.y, box.max.y);
        out.max.z = std::max(out.max.z, box.max.z);
    }
    return out;
}

std::vector<Camera3D> MakeViews(const BoundingBox& bounds) {
    nosp::camera::OrbitParams params{};
    params.count = static_cast<int>(kViews);
    params.fovyDeg = 45.0f;
    params.fitMargin = 1.25f;
    params.elevMinDeg = -70.0f;
    params.elevMaxDeg = 70.0f;
    // Half the auto-fit radius: the cameras sit outside the scene's bounding
    // sphere, but close enough that a strict part of the scene is visible.
    params.radius = 0.5f * nosp::camera::OrbitRig::AutoRadius(bounds, params.fovyDeg, params.fitMargin);
    const std::vector<nosp::camera::OrbitPose> poses = nosp::camera::OrbitRig::Generate(bounds, params);
    std::vector<Camera3D> views;
    views.reserve(poses.size());
    for (const nosp::camera::OrbitPose& pose : poses) views.push_back(pose.camera);
    return views;
}

/// Oracle visible sets per view, computed with the same frusta the harness uses.
std::vector<std::vector<std::size_t>> OracleIds(const HarnessConfig& config,
                                                std::span<const BoundingBox> scene,
                                                std::span<const Camera3D> views) {
    BruteForceIndex oracle;
    oracle.Build(scene);
    std::vector<std::vector<std::size_t>> ids(views.size());
    for (std::size_t v = 0; v < views.size(); ++v) {
        const Frustum frustum = nosp::render::MakeFrustumFromCamera(
            views[v], config.aspect, config.nearDist, config.farDist);
        oracle.QuerySorted(frustum, ids[v]);
    }
    return ids;
}

std::size_t CountNonEmpty(const std::vector<std::vector<std::size_t>>& ids) {
    return static_cast<std::size_t>(std::count_if(
        ids.begin(), ids.end(), [](const std::vector<std::size_t>& v) { return !v.empty(); }));
}

BackendFactory BruteForceFactory() {
    return BackendFactory{ "BruteForce", [] () -> std::unique_ptr<SpatialIndex> {
                               return std::make_unique<BruteForceIndex>();
                           } };
}

/// Broken backend: returns the exact oracle set minus its smallest id.
class DropSmallestIndex final : public SpatialIndex {
public:
    void Build(std::span<const BoundingBox> objects) override { inner_.Build(objects); }
    void Update(std::size_t id, const BoundingBox& bounds) override { inner_.Update(id, bounds); }
    void Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const override {
        inner_.Query(frustum, visibleOutput);
        if (visibleOutput.empty()) return;
        visibleOutput.erase(std::min_element(visibleOutput.begin(), visibleOutput.end()));
    }
    [[nodiscard]] std::size_t MemoryUsage() const override { return inner_.MemoryUsage(); }
    [[nodiscard]] const char* Name() const noexcept override { return "TestDropSmallest"; }

private:
    BruteForceIndex inner_;
};

BackendFactory DropSmallestFactory() {
    return BackendFactory{ "TestDropSmallest", [] () -> std::unique_ptr<SpatialIndex> {
                              return std::make_unique<DropSmallestIndex>();
                          } };
}

/// Counts every Query() call it receives (warm-up and timed alike).
std::size_t g_countedQueries = 0;

class CountingIndex final : public SpatialIndex {
public:
    void Build(std::span<const BoundingBox> objects) override { inner_.Build(objects); }
    void Update(std::size_t id, const BoundingBox& bounds) override { inner_.Update(id, bounds); }
    void Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const override {
        ++g_countedQueries;
        inner_.Query(frustum, visibleOutput);
    }
    [[nodiscard]] std::size_t MemoryUsage() const override { return inner_.MemoryUsage(); }
    [[nodiscard]] const char* Name() const noexcept override { return "TestCounting"; }

private:
    BruteForceIndex inner_;
};

BackendFactory CountingFactory() {
    return BackendFactory{ "TestCounting", [] () -> std::unique_ptr<SpatialIndex> {
                              return std::make_unique<CountingIndex>();
                          } };
}

/// Update() is accepted but ignored: Query keeps answering for the scene it was
/// built with, so the post-update re-check must catch it.
class IgnoreUpdatesIndex final : public SpatialIndex {
public:
    void Build(std::span<const BoundingBox> objects) override { inner_.Build(objects); }
    void Update(std::size_t /*id*/, const BoundingBox& /*bounds*/) override {}
    void Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const override {
        inner_.Query(frustum, visibleOutput);
    }
    [[nodiscard]] std::size_t MemoryUsage() const override { return inner_.MemoryUsage(); }
    [[nodiscard]] const char* Name() const noexcept override { return "TestIgnoreUpdates"; }

private:
    BruteForceIndex inner_;
};

/// Update() is not supported: it throws, and the harness must record that.
class RejectsUpdatesIndex final : public SpatialIndex {
public:
    void Build(std::span<const BoundingBox> objects) override { inner_.Build(objects); }
    void Update(std::size_t /*id*/, const BoundingBox& /*bounds*/) override {
        throw std::logic_error("TestRejectsUpdates: Update not supported");
    }
    void Query(const Frustum& frustum, std::vector<std::size_t>& visibleOutput) const override {
        inner_.Query(frustum, visibleOutput);
    }
    [[nodiscard]] std::size_t MemoryUsage() const override { return inner_.MemoryUsage(); }
    [[nodiscard]] const char* Name() const noexcept override { return "TestRejectsUpdates"; }

private:
    BruteForceIndex inner_;
};

template <class Index>
BackendFactory FactoryOf(const char* name) {
    return BackendFactory{ name, [] () -> std::unique_ptr<SpatialIndex> {
                              return std::make_unique<Index>();
                          } };
}

// --- Tests -------------------------------------------------------------------

void TestDefaultBackendsHaveZeroParityFailures(const std::vector<BoundingBox>& scene,
                                               const std::vector<Camera3D>& views) {
    HarnessConfig config{};
    config.warmupFrames = 2;
    config.repetitions = 2;
    config.shuffleSeed = 77u;

    const std::vector<BackendFactory> factories = RegisterDefaultBackends();
    CHECK(factories.size() == 9);

    const HarnessReport report = RunComparison(config, factories, scene, views);
    CHECK(report.parityPassed);
    CHECK(report.parityFailureCount == 0);
    CHECK(report.parityFailures.empty());
    CHECK(report.backends.size() == factories.size());
    for (const auto& backend : report.backends) {
        CHECK(backend.parityPassed);
        CHECK(backend.parityMismatches == 0);
    }

    // Non-vacuous: the oracle sees something, and at least one view sees a strict subset.
    const std::vector<std::vector<std::size_t>> oracle = OracleIds(config, scene, views);
    CHECK(CountNonEmpty(oracle) > 0);
    bool strictSubset = false;
    for (const auto& ids : oracle) {
        if (!ids.empty() && ids.size() < scene.size()) strictSubset = true;
    }
    CHECK(strictSubset);
    CHECK(report.nonEmptyViewpoints + report.emptyViewpoints == views.size());
}

void TestReportMatchesOracleVisibleCounts(const std::vector<BoundingBox>& scene,
                                          const std::vector<Camera3D>& views) {
    HarnessConfig config{};
    config.warmupFrames = 1;
    config.repetitions = 2;
    config.shuffleSeed = 9u;

    const std::vector<BackendFactory> factories = RegisterDefaultBackends();
    const HarnessReport report = RunComparison(config, factories, scene, views);

    const std::vector<std::vector<std::size_t>> oracle = OracleIds(config, scene, views);
    std::size_t oracleTotal = 0;
    for (const auto& ids : oracle) oracleTotal += ids.size();
    oracleTotal *= config.repetitions;

    CHECK(report.objectCount == scene.size());
    CHECK(report.viewpointCount == views.size());
    CHECK(report.backendCount == factories.size());
    CHECK(report.repetitions == config.repetitions);
    CHECK(report.repetitionOrders.size() == config.repetitions);

    std::size_t oracleEntries = 0;
    for (const auto& backend : report.backends) {
        if (backend.isOracle) ++oracleEntries;
        CHECK(backend.totalVisible == oracleTotal);
        const std::size_t samples = backend.queryTimesUs.size();
        CHECK(samples == views.size() * config.repetitions);
        CHECK(backend.memoryUsageBytes > 0);
    }
    // Exactly the BruteForce factory is flagged as the oracle entry.
    CHECK(oracleEntries == 1);
}

void TestShuffleIsDeterministic(const std::vector<BoundingBox>& scene,
                                const std::vector<Camera3D>& views) {
    constexpr std::size_t kBackends = 9;
    for (std::size_t rep = 0; rep < 4; ++rep) {
        const std::vector<std::size_t> first = ShuffledBackendOrder(kBackends, 77u, rep);
        const std::vector<std::size_t> second = ShuffledBackendOrder(kBackends, 77u, rep);
        CHECK(first == second);

        std::vector<std::size_t> sorted = first;
        std::sort(sorted.begin(), sorted.end());
        std::vector<std::size_t> identity(kBackends);
        std::iota(identity.begin(), identity.end(), std::size_t{ 0 });
        CHECK(sorted == identity);
    }
    CHECK(ShuffledBackendOrder(kBackends, 77u, 0) != ShuffledBackendOrder(kBackends, 77u, 1));

    HarnessConfig config{};
    config.warmupFrames = 0;
    config.repetitions = 3;
    config.shuffleSeed = 1234u;
    const std::vector<BackendFactory> factories = RegisterDefaultBackends();
    const HarnessReport a = RunComparison(config, factories, scene, views);
    const HarnessReport b = RunComparison(config, factories, scene, views);
    CHECK(a.repetitionOrders == b.repetitionOrders);
    CHECK(a.parityFailureCount == b.parityFailureCount);
    for (std::size_t i = 0; i < a.backends.size() && i < b.backends.size(); ++i) {
        CHECK(a.backends[i].totalVisible == b.backends[i].totalVisible);
    }
}

void TestBrokenBackendYieldsParityRecords(const std::vector<BoundingBox>& scene,
                                          const std::vector<Camera3D>& views) {
    HarnessConfig config{};
    config.warmupFrames = 2;
    config.repetitions = 2;
    config.shuffleSeed = 5u;

    const std::vector<BackendFactory> factories = { BruteForceFactory(), DropSmallestFactory() };
    const HarnessReport report = RunComparison(config, factories, scene, views);
    const std::vector<std::vector<std::size_t>> oracle = OracleIds(config, scene, views);

    const std::size_t nonEmpty = CountNonEmpty(oracle);
    const std::size_t expectedFailures = nonEmpty * config.repetitions;

    CHECK(!report.parityPassed);
    CHECK(report.backends.size() == 2);
    CHECK(report.backends[0].parityMismatches == 0);
    CHECK(report.backends[1].parityMismatches == expectedFailures);
    CHECK(report.parityFailureCount == expectedFailures);
    CHECK(report.parityFailures.size() ==
          std::min<std::size_t>(expectedFailures, config.maxParityFailures));

    for (const ParityFailure& failure : report.parityFailures) {
        CHECK(failure.backend == "TestDropSmallest");
        CHECK(failure.repetition < config.repetitions);
        CHECK(failure.viewIndex < views.size());
        CHECK(failure.onlyInBackend.empty());
        CHECK(failure.onlyInOracle.size() == 1);
        CHECK(!oracle[failure.viewIndex].empty());
        CHECK(failure.onlyInOracle.size() == 1 &&
              failure.onlyInOracle[0] == oracle[failure.viewIndex].front());
        // The failure carries the camera of the frame that failed.
        const Camera3D& camera = views[failure.viewIndex];
        CHECK(failure.position.x == camera.position.x);
        CHECK(failure.position.y == camera.position.y);
        CHECK(failure.position.z == camera.position.z);
        CHECK(failure.target.x == camera.target.x);
        CHECK(failure.target.y == camera.target.y);
        CHECK(failure.target.z == camera.target.z);
    }

    // The storage cap limits records but never the count.
    config.maxParityFailures = 3;
    const HarnessReport capped = RunComparison(config, factories, scene, views);
    CHECK(capped.parityFailures.size() == 3);
    CHECK(capped.parityFailureCount == expectedFailures);
}

void TestWarmupFramesAreNotTimed(const std::vector<BoundingBox>& scene,
                                 const std::vector<Camera3D>& views) {
    HarnessConfig config{};
    config.warmupFrames = 5;
    config.repetitions = 3;
    config.shuffleSeed = 3u;

    const std::vector<BackendFactory> factories = { CountingFactory() };
    g_countedQueries = 0;
    const HarnessReport report = RunComparison(config, factories, scene, views);

    CHECK(report.backends.size() == 1);
    const std::size_t samples = report.backends[0].queryTimesUs.size();
    CHECK(samples == views.size() * config.repetitions);
    // Warm-up ran (and was not sampled): total Query calls include the warm-up frames.
    CHECK(g_countedQueries == (config.warmupFrames + views.size()) * config.repetitions);
    CHECK(report.backends[0].parityPassed);
}

void TestAffinityReporting(const std::vector<BoundingBox>& scene,
                           const std::vector<Camera3D>& views) {
    HarnessConfig config{};
    config.warmupFrames = 0;
    config.repetitions = 1;

    const std::vector<BackendFactory> factories = { BruteForceFactory() };
    const HarnessReport plain = RunComparison(config, factories, scene, views);
    CHECK(plain.affinityStatus == AffinityStatus::NotRequested);

    config.pinThread = true;
    config.pinCpu = 0;
    const HarnessReport pinned = RunComparison(config, factories, scene, views);
    CHECK(pinned.affinityStatus != AffinityStatus::NotRequested);
    CHECK(pinned.parityPassed);
}

constexpr std::size_t kUpdates = 20;

void TestUpdatesKeepDefaultBackendsInParity(const std::vector<BoundingBox>& scene,
                                            const std::vector<Camera3D>& views) {
    HarnessConfig config{};
    config.warmupFrames = 1;
    config.repetitions = 3;
    config.shuffleSeed = 11u;
    config.updateCount = kUpdates;
    config.updateSeed = 0xBEEFu;

    const std::vector<BackendFactory> factories = RegisterDefaultBackends();
    const HarnessReport report = RunComparison(config, factories, scene, views);

    CHECK(report.updateCount == kUpdates * config.repetitions);
    CHECK(report.parityPassed);
    CHECK(report.parityFailureCount == 0);
    CHECK(report.backends.size() == factories.size());
    for (const auto& backend : report.backends) {
        CHECK(backend.updateSupported);
        CHECK(backend.updateCalls == kUpdates * config.repetitions);
        CHECK(backend.parityMismatches == 0);
        CHECK(backend.postUpdateParityMismatches == 0);
        CHECK(backend.queryTimesUs.size() == views.size() * config.repetitions);
    }

    // The moves changed the scene: an update-free run ends on a different checksum.
    HarnessConfig untouchedConfig = config;
    untouchedConfig.updateCount = 0;
    const HarnessReport untouched = RunComparison(untouchedConfig, factories, scene, views);
    CHECK(untouched.updateCount == 0);
    CHECK(untouched.sceneChecksum != report.sceneChecksum);
    for (const auto& backend : untouched.backends) {
        CHECK(backend.updateCalls == 0);
        CHECK(backend.updateSupported);
    }
}

void TestIgnoredUpdatesFailParityAfterFirstUpdate(const std::vector<BoundingBox>& scene,
                                                  const std::vector<Camera3D>& views) {
    HarnessConfig config{};
    config.warmupFrames = 0;
    config.repetitions = 1;
    config.shuffleSeed = 4u;
    config.updateCount = kUpdates;

    const std::vector<BackendFactory> factories = {
        BruteForceFactory(),
        FactoryOf<IgnoreUpdatesIndex>("TestIgnoreUpdates"),
    };
    const HarnessReport report = RunComparison(config, factories, scene, views);

    CHECK(report.backends.size() == 2);
    CHECK(report.backends[0].parityMismatches == 0);
    CHECK(report.backends[0].postUpdateParityMismatches == 0);

    // With one repetition, the query pass runs before any update, so every
    // mismatch the stale backend gets is a post-update one.
    const auto& stale = report.backends[1];
    CHECK(stale.postUpdateParityMismatches > 0);
    CHECK(stale.parityMismatches == stale.postUpdateParityMismatches);
    CHECK(!report.parityPassed);
    CHECK(report.parityFailureCount == stale.parityMismatches);
    CHECK(!report.parityFailures.empty());
    for (const ParityFailure& failure : report.parityFailures) {
        CHECK(failure.backend == "TestIgnoreUpdates");
        CHECK(failure.afterUpdate);
    }
}

void TestRejectedUpdatesAreRecorded(const std::vector<BoundingBox>& scene,
                                    const std::vector<Camera3D>& views) {
    HarnessConfig config{};
    config.warmupFrames = 0;
    config.repetitions = 2;
    config.shuffleSeed = 6u;
    config.updateCount = 5;

    const std::vector<BackendFactory> factories = {
        BruteForceFactory(),
        FactoryOf<RejectsUpdatesIndex>("TestRejectsUpdates"),
    };
    const HarnessReport report = RunComparison(config, factories, scene, views);

    CHECK(report.backends.size() == 2);
    CHECK(report.backends[0].updateSupported);
    CHECK(report.backends[0].updateCalls == 5 * 2);
    CHECK(report.backends[0].parityPassed);
    CHECK(!report.backends[1].updateSupported);
    CHECK(report.backends[1].updateCalls == 0);
    // No post-update re-check runs for a backend whose Update was rejected.
    CHECK(report.backends[1].postUpdateParityMismatches == 0);
}

void TestUpdateSequenceIsDeterministic(const std::vector<BoundingBox>& scene,
                                       const std::vector<Camera3D>& views) {
    HarnessConfig config{};
    config.warmupFrames = 0;
    config.repetitions = 3;
    config.shuffleSeed = 1234u;
    config.updateCount = kUpdates;
    config.updateSeed = 0xBEEFu;

    const std::vector<BackendFactory> factories = RegisterDefaultBackends();
    const HarnessReport a = RunComparison(config, factories, scene, views);
    const HarnessReport b = RunComparison(config, factories, scene, views);
    CHECK(a.sceneChecksum == b.sceneChecksum);
    CHECK(a.repetitionOrders == b.repetitionOrders);
    CHECK(a.parityFailureCount == b.parityFailureCount);
    CHECK(a.backends.size() == b.backends.size());
    for (std::size_t i = 0; i < a.backends.size() && i < b.backends.size(); ++i) {
        CHECK(a.backends[i].parityMismatches == b.backends[i].parityMismatches);
        CHECK(a.backends[i].postUpdateParityMismatches == b.backends[i].postUpdateParityMismatches);
        CHECK(a.backends[i].updateCalls == b.backends[i].updateCalls);
        CHECK(a.backends[i].totalVisible == b.backends[i].totalVisible);
    }

    // A different update seed moves different boxes.
    HarnessConfig other = config;
    other.updateSeed = 0x1234u;
    const HarnessReport c = RunComparison(other, factories, scene, views);
    CHECK(c.sceneChecksum != a.sceneChecksum);
}

} // namespace

int main() {
    const std::vector<BoundingBox> scene = MakeScene();
    const std::vector<Camera3D> views = MakeViews(UnionBounds(scene));
    CHECK(scene.size() == kObjects);
    CHECK(views.size() == kViews);

    TestDefaultBackendsHaveZeroParityFailures(scene, views);
    TestReportMatchesOracleVisibleCounts(scene, views);
    TestShuffleIsDeterministic(scene, views);
    TestBrokenBackendYieldsParityRecords(scene, views);
    TestWarmupFramesAreNotTimed(scene, views);
    TestAffinityReporting(scene, views);
    TestUpdatesKeepDefaultBackendsInParity(scene, views);
    TestIgnoredUpdatesFailParityAfterFirstUpdate(scene, views);
    TestRejectedUpdatesAreRecorded(scene, views);
    TestUpdateSequenceIsDeterministic(scene, views);

    if (g_failures == 0) {
        std::printf("comparison_harness: %d checks passed\n", g_checks);
        return 0;
    }
    std::fprintf(stderr, "comparison_harness: %d of %d checks FAILED\n", g_failures, g_checks);
    return 1;
}

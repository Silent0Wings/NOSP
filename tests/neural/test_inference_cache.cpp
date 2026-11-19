#include "nosp/neural/InferenceCache.hpp"
#include "nosp/neural/DynamicPartitionController.hpp" // SplitPredictor (abstract; no link dependency)
#include "nosp/neural/PredictionCache.hpp"
#include "../NoAllocTestHarness.hpp"

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <span>
#include <vector>

using nosp::SpatialSplit;
using nosp::neural::InferenceCache;
using nosp::neural::LookupStatus;
using nosp::neural::NoOpInferenceCache;
using nosp::neural::PopulatedInferenceCache;
using nosp::neural::PopulateReport;
using nosp::neural::PoseFeatureEncoder;
using nosp::neural::PredictionCache;
using nosp::neural::PredictionCacheAdapter;
using nosp::neural::QuantizationConfig;
using nosp::neural::SplitPrediction;
using nosp::neural::SplitPredictor;

namespace {

int g_failures = 0;
int g_checks = 0;
volatile int g_sink = 0;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

#define CHECK_NEAR(a, b, eps)                                                        \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (std::fabs((a) - (b)) > (eps)) {                                          \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: |%f - %f| > %f\n",                      \
                         __FILE__, __LINE__, static_cast<double>(a),                 \
                         static_cast<double>(b), static_cast<double>(eps));          \
        }                                                                            \
    } while (0)

Camera3D MakePose(float x, float y, float z) {
    return Camera3D{ Vector3{ x, y, z }, Vector3{ 0.0f, 0.0f, 0.0f },
                     Vector3{ 0.0f, 1.0f, 0.0f }, 45.0f, CAMERA_PERSPECTIVE };
}

// Predictor that returns a fixed split and counts calls.
class FixedPredictor final : public SplitPredictor {
public:
    bool Predict(std::span<const float> /*features*/, SplitPrediction& out) override {
        ++calls;
        out.valid = true;
        out.axis = axis;
        out.offset = offset;
        return true;
    }
    [[nodiscard]] const char* Name() const noexcept override { return "fixed-test"; }
    [[nodiscard]] bool Ready() const noexcept override { return ready; }

    int calls = 0;
    int axis = 1;
    float offset = 0.3f;
    bool ready = true;
};

// Encoder that writes the pose position into the first features; the rest zero.
bool EncodePosition(const Camera3D& pose, std::span<float> out) {
    for (float& f : out) f = 0.0f;
    if (out.size() >= 3) {
        out[0] = pose.position.x;
        out[1] = pose.position.y;
        out[2] = pose.position.z;
    }
    return true;
}

// Calls Lookup through a helper so the NOSP_EXPECT_NO_ALLOC macro sees no bare commas.
int ProbeLookup(InferenceCache& cache, const Camera3D& pose) {
    SpatialSplit out{};
    return static_cast<int>(cache.Lookup(pose, out));
}

void TestNoOpAlwaysMisses() {
    NoOpInferenceCache cache;
    FixedPredictor predictor;

    SpatialSplit out{};
    CHECK(cache.Lookup(MakePose(2.0f, 0.0f, 0.0f), out) == LookupStatus::Miss);
    CHECK(cache.Lookup(MakePose(0.0f, 2.0f, 0.0f), out) == LookupStatus::Miss);
    CHECK(cache.Lookup(MakePose(0.0f, 0.0f, 9.0f), out) == LookupStatus::Miss);

    CHECK(cache.GetTelemetry().lookups == 3);
    CHECK(cache.GetTelemetry().misses == 3);
    CHECK(cache.GetTelemetry().hits == 0);
    CHECK(cache.GetTelemetry().outOfBand == 0);
    CHECK(!cache.Bound());

    // The no-op store is never populated, so the predictor is never consulted.
    const PopulateReport report = cache.Populate(predictor, 7u, std::span<const Camera3D>{}, 12, EncodePosition);
    CHECK(!report.accepted);
    CHECK(predictor.calls == 0);
    CHECK(cache.Lookup(MakePose(2.0f, 0.0f, 0.0f), out) == LookupStatus::Miss);
}

void TestAdapterMatchesPredictionCache() {
    // Two identical PredictionCaches: one is wrapped by the adapter, the other
    // is queried directly as the reference.
    QuantizationConfig quant{};
    PredictionCache wrapped(quant);
    PredictionCache reference(quant);

    const Camera3D stored = MakePose(15.0f, 2.0f, 15.0f);
    const SpatialSplit storedSplit{ .axis = 2, .offset = 0.72f };
    wrapped.Insert(stored, storedSplit, 0.85f);
    reference.Insert(stored, storedSplit, 0.85f);

    PredictionCacheAdapter adapter(&wrapped, 42u);
    CHECK(adapter.Bound());

    const Camera3D poses[] = {
        stored,                              // exact -> hit
        MakePose(15.005f, 2.0f, 15.0f),     // sub-voxel perturbation -> hit
        MakePose(35.0f, 2.0f, 15.0f),       // far -> miss
    };
    for (const Camera3D& pose : poses) {
        SpatialSplit fromAdapter{};
        SpatialSplit fromReference{};
        float conf = 0.0f;
        const bool referenceHit = reference.Lookup(pose, fromReference, conf);
        const LookupStatus status = adapter.Lookup(pose, fromAdapter);
        CHECK(status == (referenceHit ? LookupStatus::Hit : LookupStatus::Miss));
        if (referenceHit) {
            CHECK(fromAdapter.axis == fromReference.axis);
            CHECK_NEAR(fromAdapter.offset, fromReference.offset, 1e-6f);
        }
    }

    CHECK(adapter.GetTelemetry().lookups == 3);
    CHECK(adapter.GetTelemetry().hits == 2);
    CHECK(adapter.GetTelemetry().misses == 1);
    CHECK(adapter.GetTelemetry().outOfBand == 0);
    // The wrapped cache's own counters track the same traffic.
    CHECK(wrapped.GetTelemetry().hits == reference.GetTelemetry().hits);
    CHECK(wrapped.GetTelemetry().misses == reference.GetTelemetry().misses);
}

void TestAdapterUnboundRefuses() {
    PredictionCache wrapped;
    wrapped.Insert(MakePose(1.0f, 0.0f, 0.0f), SpatialSplit{ .axis = 0, .offset = 0.5f }, 1.0f);
    const std::uint64_t lookupsBefore = wrapped.GetTelemetry().lookups;

    // Zero fingerprint is unbound.
    PredictionCacheAdapter noFingerprint(&wrapped, 0u);
    CHECK(!noFingerprint.Bound());
    SpatialSplit out{};
    CHECK(noFingerprint.Lookup(MakePose(1.0f, 0.0f, 0.0f), out) == LookupStatus::NotApplicable);
    CHECK(noFingerprint.GetTelemetry().notApplicable == 1);
    CHECK(noFingerprint.GetTelemetry().hits == 0);

    // No wrapped cache is unbound.
    PredictionCacheAdapter noCache(nullptr, 9u);
    CHECK(!noCache.Bound());
    CHECK(noCache.Lookup(MakePose(1.0f, 0.0f, 0.0f), out) == LookupStatus::NotApplicable);

    // Refused lookups never reached the wrapped cache.
    CHECK(wrapped.GetTelemetry().lookups == lookupsBefore);

    // Populate is refused on the adapter.
    FixedPredictor predictor;
    const PopulateReport report = noCache.Populate(predictor, 9u, std::span<const Camera3D>{}, 12, EncodePosition);
    CHECK(!report.accepted);
    CHECK(predictor.calls == 0);
}

void TestPopulatedHitMissAndOutOfBand() {
    PopulatedInferenceCache cache(QuantizationConfig{}, nosp::neural::BoundingSphere{});
    FixedPredictor predictor; // axis 1, offset 0.3

    // Populated poses sit at radius 2 and 4, so the band is [2, 4].
    const std::vector<Camera3D> poses = {
        MakePose(2.0f, 0.0f, 0.0f),
        MakePose(0.0f, 2.0f, 0.0f),
        MakePose(0.0f, 4.0f, 0.0f),
        MakePose(-4.0f, 0.0f, 0.0f),
    };
    const PopulateReport report = cache.Populate(predictor, 1234u, poses, 12, EncodePosition);
    CHECK(report.accepted);
    CHECK(report.stored == 4);
    CHECK(report.rejectedPredictions == 0);
    CHECK(predictor.calls == 4); // one Predict per pose
    CHECK(cache.Bound());
    CHECK(cache.ModelFingerprint() == 1234u);
    CHECK(cache.GetTelemetry().populated == 4);
    CHECK_NEAR(cache.MinRadius(), 2.0f, 1e-5f);
    CHECK_NEAR(cache.MaxRadius(), 4.0f, 1e-5f);

    SpatialSplit out{};
    // Populated pose inside the band -> hit with the predicted split.
    CHECK(cache.Lookup(MakePose(2.0f, 0.0f, 0.0f), out) == LookupStatus::Hit);
    CHECK(out.axis == 1);
    CHECK_NEAR(out.offset, 0.3f, 1e-6f);

    // Inside the band but never populated -> miss.
    CHECK(cache.Lookup(MakePose(0.0f, 0.0f, 3.0f), out) == LookupStatus::Miss);

    // Outside the band -> out-of-band, both above and below.
    CHECK(cache.Lookup(MakePose(0.0f, 0.0f, 10.0f), out) == LookupStatus::OutOfBand);
    CHECK(cache.Lookup(MakePose(0.5f, 0.0f, 0.0f), out) == LookupStatus::OutOfBand);

    const auto& t = cache.GetTelemetry();
    CHECK(t.lookups == 4);
    CHECK(t.hits == 1);
    CHECK(t.misses == 1);
    CHECK(t.outOfBand == 2);
    CHECK(t.notApplicable == 0);
    CHECK(t.lookups == t.hits + t.misses + t.outOfBand + t.notApplicable);

    // Hits never invoke the predictor: it was called only during Populate.
    CHECK(predictor.calls == 4);

    // Clear unbinds the store and resets telemetry.
    cache.Clear();
    CHECK(!cache.Bound());
    CHECK(cache.GetTelemetry().lookups == 0);
    CHECK(cache.Lookup(MakePose(2.0f, 0.0f, 0.0f), out) == LookupStatus::NotApplicable);
}

void TestClampedOffsetAndRejectedPredictions() {
    PopulatedInferenceCache cache(QuantizationConfig{}, nosp::neural::BoundingSphere{});

    // Offset 1.5 is clamped to kMaxOffset; the stored split must reflect that.
    FixedPredictor clampPredictor;
    clampPredictor.offset = 1.5f;
    const std::vector<Camera3D> poses = { MakePose(2.0f, 0.0f, 0.0f) };
    PopulateReport report = cache.Populate(clampPredictor, 5u, poses, 12, EncodePosition);
    CHECK(report.accepted);
    SpatialSplit out{};
    CHECK(cache.Lookup(MakePose(2.0f, 0.0f, 0.0f), out) == LookupStatus::Hit);
    CHECK_NEAR(out.offset, nosp::neural::DynamicPartitionController::Config::kMaxOffset, 1e-6f);

    // Axis outside [0,2] is rejected; with nothing stored the cache stays unbound.
    FixedPredictor badAxis;
    badAxis.axis = 5;
    report = cache.Populate(badAxis, 5u, poses, 12, EncodePosition);
    CHECK(!report.accepted);
    CHECK(report.rejectedPredictions == 1);
    CHECK(!cache.Bound());
    CHECK(cache.Lookup(MakePose(2.0f, 0.0f, 0.0f), out) == LookupStatus::NotApplicable);
}

void TestUnboundRefusal() {
    PopulatedInferenceCache cache;
    FixedPredictor predictor;
    SpatialSplit out{};

    // Fresh cache: no model, no populate -> NotApplicable, counted as such.
    CHECK(!cache.Bound());
    CHECK(cache.Lookup(MakePose(2.0f, 0.0f, 0.0f), out) == LookupStatus::NotApplicable);
    CHECK(cache.GetTelemetry().notApplicable == 1);
    CHECK(cache.GetTelemetry().hits == 0);
    CHECK(cache.GetTelemetry().misses == 0);
    CHECK(cache.GetTelemetry().outOfBand == 0);

    const std::vector<Camera3D> poses = { MakePose(2.0f, 0.0f, 0.0f) };
    const std::vector<Camera3D> empty;

    // Zero fingerprint (no model) is refused.
    PopulateReport r = cache.Populate(predictor, 0u, poses, 12, EncodePosition);
    CHECK(!r.accepted && r.refusal[0] != '\0');

    // Predictor not ready is refused.
    FixedPredictor notReady;
    notReady.ready = false;
    r = cache.Populate(notReady, 3u, poses, 12, EncodePosition);
    CHECK(!r.accepted);
    CHECK(notReady.calls == 0);

    // Empty pose set is refused.
    r = cache.Populate(predictor, 3u, empty, 12, EncodePosition);
    CHECK(!r.accepted);

    // Feature width 0 or above the Fourier width is refused.
    r = cache.Populate(predictor, 3u, poses, 0, EncodePosition);
    CHECK(!r.accepted);
    r = cache.Populate(predictor, 3u, poses, InferenceCache::kMaxFeatureWidth + 1, EncodePosition);
    CHECK(!r.accepted);

    // Missing encoder is refused.
    r = cache.Populate(predictor, 3u, poses, 12, PoseFeatureEncoder{});
    CHECK(!r.accepted);

    // Pose set above capacity is refused, not silently truncated.
    const std::vector<Camera3D> tooMany(PopulatedInferenceCache::kCapacity + 1, MakePose(2.0f, 0.0f, 0.0f));
    r = cache.Populate(predictor, 3u, tooMany, 12, EncodePosition);
    CHECK(!r.accepted);

    CHECK(predictor.calls == 0);
    CHECK(!cache.Bound());
    CHECK(cache.Lookup(MakePose(2.0f, 0.0f, 0.0f), out) == LookupStatus::NotApplicable);
    CHECK(cache.GetTelemetry().notApplicable == 2);
    CHECK(cache.GetTelemetry().lookups ==
          cache.GetTelemetry().hits + cache.GetTelemetry().misses +
          cache.GetTelemetry().outOfBand + cache.GetTelemetry().notApplicable);
}

void TestZeroAllocLookup() {
    // Populate first (offline, allowed to allocate), then probe Lookup alone.
    PopulatedInferenceCache populated;
    FixedPredictor predictor;
    const std::vector<Camera3D> poses = { MakePose(2.0f, 0.0f, 0.0f), MakePose(0.0f, 4.0f, 0.0f) };
    CHECK(populated.Populate(predictor, 77u, poses, 12, EncodePosition).accepted);

    PredictionCache pc;
    pc.Insert(MakePose(1.0f, 0.0f, 0.0f), SpatialSplit{ .axis = 0, .offset = 0.5f }, 1.0f);
    PredictionCacheAdapter adapter(&pc, 5u);

    NoOpInferenceCache noop;
    PopulatedInferenceCache unbound;

    const Camera3D hitPose = MakePose(2.0f, 0.0f, 0.0f);
    const Camera3D missPose = MakePose(0.0f, 0.0f, 3.0f);
    const Camera3D outPose = MakePose(0.0f, 0.0f, 10.0f);

    nosp::test::WarmUpAllocator();
    nosp::test::ResetAllocCounters();

    NOSP_EXPECT_NO_ALLOC(g_sink = ProbeLookup(populated, hitPose));
    NOSP_EXPECT_NO_ALLOC(g_sink = ProbeLookup(populated, missPose));
    NOSP_EXPECT_NO_ALLOC(g_sink = ProbeLookup(populated, outPose));
    NOSP_EXPECT_NO_ALLOC(g_sink = ProbeLookup(unbound, hitPose));
    NOSP_EXPECT_NO_ALLOC(g_sink = ProbeLookup(noop, hitPose));
    NOSP_EXPECT_NO_ALLOC(g_sink = ProbeLookup(adapter, hitPose));
    NOSP_EXPECT_NO_ALLOC(g_sink = ProbeLookup(adapter, missPose));

    CHECK(nosp::test::GetFailureCount() == 0);
}

} // namespace

int main() {
    std::printf("=== InferenceCache Unit Tests ===\n");
    TestNoOpAlwaysMisses();
    TestAdapterMatchesPredictionCache();
    TestAdapterUnboundRefuses();
    TestPopulatedHitMissAndOutOfBand();
    TestClampedOffsetAndRejectedPredictions();
    TestUnboundRefusal();
    TestZeroAllocLookup();

    std::printf("Summary: %d checks, %d failures\n", g_checks, g_failures);
    return (g_failures == 0 && nosp::test::GetFailureCount() == 0) ? 0 : 1;
}

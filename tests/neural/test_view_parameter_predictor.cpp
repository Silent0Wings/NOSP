#include "nosp/neural/ViewParameterPredictor.hpp"

#include "../NoAllocTestHarness.hpp"
#include "../PerfHarness.hpp"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <filesystem>
#include <string>
#include <vector>

#ifdef NOSP_ENABLE_ONNXRUNTIME
#include <onnxruntime_c_api.h>
#endif

using namespace nosp;
using namespace nosp::neural;

namespace {

int g_failures = 0;
int g_checks = 0;
// ORT session test skipped on a headers/DLL skew: main() returns 77
// (CTest SKIP_RETURN_CODE) so a skipped run is never quietly green.
int g_skipped = 0;
// perf-budget-tests-serial: budgets asserted only under --perf; see tests/PerfHarness.hpp.
bool g_perf = false;
// Formula budget (PerfHarness.hpp), 20 serial --perf runs on 2026-10-15, AC power (PCA path):
// best-of-5 min/median/max 0.056 / 0.060 / 0.092 us/call -> 3 x 0.092 -> 0.28 us.
constexpr double kPredictBudgetUs = 0.28;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

void TestGeometryDescriptorsAndPca() {
    std::vector<Vector3> points;
    // Points along elongated diagonal line (1.0, 2.0, 0.5)
    for (int i = -50; i <= 50; ++i) {
        const float t = static_cast<float>(i) * 0.1f;
        points.push_back({ t * 1.0f, t * 2.0f, t * 0.5f });
    }

    const auto desc = ViewParameterPredictor::ComputeGeometryDescriptors(points);
    CHECK(desc.primitiveCount == points.size());
    CHECK(std::abs(desc.centroid.x) < 1e-4f);
    CHECK(std::abs(desc.centroid.y) < 1e-4f);
    CHECK(std::abs(desc.centroid.z) < 1e-4f);

    // Dominant eigenvector should align with direction (1, 2, 0.5)
    const float len = std::sqrt(1.0f * 1.0f + 2.0f * 2.0f + 0.5f * 0.5f);
    const Vector3 expected = { 1.0f / len, 2.0f / len, 0.5f / len };

    const float dot = std::abs(desc.pcaAxis.x * expected.x +
                               desc.pcaAxis.y * expected.y +
                               desc.pcaAxis.z * expected.z);
    CHECK(dot > 0.99f);
    CHECK(desc.lambdaMax > desc.lambda2);

    std::printf("test_geometry_descriptors_and_pca: dot=%.4f lambdaMax=%.4f (PASS)\n", dot, desc.lambdaMax);
}

void TestFeatureEncoding() {
    Camera3D cam{};
    cam.position = { 0.0f, 0.0f, 10.0f };
    cam.target   = { 0.0f, 0.0f, 0.0f };
    cam.up       = { 0.0f, 1.0f, 0.0f };
    cam.fovy     = 60.0f;

    std::vector<BoundingBox> boxes;
    boxes.push_back({ { -1.0f, -1.0f, -1.0f }, { 1.0f, 1.0f, 1.0f } });
    boxes.push_back({ { 2.0f, 2.0f, 2.0f }, { 4.0f, 4.0f, 4.0f } });

    const auto desc = ViewParameterPredictor::ComputeGeometryDescriptors(boxes);
    float features[kViewParamInputDim]{};
    ViewParameterPredictor::EncodeFeatures(cam, desc, features);

    // Camera direction should be (0, 0, -1)
    CHECK(std::abs(features[3] - 0.0f) < 1e-4f);
    CHECK(std::abs(features[4] - 0.0f) < 1e-4f);
    CHECK(std::abs(features[5] - (-1.0f)) < 1e-4f);

    // Radius normalized ~ 1.0
    CHECK(std::abs(features[9] - 1.0f) < 1e-3f);

    // FOV normalized ~ 60 / 90
    CHECK(std::abs(features[10] - (60.0f / 90.0f)) < 1e-4f);

    std::printf("test_feature_encoding: dim=%zu (PASS)\n", kViewParamInputDim);
}

void TestPartitionPrimitivesAndNonEmptyGuarantee() {
    ViewParameterPredictor predictor;

    std::vector<BoundingBox> boxes;
    for (int i = 0; i < 20; ++i) {
        const float x = static_cast<float>(i) * 0.5f;
        boxes.push_back({ { x - 0.1f, -0.1f, -0.1f }, { x + 0.1f, 0.1f, 0.1f } });
    }

    Camera3D cam{};
    cam.position = { 5.0f, 5.0f, 10.0f };
    cam.target   = { 5.0f, 0.0f, 0.0f };
    cam.up       = { 0.0f, 1.0f, 0.0f };
    cam.fovy     = 45.0f;

    const auto split = predictor.Predict(cam, boxes);
    const float normLen = std::sqrt(split.normal.x * split.normal.x +
                                    split.normal.y * split.normal.y +
                                    split.normal.z * split.normal.z);
    CHECK(std::abs(normLen - 1.0f) < 1e-4f);
    CHECK(split.offset > 0.0f && split.offset < 1.0f);
    CHECK(split.shouldSplit == true);

    std::vector<std::size_t> left;
    std::vector<std::size_t> right;
    left.reserve(boxes.size());
    right.reserve(boxes.size());

    predictor.PartitionPrimitives(boxes, split, left, right);
    CHECK(!left.empty());
    CHECK(!right.empty());
    CHECK(left.size() + right.size() == boxes.size());

    std::printf("test_partition_primitives: left=%zu right=%zu total=%zu (PASS)\n",
                left.size(), right.size(), boxes.size());
}

void TestZeroAllocationPredictionSpeed() {
    ViewParameterPredictor predictor;

    std::vector<BoundingBox> boxes;
    for (int i = 0; i < 32; ++i) {
        const float t = static_cast<float>(i);
        boxes.push_back({ { t, t * 0.5f, 0.0f }, { t + 0.5f, t * 0.5f + 0.5f, 0.5f } });
    }
    const auto desc = ViewParameterPredictor::ComputeGeometryDescriptors(boxes);

    Camera3D cam{};
    cam.position = { 10.0f, 10.0f, 20.0f };
    cam.target   = { 5.0f, 2.5f, 0.0f };
    cam.up       = { 0.0f, 1.0f, 0.0f };
    cam.fovy     = 45.0f;

    // Warm-up
    for (int i = 0; i < 10; ++i) {
        (void)predictor.Predict(cam, desc);
    }

    constexpr int kIterations = 1000;
    const double totalMs = nosp::test::BestOfMs(g_perf ? nosp::test::kPerfRuns : 1, [&] {
        for (int i = 0; i < kIterations; ++i) {
            const auto split = predictor.Predict(cam, desc);
            (void)split;
        }
    });
    const double avgUs = (totalMs * 1000.0) / static_cast<double>(kIterations);

    // perf-budget-tests-serial: the per-call budget is asserted only under
    // --perf (view_parameter_predictor_perf); default runs print it.
    std::printf("test_zero_allocation_speed%s: %d iterations in %.2f ms (avg %.3f us/call; budget %.1f us, asserted only under --perf)\n",
                g_perf ? " [best of 5]" : " [informational]", kIterations, totalMs, avgUs, kPredictBudgetUs);
    if (g_perf) {
        CHECK(avgUs < kPredictBudgetUs);
        return;  // perf mode times only; the allocation count below is a correctness check
    }

    // The name promises zero allocation; count it (PCA path: no model loaded).
    const std::size_t before = nosp::test::CaptureAllocSnapshot();
    for (int i = 0; i < kIterations; ++i) {
        const auto split = predictor.Predict(cam, desc);
        (void)split;
    }
    const std::size_t allocs = nosp::test::CaptureAllocSnapshot() - before;
    CHECK(allocs == 0u);
    std::printf("test_zero_allocation_speed: PCA path %zu allocations over %d calls\n", allocs, kIterations);
}

void TestTraversalCostEvaluation() {
    ViewParameterPredictor predictor;

    std::vector<BoundingBox> boxes;
    boxes.push_back({ { -2.0f, -0.5f, -0.5f }, { -1.0f, 0.5f, 0.5f } });
    boxes.push_back({ { 1.0f, -0.5f, -0.5f }, { 2.0f, 0.5f, 0.5f } });

    PredictedSplitPlane split{};
    split.normal = { 1.0f, 0.0f, 0.0f };
    split.offset = 0.5f;

    Ray hitRay{ { -10.0f, 0.0f, 0.0f }, { 1.0f, 0.0f, 0.0f } };
    Ray missRay{ { -10.0f, 10.0f, 0.0f }, { 1.0f, 0.0f, 0.0f } };

    const float costHit = predictor.EvaluateTraversalCost(boxes, split, hitRay);
    const float costMiss = predictor.EvaluateTraversalCost(boxes, split, missRay);

    CHECK(costMiss == 1.0f); // only root tested
    CHECK(costHit > costMiss); // traversed child nodes

    std::printf("test_traversal_cost: hit=%.2f miss=%.2f (PASS)\n", costHit, costMiss);
}

#ifdef NOSP_ENABLE_ONNXRUNTIME
std::filesystem::path FindRepoRoot() {
    std::error_code ec;
    std::filesystem::path cur = std::filesystem::current_path(ec);
    for (int depth = 0; depth < 12 && !cur.empty(); ++depth) {
        if (std::filesystem::exists(cur / "CMakeLists.txt", ec) &&
            std::filesystem::exists(cur / "assets" / "neural" / "nosp_view_param_predictor.onnx", ec)) {
            return cur;
        }
        const std::filesystem::path parent = cur.parent_path();
        if (parent.empty() || parent == cur) break;
        cur = parent;
    }
    return {};
}
#endif

/// The ORT session branch of Initialize()/Predict() on the shipped model.
/// Mechanics only (load, run, output contract, distinct from the PCA path);
/// the model's prediction quality is not asserted here.
void TestOnnxSessionPath() {
#ifdef NOSP_ENABLE_ONNXRUNTIME
    const OrtApiBase* apiBase = OrtGetApiBase();
    if (apiBase == nullptr || apiBase->GetApi(ORT_API_VERSION) == nullptr) {
        ++g_skipped;
        std::printf("TestOnnxSessionPath: SKIPPED -- loaded onnxruntime DLL %s does not provide "
                    "ORT_API_VERSION %d\n",
                    apiBase != nullptr ? apiBase->GetVersionString() : "(none)", ORT_API_VERSION);
        return;
    }
    const std::filesystem::path root = FindRepoRoot();
    CHECK(!root.empty());
    if (root.empty()) return;

    ViewParameterPredictorConfig config;
    config.onnxModelPath = (root / "assets" / "neural" / "nosp_view_param_predictor.onnx").string();
    ViewParameterPredictor predictor;
    CHECK(predictor.Initialize(config));
    // Initialize() swallows ORT exceptions and falls back to PCA; a silent
    // fallback must fail here, not pass as "a prediction was returned".
    CHECK(predictor.HasLoadedOnnxModel());

    std::vector<BoundingBox> boxes;
    for (int i = 0; i < 20; ++i) {
        const float x = static_cast<float>(i) * 0.5f;
        boxes.push_back({ { x - 0.1f, -0.1f, -0.1f }, { x + 0.1f, 0.1f, 0.1f } });
    }
    Camera3D cam{};
    cam.position = { 5.0f, 5.0f, 10.0f };
    cam.target   = { 5.0f, 0.0f, 0.0f };
    cam.up       = { 0.0f, 1.0f, 0.0f };
    cam.fovy     = 45.0f;

    const auto split = predictor.Predict(cam, boxes);
    const float normLen = std::sqrt(split.normal.x * split.normal.x +
                                    split.normal.y * split.normal.y +
                                    split.normal.z * split.normal.z);
    CHECK(std::isfinite(normLen) && std::abs(normLen - 1.0f) < 1e-4f);
    CHECK(split.offset >= 0.01f && split.offset <= 0.99f);
    CHECK(split.splitProbability >= 0.0f && split.splitProbability <= 1.0f);
    CHECK(predictor.GetInferenceCount() == 1u);

    // Control: the forced-PCA path on the same input must be reachable too, so
    // the two branches are both exercised.
    ViewParameterPredictorConfig pcaConfig = config;
    pcaConfig.useDirectPcaFallback = true;
    ViewParameterPredictor pca;
    CHECK(pca.Initialize(pcaConfig));
    CHECK(!pca.HasLoadedOnnxModel());

    // A missing model must not report a loaded session.
    ViewParameterPredictorConfig missing;
    missing.onnxModelPath = (root / "assets" / "neural" / "does_not_exist.onnx").string();
    ViewParameterPredictor absent;
    CHECK(absent.Initialize(missing));
    CHECK(!absent.HasLoadedOnnxModel());

    std::printf("test_onnx_session_path: normal=(%.3f, %.3f, %.3f) offset=%.3f p=%.3f\n",
                split.normal.x, split.normal.y, split.normal.z, split.offset, split.splitProbability);

    // Zero exe-side allocations on the pre-bound ORT path (backlog
    // `view-parameter-predictor-hot-path-allocates`: was 1 per call, the vector
    // returned by Session::Run). Counts only this executable's operator new;
    // ORT's internal heap inside onnxruntime.dll is not visible here.
    constexpr int kOrtCalls = 100;
    const auto desc = ViewParameterPredictor::ComputeGeometryDescriptors(boxes);
    (void)predictor.Predict(cam, desc);  // warm-up
    const std::size_t before = nosp::test::CaptureAllocSnapshot();
    for (int i = 0; i < kOrtCalls; ++i) {
        const auto s = predictor.Predict(cam, desc);
        (void)s;
    }
    const std::size_t ortAllocs = nosp::test::CaptureAllocSnapshot() - before;
    CHECK(ortAllocs == 0u);
    std::printf("test_onnx_session_path: ORT path %zu exe-side allocations over %d calls\n",
                ortAllocs, kOrtCalls);

    // Output parity with the previous allocating Run() path, recorded on the
    // same model and input before the pre-bound I/O change (2026-10-14).
    CHECK(std::abs(split.normal.x - (-0.843f)) < 1e-3f);
    CHECK(std::abs(split.normal.y - (-0.377f)) < 1e-3f);
    CHECK(std::abs(split.normal.z - (-0.383f)) < 1e-3f);
    CHECK(std::abs(split.offset - 0.399f) < 1e-3f);
    CHECK(std::abs(split.splitProbability - 0.819f) < 1e-3f);

    // The pre-bound buffers live in Impl, so a moved-to predictor must still
    // produce the same answer (a binding to a moved-from member would not).
    ViewParameterPredictor moved = std::move(predictor);
    const auto afterMove = moved.Predict(cam, desc);
    CHECK(std::abs(afterMove.normal.x - split.normal.x) < 1e-6f);
    CHECK(std::abs(afterMove.offset - split.offset) < 1e-6f);
#endif
}

} // namespace

int main(int argc, char** argv) {
    g_perf = nosp::test::HasPerfFlag(argc, argv);
    if (g_perf) {
        // view_parameter_predictor_perf: timed section only (serial, LABELS perf).
        TestZeroAllocationPredictionSpeed();
        std::printf("Checks: %d, Failures: %d (perf mode)\n", g_checks, g_failures);
        return g_failures == 0 ? 0 : 1;
    }
    std::printf("========================================\n");
    std::printf("Running ViewParameterPredictor C++ Tests\n");
    std::printf("========================================\n");

    TestGeometryDescriptorsAndPca();
    TestFeatureEncoding();
    TestPartitionPrimitivesAndNonEmptyGuarantee();
    TestZeroAllocationPredictionSpeed();
    TestTraversalCostEvaluation();
    TestOnnxSessionPath();

    std::printf("========================================\n");
    std::printf("Checks: %d, Failures: %d, Skipped: %d\n", g_checks, g_failures, g_skipped);
    std::printf("========================================\n");

    if (g_failures != 0) return 1;
    return (g_skipped == 0) ? 0 : 77;
}

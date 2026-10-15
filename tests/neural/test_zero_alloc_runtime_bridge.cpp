// test_zero_alloc_runtime_bridge.cpp -- allocation ratchet for the runtime seams
// (runtime-latency-zero-alloc-bridge `alloc-guard-first`).
//
// Counts operator-new calls made from THIS binary (tests/NoAllocTestHarness.cpp
// replaces the global and aligned operator new) across warm, steady-state calls
// of the four runtime seams:
//
//   A. OnnxRuntimeBridge::RunInferenceZeroAllocation  (real Model 2 LUT export)
//   B. DynamicPartitionController::Refit, ONNX-wired   (same model, auto-wired)
//   C. DynamicPartitionController::Refit, stub predictor (no ONNX)
//   D. BVHIndex / UniformGridIndex::Query
//
// SCOPE OF THE COUNT: allocations ONNX Runtime makes inside onnxruntime.dll go
// through its own allocator and are NOT counted. What is counted is every
// allocation our code and the inline ORT C++ wrapper (compiled into this TU's
// callers) make: name vectors, `std::vector<Ort::Value>` from Session::Run,
// the per-build CopyOut vectors.
//
// RATCHET, not a goal: each seam is held to the per-call count MEASURED before
// any fix (the kBaseline* constants below, recorded 2026-10-15). A regression
// above the baseline fails; a fix that lowers a count must lower its constant
// in the same change, so the ratchet only ever tightens. The plan's goal is 0
// for every row.

#include "nosp/neural/DynamicPartitionController.hpp"
#include "nosp/neural/OnnxRuntimeBridge.hpp"
#include "nosp/spatial/SpatialIndex.hpp"
#include "../NoAllocTestHarness.hpp"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <random>
#include <span>
#include <string>
#include <vector>

using nosp::neural::DynamicPartitionController;
using nosp::neural::OnnxRuntimeBridge;
using nosp::neural::SplitPrediction;
using nosp::neural::SplitPredictor;
using nosp::spatial::BVHIndex;
using nosp::spatial::Frustum;
using nosp::spatial::SpatialIndex;
using nosp::spatial::Triangle;
using nosp::spatial::UniformGridIndex;
using nosp::test::g_allocCount;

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

// Per-call allocation baselines, measured before any fix (see file header).
// First run with every constant at 0 (2026-10-15): bridge-infer 5000/1000,
// onnx-refit 700/100, stub-refit 200/100, grid-query and bvh-query 0/1000.
// The stub refit's 2 are SplitConstrainedBuilder::CopyOut's two vectors (the
// budget test_dynamic_partition_controller documents).
// Ratcheted 2026-10-15 by `onnx-zeroalloc-binding-cache` (pre-resolved output
// binding in OnnxRuntimeBridge): bridge-infer 5 -> 0 and onnx-refit 7 -> 2,
// which also MEASURES the earlier 5 + 2 reading of the refit row.
constexpr double kBaselineBridgeInfer = 0.0;
// Ratcheted again by `double-buffered-bvh-refit` (in-place builds into a
// reserved back buffer): onnx-refit and stub-refit 2 -> 0.
constexpr double kBaselineOnnxRefit = 0.0;
constexpr double kBaselineStubRefit = 0.0;
constexpr double kBaselineQuery = 0.0;

constexpr int kInferCalls = 1000;
constexpr int kRefitCalls = 100;
constexpr int kQueryCalls = 1000;

/// Hold one seam's measured per-call count to its baseline and print the row.
void Ratchet(const char* seam, std::size_t allocs, int calls, double baseline) {
    const double perCall = static_cast<double>(allocs) / static_cast<double>(calls);
    std::printf("alloc-ratchet[%s]: %zu allocations over %d warm calls = %.3f per call "
                "(baseline %.3f, goal 0)\n",
                seam, allocs, calls, perCall, baseline);
    ++g_checks;
    if (perCall > baseline) {
        ++g_failures;
        std::fprintf(stderr, "FAIL alloc-ratchet[%s]: %.3f per call exceeds baseline %.3f\n",
                     seam, perCall, baseline);
    }
}

std::filesystem::path RepoRoot() {
    std::filesystem::path p = std::filesystem::current_path();
    for (int i = 0; i < 6; ++i) {
        if (std::filesystem::exists(p / "assets" / "neural")) return p;
        if (!p.has_parent_path() || p.parent_path() == p) break;
        p = p.parent_path();
    }
    return std::filesystem::current_path();
}

std::filesystem::path Model2LutPath() {
    return RepoRoot() / "assets" / "neural" / "nosp_model2_lut.onnx";
}

std::vector<Triangle> MakeScene(unsigned seed, int count) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> pos(-10.0f, 10.0f);
    std::uniform_real_distribution<float> sz(0.3f, 1.0f);
    std::vector<Triangle> tris(static_cast<std::size_t>(count));
    for (Triangle& t : tris) {
        const float cx = pos(rng), cy = pos(rng), cz = pos(rng);
        const float h = 0.5f * sz(rng);
        t.v0 = { cx + h, cy, cz };
        t.v1 = { cx, cy + h, cz };
        t.v2 = { cx - h, cy - h, cz };
    }
    return tris;
}

Camera3D MakeCamera() {
    Camera3D c{};
    c.position = { 3.0f, 5.0f, 14.0f };
    c.target = { 0.0f, 0.0f, 0.0f };
    c.up = { 0.0f, 1.0f, 0.0f };
    c.fovy = 50.0f;
    c.projection = CAMERA_PERSPECTIVE;
    return c;
}

DynamicPartitionController::Config MakeConfig() {
    DynamicPartitionController::Config cfg;
    cfg.bounds = { { 0.0f, 0.0f, 0.0f }, 12.0f };
    cfg.featureMode = DynamicPartitionController::FeatureMode::Fourier28;
    return cfg;
}

struct StubPredictor : SplitPredictor {
    bool Predict(std::span<const float>, SplitPrediction& out) override {
        out.axis = 1;
        out.offset = 0.55f;
        out.valid = true;
        out.axisLogits = { 0.25f, 0.75f, -0.5f };
        out.axisLogitCount = 3;
        return true;
    }
    const char* Name() const noexcept override { return "stub"; }
};

// --- A. bridge inference ------------------------------------------------------
void TestBridgeInfer() {
#ifdef NOSP_ENABLE_ONNXRUNTIME
    const std::filesystem::path model = Model2LutPath();
    CHECK(std::filesystem::exists(model)); // a tracked asset: absence is a failure
    if (!std::filesystem::exists(model)) return;

    OnnxRuntimeBridge bridge(model.string());
    CHECK(bridge.IsInitialized());
    if (!bridge.IsInitialized()) return;

    const std::string inputName = bridge.GetInputNames().at(0);
    std::vector<std::int64_t> inputShape = bridge.GetInputShape(inputName);
    for (std::int64_t& d : inputShape) {
        if (d < 0) d = 1; // dynamic batch -> 1
    }
    std::size_t inputSize = 1;
    for (const std::int64_t d : inputShape) inputSize *= static_cast<std::size_t>(d);
    std::vector<float> input(inputSize, 0.1f);

    // One owned buffer per session output, sized from the graph's own shape.
    const std::vector<std::string>& outputNames = bridge.GetOutputNames();
    std::vector<std::vector<float>> storage(outputNames.size());
    std::vector<float*> buffers(outputNames.size());
    std::vector<std::size_t> sizes(outputNames.size());
    for (std::size_t i = 0; i < outputNames.size(); ++i) {
        std::size_t n = 1;
        for (const std::int64_t d : bridge.GetOutputShape(outputNames[i])) {
            n *= static_cast<std::size_t>(d < 0 ? 1 : d);
        }
        storage[i].assign(n, 0.0f);
        buffers[i] = storage[i].data();
        sizes[i] = n;
    }

    CHECK(bridge.RunInferenceZeroAllocation(inputName, input.data(), inputShape, buffers,
                                            sizes)); // warm-up
    std::fflush(nullptr);
    bool allOk = true;
    const std::size_t before = g_allocCount;
    for (int i = 0; i < kInferCalls; ++i) {
        allOk = bridge.RunInferenceZeroAllocation(inputName, input.data(), inputShape, buffers,
                                                  sizes) && allOk;
    }
    const std::size_t allocs = g_allocCount - before;
    CHECK(allOk);
    Ratchet("bridge-infer", allocs, kInferCalls, kBaselineBridgeInfer);

    // Output parity: the zero-allocation path must produce the SAME BITS as
    // the general RunInference path (which builds its own output tensors), on
    // 64 seeded inputs and for every output. A binding with a wrong shape,
    // a wrong name order or a stale buffer fails here.
    std::mt19937 rng(77u);
    std::uniform_real_distribution<float> val(-1.0f, 1.0f);
    int compared = 0;
    int mismatched = 0;
    for (int trial = 0; trial < 64; ++trial) {
        for (float& x : input) x = val(rng);
        for (std::vector<float>& s : storage) std::fill(s.begin(), s.end(), -12345.0f);
        CHECK(bridge.RunInferenceZeroAllocation(inputName, input.data(), inputShape, buffers,
                                                sizes));
        const nosp::neural::InferenceResult ref =
            bridge.RunInference(inputName, input.data(), inputShape, outputNames);
        CHECK(ref.success);
        if (!ref.success || ref.outputs.size() != storage.size()) {
            ++mismatched;
            continue;
        }
        for (std::size_t o = 0; o < storage.size(); ++o) {
            ++compared;
            if (ref.outputs[o].size() != storage[o].size() ||
                std::memcmp(ref.outputs[o].data(), storage[o].data(),
                            storage[o].size() * sizeof(float)) != 0) {
                ++mismatched;
            }
        }
    }
    CHECK(compared == 64 * static_cast<int>(storage.size()));
    CHECK(mismatched == 0);
    std::printf("bridge-infer parity: %d output tensors over 64 seeded inputs, %d "
                "bit-mismatches vs RunInference\n",
                compared, mismatched);
#else
    std::printf("alloc-ratchet[bridge-infer]: NOT EVALUATED (built without ONNX Runtime)\n");
#endif
}

// --- B. controller refit, ONNX-wired -------------------------------------------
void TestOnnxRefit() {
#ifdef NOSP_ENABLE_ONNXRUNTIME
    const std::filesystem::path model = Model2LutPath();
    if (!std::filesystem::exists(model)) return; // TestBridgeInfer already failed

    DynamicPartitionController::Config cfg = MakeConfig();
    cfg.onnx.modelPath = model.string();
    cfg.onnxModelType = DynamicPartitionController::OnnxModelType::Model2LUT;
    DynamicPartitionController ctrl(cfg);

    const std::vector<Triangle> tris = MakeScene(20260106u, 512);
    const Camera3D cam = MakeCamera();
    CHECK(ctrl.Refit(tris, cam) == true); // warm-up; true = the neural path ran
    if (ctrl.Stats().neuralRefitCount != 1) {
        std::fprintf(stderr, "FAIL alloc-ratchet[onnx-refit]: the ONNX predictor did not "
                             "drive the warm-up refit (LastError '%s')\n",
                     ctrl.LastError());
        ++g_failures;
        return;
    }
    std::fflush(nullptr);
    const std::size_t before = g_allocCount;
    for (int i = 0; i < kRefitCalls; ++i) (void)ctrl.Refit(tris, cam);
    const std::size_t allocs = g_allocCount - before;
    CHECK(ctrl.Stats().neuralRefitCount == static_cast<std::uint64_t>(kRefitCalls + 1));
    Ratchet("onnx-refit", allocs, kRefitCalls, kBaselineOnnxRefit);
#else
    std::printf("alloc-ratchet[onnx-refit]: NOT EVALUATED (built without ONNX Runtime)\n");
#endif
}

// --- C. controller refit, stub predictor ---------------------------------------
void TestStubRefit() {
    StubPredictor stub;
    DynamicPartitionController ctrl(MakeConfig());
    ctrl.SetPredictor(&stub);

    const std::vector<Triangle> tris = MakeScene(20260106u, 512);
    const Camera3D cam = MakeCamera();
    CHECK(ctrl.Refit(tris, cam) == true);
    std::fflush(nullptr);
    const std::size_t before = g_allocCount;
    for (int i = 0; i < kRefitCalls; ++i) (void)ctrl.Refit(tris, cam);
    const std::size_t allocs = g_allocCount - before;
    CHECK(ctrl.Stats().neuralRefitCount == static_cast<std::uint64_t>(kRefitCalls + 1));
    Ratchet("stub-refit", allocs, kRefitCalls, kBaselineStubRefit);
}

// --- C2. controller refit, a DIFFERENT tree every call ------------------------
// The rows above rebuild the same tree each time, so they cannot see a buffer
// that grows when a later tree is larger. Here the forced offset cycles over 8
// values and every 5th call is rejected (the SAH fallback builds instead), so
// node counts vary from call to call.
struct CyclingPredictor : SplitPredictor {
    int calls = 0;
    bool Predict(std::span<const float>, SplitPrediction& out) override {
        static constexpr float kOffsets[8] = { 0.1f, 0.9f, 0.3f, 0.7f, 0.5f, 0.2f, 0.8f, 0.6f };
        out.axis = calls % 3;
        out.offset = kOffsets[calls % 8];
        out.valid = (calls % 5) != 4;
        ++calls;
        return out.valid;
    }
    const char* Name() const noexcept override { return "cycling"; }
};

void TestVaryingRefit() {
    CyclingPredictor cycling;
    DynamicPartitionController ctrl(MakeConfig());
    ctrl.SetPredictor(&cycling);

    const std::vector<Triangle> tris = MakeScene(20261015u, 512);
    const Camera3D cam = MakeCamera();
    (void)ctrl.Refit(tris, cam); // warm-up: arena, thread-local records, reserves
    std::fflush(nullptr);
    std::size_t minNodes = static_cast<std::size_t>(-1);
    std::size_t maxNodes = 0;
    std::size_t allocs = 0;
    for (int i = 0; i < kRefitCalls; ++i) {
        const std::size_t before = g_allocCount;
        (void)ctrl.Refit(tris, cam);
        allocs += g_allocCount - before;
        const std::size_t nodes = ctrl.CurrentTree().nodes.size(); // outside the window
        minNodes = std::min(minNodes, nodes);
        maxNodes = std::max(maxNodes, nodes);
    }
    CHECK(ctrl.Stats().sahFallbackCount > 0); // the SAH path was exercised
    CHECK(maxNodes > minNodes);               // the trees really differed
    std::printf("varying-refit: tree nodes %zu..%zu over %d refits, %llu SAH fallbacks\n",
                minNodes, maxNodes, kRefitCalls,
                static_cast<unsigned long long>(ctrl.Stats().sahFallbackCount));
    Ratchet("varying-refit", allocs, kRefitCalls, kBaselineStubRefit);
}

// --- D. spatial index queries ---------------------------------------------------
void TestQuery() {
    std::mt19937 rng(4242u);
    std::uniform_real_distribution<float> pos(-10.0f, 10.0f);
    std::vector<BoundingBox> boxes(2000);
    for (BoundingBox& b : boxes) {
        const Vector3 c{ pos(rng), pos(rng), pos(rng) };
        b.min = { c.x - 0.3f, c.y - 0.3f, c.z - 0.3f };
        b.max = { c.x + 0.3f, c.y + 0.3f, c.z + 0.3f };
    }
    // A box-shaped "frustum": six inward half-spaces bounding [-5, 5]^3, which
    // sees a real fraction of the scene (asserted non-empty below).
    Frustum frustum{};
    const Vector3 normals[6] = { { 1, 0, 0 }, { -1, 0, 0 }, { 0, 1, 0 },
                                 { 0, -1, 0 }, { 0, 0, 1 }, { 0, 0, -1 } };
    for (int i = 0; i < 6; ++i) {
        frustum.planes[i].normal = normals[i];
        frustum.planes[i].distance = 5.0f;
    }

    UniformGridIndex grid;
    BVHIndex bvh;
    SpatialIndex* indexes[2] = { &grid, &bvh };
    for (SpatialIndex* index : indexes) {
        index->Build(std::span<const BoundingBox>(boxes.data(), boxes.size()));
        std::vector<std::size_t> out;
        out.reserve(boxes.size()); // the caller-reservation contract
        index->Query(frustum, out); // warm-up
        CHECK(!out.empty());
        std::fflush(nullptr);
        const std::size_t before = g_allocCount;
        for (int i = 0; i < kQueryCalls; ++i) index->Query(frustum, out);
        const std::size_t allocs = g_allocCount - before;
        Ratchet(index == &grid ? "grid-query" : "bvh-query", allocs, kQueryCalls,
                kBaselineQuery);
    }
}

} // namespace

int main() {
    std::printf("Running zero-alloc runtime bridge ratchet...\n");
    std::fflush(nullptr); // warm stdio before any allocation-counting test

    TestBridgeInfer();
    TestOnnxRefit();
    TestStubRefit();
    TestVaryingRefit();
    TestQuery();

    std::printf("zero_alloc_runtime_bridge: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}

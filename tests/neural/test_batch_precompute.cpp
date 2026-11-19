// Batch precompute tests (batch-inference-precompute).
//
// Grid, sanitisation and refusal checks run in every build. The batched-model
// checks (G, N, D) need ONNX Runtime and the shipped Model 2 LUT artifact; in a
// build without NOSP_ENABLE_ONNXRUNTIME they print a skip reason and the binary
// exits 0.
//
// Note on the shipped artifact: assets/neural/nosp_model2_lut.onnx carries no
// dynamic batch symbol, so it is expected to be a static batch-1 graph. Checks
// that need a batch of more than one then report BLOCKED and are skipped (not
// failures): the batch_precompute_dynamic CTest runs them on a dynamic-batch
// `--dummy` export (model2_dynamic_fixture). Batch-1 checks still run on it.

#include "nosp/neural/BatchPrecompute.hpp"
#include "nosp/neural/OnnxRuntimeBridge.hpp"
#include "nosp/neural/PoseTensorEncoder.hpp"
#include "nosp/camera/OrbitRig.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <limits>
#include <memory>
#include <span>
#include <string>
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

#define CHECK_NEAR(a, b, eps)                                                    \
    do {                                                                         \
        ++g_checks;                                                              \
        if (!(std::fabs((a) - (b)) <= (eps))) {                                  \
            ++g_failures;                                                        \
            std::fprintf(stderr, "FAIL %s:%d: |%g - %g| > %g\n", __FILE__,       \
                         __LINE__, static_cast<double>(a), static_cast<double>(b), \
                         static_cast<double>(eps));                              \
        }                                                                        \
    } while (0)

using nosp::camera::OrbitParams;
using nosp::camera::OrbitPose;
using nosp::camera::OrbitRig;
using nosp::camera::RadiusMode;
using nosp::neural::BatchPopulateConfig;
using nosp::neural::BatchPopulateResult;
using nosp::neural::BoundingSphere;
using nosp::neural::BuildPoseGrid;
using nosp::neural::PopulatePoseGrid;
using nosp::neural::PoseTensorEncoder;
using nosp::neural::SanitizeSplitPrediction;
using nosp::neural::SplitPrediction;
using nosp::neural::SplitPredictionCheck;
using Limits = nosp::neural::DynamicPartitionController::Config;

constexpr int kDirections = 16;

BoundingBox SceneBounds() {
    return BoundingBox{ Vector3{ -1.0f, -1.0f, -1.0f }, Vector3{ 1.0f, 1.0f, 1.0f } };
}

OrbitParams GridParams() {
    OrbitParams p;
    p.count = kDirections;
    p.radiusMode = RadiusMode::Shells;
    p.radiusScales = { 1.0f, 1.5f }; // 2 shells: grid = 16 x 2 = 32 poses
    return p;
}

// ---------------------------------------------------------------------------
// U: grid build, sanitisation rules (no ONNX Runtime needed)
// ---------------------------------------------------------------------------

void TestGridSizeAndOrder() {
    const OrbitParams p = GridParams();
    std::vector<OrbitPose> poses;
    std::string err;
    CHECK(BuildPoseGrid(p, SceneBounds(), poses, err));
    CHECK(poses.size() == static_cast<std::size_t>(kDirections) * 2);
    if (poses.size() != static_cast<std::size_t>(kDirections) * 2) return;
    for (std::size_t i = 0; i < poses.size(); ++i) {
        CHECK(poses[i].index == static_cast<int>(i));
    }

    // Shells: index = shell * count + direction. Each shell has one radius
    // (scale * AutoRadius) and both shells replay the same direction set.
    const float autoR = OrbitRig::AutoRadius(SceneBounds(), p.fovyDeg, p.fitMargin);
    for (std::size_t i = 0; i < static_cast<std::size_t>(kDirections); ++i) {
        CHECK_NEAR(poses[i].radius, 1.0f * autoR, 1e-3f * autoR);
        CHECK_NEAR(poses[i + kDirections].radius, 1.5f * autoR, 1e-3f * autoR);
        CHECK_NEAR(poses[i].azimuthDeg, poses[i + kDirections].azimuthDeg, 1e-4f);
        CHECK_NEAR(poses[i].elevationDeg, poses[i + kDirections].elevationDeg, 1e-4f);
    }
}

void TestGridRefusals() {
    std::vector<OrbitPose> poses;
    std::string err;

    OrbitParams fixed = GridParams();
    fixed.radiusMode = RadiusMode::Fixed;
    CHECK(!BuildPoseGrid(fixed, SceneBounds(), poses, err));
    CHECK(err.find("RadiusMode::Shells") != std::string::npos);
    CHECK(poses.empty());

    OrbitParams noDirections = GridParams();
    noDirections.count = 0;
    CHECK(!BuildPoseGrid(noDirections, SceneBounds(), poses, err));

    OrbitParams noShells = GridParams();
    noShells.radiusScales.clear();
    CHECK(!BuildPoseGrid(noShells, SceneBounds(), poses, err));
    CHECK(!err.empty());
}

void TestSanitizeSharedRules() {
    constexpr float kNaN = std::numeric_limits<float>::quiet_NaN();
    bool clamped = false;

    SplitPrediction p{};
    p.valid = true;
    p.axis = 1;
    p.offset = 0.5f;
    CHECK(SanitizeSplitPrediction(p, true, clamped) == SplitPredictionCheck::Accepted);
    CHECK(!clamped);
    CHECK_NEAR(p.offset, 0.5f, 0.0f);

    p.offset = 0.99f;
    CHECK(SanitizeSplitPrediction(p, true, clamped) == SplitPredictionCheck::Accepted);
    CHECK(clamped);
    CHECK_NEAR(p.offset, Limits::kMaxOffset, 0.0f);

    p.offset = 0.01f;
    CHECK(SanitizeSplitPrediction(p, true, clamped) == SplitPredictionCheck::Accepted);
    CHECK(clamped);
    CHECK_NEAR(p.offset, Limits::kMinOffset, 0.0f);

    p.offset = kNaN;
    CHECK(SanitizeSplitPrediction(p, true, clamped) == SplitPredictionCheck::NonFiniteOffset);

    // An out-of-range axis is rejected, never clamped.
    p.offset = 0.5f;
    p.axis = 3;
    CHECK(SanitizeSplitPrediction(p, true, clamped) == SplitPredictionCheck::AxisOutOfRange);
    CHECK(p.axis == 3);
    p.axis = -1;
    CHECK(SanitizeSplitPrediction(p, true, clamped) == SplitPredictionCheck::AxisOutOfRange);

    // Predictor did not run, or returned valid == false.
    p.axis = 0;
    CHECK(SanitizeSplitPrediction(p, false, clamped) == SplitPredictionCheck::NotValid);
    p.valid = false;
    CHECK(SanitizeSplitPrediction(p, true, clamped) == SplitPredictionCheck::NotValid);
}

// ---------------------------------------------------------------------------
// ONNX Runtime-dependent checks
// ---------------------------------------------------------------------------

#ifdef NOSP_ENABLE_ONNXRUNTIME

constexpr std::size_t kWidth = PoseTensorEncoder::kFourierFeatureDim; // 28
constexpr float kTol = 1e-5f;

BoundingSphere EncoderBounds() {
    return BoundingSphere{ Vector3{ 0.0f, 0.0f, 0.0f }, 1.0f };
}

std::filesystem::path FindRepoRoot() {
    std::error_code ec;
    std::filesystem::path cur = std::filesystem::current_path(ec);
    for (int depth = 0; depth < 12 && !cur.empty(); ++depth) {
        if (std::filesystem::exists(cur / "CMakeLists.txt", ec) &&
            std::filesystem::exists(cur / "assets" / "neural" / "nosp_model2_lut.onnx", ec)) {
            return cur;
        }
        const std::filesystem::path parent = cur.parent_path();
        if (parent.empty() || parent == cur) break;
        cur = parent;
    }
    return {};
}

// Argmax over the first three components, ties to the LOWEST index (the decode
// convention shared by the single-pose and batched paths).
int ArgMax3(const float* v) {
    int best = 0;
    for (int i = 1; i < 3; ++i) {
        if (v[i] > v[best]) best = i;
    }
    return best;
}

// Encodes every grid pose exactly as the single-pose runtime does.
std::vector<float> EncodeRows(const std::vector<OrbitPose>& poses, const BoundingSphere& bounds) {
    std::vector<float> rows(poses.size() * kWidth);
    for (std::size_t i = 0; i < poses.size(); ++i) {
        PoseTensorEncoder::Encode(poses[i].camera, bounds,
                                  std::span<float>(rows.data() + i * kWidth, kWidth), true);
    }
    return rows;
}

bool IsStaticBatch(const nosp::neural::OnnxRuntimeBridge& bridge) {
    const std::vector<std::int64_t> shape = bridge.GetInputShape("camera_pose");
    return !shape.empty() && shape[0] != -1;
}

/// argv[1] when given (the dynamic-batch dummy export the batch_precompute_dynamic
/// CTest builds); otherwise the shipped asset.
std::string g_modelPath;

std::unique_ptr<nosp::neural::OnnxRuntimeBridge> LoadModel2() {
    if (!g_modelPath.empty()) return nosp::neural::OnnxRuntimeBridge::CreateModel2LUTBridge(g_modelPath);
    const std::filesystem::path root = FindRepoRoot();
    if (root.empty()) return nullptr;
    return nosp::neural::OnnxRuntimeBridge::CreateModel2LUTBridge(
        (root / "assets" / "neural" / "nosp_model2_lut.onnx").string());
}

// G (batch of one): every grid pose through the batched entry point with n = 1
// against the single-pose path. Runs on a static batch-1 graph too.
void TestBatchOfOneMatchesSinglePath(const nosp::neural::OnnxRuntimeBridge& bridge,
                                     const std::vector<OrbitPose>& poses) {
    const std::vector<float> rows = EncodeRows(poses, EncoderBounds());
    for (std::size_t i = 0; i < poses.size(); ++i) {
        std::array<float, 4> axisOffset{};
        std::array<float, 1> depth{};
        std::string err;
        const bool batchOk = bridge.RunModel2InferenceBatch(
            std::span<const float>(rows.data() + i * kWidth, kWidth), 1, kWidth,
            std::span<float>(axisOffset), std::span<float>(depth), err);
        CHECK(batchOk);
        if (!batchOk) {
            std::fprintf(stderr, "  batch-of-one pose %zu: %s\n", i, err.c_str());
            continue;
        }

        std::array<float, kWidth> row{};
        std::copy(rows.begin() + static_cast<std::ptrdiff_t>(i * kWidth),
                  rows.begin() + static_cast<std::ptrdiff_t>((i + 1) * kWidth), row.begin());
        float axisX = 0.0f, axisY = 0.0f, axisZ = 0.0f, offset = 0.0f, viewDepth = 0.0f;
        const bool singleOk = bridge.RunModel2Inference(row.data(), { 1, kWidth },
                                                        axisX, axisY, axisZ, offset, viewDepth);
        CHECK(singleOk);
        if (!singleOk) continue;

        CHECK_NEAR(axisOffset[0], axisX, kTol);
        CHECK_NEAR(axisOffset[1], axisY, kTol);
        CHECK_NEAR(axisOffset[2], axisZ, kTol);
        CHECK_NEAR(axisOffset[3], offset, kTol);
        CHECK_NEAR(depth[0], viewDepth, kTol);
        const std::array<float, 3> single{ axisX, axisY, axisZ };
        CHECK(ArgMax3(axisOffset.data()) == ArgMax3(single.data()));
    }
}

// G (whole grid): one batched run over every grid pose against the per-pose
// single-path answers. Needs a dynamic batch axis.
void TestWholeGridMatchesSinglePath(const nosp::neural::OnnxRuntimeBridge& bridge,
                                    const std::vector<OrbitPose>& poses) {
    if (IsStaticBatch(bridge)) {
        std::printf("BLOCKED: nosp_model2_lut.onnx has a static batch dimension; the "
                    "whole-grid batched run of %zu poses needs a dynamic-batch re-export "
                    "(export_model2_onnx.py); covered by the batch_precompute_dynamic CTest\n",
                    poses.size());
        return;
    }
    const std::vector<float> rows = EncodeRows(poses, EncoderBounds());
    std::vector<float> axisOffset(poses.size() * 4);
    std::vector<float> depth(poses.size());
    std::string err;
    const bool batchOk = bridge.RunModel2InferenceBatch(
        std::span<const float>(rows), poses.size(), kWidth,
        std::span<float>(axisOffset), std::span<float>(depth), err);
    CHECK(batchOk);
    if (!batchOk) {
        std::fprintf(stderr, "  whole-grid batch: %s\n", err.c_str());
        return;
    }
    for (std::size_t i = 0; i < poses.size(); ++i) {
        std::array<float, kWidth> row{};
        std::copy(rows.begin() + static_cast<std::ptrdiff_t>(i * kWidth),
                  rows.begin() + static_cast<std::ptrdiff_t>((i + 1) * kWidth), row.begin());
        float axisX = 0.0f, axisY = 0.0f, axisZ = 0.0f, offset = 0.0f, viewDepth = 0.0f;
        const bool singleOk = bridge.RunModel2Inference(row.data(), { 1, kWidth },
                                                        axisX, axisY, axisZ, offset, viewDepth);
        CHECK(singleOk);
        if (!singleOk) continue;
        const float* ao = axisOffset.data() + i * 4;
        CHECK_NEAR(ao[0], axisX, kTol);
        CHECK_NEAR(ao[1], axisY, kTol);
        CHECK_NEAR(ao[2], axisZ, kTol);
        CHECK_NEAR(ao[3], offset, kTol);
        CHECK_NEAR(depth[i], viewDepth, kTol);
        const std::array<float, 3> single{ axisX, axisY, axisZ };
        CHECK(ArgMax3(ao) == ArgMax3(single.data()));
    }
}

// N: width mismatch and buffer-size refusals, empty batch, and the static-batch
// refusal when the graph has a fixed batch axis.
void TestRefusals(const nosp::neural::OnnxRuntimeBridge& bridge) {
    std::array<float, 8> axisOffset{};
    std::array<float, 2> depth{};
    std::string err;

    // Input-width mismatch: contract error.
    const std::vector<float> narrow(2 * 27, 0.0f);
    CHECK(!bridge.RunModel2InferenceBatch(narrow, 2, 27, axisOffset, depth, err));
    CHECK(err.find("does not match the Model 2 LUT contract") != std::string::npos);
    if (err.find("does not match the Model 2 LUT contract") == std::string::npos) {
        std::fprintf(stderr, "  width refusal text: %s\n", err.c_str());
    }

    // Input buffer that is not batch * 28.
    const std::vector<float> shortInput(2 * 28 - 1, 0.0f);
    CHECK(!bridge.RunModel2InferenceBatch(shortInput, 2, kWidth, axisOffset, depth, err));
    CHECK(err.find("inputs hold") != std::string::npos);

    // Output buffer that is not batch * 4 / batch * 1.
    std::array<float, 7> shortAxis{};
    const std::vector<float> input(2 * kWidth, 0.0f);
    CHECK(!bridge.RunModel2InferenceBatch(input, 2, kWidth, shortAxis, depth, err));
    CHECK(err.find("outAxisOffset") != std::string::npos);

    // Empty batch.
    CHECK(!bridge.RunModel2InferenceBatch(std::span<const float>(), 0, kWidth,
                                          std::span<float>(), std::span<float>(), err));
    CHECK(err.find("empty batch") != std::string::npos);

    // A static batch axis refuses any batch other than 1. Only asserted when the
    // graph is static; a dynamic graph is allowed to run it.
    if (IsStaticBatch(bridge)) {
        CHECK(!bridge.RunModel2InferenceBatch(input, 2, kWidth, axisOffset, depth, err));
        CHECK(err.find("static batch dimension") != std::string::npos);
    }
}

// U (populate refusals): chunk size 0, non-Shells grid.
void TestPopulateRefusals(const nosp::neural::OnnxRuntimeBridge& bridge) {
    BatchPopulateConfig cfg;
    cfg.orbit = GridParams();
    cfg.orbitBounds = SceneBounds();
    cfg.encoderBounds = EncoderBounds();

    cfg.chunkSize = 0;
    const BatchPopulateResult zeroChunk = PopulatePoseGrid(bridge, cfg);
    CHECK(!zeroChunk.ok);
    CHECK(zeroChunk.error.find("chunkSize") != std::string::npos);

    cfg.chunkSize = 7;
    cfg.orbit.radiusMode = RadiusMode::Fixed;
    const BatchPopulateResult fixedGrid = PopulatePoseGrid(bridge, cfg);
    CHECK(!fixedGrid.ok);
    CHECK(fixedGrid.predictions.empty());
}

// D: populate result identical for chunk sizes 1, 7 and 64. Axis must match
// exactly. Offset and depth are compared at kTol, not bitwise: ONNX Runtime's
// batched kernels may round differently from one batch size to another.
void TestPopulateChunkInvariance(const nosp::neural::OnnxRuntimeBridge& bridge) {
    const std::size_t chunks[3] = { 1, 7, 64 };
    std::vector<BatchPopulateResult> results;
    for (std::size_t chunk : chunks) {
        BatchPopulateConfig cfg;
        cfg.orbit = GridParams();
        cfg.orbitBounds = SceneBounds();
        cfg.encoderBounds = EncoderBounds();
        cfg.chunkSize = chunk;
        results.push_back(PopulatePoseGrid(bridge, cfg));
        if (!results.back().ok) {
            std::fprintf(stderr, "  populate chunk %zu: %s%s\n", chunk, results.back().error.c_str(),
                         (chunk > 1 && IsStaticBatch(bridge)) ? " (static batch: re-export needed)" : "");
        }
        // A static batch-1 graph cannot run chunks > 1 (BLOCKED, not a failure);
        // the dynamic-batch CTest (batch_precompute_dynamic) covers them.
        if (!(chunk > 1 && IsStaticBatch(bridge))) CHECK(results.back().ok);
    }
    if (!results[0].ok) return;

    const std::size_t grid = results[0].poses.size();
    CHECK(grid == static_cast<std::size_t>(kDirections) * 2);
    for (std::size_t c = 1; c < results.size(); ++c) {
        if (!results[c].ok) continue;
        CHECK(results[c].predictions.size() == results[0].predictions.size());
        CHECK(results[c].rejected == results[0].rejected);
        CHECK(results[c].clamped == results[0].clamped);
        const std::size_t n = std::min(results[c].predictions.size(), results[0].predictions.size());
        for (std::size_t i = 0; i < n; ++i) {
            const SplitPrediction& a = results[0].predictions[i];
            const SplitPrediction& b = results[c].predictions[i];
            CHECK(a.valid == b.valid);
            CHECK(a.axis == b.axis);
            CHECK_NEAR(a.offset, b.offset, kTol);
            CHECK_NEAR(a.viewDepthDistance, b.viewDepthDistance, kTol);
        }
    }

    // Timing REPORT only. Never asserted.
    const BatchPopulateResult& report = results.back();
    if (report.ok) {
        std::printf("populate timing (report only): grid=%zu poses, chunk=64, total=%.3f ms, "
                    "per-pose=%.3f us, rejected=%zu, clamped=%zu\n",
                    report.timing.gridSize, report.timing.totalMs, report.timing.perPoseUs,
                    report.rejected, report.clamped);
    }
}

#endif // NOSP_ENABLE_ONNXRUNTIME

} // namespace

int main(int argc, char** argv) {
    std::printf("=== Batch Precompute Tests ===\n");
#ifdef NOSP_ENABLE_ONNXRUNTIME
    if (argc > 1) g_modelPath = argv[1];
#else
    (void)argc;
    (void)argv;
#endif

    TestGridSizeAndOrder();
    TestGridRefusals();
    TestSanitizeSharedRules();

#ifdef NOSP_ENABLE_ONNXRUNTIME
    {
        auto bridge = LoadModel2();
        CHECK(bridge != nullptr);
        // An explicitly passed model exists to exercise real batches: it must be dynamic.
        if (bridge != nullptr && !g_modelPath.empty()) CHECK(!IsStaticBatch(*bridge));
        if (bridge != nullptr) {
            BatchPopulateConfig cfg;
            cfg.orbit = GridParams();
            cfg.orbitBounds = SceneBounds();
            cfg.encoderBounds = EncoderBounds();
            std::vector<OrbitPose> poses;
            std::string err;
            CHECK(BuildPoseGrid(cfg.orbit, cfg.orbitBounds, poses, err));

            TestBatchOfOneMatchesSinglePath(*bridge, poses);  // G (n = 1)
            TestWholeGridMatchesSinglePath(*bridge, poses);   // G (n = grid)
            TestRefusals(*bridge);                            // N
            TestPopulateRefusals(*bridge);                    // U
            TestPopulateChunkInvariance(*bridge);             // D
        }
    }
#else
    std::printf("SKIP: ONNX Runtime support not compiled in (NOSP_ENABLE_ONNXRUNTIME "
                "undefined); batched-model checks G, N and D skipped. Grid and sanitisation "
                "checks ran.\n");
#endif

    std::printf("Summary: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}

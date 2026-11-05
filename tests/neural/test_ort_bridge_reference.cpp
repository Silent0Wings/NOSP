// test_ort_bridge_reference.cpp -- OnnxRuntimeBridge contract test for the
// onnxruntime-runtime-bridge backlog item (sub-task `bridge-tests`).
//
// Three groups, all in one binary:
//
//   A. Python ORT reference parity (ONNX Runtime builds only). The C++ bridge
//      must reproduce the outputs of the shipped Model 2 LUT graph as computed
//      by Python onnxruntime (tools/training/make_ort_reference.py, fixture
//      tests/neural/fixtures/model2_ort_reference.txt) within 1e-6, through
//      both RunModel2Inference and the Infer() span view.
//   B. Zero-allocation steady state (ONNX Runtime builds only). After one
//      warm-up call, NOSP_EXPECT_NO_ALLOC wraps a full pass of Infer() calls
//      for each output; any heap allocation made by this binary fails it.
//   C. Mock backend (every build). OnnxSessionConfig::useMockBackend serves the
//      Model 2 LUT contract deterministically (median split) without ONNX
//      Runtime, and is also allocation-free after warm-up. The default
//      (useMockBackend = false) must still refuse a missing model, so the
//      factories keep returning nullptr for callers that rely on it.
//
// Latency measurement hook: GetLastInferenceLatencyMs / GetInferenceCount are
// checked to advance per call. P99 latency itself is a RUN, not asserted here.

#include "nosp/neural/OnnxRuntimeBridge.hpp"
#include "../NoAllocTestHarness.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <memory>
#include <span>
#include <sstream>
#include <string>
#include <vector>

using nosp::neural::OnnxRuntimeBridge;
using nosp::neural::OnnxSessionConfig;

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

constexpr std::size_t kRows = 16;
constexpr std::size_t kPoseWidth = 28;
constexpr std::size_t kAxisWidth = 4;   // axis_offset: axis_x, axis_y, axis_z, offset
constexpr std::size_t kDepthWidth = 1;  // view_depth_distance
constexpr double kTolerance = 1e-6;     // C++ vs Python ORT, absolute

const char* const kInputName = "camera_pose";
const char* const kAxisName = "axis_offset";
const char* const kDepthName = "view_depth_distance";

struct ReferenceRow {
    std::vector<float> pose;        // 28 Fourier features
    std::vector<float> axisOffset;  // 4 values
    float viewDepth = 0.0f;         // 1 value
};

std::filesystem::path RepoRoot() {
    std::filesystem::path p = std::filesystem::current_path();
    for (int hop = 0; hop < 6; ++hop) {
        if (std::filesystem::exists(p / "assets" / "neural")) return p;
        if (!p.has_parent_path() || p.parent_path() == p) break;
        p = p.parent_path();
    }
    return std::filesystem::current_path();
}

std::filesystem::path FixturePath() {
    return RepoRoot() / "tests" / "neural" / "fixtures" / "model2_ort_reference.txt";
}

std::filesystem::path ModelPath() {
    return RepoRoot() / "assets" / "neural" / "nosp_model2_lut.onnx";
}

// Reads "in <row> <28 values>" and "out <row> <4 values> <1 value>" records.
// '#' lines are comments. Returns false on any malformed or missing record.
bool LoadFixture(std::vector<ReferenceRow>& rows) {
    std::ifstream in(FixturePath());
    if (!in) return false;
    rows.assign(kRows, ReferenceRow{});
    std::vector<bool> sawIn(kRows, false);
    std::vector<bool> sawOut(kRows, false);

    std::string line;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#') continue;
        std::istringstream ss(line);
        std::string tag;
        std::size_t row = 0;
        ss >> tag >> row;
        if (!ss || row >= kRows) return false;

        std::vector<float> values;
        std::string token;
        while (ss >> token) {
            values.push_back(std::strtof(token.c_str(), nullptr));
        }

        if (tag == "in") {
            if (values.size() != kPoseWidth) return false;
            rows[row].pose = values;
            sawIn[row] = true;
        } else if (tag == "out") {
            if (values.size() != kAxisWidth + kDepthWidth) return false;
            rows[row].axisOffset.assign(values.begin(), values.begin() + kAxisWidth);
            rows[row].viewDepth = values[kAxisWidth];
            sawOut[row] = true;
        } else {
            return false;
        }
    }
    const auto all = [](const std::vector<bool>& v) {
        return std::count(v.begin(), v.end(), true) == static_cast<std::ptrdiff_t>(kRows);
    };
    return all(sawIn) && all(sawOut);
}

std::size_t IndexOf(const std::vector<std::string>& names, const char* name) {
    for (std::size_t i = 0; i < names.size(); ++i) {
        if (names[i] == name) return i;
    }
    return names.size();
}

// One Infer() call per row for a fixed output. Every argument (name, shape,
// rows) is prepared by the caller so the call itself allocates nothing.
// Returns false if any call came back empty.
bool InferRows(const OnnxRuntimeBridge& bridge, const std::string& inputName,
               const std::vector<ReferenceRow>& rows,
               const std::vector<std::int64_t>& shape,
               std::size_t outputIndex, float& sink) {
    bool ok = true;
    for (const ReferenceRow& row : rows) {
        const std::span<const float> out =
            bridge.Infer(inputName, row.pose.data(), shape, outputIndex);
        if (out.empty()) {
            ok = false;
            continue;
        }
        sink += out[0];
    }
    return ok;
}

// --- A + B. Python ORT reference parity and steady-state allocation -----------
void TestReferenceParityAndAllocation(const std::vector<ReferenceRow>& rows) {
#ifdef NOSP_ENABLE_ONNXRUNTIME
    const std::filesystem::path model = ModelPath();
    CHECK(std::filesystem::exists(model)); // a tracked asset: absence is a failure
    if (!std::filesystem::exists(model)) return;

    std::unique_ptr<OnnxRuntimeBridge> bridge =
        OnnxRuntimeBridge::CreateModel2LUTBridge(model.string());
    CHECK(bridge != nullptr);
    if (!bridge) return;

    const std::vector<std::string>& names = bridge->GetOutputNames();
    const std::size_t axisIndex = IndexOf(names, kAxisName);
    const std::size_t depthIndex = IndexOf(names, kDepthName);
    CHECK(axisIndex < names.size());
    CHECK(depthIndex < names.size());
    if (axisIndex >= names.size() || depthIndex >= names.size()) return;

    const std::string inputName = kInputName;
    const std::vector<std::int64_t> shape{1, static_cast<std::int64_t>(kPoseWidth)};

    // A. Parity: RunModel2Inference and Infer() against the Python reference.
    double maxDiff = 0.0;
    std::size_t compared = 0;
    for (const ReferenceRow& row : rows) {
        float axisX = 0.0f, axisY = 0.0f, axisZ = 0.0f, offset = 0.0f, depth = 0.0f;
        CHECK(bridge->RunModel2Inference(row.pose.data(), shape,
                                         axisX, axisY, axisZ, offset, depth));
        const double got[kAxisWidth + kDepthWidth] = { axisX, axisY, axisZ, offset, depth };
        const double want[kAxisWidth + kDepthWidth] = {
            row.axisOffset[0], row.axisOffset[1], row.axisOffset[2], row.axisOffset[3],
            row.viewDepth };
        for (std::size_t k = 0; k < kAxisWidth + kDepthWidth; ++k) {
            const double diff = std::fabs(got[k] - want[k]);
            maxDiff = std::max(maxDiff, diff);
            CHECK(diff <= kTolerance);
            ++compared;
        }

        const std::span<const float> axisSpan =
            bridge->Infer(inputName, row.pose.data(), shape, axisIndex);
        const std::span<const float> depthSpan =
            bridge->Infer(inputName, row.pose.data(), shape, depthIndex);
        CHECK(axisSpan.size() == kAxisWidth);
        CHECK(depthSpan.size() == kDepthWidth);
        if (axisSpan.size() == kAxisWidth) {
            for (std::size_t k = 0; k < kAxisWidth; ++k) {
                CHECK(std::fabs(static_cast<double>(axisSpan[k]) - want[k]) <= kTolerance);
            }
        }
        if (depthSpan.size() == kDepthWidth) {
            CHECK(std::fabs(static_cast<double>(depthSpan[0]) - want[kAxisWidth]) <= kTolerance);
        }
    }
    std::printf("ort-reference parity: %zu values over %zu rows, max |C++ - Python ORT| = %.3g "
                "(tolerance %.0e)\n", compared, rows.size(), maxDiff, kTolerance);

    // A (cont.): a second bridge shares the process-wide ORT environment and
    // must produce the same numbers.
    std::unique_ptr<OnnxRuntimeBridge> second =
        OnnxRuntimeBridge::CreateModel2LUTBridge(model.string());
    CHECK(second != nullptr);
    if (second) {
        float ax = 0.0f, ay = 0.0f, az = 0.0f, off = 0.0f, dep = 0.0f;
        float bx = 0.0f, by = 0.0f, bz = 0.0f, boff = 0.0f, bdep = 0.0f;
        CHECK(bridge->RunModel2Inference(rows[2].pose.data(), shape, ax, ay, az, off, dep));
        CHECK(second->RunModel2Inference(rows[2].pose.data(), shape, bx, by, bz, boff, bdep));
        CHECK(ax == bx && ay == by && az == bz && off == boff && dep == bdep);
    }

    // B. Zero-allocation steady state: warm-up, then the measured passes.
    float sink = 0.0f;
    bool ok = InferRows(*bridge, inputName, rows, shape, axisIndex, sink); // warm-up
    CHECK(ok);
    ok = InferRows(*bridge, inputName, rows, shape, depthIndex, sink);     // warm-up
    CHECK(ok);

    const std::size_t countBefore = static_cast<std::size_t>(bridge->GetInferenceCount());
    NOSP_EXPECT_NO_ALLOC(ok = InferRows(*bridge, inputName, rows, shape, axisIndex, sink));
    CHECK(ok);
    NOSP_EXPECT_NO_ALLOC(ok = InferRows(*bridge, inputName, rows, shape, depthIndex, sink));
    CHECK(ok);
    // Latency hook: every successful Infer advances the inference count.
    CHECK(static_cast<std::size_t>(bridge->GetInferenceCount()) == countBefore + 2 * rows.size());
    CHECK(bridge->GetLastInferenceLatencyMs() >= 0.0f);
    std::printf("zero-alloc steady state: Infer x %zu per output, sink=%g\n",
                rows.size(), static_cast<double>(sink));
#else
    (void)rows;
    std::printf("ort-reference[parity, zero-alloc]: NOT EVALUATED (built without ONNX Runtime)\n");
#endif
}

// --- C. Mock backend ----------------------------------------------------------
void TestMockBackend(const std::vector<ReferenceRow>& rows) {
    OnnxSessionConfig config;
    config.modelPath = "mock://model2-lut";
    config.useMockBackend = true;

    OnnxRuntimeBridge mock(config); // must not need a model file or ONNX Runtime
    CHECK(mock.IsInitialized());
    CHECK(mock.ValidateModel2LUTSignature());

    const std::vector<std::string>& names = mock.GetOutputNames();
    const std::size_t axisIndex = IndexOf(names, kAxisName);
    const std::size_t depthIndex = IndexOf(names, kDepthName);
    CHECK(axisIndex < names.size());
    CHECK(depthIndex < names.size());
    if (axisIndex >= names.size() || depthIndex >= names.size()) return;

    const std::string inputName = kInputName;
    const std::vector<std::int64_t> shape{1, static_cast<std::int64_t>(kPoseWidth)};

    // Deterministic median split, independent of the pose.
    const double third = 1.0 / 3.0;
    float ax = 0.0f, ay = 0.0f, az = 0.0f, off = 0.0f, dep = 0.0f;
    CHECK(mock.RunModel2Inference(rows[0].pose.data(), shape, ax, ay, az, off, dep));
    CHECK(std::fabs(ax - third) <= kTolerance);
    CHECK(std::fabs(ay - third) <= kTolerance);
    CHECK(std::fabs(az - third) <= kTolerance);
    CHECK(std::fabs(off - 0.5) <= kTolerance);
    CHECK(std::fabs(dep - 0.5) <= kTolerance);

    const std::span<const float> axisSpan =
        mock.Infer(inputName, rows[5].pose.data(), shape, axisIndex);
    CHECK(axisSpan.size() == kAxisWidth);
    if (axisSpan.size() == kAxisWidth) {
        CHECK(std::fabs(axisSpan[3] - 0.5f) <= kTolerance);
    }

    // Steady state on the mock is allocation-free after warm-up as well.
    float sink = 0.0f;
    bool ok = InferRows(mock, inputName, rows, shape, axisIndex, sink); // warm-up
    CHECK(ok);
    NOSP_EXPECT_NO_ALLOC(ok = InferRows(mock, inputName, rows, shape, axisIndex, sink));
    CHECK(ok);
    NOSP_EXPECT_NO_ALLOC(ok = InferRows(mock, inputName, rows, shape, depthIndex, sink));
    CHECK(ok);

    // The default is unchanged: no mock unless asked, and a missing model
    // still yields nullptr from the factory.
    OnnxSessionConfig defaults;
    CHECK(!defaults.useMockBackend);
    CHECK(OnnxRuntimeBridge::CreateModel2LUTBridge("does-not-exist/nosp_model2_lut.onnx") == nullptr);
}

// D. Feature contract version (model-metadata, model-loading-and-validation): a
// mismatched nosp.feature_contract_version is refused, a missing one still loads.
#ifdef NOSP_ENABLE_ONNXRUNTIME
/// The shipped model's bytes plus one metadata_props entry. Protobuf repeated fields
/// may appear anywhere, so appending ModelProto field 14 (tag 0x72) is a valid edit;
/// each StringStringEntryProto holds key = field 1 and value = field 2.
std::filesystem::path WriteStampedCopy(const std::string& version) {
    std::ifstream in(ModelPath(), std::ios::binary);
    std::string bytes((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    const std::string key = "nosp.feature_contract_version";
    std::string entry;
    entry += '\x0A';
    entry += static_cast<char>(key.size());
    entry += key;
    entry += '\x12';
    entry += static_cast<char>(version.size());
    entry += version;
    bytes += '\x72';
    bytes += static_cast<char>(entry.size());
    bytes += entry;
    const std::filesystem::path out =
        std::filesystem::temp_directory_path() / ("nosp_contract_" + version + ".onnx");
    std::ofstream(out, std::ios::binary) << bytes;
    return out;
}

void TestFeatureContractVersion() {
    // Shipped asset: no key, and it must still load (the warning goes to stderr).
    const std::string shipped = ModelPath().string();
    auto legacy = OnnxRuntimeBridge::CreateModel2LUTBridge(shipped);
    CHECK(legacy != nullptr);
    if (legacy) CHECK(legacy->GetSessionInfo().featureContractVersion.empty());

    // Stamped with this runtime's version: loads, and the stamp is readable.
    const std::filesystem::path matching = WriteStampedCopy(nosp::neural::kFeatureContractVersion);
    auto good = OnnxRuntimeBridge::CreateModel2LUTBridge(matching.string());
    CHECK(good != nullptr);
    if (good) {
        CHECK(good->GetSessionInfo().featureContractVersion == nosp::neural::kFeatureContractVersion);
        CHECK(good->ValidateModel2LUTSignature());
    }

    // Any other version: refused by the constructor and by every factory.
    const std::filesystem::path mismatched = WriteStampedCopy("999");
    CHECK(OnnxRuntimeBridge::CreateModel2LUTBridge(mismatched.string()) == nullptr);
    CHECK(nosp::neural::CreateModel2Bridge(mismatched.string()) == nullptr);
    bool threw = false;
    try {
        OnnxRuntimeBridge bridge(mismatched.string());
    } catch (const std::exception&) {
        threw = true;
    }
    CHECK(threw);

    good.reset();
    std::error_code ec;
    std::filesystem::remove(matching, ec);
    std::filesystem::remove(mismatched, ec);
}
#endif

} // namespace

int main() {
    std::printf("Running ORT bridge reference test...\n");
    std::fflush(nullptr); // warm stdio before any allocation-counting test

    std::vector<ReferenceRow> rows;
    CHECK(LoadFixture(rows));
    CHECK(rows.size() == kRows);
    if (rows.size() != kRows) {
        std::printf("ort_bridge_reference: fixture %s missing or malformed\n",
                    FixturePath().string().c_str());
        return 1;
    }

    TestMockBackend(rows);
    TestReferenceParityAndAllocation(rows);
#ifdef NOSP_ENABLE_ONNXRUNTIME
    TestFeatureContractVersion();
#endif

    std::printf("ort_bridge_reference: %d checks, %d failures\n", g_checks, g_failures);
    return (g_failures == 0 && nosp::test::GetFailureCount() == 0) ? 0 : 1;
}

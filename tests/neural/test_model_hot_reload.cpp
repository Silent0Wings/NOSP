#include "nosp/neural/ModelHotReload.hpp"
#include "nosp/neural/OnnxRuntimeBridge.hpp"
#include "../PerfHarness.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <memory>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
// raylib (via ModelHotReload.hpp -> Core.hpp) declares Rectangle / CloseWindow /
// ShowCursor; only the file API is needed here, so GDI and USER are excluded.
#ifndef NOGDI
#define NOGDI
#endif
#ifndef NOUSER
#define NOUSER
#endif
#include <windows.h>
#endif

using nosp::neural::HotReloadConfig;
using nosp::neural::HotReloadTelemetry;
using nosp::neural::ModelHotReload;
using nosp::neural::OnnxRuntimeBridge;

namespace {

int g_failures = 0;
int g_checks = 0;
// ORT contract tests skipped on a headers/DLL skew; any skip makes main()
// return 77 (CTest SKIP_RETURN_CODE) so a skipped run is never quietly green.
int g_skipped = 0;
/// --perf (perf-budget-tests-serial): the frame-time Done-when is asserted only then.
bool g_perf = false;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

/// Renames `from` over `to` (replacing it). The watcher polls `to`, so a rewrite
/// must never be observable half-written: callers write a sibling and rename it.
/// On Windows this is MoveFileExW with MOVEFILE_REPLACE_EXISTING, which is what the
/// rename-over step needs. A briefly sharing-locked target is retried, not skipped.
bool RenameOverTarget(const std::filesystem::path& from, const std::filesystem::path& to) {
    for (int attempt = 0; attempt < 50; ++attempt) {
#ifdef _WIN32
        if (MoveFileExW(from.c_str(), to.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
            return true;
        }
#else
        std::error_code renameEc;
        std::filesystem::rename(from, to, renameEc);
        if (!renameEc) return true;
#endif
        std::this_thread::sleep_for(std::chrono::milliseconds(10));
    }
    return false;
}

/// Atomically replaces `target` with `bytes`: writes `<target>.tmp` in full (closed
/// before the rename), then renames it over `target`. A polling watcher sees either
/// the old file or the complete new one, never a truncated or partly written model.
bool ReplaceFileAtomically(const std::filesystem::path& target, const std::string& bytes) {
    std::filesystem::path tmp = target;
    tmp += ".tmp";
    {
        std::ofstream out(tmp, std::ios::binary | std::ios::trunc);
        if (!out) return false;
        out.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
        out.close();
        if (!out) return false;
    }
    return RenameOverTarget(tmp, target);
}

void TestLifecycleAndManualTrigger() {
    std::filesystem::path tempDir = std::filesystem::temp_directory_path() / "nosp_test_hotreload";
    std::filesystem::create_directories(tempDir);
    std::filesystem::path dummyModel = tempDir / "test_model.onnx";

    {
        std::ofstream out(dummyModel);
        out << "DUMMY_ONNX_DATA_V1";
    }

    int factoryCallCount = 0;
    auto mockFactory = [&](const std::filesystem::path&) -> std::shared_ptr<OnnxRuntimeBridge> {
        ++factoryCallCount;
        return nullptr; // Factory executed
    };

    ModelHotReload reloader(mockFactory);
    CHECK(!reloader.IsRunning());
    CHECK(!reloader.HasPendingReload());

    HotReloadConfig cfg{
        .modelPath = dummyModel,
        .pollIntervalMs = std::chrono::milliseconds(50)
    };

    CHECK(reloader.Start(cfg));
    CHECK(reloader.IsRunning());

    // Trigger immediate reload
    reloader.TriggerReloadNow();

    // Bounded poll instead of a single fixed sleep: the worker thread only
    // needs to observe the trigger, and a loaded machine can take longer than
    // one 120 ms window, which made this check fail intermittently. Poll up to
    // 10 s (2026-10-28: the test failed once in a loaded full-suite run, 38 s
    // wall, and passed alone in 1.6 s; every bounded wait in this file was
    // widened from 0.5-2 s to ~10 s), then report the real state (a reloader that never invokes the
    // factory is a genuine failure, not a scheduling artifact).
    for (int waitedMs = 0; waitedMs < 10000 && factoryCallCount < 1; waitedMs += 5) {
        std::this_thread::sleep_for(std::chrono::milliseconds(5));
    }
    CHECK(factoryCallCount >= 1);

    reloader.Stop();
    CHECK(!reloader.IsRunning());

    std::filesystem::remove_all(tempDir);
}

void TestFileModificationDetection() {
    std::filesystem::path tempDir = std::filesystem::temp_directory_path() / "nosp_test_hotreload_mod";
    std::filesystem::create_directories(tempDir);
    std::filesystem::path dummyModel = tempDir / "model_auto.onnx";

    {
        std::ofstream out(dummyModel);
        out << "VERSION_1";
    }

    std::atomic<int> reloadVersion{ 0 };
    auto mockFactory = [&](const std::filesystem::path&) -> std::shared_ptr<OnnxRuntimeBridge> {
        reloadVersion++;
        return nullptr;
    };

    ModelHotReload reloader(mockFactory);
    HotReloadConfig cfg{
        .modelPath = dummyModel,
        .pollIntervalMs = std::chrono::milliseconds(40)
    };
    reloader.Start(cfg);

    std::this_thread::sleep_for(std::chrono::milliseconds(80));

    // Modify file: the same content as appending "_UPDATED_V2", written atomically
    // because the watcher is polling dummyModel right now.
    CHECK(ReplaceFileAtomically(dummyModel, "VERSION_1_UPDATED_V2"));
    std::error_code ec;
    auto newTime = std::filesystem::last_write_time(dummyModel, ec) + std::chrono::seconds(2);
    std::filesystem::last_write_time(dummyModel, newTime, ec);

    // Give time for watcher to detect modification
    for (int retry = 0; retry < 500; ++retry) {
        if (reloader.GetTelemetry().reloadCount >= 1 || reloader.GetTelemetry().failedReloadCount >= 1) {
            break;
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(20));
    }

    CHECK(reloader.GetTelemetry().reloadCount >= 1 || reloader.GetTelemetry().failedReloadCount >= 1);

    reloader.Stop();
    std::filesystem::remove_all(tempDir);
}

/// heuristic-cache-validity-audit, adversarial: a rewrite that preserves the
/// file's timestamp (shutil.copy2, `cp -p`, robocopy defaults) must still be
/// detected. The new content differs in size; mtime is restored to its old value.
/// Red-proved 2026-10-14 against the pre-fix code (key = mtime only): no reload
/// was registered (see plan_heuristic_cache_validity_audit.md).
void TestTimestampPreservingRewriteDetected() {
    std::filesystem::path tempDir = std::filesystem::temp_directory_path() / "nosp_test_hotreload_samestamp";
    std::filesystem::create_directories(tempDir);
    std::filesystem::path model = tempDir / "model_samestamp.onnx";
    {
        std::ofstream out(model, std::ios::binary);
        out << "VERSION_1";
    }
    std::error_code ec;
    const auto originalTime = std::filesystem::last_write_time(model, ec);
    CHECK(!ec);

    std::atomic<int> loads{ 0 };
    ModelHotReload reloader([&](const std::filesystem::path&) -> std::shared_ptr<OnnxRuntimeBridge> {
        loads++;
        return nullptr;
    });
    reloader.Start(HotReloadConfig{ .modelPath = model, .pollIntervalMs = std::chrono::milliseconds(40) });
    std::this_thread::sleep_for(std::chrono::milliseconds(80));
    CHECK(loads.load() == 0);  // control: an unchanged file triggers nothing

    // Atomic replace (the watcher is polling `model`); the stamp is restored after
    // the rename so it is the target's stamp that is preserved.
    CHECK(ReplaceFileAtomically(model, "VERSION_2_DIFFERENT_WEIGHTS"));
    std::filesystem::last_write_time(model, originalTime, ec);
    CHECK(!ec);
    CHECK(std::filesystem::last_write_time(model, ec) == originalTime);  // control: stamp preserved

    for (int retry = 0; retry < 500 && loads.load() == 0; ++retry) {
        std::this_thread::sleep_for(std::chrono::milliseconds(20));
    }
    CHECK(loads.load() >= 1);

    reloader.Stop();
    std::filesystem::remove_all(tempDir);
}

/// A bridge that needs no ONNX Runtime and no file, so it works in every build.
std::shared_ptr<OnnxRuntimeBridge> MakeMockBridge() {
    nosp::neural::OnnxSessionConfig config;
    config.modelPath = "mock://hot-reload";
    config.useMockBackend = true;
    return std::make_shared<OnnxRuntimeBridge>(config);
}

/// Polls `done` for up to 10 s (the widened bound every wait in this file uses).
template <typename Done>
bool WaitFor(Done done) {
    for (int waitedMs = 0; waitedMs < 10000 && !done(); waitedMs += 5) {
        std::this_thread::sleep_for(std::chrono::milliseconds(5));
    }
    return done();
}

/// A load that fails twice and then works (ONNX Runtime's error 13 seen by the factory)
/// is retried on later checks, with the old session kept meanwhile. Red-proved against
/// the code before this fix: the stamp was recorded first, so no second attempt came.
void TestTransientFailureIsRetried() {
    const std::filesystem::path tempDir = std::filesystem::temp_directory_path() / "nosp_test_hotreload_retry";
    std::filesystem::create_directories(tempDir);
    const std::filesystem::path model = tempDir / "model_retry.onnx";
    CHECK(ReplaceFileAtomically(model, "VERSION_1"));

    std::atomic<int> loads{ 0 };
    ModelHotReload reloader([&](const std::filesystem::path&) -> std::shared_ptr<OnnxRuntimeBridge> {
        return ++loads <= 2 ? nullptr : MakeMockBridge();
    });
    reloader.Start(HotReloadConfig{ .modelPath = model, .pollIntervalMs = std::chrono::milliseconds(25) });

    std::shared_ptr<OnnxRuntimeBridge> active = MakeMockBridge();
    const OnnxRuntimeBridge* const original = active.get();
    CHECK(ReplaceFileAtomically(model, "VERSION_2_LONGER"));

    CHECK(WaitFor([&] { return reloader.GetTelemetry().failedReloadCount >= 1; }));
    CHECK(WaitFor([&] { return reloader.HasPendingReload(); }));
    CHECK(loads.load() == 3);
    CHECK(active.get() == original);  // nothing swapped before the frame boundary
    CHECK(reloader.CheckAndApplySwap(active));
    CHECK(active.get() != original);

    const HotReloadTelemetry telemetry = reloader.GetTelemetry();
    CHECK(telemetry.failedReloadCount == 1);  // one file version, however many attempts
    CHECK(telemetry.loadRetryCount == 2);
    CHECK(telemetry.reloadCount == 1);

    reloader.Stop();
    std::error_code ec;
    std::filesystem::remove_all(tempDir, ec);
}

/// A truly invalid file is refused after a bounded number of attempts, with no retry
/// storm, and the active session survives. A new version gets a fresh budget.
void TestInvalidFileHasBoundedRetries() {
    const std::filesystem::path tempDir = std::filesystem::temp_directory_path() / "nosp_test_hotreload_invalid";
    std::filesystem::create_directories(tempDir);
    const std::filesystem::path model = tempDir / "model_invalid.onnx";
    CHECK(ReplaceFileAtomically(model, "VERSION_1"));

    std::atomic<int> loads{ 0 };
    ModelHotReload reloader([&](const std::filesystem::path&) -> std::shared_ptr<OnnxRuntimeBridge> {
        ++loads;
        throw std::runtime_error("not an onnx graph");
    });
    reloader.Start(HotReloadConfig{ .modelPath = model, .pollIntervalMs = std::chrono::milliseconds(25) });

    std::shared_ptr<OnnxRuntimeBridge> active = MakeMockBridge();
    const OnnxRuntimeBridge* const original = active.get();
    CHECK(ReplaceFileAtomically(model, "INVALID_BYTES"));
    CHECK(WaitFor([&] { return loads.load() >= ModelHotReload::kMaxLoadAttempts; }));

    // Well past the last backoff: the watcher keeps checking and stops loading.
    const std::uint64_t checksAtLimit = reloader.GetTelemetry().checkCount;
    CHECK(WaitFor([&] { return reloader.GetTelemetry().checkCount >= checksAtLimit + 24; }));
    CHECK(loads.load() == ModelHotReload::kMaxLoadAttempts);

    HotReloadTelemetry telemetry = reloader.GetTelemetry();
    CHECK(telemetry.failedReloadCount == 1);
    CHECK(telemetry.loadRetryCount == static_cast<std::uint64_t>(ModelHotReload::kMaxLoadAttempts - 1));
    CHECK(telemetry.lastError == "not an onnx graph");
    CHECK(!reloader.HasPendingReload());
    CHECK(!reloader.CheckAndApplySwap(active));
    CHECK(active.get() == original);

    CHECK(ReplaceFileAtomically(model, "INVALID_BYTES_AGAIN"));
    CHECK(WaitFor([&] { return loads.load() > ModelHotReload::kMaxLoadAttempts; }));
    CHECK(WaitFor([&] { return reloader.GetTelemetry().failedReloadCount == 2; }));

    reloader.Stop();
    std::error_code ec;
    std::filesystem::remove_all(tempDir, ec);
}

#ifdef _WIN32
/// A real sharing lock: while a writer holds the file exclusively the factory is never
/// called, however long the lock lasts. The load happens once the lock is released.
void TestRealFileLockWaits() {
    const std::filesystem::path tempDir = std::filesystem::temp_directory_path() / "nosp_test_hotreload_lock";
    std::filesystem::create_directories(tempDir);
    const std::filesystem::path model = tempDir / "model_lock.onnx";
    CHECK(ReplaceFileAtomically(model, "VERSION_1"));

    std::atomic<int> loads{ 0 };
    ModelHotReload reloader([&](const std::filesystem::path&) -> std::shared_ptr<OnnxRuntimeBridge> {
        ++loads;
        return MakeMockBridge();
    });
    reloader.Start(HotReloadConfig{ .modelPath = model, .pollIntervalMs = std::chrono::milliseconds(25) });

    const HANDLE writer = CreateFileW(model.c_str(), GENERIC_WRITE, 0, nullptr, OPEN_EXISTING,
                                      FILE_ATTRIBUTE_NORMAL, nullptr);
    CHECK(writer != INVALID_HANDLE_VALUE);
    if (writer != INVALID_HANDLE_VALUE) {
        // The stamp changes while the lock is held.
        FILETIME stamp{};
        GetSystemTimeAsFileTime(&stamp);
        stamp.dwHighDateTime += 1;
        CHECK(SetFileTime(writer, nullptr, nullptr, &stamp) != 0);

        CHECK(WaitFor([&] { return reloader.GetTelemetry().lockedCheckCount >= 4; }));
        CHECK(loads.load() == 0);
        CHECK(!reloader.HasPendingReload());
        CloseHandle(writer);

        CHECK(WaitFor([&] { return reloader.HasPendingReload(); }));
        CHECK(loads.load() == 1);
        const HotReloadTelemetry telemetry = reloader.GetTelemetry();
        CHECK(telemetry.reloadCount == 1);
        CHECK(telemetry.failedReloadCount == 0);
    }

    reloader.Stop();
    std::error_code ec;
    std::filesystem::remove_all(tempDir, ec);
}
#endif

// --- Model 2 LUT ONNX contract (backlog model2-onnx-contract-update) --------
//
// This target compiles src/neural/OnnxRuntimeBridge.cpp, so it is where the
// Model 2 output contract is pinned: the checked-in dummy artifact
// assets/neural/nosp_model2_lut.onnx must carry BOTH "axis_offset" (pre-existing)
// and "view_depth_distance" (added by model2-depth-output), and the runtime
// must actually read the new output through RunModel2Inference. Only runs when
// the build links ONNX Runtime; without it the bridge is a stub and the
// session-dependent checks are compiled out.

#ifdef NOSP_ENABLE_ONNXRUNTIME

#include <onnxruntime_c_api.h>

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

// Probe the DLL's advertised API version BEFORE constructing any Ort::Env or
// Ort::Session. The headers shipped in external/onnxruntime declare
// ORT_API_VERSION 30 while an older runtime DLL (e.g. ORT 1.17.1 from
// C:\Windows\system32, which shadows the bundled DLL unless a copy sits next
// to the test executable) only provides API versions up to 17;
// OrtGetApiBase()->GetApi(30) then returns null and the first session
// construction dereferences it (access violation). This header/DLL skew is an
// environment property, so probe it honestly and SKIP with a reason instead of
// crashing the whole CTest run.
bool OrtApiUsable(const char* testName) {
    const OrtApiBase* apiBase = OrtGetApiBase();
    const OrtApi* api = (apiBase != nullptr) ? apiBase->GetApi(ORT_API_VERSION) : nullptr;
    if (api == nullptr) {
        ++g_skipped;
        std::printf(
            "%s: SKIPPED -- loaded onnxruntime DLL %s does not provide "
            "ORT_API_VERSION %d (headers/DLL skew). Contract checks are "
            "environment-dependent and are re-enabled automatically once the headers "
            "and DLL match.\n",
            testName, (apiBase != nullptr) ? apiBase->GetVersionString() : "(none)",
            ORT_API_VERSION);
        return false;
    }
    return true;
}

void TestModel2LUTOnnxContract() {
    if (!OrtApiUsable("TestModel2LUTOnnxContract")) return;

    // The frozen expected-output list (single source of truth in
    // OnnxRuntimeBridge.hpp) pins Model 2's exact output set: "axis_offset"
    // (pre-existing) + "view_depth_distance".
    CHECK(std::size(nosp::neural::kModel2OutputNames) == 2);
    CHECK(std::string(nosp::neural::kModel2OutputNames[0]) == "axis_offset");
    CHECK(std::string(nosp::neural::kModel2OutputNames[1]) == "view_depth_distance");

    const std::filesystem::path root = FindRepoRoot();
    CHECK(!root.empty());
    if (root.empty()) {
        std::fprintf(stderr, "FAIL: repo root with assets/neural/nosp_model2_lut.onnx not found\n");
        return;
    }
    const std::string modelPath = (root / "assets" / "neural" / "nosp_model2_lut.onnx").string();

    // The strict factory validates names + [1, 28]/[1, 4]/[1, 1] shapes + types.
    auto bridge = nosp::neural::CreateModel2Bridge(modelPath);
    CHECK(bridge != nullptr);
    if (bridge == nullptr) return;

    // Output set pinned: "axis_offset" (pre-existing) + "view_depth_distance"
    // (new) and nothing else. The old single-output expectation must no longer
    // match: a Model 2 graph without the depth output is a contract violation.
    CHECK(bridge->ValidateModelSignature(
        { "camera_pose" }, { "axis_offset", "view_depth_distance" }));
    CHECK(!bridge->ValidateModelSignature({ "camera_pose" }, { "axis_offset" }));
    CHECK(bridge->ValidateModel2LUTSignature());
    CHECK(bridge->GetOutputNames().size() == 2);

    const std::vector<std::int64_t> axisShape = bridge->GetOutputShape("axis_offset");
    CHECK(axisShape.size() == 2 && axisShape[1] == 4);
    const std::vector<std::int64_t> depthShape = bridge->GetOutputShape("view_depth_distance");
    CHECK(depthShape.size() == 2 && depthShape[1] == 1);

    // The runtime must READ the new output, not merely accept its name:
    // RunModel2Inference binds both outputs and unpacks the depth value.
    std::array<float, 28> pose{};
    const std::vector<std::int64_t> poseShape{ 1, 28 };
    float axisX = -1.0f;
    float axisY = -1.0f;
    float axisZ = -1.0f;
    float offset = -1.0f;
    float viewDepthDistance = -1.0f;
    CHECK(bridge->RunModel2Inference(pose.data(), poseShape,
                                     axisX, axisY, axisZ, offset, viewDepthDistance));

    CHECK(std::isfinite(axisX) && std::isfinite(axisY) && std::isfinite(axisZ));
    CHECK(std::isfinite(offset) && std::isfinite(viewDepthDistance));
    CHECK(axisX >= 0.0f && axisX <= 1.0f);
    CHECK(axisY >= 0.0f && axisY <= 1.0f);
    CHECK(axisZ >= 0.0f && axisZ <= 1.0f);
    CHECK(offset >= 0.0f && offset <= 1.0f);
    CHECK(std::fabs((axisX + axisY + axisZ) - 1.0f) < 1e-4f); // softmax row
    // The depth head is squashed into the slider band [0.05, 0.95]
    // (VIEW_DEPTH_T_MIN/MAX in tools/training/export_model2_onnx.py and
    // nosp_train.model1; spatial::ClampViewDepthT band on the C++ side).
    CHECK(viewDepthDistance >= 0.05f && viewDepthDistance <= 0.95f);

    // Session order matches export order (axis_offset first). The bindings are
    // name-based, so this is informational and never load-bearing.
    CHECK(bridge->GetOutputNames()[0] == "axis_offset");
    CHECK(bridge->GetOutputNames()[1] == "view_depth_distance");

    // The input contract is enforced: a wrong-width pose vector is refused.
    CHECK(!bridge->RunModel2Inference(pose.data(), { 1, 27 },
                                      axisX, axisY, axisZ, offset, viewDepthDistance));

    // The frozen list is exactly the set the factory validated (one source).
    CHECK(bridge->ValidateModelSignature(
        { "camera_pose" }, nosp::neural::Model2ExpectedOutputs()));

    // The strict LUT factory accepts the same two-output artifact.
    auto lutBridge = OnnxRuntimeBridge::CreateModel2LUTBridge(modelPath);
    CHECK(lutBridge != nullptr);
}

void TestModel1ContractEnforcement() {
    if (!OrtApiUsable("TestModel1ContractEnforcement")) return;

    // Model 1's expected-output set is pinned against the shared frozen list:
    // the real train_model1.py export writes all four tensors (axis_logits /
    // split_offset / view_depth_distance / mode_logits — the split-mode head of
    // `view-depth-mode-classification-head`).
    const std::vector<std::string> model1Outputs = nosp::neural::Model1ExpectedOutputs();
    CHECK(model1Outputs.size() == 4);
    CHECK(model1Outputs[0] == "axis_logits");
    CHECK(model1Outputs[1] == "split_offset");
    CHECK(model1Outputs[2] == "view_depth_distance");
    CHECK(model1Outputs[3] == "mode_logits");

    const std::filesystem::path root = FindRepoRoot();
    CHECK(!root.empty());
    if (root.empty()) return;
    const std::string modelPath = (root / "assets" / "neural" / "nosp_model2_lut.onnx").string();

    // The checked-in artifact is Model 2's two-output graph: it must NOT
    // satisfy Model 1's four-output contract (negative pin of the exact-count
    // validation CreateModel1Bridge performs).
    CHECK(nosp::neural::CreateModel1Bridge(modelPath) == nullptr);

    try {
        OnnxRuntimeBridge bridge(modelPath);
        CHECK(!bridge.ValidateModelSignature(
            { "camera_pose" }, nosp::neural::Model1ExpectedOutputs()));

        // RunModel1Inference binds the four Model 1 outputs BY NAME; a graph
        // without them must be refused rather than decoded from wrong slots.
        std::array<float, 28> pose{};
        const std::vector<std::int64_t> poseShape{ 1, 28 };
        float axisLogitX = -1.0f;
        float axisLogitY = -1.0f;
        float axisLogitZ = -1.0f;
        float splitOffset = -1.0f;
        float viewDepthDistance = -1.0f;
        std::array<float, 4> modeLogits{};
        CHECK(!bridge.RunModel1Inference(pose.data(), poseShape,
                                         axisLogitX, axisLogitY, axisLogitZ,
                                         splitOffset, viewDepthDistance,
                                         modeLogits));
    } catch (const std::exception& e) {
        std::fprintf(stderr,
                     "FAIL TestModel1ContractEnforcement: bridge construction threw: %s\n",
                     e.what());
        CHECK(false);
    }
}

// Positive binding of the four-output Model 1 contract, `mode_logits` included.
// No Model 1 artifact is checked in (assets/neural ships Model 2 only), so one
// is probed, first hit wins:
//   1. $NOSP_MODEL1_ONNX (verification override),
//   2. <repo>/build-w1-bridge/nosp_model1_mode_smoke.onnx (generated via
//      tools/training/train_model1.py --synthetic --epochs 1 --out-onnx),
//   3. <repo>/assets/neural/nosp_model1_general.onnx (a future checked-in one).
// The test adapts to the artifact's INPUT name and binds outputs BY NAME, so it
// stays green before and after the `pose_features` -> `camera_pose` input-name
// reconciliation. RunModel1Inference's full decode additionally runs when the
// artifact's input is "camera_pose" (that API feeds exactly that name).
void TestModel1ModeBinding() {
    if (!OrtApiUsable("TestModel1ModeBinding")) return;

    const std::filesystem::path root = FindRepoRoot();
    CHECK(!root.empty());
    if (root.empty()) return;

    std::filesystem::path modelPath;
    if (const char* overridePath = std::getenv("NOSP_MODEL1_ONNX")) {
        modelPath = overridePath;
    }
    const std::filesystem::path candidates[] = {
        root / "build-w1-bridge" / "nosp_model1_mode_smoke.onnx",
        root / "assets" / "neural" / "nosp_model1_general.onnx",
    };
    for (const auto& candidate : candidates) {
        if (modelPath.empty() && std::filesystem::exists(candidate)) {
            modelPath = candidate;
        }
    }
    if (modelPath.empty() || !std::filesystem::exists(modelPath)) {
        std::printf("TestModel1ModeBinding: skipped (no Model 1 artifact; generate with "
                    "tools/training/train_model1.py --synthetic --epochs 1 "
                    "--out-onnx build-w1-bridge/nosp_model1_mode_smoke.onnx)\n");
        return;
    }

    try {
        OnnxRuntimeBridge bridge(modelPath.string());
        if (!bridge.IsInitialized()) {
            std::fprintf(stderr,
                         "FAIL TestModel1ModeBinding: bridge failed to load %s\n",
                         modelPath.string().c_str());
            CHECK(false);
            return;
        }

        // The frozen four-output list must validate EXACTLY against the graph
        // (exact-count), whatever the graph's input is called.
        const std::vector<std::string>& inputNames = bridge.GetInputNames();
        CHECK(inputNames.size() == 1);
        CHECK(bridge.ValidateModelSignature({ inputNames[0] },
                                            nosp::neural::Model1ExpectedOutputs()));
        const std::vector<std::string>& outputNames = bridge.GetOutputNames();
        CHECK(outputNames.size() == 4);

        // Bind BY NAME in session order, exactly like RunModel1Inference and
        // OnnxSplitPredictor do: "mode_logits" must land in its own fixed
        // stack buffer, never in a discard slot.
        std::array<float, 3> axisLogits{};
        std::array<float, 1> splitOffset{};
        std::array<float, 1> viewDepth{};
        std::array<float, 4> modeLogits{};
        std::vector<float*> buffers;
        std::vector<std::size_t> sizes;
        for (const std::string& name : outputNames) {
            if (name == nosp::neural::kModel1OutputNames[0]) {
                buffers.push_back(axisLogits.data()); sizes.push_back(axisLogits.size());
            } else if (name == nosp::neural::kModel1OutputNames[1]) {
                buffers.push_back(splitOffset.data()); sizes.push_back(splitOffset.size());
            } else if (name == nosp::neural::kModel1OutputNames[2]) {
                buffers.push_back(viewDepth.data()); sizes.push_back(viewDepth.size());
            } else if (name == nosp::neural::kModel1OutputNames[3]) {
                buffers.push_back(modeLogits.data()); sizes.push_back(modeLogits.size());
            } else {
                buffers.push_back(nullptr); sizes.push_back(0);
            }
        }

        // The pose width comes from the graph's own input shape ([1, dim]; a
        // dynamic batch dim reads back as -1 and is pinned to 1 for the run).
        const std::vector<std::int64_t> inputShape = bridge.GetInputShape(inputNames[0]);
        CHECK(inputShape.size() == 2);
        CHECK(inputShape.size() != 2 || inputShape[0] == 1 || inputShape[0] == -1);
        CHECK(inputShape.size() != 2 || inputShape[1] > 0);
        if (inputShape.size() != 2 || inputShape[1] <= 0) return;
        std::vector<float> pose(static_cast<std::size_t>(inputShape[1]), 0.0f);
        const std::vector<std::int64_t> poseShape{ 1, inputShape[1] };

        CHECK(bridge.RunInferenceZeroAllocation(inputNames[0], pose.data(),
                                                poseShape, buffers, sizes));
        for (float value : modeLogits) {
            CHECK(std::isfinite(value));
        }
        CHECK(std::isfinite(splitOffset[0]));
        CHECK(std::isfinite(viewDepth[0]));

        // Decode contract: argmax over the 4 raw logits, ties keep the lowest
        // index, so the class always lands in [0, 3].
        int bestMode = -1;
        for (int i = 0; i < 4; ++i) {
            if (bestMode < 0 ||
                modeLogits[static_cast<std::size_t>(i)] >
                    modeLogits[static_cast<std::size_t>(bestMode)]) {
                bestMode = i;
            }
        }
        CHECK(bestMode >= 0 && bestMode <= 3);

        // RunModel1Inference feeds exactly "camera_pose", so its full decode
        // (including the new mode out-param) only succeeds once the export
        // input name is reconciled to that (owned by a sibling entry). Run it
        // when the artifact already matches; otherwise pin the refusal.
        float axisLogitX = -1.0f;
        float axisLogitY = -1.0f;
        float axisLogitZ = -1.0f;
        float splitOffsetOut = -1.0f;
        float viewDepthDistance = -1.0f;
        std::array<float, 4> modeOut{};
        const bool fullDecode = bridge.RunModel1Inference(
            pose.data(), poseShape, axisLogitX, axisLogitY, axisLogitZ,
            splitOffsetOut, viewDepthDistance, modeOut);
        if (inputNames[0] == "camera_pose") {
            CHECK(fullDecode);
            CHECK(modeOut == modeLogits);
            std::printf("TestModel1ModeBinding: RunModel1Inference full decode incl. "
                        "mode_logits (PASS)\n");
        } else {
            CHECK(!fullDecode);
            std::printf("TestModel1ModeBinding: RunModel1Inference full decode deferred "
                        "(artifact input is \"%s\"; the API feeds \"camera_pose\")\n",
                        inputNames[0].c_str());
        }
        std::printf("TestModel1ModeBinding: 4-output by-name binding + mode argmax "
                    "decode over %s (PASS)\n", modelPath.string().c_str());
    } catch (const std::exception& e) {
        std::fprintf(stderr, "FAIL TestModel1ModeBinding: threw: %s\n", e.what());
        CHECK(false);
    }
}

// model-hot-reload `background-session-build` + Done-when, on the real Model 2
// LUT artifact. The reloader's factory is the strict CreateModel2LUTBridge, so a
// rewrite that fails validation is refused and the active session survives.
// Frames: a fixed 2 ms spin budget plus one real inference plus the swap check;
// a hitch is any frame the swap (or releasing the old session) pushes past
// 2x the median. Rewrites happen at frames 60 and 140 of 220.
void TestValidatedSwapFrameTimes() {
    if (!OrtApiUsable("TestValidatedSwapFrameTimes")) return;
    const std::filesystem::path root = FindRepoRoot();
    CHECK(!root.empty());
    if (root.empty()) return;
    const std::filesystem::path src = root / "assets" / "neural" / "nosp_model2_lut.onnx";
    const std::filesystem::path dir = std::filesystem::temp_directory_path() / "nosp_hot_reload_frames";
    std::error_code ec;
    std::filesystem::remove_all(dir, ec);
    std::filesystem::create_directories(dir, ec);
    const std::filesystem::path live = dir / "model.onnx";
    std::filesystem::copy_file(src, live, std::filesystem::copy_options::overwrite_existing, ec);
    CHECK(!ec);

    std::shared_ptr<OnnxRuntimeBridge> active = OnnxRuntimeBridge::CreateModel2LUTBridge(live.string());
    CHECK(active != nullptr);
    if (!active) return;
    {   // Warm the initially deployed session too (an engine does so at load).
        std::array<float, 28> warm{};
        float ax = 0, ay = 0, az = 0, off = 0, vd = 0;
        (void)active->RunModel2Inference(warm.data(), { 1, 28 }, ax, ay, az, off, vd);
    }

    // The factory runs on the watcher thread: it validates AND warms the session up
    // (one inference), so the frame thread's first Run on the new model is not the
    // ORT first-run setup (measured 2026-10-16: without it the swap frames were the
    // worst frames, up to 4.3 ms against a 2 ms budget).
    ModelHotReload reloader([](const std::filesystem::path& p) -> std::shared_ptr<OnnxRuntimeBridge> {
        std::shared_ptr<OnnxRuntimeBridge> b = OnnxRuntimeBridge::CreateModel2LUTBridge(p.string());
        if (b) {
            std::array<float, 28> warm{};
            float ax = 0, ay = 0, az = 0, off = 0, vd = 0;
            (void)b->RunModel2Inference(warm.data(), { 1, 28 }, ax, ay, az, off, vd);
        }
        return b;
    });
    HotReloadConfig cfg;
    cfg.modelPath = live;
    cfg.pollIntervalMs = std::chrono::milliseconds(25);
    reloader.Start(cfg);

    std::string modelBytes;
    {
        std::ifstream in(src, std::ios::binary);
        modelBytes.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
    }
    CHECK(!modelBytes.empty());
    auto rewrite = [&](bool valid) {
        // Written fresh, as an exporter does: the OS stamps the file at native
        // precision. (copy_file keeps the source mtime on Windows, and MinGW's
        // last_write_time setter truncates to whole seconds, so two rewrites within
        // one second would carry identical stamps.) Both the valid and the invalid
        // rewrite go through the sibling-then-rename path, so the watcher never
        // parses a half-written model.
        CHECK(ReplaceFileAtomically(live, valid ? modelBytes : std::string("not an onnx graph")));
    };

    constexpr int kFrames = 220;
    const auto budget = std::chrono::microseconds(2000);
    std::array<float, 28> pose{};
    pose[0] = 1.0f;
    const std::vector<std::int64_t> poseShape{ 1, 28 };
    std::vector<double> frameMs;
    frameMs.reserve(kFrames);
    int swaps = 0;
    int inferFailures = 0;
    std::array<int, 4> swapFrames{ -1, -1, -1, -1 };
    for (int f = 0; f < kFrames; ++f) {
        if (f == 60 || f == 140) rewrite(true);
        const auto t0 = std::chrono::steady_clock::now();
        if (reloader.CheckAndApplySwap(active)) {
            if (swaps < 4) swapFrames[static_cast<std::size_t>(swaps)] = f;
            ++swaps;
        }
        float ax = 0, ay = 0, az = 0, off = 0, vd = 0;
        if (!active->RunModel2Inference(pose.data(), poseShape, ax, ay, az, off, vd)) ++inferFailures;
        while (std::chrono::steady_clock::now() - t0 < budget) {
        }
        frameMs.push_back(std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count());
        if (f == 100 || f == 180) {
            // Give the watcher time to build both sessions inside the run: wait
            // only while this rewrite's swap is neither applied nor pending (a
            // fast session build has often swapped already, e.g. at frame 80).
            const int expectedSwaps = (f == 100) ? 1 : 2;
            for (int w = 0; w < 2000 && swaps < expectedSwaps && !reloader.HasPendingReload(); ++w) {
                std::this_thread::sleep_for(std::chrono::milliseconds(5));
            }
        }
    }
    std::vector<double> sorted = frameMs;
    std::sort(sorted.begin(), sorted.end());
    const double median = sorted[sorted.size() / 2];
    const double worst = sorted.back();
    const int worstFrame = static_cast<int>(std::max_element(frameMs.begin(), frameMs.end()) - frameMs.begin());
    std::printf("TestValidatedSwapFrameTimes: worst frame #%d; swaps applied at frames %d, %d\n",
                worstFrame, swapFrames[0], swapFrames[1]);
    const HotReloadTelemetry afterLoop = reloader.GetTelemetry();
    std::printf("TestValidatedSwapFrameTimes: watcher checks %llu, sessions built %llu, failed %llu\n",
                static_cast<unsigned long long>(afterLoop.checkCount),
                static_cast<unsigned long long>(afterLoop.reloadCount),
                static_cast<unsigned long long>(afterLoop.failedReloadCount));
    CHECK(swaps == 2);
    CHECK(inferFailures == 0);
    // model-hot-reload Done-when: "a model swap causes no frame over 2x the median".
    // Gated on each swap frame and the 3 frames after it (owner decision 2026-10-16):
    // the worst frame of the whole run is reported, not gated, because a frame far
    // from any swap (measured: 5.4 ms at frame #34, swaps at 101 / 181) is OS
    // scheduling noise, not the swap.
    double worstSwapWindow = 0.0;
    for (int k = 0; k < swaps && k < 4; ++k) {
        for (int f = swapFrames[static_cast<std::size_t>(k)]; f >= 0 && f <= swapFrames[static_cast<std::size_t>(k)] + 3 &&
                                                              f < kFrames; ++f) {
            worstSwapWindow = std::max(worstSwapWindow, frameMs[static_cast<std::size_t>(f)]);
        }
    }
    std::printf("TestValidatedSwapFrameTimes: worst frame in the swap windows %.3f ms (gated), worst overall "
                "%.3f ms (reported)\n", worstSwapWindow, worst);
    if (g_perf) CHECK(worstSwapWindow <= 2.0 * median); // wall clock: perf only

    // A rewrite that fails the strict contract is refused: no pending swap, the
    // failure is counted, and the active session still infers.
    const std::uint64_t failedBefore = reloader.GetTelemetry().failedReloadCount;
    rewrite(false);
    for (int w = 0; w < 2000 && reloader.GetTelemetry().failedReloadCount == failedBefore; ++w) {
        std::this_thread::sleep_for(std::chrono::milliseconds(5));
    }
    CHECK(reloader.GetTelemetry().failedReloadCount == failedBefore + 1);
    CHECK(!reloader.HasPendingReload());
    CHECK(!reloader.CheckAndApplySwap(active));
    float ax = 0, ay = 0, az = 0, off = 0, vd = 0;
    CHECK(active->RunModel2Inference(pose.data(), poseShape, ax, ay, az, off, vd));
    reloader.Stop();
    std::filesystem::remove_all(dir, ec);

    std::printf("TestValidatedSwapFrameTimes: %d frames, %d swaps, median %.3f ms, worst %.3f ms "
                "(limit 2x median = %.3f ms); invalid rewrite refused, old session kept (%s)\n",
                kFrames, swaps, median, worst, 2.0 * median,
                (swaps == 2 && (!g_perf || worstSwapWindow <= 2.0 * median)) ? "PASS" : "FAIL");
}

#else // !NOSP_ENABLE_ONNXRUNTIME

void TestValidatedSwapFrameTimes() {
    std::printf("TestValidatedSwapFrameTimes: skipped (ONNX Runtime not linked in this build)\n");
}

void TestModel2LUTOnnxContract() {
    std::printf("TestModel2LUTOnnxContract: skipped (ONNX Runtime not linked in this build)\n");
}

void TestModel1ContractEnforcement() {
    std::printf("TestModel1ContractEnforcement: skipped (ONNX Runtime not linked in this build)\n");
}

void TestModel1ModeBinding() {
    std::printf("TestModel1ModeBinding: skipped (ONNX Runtime not linked in this build)\n");
}

#endif // NOSP_ENABLE_ONNXRUNTIME

} // namespace

int main(int argc, char** argv) {
    g_perf = nosp::test::HasPerfFlag(argc, argv);
    std::printf("=== ModelHotReload Unit Tests ===\n");
    TestLifecycleAndManualTrigger();
    TestFileModificationDetection();
    TestTimestampPreservingRewriteDetected();
    TestTransientFailureIsRetried();
    TestInvalidFileHasBoundedRetries();
#ifdef _WIN32
    TestRealFileLockWaits();
#endif
    TestModel2LUTOnnxContract();
    TestModel1ContractEnforcement();
    TestModel1ModeBinding();
    TestValidatedSwapFrameTimes();

    std::printf("Summary: %d checks, %d failures, %d skipped\n", g_checks, g_failures, g_skipped);
    if (g_failures != 0) return 1;
    return g_skipped == 0 ? 0 : 77;
}

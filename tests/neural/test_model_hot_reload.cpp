#include "nosp/neural/ModelHotReload.hpp"

#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <thread>

using nosp::neural::HotReloadConfig;
using nosp::neural::ModelHotReload;
using nosp::neural::OnnxRuntimeBridge;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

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

    // Wait a brief moment for worker thread to process
    std::this_thread::sleep_for(std::chrono::milliseconds(120));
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

    // Modify file
    {
        std::ofstream out(dummyModel, std::ios::app);
        out << "_UPDATED_V2";
    }
    std::error_code ec;
    auto newTime = std::filesystem::last_write_time(dummyModel, ec) + std::chrono::seconds(2);
    std::filesystem::last_write_time(dummyModel, newTime, ec);

    // Give time for watcher to detect modification
    for (int retry = 0; retry < 25; ++retry) {
        if (reloader.GetTelemetry().reloadCount >= 1 || reloader.GetTelemetry().failedReloadCount >= 1) {
            break;
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(20));
    }

    CHECK(reloader.GetTelemetry().reloadCount >= 1 || reloader.GetTelemetry().failedReloadCount >= 1);

    reloader.Stop();
    std::filesystem::remove_all(tempDir);
}

} // namespace

int main() {
    std::printf("=== ModelHotReload Unit Tests ===\n");
    TestLifecycleAndManualTrigger();
    TestFileModificationDetection();

    std::printf("Summary: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}

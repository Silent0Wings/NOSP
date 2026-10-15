#pragma once

#include "nosp/neural/OnnxRuntimeBridge.hpp"

#include <atomic>
#include <chrono>
#include <cstdint>
#include <filesystem>
#include <functional>
#include <memory>
#include <mutex>
#include <string>
#include <thread>

namespace nosp::neural {

/// Configuration for model hot reloading.
struct HotReloadConfig {
    std::filesystem::path modelPath;
    std::chrono::milliseconds pollIntervalMs{ 100 };
    bool autoStart = true;
};

/// Telemetry metrics for hot-reloading operations.
struct HotReloadTelemetry {
    std::uint64_t checkCount = 0;
    std::uint64_t reloadCount = 0;
    std::uint64_t failedReloadCount = 0;
    std::string lastError;
};

/// Non-blocking, thread-safe runtime hot-reloader for neural models.
/// Monitors on-disk ONNX artifacts, loads new sessions asynchronously
/// in the background, and atomically swaps pointers at frame boundaries.
class ModelHotReload {
public:
    using BridgeFactory = std::function<std::shared_ptr<OnnxRuntimeBridge>(const std::filesystem::path&)>;

    explicit ModelHotReload(BridgeFactory factory = nullptr);
    ~ModelHotReload();

    ModelHotReload(const ModelHotReload&) = delete;
    ModelHotReload& operator=(const ModelHotReload&) = delete;

    /// Start file monitoring background thread.
    bool Start(HotReloadConfig config);

    /// Stop file monitoring thread and release resources.
    void Stop() noexcept;

    /// Whether the background watcher is currently active.
    [[nodiscard]] bool IsRunning() const noexcept { return isRunning_.load(); }

    /// Whether a newly compiled background model is ready for atomic swap.
    [[nodiscard]] bool HasPendingReload() const noexcept { return hasPendingReload_.load(); }

    /// Apply atomic swap at frame boundary.
    /// If a pending reload exists, replaces activeBridge with the candidate bridge.
    /// Returns true if a swap was performed.
    bool CheckAndApplySwap(std::shared_ptr<OnnxRuntimeBridge>& activeBridge) noexcept;

    /// Manually trigger a background reload check immediately.
    void TriggerReloadNow();

    /// Get telemetry stats.
    [[nodiscard]] HotReloadTelemetry GetTelemetry() const noexcept;

private:
    void WatcherLoop();

    BridgeFactory factory_;
    HotReloadConfig config_;

    std::atomic<bool> isRunning_{ false };
    std::atomic<bool> hasPendingReload_{ false };
    std::atomic<bool> manualTrigger_{ false };

    std::shared_ptr<OnnxRuntimeBridge> candidateBridge_;
    mutable std::mutex bridgeMutex_;

    // Change key = (size, mtime): mtime alone misses timestamp-preserving
    // rewrites (shutil.copy2, `cp -p`, robocopy). Residual, accepted as Bounded:
    // a rewrite with identical size AND identical mtime but different bytes
    // (heuristic-cache-validity-audit; TriggerReloadNow() covers it).
    std::filesystem::file_time_type lastWriteTime_{};
    std::uintmax_t lastFileSize_ = 0;
    HotReloadTelemetry telemetry_;
    mutable std::mutex telemetryMutex_;

    std::thread watcherThread_;
};

} // namespace nosp::neural

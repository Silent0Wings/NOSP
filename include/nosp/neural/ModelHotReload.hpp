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
    /// File versions (or manual triggers) whose first load failed. A version retried
    /// later is not counted again, so a refused file adds exactly one.
    std::uint64_t failedReloadCount = 0;
    std::uint64_t loadRetryCount = 0;  ///< Later attempts after a failed load of the same version
    std::uint64_t lockedCheckCount = 0; ///< Checks that found the changed file locked and did not try to load it
    std::string lastError;
};

/// Non-blocking, thread-safe runtime hot-reloader for neural models.
/// Monitors on-disk ONNX artifacts, loads new sessions asynchronously
/// in the background, and atomically swaps pointers at frame boundaries.
///
/// A file's stamp is recorded before it is loaded, so a load failure needs its own
/// retry path. While another process holds the file open for writing (a transient
/// lock, Windows error 13 from ONNX Runtime), every later check waits, without calling
/// the factory, until the lock is gone. A load that fails on a readable file is retried
/// at most kMaxLoadAttempts times per file version, on checks 1, 2, 4 and 8 later, then
/// refused until the file changes again. The active session is kept throughout.
class ModelHotReload {
public:
    /// Runs on the watcher thread. It should validate the model (e.g. the strict
    /// CreateModel*Bridge factories) AND run one warm-up inference: an ORT session's
    /// first Run does its lazy setup, which otherwise lands on the frame that first
    /// uses the swapped-in model (measured 2026-10-16, Model 2 LUT, 2 ms frames:
    /// unwarmed swap frames reached 3.0-4.3 ms; warmed, 30 / 30 runs stayed <= 2.59 ms).
    using BridgeFactory = std::function<std::shared_ptr<OnnxRuntimeBridge>(const std::filesystem::path&)>;

    /// Factory calls allowed for one file version whose load keeps failing.
    static constexpr int kMaxLoadAttempts = 5;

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
    /// The bridge a swap replaced: the frame thread only moves it here and the
    /// watcher thread releases it on its next poll, so session destruction never
    /// lands on a frame. (Not the measured hitch -- that was the new session's first
    /// Run; see BridgeFactory.)
    std::shared_ptr<OnnxRuntimeBridge> retiredBridge_;
    mutable std::mutex bridgeMutex_;

    // Change key = (size, mtime): mtime alone misses timestamp-preserving
    // rewrites (shutil.copy2, `cp -p`, robocopy). Residual, accepted as Bounded:
    // a rewrite with identical size AND identical mtime but different bytes
    // (heuristic-cache-validity-audit; TriggerReloadNow() covers it).
    // The mtime is read at the filesystem's native precision (100 ns on
    // Windows via GetFileAttributesExW): MinGW's std::filesystem::last_write_time
    // reports whole seconds, which missed same-size rewrites within one second
    // (hot-reload-second-swap-missed, 2026-10-16).
    std::uint64_t lastWriteStamp_ = 0;
    std::uintmax_t lastFileSize_ = 0;
    HotReloadTelemetry telemetry_;
    mutable std::mutex telemetryMutex_;

    std::thread watcherThread_;
};

} // namespace nosp::neural

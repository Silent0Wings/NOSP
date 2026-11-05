#include "nosp/neural/ModelHotReload.hpp"

#include <chrono>

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
// raylib (via OnnxRuntimeBridge.hpp) declares Rectangle / CloseWindow / ShowCursor;
// only the file API is needed here, so GDI and USER are excluded.
#ifndef NOGDI
#define NOGDI
#endif
#ifndef NOUSER
#define NOUSER
#endif
#include <windows.h>
#endif

namespace nosp::neural {
namespace {

/// (mtime, size) change key at the filesystem's native precision. MinGW's
/// std::filesystem::last_write_time reports whole seconds, so a same-size
/// rewrite within one second looked unchanged; Windows reads the 100 ns
/// FILETIME directly. Returns false when the file cannot be stat'ed.
bool ReadFileStamp(const std::filesystem::path& path, std::uint64_t& stamp, std::uintmax_t& size) noexcept {
#ifdef _WIN32
    WIN32_FILE_ATTRIBUTE_DATA data{};
    if (!GetFileAttributesExW(path.c_str(), GetFileExInfoStandard, &data)) return false;
    stamp = (static_cast<std::uint64_t>(data.ftLastWriteTime.dwHighDateTime) << 32) |
            data.ftLastWriteTime.dwLowDateTime;
    size = (static_cast<std::uintmax_t>(data.nFileSizeHigh) << 32) | data.nFileSizeLow;
    return true;
#else
    std::error_code ec;
    const auto t = std::filesystem::last_write_time(path, ec);
    if (ec) return false;
    const std::uintmax_t s = std::filesystem::file_size(path, ec);
    if (ec) return false;
    stamp = static_cast<std::uint64_t>(t.time_since_epoch().count());
    size = s;
    return true;
#endif
}

/// True while another process's handle stops a reader from opening the file: the
/// transient lock behind ONNX Runtime's "system error number 13". The share mode is
/// the one ONNX Runtime opens model files with, so a writer that still has the file
/// open counts as a lock. A missing file is not a lock: the factory reports that one.
/// POSIX has no mandatory lock to wait for.
bool IsFileLockedForRead(const std::filesystem::path& path) noexcept {
#ifdef _WIN32
    const HANDLE handle = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING,
                                      FILE_ATTRIBUTE_NORMAL, nullptr);
    if (handle != INVALID_HANDLE_VALUE) {
        CloseHandle(handle);
        return false;
    }
    const DWORD error = GetLastError();
    return error == ERROR_SHARING_VIOLATION || error == ERROR_LOCK_VIOLATION || error == ERROR_ACCESS_DENIED;
#else
    (void)path;
    return false;
#endif
}

} // namespace

ModelHotReload::ModelHotReload(BridgeFactory factory)
    : factory_(std::move(factory)) {
    if (!factory_) {
        factory_ = [](const std::filesystem::path& p) -> std::shared_ptr<OnnxRuntimeBridge> {
            try {
                return std::make_shared<OnnxRuntimeBridge>(p.string());
            } catch (...) {
                return nullptr;
            }
        };
    }
}

ModelHotReload::~ModelHotReload() {
    Stop();
}

bool ModelHotReload::Start(HotReloadConfig config) {
    Stop();

    config_ = std::move(config);

    lastWriteStamp_ = 0;
    lastFileSize_ = 0;
    (void)ReadFileStamp(config_.modelPath, lastWriteStamp_, lastFileSize_);

    isRunning_.store(true);
    watcherThread_ = std::thread(&ModelHotReload::WatcherLoop, this);
    return true;
}

void ModelHotReload::Stop() noexcept {
    isRunning_.store(false);
    if (watcherThread_.joinable()) {
        watcherThread_.join();
    }
}

void ModelHotReload::TriggerReloadNow() {
    manualTrigger_.store(true);
}

HotReloadTelemetry ModelHotReload::GetTelemetry() const noexcept {
    std::lock_guard<std::mutex> lock(telemetryMutex_);
    return telemetry_;
}

void ModelHotReload::WatcherLoop() {
    // Retry state of the current file version, owned by this thread.
    bool waitingForLock = false;   // the changed file was locked: try on the next check
    int failedAttempts = 0;        // factory calls that failed for this version
    int checksUntilRetry = 0;      // > 0: a retry is scheduled; doubles after each failure

    while (isRunning_.load()) {
        const auto slice = std::chrono::milliseconds(25);
        auto elapsed = std::chrono::milliseconds(0);
        while (isRunning_.load() && elapsed < config_.pollIntervalMs) {
            std::this_thread::sleep_for(slice);
            elapsed += slice;
        }

        if (!isRunning_.load()) break;

        {
            // Release a swapped-out session here, off the frame thread.
            std::shared_ptr<OnnxRuntimeBridge> retired;
            {
                std::lock_guard<std::mutex> lock(bridgeMutex_);
                retired = std::move(retiredBridge_);
            }
        }

        {
            std::lock_guard<std::mutex> lock(telemetryMutex_);
            telemetry_.checkCount++;
        }

        bool shouldReload = manualTrigger_.exchange(false);

        std::uint64_t currentStamp = 0;
        std::uintmax_t currentSize = 0;
        if (ReadFileStamp(config_.modelPath, currentStamp, currentSize) &&
            (currentStamp != lastWriteStamp_ || currentSize != lastFileSize_)) {
            shouldReload = true;
            lastWriteStamp_ = currentStamp;
            lastFileSize_ = currentSize;
        }

        // A new version or a manual trigger starts over with a full retry budget.
        if (shouldReload) {
            failedAttempts = 0;
            checksUntilRetry = 0;
        } else if (waitingForLock) {
            shouldReload = true;
        } else if (checksUntilRetry > 0 && --checksUntilRetry == 0) {
            shouldReload = true;
            std::lock_guard<std::mutex> lock(telemetryMutex_);
            telemetry_.loadRetryCount++;
        }

        if (shouldReload) {
            // Settle time to ensure file flush is complete
            std::this_thread::sleep_for(std::chrono::milliseconds(30));

            waitingForLock = IsFileLockedForRead(config_.modelPath);
            if (waitingForLock) {
                std::lock_guard<std::mutex> lock(telemetryMutex_);
                telemetry_.lockedCheckCount++;
                telemetry_.lastError = "Model file is locked; retrying on the next check";
                continue;
            }

            std::string loadError;
            try {
                auto newBridge = factory_(config_.modelPath);
                if (newBridge) {
                    {
                        std::lock_guard<std::mutex> lock(bridgeMutex_);
                        candidateBridge_ = newBridge;
                        hasPendingReload_.store(true);
                    }
                    {
                        std::lock_guard<std::mutex> lock(telemetryMutex_);
                        telemetry_.reloadCount++;
                    }
                    failedAttempts = 0;
                    checksUntilRetry = 0;
                } else {
                    loadError = "Factory returned null bridge";
                }
            } catch (const std::exception& e) {
                loadError = e.what();
            }

            if (!loadError.empty()) {
                ++failedAttempts;
                // Backoff of 1, 2, 4, 8 checks, then no retry until the file changes.
                checksUntilRetry = failedAttempts < kMaxLoadAttempts ? 1 << (failedAttempts - 1) : 0;
                std::lock_guard<std::mutex> lock(telemetryMutex_);
                if (failedAttempts == 1) telemetry_.failedReloadCount++;
                telemetry_.lastError = std::move(loadError);
            }
        }
    }
}

bool ModelHotReload::CheckAndApplySwap(std::shared_ptr<OnnxRuntimeBridge>& activeBridge) noexcept {
    if (!hasPendingReload_.load()) {
        return false;
    }

    std::lock_guard<std::mutex> lock(bridgeMutex_);
    if (candidateBridge_) {
        // Keep the old session alive past this frame: the watcher thread drops it.
        retiredBridge_ = std::move(activeBridge);
        activeBridge = std::move(candidateBridge_);
        hasPendingReload_.store(false);
        return true;
    }

    return false;
}

} // namespace nosp::neural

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

        if (shouldReload) {
            // Settle time to ensure file flush is complete
            std::this_thread::sleep_for(std::chrono::milliseconds(30));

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
                } else {
                    std::lock_guard<std::mutex> lock(telemetryMutex_);
                    telemetry_.failedReloadCount++;
                    telemetry_.lastError = "Factory returned null bridge";
                }
            } catch (const std::exception& e) {
                std::lock_guard<std::mutex> lock(telemetryMutex_);
                telemetry_.failedReloadCount++;
                telemetry_.lastError = e.what();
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

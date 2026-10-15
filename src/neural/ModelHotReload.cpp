#include "nosp/neural/ModelHotReload.hpp"

#include <chrono>

namespace nosp::neural {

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

    std::error_code ec;
    if (std::filesystem::exists(config_.modelPath, ec)) {
        lastWriteTime_ = std::filesystem::last_write_time(config_.modelPath, ec);
        lastFileSize_ = std::filesystem::file_size(config_.modelPath, ec);
    }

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
            std::lock_guard<std::mutex> lock(telemetryMutex_);
            telemetry_.checkCount++;
        }

        bool shouldReload = manualTrigger_.exchange(false);

        std::error_code ec;
        if (std::filesystem::exists(config_.modelPath, ec)) {
            auto currentWriteTime = std::filesystem::last_write_time(config_.modelPath, ec);
            std::error_code sizeEc;
            const std::uintmax_t currentSize = std::filesystem::file_size(config_.modelPath, sizeEc);
            if (!ec && !sizeEc &&
                (currentWriteTime != lastWriteTime_ || currentSize != lastFileSize_)) {
                shouldReload = true;
                lastWriteTime_ = currentWriteTime;
                lastFileSize_ = currentSize;
            }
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
        activeBridge = std::move(candidateBridge_);
        hasPendingReload_.store(false);
        return true;
    }

    return false;
}

} // namespace nosp::neural

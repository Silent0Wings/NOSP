#pragma once

#include <filesystem>
#include <string>

namespace nosp::benchmark {

/// In-Application RenderDoc integration hook.
/// Supports programmatic and hotkey-triggered GPU frame captures.
/// Safely falls back to no-op when RenderDoc is not injected or available.
class RenderDocHook {
public:
    RenderDocHook() = default;
    ~RenderDocHook();

    RenderDocHook(const RenderDocHook&) = delete;
    RenderDocHook& operator=(const RenderDocHook&) = delete;
    RenderDocHook(RenderDocHook&&) noexcept;
    RenderDocHook& operator=(RenderDocHook&&) noexcept;

    /// Initialize RenderDoc API connection.
    /// Sets capture storage directory template.
    bool Initialize(const std::filesystem::path& captureDirectory = ".ignore/benchmark_results/captures");

    /// Whether RenderDoc API was successfully located and attached.
    [[nodiscard]] bool IsAvailable() const noexcept;

    /// Whether a frame capture is currently in progress.
    [[nodiscard]] bool IsCapturing() const noexcept;

    /// Begin capturing the current graphics frame.
    void StartCapture();

    /// Conclude frame capture and flush to disk.
    void EndCapture();

    /// Trigger a single frame capture for the next frame.
    void TriggerCapture();

    /// Get the path directory where captures are written.
    [[nodiscard]] const std::filesystem::path& GetCaptureDirectory() const noexcept {
        return captureDirectory_;
    }

    /// Shutdown and release dynamic library handles.
    void Shutdown() noexcept;

private:
    void* api_ = nullptr;        // RENDERDOC_API_1_5_0*
    void* moduleHandle_ = nullptr;
    std::filesystem::path captureDirectory_;
    bool isCapturing_ = false;
};

} // namespace nosp::benchmark

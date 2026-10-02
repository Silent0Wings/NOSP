#pragma once

#include "nosp/Core.hpp"

#include <cstddef>
#include <cstdint>
#include <string>

namespace nosp::render {

/// Telemetry metrics payload updated per frame.
struct TelemetryMetrics {
    float fps = 0.0f;                             ///< Instantaneous / averaged frames per second
    double frameTimeMs = 0.0;                     ///< Total frame time in milliseconds
    double queryLatencyUs = 0.0;                  ///< Spatial query latency in microseconds
    double neuralInferenceLatencyUs = 0.0;        ///< Neural ONNX inference latency in microseconds
    std::uint64_t boxTests = 0;                   ///< AABB box intersection tests this frame
    std::uint64_t triTests = 0;                   ///< Triangle intersection tests this frame
    std::size_t visibleInstances = 0;             ///< Number of instances visible in frustum
    std::size_t totalInstances = 0;               ///< Total scene instances
    std::size_t memoryBytes = 0;                  ///< Acceleration structure memory footprint in bytes
    std::string activeBackendName = "None";       ///< Name of active spatial partitioning backend
};

/// Visual styling and layout configuration for HUD overlay.
struct TelemetryOverlayConfig {
    float positionX = 12.0f;                      ///< Top-left X coordinate in viewport pixels
    float positionY = 12.0f;                      ///< Top-left Y coordinate in viewport pixels
    float width = 290.0f;                         ///< HUD card width in pixels
    float padding = 12.0f;                        ///< Card internal padding in pixels
    int fontSize = 14;                            ///< Text font size
    float backgroundAlpha = 0.75f;                ///< Card opacity [0.0, 1.0]
    float smoothingFactor = 0.1f;                 ///< Exponential moving average weight for latencies
    bool visible = true;                          ///< Initial visibility state
};

/// 2D Performance Telemetry Overlay HUD rendered with Raylib.
///
/// Displays real-time rendering statistics, traversal performance, memory usage,
/// and active backend details with exponential moving average (EMA) smoothing.
///
/// Headless-safe: Update, calculations, smoothing, and string formatting execute
/// without an active OpenGL window. Draw() checks IsWindowReady() before rendering.
class TelemetryOverlayHUD {
public:
    explicit TelemetryOverlayHUD(const TelemetryOverlayConfig& config = {});

    /// Ingest latest telemetry metrics and apply EMA smoothing.
    void Update(const TelemetryMetrics& metrics, float dt = 0.016f);

    /// Render 2D telemetry overlay card directly to Raylib window.
    void Draw(int screenWidth, int screenHeight);

    /// Toggle visibility (hotkey F1/H).
    void ToggleVisibility() noexcept;

    /// Set explicit visibility state.
    void SetVisible(bool visible) noexcept;

    /// Check if HUD is currently visible.
    [[nodiscard]] bool IsVisible() const noexcept;

    /// Retrieve smoothed metrics state (for validation and headless test assertions).
    [[nodiscard]] const TelemetryMetrics& GetSmoothedMetrics() const noexcept;

    /// Retrieve active configuration.
    [[nodiscard]] const TelemetryOverlayConfig& GetConfig() const noexcept;

    /// Format summary metrics string for logging or headless test assertions.
    [[nodiscard]] std::string FormatSummaryString() const;

private:
    TelemetryOverlayConfig m_config;
    TelemetryMetrics m_smoothedMetrics;
    bool m_firstUpdate = true;
};

} // namespace nosp::render

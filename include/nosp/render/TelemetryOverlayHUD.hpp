#pragma once

#include "nosp/Core.hpp"

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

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
    std::size_t historySamples = 180;             ///< Rolling samples per graph channel (~3 s at 60 FPS)
    float graphHeight = 34.0f;                    ///< Plot height of each sparkline graph in pixels
    float graphSpacing = 10.0f;                   ///< Vertical gap between consecutive graph plots
    bool showGraphs = true;                       ///< Initial visibility of the rolling-graph panel
};

/// Fixed-capacity ring buffer of recent samples for one graphed metric.
///
/// Push() never allocates after construction. Samples are read back in
/// chronological order: At(0) is the oldest retained sample, At(Size()-1) the
/// newest. Out-of-range access returns 0.0 so headless probes stay safe.
class TelemetryGraphSeries {
public:
    explicit TelemetryGraphSeries(std::size_t capacity = 180);

    /// Append one sample, overwriting the oldest sample once full.
    void Push(double value);

    /// Drop all retained samples.
    void Clear() noexcept;

    [[nodiscard]] std::size_t Size() const noexcept;
    [[nodiscard]] std::size_t Capacity() const noexcept;
    [[nodiscard]] bool Empty() const noexcept;

    /// Chronological sample access; index 0 is the oldest retained sample.
    [[nodiscard]] double At(std::size_t index) const noexcept;

    /// Most recently pushed sample (0.0 when empty).
    [[nodiscard]] double Latest() const noexcept;

    [[nodiscard]] double Min() const noexcept;
    [[nodiscard]] double Max() const noexcept;
    [[nodiscard]] double Mean() const noexcept;

private:
    std::vector<double> m_samples;
    std::size_t m_head = 0;   ///< Next write position in m_samples
    std::size_t m_count = 0;  ///< Number of valid samples currently retained
};

/// 2D Performance Telemetry Overlay HUD rendered with Raylib.
///
/// Displays real-time rendering statistics, traversal performance, memory usage,
/// and active backend details with exponential moving average (EMA) smoothing,
/// plus a rolling sparkline graph panel for frame time (ms), query latency (us),
/// memory consumption (KB), and visible instance counts.
///
/// Headless-safe: Update, calculations, smoothing, and string formatting execute
/// without an active OpenGL window. Draw() checks IsWindowReady() before rendering.
class TelemetryOverlayHUD {
public:
    explicit TelemetryOverlayHUD(const TelemetryOverlayConfig& config = {});

    /// Ingest latest telemetry metrics and apply EMA smoothing.
    /// Raw samples are also appended to the rolling graph histories.
    void Update(const TelemetryMetrics& metrics, float dt = 0.016f);

    /// Render 2D telemetry overlay card and graph panel directly to Raylib window.
    void Draw(int screenWidth, int screenHeight);

    /// Toggle HUD visibility (hotkey F1/H).
    void ToggleVisibility() noexcept;

    /// Set explicit HUD visibility state.
    void SetVisible(bool visible) noexcept;

    /// Check if HUD is currently visible.
    [[nodiscard]] bool IsVisible() const noexcept;

    /// Toggle rolling-graph panel (hotkey G).
    void ToggleGraphs() noexcept;

    /// Set explicit graph panel visibility state.
    void SetGraphsVisible(bool visible) noexcept;

    /// Check if the graph panel is currently shown.
    [[nodiscard]] bool AreGraphsVisible() const noexcept;

    /// Retrieve smoothed metrics state (for validation and headless test assertions).
    [[nodiscard]] const TelemetryMetrics& GetSmoothedMetrics() const noexcept;

    /// Retrieve active configuration.
    [[nodiscard]] const TelemetryOverlayConfig& GetConfig() const noexcept;

    /// Raw per-frame sample histories backing the graph panel.
    /// Values are recorded as pushed: frame time in ms, query latency in us,
    /// memory in KB (bytes / 1024), visible instances as a count.
    [[nodiscard]] const TelemetryGraphSeries& GetFrameTimeHistory() const noexcept;
    [[nodiscard]] const TelemetryGraphSeries& GetQueryLatencyHistory() const noexcept;
    [[nodiscard]] const TelemetryGraphSeries& GetMemoryHistory() const noexcept;
    [[nodiscard]] const TelemetryGraphSeries& GetVisibleCountHistory() const noexcept;

    /// Format summary metrics string for logging or headless test assertions.
    [[nodiscard]] std::string FormatSummaryString() const;

private:
    /// Draw one sparkline graph: statistics row above the plot rect, polyline inside it.
    void DrawGraph(const TelemetryGraphSeries& series, const Rectangle& plotRect,
                   const char* label, const char* unit, Color color) const;

    TelemetryOverlayConfig m_config;
    TelemetryGraphSeries m_frameTimeHistory;
    TelemetryGraphSeries m_queryLatencyHistory;
    TelemetryGraphSeries m_memoryHistory;
    TelemetryGraphSeries m_visibleCountHistory;
    TelemetryMetrics m_smoothedMetrics;
    bool m_showGraphs = true;
    bool m_firstUpdate = true;
};

} // namespace nosp::render

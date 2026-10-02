#include "nosp/render/TelemetryOverlayHUD.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <iomanip>
#include <sstream>

namespace nosp::render {

// -----------------------------------------------------------------------------
// TelemetryGraphSeries — fixed-capacity rolling sample buffer
// -----------------------------------------------------------------------------

TelemetryGraphSeries::TelemetryGraphSeries(std::size_t capacity)
    : m_samples(std::max<std::size_t>(capacity, 1), 0.0) {}

void TelemetryGraphSeries::Push(double value) {
    m_samples[m_head] = value;
    m_head = (m_head + 1) % m_samples.size();
    m_count = std::min(m_count + 1, m_samples.size());
}

void TelemetryGraphSeries::Clear() noexcept {
    m_head = 0;
    m_count = 0;
}

std::size_t TelemetryGraphSeries::Size() const noexcept {
    return m_count;
}

std::size_t TelemetryGraphSeries::Capacity() const noexcept {
    return m_samples.size();
}

bool TelemetryGraphSeries::Empty() const noexcept {
    return m_count == 0;
}

double TelemetryGraphSeries::At(std::size_t index) const noexcept {
    if (index >= m_count) return 0.0;
    const std::size_t start = (m_head + m_samples.size() - m_count) % m_samples.size();
    return m_samples[(start + index) % m_samples.size()];
}

double TelemetryGraphSeries::Latest() const noexcept {
    return Empty() ? 0.0 : At(m_count - 1);
}

double TelemetryGraphSeries::Min() const noexcept {
    if (Empty()) return 0.0;
    double mn = At(0);
    for (std::size_t i = 1; i < m_count; ++i) mn = std::min(mn, At(i));
    return mn;
}

double TelemetryGraphSeries::Max() const noexcept {
    if (Empty()) return 0.0;
    double mx = At(0);
    for (std::size_t i = 1; i < m_count; ++i) mx = std::max(mx, At(i));
    return mx;
}

double TelemetryGraphSeries::Mean() const noexcept {
    if (Empty()) return 0.0;
    double sum = 0.0;
    for (std::size_t i = 0; i < m_count; ++i) sum += At(i);
    return sum / static_cast<double>(m_count);
}

// -----------------------------------------------------------------------------
// TelemetryOverlayHUD
// -----------------------------------------------------------------------------

TelemetryOverlayHUD::TelemetryOverlayHUD(const TelemetryOverlayConfig& config)
    : m_config(config),
      m_frameTimeHistory(config.historySamples),
      m_queryLatencyHistory(config.historySamples),
      m_memoryHistory(config.historySamples),
      m_visibleCountHistory(config.historySamples),
      m_showGraphs(config.showGraphs) {}

void TelemetryOverlayHUD::Update(const TelemetryMetrics& metrics, float dt) {
    (void)dt;

    // Raw per-frame samples feed the rolling graph histories unsmoothed, so
    // spikes stay visible in the plots while the text rows show EMA values.
    m_frameTimeHistory.Push(metrics.frameTimeMs);
    m_queryLatencyHistory.Push(metrics.queryLatencyUs);
    m_memoryHistory.Push(static_cast<double>(metrics.memoryBytes) / 1024.0);
    m_visibleCountHistory.Push(static_cast<double>(metrics.visibleInstances));

    if (m_firstUpdate) {
        m_smoothedMetrics = metrics;
        m_firstUpdate = false;
        return;
    }

    const float alpha = std::clamp(m_config.smoothingFactor, 0.001f, 1.0f);
    m_smoothedMetrics.fps = (1.0f - alpha) * m_smoothedMetrics.fps + alpha * metrics.fps;
    m_smoothedMetrics.frameTimeMs = (1.0 - alpha) * m_smoothedMetrics.frameTimeMs + double(alpha) * metrics.frameTimeMs;
    m_smoothedMetrics.queryLatencyUs = (1.0 - alpha) * m_smoothedMetrics.queryLatencyUs + double(alpha) * metrics.queryLatencyUs;
    m_smoothedMetrics.neuralInferenceLatencyUs = (1.0 - alpha) * m_smoothedMetrics.neuralInferenceLatencyUs + double(alpha) * metrics.neuralInferenceLatencyUs;

    // Direct per-frame counters
    m_smoothedMetrics.boxTests = metrics.boxTests;
    m_smoothedMetrics.triTests = metrics.triTests;
    m_smoothedMetrics.visibleInstances = metrics.visibleInstances;
    m_smoothedMetrics.totalInstances = metrics.totalInstances;
    m_smoothedMetrics.memoryBytes = metrics.memoryBytes;
    m_smoothedMetrics.activeBackendName = metrics.activeBackendName;
}

void TelemetryOverlayHUD::ToggleVisibility() noexcept {
    m_config.visible = !m_config.visible;
}

void TelemetryOverlayHUD::SetVisible(bool visible) noexcept {
    m_config.visible = visible;
}

bool TelemetryOverlayHUD::IsVisible() const noexcept {
    return m_config.visible;
}

void TelemetryOverlayHUD::ToggleGraphs() noexcept {
    m_showGraphs = !m_showGraphs;
}

void TelemetryOverlayHUD::SetGraphsVisible(bool visible) noexcept {
    m_showGraphs = visible;
}

bool TelemetryOverlayHUD::AreGraphsVisible() const noexcept {
    return m_showGraphs;
}

const TelemetryMetrics& TelemetryOverlayHUD::GetSmoothedMetrics() const noexcept {
    return m_smoothedMetrics;
}

const TelemetryOverlayConfig& TelemetryOverlayHUD::GetConfig() const noexcept {
    return m_config;
}

const TelemetryGraphSeries& TelemetryOverlayHUD::GetFrameTimeHistory() const noexcept {
    return m_frameTimeHistory;
}

const TelemetryGraphSeries& TelemetryOverlayHUD::GetQueryLatencyHistory() const noexcept {
    return m_queryLatencyHistory;
}

const TelemetryGraphSeries& TelemetryOverlayHUD::GetMemoryHistory() const noexcept {
    return m_memoryHistory;
}

const TelemetryGraphSeries& TelemetryOverlayHUD::GetVisibleCountHistory() const noexcept {
    return m_visibleCountHistory;
}

std::string TelemetryOverlayHUD::FormatSummaryString() const {
    std::ostringstream ss;
    ss << std::fixed << std::setprecision(1);

    const double cullPct = (m_smoothedMetrics.totalInstances > 0)
        ? (1.0 - (double(m_smoothedMetrics.visibleInstances) / double(m_smoothedMetrics.totalInstances))) * 100.0
        : 0.0;

    ss << "Backend: " << m_smoothedMetrics.activeBackendName << "\n"
       << "FPS: " << m_smoothedMetrics.fps << " (" << std::setprecision(2) << m_smoothedMetrics.frameTimeMs << " ms)\n"
       << "Query Latency: " << std::setprecision(1) << m_smoothedMetrics.queryLatencyUs << " us\n"
       << "Inference: " << m_smoothedMetrics.neuralInferenceLatencyUs << " us\n"
       << "Box Tests: " << m_smoothedMetrics.boxTests << " | Tri Tests: " << m_smoothedMetrics.triTests << "\n"
       << "Visibility: " << m_smoothedMetrics.visibleInstances << " / " << m_smoothedMetrics.totalInstances
       << " (" << cullPct << "% culled)\n"
       << "Memory: " << (m_smoothedMetrics.memoryBytes / 1024) << " KB";

    // Rolling graph window statistics (min / mean / max per channel).
    ss << std::setprecision(1) << "\n"
       << "Graph frame ms: " << m_frameTimeHistory.Min() << " / " << m_frameTimeHistory.Mean()
       << " / " << m_frameTimeHistory.Max() << "\n"
       << "Graph query us: " << m_queryLatencyHistory.Min() << " / " << m_queryLatencyHistory.Mean()
       << " / " << m_queryLatencyHistory.Max() << "\n"
       << "Graph memory KB: " << m_memoryHistory.Min() << " / " << m_memoryHistory.Mean()
       << " / " << m_memoryHistory.Max() << "\n"
       << "Graph visible: " << m_visibleCountHistory.Min() << " / " << m_visibleCountHistory.Mean()
       << " / " << m_visibleCountHistory.Max();

    return ss.str();
}

void TelemetryOverlayHUD::DrawGraph(const TelemetryGraphSeries& series, const Rectangle& plotRect,
                                    const char* label, const char* unit, Color color) const {
    char buf[128];

    // Statistics row directly above the plot.
    const int statsY = static_cast<int>(plotRect.y) - (m_config.fontSize + 2);
    std::snprintf(buf, sizeof(buf), "%s: %.1f %s  (avg %.1f max %.1f)",
                  label, series.Latest(), unit, series.Mean(), series.Max());
    DrawText(buf, static_cast<int>(plotRect.x), statsY, m_config.fontSize, color);

    // Plot backing and frame.
    DrawRectangleRec(plotRect, Fade(BLACK, 0.35f));
    DrawRectangleLinesEx(plotRect, 1.0f, Fade(DARKGRAY, 0.6f));

    const std::size_t n = series.Size();
    if (n == 0) {
        DrawText("no data", static_cast<int>(plotRect.x) + 4,
                 static_cast<int>(plotRect.y + plotRect.height * 0.5f) - m_config.fontSize / 2,
                 m_config.fontSize, Fade(GRAY, 0.7f));
        return;
    }

    const double mn = series.Min();
    const double mx = series.Max();
    const double range = mx - mn;

    // Auto-scaled vertical mapping; flat signals render as a centered line.
    const auto toY = [&](double value) -> float {
        if (range <= 1e-9) return plotRect.y + plotRect.height * 0.5f;
        return plotRect.y + plotRect.height
             - static_cast<float>((value - mn) / range) * plotRect.height;
    };

    if (n == 1) {
        const float y = toY(series.At(0));
        DrawLineV({ plotRect.x, y }, { plotRect.x + plotRect.width, y }, color);
        return;
    }

    // Max / min reference lines (faint) for quick threshold reads.
    const Color ref = Fade(color, 0.25f);
    DrawLineV({ plotRect.x, toY(mx) }, { plotRect.x + plotRect.width, toY(mx) }, ref);
    DrawLineV({ plotRect.x, toY(mn) }, { plotRect.x + plotRect.width, toY(mn) }, ref);

    // Polyline over chronological samples (segment loop keeps drawing alloc-free).
    const float stepX = plotRect.width / static_cast<float>(n - 1);
    Vector2 prev { plotRect.x, toY(series.At(0)) };
    for (std::size_t i = 1; i < n; ++i) {
        const Vector2 cur { plotRect.x + stepX * static_cast<float>(i), toY(series.At(i)) };
        DrawLineV(prev, cur, color);
        prev = cur;
    }

    // Live cursor marker at the newest sample.
    DrawCircleV(prev, 2.0f, color);
}

void TelemetryOverlayHUD::Draw(int screenWidth, int screenHeight) {
    (void)screenWidth;
    (void)screenHeight;

    if (!m_config.visible || !IsWindowReady()) {
        return;
    }

    const int lineSpacing = m_config.fontSize + 6;
    const float textHeight = static_cast<float>(lineSpacing * 7); // title + 6 stat rows

    // Graph panel: one statistics row + plot per channel, separated by gaps.
    const float graphRowHeight = static_cast<float>(m_config.fontSize) + 2.0f + m_config.graphHeight;
    const float graphPanelHeight = m_showGraphs
        ? (4.0f * graphRowHeight + 3.0f * m_config.graphSpacing + m_config.graphSpacing)
        : 0.0f;

    const float height = 2.0f * m_config.padding + textHeight + graphPanelHeight;
    const Rectangle cardRect = {
        m_config.positionX,
        m_config.positionY,
        m_config.width,
        height
    };

    // Semi-transparent background card
    const Color bgColor = Fade(BLACK, m_config.backgroundAlpha);
    DrawRectangleRec(cardRect, bgColor);
    DrawRectangleLinesEx(cardRect, 1.0f, Fade(DARKGRAY, 0.8f));

    int currentY = static_cast<int>(m_config.positionY + m_config.padding);
    const int startX = static_cast<int>(m_config.positionX + m_config.padding);

    // Header title
    DrawText("NOSP PERFORMANCE HUD", startX, currentY, m_config.fontSize, GOLD);
    currentY += lineSpacing;

    // Active Backend
    char buf[128];
    std::snprintf(buf, sizeof(buf), "Backend: %s", m_smoothedMetrics.activeBackendName.c_str());
    DrawText(buf, startX, currentY, m_config.fontSize, RAYWHITE);
    currentY += lineSpacing;

    // FPS & Frame Time
    const Color fpsColor = (m_smoothedMetrics.fps >= 55.0f) ? LIME
                         : (m_smoothedMetrics.fps >= 30.0f) ? YELLOW : RED;
    std::snprintf(buf, sizeof(buf), "FPS: %.1f (%.2f ms)", m_smoothedMetrics.fps, m_smoothedMetrics.frameTimeMs);
    DrawText(buf, startX, currentY, m_config.fontSize, fpsColor);
    currentY += lineSpacing;

    // Traversal & Neural Latency
    std::snprintf(buf, sizeof(buf), "Query: %.1f us | Infer: %.1f us",
                  m_smoothedMetrics.queryLatencyUs, m_smoothedMetrics.neuralInferenceLatencyUs);
    DrawText(buf, startX, currentY, m_config.fontSize, SKYBLUE);
    currentY += lineSpacing;

    // Box & Tri Tests
    std::snprintf(buf, sizeof(buf), "Tests: %llu box | %llu tri",
                  static_cast<unsigned long long>(m_smoothedMetrics.boxTests),
                  static_cast<unsigned long long>(m_smoothedMetrics.triTests));
    DrawText(buf, startX, currentY, m_config.fontSize, LIGHTGRAY);
    currentY += lineSpacing;

    // Visible Instances & Cull percentage
    const double cullPct = (m_smoothedMetrics.totalInstances > 0)
        ? (1.0 - (double(m_smoothedMetrics.visibleInstances) / double(m_smoothedMetrics.totalInstances))) * 100.0
        : 0.0;
    std::snprintf(buf, sizeof(buf), "Visible: %zu / %zu (%.0f%% culled)",
                  m_smoothedMetrics.visibleInstances, m_smoothedMetrics.totalInstances, cullPct);
    DrawText(buf, startX, currentY, m_config.fontSize, ORANGE);
    currentY += lineSpacing;

    // Memory usage
    std::snprintf(buf, sizeof(buf), "Memory: %zu KB", m_smoothedMetrics.memoryBytes / 1024);
    DrawText(buf, startX, currentY, m_config.fontSize, GRAY);
    currentY += lineSpacing;

    if (!m_showGraphs) {
        return;
    }

    // Rolling sparkline graphs: frame time, query latency, memory, visible count.
    const Rectangle plotRect {
        m_config.positionX + m_config.padding,
        0.0f,
        m_config.width - 2.0f * m_config.padding,
        m_config.graphHeight
    };

    float graphY = static_cast<float>(currentY) + m_config.graphSpacing;

    const auto drawChannel = [&](const TelemetryGraphSeries& series, const char* label,
                                 const char* unit, Color color) {
        Rectangle rect = plotRect;
        rect.y = graphY + static_cast<float>(m_config.fontSize) + 2.0f;
        DrawGraph(series, rect, label, unit, color);
        graphY += graphRowHeight + m_config.graphSpacing;
    };

    drawChannel(m_frameTimeHistory, "Frame time", "ms", YELLOW);
    drawChannel(m_queryLatencyHistory, "Query latency", "us", SKYBLUE);
    drawChannel(m_memoryHistory, "Memory", "KB", LIME);
    drawChannel(m_visibleCountHistory, "Visible", "", ORANGE);
}

} // namespace nosp::render

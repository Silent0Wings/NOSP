#include "nosp/render/TelemetryOverlayHUD.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <iomanip>
#include <sstream>

namespace nosp::render {

TelemetryOverlayHUD::TelemetryOverlayHUD(const TelemetryOverlayConfig& config)
    : m_config(config) {}

void TelemetryOverlayHUD::Update(const TelemetryMetrics& metrics, float dt) {
    (void)dt;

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

const TelemetryMetrics& TelemetryOverlayHUD::GetSmoothedMetrics() const noexcept {
    return m_smoothedMetrics;
}

const TelemetryOverlayConfig& TelemetryOverlayHUD::GetConfig() const noexcept {
    return m_config;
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

    return ss.str();
}

void TelemetryOverlayHUD::Draw(int screenWidth, int screenHeight) {
    (void)screenWidth;
    (void)screenHeight;

    if (!m_config.visible || !IsWindowReady()) {
        return;
    }

    const float height = 180.0f;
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
    const int lineSpacing = m_config.fontSize + 6;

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
}

} // namespace nosp::render

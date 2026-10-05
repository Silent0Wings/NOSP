#include "nosp/render/ViewerPresets.hpp"

#include <cmath>
#include <cstdio>
#include <algorithm>

namespace nosp::render {

// ============================================================================
// OrbitInspectionPreset
// ============================================================================

OrbitInspectionPreset::OrbitInspectionPreset(ViewerSharedContext& context)
    : m_context(context)
{
    ViewpointRadarConfig radarCfg;
    radarCfg.centerX = 110.0f;
    radarCfg.centerY = 110.0f;
    radarCfg.radius = 80.0f;
    m_radar.SetConfig(radarCfg);
}

void OrbitInspectionPreset::Update(float /*dt*/, const Camera3D& camera) {
    m_lastCamera = camera;
    m_radar.UpdateCamera(camera, camera.target);
}

void OrbitInspectionPreset::Draw3D(const Camera3D& /*camera*/) {
    if (!IsWindowReady()) {
        return;
    }

    if (m_context.showGizmos) {
        DrawGrid(10, 1.0f);
        // Split plane indicator
        const Vector3 normal = m_context.activeSplit.GetNormal();
        const float offset = m_context.activeSplit.offset;
        const Vector3 center = { normal.x * offset, normal.y * offset, normal.z * offset };
        DrawCubeWiresV(center, { 2.0f, 2.0f, 2.0f }, Fade(GOLD, 0.4f));
    }
}

void OrbitInspectionPreset::Draw2D(int /*screenWidth*/, int /*screenHeight*/) {
    if (!IsWindowReady()) {
        return;
    }

    m_radar.Draw();

    // Camera pose readout card
    const int cardX = 205;
    const int cardY = 30;
    DrawRectangleRounded(Rectangle{ static_cast<float>(cardX), static_cast<float>(cardY), 240.0f, 90.0f }, 0.2f, 4, Color{ 20, 24, 30, 210 });
    DrawRectangleRoundedLines(Rectangle{ static_cast<float>(cardX), static_cast<float>(cardY), 240.0f, 90.0f }, 0.2f, 4, Color{ 60, 70, 90, 180 });

    char buf[128];
    DrawText("CAMERA ORBIT POSE", cardX + 12, cardY + 10, 12, GOLD);

    std::snprintf(buf, sizeof(buf), "Pos: [%.1f, %.1f, %.1f]", m_lastCamera.position.x, m_lastCamera.position.y, m_lastCamera.position.z);
    DrawText(buf, cardX + 12, cardY + 28, 11, RAYWHITE);

    std::snprintf(buf, sizeof(buf), "Dist: %.2f | FOV: %.1f deg", m_radar.GetCurrentDistance(), m_lastCamera.fovy);
    DrawText(buf, cardX + 12, cardY + 44, 11, LIGHTGRAY);

    const char* axisStr = (m_context.activeSplit.axis == 0) ? "X (YZ Plane)" : (m_context.activeSplit.axis == 1) ? "Y (XZ Plane)" : "Z (XY Plane)";
    std::snprintf(buf, sizeof(buf), "Split: %s @ %.2f", axisStr, m_context.activeSplit.offset);
    DrawText(buf, cardX + 12, cardY + 62, 11, SKYBLUE);
}

void OrbitInspectionPreset::HandleInput() {
    // Presets can handle local keys
}

// ============================================================================
// SpatialPartitionPreset
// ============================================================================

SpatialPartitionPreset::SpatialPartitionPreset(ViewerSharedContext& context)
    : m_context(context)
{
}

void SpatialPartitionPreset::Update(float /*dt*/, const Camera3D& camera) {
    if (m_context.showGizmos) {
        m_gizmoVisualizer.SetFrustum(camera);
        const Vector3 normal = m_context.activeSplit.GetNormal();
        m_gizmoVisualizer.SetSplitPlane({ 0.0f, 0.0f, 0.0f }, normal, 4.0f, 4.0f);
    }
}

void SpatialPartitionPreset::Draw3D(const Camera3D& camera) {
    if (!IsWindowReady()) {
        return;
    }

    if (m_context.showGizmos) {
        m_gizmoVisualizer.Render(camera);
    }
}

void SpatialPartitionPreset::Draw2D(int /*screenWidth*/, int /*screenHeight*/) {
    if (!IsWindowReady()) {
        return;
    }

    const int cardX = 20;
    const int cardY = 30;
    DrawRectangleRounded(Rectangle{ static_cast<float>(cardX), static_cast<float>(cardY), 260.0f, 110.0f }, 0.2f, 4, Color{ 20, 24, 30, 220 });
    DrawRectangleRoundedLines(Rectangle{ static_cast<float>(cardX), static_cast<float>(cardY), 260.0f, 110.0f }, 0.2f, 4, Color{ 60, 80, 100, 180 });

    DrawText("SPATIAL PARTITION STATUS", cardX + 12, cardY + 10, 12, GREEN);

    char buf[128];
    std::snprintf(buf, sizeof(buf), "Backend: %s", m_context.activeBackend.c_str());
    DrawText(buf, cardX + 12, cardY + 28, 12, RAYWHITE);

    const std::size_t vis = m_context.metrics.visibleInstances;
    const std::size_t tot = m_context.metrics.totalInstances;
    const float culledPct = (tot > 0) ? (1.0f - static_cast<float>(vis) / static_cast<float>(tot)) * 100.0f : 0.0f;

    std::snprintf(buf, sizeof(buf), "Visible: %zu / %zu (%.1f%% Culled)", vis, tot, culledPct);
    DrawText(buf, cardX + 12, cardY + 46, 11, LIME);

    std::snprintf(buf, sizeof(buf), "Box Tests: %llu", static_cast<unsigned long long>(m_context.metrics.boxTests));
    DrawText(buf, cardX + 12, cardY + 64, 11, LIGHTGRAY);

    std::snprintf(buf, sizeof(buf), "Memory: %.2f KB", static_cast<double>(m_context.metrics.memoryBytes) / 1024.0);
    DrawText(buf, cardX + 12, cardY + 82, 11, SKYBLUE);
}

void SpatialPartitionPreset::HandleInput() {
}

// ============================================================================
// TelemetryHUDPreset
// ============================================================================

namespace {

TelemetryOverlayConfig MakeHudConfig() {
    TelemetryOverlayConfig cfg;
    cfg.positionX = 20.0f;
    cfg.positionY = 30.0f;
    cfg.width = 320.0f;
    cfg.showGraphs = true;
    return cfg;
}

} // namespace

TelemetryHUDPreset::TelemetryHUDPreset(ViewerSharedContext& context)
    : m_context(context)
    , m_hud(MakeHudConfig())
{
}

void TelemetryHUDPreset::Update(float dt, const Camera3D& /*camera*/) {
    m_context.metrics.activeBackendName = m_context.activeBackend;
    m_hud.Update(m_context.metrics, dt);
}

void TelemetryHUDPreset::Draw3D(const Camera3D& /*camera*/) {
    if (!IsWindowReady()) {
        return;
    }
    if (m_context.showGizmos) {
        DrawGrid(8, 2.0f);
    }
}

void TelemetryHUDPreset::Draw2D(int screenWidth, int screenHeight) {
    if (!IsWindowReady()) {
        return;
    }
    m_hud.Draw(screenWidth, screenHeight);

    if (m_context.captureRequestedCount > 0) {
        DrawRectangle(screenWidth - 240, 20, 220, 28, Color{ 220, 50, 50, 220 });
        DrawText("CAPTURE DISPATCHED [F12]", screenWidth - 230, 26, 12, RAYWHITE);
    }
}

void TelemetryHUDPreset::HandleInput() {
}

// ============================================================================
// ViewerController
// ============================================================================

ViewerController::ViewerController()
    : m_orbitPreset(std::make_unique<OrbitInspectionPreset>(m_context))
    , m_spatialPreset(std::make_unique<SpatialPartitionPreset>(m_context))
    , m_telemetryPreset(std::make_unique<TelemetryHUDPreset>(m_context))
    , m_currentType(ViewerPresetType::ORBIT_INSPECTION)
{
}

void ViewerController::SetPreset(ViewerPresetType type) {
    m_currentType = type;
}

void ViewerController::CyclePreset() {
    int next = (static_cast<int>(m_currentType) + 1) % 3;
    m_currentType = static_cast<ViewerPresetType>(next);
}

ViewerPresetType ViewerController::GetActivePresetType() const noexcept {
    return m_currentType;
}

const char* ViewerController::GetActivePresetName() const noexcept {
    switch (m_currentType) {
        case ViewerPresetType::ORBIT_INSPECTION: return m_orbitPreset->GetName();
        case ViewerPresetType::SPATIAL_PARTITION: return m_spatialPreset->GetName();
        case ViewerPresetType::TELEMETRY_HUD: return m_telemetryPreset->GetName();
    }
    return "Unknown";
}

IViewerPreset* ViewerController::GetActivePreset() noexcept {
    switch (m_currentType) {
        case ViewerPresetType::ORBIT_INSPECTION: return m_orbitPreset.get();
        case ViewerPresetType::SPATIAL_PARTITION: return m_spatialPreset.get();
        case ViewerPresetType::TELEMETRY_HUD: return m_telemetryPreset.get();
    }
    return nullptr;
}

void ViewerController::HandleGlobalInput() {
    if (!IsWindowReady()) {
        return;
    }

    if (IsKeyPressed(KEY_TAB)) {
        CyclePreset();
    }
    if (IsKeyPressed(KEY_ONE)) {
        SetPreset(ViewerPresetType::ORBIT_INSPECTION);
    }
    if (IsKeyPressed(KEY_TWO)) {
        SetPreset(ViewerPresetType::SPATIAL_PARTITION);
    }
    if (IsKeyPressed(KEY_THREE)) {
        SetPreset(ViewerPresetType::TELEMETRY_HUD);
    }
    if (IsKeyPressed(KEY_SPACE)) {
        m_context.isPaused = !m_context.isPaused;
    }
    if (IsKeyPressed(KEY_H)) {
        m_context.showHelp = !m_context.showHelp;
    }
    if (IsKeyPressed(KEY_G)) {
        m_context.showGizmos = !m_context.showGizmos;
    }
    if (IsKeyPressed(KEY_R)) {
        m_context.captureRequestedCount++;
    }

    if (auto* active = GetActivePreset()) {
        active->HandleInput();
    }
}

void ViewerController::Update(float dt, const Camera3D& camera) {
    HandleGlobalInput();
    if (auto* active = GetActivePreset()) {
        active->Update(dt, camera);
    }
}

void ViewerController::Draw3D(const Camera3D& camera) {
    if (auto* active = GetActivePreset()) {
        active->Draw3D(camera);
    }
}

void ViewerController::Draw2D(int screenWidth, int screenHeight) {
    if (!IsWindowReady()) {
        return;
    }

    if (auto* active = GetActivePreset()) {
        active->Draw2D(screenWidth, screenHeight);
    }

    // Top Header Banner
    DrawRectangle(0, 0, screenWidth, 24, Color{ 14, 17, 22, 230 });
    char headerBuf[128];
    std::snprintf(headerBuf, sizeof(headerBuf), "NOSP VIEWER [%s] | State: %s",
                  GetActivePresetName(), m_context.isPaused ? "PAUSED" : "RUNNING");
    DrawText(headerBuf, 12, 6, 12, GOLD);

    // Bottom Help Banner
    if (m_context.showHelp) {
        const int barH = 22;
        const int barY = screenHeight - barH;
        DrawRectangle(0, barY, screenWidth, barH, Color{ 14, 17, 22, 230 });
        DrawText("[TAB / 1-3] Presets | [SPACE] Pause | [G] Gizmos | [H] Help | [R] Capture",
                 12, barY + 5, 11, LIGHTGRAY);
    }
}

} // namespace nosp::render

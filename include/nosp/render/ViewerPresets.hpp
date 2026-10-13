#pragma once

#include "nosp/Core.hpp"
#include "nosp/render/TelemetryOverlayHUD.hpp"
#include "nosp/render/PartitionGizmoVisualizer.hpp"
#include "nosp/render/ViewpointRadar.hpp"

#include <memory>
#include <string>
#include <vector>

namespace nosp::render {

/// Available interactive viewer preset modes.
enum class ViewerPresetType {
    ORBIT_INSPECTION = 0,   ///< Focused target mesh inspection with split plane & radar
    SPATIAL_PARTITION,      ///< Acceleration structure wireframes and culling visualization
    TELEMETRY_HUD           ///< Comprehensive latency sparklines and performance diagnostics
};

/// Abstract interface for modular interactive viewer presets.
class IViewerPreset {
public:
    virtual ~IViewerPreset() = default;

    /// Update internal state per frame.
    virtual void Update(float dt, const Camera3D& camera) = 0;

    /// Render 3D scene elements inside BeginMode3D / EndMode3D block.
    virtual void Draw3D(const Camera3D& camera) = 0;

    /// Render 2D HUD and telemetry overlay elements.
    virtual void Draw2D(int screenWidth, int screenHeight) = 0;

    /// Process keyboard and mouse inputs.
    virtual void HandleInput() = 0;

    [[nodiscard]] virtual ViewerPresetType GetType() const noexcept = 0;
    [[nodiscard]] virtual const char* GetName() const noexcept = 0;
};

/// Shared scene context and telemetry data accessible by presets.
struct ViewerSharedContext {
    SpatialSplit activeSplit{ 0, 0.5f };
    std::string activeBackend = "BruteForce";
    TelemetryMetrics metrics{};
    bool isPaused = false;
    bool showGizmos = true;
    bool showHelp = true;
    std::size_t captureRequestedCount = 0;
};

/// Preset 1: Orbit Inspection Viewer
class OrbitInspectionPreset final : public IViewerPreset {
public:
    explicit OrbitInspectionPreset(ViewerSharedContext& context);

    void Update(float dt, const Camera3D& camera) override;
    void Draw3D(const Camera3D& camera) override;
    void Draw2D(int screenWidth, int screenHeight) override;
    void HandleInput() override;

    [[nodiscard]] ViewerPresetType GetType() const noexcept override { return ViewerPresetType::ORBIT_INSPECTION; }
    [[nodiscard]] const char* GetName() const noexcept override { return "Orbit Inspection"; }

    [[nodiscard]] ViewpointRadar& GetRadar() noexcept { return m_radar; }

private:
    ViewerSharedContext& m_context;
    ViewpointRadar m_radar;
    Camera3D m_lastCamera{};
};

/// Preset 2: Spatial Partitioning Viewer
class SpatialPartitionPreset final : public IViewerPreset {
public:
    explicit SpatialPartitionPreset(ViewerSharedContext& context);

    void Update(float dt, const Camera3D& camera) override;
    void Draw3D(const Camera3D& camera) override;
    void Draw2D(int screenWidth, int screenHeight) override;
    void HandleInput() override;

    [[nodiscard]] ViewerPresetType GetType() const noexcept override { return ViewerPresetType::SPATIAL_PARTITION; }
    [[nodiscard]] const char* GetName() const noexcept override { return "Spatial Partition"; }

    [[nodiscard]] PartitionGizmoVisualizer& GetVisualizer() noexcept { return m_gizmoVisualizer; }

private:
    ViewerSharedContext& m_context;
    PartitionGizmoVisualizer m_gizmoVisualizer;
};

/// Preset 3: Telemetry HUD Viewer
class TelemetryHUDPreset final : public IViewerPreset {
public:
    explicit TelemetryHUDPreset(ViewerSharedContext& context);

    void Update(float dt, const Camera3D& camera) override;
    void Draw3D(const Camera3D& camera) override;
    void Draw2D(int screenWidth, int screenHeight) override;
    void HandleInput() override;

    [[nodiscard]] ViewerPresetType GetType() const noexcept override { return ViewerPresetType::TELEMETRY_HUD; }
    [[nodiscard]] const char* GetName() const noexcept override { return "Telemetry HUD"; }

    [[nodiscard]] TelemetryOverlayHUD& GetHUD() noexcept { return m_hud; }

private:
    ViewerSharedContext& m_context;
    TelemetryOverlayHUD m_hud;
};

/// Unified controller managing active preset lifecycle, hotkeys, and transitions.
class ViewerController {
public:
    ViewerController();

    /// Switch active preset directly.
    void SetPreset(ViewerPresetType type);

    /// Cycle to the next preset in sequence.
    void CyclePreset();

    /// Update active preset and process inputs (runs global input pass once).
    /// Call this once per frame. Do not combine with HandleGlobalInput() in the same frame.
    void Update(float dt, const Camera3D& camera);

    /// Draw active preset 3D layer.
    void Draw3D(const Camera3D& camera);

    /// Draw active preset 2D layer and global help overlay.
    void Draw2D(int screenWidth, int screenHeight);

    /// Handle global hotkeys (TAB, 1-3, SPACE, H, G, R).
    /// Called automatically by Update(). Exposed for split/headless execution.
    void HandleGlobalInput();

    [[nodiscard]] ViewerPresetType GetActivePresetType() const noexcept;
    [[nodiscard]] const char* GetActivePresetName() const noexcept;
    [[nodiscard]] IViewerPreset* GetActivePreset() noexcept;

    [[nodiscard]] ViewerSharedContext& GetContext() noexcept { return m_context; }
    [[nodiscard]] const ViewerSharedContext& GetContext() const noexcept { return m_context; }

private:
    ViewerSharedContext m_context;
    std::unique_ptr<OrbitInspectionPreset> m_orbitPreset;
    std::unique_ptr<SpatialPartitionPreset> m_spatialPreset;
    std::unique_ptr<TelemetryHUDPreset> m_telemetryPreset;
    ViewerPresetType m_currentType = ViewerPresetType::ORBIT_INSPECTION;
};

} // namespace nosp::render

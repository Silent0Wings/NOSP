#pragma once

#include "nosp/Core.hpp"
#include <vector>
#include <span>

namespace nosp::render {

/// Input training sample representing a camera viewpoint and its optimal partitioning axis.
struct RadarSample {
    Vector3 position{ 0.0f, 0.0f, 0.0f }; ///< Viewpoint coordinate in world space
    int bestAxis = 0;                     ///< 0: X, 1: Y, 2: Z
    float score = 1.0f;                   ///< Confidence / quality score [0.0, 1.0]
};

/// 2D projected representation of a 3D spherical viewpoint on the Lambert unit disc.
struct ProjectedPoint {
    float u = 0.0f;                       ///< Horizontal coordinate on disc [-1.0, 1.0]
    float v = 0.0f;                       ///< Vertical coordinate on disc [-1.0, 1.0]
    int bestAxis = 0;                     ///< Optimal axis (0: X, 1: Y, 2: Z)
    float score = 1.0f;                   ///< Viewpoint score
};

/// Configuration for Viewpoint Radar HUD.
struct ViewpointRadarConfig {
    float centerX = 120.0f;               ///< Screen-space X center in pixels
    float centerY = 120.0f;               ///< Screen-space Y center in pixels
    float radius = 90.0f;                 ///< Disc radius in pixels
    float minTrainedRadius = 1.0f;        ///< Minimum valid orbital distance
    float maxTrainedRadius = 10.0f;       ///< Maximum valid orbital distance
    bool visible = true;                  ///< Render visibility flag
    bool showTrainingPoints = true;       ///< Show training density dots
    bool showGrid = true;                 ///< Draw range rings and cardinal axes
    Color backgroundColor{ 18, 22, 28, 220 };
    Color ringColor{ 70, 80, 100, 160 };
    Color axisXColor{ 235, 75, 75, 230 };
    Color axisYColor{ 65, 220, 85, 230 };
    Color axisZColor{ 65, 145, 250, 230 };
    Color cameraConeColor{ 255, 255, 255, 120 };
    Color cameraMarkerColor{ 255, 230, 70, 255 };
    Color warningColor{ 255, 50, 50, 240 };
};

/// Viewpoint Coverage Radar overlay rendering 3D viewpoints on a 2D Lambert azimuthal equal-area disc.
///
/// Features:
/// - True Lambert azimuthal equal-area projection preserving spherical viewpoint distribution density.
/// - Pre-projected zero-allocation drawing for offline training sample density.
/// - Live camera position blip with heading cone and field-of-view sweep.
/// - Real-time out-of-bounds orbital radius detection and HUD warning banner.
/// - Headless-safe: pure mathematical methods and early-exit on !IsWindowReady().
class ViewpointRadar {
public:
    explicit ViewpointRadar(const ViewpointRadarConfig& config = {});

    /// Lambert azimuthal equal-area projection from normalized 3D spherical direction onto 2D unit disc [-1, 1].
    [[nodiscard]] static ProjectedPoint ProjectDirection(const Vector3& dir, int bestAxis = 0, float score = 1.0f) noexcept;

    /// Project a 3D position relative to a target center onto 2D unit disc [-1, 1].
    [[nodiscard]] static ProjectedPoint ProjectPosition(const Vector3& pos, const Vector3& center = { 0.0f, 0.0f, 0.0f },
                                                        int bestAxis = 0, float score = 1.0f) noexcept;

    /// Ingest training viewpoints. Converts to projected coordinates and reserves memory once.
    void SetTrainingSamples(std::span<const RadarSample> samples);

    /// Clear all loaded training samples.
    void ClearTrainingSamples() noexcept;

    /// View pre-projected training samples.
    [[nodiscard]] std::span<const ProjectedPoint> GetProjectedSamples() const noexcept;

    /// Update active camera telemetry (Zero allocations in hot path).
    void UpdateCamera(const Camera3D& camera, const Vector3& target = { 0.0f, 0.0f, 0.0f }) noexcept;

    /// Render radar HUD to active Raylib window. Safe in headless environments.
    void Draw() const;

    /// Out-of-bounds telemetry query.
    [[nodiscard]] bool IsOutOfBounds() const noexcept { return m_outOfBounds; }
    [[nodiscard]] float GetCurrentDistance() const noexcept { return m_cameraDist; }
    [[nodiscard]] ProjectedPoint GetCameraProjection() const noexcept { return m_cameraProj; }
    [[nodiscard]] float GetCameraHeadingAngle() const noexcept { return m_cameraHeading; }

    void SetVisible(bool visible) noexcept { m_config.visible = visible; }
    [[nodiscard]] bool IsVisible() const noexcept { return m_config.visible; }

    void SetConfig(const ViewpointRadarConfig& config) noexcept { m_config = config; }
    [[nodiscard]] const ViewpointRadarConfig& GetConfig() const noexcept { return m_config; }

private:
    ViewpointRadarConfig m_config;
    std::vector<ProjectedPoint> m_projectedSamples;

    // Hot-path state cached per frame without allocation
    ProjectedPoint m_cameraProj;
    float m_cameraDist = 0.0f;
    float m_cameraHeading = 0.0f;
    float m_cameraFov = 45.0f;
    bool m_outOfBounds = false;
};

} // namespace nosp::render

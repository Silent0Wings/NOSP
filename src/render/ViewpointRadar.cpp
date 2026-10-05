#include "nosp/render/ViewpointRadar.hpp"

#include <cmath>
#include <algorithm>

namespace nosp::render {

ViewpointRadar::ViewpointRadar(const ViewpointRadarConfig& config)
    : m_config(config)
{
}

ProjectedPoint ViewpointRadar::ProjectDirection(const Vector3& dir, int bestAxis, float score) noexcept {
    const float len = std::sqrt(dir.x * dir.x + dir.y * dir.y + dir.z * dir.z);
    if (len < 1e-6f) {
        return ProjectedPoint{ 0.0f, 0.0f, bestAxis, score };
    }

    const float x = dir.x / len;
    const float y = std::clamp(dir.y / len, -1.0f, 1.0f);
    const float z = dir.z / len;

    // Lambert Azimuthal Equal-Area projection from North Pole (+Y):
    // r = sqrt((1 - y) / 2)
    const float r = std::sqrt(std::max(0.0f, (1.0f - y) * 0.5f));
    const float xzLen = std::sqrt(x * x + z * z);

    if (xzLen < 1e-6f) {
        // Polar singularities
        if (y < 0.0f) {
            // South pole maps to outer rim (r = 1.0)
            return ProjectedPoint{ 1.0f, 0.0f, bestAxis, score };
        }
        // North pole maps to origin (r = 0.0)
        return ProjectedPoint{ 0.0f, 0.0f, bestAxis, score };
    }

    const float u = r * (x / xzLen);
    const float v = r * (z / xzLen);
    return ProjectedPoint{ u, v, bestAxis, score };
}

ProjectedPoint ViewpointRadar::ProjectPosition(const Vector3& pos, const Vector3& center,
                                               int bestAxis, float score) noexcept {
    const Vector3 rel = { pos.x - center.x, pos.y - center.y, pos.z - center.z };
    return ProjectDirection(rel, bestAxis, score);
}

void ViewpointRadar::SetTrainingSamples(std::span<const RadarSample> samples) {
    m_projectedSamples.clear();
    m_projectedSamples.reserve(samples.size());
    for (const auto& s : samples) {
        m_projectedSamples.push_back(ProjectPosition(s.position, { 0.0f, 0.0f, 0.0f }, s.bestAxis, s.score));
    }
}

void ViewpointRadar::ClearTrainingSamples() noexcept {
    m_projectedSamples.clear();
}

std::span<const ProjectedPoint> ViewpointRadar::GetProjectedSamples() const noexcept {
    return m_projectedSamples;
}

void ViewpointRadar::UpdateCamera(const Camera3D& camera, const Vector3& target) noexcept {
    const Vector3 camRel = { camera.position.x - target.x, camera.position.y - target.y, camera.position.z - target.z };
    m_cameraDist = std::sqrt(camRel.x * camRel.x + camRel.y * camRel.y + camRel.z * camRel.z);
    m_cameraProj = ProjectDirection(camRel);
    m_cameraFov = camera.fovy;

    // Forward direction from camera to target
    const Vector3 fwd = { target.x - camera.position.x, target.y - camera.position.y, target.z - camera.position.z };
    const float fwdLen = std::sqrt(fwd.x * fwd.x + fwd.y * fwd.y + fwd.z * fwd.z);
    if (fwdLen > 1e-6f) {
        m_cameraHeading = std::atan2(fwd.z, fwd.x);
    } else {
        m_cameraHeading = 0.0f;
    }

    m_outOfBounds = (m_cameraDist < m_config.minTrainedRadius || m_cameraDist > m_config.maxTrainedRadius);
}

void ViewpointRadar::Draw() const {
    if (!IsWindowReady() || !m_config.visible) {
        return;
    }

    const int cx = static_cast<int>(m_config.centerX);
    const int cy = static_cast<int>(m_config.centerY);
    const float r = m_config.radius;

    // 1. Radar Background Disc
    DrawCircle(cx, cy, r, m_config.backgroundColor);
    DrawCircleLines(cx, cy, r, m_config.ringColor);

    // 2. Range Rings and Grid Crosshairs
    if (m_config.showGrid) {
        // Equator ring: r_eq = r * sqrt(0.5) ~ 0.7071
        DrawCircleLines(cx, cy, r * 0.70710678f, ColorAlpha(m_config.ringColor, 0.6f));
        // Polar mid-latitude ring: r_mid = r * 0.38268f
        DrawCircleLines(cx, cy, r * 0.38268343f, ColorAlpha(m_config.ringColor, 0.35f));

        // Crosshairs
        DrawLine(cx - static_cast<int>(r), cy, cx + static_cast<int>(r), cy, ColorAlpha(m_config.ringColor, 0.4f));
        DrawLine(cx, cy - static_cast<int>(r), cx, cy + static_cast<int>(r), ColorAlpha(m_config.ringColor, 0.4f));

        // Cardinal markers
        DrawText("+X", cx + static_cast<int>(r) - 16, cy - 6, 9, ColorAlpha(m_config.ringColor, 0.8f));
        DrawText("+Z", cx - 6, cy + static_cast<int>(r) - 12, 9, ColorAlpha(m_config.ringColor, 0.8f));
    }

    // 3. Training Samples Scatter
    if (m_config.showTrainingPoints) {
        for (const auto& pt : m_projectedSamples) {
            const int px = cx + static_cast<int>(pt.u * r);
            const int py = cy + static_cast<int>(pt.v * r);

            Color ptColor = m_config.axisXColor;
            if (pt.bestAxis == 1) {
                ptColor = m_config.axisYColor;
            } else if (pt.bestAxis == 2) {
                ptColor = m_config.axisZColor;
            }

            DrawCircle(px, py, 2.0f, ptColor);
        }
    }

    // 4. Live Camera Marker & Heading Cone
    const float camPx = m_config.centerX + m_cameraProj.u * r;
    const float camPy = m_config.centerY + m_cameraProj.v * r;

    // Heading cone
    const float coneLen = 14.0f;
    const float halfFov = (m_cameraFov * 0.5f) * (3.14159265f / 180.0f);
    const Vector2 pCenter = { camPx, camPy };
    const Vector2 pLeft = {
        camPx + coneLen * std::cos(m_cameraHeading - halfFov),
        camPy + coneLen * std::sin(m_cameraHeading - halfFov)
    };
    const Vector2 pRight = {
        camPx + coneLen * std::cos(m_cameraHeading + halfFov),
        camPy + coneLen * std::sin(m_cameraHeading + halfFov)
    };

    DrawTriangle(pCenter, pLeft, pRight, m_config.cameraConeColor);
    DrawCircle(static_cast<int>(camPx), static_cast<int>(camPy), 3.5f, m_config.cameraMarkerColor);

    // 5. Out-of-Bounds Warning Banner
    if (m_outOfBounds) {
        const Rectangle warnRec = { m_config.centerX - 55.0f, m_config.centerY + r + 6.0f, 110.0f, 18.0f };
        DrawRectangleRounded(warnRec, 0.3f, 4, m_config.warningColor);
        DrawText("OUT OF BOUNDS", static_cast<int>(m_config.centerX - 46.0f), static_cast<int>(m_config.centerY + r + 10.0f), 10, RAYWHITE);
    }
}

} // namespace nosp::render

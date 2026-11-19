#pragma once

// Header-only gizmo overlays for the demos: frustum wireframe from the inverse
// view-projection, sampled viewpoints coloured by best axis, ground-truth vs
// predicted plane at the nearest sampled viewpoint, and the radar's held-out cap.
//
// Header-only on purpose: src/render/*.cpp is in NOSP_CORE_SOURCES, so a new or
// changed .cpp there relinks every binary that links nosp_core. Nothing in nosp_core
// includes this header. PartitionGizmoVisualizer::DrawFrustumWireframe keeps its fixed
// near/far until core is next changed anyway.

#include "nosp/Core.hpp"
#include "raylib.h"
#include "raymath.h"

#include <algorithm>
#include <array>
#include <charconv>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <span>
#include <string>
#include <string_view>
#include <system_error>
#include <vector>

namespace nosp::render {

// --- Frustum from the inverse view-projection ----------------------------------

inline constexpr std::size_t kFrustumWireCorners = 8;
inline constexpr std::size_t kFrustumWireEdges = 12;

/// The camera's view-projection in raylib's convention (v' = v * view * projection).
[[nodiscard]] inline Matrix CameraViewProjection(const Camera3D& camera, float aspect, float nearD, float farD) noexcept {
    const Matrix view = MatrixLookAt(camera.position, camera.target, camera.up);
    const Matrix proj = MatrixPerspective(camera.fovy * DEG2RAD, aspect, nearD, farD);
    return MatrixMultiply(view, proj);
}

/// Unprojects the 8 NDC cube corners through \p invViewProj. Order matches
/// nosp::render::FrustumCorners: 0..3 near (bottom-left, bottom-right, top-right,
/// top-left), 4..7 far, same winding.
[[nodiscard]] inline std::array<Vector3, kFrustumWireCorners> FrustumCornersFromInverseViewProjection(
    const Matrix& invViewProj) noexcept {
    static constexpr float kNdc[kFrustumWireCorners][3] = {
        { -1.0f, -1.0f, -1.0f }, { 1.0f, -1.0f, -1.0f }, { 1.0f, 1.0f, -1.0f }, { -1.0f, 1.0f, -1.0f },
        { -1.0f, -1.0f, 1.0f },  { 1.0f, -1.0f, 1.0f },  { 1.0f, 1.0f, 1.0f },  { -1.0f, 1.0f, 1.0f },
    };
    const Matrix& m = invViewProj;
    std::array<Vector3, kFrustumWireCorners> out{};
    for (std::size_t i = 0; i < kFrustumWireCorners; ++i) {
        const float x = kNdc[i][0];
        const float y = kNdc[i][1];
        const float z = kNdc[i][2];
        const float w = m.m3 * x + m.m7 * y + m.m11 * z + m.m15;
        out[i] = { (m.m0 * x + m.m4 * y + m.m8 * z + m.m12) / w,
                   (m.m1 * x + m.m5 * y + m.m9 * z + m.m13) / w,
                   (m.m2 * x + m.m6 * y + m.m10 * z + m.m14) / w };
    }
    return out;
}

/// The 12 edges of the corner order above: near loop, far loop, connectors.
inline constexpr std::array<std::array<int, 2>, kFrustumWireEdges> kFrustumWireEdgeTable{ {
    { 0, 1 }, { 1, 2 }, { 2, 3 }, { 3, 0 },
    { 4, 5 }, { 5, 6 }, { 6, 7 }, { 7, 4 },
    { 0, 4 }, { 1, 5 }, { 2, 6 }, { 3, 7 },
} };

inline void DrawFrustumWireframeFromCorners(const std::array<Vector3, kFrustumWireCorners>& corners, Color color) {
    for (const auto& edge : kFrustumWireEdgeTable) {
        DrawLine3D(corners[static_cast<std::size_t>(edge[0])], corners[static_cast<std::size_t>(edge[1])], color);
    }
}

// --- Sampled viewpoints --------------------------------------------------------

/// One sampled viewpoint with its dataset label, and a model's prediction if any.
/// Positions and plane offsets are mesh-relative, in units of the mesh's largest AABB
/// extent, so they scale with LoadDemoBunnyNormalized's framing.
struct GizmoSample {
    std::uint32_t viewId = 0;
    Vector3 position{ 0.0f, 0.0f, 0.0f };
    int bestAxis = 0;       ///< 0: X, 1: Y, 2: Z
    float bestOffset = 0.0f;
    int predAxis = -1;      ///< -1: no prediction for this view
    float predOffset = 0.0f;
};

[[nodiscard]] inline Color BestAxisColor(int axis) noexcept {
    switch (axis) {
        case 0: return Color{ 235, 75, 75, 255 };
        case 1: return Color{ 65, 220, 85, 255 };
        default: return Color{ 65, 145, 250, 255 };
    }
}

/// Index of the sample nearest \p position; when \p predictedOnly, only samples with a
/// prediction count. Returns -1 when nothing qualifies.
[[nodiscard]] inline int NearestSampleIndex(std::span<const GizmoSample> samples, const Vector3& position,
                                            float scale, bool predictedOnly) noexcept {
    int best = -1;
    float bestDist = 0.0f;
    for (std::size_t i = 0; i < samples.size(); ++i) {
        if (predictedOnly && samples[i].predAxis < 0) continue;
        const float d = Vector3DistanceSqr(Vector3Scale(samples[i].position, scale), position);
        if (best < 0 || d < bestDist) {
            best = static_cast<int>(i);
            bestDist = d;
        }
    }
    return best;
}

inline void DrawOrbitSamplePoints(std::span<const GizmoSample> samples, float scale, float pointSize) {
    for (const GizmoSample& s : samples) {
        DrawCube(Vector3Scale(s.position, scale), pointSize, pointSize, pointSize, BestAxisColor(s.bestAxis));
    }
}

/// Four corners of the square of half-size \p halfSize on the plane axis = offset.
[[nodiscard]] inline std::array<Vector3, 4> AxisPlaneCorners(int axis, float offset, float halfSize) noexcept {
    const float h = halfSize;
    switch (axis) {
        case 0: return { { { offset, -h, -h }, { offset, h, -h }, { offset, h, h }, { offset, -h, h } } };
        case 1: return { { { -h, offset, -h }, { h, offset, -h }, { h, offset, h }, { -h, offset, h } } };
        default: return { { { -h, -h, offset }, { h, -h, offset }, { h, h, offset }, { -h, h, offset } } };
    }
}

/// Translucent two-sided quad with an opaque outline.
inline void DrawAxisPlaneQuad(int axis, float offset, float halfSize, Color color, float alpha) {
    const std::array<Vector3, 4> c = AxisPlaneCorners(axis, offset, halfSize);
    Color fill = color;
    fill.a = static_cast<unsigned char>(255.0f * alpha);
    DrawTriangle3D(c[0], c[1], c[2], fill);
    DrawTriangle3D(c[0], c[2], c[3], fill);
    DrawTriangle3D(c[2], c[1], c[0], fill);
    DrawTriangle3D(c[3], c[2], c[0], fill);
    for (std::size_t i = 0; i < c.size(); ++i) {
        DrawLine3D(c[i], c[(i + 1) % c.size()], color);
    }
}

inline constexpr std::string_view kGizmoSamplesHeader = "view_id,x,y,z,best_axis,best_offset,pred_axis,pred_offset";

namespace gizmo_detail {

/// Next comma-separated field of \p line, advancing it.
inline std::string_view NextField(std::string_view& line) noexcept {
    const std::size_t comma = line.find(',');
    const std::string_view field = line.substr(0, comma);
    line = (comma == std::string_view::npos) ? std::string_view{} : line.substr(comma + 1);
    return field;
}

template <typename T>
[[nodiscard]] inline bool ParseWhole(std::string_view text, T& out) noexcept {
    if (text.empty()) return false;
    const char* last = text.data() + text.size();
    const auto [ptr, ec] = std::from_chars(text.data(), last, out);
    return ec == std::errc() && ptr == last;
}

} // namespace gizmo_detail

/// Parses the CSV written by tools/training/export_gizmo_samples.py. Lines starting
/// with '#' are comments; pred_axis and pred_offset are empty when a view has no
/// prediction. Returns false with \p err set on any malformed line: a bad file is
/// refused, never partly drawn.
[[nodiscard]] inline bool ParseGizmoSamplesCsv(std::string_view text, std::vector<GizmoSample>& out, std::string& err) {
    using gizmo_detail::NextField;
    using gizmo_detail::ParseWhole;
    out.clear();
    bool sawHeader = false;
    std::size_t lineNo = 0;
    while (!text.empty()) {
        const std::size_t eol = text.find('\n');
        std::string_view line = text.substr(0, eol);
        text = (eol == std::string_view::npos) ? std::string_view{} : text.substr(eol + 1);
        ++lineNo;
        if (!line.empty() && line.back() == '\r') line.remove_suffix(1);
        if (line.empty() || line.front() == '#') continue;
        if (!sawHeader) {
            if (line != kGizmoSamplesHeader) {
                err = "header is not '" + std::string(kGizmoSamplesHeader) + "'";
                return false;
            }
            sawHeader = true;
            continue;
        }
        GizmoSample s;
        bool ok = ParseWhole(NextField(line), s.viewId);
        ok = ok && ParseWhole(NextField(line), s.position.x);
        ok = ok && ParseWhole(NextField(line), s.position.y);
        ok = ok && ParseWhole(NextField(line), s.position.z);
        ok = ok && ParseWhole(NextField(line), s.bestAxis);
        ok = ok && ParseWhole(NextField(line), s.bestOffset);
        if (ok) {
            const std::string_view pa = NextField(line);
            const std::string_view po = NextField(line);
            if (pa.empty() != po.empty()) {
                ok = false;
            } else if (!pa.empty()) {
                ok = ParseWhole(pa, s.predAxis) && ParseWhole(po, s.predOffset) && s.predAxis >= 0 && s.predAxis <= 2;
            }
        }
        ok = ok && line.empty() && s.bestAxis >= 0 && s.bestAxis <= 2;
        if (!ok) {
            err = "line " + std::to_string(lineNo) + " is malformed";
            return false;
        }
        out.push_back(s);
    }
    if (!sawHeader) {
        err = "no header";
        return false;
    }
    if (out.empty()) {
        err = "no samples";
        return false;
    }
    return true;
}

/// Reads and parses a samples file. See ParseGizmoSamplesCsv.
[[nodiscard]] inline bool LoadGizmoSamplesCsv(const char* path, std::vector<GizmoSample>& out, std::string& err) {
    std::FILE* f = std::fopen(path, "rb");
    if (f == nullptr) {
        err = std::string("cannot open ") + path;
        return false;
    }
    std::string text;
    char buf[65536];
    std::size_t n = 0;
    while ((n = std::fread(buf, 1, sizeof(buf), f)) > 0) text.append(buf, n);
    std::fclose(f);
    return ParseGizmoSamplesCsv(text, out, err);
}

// --- Radar: held-out cap -------------------------------------------------------

/// Default of tools/training/dataset_preprocessor.py's cap_holdout split: the test set
/// is every view whose unit direction has y > 0.7.
inline constexpr float kHeldOutCapY = 0.7f;

/// Lambert radius (unit disc, ViewpointRadar::ProjectDirection) of the latitude y = capY.
[[nodiscard]] inline float LambertRadiusOfLatitude(float capY) noexcept {
    return std::sqrt(std::max(0.0f, (1.0f - capY) * 0.5f));
}

/// True when \p position, seen from \p center, lies inside the held-out cap: the model
/// was not trained on that direction, so its answer there is an extrapolation.
[[nodiscard]] inline bool IsInHeldOutCap(const Vector3& position, const Vector3& center, float capY) noexcept {
    const Vector3 rel = Vector3Subtract(position, center);
    const float len = Vector3Length(rel);
    return len > 1e-6f && rel.y / len > capY;
}

/// Draws the cap boundary on a radar disc centred at (centerX, centerY) of pixel radius \p radius.
inline void DrawHeldOutCapBoundary(float centerX, float centerY, float radius, float capY, Color color) {
    DrawCircleLines(static_cast<int>(centerX), static_cast<int>(centerY), radius * LambertRadiusOfLatitude(capY), color);
}

} // namespace nosp::render

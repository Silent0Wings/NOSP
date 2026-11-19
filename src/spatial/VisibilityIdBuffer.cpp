#include "nosp/spatial/VisibilityIdBuffer.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <limits>

namespace nosp::spatial {

namespace {

struct ViewVert {
    double x, y, z;
};

struct ScreenVert {
    double X, Y, invZ;
};

constexpr double kPi = 3.14159265358979323846;

[[nodiscard]] ViewVert ToView(const Vector3& v, const ViewFrame& f) noexcept {
    const double dx = double(v.x) - f.eye.x;
    const double dy = double(v.y) - f.eye.y;
    const double dz = double(v.z) - f.eye.z;
    return { dx * f.right.x + dy * f.right.y + dz * f.right.z,
             dx * f.up.x + dy * f.up.y + dz * f.up.z,
             dx * f.forward.x + dy * f.forward.y + dz * f.forward.z };
}

/// Sutherland-Hodgman against one z plane. keepGreater: keep z >= plane.
[[nodiscard]] int ClipZ(const ViewVert* in, int n, ViewVert* out, double plane,
                        bool keepGreater) noexcept {
    int m = 0;
    for (int i = 0; i < n; ++i) {
        const ViewVert& a = in[i];
        const ViewVert& b = in[(i + 1) % n];
        const double da = keepGreater ? a.z - plane : plane - a.z;
        const double db = keepGreater ? b.z - plane : plane - b.z;
        if (da >= 0.0) out[m++] = a;
        if ((da >= 0.0) != (db >= 0.0)) {
            const double t = da / (da - db);
            out[m++] = { a.x + t * (b.x - a.x), a.y + t * (b.y - a.y), plane };
        }
    }
    return m;
}

/// Top-left style ownership of a pixel centre lying exactly on edge a->b.
/// The two triangles sharing an edge traverse it in opposite directions
/// (both are re-oriented to positive area), so exactly one of them owns it.
[[nodiscard]] bool OwnsEdge(double dx, double dy) noexcept {
    return dy > 0.0 || (dy == 0.0 && dx < 0.0);
}

void RasterTriangle(ScreenVert v0, ScreenVert v1, ScreenVert v2, std::uint32_t id,
                    std::uint32_t R, IdBufferView& out) noexcept {
    double area = (v1.X - v0.X) * (v2.Y - v0.Y) - (v1.Y - v0.Y) * (v2.X - v0.X);
    if (!(std::abs(area) > 0.0) || !std::isfinite(area)) return;
    if (area < 0.0) {
        std::swap(v1, v2);
        area = -area;
    }
    const double minX = std::min({ v0.X, v1.X, v2.X });
    const double maxX = std::max({ v0.X, v1.X, v2.X });
    const double minY = std::min({ v0.Y, v1.Y, v2.Y });
    const double maxY = std::max({ v0.Y, v1.Y, v2.Y });
    const double lastPix = double(R) - 1.0;
    const double fx0 = std::max(0.0, std::ceil(minX - 0.5));
    const double fx1 = std::min(lastPix, std::floor(maxX - 0.5));
    const double fy0 = std::max(0.0, std::ceil(minY - 0.5));
    const double fy1 = std::min(lastPix, std::floor(maxY - 0.5));
    if (fx0 > fx1 || fy0 > fy1) return;
    const auto x0 = static_cast<std::uint32_t>(fx0);
    const auto x1 = static_cast<std::uint32_t>(fx1);
    const auto y0 = static_cast<std::uint32_t>(fy0);
    const auto y1 = static_cast<std::uint32_t>(fy1);

    // Edge e_i is opposite vertex i: e0 = v1->v2, e1 = v2->v0, e2 = v0->v1.
    const double e0dx = v2.X - v1.X, e0dy = v2.Y - v1.Y;
    const double e1dx = v0.X - v2.X, e1dy = v0.Y - v2.Y;
    const double e2dx = v1.X - v0.X, e2dy = v1.Y - v0.Y;
    const bool own0 = OwnsEdge(e0dx, e0dy);
    const bool own1 = OwnsEdge(e1dx, e1dy);
    const bool own2 = OwnsEdge(e2dx, e2dy);
    const double invArea = 1.0 / area;

    for (std::uint32_t py = y0; py <= y1; ++py) {
        const double Py = double(py) + 0.5;
        for (std::uint32_t px = x0; px <= x1; ++px) {
            const double Px = double(px) + 0.5;
            const double w0 = e0dx * (Py - v1.Y) - e0dy * (Px - v1.X);
            const double w1 = e1dx * (Py - v2.Y) - e1dy * (Px - v2.X);
            const double w2 = e2dx * (Py - v0.Y) - e2dy * (Px - v0.X);
            if (w0 < 0.0 || w1 < 0.0 || w2 < 0.0) continue;
            if ((w0 == 0.0 && !own0) || (w1 == 0.0 && !own1) || (w2 == 0.0 && !own2)) continue;
            const double invZ = (w0 * v0.invZ + w1 * v1.invZ + w2 * v2.invZ) * invArea;
            if (!(invZ > 0.0)) continue;
            const float z = static_cast<float>(1.0 / invZ);
            const std::size_t p = std::size_t(py) * R + px;
            if (z < out.depth[p] || (z == out.depth[p] && id < out.ids[p])) {
                out.depth[p] = z;
                out.ids[p] = id;
            }
        }
    }
}

[[nodiscard]] bool RenderImpl(std::span<const Triangle> tris, const std::uint8_t* include,
                              const ViewFrame& frame, const IdBufferConfig& cfg,
                              IdBufferView out) noexcept {
    const std::uint32_t R = cfg.resolution;
    const std::size_t need = std::size_t(R) * R;
    const std::size_t clearIds = std::min(out.ids.size(), need);
    const std::size_t clearDepth = std::min(out.depth.size(), need);
    std::fill_n(out.ids.begin(), clearIds, kNoTriangle);
    std::fill_n(out.depth.begin(), clearDepth, std::numeric_limits<float>::infinity());
    if (R == 0 || out.ids.size() < need || out.depth.size() < need || !frame.valid ||
        !(frame.nearDist > 0.0f) || !(frame.farDist > frame.nearDist) ||
        !(frame.tanHalfH > 0.0f) || !(frame.tanHalfV > 0.0f)) {
        return false;
    }
    out.resolution = R;
    const double nearZ = frame.nearDist;
    const double farZ = frame.farDist;
    const double sx = 1.0 / double(frame.tanHalfH);
    const double sy = 1.0 / double(frame.tanHalfV);
    const double half = 0.5 * double(R);

    for (std::size_t t = 0; t < tris.size(); ++t) {
        if (include != nullptr && include[t] == 0) continue;
        const Triangle& tri = tris[t];
        std::array<ViewVert, 8> a{};
        std::array<ViewVert, 8> b{};
        a[0] = ToView(tri.v0, frame);
        a[1] = ToView(tri.v1, frame);
        a[2] = ToView(tri.v2, frame);
        int n = 3;
        const bool allInside = a[0].z >= nearZ && a[1].z >= nearZ && a[2].z >= nearZ &&
                               a[0].z <= farZ && a[1].z <= farZ && a[2].z <= farZ;
        const ViewVert* poly = a.data();
        if (!allInside) {
            n = ClipZ(a.data(), n, b.data(), nearZ, true);
            if (n < 3) continue;
            n = ClipZ(b.data(), n, a.data(), farZ, false);
            if (n < 3) continue;
        }
        std::array<ScreenVert, 8> s{};
        for (int i = 0; i < n; ++i) {
            const ViewVert& v = poly[i];
            const double invZ = 1.0 / v.z;
            s[i] = { (v.x * invZ * sx + 1.0) * half, (1.0 - v.y * invZ * sy) * half, invZ };
        }
        const auto id = static_cast<std::uint32_t>(t);
        for (int i = 1; i + 1 < n; ++i) RasterTriangle(s[0], s[i], s[i + 1], id, R, out);
    }
    return true;
}

} // namespace

std::size_t VisibilityIdBuffer::RequiredPixels(const IdBufferConfig& cfg) noexcept {
    return std::size_t(cfg.resolution) * cfg.resolution;
}

bool VisibilityIdBuffer::Render(std::span<const Triangle> tris, const ViewFrame& frame,
                                const IdBufferConfig& cfg, IdBufferView out) noexcept {
    return RenderImpl(tris, nullptr, frame, cfg, out);
}

bool VisibilityIdBuffer::Render(std::span<const Triangle> tris,
                                std::span<const std::uint8_t> include, const ViewFrame& frame,
                                const IdBufferConfig& cfg, IdBufferView out) noexcept {
    if (include.size() < tris.size()) {
        (void)RenderImpl({}, nullptr, frame, cfg, out);
        return false;
    }
    return RenderImpl(tris, include.data(), frame, cfg, out);
}

bool VisibilityIdBuffer::Render(std::span<const Triangle> tris, const Frustum& frustum,
                                const IdBufferConfig& cfg, IdBufferView out) noexcept {
    ViewFrame frame;
    if (!ViewpointMetricProfiler::RecoverViewFrame(frustum, frame)) frame.valid = false;
    return RenderImpl(tris, nullptr, frame, cfg, out);
}

ViewFrame VisibilityIdBuffer::MakeFrame(Vector3 eye, Vector3 target, Vector3 up, float fovyDeg,
                                        float nearDist, float farDist) noexcept {
    ViewFrame f;
    const Vector3 d = Vector3Subtract(target, eye);
    const float len = Vector3Length(d);
    if (!(len > 0.0f) || !(fovyDeg > 0.0f && fovyDeg < 179.0f)) return f;
    f.eye = eye;
    f.forward = Vector3Scale(d, 1.0f / len);
    Vector3 r = Vector3CrossProduct(f.forward, up);
    const float rl = Vector3Length(r);
    if (!(rl > 1e-12f)) return f;
    f.right = Vector3Scale(r, 1.0f / rl);
    f.up = Vector3CrossProduct(f.right, f.forward);
    f.nearDist = nearDist;
    f.farDist = farDist;
    f.tanHalfV = static_cast<float>(std::tan(double(fovyDeg) * kPi / 360.0));
    f.tanHalfH = f.tanHalfV;
    f.valid = nearDist > 0.0f && farDist > nearDist;
    return f;
}

} // namespace nosp::spatial

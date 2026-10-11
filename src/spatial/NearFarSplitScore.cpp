#include "nosp/spatial/NearFarSplitScore.hpp"

#include <algorithm>
#include <cmath>

namespace nosp::spatial {

namespace {

[[nodiscard]] double TriArea(const Triangle& t) noexcept {
    const Vector3 n = Vector3CrossProduct(Vector3Subtract(t.v1, t.v0), Vector3Subtract(t.v2, t.v0));
    return 0.5 * std::sqrt(double(n.x) * n.x + double(n.y) * n.y + double(n.z) * n.z);
}

[[nodiscard]] Vector3 Centroid(const Triangle& t) noexcept {
    return { (t.v0.x + t.v1.x + t.v2.x) / 3.0f, (t.v0.y + t.v1.y + t.v2.y) / 3.0f,
             (t.v0.z + t.v1.z + t.v2.z) / 3.0f };
}

/// Shared scoring loop; `isNear(u)` decides each unit.
template <typename NearFn>
[[nodiscard]] NearFarScore Score(std::span<const TriangleViewStats> stats, NearFn&& isNear) noexcept {
    NearFarScore s;
    std::uint64_t ff = 0, ffFar = 0, fs = 0, fsFar = 0;
    double areaAll = 0.0, areaNear = 0.0, jNum = 0.0, jDen = 0.0;
    for (std::size_t u = 0; u < stats.size(); ++u) {
        const TriangleViewStats& st = stats[u];
        const bool near = isNear(u);
        s.coveredPixels += st.pixels;
        areaAll += st.area;
        if (near) {
            ++s.nearCount;
            areaNear += st.area;
        } else {
            ++s.farCount;
            s.lostPixels += st.pixels;
        }
        if (st.frustumSurvivor) {
            ++fs;
            if (!near) ++fsFar;
            jDen += st.area;
            const bool visible = st.pixels > 0;
            if (visible == near) jNum += st.area;
        }
        if (st.frontFacing) {
            ++ff;
            if (!near) ++ffFar;
        }
    }
    s.skipped = ff > 0 ? float(double(ffFar) / double(ff)) : 0.0f;
    s.skippedAll = fs > 0 ? float(double(fsFar) / double(fs)) : 0.0f;
    s.pixelLoss = s.coveredPixels > 0 ? float(double(s.lostPixels) / double(s.coveredPixels)) : 0.0f;
    s.visObjective = jDen > 0.0 ? float(jNum / jDen) : 0.0f;
    if (areaAll > 0.0) {
        const double b = areaNear / areaAll - 0.5;
        s.balancePenalty = float(b * b);
    }
    s.degenerate = s.coveredPixels == 0 || ff == 0;
    return s;
}

} // namespace

void NearFarSplitScore::Gather(std::span<const Triangle> tris, const IdBufferView& buffer,
                               const Frustum& frustum, const ViewFrame& frame,
                               std::span<TriangleViewStats> out) noexcept {
    const std::size_t n = std::min(tris.size(), out.size());
    for (std::size_t t = 0; t < n; ++t) {
        const Triangle& tri = tris[t];
        const Vector3 c = Centroid(tri);
        TriangleViewStats st;
        st.centroidDepth = Vector3DotProduct(Vector3Subtract(c, frame.eye), frame.forward);
        st.area = float(TriArea(tri));
        const BoundingBox box{ Vector3Min(Vector3Min(tri.v0, tri.v1), tri.v2),
                               Vector3Max(Vector3Max(tri.v0, tri.v1), tri.v2) };
        st.frustumSurvivor = frustum.Intersects(box);
        if (st.frustumSurvivor) {
            const Vector3 nrm = Vector3CrossProduct(Vector3Subtract(tri.v1, tri.v0),
                                                    Vector3Subtract(tri.v2, tri.v0));
            st.frontFacing = Vector3DotProduct(nrm, Vector3Subtract(frame.eye, c)) > 0.0f;
        }
        out[t] = st;
    }
    for (const std::uint32_t id : buffer.ids) {
        if (id != kNoTriangle && id < n) ++out[id].pixels;
    }
}

NearFarScore NearFarSplitScore::EvaluateMask(std::span<const TriangleViewStats> stats,
                                             std::span<const std::uint8_t> near) noexcept {
    if (near.size() < stats.size()) return NearFarScore{ .degenerate = true };
    return Score(stats, [&](std::size_t u) { return near[u] != 0; });
}

NearFarScore NearFarSplitScore::EvaluateKey(std::span<const TriangleViewStats> stats,
                                            std::span<const float> key, float tau) noexcept {
    if (key.size() < stats.size()) return NearFarScore{ .degenerate = true };
    return Score(stats, [&](std::size_t u) { return key[u] >= tau; });
}

NearFarScore NearFarSplitScore::EvaluatePlane(std::span<const Triangle> tris,
                                              std::span<const TriangleViewStats> stats,
                                              const SplitPlane& plane) noexcept {
    if (tris.size() < stats.size()) return NearFarScore{ .degenerate = true };
    const auto h = [&](const Vector3& x) { return Vector3DotProduct(plane.normal, x) - plane.d; };
    NearFarScore s = Score(stats, [&](std::size_t u) { return h(Centroid(tris[u])) >= 0.0f; });
    double cut = 0.0, all = 0.0;
    for (std::size_t u = 0; u < stats.size(); ++u) {
        const Triangle& t = tris[u];
        const float h0 = h(t.v0), h1 = h(t.v1), h2 = h(t.v2);
        const float lo = std::min({ h0, h1, h2 }), hi = std::max({ h0, h1, h2 });
        all += stats[u].area;
        if (lo < 0.0f && hi > 0.0f) cut += stats[u].area;
    }
    s.cutAreaFraction = all > 0.0 ? float(cut / all) : 0.0f;
    return s;
}

} // namespace nosp::spatial

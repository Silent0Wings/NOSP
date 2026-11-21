// Winner 147's normal bins, CPU port (see MeshBins147.hpp). The arithmetic and its order are the winner's, so the
// classes and ranges are the same as the winner's tool gives for the same groups and eye.
#include "nosp/features/MeshBins147.hpp"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <limits>

#if defined(_M_X64) || defined(__x86_64__)
#include <emmintrin.h>
#endif

namespace nosp::features {

namespace {

constexpr double kConePadRad = 1.0e-3;    ///< every cone half-angle grows by this (0.057 degrees)
constexpr double kConeMinCos = 0.02;      ///< a padded cone wider than about 88.85 degrees can never be all-back
constexpr double kSpherePadRel = 1.0e-5;  ///< every sphere radius grows by this share
constexpr float kSideMarginRel = 1.0e-5f; ///< a side test must clear zero by this share of |x| + y + r
constexpr std::uint8_t kSideBack = 0;     ///< every triangle of the cone is back-facing for the eye
constexpr std::uint8_t kSideFront = 1;    ///< every triangle of the cone is front-facing for the eye
constexpr std::uint8_t kSideMixed = 2;    ///< not proven either way

/// The default cone: never all-back or all-front (cos 0, sin 1, an infinite radius): always drawn.
BinCone147 NeverCone() {
    BinCone147 c;
    c.r = std::numeric_limits<float>::infinity();
    return c;
}

/// The side of the eye for every triangle of \p c (the winner's ConeSide, the same operation order).
inline std::uint8_t ConeSide(const BinCone147& c, float ex, float ey, float ez) noexcept {
    const float dx = ex - c.cx;
    const float dy = ey - c.cy;
    const float dz = ez - c.cz;
    const float x = (c.ax * dx + c.ay * dy) + c.az * dz;
    const float px = dx - x * c.ax;
    const float py = dy - x * c.ay;
    const float pz = dz - x * c.az;
    const float y = std::sqrt((px * px + py * py) + pz * pz);
    const float xc = x * c.cosT;
    const float ys = y * c.sinT;
    const float m = kSideMarginRel * ((std::fabs(x) + y) + c.r);
    if ((xc + ys) + c.r < -m) return kSideBack;
    if ((xc - ys) - c.r > m) return kSideFront;
    return kSideMixed;
}

/// Appends one cone to the arrays.
void PushCone(ConeTable147& t, const BinCone147& c) {
    t.cx.push_back(c.cx);
    t.cy.push_back(c.cy);
    t.cz.push_back(c.cz);
    t.ax.push_back(c.ax);
    t.ay.push_back(c.ay);
    t.az.push_back(c.az);
    t.cosT.push_back(c.cosT);
    t.sinT.push_back(c.sinT);
    t.r.push_back(c.r);
}

[[maybe_unused]] BinCone147 ConeAt(const ConeTable147& t, std::size_t i) noexcept {
    BinCone147 c;
    c.cx = t.cx[i];
    c.cy = t.cy[i];
    c.cz = t.cz[i];
    c.ax = t.ax[i];
    c.ay = t.ay[i];
    c.az = t.az[i];
    c.cosT = t.cosT[i];
    c.sinT = t.sinT[i];
    c.r = t.r[i];
    return c;
}

/// The unit normal of a triangle in double, cross(v1 - v0, v2 - v0). False when it has no usable length.
bool UnitNormal(const spatial::Triangle& t, double& nx, double& ny, double& nz) noexcept {
    const double e1x = static_cast<double>(t.v1.x) - t.v0.x;
    const double e1y = static_cast<double>(t.v1.y) - t.v0.y;
    const double e1z = static_cast<double>(t.v1.z) - t.v0.z;
    const double e2x = static_cast<double>(t.v2.x) - t.v0.x;
    const double e2y = static_cast<double>(t.v2.y) - t.v0.y;
    const double e2z = static_cast<double>(t.v2.z) - t.v0.z;
    const double cx = e1y * e2z - e1z * e2y;
    const double cy = e1z * e2x - e1x * e2z;
    const double cz = e1x * e2y - e1y * e2x;
    const double len = std::sqrt(cx * cx + cy * cy + cz * cz);
    if (!(len > 0.0) || !std::isfinite(len)) return false;
    nx = cx / len;
    ny = cy / len;
    nz = cz / len;
    return true;
}

/// The normal bin of a unit normal for k = 6: the dominant axis and its sign (ties to the lower axis).
std::uint32_t BinOf6(double nx, double ny, double nz) noexcept {
    const double ax = std::fabs(nx);
    const double ay = std::fabs(ny);
    const double az = std::fabs(nz);
    if (ax >= ay && ax >= az) return nx < 0.0 ? 1u : 0u;
    if (ay >= az) return ny < 0.0 ? 3u : 2u;
    return nz < 0.0 ? 5u : 4u;
}

/// The padded cone of the triangles at \p ids (positions in \p tris). The axis is the normalised sum of the unit
/// normals, the half-angle the largest angle to a normal plus kConePadRad, the sphere centred on the middle of the box
/// and reaching the farthest vertex. The never cone when there is no usable axis or the cone is too wide.
BinCone147 MakeCone(std::span<const spatial::Triangle> tris, std::span<const std::uint32_t> ids) {
    if (ids.empty()) return NeverCone();
    double sx = 0.0, sy = 0.0, sz = 0.0;
    double lo[3] = { std::numeric_limits<double>::max(), std::numeric_limits<double>::max(), std::numeric_limits<double>::max() };
    double hi[3] = { -lo[0], -lo[1], -lo[2] };
    for (const std::uint32_t t : ids) {
        double nx = 0.0, ny = 0.0, nz = 0.0;
        if (!UnitNormal(tris[t], nx, ny, nz)) return NeverCone();
        sx += nx;
        sy += ny;
        sz += nz;
        for (const Vector3& v : { tris[t].v0, tris[t].v1, tris[t].v2 }) {
            const double q[3] = { v.x, v.y, v.z };
            for (int k = 0; k < 3; ++k) {
                lo[k] = std::min(lo[k], q[k]);
                hi[k] = std::max(hi[k], q[k]);
            }
        }
    }
    const double len = std::sqrt(sx * sx + sy * sy + sz * sz);
    if (!(len > 1.0e-9)) return NeverCone();
    BinCone147 c;
    c.ax = static_cast<float>(sx / len);
    c.ay = static_cast<float>(sy / len);
    c.az = static_cast<float>(sz / len);
    const double fx = c.ax, fy = c.ay, fz = c.az;
    const double flen = std::sqrt(fx * fx + fy * fy + fz * fz);
    if (!(flen > 0.5)) return NeverCone();
    double minDot = 1.0;
    for (const std::uint32_t t : ids) {
        double nx = 0.0, ny = 0.0, nz = 0.0;
        if (!UnitNormal(tris[t], nx, ny, nz)) return NeverCone();
        minDot = std::min(minDot, (fx * nx + fy * ny + fz * nz) / flen);
    }
    minDot = std::min(1.0, minDot);
    const double sinMin = std::sqrt(std::max(0.0, 1.0 - minDot * minDot));
    const double cosT = minDot * std::cos(kConePadRad) - sinMin * std::sin(kConePadRad);
    if (!(cosT >= kConeMinCos)) return NeverCone();
    c.cosT = static_cast<float>(cosT);
    c.sinT = static_cast<float>(std::sqrt(std::max(0.0, 1.0 - cosT * cosT)));
    c.cx = static_cast<float>(0.5 * (lo[0] + hi[0]));
    c.cy = static_cast<float>(0.5 * (lo[1] + hi[1]));
    c.cz = static_cast<float>(0.5 * (lo[2] + hi[2]));
    double far2 = 0.0;
    for (const std::uint32_t t : ids) {
        for (const Vector3& v : { tris[t].v0, tris[t].v1, tris[t].v2 }) {
            const double qx = static_cast<double>(v.x) - c.cx;
            const double qy = static_cast<double>(v.y) - c.cy;
            const double qz = static_cast<double>(v.z) - c.cz;
            far2 = std::max(far2, qx * qx + qy * qy + qz * qz);
        }
    }
    c.r = std::nextafter(static_cast<float>(std::sqrt(far2) * (1.0 + kSpherePadRel)), std::numeric_limits<float>::infinity());
    return c;
}

/// ConeSide of every group cone of \p t for the eye, one byte per cone (t.Padded() bytes). SSE2, 4 cones per step.
void ClassifyGroups(const ConeTable147& t, float ex, float ey, float ez, std::uint8_t* out) noexcept {
    const std::size_t n = t.Padded();
#if defined(_M_X64) || defined(__x86_64__)
    const __m128 vex = _mm_set1_ps(ex);
    const __m128 vey = _mm_set1_ps(ey);
    const __m128 vez = _mm_set1_ps(ez);
    const __m128 margin = _mm_set1_ps(kSideMarginRel);
    const __m128 absMask = _mm_castsi128_ps(_mm_set1_epi32(0x7fffffff));
    const __m128 signMask = _mm_castsi128_ps(_mm_set1_epi32(static_cast<int>(0x80000000u)));
    const __m128i one = _mm_set1_epi32(1);
    const __m128i two = _mm_set1_epi32(2);
    for (std::size_t i = 0; i < n; i += 4) {
        const __m128 ax = _mm_loadu_ps(t.ax.data() + i);
        const __m128 ay = _mm_loadu_ps(t.ay.data() + i);
        const __m128 az = _mm_loadu_ps(t.az.data() + i);
        const __m128 r = _mm_loadu_ps(t.r.data() + i);
        const __m128 dx = _mm_sub_ps(vex, _mm_loadu_ps(t.cx.data() + i));
        const __m128 dy = _mm_sub_ps(vey, _mm_loadu_ps(t.cy.data() + i));
        const __m128 dz = _mm_sub_ps(vez, _mm_loadu_ps(t.cz.data() + i));
        const __m128 x = _mm_add_ps(_mm_add_ps(_mm_mul_ps(ax, dx), _mm_mul_ps(ay, dy)), _mm_mul_ps(az, dz));
        const __m128 px = _mm_sub_ps(dx, _mm_mul_ps(x, ax));
        const __m128 py = _mm_sub_ps(dy, _mm_mul_ps(x, ay));
        const __m128 pz = _mm_sub_ps(dz, _mm_mul_ps(x, az));
        const __m128 y = _mm_sqrt_ps(_mm_add_ps(_mm_add_ps(_mm_mul_ps(px, px), _mm_mul_ps(py, py)), _mm_mul_ps(pz, pz)));
        const __m128 xc = _mm_mul_ps(x, _mm_loadu_ps(t.cosT.data() + i));
        const __m128 ys = _mm_mul_ps(y, _mm_loadu_ps(t.sinT.data() + i));
        const __m128 m = _mm_mul_ps(margin, _mm_add_ps(_mm_add_ps(_mm_and_ps(x, absMask), y), r));
        const __m128 back = _mm_cmplt_ps(_mm_add_ps(_mm_add_ps(xc, ys), r), _mm_xor_ps(m, signMask));
        const __m128 front = _mm_cmpgt_ps(_mm_sub_ps(_mm_sub_ps(xc, ys), r), m);
        // back -> 0, else front -> 1, else 2
        const __m128i cls = _mm_andnot_si128(_mm_castps_si128(back),
                                             _mm_sub_epi32(two, _mm_and_si128(_mm_castps_si128(front), one)));
        const __m128i p16 = _mm_packs_epi32(cls, cls);
        const __m128i p8 = _mm_packus_epi16(p16, p16);
        const int packed = _mm_cvtsi128_si32(p8);
        std::memcpy(out + i, &packed, 4);
    }
#else
    for (std::size_t i = 0; i < n; ++i) out[i] = ConeSide(ConeAt(t, i), ex, ey, ez);
#endif
}

} // namespace

BinLayout147 BuildBinLayout147(std::span<const spatial::Triangle> tris, std::span<const std::uint8_t> closed,
                               std::span<const GroupSpan147> groups, std::uint32_t k, bool openAlways) {
    BinLayout147 out;
    out.order.reserve(tris.size());
    out.walk.reserve(groups.size());
    std::vector<std::vector<std::uint32_t>> bucket(static_cast<std::size_t>(k) + 1); // positions; bucket k is the tail
    std::vector<std::uint32_t> ids;
    std::vector<std::uint32_t> groupIds;
    for (const GroupSpan147& gr : groups) {
        for (auto& b : bucket) b.clear();
        for (std::uint32_t i = 0; i < gr.triangles; ++i) {
            const std::uint32_t pos = gr.firstTriangle + i;
            double nx = 0.0, ny = 0.0, nz = 0.0;
            const bool usable = UnitNormal(tris[pos], nx, ny, nz);
            const bool always = !usable || (openAlways && closed[pos] == 0);
            bucket[always ? k : BinOf6(nx, ny, nz)].push_back(pos);
        }
        GroupWalk147 w;
        w.firstIndex = 3 * gr.firstTriangle;
        w.indexCount = 3 * gr.triangles;
        w.binBegin = static_cast<std::uint32_t>(out.bins.size());
        groupIds.clear();
        for (std::uint32_t b = 0; b < k; ++b) {
            if (bucket[b].empty()) continue;
            ids.assign(bucket[b].begin(), bucket[b].end());
            groupIds.insert(groupIds.end(), ids.begin(), ids.end());
            BinEntry147 e;
            e.cone = MakeCone(tris, ids);
            e.firstIndex = 3 * static_cast<std::uint32_t>(out.order.size());
            e.indexCount = 3 * static_cast<std::uint32_t>(bucket[b].size());
            out.bins.push_back(e);
            out.order.insert(out.order.end(), bucket[b].begin(), bucket[b].end());
        }
        w.binEnd = static_cast<std::uint32_t>(out.bins.size());
        w.tailFirst = 3 * static_cast<std::uint32_t>(out.order.size());
        w.tailCount = 3 * static_cast<std::uint32_t>(bucket[k].size());
        out.alwaysTriangles += bucket[k].size();
        out.order.insert(out.order.end(), bucket[k].begin(), bucket[k].end());
        PushCone(out.groupCone, MakeCone(tris, groupIds));
        out.walk.push_back(w);
    }
    // Pad the group cones to a multiple of 4 with never cones (the 4-wide test reads them; their classes are unused).
    while (out.groupCone.cx.size() % 4 != 0) PushCone(out.groupCone, NeverCone());
    out.bytes = out.order.capacity() * sizeof(std::uint32_t) + out.walk.capacity() * sizeof(GroupWalk147) +
                out.bins.capacity() * sizeof(BinEntry147) + out.groupCone.Padded() * 9 * sizeof(float);
    return out;
}

void BuildBinRanges147(const BinLayout147& l, const std::uint8_t* keep, Vector3 eye, std::uint8_t* side,
                       std::vector<StoredRun168>& out) noexcept {
    ClassifyGroups(l.groupCone, eye.x, eye.y, eye.z, side);
    out.clear();
    const auto emit = [&out](std::uint32_t first, std::uint32_t count) noexcept {
        if (!out.empty()) {
            StoredRun168& last = out.back();
            if (last.firstIndex + last.count == first) {
                last.count += count;
                return;
            }
        }
        out.push_back(StoredRun168{ first, count });
    };
    const std::size_t groupCount = l.walk.size();
    for (std::size_t g = 0; g < groupCount; ++g) {
        if (keep[g] == 0) continue;
        const GroupWalk147& w = l.walk[g];
        const std::uint8_t cls = side[g];
        if (cls == kSideFront) {
            emit(w.firstIndex, w.indexCount);
            continue;
        }
        if (cls == kSideMixed) {
            if (w.binEnd - w.binBegin == 1) {
                emit(l.bins[w.binBegin].firstIndex, l.bins[w.binBegin].indexCount);
            } else {
                for (std::uint32_t b = w.binBegin; b < w.binEnd; ++b) {
                    if (ConeSide(l.bins[b].cone, eye.x, eye.y, eye.z) != kSideBack) emit(l.bins[b].firstIndex, l.bins[b].indexCount);
                }
            }
        }
        if (w.tailCount != 0) emit(w.tailFirst, w.tailCount);
    }
}

} // namespace nosp::features

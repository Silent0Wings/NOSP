// Idea 155: the CPU-only pieces of the pooled-mask tool (region pool and lookup from idea 122; group cones, frustum planes
// and the cull test added here). Declarations and the contract: x155_pool.hpp.
// Plan: .ignore/implementation/plan_pooled_mask_vs_whole_mesh.md, sections 3 and 4.

#include "x155_pool.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <limits>

namespace nosp::x155 {

namespace {

constexpr std::size_t kCentreBytes = 4 * sizeof(float);
constexpr double kMinConeDot = 0.1; // normals more than about 84 degrees from the axis: no cone (meshoptimizer's limit)

float ReadF32(std::string_view bytes, std::size_t offset) noexcept {
    float v = 0.0f;
    std::memcpy(&v, bytes.data() + offset, sizeof v); // little endian host (x64 Windows)
    return v;
}

struct V3d {
    double x = 0.0, y = 0.0, z = 0.0;
};

V3d Sub(V3d a, V3d b) noexcept { return { a.x - b.x, a.y - b.y, a.z - b.z }; }
double Dot(V3d a, V3d b) noexcept { return a.x * b.x + a.y * b.y + a.z * b.z; }
V3d Cross(V3d a, V3d b) noexcept { return { a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x }; }
V3d At(std::span<const float> tris, std::size_t vertex) noexcept {
    return { static_cast<double>(tris[3 * vertex]), static_cast<double>(tris[3 * vertex + 1]),
             static_cast<double>(tris[3 * vertex + 2]) };
}

} // namespace

bool ParsePool(std::string_view maskBytes, std::string_view centreBytes, std::size_t groupCount, RegionPool& out,
               std::string& err) {
    if (groupCount == 0) {
        err = "pool needs at least one group";
        return false;
    }
    if (centreBytes.empty() || centreBytes.size() % kCentreBytes != 0) {
        err = "pool centres must be a non-empty float32 P x 4 image";
        return false;
    }
    const std::size_t p = centreBytes.size() / kCentreBytes;
    if (maskBytes.size() != p * groupCount) {
        err = "pool masks have " + std::to_string(maskBytes.size()) + " bytes, expected " +
              std::to_string(p * groupCount) + " (P x G)";
        return false;
    }
    for (std::size_t i = 0; i < maskBytes.size(); ++i) {
        const auto v = static_cast<std::uint8_t>(maskBytes[i]);
        if (v > 1) {
            err = "pool mask byte " + std::to_string(i) + " is not 0 or 1";
            return false;
        }
    }
    out.centres = p;
    out.groups = groupCount;
    out.masks.assign(maskBytes.size(), 0);
    std::memcpy(out.masks.data(), maskBytes.data(), maskBytes.size());
    out.centre.assign(4 * p, 0.0f);
    for (std::size_t i = 0; i < 4 * p; ++i) out.centre[i] = ReadF32(centreBytes, sizeof(float) * i);
    for (std::size_t c = 0; c < p; ++c) {
        const float* q = out.centre.data() + 4 * c;
        if (!(std::isfinite(q[0]) && std::isfinite(q[1]) && std::isfinite(q[2]) && std::isfinite(q[3]) && q[3] >= 0.0f)) {
            err = "pool centre " + std::to_string(c) + " is not finite with a radius >= 0";
            return false;
        }
    }
    return true;
}

std::uint64_t PoolBytes(const RegionPool& pool) noexcept {
    return static_cast<std::uint64_t>(pool.masks.size() + pool.centre.size() * sizeof(float));
}

std::int32_t PoolLookup(const RegionPool& pool, Vector3 camera, bool& contains) noexcept {
    contains = false;
    std::int32_t best = -1;
    double bestD2 = std::numeric_limits<double>::infinity();
    std::int32_t nearest = 0;
    double nearestD2 = std::numeric_limits<double>::infinity();
    for (std::size_t c = 0; c < pool.centres; ++c) {
        const float* q = pool.centre.data() + 4 * c;
        const double dx = static_cast<double>(camera.x) - static_cast<double>(q[0]);
        const double dy = static_cast<double>(camera.y) - static_cast<double>(q[1]);
        const double dz = static_cast<double>(camera.z) - static_cast<double>(q[2]);
        const double d2 = dx * dx + dy * dy + dz * dz;
        const double r = static_cast<double>(q[3]);
        // Strict comparisons keep the lowest index on a tie.
        if (d2 <= r * r && d2 < bestD2) {
            bestD2 = d2;
            best = static_cast<std::int32_t>(c);
        }
        if (d2 < nearestD2) {
            nearestD2 = d2;
            nearest = static_cast<std::int32_t>(c);
        }
    }
    if (best >= 0) {
        contains = true;
        return best;
    }
    return nearest;
}

void ForceNonRemovable(std::span<const std::uint8_t> removable, std::span<std::uint8_t> keep) noexcept {
    const std::size_t n = std::min(removable.size(), keep.size());
    for (std::size_t g = 0; g < n; ++g) {
        if (removable[g] == 0) keep[g] = 1;
    }
}

std::size_t CountKept(std::span<const std::uint8_t> mask) noexcept {
    std::size_t n = 0;
    for (const std::uint8_t v : mask) n += v != 0 ? 1 : 0;
    return n;
}

GroupCone BuildGroupCone(std::span<const float> tris) noexcept {
    GroupCone out;
    const std::size_t vertices = tris.size() / 3;
    const std::size_t count = vertices / 3;
    if (count == 0) return out;

    // Sphere: the centre of the bounding box, the radius to the farthest vertex.
    V3d lo = At(tris, 0);
    V3d hi = lo;
    for (std::size_t v = 1; v < vertices; ++v) {
        const V3d p = At(tris, v);
        lo = { std::min(lo.x, p.x), std::min(lo.y, p.y), std::min(lo.z, p.z) };
        hi = { std::max(hi.x, p.x), std::max(hi.y, p.y), std::max(hi.z, p.z) };
    }
    const V3d c = { 0.5 * (lo.x + hi.x), 0.5 * (lo.y + hi.y), 0.5 * (lo.z + hi.z) };
    double r2 = 0.0;
    for (std::size_t v = 0; v < vertices; ++v) {
        const V3d d = Sub(At(tris, v), c);
        r2 = std::max(r2, Dot(d, d));
    }
    out.centre = Vector3{ static_cast<float>(c.x), static_cast<float>(c.y), static_cast<float>(c.z) };
    // Rounded up, so the float sphere still holds every vertex.
    out.radius = std::nextafter(static_cast<float>(std::sqrt(r2)) * (1.0f + 1.0e-6f), std::numeric_limits<float>::infinity());

    // Cone: the axis is the mean unit normal; the cutoff is sin of the largest angle to a triangle normal.
    V3d sum{};
    std::size_t usable = 0;
    for (std::size_t t = 0; t < count; ++t) {
        const V3d n = Cross(Sub(At(tris, 3 * t + 1), At(tris, 3 * t)), Sub(At(tris, 3 * t + 2), At(tris, 3 * t)));
        const double len = std::sqrt(Dot(n, n));
        if (!(len > 0.0)) continue;
        sum = { sum.x + n.x / len, sum.y + n.y / len, sum.z + n.z / len };
        ++usable;
    }
    const double sumLen = std::sqrt(Dot(sum, sum));
    if (usable == 0 || !(sumLen > 1.0e-9)) return out; // no cone: never culled
    const V3d axis = { sum.x / sumLen, sum.y / sumLen, sum.z / sumLen };
    double minDot = 1.0;
    for (std::size_t t = 0; t < count; ++t) {
        const V3d n = Cross(Sub(At(tris, 3 * t + 1), At(tris, 3 * t)), Sub(At(tris, 3 * t + 2), At(tris, 3 * t)));
        const double len = std::sqrt(Dot(n, n));
        if (!(len > 0.0)) continue;
        minDot = std::min(minDot, Dot(axis, n) / len);
    }
    if (minDot <= kMinConeDot) return out; // too wide: never culled
    out.axis = Vector3{ static_cast<float>(axis.x), static_cast<float>(axis.y), static_cast<float>(axis.z) };
    out.cutoff = static_cast<float>(std::sqrt(std::max(0.0, 1.0 - minDot * minDot)));
    return out;
}

bool ConeBackFacing(const GroupCone& g, Vector3 eye) noexcept {
    if (g.cutoff >= kNeverCull) return false;
    const float vx = g.centre.x - eye.x;
    const float vy = g.centre.y - eye.y;
    const float vz = g.centre.z - eye.z;
    const float d = std::sqrt(vx * vx + vy * vy + vz * vz);
    if (!(d > g.radius)) return false; // the eye is inside the sphere
    const float facing = vx * g.axis.x + vy * g.axis.y + vz * g.axis.z;
    return facing >= g.cutoff * d + g.radius + kCullMargin * (d + g.radius);
}

void FrustumPlanes(const std::array<float, 16>& rows, std::array<float, 24>& planes) noexcept {
    const float* r0 = rows.data();
    const float* r1 = rows.data() + 4;
    const float* r2 = rows.data() + 8;
    const float* r3 = rows.data() + 12;
    const auto set = [&planes](std::size_t k, const float* a, const float* b, float sign) {
        float p[4];
        for (std::size_t i = 0; i < 4; ++i) p[i] = a[i] + sign * b[i];
        const float len = std::sqrt(p[0] * p[0] + p[1] * p[1] + p[2] * p[2]);
        const float inv = len > 0.0f ? 1.0f / len : 0.0f;
        for (std::size_t i = 0; i < 4; ++i) planes[4 * k + i] = p[i] * inv;
    };
    set(0, r3, r0, 1.0f);
    set(1, r3, r0, -1.0f);
    set(2, r3, r1, 1.0f);
    set(3, r3, r1, -1.0f);
    set(4, r3, r2, 1.0f);
    set(5, r3, r2, -1.0f);
}

bool SphereOutside(const GroupCone& g, const std::array<float, 24>& planes) noexcept {
    for (std::size_t k = 0; k < 6; ++k) {
        const float* p = planes.data() + 4 * k;
        const float dist = p[0] * g.centre.x + p[1] * g.centre.y + p[2] * g.centre.z + p[3];
        if (dist < -(g.radius + kCullMargin * (std::fabs(dist) + g.radius))) return true;
    }
    return false;
}

bool CullGroup(const GroupCone& g, Vector3 eye, const std::array<float, 24>& planes) noexcept {
    return SphereOutside(g, planes) || ConeBackFacing(g, eye);
}

int PoolSelfCheck(const char* tag) {
    int failures = 0;
    const auto expect = [&failures, tag](bool ok, const char* what) {
        if (ok) return;
        ++failures;
        std::fprintf(stderr, "%s self-check FAILED: %s\n", tag, what);
    };

    // The pool lookup: three regions on the x axis and one above.
    RegionPool pool;
    pool.centres = 3;
    pool.groups = 2;
    pool.masks = { 1, 0, 0, 1, 1, 1 };
    pool.centre = { 0.0f, 0.0f, 0.0f, 1.0f, 10.0f, 0.0f, 0.0f, 1.0f, 0.0f, 10.0f, 0.0f, 0.5f };
    bool contains = false;
    std::int32_t hit = PoolLookup(pool, Vector3{ 0.5f, 0.0f, 0.0f }, contains);
    expect(hit == 0 && contains, "a camera inside region 0 gets region 0");
    hit = PoolLookup(pool, Vector3{ 5.0f, 0.0f, 0.0f }, contains);
    expect(hit == 0 && !contains, "a camera in no region gets the nearest centre, lowest index on a tie");
    hit = PoolLookup(pool, Vector3{ 9.5f, 0.0f, 0.0f }, contains);
    expect(hit == 1 && contains, "a camera inside region 1 gets region 1");
    hit = PoolLookup(pool, Vector3{ 0.0f, 9.0f, 0.0f }, contains);
    expect(hit == 2 && !contains, "a camera outside every ball gets the nearest centre (region 2)");

    // The pool file parser: P is the centre bytes over 16; the mask image must hold P x G bytes of 0 or 1.
    {
        const std::vector<float> cen = { 0.0f, 0.0f, 0.0f, 1.0f, 5.0f, 0.0f, 0.0f, 1.0f };
        const std::string cb(reinterpret_cast<const char*>(cen.data()), cen.size() * sizeof(float));
        const std::string mb("\x01\x00\x00\x01", 4);
        RegionPool rp;
        std::string perr;
        expect(ParsePool(mb, cb, 2, rp, perr) && rp.centres == 2 && rp.groups == 2 && PoolBytes(rp) == 4 + 8 * 4,
               "a 2 x 2 pool parses; its bytes are the masks plus the centres");
        expect(!ParsePool(mb.substr(0, 3), cb, 2, rp, perr), "a pool with a missing mask byte is rejected");
        expect(!ParsePool(std::string("\x01\x00\x02\x01", 4), cb, 2, rp, perr), "a mask byte other than 0 or 1 is rejected");
        expect(!ParsePool(mb, cb.substr(0, 15), 2, rp, perr), "a centre image that is not P x 16 bytes is rejected");
    }

    // The mask helpers.
    std::vector<std::uint8_t> keep = { 0, 1, 0 };
    ForceNonRemovable(std::vector<std::uint8_t>{ 1, 1, 0 }, keep);
    expect(keep == std::vector<std::uint8_t>({ 0, 1, 1 }) && CountKept(keep) == 2,
           "a non-removable group is always drawn, and the kept count follows");

    // The cone against the exact per-triangle test, on a sphere mesh (16 x 32 quads, outward winding) cut into groups of 8
    // consecutive triangles, from 400 eyes at three distances: a group the cone removes has no front-facing triangle.
    {
        constexpr int kLat = 16;
        constexpr int kLon = 32;
        constexpr double kPi = 3.14159265358979323846;
        const auto point = [&](int i, int j) {
            const double th = kPi * static_cast<double>(i) / kLat;
            const double ph = 2.0 * kPi * static_cast<double>(j % kLon) / kLon;
            return V3d{ std::sin(th) * std::cos(ph), std::cos(th), std::sin(th) * std::sin(ph) };
        };
        std::vector<float> tris;
        const auto push = [&tris](V3d a, V3d b, V3d c) {
            V3d n = Cross(Sub(b, a), Sub(c, a));
            const V3d mid = { (a.x + b.x + c.x) / 3.0, (a.y + b.y + c.y) / 3.0, (a.z + b.z + c.z) / 3.0 };
            if (Dot(n, mid) < 0.0) std::swap(b, c); // outward normal
            for (const V3d& p : { a, b, c }) {
                tris.push_back(static_cast<float>(p.x));
                tris.push_back(static_cast<float>(p.y));
                tris.push_back(static_cast<float>(p.z));
            }
        };
        for (int i = 0; i < kLat; ++i) {
            for (int j = 0; j < kLon; ++j) {
                if (i > 0) push(point(i, j), point(i + 1, j), point(i, j + 1));
                if (i < kLat - 1) push(point(i, j + 1), point(i + 1, j), point(i + 1, j + 1));
            }
        }
        constexpr std::size_t kGroup = 8;
        const std::size_t triCount = tris.size() / 9;
        std::size_t removed = 0;
        std::size_t wrong = 0;
        std::size_t wholeBack = 0;
        for (int e = 0; e < 400; ++e) {
            const double z = 1.0 - 2.0 * (e + 0.5) / 400.0;
            const double rr = std::sqrt(1.0 - z * z);
            const double ph = e * 2.399963229728653;
            const double dist = e % 3 == 0 ? 1.5 : (e % 3 == 1 ? 4.0 : 40.0);
            const Vector3 eye{ static_cast<float>(dist * rr * std::cos(ph)), static_cast<float>(dist * z),
                               static_cast<float>(dist * rr * std::sin(ph)) };
            const V3d eyeD{ static_cast<double>(eye.x), static_cast<double>(eye.y), static_cast<double>(eye.z) };
            for (std::size_t first = 0; first < triCount; first += kGroup) {
                const std::size_t n = std::min(kGroup, triCount - first);
                const std::span<const float> group(tris.data() + 9 * first, 9 * n);
                bool anyFront = false;
                for (std::size_t t = 0; t < n; ++t) {
                    const V3d a = At(group, 3 * t);
                    const V3d nrm = Cross(Sub(At(group, 3 * t + 1), a), Sub(At(group, 3 * t + 2), a));
                    if (Dot(nrm, Sub(eyeD, a)) > 0.0) anyFront = true;
                }
                if (!anyFront) ++wholeBack;
                if (ConeBackFacing(BuildGroupCone(group), eye)) {
                    ++removed;
                    if (anyFront) ++wrong;
                }
            }
        }
        expect(wrong == 0, "the cone never removes a group that has a front-facing triangle");
        expect(removed > 0 && removed <= wholeBack, "the cone removes some wholly back-facing groups, never more than exist");
        expect(3 * removed >= wholeBack, "the cone finds at least a third of the wholly back-facing groups of the sphere");
    }

    // A group with opposite normals has no cone; an empty group neither.
    {
        const std::vector<float> two = { 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 1, 1, 1, 0, 1 };
        expect(BuildGroupCone(two).cutoff >= kNeverCull, "opposite normals give no cone");
        expect(!ConeBackFacing(BuildGroupCone(two), Vector3{ 0.0f, 0.0f, -50.0f }), "a group without a cone is never removed");
        expect(BuildGroupCone(std::span<const float>{}).cutoff >= kNeverCull, "an empty group has no cone");
    }

    // The frustum planes of raylib's own matrices: eye (0, 0, 5) looking at the origin, 60 degrees, aspect 1, near 0.1,
    // far 100. raylib's Matrix fields m0, m4, m8, m12 are the first row.
    {
        const Matrix view = MatrixLookAt(Vector3{ 0.0f, 0.0f, 5.0f }, Vector3{ 0.0f, 0.0f, 0.0f }, Vector3{ 0.0f, 1.0f, 0.0f });
        const Matrix proj = MatrixPerspective(60.0f * DEG2RAD, 1.0f, 0.1f, 100.0f);
        const Matrix m = MatrixMultiply(view, proj);
        const std::array<float, 16> rows = { m.m0, m.m4, m.m8, m.m12, m.m1, m.m5, m.m9, m.m13,
                                             m.m2, m.m6, m.m10, m.m14, m.m3, m.m7, m.m11, m.m15 };
        std::array<float, 24> planes{};
        FrustumPlanes(rows, planes);
        const auto ball = [](float x, float y, float z, float r) {
            GroupCone g;
            g.centre = Vector3{ x, y, z };
            g.radius = r;
            return g;
        };
        expect(!SphereOutside(ball(0.0f, 0.0f, 0.0f, 0.1f), planes), "a ball at the look-at point is inside the frustum");
        expect(SphereOutside(ball(0.0f, 0.0f, 10.0f, 0.1f), planes), "a ball behind the eye is outside");
        expect(SphereOutside(ball(50.0f, 0.0f, 0.0f, 0.1f), planes), "a ball far to the side is outside");
        expect(!SphereOutside(ball(3.2f, 0.0f, 0.0f, 0.5f), planes), "a ball that crosses the side plane is kept");
        expect(SphereOutside(ball(0.0f, 0.0f, -200.0f, 0.1f), planes), "a ball beyond the far plane is outside");
        expect(CullGroup(ball(0.0f, 0.0f, 10.0f, 0.1f), Vector3{ 0.0f, 0.0f, 5.0f }, planes) &&
                   !CullGroup(ball(0.0f, 0.0f, 0.0f, 0.1f), Vector3{ 0.0f, 0.0f, 5.0f }, planes),
               "the cull decision is frustum or cone");
    }

    if (failures == 0) std::fprintf(stderr, "%s pool self-check ok\n", tag);
    return failures;
}

} // namespace nosp::x155

#include "nosp/camera/ViewpointMetricProfiler.hpp"

#include <cmath>
#include <cstdio>
#include <utility>

namespace nosp::camera {

namespace {

// Self-contained double-precision matrix math (plan section 3 + repo R6:
// the math core calls NO Raylib functions — MatrixLookAt/MatrixPerspective/
// MatrixInvert/Vector3Transform are all replicated below from their exact
// published formulas, and the clip->world step performs the perspective
// w-divide the plan freezes. Storage layout matches raylib's column-major
// Matrix: element (row r, col c) lives at m[c*4 + r], so row r is
// (m[r], m[4+r], m[8+r], m[12+r]) and M*v reads rows dot (x,y,z,w)).

struct DMat4 {
    double m[16];
};

/// Row-vector dot with (x, y, z, w) for row r of a column-major matrix.
inline double RowDot(const DMat4& a, int r, double x, double y, double z, double w) {
    return a.m[r] * x + a.m[4 + r] * y + a.m[8 + r] * z + a.m[12 + r] * w;
}

/// View matrix — same construction as raylib MatrixLookAt, computed in double.
DMat4 BuildLookAt(const Vector3& eye, const Vector3& target, const Vector3& up) {
    // vz = normalize(eye - target) (zero-length falls back to unit, as raylib)
    double vx0, vy0, vz0;
    {
        double x = double(eye.x) - double(target.x);
        double y = double(eye.y) - double(target.y);
        double z = double(eye.z) - double(target.z);
        double len = std::sqrt(x * x + y * y + z * z);
        if (len == 0.0) len = 1.0;
        vx0 = x / len; vy0 = y / len; vz0 = z / len;
    }
    // vx = normalize(cross(up, vz))
    double ax, ay, az;
    {
        const double ux = double(up.x), uy = double(up.y), uz = double(up.z);
        double x = uy * vz0 - uz * vy0;
        double y = uz * vx0 - ux * vz0;
        double z = ux * vy0 - uy * vx0;
        double len = std::sqrt(x * x + y * y + z * z);
        if (len == 0.0) len = 1.0;
        ax = x / len; ay = y / len; az = z / len;
    }
    // vy = cross(vz, vx)
    const double bx = vy0 * az - vz0 * ay;
    const double by = vz0 * ax - vx0 * az;
    const double bz = vx0 * ay - vy0 * ax;

    DMat4 r{};
    r.m[0]  = ax; r.m[1]  = bx; r.m[2]  = vx0; r.m[3]  = 0.0;
    r.m[4]  = ay; r.m[5]  = by; r.m[6]  = vy0; r.m[7]  = 0.0;
    r.m[8]  = az; r.m[9]  = bz; r.m[10] = vz0; r.m[11] = 0.0;
    r.m[12] = -(ax * double(eye.x) + ay * double(eye.y) + az * double(eye.z));
    r.m[13] = -(bx * double(eye.x) + by * double(eye.y) + bz * double(eye.z));
    r.m[14] = -(vx0 * double(eye.x) + vy0 * double(eye.y) + vz0 * double(eye.z));
    r.m[15] = 1.0;
    return r;
}

/// Perspective projection — same construction as raylib MatrixPerspective
/// (frustum form), computed in double. fovy in radians.
DMat4 BuildPerspective(double fovyRad, double aspect, double nearP, double farP) {
    DMat4 r{};
    const double top = nearP * std::tan(fovyRad * 0.5);
    const double bottom = -top;
    const double right = top * aspect;
    const double left = -right;
    const double rl = right - left;
    const double tb = top - bottom;
    const double fn = farP - nearP;
    r.m[0]  = (nearP * 2.0) / rl;
    r.m[5]  = (nearP * 2.0) / tb;
    r.m[6]  = (right + left) / rl;
    r.m[9]  = (top + bottom) / tb;
    r.m[10] = -((farP + nearP) / fn);
    r.m[11] = -1.0;
    r.m[14] = -((farP * nearP * 2.0) / fn);
    r.m[15] = 0.0;
    return r;
}

/// Orthographic projection — raylib MatrixOrtho formulas in double.
DMat4 BuildOrtho(double left, double right, double bottom, double top,
                 double nearP, double farP) {
    DMat4 r{};
    r.m[0]  = 2.0 / (right - left);
    r.m[5]  = 2.0 / (top - bottom);
    r.m[10] = -2.0 / (farP - nearP);
    r.m[12] = -(right + left) / (right - left);
    r.m[13] = -(top + bottom) / (top - bottom);
    r.m[14] = -(farP + nearP) / (farP - nearP);
    r.m[15] = 1.0;
    return r;
}

/// C = A x B with "apply B first, then A" (clip = P * (V * world)).
DMat4 Mul(const DMat4& a, const DMat4& b) {
    DMat4 c{};
    for (int r = 0; r < 4; ++r) {
        for (int col = 0; col < 4; ++col) {
            double s = 0.0;
            for (int k = 0; k < 4; ++k) s += a.m[k * 4 + r] * b.m[col * 4 + k];
            c.m[col * 4 + r] = s;
        }
    }
    return c;
}

/// General 4x4 inverse via Gauss-Jordan with partial pivoting (double).
/// Returns false for (near-)singular input. Deterministic: pivoting picks
/// the first non-zero column entry, so identical inputs invert identically.
bool Invert(const DMat4& a, DMat4& out) {
    double aug[4][8];
    for (int r = 0; r < 4; ++r) {
        for (int c = 0; c < 4; ++c) aug[r][c] = a.m[c * 4 + r];          // A | 0
        for (int c = 0; c < 4; ++c) aug[r][4 + c] = (r == c) ? 1.0 : 0.0; // 0 | I
    }
    for (int col = 0; col < 4; ++col) {
        int pivot = col;
        double best = std::fabs(aug[col][col]);
        for (int r = col + 1; r < 4; ++r) {
            const double v = std::fabs(aug[r][col]);
            if (v > best) { best = v; pivot = r; }
        }
        if (best <= 1e-300) return false;
        if (pivot != col) {
            for (int c = 0; c < 8; ++c) {
                const double t = aug[col][c];
                aug[col][c] = aug[pivot][c];
                aug[pivot][c] = t;
            }
        }
        const double inv = 1.0 / aug[col][col];
        for (int c = 0; c < 8; ++c) aug[col][c] *= inv;
        for (int r = 0; r < 4; ++r) {
            if (r == col) continue;
            const double f = aug[r][col];
            if (f == 0.0) continue;
            for (int c = 0; c < 8; ++c) aug[r][c] -= f * aug[col][c];
        }
    }
    for (int r = 0; r < 4; ++r)
        for (int c = 0; c < 4; ++c) out.m[c * 4 + r] = aug[r][4 + c];
    return true;
}

/// One-shot diagnostics (single-threaded builder-style guards).
void LogOnce(const char* msg) {
    static bool logged = false;
    if (logged) return;
    logged = true;
    std::fprintf(stderr, "[ViewpointMetricProfiler] %s\n", msg);
}

/// Simple deterministic pseudo-random sub-pixel jitter in [-0.5, 0.5].
std::pair<float, float> GetPixelJitter(std::uint32_t i, std::uint32_t j, std::uint32_t seed) {
    if (seed == 0) return { 0.0f, 0.0f };
    std::uint32_t h = seed ^ (i * 0x45d9f3b) ^ (j * 0x119de1f3);
    h = ((h >> 16) ^ h) * 0x45d9f3b;
    h = ((h >> 16) ^ h) * 0x45d9f3b;
    h = (h >> 16) ^ h;
    std::uint32_t h2 = h ^ 0x9e3779b9;
    h2 = ((h2 >> 16) ^ h2) * 0x45d9f3b;
    h2 = (h2 >> 16) ^ h2;
    const float jx = (float(h % 10000u) / 10000.0f) - 0.5f;
    const float jy = (float(h2 % 10000u) / 10000.0f) - 0.5f;
    return { jx, jy };
}

/// Surface area of a BoundingBox: 2 * (dx*dy + dy*dz + dz*dx), 0 if degenerate.
double BoxSurfaceArea(const BoundingBox& box) {
    const double dx = std::max(0.0, double(box.max.x) - double(box.min.x));
    const double dy = std::max(0.0, double(box.max.y) - double(box.min.y));
    const double dz = std::max(0.0, double(box.max.z) - double(box.min.z));
    return 2.0 * (dx * dy + dy * dz + dz * dx);
}

// FROZEN collection constant (owner decision 2026-10-16, scale-aware-epsilons-unwired):
// ray origins sit on this plane, so it is part of every recorded dataset. The
// scale-aware value (1% of R = 0.00125 on the bunny) was measured on the 240-view
// bunny set: 503 of 29040 cost entries change by <= 0.26 %, no bestAxis / bestT /
// view-depth label changes, but every dataset and verdict loses byte identity.
// Do not replace it with MakeScaleAwareEpsilons without regenerating the datasets.
constexpr double kNearPlane = ViewpointMetricProfiler::kRayGridNearPlane;
constexpr double kFarPlane  = 1000.0;

} // namespace

void ViewpointMetricProfiler::GenerateRayGrid(const Camera3D& camera,
                                             std::uint32_t gridResolution,
                                             float aspectRatio,
                                             std::vector<Ray>& outRays,
                                             std::uint32_t jitterSeed) {
    outRays.clear();

    // Config validation (plan section 2.2): M clamped to [16, 128] (default
    // 64); non-finite camera parameters yield an empty grid, logged once.
    std::uint32_t M = gridResolution;
    if (M < 16) M = 16;
    if (M > 128) M = 128;
    const bool finiteCam =
        std::isfinite(camera.position.x) && std::isfinite(camera.position.y) &&
        std::isfinite(camera.position.z) && std::isfinite(camera.target.x) &&
        std::isfinite(camera.target.y) && std::isfinite(camera.target.z) &&
        std::isfinite(camera.up.x) && std::isfinite(camera.up.y) &&
        std::isfinite(camera.up.z) && std::isfinite(camera.fovy) &&
        std::isfinite(aspectRatio) && camera.fovy > 0.0f && camera.fovy < 180.0f;
    if (!finiteCam) {
        LogOnce("invalid camera or aspect (non-degenerate finite input required); empty grid");
        return;
    }

    const std::size_t totalRays = static_cast<std::size_t>(M) * M;
    // L1: the caller reserve()s M*M entries once per view, so this resize
    // hits reserved capacity and performs NO allocation for a conforming
    // caller (T8 asserts capacity is unchanged); it only materializes size.
    outRays.resize(totalRays);

    // Build V, P, VP = P*V (apply V first), then invert ONCE in double.
    const DMat4 matView = BuildLookAt(camera.position, camera.target, camera.up);
    DMat4 matProj{};
    const double fovyRad = double(camera.fovy) * (3.14159265358979323846 / 180.0);
    const double aspect = (aspectRatio > 0.0f) ? double(aspectRatio) : 1.0;
    if (camera.projection == CAMERA_ORTHOGRAPHIC) {
        const double top = double(camera.fovy) * 0.5;
        const double right = top * aspect;
        matProj = BuildOrtho(-right, right, -top, top, kNearPlane, kFarPlane);
    } else {
        matProj = BuildPerspective(fovyRad, aspect, kNearPlane, kFarPlane);
    }
    const DMat4 matVP = Mul(matProj, matView); // clip = P * (V * world)
    DMat4 invVP{};
    if (!Invert(matVP, invVP)) {
        LogOnce("view-projection matrix is singular; empty grid");
        outRays.clear();
        return;
    }

    // Ray generation (plan section 3): unproject the near/far clip points
    // and PERFORM THE PERSPECTIVE w-DIVIDE — Vector3Transform-style raw xyz
    // is NOT a valid unprojection for a projective matrix (it produced
    // origins ~100x off for every off-center pixel).
    std::size_t idx = 0;
    for (std::uint32_t j = 0; j < M; ++j) {
        for (std::uint32_t i = 0; i < M; ++i) {
            const auto [jx, jy] = GetPixelJitter(i, j, jitterSeed);
            const double u = (double(i) + 0.5 + double(jx)) / double(M) * 2.0 - 1.0;
            const double v = 1.0 - (double(j) + 0.5 + double(jy)) / double(M) * 2.0;

            const double nW = RowDot(invVP, 3, u, v, -1.0, 1.0);
            const double fW = RowDot(invVP, 3, u, v,  1.0, 1.0);
            if (nW == 0.0 || fW == 0.0) { // degenerate pixel; skip (hole)
                outRays[idx++] = Ray{ { 0.0f, 0.0f, 0.0f }, { 0.0f, 0.0f, 1.0f } };
                continue;
            }
            const Vector3 o = {
                float(RowDot(invVP, 0, u, v, -1.0, 1.0) / nW),
                float(RowDot(invVP, 1, u, v, -1.0, 1.0) / nW),
                float(RowDot(invVP, 2, u, v, -1.0, 1.0) / nW)
            };
            const Vector3 fp = {
                float(RowDot(invVP, 0, u, v, 1.0, 1.0) / fW),
                float(RowDot(invVP, 1, u, v, 1.0, 1.0) / fW),
                float(RowDot(invVP, 2, u, v, 1.0, 1.0) / fW)
            };
            Vector3 d = { fp.x - o.x, fp.y - o.y, fp.z - o.z };
            const float len = std::sqrt(d.x * d.x + d.y * d.y + d.z * d.z);
            if (len > 0.0f) {
                d.x /= len; d.y /= len; d.z /= len;
            } else {
                d = { 0.0f, 0.0f, 1.0f }; // degenerate direction guard
            }
            outRays[idx++] = Ray{ o, d };
        }
    }
}

ViewpointMetrics ViewpointMetricProfiler::ProfileViewpoint(
    const nosp::spatial::FlatBVH& bvh,
    std::span<const nosp::spatial::Triangle> tris,
    std::span<const Ray> rays,
    std::span<nosp::spatial::RayHit> outHits,
    const ViewpointProfilerConfig& config) {

    ViewpointMetrics metrics{};
    if (rays.empty() || bvh.nodes.empty()) return metrics;
    if (!std::isfinite(config.ct) || !std::isfinite(config.ci)) {
        LogOnce("non-finite cost weights; returning zeroed metrics");
        return metrics;
    }
    // L4 zero-allocation contract: the RayHit scratch MUST be caller-owned
    // and sized; failing fast beats silently allocating per call (the
    // pre-fix implementation heap-allocated M*RayHit entries per candidate —
    // 150 allocations per view).
    if (outHits.size() < rays.size()) {
        LogOnce("outHits scratch smaller than ray set; caller must size it (L4)");
        return metrics;
    }

    // Delegation contract (plan section 2.1): TraceRaySet does the traversal.
    const nosp::spatial::TraversalStats stats = nosp::spatial::TraceRaySet(
        bvh, tris, rays, outHits.subspan(0, rays.size()));

    metrics.boxTests = stats.boxTests;
    metrics.triTests = stats.triTests;
    metrics.maxDepth = stats.maxDepth;
    metrics.primaryCost = double(config.ct) * double(stats.boxTests) +
                          double(config.ci) * double(stats.triTests);

    std::uint32_t hitCount = 0;
    for (std::size_t i = 0; i < rays.size(); ++i) {
        if (outHits[i].t >= 0.0f) ++hitCount;
    }
    metrics.hitCount = hitCount;
    metrics.hitCoverage = float(hitCount) / float(rays.size());

    // Auxiliary root-child metrics (plan section 3.1): overlap via one
    // direct double-slab pass, area ratio = SA(L) / (SA(L) + SA(R)).
    if (bvh.nodes.size() >= 3 && bvh.nodes[0].count == 0) {
        const auto& leftChild = bvh.nodes[bvh.nodes[0].leftOrFirst];
        const auto& rightChild = bvh.nodes[bvh.nodes[0].leftOrFirst + 1];

        const double saL = BoxSurfaceArea(leftChild.box);
        const double saR = BoxSurfaceArea(rightChild.box);
        metrics.childAreaRatio =
            (saL + saR > 0.0) ? float(saL / (saL + saR)) : 0.0f;

        std::uint32_t overlapRays = 0;
        for (std::size_t i = 0; i < rays.size(); ++i) {
            const Ray& ray = rays[i];
            const Vector3 invDir = {
                1.0f / ray.direction.x, 1.0f / ray.direction.y, 1.0f / ray.direction.z
            };
            const float tL = nosp::spatial::detail::SlabTestInv(leftChild.box, ray, invDir, 1e30f);
            const float tR = nosp::spatial::detail::SlabTestInv(rightChild.box, ray, invDir, 1e30f);
            if (tL >= 0.0f && tR >= 0.0f) ++overlapRays;
        }
        metrics.childOverlapRays = overlapRays;
    }

    return metrics;
}

} // namespace nosp::camera

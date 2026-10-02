#include "nosp/spatial/ViewpointMetricProfiler.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <mutex>
#include <numeric>

namespace nosp::spatial {

namespace {

// ---------------------------------------------------------------------------
// Local POD math — repo R6 convention: this file calls NO Raylib functions.
// Vector3/BoundingBox are used as plain data only.
// ---------------------------------------------------------------------------

[[nodiscard]] inline float Dot3(const Vector3& a, const Vector3& b) {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

[[nodiscard]] inline Vector3 Sub3(const Vector3& a, const Vector3& b) {
    return { a.x - b.x, a.y - b.y, a.z - b.z };
}

[[nodiscard]] inline Vector3 Add3(const Vector3& a, const Vector3& b) {
    return { a.x + b.x, a.y + b.y, a.z + b.z };
}

[[nodiscard]] inline Vector3 Scale3(const Vector3& a, float s) {
    return { a.x * s, a.y * s, a.z * s };
}

[[nodiscard]] inline Vector3 Cross3(const Vector3& a, const Vector3& b) {
    return { a.y * b.z - a.z * b.y,
             a.z * b.x - a.x * b.z,
             a.x * b.y - a.y * b.x };
}

[[nodiscard]] inline float Len3(const Vector3& a) {
    return std::sqrt(a.x * a.x + a.y * a.y + a.z * a.z);
}

[[nodiscard]] inline Vector3 Norm3(const Vector3& a) {
    const float len = Len3(a);
    if (len <= 0.0f) return { 0.0f, 0.0f, 0.0f };
    const float inv = 1.0f / len;
    return { a.x * inv, a.y * inv, a.z * inv };
}

[[nodiscard]] inline bool Finite3(const Vector3& a) {
    return std::isfinite(a.x) && std::isfinite(a.y) && std::isfinite(a.z);
}

// ---------------------------------------------------------------------------
// Thread-safe one-shot diagnostics (std::once_flag — the only shared state in
// this translation unit; every other helper is pure).
// ---------------------------------------------------------------------------

void LogGridOnce() {
    static std::once_flag flag;
    std::call_once(flag, [] {
        std::fprintf(stderr,
                     "[spatial::ViewpointMetricProfiler] scratch buffer too small; "
                     "caller must size it (fail-fast, zeroed result)\n");
    });
}

void LogFrustumOnce() {
    static std::once_flag flag;
    std::call_once(flag, [] {
        std::fprintf(stderr,
                     "[spatial::ViewpointMetricProfiler] frustum could not be "
                     "recovered as a perspective frame (orthographic, degenerate, or "
                     "mis-ordered planes); overdraw metrics zeroed, culling still computed\n");
    });
}

// ---------------------------------------------------------------------------
// 3x3 solve via Cramer's rule in double (deterministic, allocation-free).
// ---------------------------------------------------------------------------

bool Solve3x3(const float A[3][3], const float b[3], float x[3]) {
    const double a00 = A[0][0], a01 = A[0][1], a02 = A[0][2];
    const double a10 = A[1][0], a11 = A[1][1], a12 = A[1][2];
    const double a20 = A[2][0], a21 = A[2][1], a22 = A[2][2];

    const double det =
        a00 * (a11 * a22 - a12 * a21) -
        a01 * (a10 * a22 - a12 * a20) +
        a02 * (a10 * a21 - a11 * a20);

    if (!std::isfinite(det) || std::fabs(det) < 1e-12) return false;

    const double d0 = b[0], d1 = b[1], d2 = b[2];

    const double detX =
        d0 * (a11 * a22 - a12 * a21) -
        a01 * (d1 * a22 - a12 * d2) +
        a02 * (d1 * a21 - a11 * d2);
    const double detY =
        a00 * (d1 * a22 - a12 * d2) -
        d0 * (a10 * a22 - a12 * a20) +
        a02 * (a10 * d2 - d1 * a20);
    const double detZ =
        a00 * (a11 * d2 - d1 * a21) -
        a01 * (a10 * d2 - d1 * a20) +
        d0 * (a10 * a21 - a11 * a20);

    x[0] = static_cast<float>(detX / det);
    x[1] = static_cast<float>(detY / det);
    x[2] = static_cast<float>(detZ / det);
    return true;
}

// ---------------------------------------------------------------------------
// Rasterizer helpers.
// ---------------------------------------------------------------------------

/// One view-space vertex: x/y are the tangential components, d the depth
/// along `forward` (d > 0 in front of the eye).
struct ViewVert {
    float x;
    float y;
    float d;
};

/// Sutherland-Hodgman clip of a triangle against d >= clipD. Writes 0, 3, or 4
/// vertices (a half-plane can only split a triangle into those cases).
int ClipNear(const ViewVert in[3], float clipD, ViewVert out[4]) {
    int n = 0;
    for (int i = 0; i < 3; ++i) {
        const ViewVert& a = in[i];
        const ViewVert& b = in[(i + 1) % 3];
        const bool inA = a.d >= clipD;
        const bool inB = b.d >= clipD;
        if (inA) out[n++] = a;
        if (inA != inB) {
            // Differing status guarantees b.d - a.d != 0.
            const float t = (clipD - a.d) / (b.d - a.d);
            ViewVert m;
            m.x = a.x + t * (b.x - a.x);
            m.y = a.y + t * (b.y - a.y);
            m.d = clipD;
            out[n++] = m;
        }
    }
    return n;
}

/// Inclusive point-in-triangle rasterization of one screen-space triangle
/// (grid pixel units, origin top-left). Edge functions are double-sided so
/// back-facing winding is fine. The pixel iteration range is clamped to the
/// grid, while the edge tests use the true geometry, so triangles extending
/// off-screen rasterize correctly over the visible cells only. The inclusive
/// boundary test may double-count pixels that fall exactly on a shared edge;
/// for a metric estimate over thousands of pixels this is negligible.
void RasterizeScreenTriangle(float ax, float ay, float bx, float by,
                             float cx, float cy,
                             std::span<std::uint32_t> grid, std::uint32_t M) {
    // Clamp the span before the float->int conversion so an extreme grazing
    // projection can never overflow an int; the actual pixel range is clamped
    // to the grid below anyway.
    auto clampCoord = [](float v) { return std::clamp(v, -1.0e6f, 1.0e6f); };
    const float minX = clampCoord(std::min({ ax, bx, cx }));
    const float maxX = clampCoord(std::max({ ax, bx, cx }));
    const float minY = clampCoord(std::min({ ay, by, cy }));
    const float maxY = clampCoord(std::max({ ay, by, cy }));
    if (!std::isfinite(minX) || !std::isfinite(maxX) ||
        !std::isfinite(minY) || !std::isfinite(maxY)) {
        return;
    }

    // Pixel (px, py) centers at (px + 0.5, py + 0.5).
    int x0 = static_cast<int>(std::ceil(minX - 0.5f));
    int x1 = static_cast<int>(std::floor(maxX - 0.5f));
    int y0 = static_cast<int>(std::ceil(minY - 0.5f));
    int y1 = static_cast<int>(std::floor(maxY - 0.5f));

    if (x1 < 0 || y1 < 0 || x0 >= static_cast<int>(M) || y0 >= static_cast<int>(M)) {
        return;
    }
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 >= static_cast<int>(M)) x1 = static_cast<int>(M) - 1;
    if (y1 >= static_cast<int>(M)) y1 = static_cast<int>(M) - 1;

    for (int py = y0; py <= y1; ++py) {
        const float sy = static_cast<float>(py) + 0.5f;
        for (int px = x0; px <= x1; ++px) {
            const float sx = static_cast<float>(px) + 0.5f;
            const float e0 = (sx - ax) * (by - ay) - (sy - ay) * (bx - ax);
            const float e1 = (sx - bx) * (cy - by) - (sy - by) * (cx - bx);
            const float e2 = (sx - cx) * (ay - cy) - (sy - cy) * (ax - cx);
            const bool inside = (e0 >= 0.0f && e1 >= 0.0f && e2 >= 0.0f) ||
                                (e0 <= 0.0f && e1 <= 0.0f && e2 <= 0.0f);
            if (inside) {
                ++grid[static_cast<std::size_t>(py) * M + static_cast<std::size_t>(px)];
            }
        }
    }
}

/// Transform a triangle to view space, clip at the near plane, perspective-
/// project, and rasterize the resulting convex polygon into `grid`. No return:
/// per-pixel counts are read back by a single sweep in the caller.
void RasterizeTriangle(const Triangle& t, const ViewFrame& f,
                       std::span<std::uint32_t> grid, std::uint32_t M) {
    const Vector3 v[3] = { t.v0, t.v1, t.v2 };
    ViewVert vv[3];
    for (int i = 0; i < 3; ++i) {
        const Vector3 rel = Sub3(v[i], f.eye);
        vv[i].x = Dot3(rel, f.right);
        vv[i].y = Dot3(rel, f.up);
        vv[i].d = Dot3(rel, f.forward);
    }

    // Clip against the near plane (with a small relative guard) so no vertex
    // can land at d <= 0 and blow up the perspective divide.
    const float clipD = f.nearDist * (1.0f + 1e-4f);
    ViewVert poly[4];
    const int n = ClipNear(vv, clipD, poly);
    if (n < 3) return;

    float sx[4];
    float sy[4];
    for (int i = 0; i < n; ++i) {
        const float invD = 1.0f / poly[i].d; // d >= clipD > 0
        const float ndcX = poly[i].x * invD / f.tanHalfH;
        const float ndcY = poly[i].y * invD / f.tanHalfV;
        sx[i] = (ndcX * 0.5f + 0.5f) * static_cast<float>(M);
        sy[i] = (0.5f - ndcY * 0.5f) * static_cast<float>(M);
    }

    // Fan-triangulate the convex clip polygon.
    for (int i = 1; i + 1 < n; ++i) {
        RasterizeScreenTriangle(sx[0], sy[0], sx[i], sy[i], sx[i + 1], sy[i + 1],
                                grid, M);
    }
}

/// Tight AABB of one triangle (min/max over three vertices).
BoundingBox TriAABB(const Triangle& t) {
    BoundingBox b;
    b.min = { std::min({ t.v0.x, t.v1.x, t.v2.x }),
              std::min({ t.v0.y, t.v1.y, t.v2.y }),
              std::min({ t.v0.z, t.v1.z, t.v2.z }) };
    b.max = { std::max({ t.v0.x, t.v1.x, t.v2.x }),
              std::max({ t.v0.y, t.v1.y, t.v2.y }),
              std::max({ t.v0.z, t.v1.z, t.v2.z }) };
    return b;
}

/// Core single-pass profile over a triangle subset.
///
/// \param subset When non-null, points at `count` triangle indices; when null,
///               the subset is the identity 0..count-1 (whole set).
/// \param frame  Recovered view frame; rasterization is skipped when !valid.
[[nodiscard]] OverdrawMetrics ProfileSet(
    std::span<const Triangle> tris,
    const std::uint32_t* subset,
    std::size_t count,
    const Frustum& frustum,
    const ViewFrame& frame,
    std::span<std::uint32_t> grid,
    std::uint32_t M) {

    OverdrawMetrics m;
    m.gridResolution = M;
    m.totalTriangles = static_cast<std::uint32_t>(count);

    // Zero only the M*M region actually used; a larger caller grid is legal.
    std::fill(grid.begin(), grid.begin() + static_cast<std::ptrdiff_t>(M) * M, 0u);

    for (std::size_t i = 0; i < count; ++i) {
        const std::size_t idx = subset ? static_cast<std::size_t>(subset[i]) : i;
        if (idx >= tris.size()) continue; // caller bug guard: skip, never OOB

        const Triangle& t = tris[idx];
        if (!Finite3(t.v0) || !Finite3(t.v1) || !Finite3(t.v2)) {
            ++m.culledTriangles; // non-finite geometry contributes nothing
            continue;
        }

        const BoundingBox box = TriAABB(t);
        if (!frustum.Intersects(box)) {
            ++m.culledTriangles;
            continue;
        }
        ++m.visibleTriangles;

        if (frame.valid) {
            RasterizeTriangle(t, frame, grid, M);
        }
    }

    // Single sweep: covered pixels, peak depth, and total fragments (the sum
    // of the grid IS totalFragments, so there is one source of truth).
    const std::size_t cellCount = static_cast<std::size_t>(M) * M;
    std::uint64_t covered = 0;
    std::uint64_t fragments = 0;
    std::uint32_t peak = 0;
    for (std::size_t c = 0; c < cellCount; ++c) {
        const std::uint32_t layers = grid[c];
        if (layers > 0) {
            ++covered;
            fragments += layers;
            if (layers > peak) peak = layers;
        }
    }
    m.coveredPixels = covered;
    m.totalFragments = fragments;
    m.depthComplexityMax = peak;

    if (m.totalTriangles > 0) {
        m.cullingRatio = static_cast<float>(m.culledTriangles) /
                         static_cast<float>(m.totalTriangles);
    }
    if (covered > 0) {
        m.overdrawFactor = static_cast<float>(static_cast<double>(fragments) /
                                               static_cast<double>(covered));
    }
    if (M > 0) {
        m.depthComplexityAvg = static_cast<float>(static_cast<double>(fragments) /
                                                  static_cast<double>(cellCount));
    }
    return m;
}

/// Clamp gridResolution to the frozen [16, 128] band.
[[nodiscard]] inline std::uint32_t ClampResolution(std::uint32_t r) {
    if (r < 16) return 16;
    if (r > 128) return 128;
    return r;
}

} // namespace

// ---------------------------------------------------------------------------
// Public API
// ---------------------------------------------------------------------------

bool ViewpointMetricProfiler::RecoverViewFrame(const Frustum& frustum, ViewFrame& out) {
    out = ViewFrame{};

    // All four side plane normals and the near normal must be finite unit-ish.
    for (int i = 0; i < 5; ++i) {
        if (!Finite3(frustum.planes[i].normal)) return false;
    }

    // forward = near plane normal (inward => points into the scene), frozen
    // order planes[4] = Near.
    const Vector3 fwd = Norm3(frustum.planes[4].normal);
    if (!Finite3(fwd) || Len3(fwd) <= 0.0f) return false;

    // Right/up axes fall out of the side-plane normals:
    //   nL = normalize(right + fwd*tanHalfH), nR = normalize(-right + fwd*tanHalfH)
    //   => nL - nR is parallel to right, nL + nR is parallel to fwd.
    const Vector3 rightRaw = Sub3(frustum.planes[0].normal, frustum.planes[1].normal);
    const Vector3 upRaw = Sub3(frustum.planes[2].normal, frustum.planes[3].normal);

    // Gram-Schmidt right against forward, then up = cross(right, forward).
    const Vector3 rightG = Sub3(rightRaw, Scale3(fwd, Dot3(fwd, rightRaw)));
    const Vector3 right = Norm3(rightG);
    if (!Finite3(right) || Len3(right) <= 0.0f) return false;
    const Vector3 up = Norm3(Cross3(right, fwd));
    if (!Finite3(up)) return false;

    // Half-angle tangents: tanHalfH = dot(nL + nR, fwd) / |nL - nR| (and the
    // vertical analogue) — exact when the side normals are unit and symmetric.
    const float denomH = Len3(rightRaw);
    const float denomV = Len3(upRaw);
    const float numH = Dot3(Add3(frustum.planes[0].normal, frustum.planes[1].normal), fwd);
    const float numV = Dot3(Add3(frustum.planes[2].normal, frustum.planes[3].normal), fwd);
    if (denomH <= 0.0f || denomV <= 0.0f) return false;
    const float th = numH / denomH;
    const float tv = numV / denomV;
    if (!std::isfinite(th) || !std::isfinite(tv) || th <= 0.0f || tv <= 0.0f) {
        return false;
    }

    // Eye = apex = intersection of three side planes (dot(n, eye) = -d).
    const float A[3][3] = {
        { frustum.planes[0].normal.x, frustum.planes[0].normal.y, frustum.planes[0].normal.z },
        { frustum.planes[1].normal.x, frustum.planes[1].normal.y, frustum.planes[1].normal.z },
        { frustum.planes[2].normal.x, frustum.planes[2].normal.y, frustum.planes[2].normal.z },
    };
    const float b[3] = {
        -frustum.planes[0].distance,
        -frustum.planes[1].distance,
        -frustum.planes[2].distance,
    };
    float eye[3];
    if (!Solve3x3(A, b, eye)) return false;

    // Near/far distances along forward (planes[4]=Near, planes[5]=Far).
    const float eyeDotFwd = eye[0] * fwd.x + eye[1] * fwd.y + eye[2] * fwd.z;
    const float nearDist = -frustum.planes[4].distance - eyeDotFwd;
    const float farDist = frustum.planes[5].distance - eyeDotFwd;
    if (!std::isfinite(nearDist) || !std::isfinite(farDist) ||
        nearDist <= 0.0f || farDist <= nearDist) {
        return false;
    }

    out.eye = { eye[0], eye[1], eye[2] };
    out.forward = fwd;
    out.right = right;
    out.up = up;
    out.nearDist = nearDist;
    out.farDist = farDist;
    out.tanHalfH = th;
    out.tanHalfV = tv;
    out.valid = true;
    return true;
}

OverdrawMetrics ViewpointMetricProfiler::ProfileOverdraw(
    std::span<const Triangle> tris,
    const Frustum& frustum,
    std::span<std::uint32_t> fragmentGrid,
    const OverdrawConfig& config) {

    const std::uint32_t M = ClampResolution(config.gridResolution);
    const std::size_t need = static_cast<std::size_t>(M) * M;
    if (fragmentGrid.size() < need) {
        LogGridOnce();
        return OverdrawMetrics{};
    }

    ViewFrame frame;
    const bool frameOk = RecoverViewFrame(frustum, frame);
    if (!frameOk) LogFrustumOnce();

    return ProfileSet(tris, /*subset=*/nullptr, tris.size(), frustum, frame,
                      fragmentGrid, M);
}

SplitMetrics ViewpointMetricProfiler::EvaluateSplit(
    std::span<const Triangle> tris,
    const SplitPlane& plane,
    const Frustum& frustum,
    std::span<std::uint32_t> indices,
    std::span<std::uint32_t> fragmentGrid,
    const OverdrawConfig& config) {

    SplitMetrics result;
    const std::size_t N = tris.size();
    if (N == 0) return result;
    if (indices.size() < N) {
        LogGridOnce(); // shared fail-fast logger: scratch undersized
        return result;
    }

    // Stage 1: centroid classification into [left | right] (allocation-free
    // permutation, same contract as MeshSplitter::ClassifyTriangles).
    std::iota(indices.begin(), indices.begin() + static_cast<std::ptrdiff_t>(N), 0u);
    std::uint32_t leftCount = 0;
    MeshSplitter::ClassifyTriangles(plane, tris, indices.subspan(0, N), leftCount);
    const std::uint32_t rightCount = static_cast<std::uint32_t>(N) - leftCount;
    result.leftCount = leftCount;
    result.rightCount = rightCount;
    result.reject = MeshSplitter::ValidateSplit(leftCount, rightCount,
                                                config.minTriangleRatio);

    const std::uint32_t M = ClampResolution(config.gridResolution);
    const std::size_t need = static_cast<std::size_t>(M) * M;
    if (fragmentGrid.size() < need) {
        LogGridOnce();
        return result;
    }

    ViewFrame frame;
    const bool frameOk = RecoverViewFrame(frustum, frame);
    if (!frameOk) LogFrustumOnce();

    // left child = indices[0 .. leftCount), right child = indices[leftCount .. N).
    const std::uint32_t* base = indices.data();
    result.left = ProfileSet(tris, base, leftCount, frustum, frame, fragmentGrid, M);
    result.right = ProfileSet(tris, base + leftCount, rightCount, frustum, frame,
                              fragmentGrid, M);
    result.combined = ProfileSet(tris, /*subset=*/nullptr, N, frustum, frame,
                                 fragmentGrid, M);
    return result;
}

SplitMetrics ViewpointMetricProfiler::EvaluateSplit(
    std::span<const Triangle> tris,
    int axis, float offset, const BoundingBox& sceneBounds,
    const Frustum& frustum,
    std::span<std::uint32_t> indices,
    std::span<std::uint32_t> fragmentGrid,
    const OverdrawConfig& config) {

    const SplitPlane plane = SplitPlane::AxisAligned(axis, sceneBounds, offset);
    return EvaluateSplit(tris, plane, frustum, indices, fragmentGrid, config);
}

} // namespace nosp::spatial

// Tests for nosp::render::SplatRasterizerRef, DepthCutoff and Psnr (plan
// .ignore/implementation/plan_gaussian_splat_view_culling.md, Stage 3 rows for
// test_splat_rasterizer_ref). Self-contained harness.
//
// Projection ground truth: the projection test replicates the shipped formula
// in double (ShippedCov) and checks it against a FINITE-DIFFERENCE Jacobian of
// the perspective map computed from world points (central differences). The
// FD path uses no W matrix, so it is independent of the convention under test.
// Two donor-form transcriptions are evaluated and REPORTED (not gated).

#include "nosp/render/SplatRasterizerRef.hpp"

#include "nosp/render/FrustumExtractor.hpp"
#include "nosp/render/SplatCloud.hpp"
#include "nosp/spatial/SpatialIndex.hpp"

#include "../NoAllocTestHarness.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <limits>
#include <random>
#include <span>
#include <vector>

using namespace nosp;
using namespace nosp::render;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++g_checks;                                                                  \
        if (!(cond)) {                                                               \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

#define CHECK_NEAR(a, b, tol)                                                        \
    do {                                                                             \
        ++g_checks;                                                                  \
        const double _va = (a), _vb = (b);                                           \
        if (std::abs(_va - _vb) > (tol)) {                                           \
            ++g_failures;                                                            \
            std::fprintf(stderr, "FAIL %s:%d: %s (=%g) !~ %s (=%g)\n",               \
                         __FILE__, __LINE__, #a, _va, #b, _vb);                      \
        }                                                                            \
    } while (0)

constexpr int kImg = 256;
constexpr double kPi = 3.14159265358979323846;

using V3 = std::array<double, 3>;
using M3 = std::array<std::array<double, 3>, 3>;

struct SplatSpec {
    Vector3 mean{ 0.0f, 0.0f, 0.0f };
    Vector3 scale{ 0.01f, 0.01f, 0.01f };
    Quaternion rotation{ 0.0f, 0.0f, 0.0f, 1.0f };
    float opacity = 0.5f;
    Vector3 rgb{ 1.0f, 1.0f, 1.0f };
};

SplatCloud MakeCloud(const std::vector<SplatSpec>& specs) {
    SplatCloud cloud;
    cloud.Resize(specs.size());
    for (std::size_t i = 0; i < specs.size(); ++i) {
        cloud.mean[i] = specs[i].mean;
        cloud.scale[i] = specs[i].scale;
        cloud.rotation[i] = specs[i].rotation;
        cloud.opacity[i] = specs[i].opacity;
        cloud.rgb[i] = specs[i].rgb;
    }
    ComputeCovariances(cloud);
    return cloud;
}

Camera3D MakeCamera(Vector3 pos, Vector3 target = Vector3{ 0.0f, 0.0f, 0.0f }) {
    Camera3D cam{};
    cam.position = pos;
    cam.target = target;
    cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy = 45.0f;
    cam.projection = CAMERA_PERSPECTIVE;
    return cam;
}

SplatView MakeView(const Camera3D& cam) {
    SplatView view;
    view.cam = cam;
    view.width = kImg;
    view.height = kImg;
    view.nearDist = 0.01f;
    view.farDist = 100.0f;
    return view;
}

/// Render and copy the image out (the copy is test-side, outside any no-alloc scope).
bool RenderInto(SplatRasterizerRef& rast, const SplatCloud& cloud, const SplatView& view,
                const DepthCutoff& cutoff, SplatRenderCounters& counters, std::vector<float>& image) {
    const bool ok = rast.Render(cloud, view, cutoff, counters);
    const std::span<const float> img = rast.Image();
    image.assign(img.begin(), img.end());
    return ok;
}

/// Focal length in pixels for square pixels: fy = (H/2) / tan(fovy/2).
double FocalPx(double fovyDeg, int h) {
    return (0.5 * static_cast<double>(h)) / std::tan(0.5 * fovyDeg * kPi / 180.0);
}

Vector3 ToRl(const V3& v) {
    return Vector3{ static_cast<float>(v[0]), static_cast<float>(v[1]), static_cast<float>(v[2]) };
}

V3 Sub3(const V3& a, const V3& b) { return { a[0] - b[0], a[1] - b[1], a[2] - b[2] }; }
V3 Add3(const V3& a, const V3& b) { return { a[0] + b[0], a[1] + b[1], a[2] + b[2] }; }
V3 Scale3(const V3& a, double s) { return { a[0] * s, a[1] * s, a[2] * s }; }
double Dot3(const V3& a, const V3& b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
V3 Cross3(const V3& a, const V3& b) {
    return { a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0] };
}
V3 Unit3(const V3& a) { return Scale3(a, 1.0 / std::sqrt(Dot3(a, a))); }

/// Camera basis written independently in double (header CONVENTIONS).
struct TBasis {
    V3 pos{}, r{}, u{}, f{};
};

TBasis MakeTBasis(const Camera3D& cam) {
    TBasis b;
    b.pos = { cam.position.x, cam.position.y, cam.position.z };
    const V3 target = { cam.target.x, cam.target.y, cam.target.z };
    const V3 up = { cam.up.x, cam.up.y, cam.up.z };
    b.f = Unit3(Sub3(target, b.pos));
    b.r = Unit3(Cross3(b.f, up));
    b.u = Cross3(b.r, b.f);
    return b;
}

/// Perspective map of a WORLD point to pixels (no W matrix involved).
std::array<double, 2> ScreenOf(const TBasis& b, const V3& p, double fy) {
    const V3 d = Sub3(p, b.pos);
    const double x = Dot3(d, b.r);
    const double y = Dot3(d, b.u);
    const double z = Dot3(d, b.f);
    return { 0.5 * kImg + fy * x / z, 0.5 * kImg - fy * y / z };
}

/// Sigma = R diag(s^2) R^T with R from the (normalised) quaternion, x y z w.
M3 CovFromQuat(const Quaternion& q, const Vector3& s) {
    const double n = std::sqrt(static_cast<double>(q.x) * q.x + static_cast<double>(q.y) * q.y +
                               static_cast<double>(q.z) * q.z + static_cast<double>(q.w) * q.w);
    const double x = q.x / n, y = q.y / n, z = q.z / n, w = q.w / n;
    const M3 R = { { { 1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y) },
                     { 2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x) },
                     { 2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y) } } };
    const double sx = static_cast<double>(s.x) * s.x;
    const double sy = static_cast<double>(s.y) * s.y;
    const double sz = static_cast<double>(s.z) * s.z;
    M3 sigma{};
    for (int i = 0; i < 3; ++i) {
        for (int j = 0; j < 3; ++j) {
            sigma[i][j] = R[i][0] * sx * R[j][0] + R[i][1] * sy * R[j][1] + R[i][2] * sz * R[j][2];
        }
    }
    return sigma;
}

M3 Mul3(const M3& A, const M3& B) {
    M3 C{};
    for (int i = 0; i < 3; ++i) {
        for (int j = 0; j < 3; ++j) {
            for (int k = 0; k < 3; ++k) {
                C[i][j] += A[i][k] * B[k][j];
            }
        }
    }
    return C;
}

M3 Tr3(const M3& A) {
    M3 T{};
    for (int i = 0; i < 3; ++i) {
        for (int j = 0; j < 3; ++j) {
            T[i][j] = A[j][i];
        }
    }
    return T;
}

/// Symmetric 2x2 as (a, b, c) = ([a b; b c]).
struct Cov2 {
    double a = 0.0, b = 0.0, c = 0.0;
};

/// Frobenius-relative error between two symmetric 2x2 matrices (w.r.t. \p ref).
double RelFrob(const Cov2& x, const Cov2& ref) {
    const double da = x.a - ref.a;
    const double db = x.b - ref.b;
    const double dc = x.c - ref.c;
    const double num = std::sqrt(da * da + 2.0 * db * db + dc * dc);
    const double den = std::sqrt(ref.a * ref.a + 2.0 * ref.b * ref.b + ref.c * ref.c);
    return num / den;
}

M3 WMatrix(const TBasis& b) {
    return M3{ { { b.r[0], b.r[1], b.r[2] }, { b.u[0], b.u[1], b.u[2] }, { b.f[0], b.f[1], b.f[2] } } };
}

/// The shipped formula, replicated in double:
///   Sigma' = J W Sigma W^T J^T + 0.3 I, with J the analytic 2x3 Jacobian.
Cov2 ShippedCov(const TBasis& b, const V3& mean, const M3& sigma, double fy) {
    const V3 d = Sub3(mean, b.pos);
    const double x = Dot3(d, b.r), y = Dot3(d, b.u), z = Dot3(d, b.f);
    const double fx = fy;
    const M3 J = { { { fx / z, 0.0, -fx * x / (z * z) },
                     { 0.0, -fy / z, fy * y / (z * z) },
                     { 0.0, 0.0, 0.0 } } };
    const M3 JW = Mul3(J, WMatrix(b));
    const M3 S = Mul3(Mul3(JW, sigma), Tr3(JW));
    return Cov2{ S[0][0] + 0.3, S[0][1], S[1][1] + 0.3 };
}

/// Ground truth: central differences of the world-space perspective map at the
/// mean, Sigma'_fd = J_fd Sigma J_fd^T (+ 0.3 I when withLowPass).
Cov2 FiniteDiffCov(const TBasis& b, const V3& mean, const M3& sigma, double fy, double h, bool withLowPass) {
    double Jfd[2][3] = {};
    for (int c = 0; c < 3; ++c) {
        V3 e{ 0.0, 0.0, 0.0 };
        e[static_cast<std::size_t>(c)] = h;
        const auto plus = ScreenOf(b, Add3(mean, e), fy);
        const auto minus = ScreenOf(b, Sub3(mean, e), fy);
        Jfd[0][c] = (plus[0] - minus[0]) / (2.0 * h);
        Jfd[1][c] = (plus[1] - minus[1]) / (2.0 * h);
    }
    double S[2][2] = {};
    for (int k = 0; k < 2; ++k) {
        for (int l = 0; l < 2; ++l) {
            for (int i = 0; i < 3; ++i) {
                for (int j = 0; j < 3; ++j) {
                    S[k][l] += Jfd[k][i] * sigma[static_cast<std::size_t>(i)][static_cast<std::size_t>(j)] * Jfd[l][j];
                }
            }
        }
    }
    const double lp = withLowPass ? 0.3 : 0.0;
    return Cov2{ S[0][0] + lp, S[0][1], S[1][1] + lp };
}

/// J-only part of the finite-difference covariance (no low-pass), for donor comparison.
Cov2 FiniteDiffJPart(const TBasis& b, const V3& mean, const M3& sigma, double fy, double h) {
    return FiniteDiffCov(b, mean, sigma, fy, h, false);
}

/// 3x3 Jacobian of (x, y, z) -> (u, v, 0) in row-major (J3, third row zero).
M3 JView3(const TBasis& b, const V3& mean, double fy) {
    const V3 d = Sub3(mean, b.pos);
    const double x = Dot3(d, b.r), y = Dot3(d, b.u), z = Dot3(d, b.f);
    return M3{ { { fy / z, 0.0, -fy * x / (z * z) },
                 { 0.0, -fy / z, fy * y / (z * z) },
                 { 0.0, 0.0, 0.0 } } };
}

Cov2 Top2(const M3& m) {
    return Cov2{ m[0][0], m[0][1], m[1][1] };
}

/// Splatview donor, transcribed: T = W^T J^T (column-major reading made explicit),
/// cov = T^T Sigma T. Equals J W Sigma W^T J^T.
Cov2 SplatviewDonor(const TBasis& b, const V3& mean, const M3& sigma, double fy) {
    const M3 J3 = JView3(b, mean, fy);
    const M3 T = Mul3(Tr3(WMatrix(b)), Tr3(J3));
    return Top2(Mul3(Mul3(Tr3(T), sigma), T));
}

/// Maya donor, transcribed literally: M = Jt3 * W with Jt3 = J3^T, cov = M Sigma M^T.
Cov2 MayaDonor(const TBasis& b, const V3& mean, const M3& sigma, double fy) {
    const M3 J3 = JView3(b, mean, fy);
    const M3 M = Mul3(Tr3(J3), WMatrix(b));
    return Top2(Mul3(Mul3(M, sigma), Tr3(M)));
}

Quaternion RandomQuat(std::mt19937& rng) {
    std::normal_distribution<double> g(0.0, 1.0);
    double q[4] = { g(rng), g(rng), g(rng), g(rng) };
    const double n = std::sqrt(q[0] * q[0] + q[1] * q[1] + q[2] * q[2] + q[3] * q[3]);
    return Quaternion{ static_cast<float>(q[0] / n), static_cast<float>(q[1] / n),
                       static_cast<float>(q[2] / n), static_cast<float>(q[3] / n) };
}

/// Unit direction with |y| <= maxAbsY (keeps the camera up vector (0,1,0) valid).
V3 RandomDirection(std::mt19937& rng, double maxAbsY) {
    std::normal_distribution<double> g(0.0, 1.0);
    for (;;) {
        const V3 d = Unit3(V3{ g(rng), g(rng), g(rng) });
        if (std::abs(d[1]) <= maxAbsY) {
            return d;
        }
    }
}

/// Intensity moments (red channel as weight, pixel-centre coordinates).
struct Moments {
    double s0 = 0.0, mx = 0.0, my = 0.0;
    Cov2 cov{};
};

Moments MomentsOf(const std::vector<float>& img) {
    Moments m;
    double sx = 0.0, sy = 0.0;
    for (int py = 0; py < kImg; ++py) {
        for (int px = 0; px < kImg; ++px) {
            const double wgt = img[(static_cast<std::size_t>(py) * kImg + px) * 3];
            if (wgt <= 0.0) {
                continue;
            }
            m.s0 += wgt;
            sx += wgt * (px + 0.5);
            sy += wgt * (py + 0.5);
        }
    }
    m.mx = sx / m.s0;
    m.my = sy / m.s0;
    for (int py = 0; py < kImg; ++py) {
        for (int px = 0; px < kImg; ++px) {
            const double wgt = img[(static_cast<std::size_t>(py) * kImg + px) * 3];
            if (wgt <= 0.0) {
                continue;
            }
            const double dx = (px + 0.5) - m.mx;
            const double dy = (py + 0.5) - m.my;
            m.cov.a += wgt * dx * dx;
            m.cov.b += wgt * dx * dy;
            m.cov.c += wgt * dy * dy;
        }
    }
    m.cov.a /= m.s0;
    m.cov.b /= m.s0;
    m.cov.c /= m.s0;
    return m;
}

// ---------------------------------------------------------------------------
// 1. Single isotropic splat: closed form per pixel.
// ---------------------------------------------------------------------------
void TestSingleIsotropicSplat() {
    SplatSpec spec;
    spec.mean = Vector3{ 0.0f, 0.0f, 0.0f };
    spec.scale = Vector3{ 0.02f, 0.02f, 0.02f };
    spec.opacity = 0.5f;
    spec.rgb = Vector3{ 1.0f, 1.0f, 1.0f };
    const SplatCloud cloud = MakeCloud({ spec });
    const SplatView view = MakeView(MakeCamera(Vector3{ 0.0f, 0.0f, 2.0f }));

    SplatRasterizerRef rast;
    rast.Init(1, kImg, kImg, 1u << 20);
    SplatRenderCounters counters;
    std::vector<float> img;
    CHECK(RenderInto(rast, cloud, view, DepthCutoff::MakeNone(), counters, img));

    const double fy = FocalPx(45.0, kImg);
    const double s2 = (fy * 0.02 / 2.0) * (fy * 0.02 / 2.0) + 0.3; // s'^2
    const double threshold = 1.0 / 255.0;
    int drawn = 0;
    double maxErr = 0.0;
    int mismatches = 0;
    for (int py = 0; py < kImg; ++py) {
        for (int px = 0; px < kImg; ++px) {
            const double dx = (px + 0.5) - kImg * 0.5;
            const double dy = (py + 0.5) - kImg * 0.5;
            const double closed = 0.5 * std::exp(-0.5 * (dx * dx + dy * dy) / s2);
            const double got = img[(static_cast<std::size_t>(py) * kImg + px) * 3 + 0];
            if (std::abs(closed - threshold) < 1e-5) {
                continue; // threshold boundary: float rounding may go either way
            }
            if (closed < threshold) {
                if (got != 0.0) {
                    ++mismatches;
                }
            } else {
                ++drawn;
                const double err = std::abs(got - closed);
                maxErr = std::max(maxErr, err);
                if (err > 1e-4) {
                    ++mismatches;
                }
            }
        }
    }
    CHECK(mismatches == 0);
    CHECK(drawn > 100);
    std::printf("  isotropic splat: %d drawn pixels, max |rendered - closed| = %.3g\n", drawn, maxErr);
    CHECK(counters.splatsAfterFrustum == 1);
    CHECK(counters.splatsAfterCutoff == 1);
}

// ---------------------------------------------------------------------------
// 2. Anisotropic splat: the image's principal-axis angle matches the rotation.
// ---------------------------------------------------------------------------
void TestAnisotropicAngle() {
    const std::array<double, 6> thetas = { 0.0, 0.3, 0.7, 1.2, 2.0, 2.8 };
    for (double theta : thetas) {
        SplatSpec spec;
        spec.scale = Vector3{ 0.08f, 0.01f, 0.01f };
        // Rotation about the view axis (world z) by theta: local x -> (cos, sin, 0).
        spec.rotation = Quaternion{ 0.0f, 0.0f, static_cast<float>(std::sin(theta / 2.0)),
                                    static_cast<float>(std::cos(theta / 2.0)) };
        spec.opacity = 0.5f;
        const SplatCloud cloud = MakeCloud({ spec });
        const SplatView view = MakeView(MakeCamera(Vector3{ 0.0f, 0.0f, 2.0f }));

        SplatRasterizerRef rast;
        rast.Init(1, kImg, kImg, 1u << 20);
        SplatRenderCounters counters;
        std::vector<float> img;
        CHECK(RenderInto(rast, cloud, view, DepthCutoff::MakeNone(), counters, img));

        const Moments m = MomentsOf(img);
        CHECK(m.s0 > 0.0);
        // Screen v grows downward, so a world direction (cos, sin) appears at
        // image angle -theta. Principal-axis angle of the intensity moments:
        const double phi = 0.5 * std::atan2(2.0 * m.cov.b, m.cov.a - m.cov.c);
        const double diff = std::remainder(phi + theta, kPi); // phi should equal -theta (mod pi)
        std::printf("  theta=%.2f rad: image axis %.4f deg, expected %.4f deg\n", theta,
                    phi * 180.0 / kPi, -theta * 180.0 / kPi);
        CHECK(std::abs(diff) * 180.0 / kPi < 0.5);
    }
}

// ---------------------------------------------------------------------------
// 3. Projection convention: analytic formula vs finite-difference Jacobian over
//    10,000 random splats, plus donor-form REPORT (not gated).
// ---------------------------------------------------------------------------
void TestProjectionConvention() {
    std::mt19937 rng(20261016u);
    std::uniform_real_distribution<double> unif(0.0, 1.0);
    std::normal_distribution<double> g(0.0, 1.0);
    const double fy = FocalPx(45.0, kImg);

    int bad = 0;
    double worst = 0.0;
    double worstUV = 0.0;
    int replicaMatches = 0;
    int splatviewMatches = 0;
    int mayaMatches = 0;
    const int kSamples = 10000;
    for (int s = 0; s < kSamples; ++s) {
        const V3 dir = RandomDirection(rng, 0.9);
        const double radius = 2.0 + 3.0 * unif(rng);
        const Camera3D cam = MakeCamera(ToRl(Scale3(dir, radius)));
        const TBasis b = MakeTBasis(cam);

        // Mean within 0.5 of the origin (rounded to float, as the cloud stores it).
        const V3 mdir = Unit3(V3{ g(rng), g(rng), g(rng) });
        const Vector3 meanRl = ToRl(Scale3(mdir, 0.5 * std::cbrt(unif(rng))));
        const V3 mean = { static_cast<double>(meanRl.x), static_cast<double>(meanRl.y),
                          static_cast<double>(meanRl.z) };

        // Scales spanning 1:100 within [0.001, 0.1].
        const double logLo = std::log(0.001), logHi = std::log(0.1);
        const float s2 = static_cast<float>(std::exp(logLo + unif(rng) * (logHi - logLo)));
        const Vector3 scale{ 0.1f, 0.001f, s2 };
        const Quaternion q = RandomQuat(rng);
        const M3 sigma = CovFromQuat(q, scale);

        // Shipped code: detail::ProjectSplatCov2D on a one-splat cloud.
        SplatSpec spec;
        spec.mean = meanRl;
        spec.scale = scale;
        spec.rotation = q;
        spec.opacity = 0.5f;
        const SplatCloud one = MakeCloud({ spec });
        const SplatView view = MakeView(cam);
        float su = 0.0f, sv = 0.0f, sa = 0.0f, sb = 0.0f, sc = 0.0f;
        CHECK(detail::ProjectSplatCov2D(one, 0, view, su, sv, sa, sb, sc));
        const Cov2 shipped{ sa, sb, sc };

        // Ground truth: finite-difference Jacobian of the world-space perspective map.
        const Cov2 fd = FiniteDiffCov(b, mean, sigma, fy, 1e-4, true);
        const double rel = RelFrob(shipped, fd);
        worst = std::max(worst, rel);
        if (!(rel < 1e-3)) {
            ++bad;
        }
        const auto fdUV = ScreenOf(b, mean, fy);
        worstUV = std::max(worstUV, std::max(std::abs(su - fdUV[0]), std::abs(sv - fdUV[1])));

        // Test-side replica of the formula, checked against the same FD truth (report only).
        if (RelFrob(ShippedCov(b, mean, sigma, fy), fd) < 1e-3) {
            ++replicaMatches;
        }

        // Donor forms, against the J-only finite-difference part.
        const Cov2 fdJ = FiniteDiffJPart(b, mean, sigma, fy, 1e-4);
        if (RelFrob(SplatviewDonor(b, mean, sigma, fy), fdJ) < 1e-3) {
            ++splatviewMatches;
        }
        if (RelFrob(MayaDonor(b, mean, sigma, fy), fdJ) < 1e-3) {
            ++mayaMatches;
        }
    }
    CHECK(bad == 0);
    CHECK(worstUV < 1e-2);
    std::printf("  projection (shipped detail::ProjectSplatCov2D): %d splats, worst relative Frobenius error %.3g "
                "(gate 1e-3), %d over gate; worst screen-centre error %.3g px\n",
                kSamples, worst, bad, worstUV);
    std::printf("  REPORT test-side replica ShippedCov agrees with FD in %d/%d splats\n", replicaMatches, kSamples);
    std::printf("  REPORT donor form 'splatview' (J W Sigma W^T J^T): matches FD in %d/%d splats\n",
                splatviewMatches, kSamples);
    std::printf("  REPORT donor form 'Maya' literal (Jt3 * W, transposed reading): matches FD in %d/%d splats\n",
                mayaMatches, kSamples);
    std::printf("  REPORT (not gated): %s\n",
                (splatviewMatches == kSamples && mayaMatches == 0)
                    ? "only the splatview form matches; the Maya literal form is inconsistent with the perspective map"
                    : (mayaMatches == kSamples ? "the Maya literal form matches as well" : "partial agreement; see counts"));
}

/// Cross-check against the rendered image: one splat at the origin, camera at
/// z = 3. Intensity moments must match the analytic Sigma' (10 % loose: the 1/255
/// threshold and the 3-sigma tile rectangle truncate the tails).
void TestProjectionByRenderedMoments() {
    std::mt19937 rng(77u);
    const Quaternion q = RandomQuat(rng);
    SplatSpec spec;
    spec.scale = Vector3{ 0.06f, 0.03f, 0.015f };
    spec.rotation = q;
    spec.opacity = 0.9f;
    const SplatCloud cloud = MakeCloud({ spec });
    const Camera3D cam = MakeCamera(Vector3{ 0.0f, 0.0f, 3.0f });
    const SplatView view = MakeView(cam);

    SplatRasterizerRef rast;
    rast.Init(1, kImg, kImg, 1u << 18);
    SplatRenderCounters counters;
    std::vector<float> img;
    CHECK(RenderInto(rast, cloud, view, DepthCutoff::MakeNone(), counters, img));

    float su = 0.0f, sv = 0.0f, sa = 0.0f, sb = 0.0f, sc = 0.0f;
    CHECK(detail::ProjectSplatCov2D(cloud, 0, view, su, sv, sa, sb, sc));
    const Cov2 expected{ sa, sb, sc };
    const Moments m = MomentsOf(img);
    const double rel = RelFrob(m.cov, expected);
    std::printf("  rendered moments: a=%.3f b=%.3f c=%.3f  expected a=%.3f b=%.3f c=%.3f  (rel %.3g)\n",
                m.cov.a, m.cov.b, m.cov.c, expected.a, expected.b, expected.c, rel);
    CHECK(rel < 0.1);
}

// ---------------------------------------------------------------------------
// 4. Ordering: nearer splat wins regardless of input order.
// ---------------------------------------------------------------------------
void TestOrdering() {
    SplatSpec nearSplat;
    nearSplat.mean = Vector3{ 0.0f, 0.0f, 0.5f };
    nearSplat.scale = Vector3{ 0.02f, 0.02f, 0.02f };
    nearSplat.opacity = 0.99f;
    nearSplat.rgb = Vector3{ 1.0f, 0.0f, 0.0f };

    SplatSpec farSplat = nearSplat;
    farSplat.mean = Vector3{ 0.0f, 0.0f, -0.5f };
    farSplat.rgb = Vector3{ 0.0f, 1.0f, 0.0f };

    const SplatCloud ab = MakeCloud({ nearSplat, farSplat });
    const SplatCloud ba = MakeCloud({ farSplat, nearSplat });
    const SplatView view = MakeView(MakeCamera(Vector3{ 0.0f, 0.0f, 2.0f }));

    SplatRasterizerRef rast;
    rast.Init(2, kImg, kImg, 1u << 18);
    SplatRenderCounters c1, c2;
    std::vector<float> imgAB, imgBA;
    CHECK(RenderInto(rast, ab, view, DepthCutoff::MakeNone(), c1, imgAB));
    CHECK(RenderInto(rast, ba, view, DepthCutoff::MakeNone(), c2, imgBA));

    CHECK(imgAB.size() == imgBA.size());
    CHECK(imgAB.size() == static_cast<std::size_t>(kImg) * kImg * 3);
    CHECK(std::memcmp(imgAB.data(), imgBA.data(), imgAB.size() * sizeof(float)) == 0);

    const std::size_t centre = (static_cast<std::size_t>(127) * kImg + 127) * 3;
    const float red = imgAB[centre + 0];
    const float green = imgAB[centre + 1];
    std::printf("  centre pixel (127,127): red %.4f green %.4f\n", red, green);
    CHECK(red > 0.9f);
    CHECK(green < 0.1f);
}

// ---------------------------------------------------------------------------
// 5. Early termination: 20 opaque splats stacked along the view axis.
// ---------------------------------------------------------------------------
void TestEarlyTermination() {
    std::vector<SplatSpec> specs;
    for (int k = 0; k < 20; ++k) {
        SplatSpec s;
        s.mean = Vector3{ 0.0f, 0.0f, 1.5f - 0.05f * static_cast<float>(k) };
        s.scale = Vector3{ 0.05f, 0.05f, 0.05f };
        s.opacity = 0.99f;
        s.rgb = Vector3{ 1.0f, 1.0f, 1.0f };
        specs.push_back(s);
    }
    const SplatCloud cloud = MakeCloud(specs);
    const SplatView view = MakeView(MakeCamera(Vector3{ 0.0f, 0.0f, 2.0f }));

    SplatRasterizerRef rast;
    rast.Init(20, kImg, kImg, 1u << 20);
    SplatRenderCounters counters;
    std::vector<float> img;
    CHECK(RenderInto(rast, cloud, view, DepthCutoff::MakeNone(), counters, img));

    // Colour is white, so red = 1 - T_final exactly (alpha_k T_k telescopes).
    std::size_t covered = 0;
    std::size_t below085 = 0; // T certainly below 1e-4 (lower bound on saturated pixels)
    std::size_t below105 = 0; // T possibly below 1e-4 (upper bound on saturated pixels)
    for (std::size_t p = 0; p < static_cast<std::size_t>(kImg) * kImg; ++p) {
        const double red = img[p * 3];
        if (red <= 0.0) {
            continue;
        }
        ++covered;
        const double t = 1.0 - red;
        if (t < 0.85e-4) {
            ++below085;
        }
        if (t < 1.05e-4) {
            ++below105;
        }
    }
    std::printf("  early termination: covered %zu, saturated %u, blendOps %llu\n", covered,
                static_cast<unsigned>(counters.pixelsSaturated),
                static_cast<unsigned long long>(counters.blendOps));
    CHECK(counters.pixelsSaturated > 0);
    CHECK(counters.blendOps >= 2 * static_cast<std::uint64_t>(counters.pixelsSaturated));
    CHECK(counters.blendOps <= 20 * static_cast<std::uint64_t>(covered));
    CHECK(below085 <= counters.pixelsSaturated);
    CHECK(counters.pixelsSaturated <= below105);
}

// ---------------------------------------------------------------------------
// 6. Zero allocation in Render() at 50k splats.
// ---------------------------------------------------------------------------
void TestNoAllocation() {
    std::mt19937 rng(6006u);
    std::uniform_real_distribution<double> unif(0.0, 1.0);
    std::vector<SplatSpec> specs(50000);
    for (SplatSpec& s : specs) {
        s.mean = Vector3{ static_cast<float>(unif(rng) * 0.2 - 0.1), static_cast<float>(unif(rng) * 0.2 - 0.1),
                          static_cast<float>(unif(rng) * 0.2 - 0.1) };
        const float sx = static_cast<float>(0.002 + 0.008 * unif(rng));
        const float sy = static_cast<float>(0.002 + 0.008 * unif(rng));
        const float sz = static_cast<float>(0.002 + 0.008 * unif(rng));
        s.scale = Vector3{ sx, sy, sz };
        s.rotation = RandomQuat(rng);
        s.opacity = static_cast<float>(0.3 + 0.6 * unif(rng));
        s.rgb = Vector3{ static_cast<float>(unif(rng)), static_cast<float>(unif(rng)), static_cast<float>(unif(rng)) };
    }
    const SplatCloud cloud = MakeCloud(specs);
    const SplatView view = MakeView(MakeCamera(Vector3{ 0.0f, 0.0f, 1.0f }));
    const DepthCutoff none = DepthCutoff::MakeNone();

    SplatRasterizerRef rast;
    rast.Init(50000, kImg, kImg, 1u << 20);
    SplatRenderCounters counters;
    CHECK(rast.Render(cloud, view, none, counters)); // warm-up outside the scope

    bool allOk = true;
    NOSP_EXPECT_NO_ALLOC({
        for (int i = 0; i < 100; ++i) {
            allOk = rast.Render(cloud, view, none, counters) && allOk;
        }
    });
    CHECK(allOk);
    std::printf("  50k splats: tileKeys %llu, blendOps %llu per render\n",
                static_cast<unsigned long long>(counters.tileKeys),
                static_cast<unsigned long long>(counters.blendOps));
}

// ---------------------------------------------------------------------------
// 7. Key overflow: error, cleared image, never a resize.
// ---------------------------------------------------------------------------
void TestKeyOverflow() {
    std::vector<SplatSpec> specs(10);
    for (SplatSpec& s : specs) {
        s.scale = Vector3{ 0.02f, 0.02f, 0.02f };
        s.opacity = 0.5f;
    }
    const SplatCloud cloud = MakeCloud(specs);
    const SplatView view = MakeView(MakeCamera(Vector3{ 0.0f, 0.0f, 2.0f }));

    SplatRasterizerRef rast;
    rast.Init(16, kImg, kImg, 4);
    SplatRenderCounters counters;
    std::vector<float> img;
    const bool ok = RenderInto(rast, cloud, view, DepthCutoff::MakeNone(), counters, img);
    CHECK(!ok);
    bool allZero = true;
    for (float v : img) {
        if (v != 0.0f) {
            allZero = false;
            break;
        }
    }
    CHECK(allZero);
    CHECK(counters.tileKeys <= 4);
}

// ---------------------------------------------------------------------------
// 8. Frustum parity with BruteForceIndex over 256 poses.
// ---------------------------------------------------------------------------
void TestFrustumParity() {
    std::mt19937 rng(424242u);
    std::uniform_real_distribution<double> unif(0.0, 1.0);
    std::vector<SplatSpec> specs(2000);
    for (SplatSpec& s : specs) {
        s.mean = Vector3{ static_cast<float>(unif(rng) * 0.4 - 0.2), static_cast<float>(unif(rng) * 0.4 - 0.2),
                          static_cast<float>(unif(rng) * 0.4 - 0.2) };
        s.scale = Vector3{ static_cast<float>(0.005 + 0.025 * unif(rng)),
                           static_cast<float>(0.005 + 0.025 * unif(rng)),
                           static_cast<float>(0.005 + 0.025 * unif(rng)) };
        s.rotation = RandomQuat(rng);
        s.opacity = 0.5f;
    }
    const SplatCloud cloud = MakeCloud(specs);

    std::vector<BoundingBox> boxes;
    boxes.reserve(cloud.Size());
    for (std::size_t i = 0; i < cloud.Size(); ++i) {
        boxes.push_back(SplatAabb(cloud, i));
    }
    spatial::BruteForceIndex brute;
    brute.Build(boxes);

    SplatRasterizerRef rast;
    rast.Init(cloud.Size(), kImg, kImg, 1u << 20);
    const DepthCutoff none = DepthCutoff::MakeNone();

    int mismatches = 0;
    int nearPoses = 0;
    std::size_t totalSurvivors = 0;
    std::size_t nearRejected = 0;
    for (int pose = 0; pose < 256; ++pose) {
        const V3 dir = RandomDirection(rng, 0.9);
        // Every 4th pose puts the camera close (radius 0.6..0.7) with nearDist 0.4, so
        // splat means in front of the camera fall inside the near-rejection branch.
        const bool nearPose = (pose % 4 == 0);
        const double radius = nearPose ? 0.6 + 0.1 * unif(rng) : 0.6 + 1.4 * unif(rng);
        const Camera3D cam = MakeCamera(ToRl(Scale3(dir, radius)));
        SplatView view = MakeView(cam);
        if (nearPose) {
            view.nearDist = 0.4f;
            ++nearPoses;
        }

        SplatRenderCounters counters;
        (void)rast.Render(cloud, view, none, counters);
        std::vector<std::size_t> got;
        for (std::uint32_t id : rast.FrustumSurvivors()) {
            got.push_back(static_cast<std::size_t>(id));
        }

        // Expected: BruteForceIndex over the same frustum, then the near rule computed
        // here independently (mean view depth along the camera forward >= nearDist).
        const spatial::Frustum fr = MakeFrustumFromCamera(cam, 1.0f, view.nearDist, view.farDist);
        std::vector<std::size_t> expect;
        brute.QuerySorted(fr, expect);
        const V3 pos = { cam.position.x, cam.position.y, cam.position.z };
        const V3 fwd = Unit3(Sub3(V3{ 0.0, 0.0, 0.0 }, pos));
        const std::size_t before = expect.size();
        const double nearD = static_cast<double>(view.nearDist);
        expect.erase(std::remove_if(expect.begin(), expect.end(),
                                    [&](std::size_t id) {
                                        const Vector3& m = cloud.mean[id];
                                        const double z = Dot3(Sub3(V3{ m.x, m.y, m.z }, pos), fwd);
                                        return !(z >= nearD);
                                    }),
                     expect.end());
        nearRejected += before - expect.size();
        totalSurvivors += expect.size();
        if (got != expect) {
            ++mismatches;
        }
    }
    CHECK(mismatches == 0);
    CHECK(totalSurvivors > 0);
    CHECK(nearRejected > 0);
    std::printf("  frustum parity: 256 poses (%d with nearDist 0.4), %zu survivors, %zu near-rejected, %d mismatching poses\n",
                nearPoses, totalSurvivors, nearRejected, mismatches);
}

// ---------------------------------------------------------------------------
// 9. Cutoff safety: None == +inf scalar == +inf grid, bit for bit.
// ---------------------------------------------------------------------------
void TestCutoffSafety() {
    std::mt19937 rng(9009u);
    std::uniform_real_distribution<double> unif(0.0, 1.0);
    std::vector<SplatSpec> specs(300);
    for (SplatSpec& s : specs) {
        s.mean = Vector3{ static_cast<float>(unif(rng) * 0.6 - 0.3), static_cast<float>(unif(rng) * 0.6 - 0.3),
                          static_cast<float>(unif(rng) * 0.6 - 0.3) };
        const float sc = static_cast<float>(0.01 + 0.04 * unif(rng));
        s.scale = Vector3{ sc, sc, sc };
        s.rotation = RandomQuat(rng);
        s.opacity = static_cast<float>(0.2 + 0.7 * unif(rng));
        s.rgb = Vector3{ static_cast<float>(unif(rng)), static_cast<float>(unif(rng)), static_cast<float>(unif(rng)) };
    }
    const SplatCloud cloud = MakeCloud(specs);
    const SplatView view = MakeView(MakeCamera(Vector3{ 0.0f, 0.0f, 2.0f }));

    SplatRasterizerRef rast;
    rast.Init(cloud.Size(), kImg, kImg, 1u << 20);

    SplatRenderCounters cNone, cScalar, cGrid;
    std::vector<float> imgNone, imgScalar, imgGrid;
    CHECK(RenderInto(rast, cloud, view, DepthCutoff::MakeNone(), cNone, imgNone));
    CHECK(RenderInto(rast, cloud, view, DepthCutoff::MakeScalar(std::numeric_limits<float>::infinity()), cScalar,
                     imgScalar));
    CHECK(RenderInto(rast, cloud, view, DepthCutoff::MakeGridUniform(std::numeric_limits<float>::infinity()), cGrid,
                     imgGrid));

    CHECK(imgNone.size() == imgScalar.size() && imgNone.size() == imgGrid.size());
    CHECK(std::memcmp(imgNone.data(), imgScalar.data(), imgNone.size() * sizeof(float)) == 0);
    CHECK(std::memcmp(imgNone.data(), imgGrid.data(), imgNone.size() * sizeof(float)) == 0);
    CHECK(cNone == cScalar);
    CHECK(cNone == cGrid);

    // Sanity: a cutoff of 0 is in front of every splat, so everything is culled.
    SplatRenderCounters cZero;
    std::vector<float> imgZero;
    CHECK(RenderInto(rast, cloud, view, DepthCutoff::MakeScalar(0.0f), cZero, imgZero));
    CHECK(cZero.splatsAfterCutoff == 0);
    CHECK(cZero.tileKeys == 0);
    bool allZero = true;
    for (float v : imgZero) {
        if (v != 0.0f) {
            allZero = false;
            break;
        }
    }
    CHECK(allZero);
    std::printf("  cutoff safety: %u frustum survivors, %u after cutoff (None == +inf), %llu tile keys\n",
                static_cast<unsigned>(cNone.splatsAfterFrustum), static_cast<unsigned>(cNone.splatsAfterCutoff),
                static_cast<unsigned long long>(cNone.tileKeys));
}

// ---------------------------------------------------------------------------
// 10. Psnr.
// ---------------------------------------------------------------------------
void TestPsnr() {
    const std::vector<float> a(100, 0.5f);
    const std::vector<float> same(100, 0.5f);
    const double inf = Psnr(a, same);
    CHECK(std::isinf(inf) && inf > 0.0);

    // MSE = 0.25 (values 1.0 vs 0.5): 10 log10(4) dB.
    const std::vector<float> one(100, 1.0f);
    const std::vector<float> half(100, 0.5f);
    CHECK_NEAR(Psnr(one, half), 10.0 * std::log10(4.0), 1e-9);

    // MSE = 0.01 (0.5 vs 0.4): 20 dB, within float representation of 0.4.
    const std::vector<float> point4(100, 0.4f);
    CHECK_NEAR(Psnr(a, point4), 20.0, 1e-3);

    const std::vector<float> shorter(99, 0.5f);
    CHECK(std::isnan(Psnr(a, shorter)));
    const std::vector<float> empty;
    CHECK(std::isnan(Psnr(empty, empty)));
}

} // namespace

int main() {
    nosp::test::WarmUpAllocator();
    nosp::test::ResetAllocCounters();

    TestSingleIsotropicSplat();
    TestAnisotropicAngle();
    TestProjectionConvention();
    TestProjectionByRenderedMoments();
    TestOrdering();
    TestEarlyTermination();
    TestNoAllocation();
    TestKeyOverflow();
    TestFrustumParity();
    TestCutoffSafety();
    TestPsnr();

    std::printf("%d/%d checks passed\n", g_checks - g_failures, g_checks);
    const int allocFailures = nosp::test::GetFailureCount();
    return (g_failures == 0 && allocFailures == 0) ? 0 : 1;
}

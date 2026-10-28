// test_frustum_extractor.cpp -- shared headless Gribb-Hartmann extraction.
//
// Backlog `shared-frustum-extractor` (plan_shared_frustum_extractor.md, Stage 3):
// the matrix path (ComputeViewProjection + FrustumFromViewProjection) must agree
// with the clip-space definition and with MakeFrustumFromCamera.
//   (a) 10,000 seeded random points: inside the Gribb-Hartmann planes iff
//       -w <= x, y, z <= w for clip = VP * [p, 1] (points inside the boundary band
//       are excluded from the classification, not counted either way);
//   (b) the matrix path and MakeFrustumFromCamera agree plane-by-plane and on
//       inside/outside for the same random points away from the boundary;
//   (c) degenerate input (position == target, up parallel to the view direction,
//       orthographic, bad aspect or depth range) is refused and reported by
//       IsDegenerateFrustum.
//
// Headless: no window, no rlgl, no GL context.

#include "nosp/render/FrustumExtractor.hpp"

#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>

using nosp::render::ComputeViewProjection;
using nosp::render::FrustumFromViewProjection;
using nosp::render::IsDegenerateFrustum;
using nosp::render::MakeFrustumFromCamera;
using nosp::math::Frustum;

namespace {

int g_failures = 0;
int g_checks = 0;

#define CHECK(cond)                                                                     \
    do {                                                                                \
        ++g_checks;                                                                     \
        if (!(cond)) {                                                                  \
            ++g_failures;                                                               \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);        \
        }                                                                               \
    } while (0)

constexpr std::size_t kPointCount = 10000;
constexpr std::uint64_t kSeedA = 0x5EEDF00DCAFEBABEull;
constexpr std::uint64_t kSeedB = 0x0B5E55EDF0CA11ull;

// Relative band for (a): |clip margin| <= kClipBand * (|w| + |x| + |y| + |z|)
// marks a boundary point. Float rounding in the clip sums is around 1e-7 of that
// scale, so the band is far wider than the error and far narrower than any
// random point's margin.
constexpr float kClipBand = 1e-4f;
// Absolute band for (b), in world units: a point this close to any plane of
// either builder is a boundary point.
constexpr float kDistBand = 1e-3f;
// Plane-by-plane agreement tolerances for (b).
constexpr float kNormalTol = 1e-4f;
constexpr float kDistanceTol = 1e-3f;

// splitmix64: portable and deterministic across standard libraries (unlike
// std::uniform_real_distribution, whose output is implementation-defined).
class SplitMix64 {
public:
    explicit SplitMix64(std::uint64_t seed) : state_(seed) {}

    [[nodiscard]] std::uint64_t Next() noexcept {
        std::uint64_t z = (state_ += 0x9E3779B97F4A7C15ull);
        z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
        z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
        return z ^ (z >> 31);
    }

    /// Uniform in [lo, hi).
    [[nodiscard]] float Uniform(float lo, float hi) noexcept {
        const double u = static_cast<double>(Next() >> 11) * (1.0 / 9007199254740992.0);
        return lo + static_cast<float>(u) * (hi - lo);
    }

private:
    std::uint64_t state_;
};

[[nodiscard]] Vector3 RandomPoint(SplitMix64& rng) noexcept {
    return Vector3{ rng.Uniform(-12.0f, 12.0f),
                    rng.Uniform(-12.0f, 12.0f),
                    rng.Uniform(-12.0f, 12.0f) };
}

struct Clip {
    float x, y, z, w;
};

/// clip = M * [p, 1] with raylib's column-major layout, element (r, c) = m[4*c + r].
/// Written out per component and independent of the Gribb-Hartmann code, so it is
/// the oracle for (a).
[[nodiscard]] Clip ClipCoords(const Matrix& m, Vector3 p) noexcept {
    return Clip{
        m.m0 * p.x + m.m4 * p.y + m.m8 * p.z + m.m12,
        m.m1 * p.x + m.m5 * p.y + m.m9 * p.z + m.m13,
        m.m2 * p.x + m.m6 * p.y + m.m10 * p.z + m.m14,
        m.m3 * p.x + m.m7 * p.y + m.m11 * p.z + m.m15,
    };
}

[[nodiscard]] Camera3D MakeCameraA() noexcept {
    Camera3D cam{};
    cam.position = Vector3{ 3.0f, 2.0f, 5.0f };
    cam.target = Vector3{ 0.5f, 0.25f, -0.5f };
    cam.up = Vector3{ 0.0f, 1.0f, 0.0f };
    cam.fovy = 50.0f;
    cam.projection = CAMERA_PERSPECTIVE;
    return cam;
}

[[nodiscard]] Camera3D MakeCameraB() noexcept {
    // Tilted up vector, so the right/up basis is not the world axes.
    Camera3D cam{};
    cam.position = Vector3{ -4.0f, 1.0f, 2.0f };
    cam.target = Vector3{ 1.0f, 0.0f, -1.0f };
    cam.up = Vector3{ 0.2f, 1.0f, 0.1f };
    cam.fovy = 65.0f;
    cam.projection = CAMERA_PERSPECTIVE;
    return cam;
}

constexpr float kAspect = 16.0f / 9.0f;
constexpr float kNear = 0.1f;
constexpr float kFar = 50.0f;

/// (a) Gribb-Hartmann inside test vs clip-space `-w <= x,y,z <= w`.
void TestClipSpaceAgreement() {
    const Camera3D cam = MakeCameraA();
    const Matrix vp = ComputeViewProjection(cam, kAspect, kNear, kFar);
    const Frustum gh = FrustumFromViewProjection(vp);
    CHECK(!IsDegenerateFrustum(gh));

    SplitMix64 rng(kSeedA);
    std::size_t inside = 0;
    std::size_t outside = 0;
    std::size_t boundary = 0;
    std::size_t mismatches = 0;
    for (std::size_t i = 0; i < kPointCount; ++i) {
        const Vector3 p = RandomPoint(rng);
        const Clip c = ClipCoords(vp, p);
        const float margins[6] = { c.w + c.x, c.w - c.x, c.w + c.y,
                                   c.w - c.y, c.w + c.z, c.w - c.z };
        const float scale = std::fabs(c.w) + std::fabs(c.x) + std::fabs(c.y) + std::fabs(c.z);
        const float bandLimit = kClipBand * scale;

        bool nearBoundary = false;
        bool clipInside = true;
        for (const float margin : margins) {
            if (std::fabs(margin) <= bandLimit) nearBoundary = true;
            if (!(margin > 0.0f)) clipInside = false;
        }
        if (nearBoundary) {
            ++boundary;
            continue;
        }

        bool planeInside = true;
        for (const auto& plane : gh.planes) {
            if (!(plane.SignedDistance(p) >= 0.0f)) planeInside = false;
        }
        if (planeInside != clipInside) {
            if (mismatches < 5) {
                std::fprintf(stderr, "  (a) mismatch point %zu: clip=%d planes=%d\n",
                             i, clipInside ? 1 : 0, planeInside ? 1 : 0);
            }
            ++mismatches;
        }
        if (clipInside) ++inside; else ++outside;
    }

    std::printf("  (a) inside=%zu outside=%zu boundary=%zu mismatches=%zu\n",
                inside, outside, boundary, mismatches);
    CHECK(mismatches == 0);
    CHECK(inside + outside + boundary == kPointCount);
    CHECK(inside >= 100);   // the test must actually exercise inside points
    CHECK(outside >= 100);  // and outside points
    CHECK(boundary < kPointCount / 100);
}

/// (b) Matrix path vs MakeFrustumFromCamera for one camera.
void TestMatrixPathAgreesWithMakeFrustum(const Camera3D& cam, std::uint64_t seed) {
    const Matrix vp = ComputeViewProjection(cam, kAspect, kNear, kFar);
    const Frustum viaMatrix = FrustumFromViewProjection(vp);
    const Frustum viaCamera = MakeFrustumFromCamera(cam, kAspect, kNear, kFar);
    CHECK(!IsDegenerateFrustum(viaMatrix));
    CHECK(!IsDegenerateFrustum(viaCamera));

    // Same plane order (Left, Right, Bottom, Top, Near, Far) and the same inward,
    // normalized convention, so the planes must agree directly.
    for (int i = 0; i < 6; ++i) {
        const auto& a = viaMatrix.planes[i];
        const auto& b = viaCamera.planes[i];
        const float dn = std::fmax(std::fabs(a.normal.x - b.normal.x),
                                   std::fmax(std::fabs(a.normal.y - b.normal.y),
                                             std::fabs(a.normal.z - b.normal.z)));
        CHECK(dn < kNormalTol);
        CHECK(std::fabs(a.distance - b.distance) < kDistanceTol);
    }

    SplitMix64 rng(seed);
    std::size_t inside = 0;
    std::size_t outside = 0;
    std::size_t boundary = 0;
    std::size_t mismatches = 0;
    for (std::size_t i = 0; i < kPointCount; ++i) {
        const Vector3 p = RandomPoint(rng);
        bool nearBoundary = false;
        bool inMatrix = true;
        bool inCamera = true;
        for (int j = 0; j < 6; ++j) {
            const float d1 = viaMatrix.planes[j].SignedDistance(p);
            const float d2 = viaCamera.planes[j].SignedDistance(p);
            if (std::fabs(d1) < kDistBand || std::fabs(d2) < kDistBand) nearBoundary = true;
            if (!(d1 >= 0.0f)) inMatrix = false;
            if (!(d2 >= 0.0f)) inCamera = false;
        }
        if (nearBoundary) {
            ++boundary;
            continue;
        }
        if (inMatrix != inCamera) {
            if (mismatches < 5) {
                std::fprintf(stderr, "  (b) mismatch point %zu: matrix=%d camera=%d\n",
                             i, inMatrix ? 1 : 0, inCamera ? 1 : 0);
            }
            ++mismatches;
        }
        if (inMatrix) ++inside; else ++outside;
    }

    std::printf("  (b) inside=%zu outside=%zu boundary=%zu mismatches=%zu\n",
                inside, outside, boundary, mismatches);
    CHECK(mismatches == 0);
    CHECK(inside + outside + boundary == kPointCount);
    CHECK(inside >= 100);
    CHECK(outside >= 100);
}

/// True when both the matrix path and the camera path refuse this input.
[[nodiscard]] bool MatrixPathRefuses(const Camera3D& cam, float aspect, float nearZ, float farZ) {
    return IsDegenerateFrustum(FrustumFromViewProjection(ComputeViewProjection(cam, aspect, nearZ, farZ)));
}

/// (c) Degenerate input is refused and reported, not silently accepted.
void TestDegenerateRefusal() {
    const Camera3D valid = MakeCameraA();
    CHECK(!MatrixPathRefuses(valid, kAspect, kNear, kFar));

    // position == target: no view direction.
    Camera3D samePoint = valid;
    samePoint.target = samePoint.position;
    CHECK(MatrixPathRefuses(samePoint, kAspect, kNear, kFar));
    CHECK(IsDegenerateFrustum(MakeFrustumFromCamera(samePoint, kAspect, kNear, kFar)));

    // up parallel to the view direction: no right vector.
    Camera3D upParallel = valid;
    upParallel.position = Vector3{ 0.0f, 0.0f, 5.0f };
    upParallel.target = Vector3{ 0.0f, 0.0f, 0.0f };   // forward = (0, 0, -1)
    upParallel.up = Vector3{ 0.0f, 0.0f, -1.0f };      // parallel to forward
    CHECK(MatrixPathRefuses(upParallel, kAspect, kNear, kFar));
    CHECK(IsDegenerateFrustum(MakeFrustumFromCamera(upParallel, kAspect, kNear, kFar)));

    // Orthographic is refused by the matrix path (MakeFrustumFromCamera is perspective-only).
    Camera3D ortho = valid;
    ortho.projection = CAMERA_ORTHOGRAPHIC;
    CHECK(MatrixPathRefuses(ortho, kAspect, kNear, kFar));

    // Bad aspect, non-positive near, and an empty depth range.
    CHECK(MatrixPathRefuses(valid, 0.0f, kNear, kFar));
    CHECK(MatrixPathRefuses(valid, kAspect, 0.0f, kFar));
    CHECK(MatrixPathRefuses(valid, kAspect, kFar, kNear));

    // A zero matrix is the degenerate plane set by itself.
    CHECK(IsDegenerateFrustum(FrustumFromViewProjection(Matrix{})));
}

} // namespace

int main() {
    std::printf("Running nosp frustum extractor tests...\n");

    TestClipSpaceAgreement();
    TestMatrixPathAgreesWithMakeFrustum(MakeCameraA(), kSeedA);
    TestMatrixPathAgreesWithMakeFrustum(MakeCameraB(), kSeedB);
    TestDegenerateRefusal();

    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}

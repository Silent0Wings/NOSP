// Unit tests for nosp::camera::OrbitRig (spec section 7 of
// .ignore/implementation/plan_camera_orbit_generator.md).
//
// Self-contained harness: no test framework dependency. Exits nonzero if any
// check fails. Warnings on stderr from expected-validation tests are intentional.

#include "nosp/camera/OrbitRig.hpp"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <limits>
#include <vector>

using nosp::camera::OrbitParams;
using nosp::camera::OrbitPose;
using nosp::camera::OrbitRig;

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
            std::fprintf(stderr, "FAIL %s:%d: %s (=%g) !~ %s (=%g) tol=%g\n",        \
                         __FILE__, __LINE__, #a, _va, #b, _vb, (double)(tol));       \
        }                                                                            \
    } while (0)

constexpr double kPi = 3.14159265358979323846;

float VecLen(Vector3 v) {
    return std::sqrt(float(double(v.x) * v.x + double(v.y) * v.y + double(v.z) * v.z));
}

Vector3 VecSub(Vector3 a, Vector3 b) {
    return { a.x - b.x, a.y - b.y, a.z - b.z };
}

float Dot(Vector3 a, Vector3 b) {
    return float(double(a.x) * b.x + double(a.y) * b.y + double(a.z) * b.z);
}

BoundingBox UnitBounds() {
    return BoundingBox{ Vector3{ -1.0f, -0.5f, -1.5f }, Vector3{ 1.0f, 0.5f, 1.5f } };
}

// --- Spec section 7 rows -----------------------------------------------------

void TestCount() {
    for (int n : { 1, 2, 7, 64, 100 }) {
        OrbitParams p;
        p.count = n;
        CHECK(int(OrbitRig::Generate(UnitBounds(), p).size()) == n);
    }
}

void TestRadius() {
    OrbitParams p;
    p.count = 37;
    p.radius = 10.0f; // manual override
    const auto poses = OrbitRig::Generate(UnitBounds(), p);
    const Vector3 center = { 0.0f, 0.0f, 0.0f };
    for (const auto& pose : poses) {
        CHECK_NEAR(VecLen(VecSub(pose.position, center)), 10.0f, 1e-4f);
        CHECK_NEAR(pose.radius, 10.0f, 1e-6f);
    }

    // Auto-fit radius: every pose at the same auto radius
    OrbitParams pa;
    pa.count = 20;
    const auto autoPoses = OrbitRig::Generate(UnitBounds(), pa);
    const float r = OrbitRig::AutoRadius(UnitBounds(), pa.fovyDeg, pa.fitMargin);
    CHECK(r > 0.0f);
    for (const auto& pose : autoPoses) {
        CHECK_NEAR(VecLen(VecSub(pose.position, pose.target)), r, 1e-4f);
    }
}

void TestDeterminism() {
    OrbitParams p;
    p.count = 200;
    const auto a = OrbitRig::Generate(UnitBounds(), p);
    const auto b = OrbitRig::Generate(UnitBounds(), p);
    CHECK(a.size() == b.size());
    for (size_t i = 0; i < a.size() && i < b.size(); ++i) {
        // Bit-identical output (R1): same bits for every field.
        CHECK(std::memcmp(&a[i], &b[i], sizeof(OrbitPose)) == 0);
    }
}

void TestElevationClamp() {
    OrbitParams p;
    p.count = 128;
    p.elevMinDeg = -30.0f;
    p.elevMaxDeg = 60.0f;
    const auto poses = OrbitRig::Generate(UnitBounds(), p);
    for (const auto& pose : poses) {
        CHECK(pose.elevationDeg >= -30.0f - 1e-3f);
        CHECK(pose.elevationDeg <= 60.0f + 1e-3f);
    }
}

void TestUniformity() {
    // N=100: minimum pairwise distance within ~2x of the ideal spacing.
    OrbitParams p;
    p.count = 100;
    const auto poses = OrbitRig::Generate(UnitBounds(), p);

    double minPair = 1e30;
    for (size_t i = 0; i < poses.size(); ++i) {
        for (size_t j = i + 1; j < poses.size(); ++j) {
            const double d = VecLen(VecSub(poses[i].position, poses[j].position));
            if (d < minPair) minPair = d;
        }
    }
    // Ideal nearest-neighbor spacing on a unit sphere: sqrt(4*pi/N).
    const double ideal = std::sqrt(4.0 * kPi / 100.0) * poses[0].radius;
    CHECK(minPair > ideal * 0.5);  // not clustered
    CHECK(minPair < ideal * 2.0);  // not gappy
    std::printf("uniformity: min pairwise = %.4f, ideal = %.4f\n", minPair, ideal);
}

void TestPoleSafety() {
    // N=1 with elevMax=90: even at extreme elevation, up must not be parallel
    // to the view direction (R5).
    OrbitParams p;
    p.count = 1;
    p.elevMinDeg = 89.0f;
    p.elevMaxDeg = 90.0f;
    const auto poses = OrbitRig::Generate(UnitBounds(), p);
    CHECK(poses.size() == 1);
    if (!poses.empty()) {
        const Vector3 view = VecSub(poses[0].target, poses[0].position);
        const float viewLen = VecLen(view);
        CHECK(viewLen > 1e-6f);
        const float upDotView = std::abs(Dot(poses[0].up, view)) / viewLen;
        CHECK(upDotView < 0.01f); // perpendicular, never degenerate
    }

    // Also check the negative pole.
    OrbitParams pn;
    pn.count = 1;
    pn.elevMinDeg = -90.0f;
    pn.elevMaxDeg = -89.0f;
    const auto neg = OrbitRig::Generate(UnitBounds(), pn);
    CHECK(neg.size() == 1);
    if (!neg.empty()) {
        const Vector3 view = VecSub(neg[0].target, neg[0].position);
        const float upDotView = std::abs(Dot(neg[0].up, view)) / VecLen(view);
        CHECK(upDotView < 0.01f);
    }
}

void TestAutoFitFrustum() {
    // All 8 bounding-box corners project inside the frustum of every pose:
    // the angle between (corner - pos) and the forward axis must be within
    // half the vertical FOV (conservative: the 3D cone is tighter than the
    // rectangular frustum, and the bounding-sphere fit is conservative).
    OrbitParams p;
    p.count = 32;
    p.fovyDeg = 45.0f;
    const auto poses = OrbitRig::Generate(UnitBounds(), p);
    const BoundingBox b = UnitBounds();
    const float halfFov = p.fovyDeg * 0.5f;

    int cornersChecked = 0;
    for (const auto& pose : poses) {
        const Vector3 fwd = VecSub(pose.target, pose.position);
        const float fwdLen = VecLen(fwd);
        CHECK(fwdLen > 1e-6f);
        for (int cx = 0; cx < 2; ++cx) {
            for (int cy = 0; cy < 2; ++cy) {
                for (int cz = 0; cz < 2; ++cz) {
                    const Vector3 corner = {
                        cx ? b.max.x : b.min.x,
                        cy ? b.max.y : b.min.y,
                        cz ? b.max.z : b.min.z
                    };
                    const Vector3 toCorner = VecSub(corner, pose.position);
                    const float tcLen = VecLen(toCorner);
                    const float cosAng = Dot(toCorner, fwd) / (tcLen * fwdLen);
                    const float ang = std::acos(cosAng > 1.0f ? 1.0f : (cosAng < -1.0f ? -1.0f : cosAng));
                    CHECK(ang * (180.0f / float(kPi)) < halfFov);
                    ++cornersChecked;
                }
            }
        }
    }
    CHECK(cornersChecked == 32 * 8);
}

void TestAxesZUp() {
    // Z-up mode yields the same radius with the Y/Z axes swapped (R6/spec row).
    OrbitParams p;
    p.count = 50;
    p.radius = 7.5f;
    p.yUp = true;
    OrbitParams pz = p;
    pz.yUp = false;

    const auto yPoses = OrbitRig::Generate(UnitBounds(), p);
    const auto zPoses = OrbitRig::Generate(UnitBounds(), pz);
    CHECK(yPoses.size() == zPoses.size());
    for (size_t i = 0; i < yPoses.size() && i < zPoses.size(); ++i) {
        CHECK_NEAR(yPoses[i].position.x, zPoses[i].position.x, 1e-5f);
        CHECK_NEAR(yPoses[i].position.y, zPoses[i].position.z, 1e-5f); // swapped
        CHECK_NEAR(yPoses[i].position.z, zPoses[i].position.y, 1e-5f); // swapped
        CHECK_NEAR(VecLen(VecSub(zPoses[i].position, zPoses[i].target)), 7.5f, 1e-4f);
    }
}

void TestEdges() {
    OrbitParams p;
    p.count = 0;
    CHECK(OrbitRig::Generate(UnitBounds(), p).empty()); // N=0 -> empty, no crash

    OrbitParams pf;
    pf.fovyDeg = 0.0f;
    CHECK(OrbitRig::Generate(UnitBounds(), pf).empty()); // fov=0 -> empty

    OrbitParams pe;
    pe.elevMinDeg = 45.0f;
    pe.elevMaxDeg = -45.0f; // inverted clamp -> empty
    CHECK(OrbitRig::Generate(UnitBounds(), pe).empty());

    // Degenerate bounds: falls back to radius 1 with a warning, still works.
    OrbitParams pd;
    pd.count = 8;
    BoundingBox degenerate{ Vector3{ 2.0f, 2.0f, 2.0f }, Vector3{ 2.0f, 2.0f, 2.0f } };
    const auto poses = OrbitRig::Generate(degenerate, pd);
    CHECK(poses.size() == 8);
    for (const auto& pose : poses) {
        CHECK_NEAR(VecLen(VecSub(pose.position, pose.target)), 1.0f, 1e-4f);
    }
}

void TestRobustness() {
    // Regression tests for defects found in post-audit adversarial review.

    // D1: non-finite parameters must be rejected, not propagate NaN poses.
    {
        OrbitParams p;
        p.count = 8;
        p.azimuthOffsetDeg = std::nanf("");
        CHECK(OrbitRig::Generate(UnitBounds(), p).empty());

        OrbitParams p2;
        p2.count = 8;
        p2.radius = std::numeric_limits<float>::infinity();
        CHECK(OrbitRig::Generate(UnitBounds(), p2).empty());

        OrbitParams p3;
        p3.count = 8;
        p3.elevMinDeg = std::nanf("");
        CHECK(OrbitRig::Generate(UnitBounds(), p3).empty());
    }

    // D2: elevation band outside [-90, 90] must be clamped (R4), not silently
    // wrap (sin is non-monotonic there: [100, 110] used to sample 70..80 deg).
    {
        OrbitParams p;
        p.count = 64;
        p.elevMinDeg = 80.0f;
        p.elevMaxDeg = 100.0f; // > 90
        const auto poses = OrbitRig::Generate(UnitBounds(), p);
        CHECK(poses.size() == 64);
        for (const auto& pose : poses) {
            CHECK(pose.elevationDeg >= 80.0f - 1e-3f);
            CHECK(pose.elevationDeg <= 90.0f + 1e-3f);
        }

        // Band that is entirely out of range collapses to empty, not wrapped.
        OrbitParams pe;
        pe.count = 8;
        pe.elevMinDeg = 100.0f;
        pe.elevMaxDeg = 110.0f;
        CHECK(OrbitRig::Generate(UnitBounds(), pe).empty());
    }

    // D3: non-positive fitMargin must not collapse cameras onto the center.
    {
        OrbitParams p;
        p.count = 8;
        p.fitMargin = 0.0f;
        const auto poses = OrbitRig::Generate(UnitBounds(), p);
        CHECK(poses.size() == 8);
        for (const auto& pose : poses) {
            CHECK(VecLen(VecSub(pose.position, pose.target)) > 0.5f);
        }

        CHECK(OrbitRig::AutoRadius(UnitBounds(), 45.0f, -2.0f) > 0.0f);
    }

    // D4: orthographic fovy must be a world-unit view height fitting the
    // bounds (spec section 8), not a degree value.
    {
        OrbitParams p;
        p.count = 4;
        p.projection = CAMERA_ORTHOGRAPHIC;
        p.fitMargin = 1.0f;
        const auto poses = OrbitRig::Generate(UnitBounds(), p);
        CHECK(poses.size() == 4);
        const double halfDiag = 0.5 * std::sqrt(2.0 * 2.0 + 1.0 * 1.0 + 3.0 * 3.0); // UnitBounds
        for (const auto& pose : poses) {
            CHECK(pose.camera.projection == CAMERA_ORTHOGRAPHIC);
            CHECK_NEAR(double(pose.camera.fovy), 2.0 * halfDiag, 1e-3);
        }
    }
}

void TestPerformance() {
    // Acceptance: 10k poses under 5 ms (generous bound to avoid CI flake).
    OrbitParams p;
    p.count = 10000;
    const auto t0 = std::chrono::steady_clock::now();
    const auto poses = OrbitRig::Generate(UnitBounds(), p);
    const auto t1 = std::chrono::steady_clock::now();
    const double ms = std::chrono::duration<double, std::milli>(t1 - t0).count();
    CHECK(poses.size() == 10000);
    std::printf("perf: 10k poses in %.3f ms\n", ms);
    CHECK(ms < 5.0);
}

} // namespace

int main() {
    TestCount();
    TestRadius();
    TestDeterminism();
    TestElevationClamp();
    TestUniformity();
    TestPoleSafety();
    TestAutoFitFrustum();
    TestAxesZUp();
    TestEdges();
    TestRobustness();
    TestPerformance();

    if (g_failures == 0) {
        std::printf("PASS: %d checks\n", g_checks);
        return 0;
    }
    std::fprintf(stderr, "FAILED: %d of %d checks\n", g_failures, g_checks);
    return 1;
}

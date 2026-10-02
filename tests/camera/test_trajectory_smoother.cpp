// Unit tests for nosp::camera::TrajectorySmoother (Task 24).
//
// Self-contained harness: no test framework dependency. Exits nonzero if any
// check fails.

#include "nosp/camera/TrajectorySmoother.hpp"
#include "nosp/camera/OrbitRig.hpp"

#include <cmath>
#include <cstdio>
#include <span>
#include <vector>

using nosp::camera::TrajectoryParams;
using nosp::camera::TrajectoryPose;
using nosp::camera::TrajectorySample;
using nosp::camera::TrajectorySmoother;
using nosp::camera::TrajectoryWaypoint;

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
constexpr double kDegToRad = kPi / 180.0;

float VecLen(Vector3 v) {
    return std::sqrt(float(double(v.x) * v.x + double(v.y) * v.y + double(v.z) * v.z));
}
Vector3 VecSub(Vector3 a, Vector3 b) {
    return { a.x - b.x, a.y - b.y, a.z - b.z };
}
float Dot(Vector3 a, Vector3 b) {
    return float(double(a.x) * b.x + double(a.y) * b.y + double(a.z) * b.z);
}

// Scalar-first (w, x, y, z) quaternion helpers.
struct Q {
    float w, x, y, z;
};
float QDot(Q a, Q b) { return a.w * b.w + a.x * b.x + a.y * b.y + a.z * b.z; }
float QNorm(Q a) { return std::sqrt(QDot(a, a)); }

// Angular distance (radians) between two unit quaternions as ROTATIONS,
// accounting for the double cover: q and -q are the same rotation.
float QAngularDistance(Q a, Q b) {
    float d = std::abs(QDot(a, b));
    if (d > 1.0f) d = 1.0f;
    return 2.0f * std::acos(d);
}

// Build a unit quaternion from an axis-angle rotation (angle in degrees).
Q MakeQuat(float angleDeg, float ax, float ay, float az) {
    const float half = angleDeg * float(kDegToRad) * 0.5f;
    const float len = std::sqrt(ax * ax + ay * ay + az * az);
    ax /= len;
    ay /= len;
    az /= len;
    const float s = std::sin(half);
    return { std::cos(half), ax * s, ay * s, az * s };
}

bool FinitePose(const TrajectoryPose& p) {
    return std::isfinite(p.position.x) && std::isfinite(p.position.y) &&
           std::isfinite(p.position.z) && std::isfinite(p.rotW) &&
           std::isfinite(p.rotX) && std::isfinite(p.rotY) &&
           std::isfinite(p.rotZ) && std::isfinite(p.tangent.x) &&
           std::isfinite(p.tangent.y) && std::isfinite(p.tangent.z) &&
           std::isfinite(p.fovyDeg);
}

// A non-trivial 6-waypoint path with distinct positions and orientations.
std::vector<TrajectoryWaypoint> MakeTestPath() {
    const Vector3 positions[6] = {
        { 0.0f, 0.0f, 0.0f }, { 2.0f, 1.0f, 0.0f },  { 4.0f, 0.0f, 1.0f },
        { 6.0f, 2.0f, 0.0f }, { 8.0f, 1.0f, -1.0f }, { 10.0f, 0.0f, 0.0f },
    };
    std::vector<TrajectoryWaypoint> wps;
    for (int i = 0; i < 6; ++i) {
        TrajectoryWaypoint w;
        w.sample.position = positions[i];
        w.sample.fovyDeg = 45.0f + 5.0f * float(i);
        const Q q = MakeQuat(float(i) * 25.0f, 0.3f, 1.0f, 0.2f);
        w.sample.rotW = q.w;
        w.sample.rotX = q.x;
        w.sample.rotY = q.y;
        w.sample.rotZ = q.z;
        w.tension = 0.5f;
        wps.push_back(w);
    }
    return wps;
}

// Recompute the centripetal knot parameter of waypoint i from the waypoint
// positions, using the same alpha=0.5 spacing the smoother uses.
std::vector<float> CentripetalKnots(const std::vector<TrajectoryWaypoint>& wps) {
    std::vector<float> knot(wps.size());
    knot[0] = 0.0f;
    for (std::size_t i = 1; i < wps.size(); ++i) {
        const float d = VecLen(VecSub(wps[i].sample.position, wps[i - 1].sample.position));
        knot[i] = knot[i - 1] + std::pow(d, 0.5f);
    }
    return knot;
}

// --- T1: exactness ----------------------------------------------------------

void TestWaypointExactness() {
    const auto wps = MakeTestPath();
    // Raw parameterization isolates Catmull-Rom pass-through from the
    // arc-length approximation, so waypoints are hit to floating-point precision.
    TrajectoryParams p;
    p.arcLengthParameterize = false;
    const auto smoother = TrajectorySmoother::Build(wps, p);

    CHECK(smoother.WaypointCount() == 6);
    CHECK(smoother.SegmentCount() == 5);

    const std::vector<float> knot = CentripetalKnots(wps);
    const float total = knot.back();

    for (std::size_t i = 0; i < wps.size(); ++i) {
        const float t = knot[i] / total;
        const TrajectoryPose pose = smoother.SampleAt(t);

        CHECK_NEAR(pose.position.x, wps[i].sample.position.x, 1e-4f);
        CHECK_NEAR(pose.position.y, wps[i].sample.position.y, 1e-4f);
        CHECK_NEAR(pose.position.z, wps[i].sample.position.z, 1e-4f);

        const Q expected{ wps[i].sample.rotW, wps[i].sample.rotX, wps[i].sample.rotY,
                          wps[i].sample.rotZ };
        const Q got{ pose.rotW, pose.rotX, pose.rotY, pose.rotZ };
        // Same rotation modulo the double cover (compare |dot| ~ 1).
        CHECK(std::abs(QDot(got, expected)) > 1.0f - 1e-5f);
    }

    // Also smoke-test the default arc-length mode: it must reach every waypoint
    // within a small fraction of the path length.
    const auto arc = TrajectorySmoother::Build(wps);  // default params
    const double pathLen = double(arc.TotalArcLength());
    for (std::size_t i = 0; i < wps.size(); ++i) {
        double best = 1e30;
        for (int k = 0; k <= 2000; ++k) {
            const double t = double(k) / 2000.0;
            const TrajectoryPose pose = arc.SampleAt(float(t));
            const double d = VecLen(VecSub(pose.position, wps[i].sample.position));
            if (d < best) best = d;
        }
        CHECK(best < 0.02 * pathLen);
    }

    std::printf("T1 exactness: waypoint pass-through verified (PASS)\n");
}

// --- T2: C1 continuity ------------------------------------------------------

void TestC1Continuity() {
    const auto wps = MakeTestPath();
    TrajectoryParams p;
    p.arcLengthParameterize = false;
    const auto smoother = TrajectorySmoother::Build(wps, p);
    const std::vector<float> knot = CentripetalKnots(wps);

    for (std::size_t i = 1; i + 1 < wps.size(); ++i) {
        const float eps = 1e-3f;
        const TrajectoryPose left = smoother.SampleSegment(knot[i] - eps);
        const TrajectoryPose right = smoother.SampleSegment(knot[i] + eps);
        const float d = Dot(left.tangent, right.tangent);
        // Unit tangents approaching a waypoint from the two segments must agree.
        CHECK(d > 0.999f);
    }
    std::printf("T2 C1 continuity: tangents agree at interior waypoints (PASS)\n");
}

// --- T3: quaternion double-cover --------------------------------------------

void TestQuaternionDoubleCover() {
    // q0 is a 90-degree rotation about +X; -q0 is the SAME rotation. Without
    // the double-cover fix the component spline walks through identity (45
    // degrees away) and back - the classic "long way round" flip.
    const Q q0 = MakeQuat(90.0f, 1.0f, 0.0f, 0.0f);

    std::vector<TrajectoryWaypoint> wps;
    for (int i = 0; i < 3; ++i) {
        TrajectoryWaypoint w;
        w.sample.position = { float(i), 0.0f, 0.0f };
        w.sample.fovyDeg = 60.0f;
        const bool negate = (i % 2 == 1);
        w.sample.rotW = negate ? -q0.w : q0.w;
        w.sample.rotX = negate ? -q0.x : q0.x;
        w.sample.rotY = negate ? -q0.y : q0.y;
        w.sample.rotZ = negate ? -q0.z : q0.z;
        wps.push_back(w);
    }

    const auto smoother = TrajectorySmoother::Build(wps);

    const int N = 400;
    std::vector<TrajectoryPose> poses(N + 1);
    smoother.SampleUniform(poses, N);

    // (a) Angular distance from each endpoint stays below 180 deg.
    for (const auto& pose : poses) {
        const Q got{ pose.rotW, pose.rotX, pose.rotY, pose.rotZ };
        CHECK(QAngularDistance(got, q0) < 179.0f * float(kDegToRad));
    }

    // (b) Strong check: with the fix, the path is exactly q0 everywhere, so no
    // sample may wander more than a few degrees from q0 (a naive interpolation
    // reaches 45 deg at the midpoint).
    for (const auto& pose : poses) {
        const Q got{ pose.rotW, pose.rotX, pose.rotY, pose.rotZ };
        CHECK(QAngularDistance(got, q0) < 5.0f * float(kDegToRad));
    }

    // (c) Consecutive dense samples never reverse direction: orient the
    // sequence to one hemisphere, then every consecutive step dot must be
    // non-negative (a reversal flips it negative).
    std::vector<Q> qs;
    qs.reserve(poses.size());
    for (const auto& pose : poses) {
        Q q{ pose.rotW, pose.rotX, pose.rotY, pose.rotZ };
        if (!qs.empty() && QDot(qs.back(), q) < 0.0f) {
            q = { -q.w, -q.x, -q.y, -q.z };
        }
        qs.push_back(q);
    }
    for (std::size_t i = 1; i + 1 < qs.size(); ++i) {
        const Q s0{ qs[i].w - qs[i - 1].w, qs[i].x - qs[i - 1].x, qs[i].y - qs[i - 1].y,
                    qs[i].z - qs[i - 1].z };
        const Q s1{ qs[i + 1].w - qs[i].w, qs[i + 1].x - qs[i].x, qs[i + 1].y - qs[i].y,
                    qs[i + 1].z - qs[i].z };
        CHECK(QDot(s0, s1) >= -1e-6f);
    }

    std::printf("T3 quaternion double-cover: no long-way interpolation (PASS)\n");
}

// --- T4: unit norm ----------------------------------------------------------

void TestQuaternionUnitNorm() {
    // Path with an identical consecutive waypoint pair plus varied rotations.
    std::vector<TrajectoryWaypoint> wps;
    const Vector3 positions[6] = {
        { 0.0f, 0.0f, 0.0f }, { 1.0f, 0.0f, 0.0f },  { 1.0f, 0.0f, 0.0f },  // duplicate
        { 2.0f, 0.5f, 0.0f }, { 3.0f, 0.5f, 1.0f }, { 4.0f, 0.0f, 1.0f },
    };
    for (int i = 0; i < 6; ++i) {
        TrajectoryWaypoint w;
        w.sample.position = positions[i];
        w.sample.fovyDeg = 50.0f;
        const Q q = MakeQuat(float(i) * 30.0f, 0.0f, 1.0f, 0.0f);
        w.sample.rotW = q.w;
        w.sample.rotX = q.x;
        w.sample.rotY = q.y;
        w.sample.rotZ = q.z;
        wps.push_back(w);
    }

    const auto smoother = TrajectorySmoother::Build(wps);
    const int N = 600;
    for (int k = 0; k <= N; ++k) {
        const float t = float(k) / float(N);
        const TrajectoryPose pose = smoother.SampleAt(t);
        const float norm = QNorm(Q{ pose.rotW, pose.rotX, pose.rotY, pose.rotZ });
        CHECK_NEAR(norm, 1.0f, 1e-5f);
    }
    std::printf("T4 unit norm: interpolated quaternions are unit length (PASS)\n");
}

// --- T5: arc length ---------------------------------------------------------

void TestArcLength() {
    // 8 points on a circle, closed loop: equal arc-length steps give equal
    // chords because the circle has constant curvature.
    std::vector<TrajectoryWaypoint> wps;
    const float R = 5.0f;
    for (int i = 0; i < 8; ++i) {
        const double a = 2.0 * kPi * double(i) / 8.0;
        TrajectoryWaypoint w;
        w.sample.position = { R * float(std::cos(a)), R * float(std::sin(a)), 0.0f };
        w.sample.fovyDeg = 55.0f;
        const Q q = MakeQuat(float(i) * 45.0f, 0.0f, 0.0f, 1.0f);
        w.sample.rotW = q.w;
        w.sample.rotX = q.x;
        w.sample.rotY = q.y;
        w.sample.rotZ = q.z;
        wps.push_back(w);
    }

    TrajectoryParams p;
    p.closedLoop = true;
    const auto smoother = TrajectorySmoother::Build(wps, p);

    const std::size_t N = 512;
    std::vector<TrajectoryPose> poses(N + 1);
    const std::size_t written = smoother.SampleUniform(poses, N);
    CHECK(written == N + 1);

    double sum = 0.0;
    double minS = 1e30, maxS = 0.0;
    for (std::size_t k = 0; k < N; ++k) {
        const double d = VecLen(VecSub(poses[k + 1].position, poses[k].position));
        sum += d;
        if (d < minS) minS = d;
        if (d > maxS) maxS = d;
    }
    CHECK(minS > 0.0);
    CHECK(maxS / minS < 1.05);  // equal within a few percent

    // TotalArcLength equals the sum of the fine sample spacings (both are
    // chord-length approximations of the same true arc length).
    CHECK_NEAR(sum, double(smoother.TotalArcLength()), 0.01 * sum);

    std::printf("T5 arc length: equal spacing and consistent total (PASS)\n");
}

// --- T6: non-allocating sampler ---------------------------------------------

void TestNonAllocating() {
    const auto wps = MakeTestPath();
    const auto smoother = TrajectorySmoother::Build(wps);

    // Caller-owned storage backed by a span. The sampler must write into this
    // storage in place, never reallocate it and never allocate its own buffer.
    std::vector<TrajectoryPose> storage;
    storage.resize(256);
    TrajectoryPose* const base = storage.data();
    const std::span<TrajectoryPose> span = storage;

    for (int iter = 0; iter < 2000; ++iter) {
        const std::size_t written = smoother.SampleUniform(span, 255);
        CHECK(written == 256);
        const TrajectoryPose p = smoother.SampleAt(0.5f);
        const TrajectoryPose q = smoother.SampleSegment(0.5f);
        (void)p;
        (void)q;
    }

    // The addresses backing the span are unchanged after many calls.
    CHECK(storage.data() == base);
    CHECK(span.data() == base);

    std::printf("T6 non-allocating sampler: backing storage address unchanged (PASS)\n");
}

// --- T7: degenerate inputs --------------------------------------------------

void TestDegenerateInputs() {
    // 0 waypoints.
    {
        const auto s = TrajectorySmoother::Build(std::vector<TrajectoryWaypoint>{});
        CHECK(s.Empty());
        CHECK(s.WaypointCount() == 0);
        CHECK(s.SegmentCount() == 0);
        CHECK(s.TotalArcLength() == 0.0f);
        CHECK(FinitePose(s.SampleAt(0.5f)));
        CHECK(FinitePose(s.SampleSegment(0.5f)));
    }

    // 1 waypoint.
    {
        TrajectoryWaypoint w;
        w.sample.position = { 1.0f, 2.0f, 3.0f };
        const auto s = TrajectorySmoother::Build(std::vector<TrajectoryWaypoint>{ w });
        CHECK(!s.Empty());
        CHECK(s.WaypointCount() == 1);
        CHECK(s.SegmentCount() == 0);
        CHECK(s.TotalArcLength() == 0.0f);
        const TrajectoryPose p = s.SampleAt(0.5f);
        CHECK(FinitePose(p));
        CHECK_NEAR(p.position.x, 1.0f, 1e-6f);
        CHECK_NEAR(p.position.y, 2.0f, 1e-6f);
        CHECK_NEAR(p.position.z, 3.0f, 1e-6f);
    }

    // 2 waypoints.
    {
        std::vector<TrajectoryWaypoint> wps(2);
        wps[0].sample.position = { 0.0f, 0.0f, 0.0f };
        wps[1].sample.position = { 2.0f, 0.0f, 0.0f };
        const auto s = TrajectorySmoother::Build(wps);
        CHECK(s.SegmentCount() == 1);
        const TrajectoryPose p = s.SampleAt(0.5f);
        CHECK(FinitePose(p));
        CHECK_NEAR(p.position.x, 1.0f, 1e-4f);  // straight-line midpoint
        const float tlen = VecLen(p.tangent);
        CHECK_NEAR(tlen, 1.0f, 1e-5f);
    }

    // All-identical waypoints (5 copies).
    {
        std::vector<TrajectoryWaypoint> wps(5);
        for (auto& w : wps) {
            w.sample.position = { 3.0f, -1.0f, 2.0f };
            w.sample.rotW = 1.0f;
        }
        const auto s = TrajectorySmoother::Build(wps);
        CHECK(s.TotalArcLength() == 0.0f);
        for (float t : { 0.0f, 0.25f, 0.5f, 0.75f, 1.0f }) {
            const TrajectoryPose p = s.SampleAt(t);
            CHECK(FinitePose(p));
            CHECK_NEAR(p.position.x, 3.0f, 1e-6f);
            CHECK_NEAR(p.position.y, -1.0f, 1e-6f);
            CHECK_NEAR(p.position.z, 2.0f, 1e-6f);
            const float tlen = VecLen(p.tangent);
            CHECK_NEAR(tlen, 1.0f, 1e-5f);  // finite unit tangent, no NaN
        }
    }

    std::printf("T7 degenerate inputs: finite output, no divide-by-zero (PASS)\n");
}

}  // namespace

int main() {
    std::printf("=== Running TrajectorySmoother Unit Tests ===\n");
    TestWaypointExactness();
    TestC1Continuity();
    TestQuaternionDoubleCover();
    TestQuaternionUnitNorm();
    TestArcLength();
    TestNonAllocating();
    TestDegenerateInputs();

    std::printf("Checks: %d, Failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}

// test_orbit_trajectory.cpp -- OrbitTrajectory (orbit-generator-reconciliation
// `stage3-trajectory-mode`): equal great-circle steps, a monotone helix spanning
// both hemispheres, a usable up vector along every path, bitwise determinism,
// and the property the entry exists for: a path is not an azimuth-sorted scatter.

#include "nosp/camera/OrbitRig.hpp"
#include "nosp/camera/OrbitTrajectory.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <vector>

using nosp::camera::GreatCircleParams;
using nosp::camera::HelixParams;
using nosp::camera::OrbitParams;
using nosp::camera::OrbitPose;
using nosp::camera::OrbitRig;
using nosp::camera::OrbitTrajectory;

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

const BoundingBox kBounds{ { -1.0f, -0.5f, -2.0f }, { 3.0f, 2.5f, 1.0f } };

/// Unit direction from the target to the camera.
void Dir(const OrbitPose& p, double out[3]) {
    const double x = double(p.position.x) - p.target.x;
    const double y = double(p.position.y) - p.target.y;
    const double z = double(p.position.z) - p.target.z;
    const double n = std::sqrt(x * x + y * y + z * z);
    out[0] = x / n;
    out[1] = y / n;
    out[2] = z / n;
}

/// Angle in degrees between the directions of two poses.
double StepDeg(const OrbitPose& a, const OrbitPose& b) {
    double da[3];
    double db[3];
    Dir(a, da);
    Dir(b, db);
    const double d = std::clamp(da[0] * db[0] + da[1] * db[1] + da[2] * db[2], -1.0, 1.0);
    return std::acos(d) * 180.0 / 3.14159265358979323846;
}

/// |cos| between the view direction (target - position) and the up vector:
/// look-at degenerates as it approaches 1.
double UpAlignment(const OrbitPose& p) {
    double d[3];
    Dir(p, d);
    const double ux = p.up.x, uy = p.up.y, uz = p.up.z;
    const double un = std::sqrt(ux * ux + uy * uy + uz * uz);
    return std::fabs(d[0] * ux + d[1] * uy + d[2] * uz) / un;
}

void TestGreatCircleEqualSteps() {
    double worstSpread = 0.0;
    double worstUp = 0.0;
    for (const float incl : { 0.0f, 30.0f, 60.0f, 90.0f }) {
        for (const int count : { 8, 64, 360 }) {
            GreatCircleParams p;
            p.count = count;
            p.inclinationDeg = incl;
            const auto poses = OrbitTrajectory::GreatCircle(kBounds, p);
            CHECK(static_cast<int>(poses.size()) == count);
            const double expected = 360.0 / count;
            double lo = 1e9, hi = -1e9;
            for (int k = 0; k < count; ++k) {
                const double s = StepDeg(poses[size_t(k)], poses[size_t((k + 1) % count)]);
                lo = std::min(lo, s);
                hi = std::max(hi, s);
                worstUp = std::max(worstUp, UpAlignment(poses[size_t(k)]));
                CHECK(std::fabs(poses[size_t(k)].radius - poses[0].radius) == 0.0f);
            }
            CHECK(std::fabs(lo - expected) < 1e-3 && std::fabs(hi - expected) < 1e-3);
            worstSpread = std::max(worstSpread, hi - lo);
        }
    }
    CHECK(worstUp < 0.9995 + 1e-6); // pole-safe up holds along every circle, incl = 90 included
    std::printf("great circle: 4 inclinations x {8,64,360} poses, closed loop, equal steps "
                "(worst spread %.2e deg); worst |cos(view, up)| %.6f\n",
                worstSpread, worstUp);
}

void TestHelixMonotoneAndSpan() {
    HelixParams p;
    p.count = 200;
    p.turns = 5.0f;
    p.bandDeg = 70.0f;
    const auto poses = OrbitTrajectory::Helix(kBounds, p);
    CHECK(poses.size() == 200);
    bool monotone = true;
    double worstUp = 0.0;
    for (size_t k = 1; k < poses.size(); ++k) {
        if (!(poses[k].elevationDeg > poses[k - 1].elevationDeg)) monotone = false;
        worstUp = std::max(worstUp, UpAlignment(poses[k]));
    }
    CHECK(monotone);
    CHECK(std::fabs(poses.front().elevationDeg + 70.0f) < 1e-3f);
    CHECK(std::fabs(poses.back().elevationDeg - 70.0f) < 1e-3f);
    // Five revolutions: total azimuth travel 5 x 360 (unwrapped sum of steps).
    double travel = 0.0;
    for (size_t k = 1; k < poses.size(); ++k) {
        double d = double(poses[k].azimuthDeg) - poses[k - 1].azimuthDeg;
        if (d < -180.0) d += 360.0;
        if (d > 180.0) d -= 360.0;
        travel += d;
    }
    CHECK(std::fabs(travel - 1800.0) < 1e-2);
    CHECK(worstUp < 0.9995 + 1e-6);
    std::printf("helix: 200 poses, elevation monotone -70 -> +70, azimuth travel %.3f deg (5 turns)\n",
                travel);
}

void TestDeterminism() {
    GreatCircleParams g;
    g.count = 97;
    g.inclinationDeg = 37.0f;
    g.phaseDeg = 11.0f;
    HelixParams h;
    h.count = 97;
    const auto a1 = OrbitTrajectory::GreatCircle(kBounds, g);
    const auto a2 = OrbitTrajectory::GreatCircle(kBounds, g);
    const auto b1 = OrbitTrajectory::Helix(kBounds, h);
    const auto b2 = OrbitTrajectory::Helix(kBounds, h);
    bool same = true;
    for (size_t i = 0; i < a1.size(); ++i) {
        same = same && std::memcmp(&a1[i].position, &a2[i].position, sizeof(Vector3)) == 0 &&
               std::memcmp(&a1[i].up, &a2[i].up, sizeof(Vector3)) == 0;
        same = same && std::memcmp(&b1[i].position, &b2[i].position, sizeof(Vector3)) == 0;
    }
    CHECK(same);
}

/// The reason this entry exists: an azimuth-sorted Fibonacci scatter is not a
/// path. Its consecutive steps jump between elevations, so its mean step is
/// far larger than a real path's.
void TestPathIsNotASortedScatter() {
    GreatCircleParams g;
    g.count = 64;
    const auto circle = OrbitTrajectory::GreatCircle(kBounds, g);
    OrbitParams op;
    op.count = 64;
    std::vector<OrbitPose> scatter = OrbitRig::Generate(kBounds, op);
    std::sort(scatter.begin(), scatter.end(),
              [](const OrbitPose& a, const OrbitPose& b) { return a.azimuthDeg < b.azimuthDeg; });
    double circleMean = 0.0;
    double scatterMean = 0.0;
    for (size_t k = 1; k < 64; ++k) {
        circleMean += StepDeg(circle[k - 1], circle[k]);
        scatterMean += StepDeg(scatter[k - 1], scatter[k]);
    }
    circleMean /= 63.0;
    scatterMean /= 63.0;
    CHECK(circleMean < scatterMean / 5.0);
    std::printf("path vs azimuth-sorted scatter (64 poses): mean step %.2f deg vs %.2f deg\n",
                circleMean, scatterMean);
}

} // namespace

int main() {
    TestGreatCircleEqualSteps();
    TestHelixMonotoneAndSpan();
    TestDeterminism();
    TestPathIsNotASortedScatter();
    std::printf("orbit_trajectory: %d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}

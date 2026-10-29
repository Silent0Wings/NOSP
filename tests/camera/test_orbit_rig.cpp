// Unit tests for nosp::camera::OrbitRig (spec section 7 of
// .ignore/implementation/plan_camera_orbit_generator.md).
//
// Self-contained harness: no test framework dependency. Exits nonzero if any
// check fails. Warnings on stderr from expected-validation tests are intentional.

#include "nosp/camera/OrbitRig.hpp"
#include "../PerfHarness.hpp"

#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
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

// --- orbit-repulsion-relaxation (plan_orbit_repulsion_relaxation.md §5) -----

OrbitParams RelaxParams(int n, int steps) {
    OrbitParams p;
    p.count = n;
    p.relaxSteps = steps;
    return p;
}

void TestRelaxImprovesSpacing() {
    for (int n : { 64, 256, 1024 }) {
        const auto raw = OrbitRig::ComputeSamplingStats(OrbitRig::Generate(UnitBounds(), RelaxParams(n, 0)));
        const auto rel = OrbitRig::ComputeSamplingStats(OrbitRig::Generate(UnitBounds(), RelaxParams(n, 50)));
        const double rawRatio = raw.minAngularSpacingDeg / raw.meanNearestNeighbourDeg;
        const double relRatio = rel.minAngularSpacingDeg / rel.meanNearestNeighbourDeg;
        std::printf("relax N=%d: min %.3f -> %.3f deg, min/mean %.4f -> %.4f, NN cv %.4f -> %.4f\n", n,
                    raw.minAngularSpacingDeg, rel.minAngularSpacingDeg, rawRatio, relRatio,
                    raw.cvNearestNeighbour, rel.cvNearestNeighbour);
        CHECK(rel.minAngularSpacingDeg >= 1.05 * raw.minAngularSpacingDeg); // relax_improves_min_spacing
        // relax_raises_min_over_mean: the worst gap moves toward the typical
        // gap (the Tammes objective). Deliberately NOT the NN coefficient of
        // variation: the raw spiral already has CV ~0.01, and any
        // Thomson-relaxed set carries lattice defects that raise it slightly.
        CHECK(relRatio > rawRatio + 0.02);
    }
}

void TestRelaxedOnSphere() {
    const auto poses = OrbitRig::Generate(UnitBounds(), RelaxParams(512, 50));
    CHECK(poses.size() == 512);
    for (const auto& pose : poses) {
        const double r = VecLen(VecSub(pose.position, pose.target));
        CHECK_NEAR(r, double(pose.radius), 1e-5 * double(pose.radius));
    }
}

void TestRelaxedHemispheresAndPoles() {
    const auto poses = OrbitRig::Generate(UnitBounds(), RelaxParams(256, 50));
    int above = 0, below = 0;
    bool northCap = false, southCap = false;
    for (const auto& pose : poses) {
        if (pose.elevationDeg > 0.0f) ++above; else ++below;
        if (pose.elevationDeg > 80.0f) northCap = true;
        if (pose.elevationDeg < -80.0f) southCap = true;
    }
    CHECK(std::abs(above - below) <= 2);
    CHECK(northCap);
    CHECK(southCap);
}

void TestRelaxedBandRespected() {
    OrbitParams p = RelaxParams(200, 50);
    p.elevMinDeg = -30.0f;
    p.elevMaxDeg = 60.0f;
    const auto poses = OrbitRig::Generate(UnitBounds(), p);
    CHECK(poses.size() == 200);
    for (const auto& pose : poses) {
        CHECK(pose.elevationDeg >= -30.0f - 1e-3f);
        CHECK(pose.elevationDeg <= 60.0f + 1e-3f);
    }
}

void TestRelaxStepsClamped() {
    // Out-of-range relaxSteps is clamped (with a stderr notice), never rejected.
    const auto big = OrbitRig::Generate(UnitBounds(), RelaxParams(64, 1000));
    const auto max = OrbitRig::Generate(UnitBounds(), RelaxParams(64, OrbitRig::kMaxRelaxSteps));
    CHECK(big.size() == 64);
    CHECK(big.size() == max.size());
    for (size_t i = 0; i < big.size() && i < max.size(); ++i) {
        CHECK(std::memcmp(&big[i], &max[i], sizeof(OrbitPose)) == 0);
    }
    const auto neg = OrbitRig::Generate(UnitBounds(), RelaxParams(64, -5));
    const auto zero = OrbitRig::Generate(UnitBounds(), RelaxParams(64, 0));
    CHECK(neg.size() == zero.size());
    for (size_t i = 0; i < neg.size() && i < zero.size(); ++i) {
        CHECK(std::memcmp(&neg[i], &zero[i], sizeof(OrbitPose)) == 0);
    }
}

void TestRelaxDeterministic() {
    const auto a = OrbitRig::Generate(UnitBounds(), RelaxParams(1000, 50));
    const auto b = OrbitRig::Generate(UnitBounds(), RelaxParams(1000, 50));
    CHECK(a.size() == b.size());
    for (size_t i = 0; i < a.size() && i < b.size(); ++i) {
        CHECK(std::memcmp(&a[i], &b[i], sizeof(OrbitPose)) == 0);
    }
}

void TestZeroStepsEqualsLegacySpiral() {
    // Independent re-derivation of the historical golden-angle spiral: with
    // relaxSteps == 0 the generator must reproduce it exactly.
    const int n = 48;
    const auto poses = OrbitRig::Generate(UnitBounds(), RelaxParams(n, 0));
    CHECK(int(poses.size()) == n);
    const double golden = 2.39996322972865332547;
    for (int i = 0; i < n && i < int(poses.size()); ++i) {
        const double t = (double(i) + 0.5) / double(n);
        const double s = -1.0 + 2.0 * t;
        const double el = std::asin(s);
        double az = std::fmod(golden * double(i), 2.0 * kPi);
        if (az < 0.0) az += 2.0 * kPi;
        CHECK(poses[size_t(i)].elevationDeg == float(el * (180.0 / kPi)));
        CHECK(poses[size_t(i)].azimuthDeg == float(az * (180.0 / kPi)));
        const Vector3 off = OrbitRig::SphericalToCartesian(poses[size_t(i)].radius, float(az), float(el), true);
        CHECK(poses[size_t(i)].position.x == poses[size_t(i)].target.x + off.x);
        CHECK(poses[size_t(i)].position.y == poses[size_t(i)].target.y + off.y);
        CHECK(poses[size_t(i)].position.z == poses[size_t(i)].target.z + off.z);
    }
}

void TestNoRingCollinearity() {
    // design_intent.md §2 forbids panel-2 ring layouts, where ~sqrt(N) poses
    // share one latitude. After relaxation no latitude may carry more than
    // sqrt(N)/2 poses within 0.05 degrees -- a window far tighter than the
    // mean latitude spacing, so scattered points rarely share it by chance.
    for (int n : { 256, 1024 }) {
        const auto poses = OrbitRig::Generate(UnitBounds(), RelaxParams(n, 50));
        int worst = 0;
        for (const auto& ref : poses) {
            int onRing = 0;
            for (const auto& pose : poses) {
                if (std::abs(pose.elevationDeg - ref.elevationDeg) <= 0.05f) ++onRing;
            }
            if (onRing > worst) worst = onRing;
        }
        std::printf("ring collinearity N=%d: max poses within 0.05 deg of a latitude = %d (limit %.1f)\n",
                    n, worst, std::sqrt(double(n)) / 2.0);
        CHECK(double(worst) <= std::sqrt(double(n)) / 2.0);
    }
}

// perf-budget-tests-serial: budgets are asserted only under `--perf`
// (CTest `orbit_rig_perf`, LABELS perf, RUN_SERIAL); see tests/PerfHarness.hpp.
bool g_perf = false;
// Formula budgets (PerfHarness.hpp), 20 serial --perf runs on 2026-10-15, AC power:
//   relax 5k best-of-5 min/median/max 139.2 / 145.6 / 151.5 ms -> 3 x 151.5 -> 460 ms
//   raw 10k  best-of-5 min/median/max 0.379 / 0.406 / 1.002 ms -> 3 x 1.002 -> 3.1 ms
// (The 2026-10-14 battery-throttled run measured ~3x slower: 448.7 / 2.25 ms max.)
constexpr double kRelax5kBudgetMs = 460.0;
constexpr double kRaw10kBudgetMs = 3.1;

void TestRelaxPerformance() {
    // The datagen relaxes a 5,000-view orbit (default 50 steps); the grid-accelerated kernel
    // must keep that interactive for every viewer that regenerates the orbit.
    std::size_t count = 0;
    const double ms = nosp::test::BestOfMs(g_perf ? nosp::test::kPerfRuns : 1, [&] {
        count = OrbitRig::Generate(UnitBounds(), RelaxParams(5000, 50)).size();
    });
    CHECK(count == 5000);
    std::printf("perf%s: 5k relaxed poses (50 steps) in %.1f ms (budget %.0f ms, asserted only under --perf)\n",
                g_perf ? " [best of 5]" : " [informational]", ms, kRelax5kBudgetMs);
    if (g_perf) CHECK(ms < kRelax5kBudgetMs);
}

void TestPerformance() {
    // Raw spiral generator (no relaxation); relaxation has its own budget in
    // TestRelaxPerformance.
    OrbitParams p;
    p.count = 10000;
    p.relaxSteps = 0;
    std::size_t count = 0;
    const double ms = nosp::test::BestOfMs(g_perf ? nosp::test::kPerfRuns : 1, [&] {
        count = OrbitRig::Generate(UnitBounds(), p).size();
    });
    CHECK(count == 10000);
    std::printf("perf%s: 10k poses in %.3f ms (budget %.1f ms, asserted only under --perf)\n",
                g_perf ? " [best of 5]" : " [informational]", ms, kRaw10kBudgetMs);
    if (g_perf) CHECK(ms < kRaw10kBudgetMs);
}

// --- multi-distance-orbit-sampling (plan_multi_distance_orbit_sampling.md §5) -----

using nosp::camera::RadiusMode;

void TestFixedModeUnchanged() {
    // RadiusMode::Fixed (the default) must reproduce today's single-radius
    // behaviour bit-identically: this is the "fixed mode is bit-identical" golden rule.
    OrbitParams p;
    p.count = 48;
    p.radius = 3.0f;
    const auto legacy = OrbitRig::Generate(UnitBounds(), p);

    OrbitParams pm = p;
    pm.radiusMode = RadiusMode::Fixed;
    const auto modern = OrbitRig::Generate(UnitBounds(), pm);

    CHECK(legacy.size() == modern.size());
    for (size_t i = 0; i < legacy.size() && i < modern.size(); ++i) {
        CHECK(std::memcmp(&legacy[i], &modern[i], sizeof(OrbitPose)) == 0);
    }
}

void TestShellsShareDirections() {
    for (int n : { 16, 64, 256 }) {
        for (const std::vector<float>& scales :
             { std::vector<float>{ 1.0f }, std::vector<float>{ 0.5f, 1.0f, 2.0f },
               std::vector<float>{ 0.4f, 0.6f, 1.0f, 2.0f, 4.0f, 8.0f } }) {
            OrbitParams p;
            p.count = n;
            p.radiusMode = RadiusMode::Shells;
            p.radiusScales = scales;
            const auto poses = OrbitRig::Generate(UnitBounds(), p);
            CHECK(int(poses.size()) == n * int(scales.size()));

            for (size_t s = 0; s < scales.size(); ++s) {
                for (int i = 0; i < n; ++i) {
                    const OrbitPose& shellPose = poses[s * size_t(n) + size_t(i)];
                    const OrbitPose& baseline = poses[i]; // shell 0
                    CHECK_NEAR(shellPose.azimuthDeg, baseline.azimuthDeg, 1e-4f);
                    CHECK_NEAR(shellPose.elevationDeg, baseline.elevationDeg, 1e-4f);
                }
            }
        }
    }
}

void TestShellRadiiExact() {
    for (const std::vector<float>& scales :
         { std::vector<float>{ 1.0f }, std::vector<float>{ 0.5f, 1.0f, 2.0f },
           std::vector<float>{ 0.4f, 0.6f, 1.0f, 2.0f, 4.0f, 8.0f } }) {
        OrbitParams p;
        p.count = 32;
        p.radiusMode = RadiusMode::Shells;
        p.radiusScales = scales;
        const auto poses = OrbitRig::Generate(UnitBounds(), p);
        const float autoR = OrbitRig::AutoRadius(UnitBounds(), p.fovyDeg, p.fitMargin);
        CHECK(int(poses.size()) == 32 * int(scales.size()));

        for (size_t s = 0; s < scales.size(); ++s) {
            const float expected = scales[s] * autoR;
            for (int i = 0; i < 32; ++i) {
                const OrbitPose& pose = poses[s * 32 + size_t(i)];
                const float measured = VecLen(VecSub(pose.position, pose.target));
                CHECK(std::abs(double(measured) / double(expected) - 1.0) < 1e-5);
            }
        }
    }
}

void TestLogUniformCoverage() {
    for (int n : { 64, 256, 4096 }) {
        OrbitParams p;
        p.count = n;
        p.radiusMode = RadiusMode::LogUniform;
        p.radiusMin = 0.4f;
        p.radiusMax = 8.0f;
        const auto poses = OrbitRig::Generate(UnitBounds(), p);
        CHECK(int(poses.size()) == n);
        const float autoR = OrbitRig::AutoRadius(UnitBounds(), p.fovyDeg, p.fitMargin);

        const double logMin = std::log(0.4);
        const double logMax = std::log(8.0);
        constexpr int kBins = 3; // decades-ish: [0.4,0.8),[0.8,1.6)... coarse coverage check
        std::vector<int> bins(kBins, 0);
        for (const auto& pose : poses) {
            const double r = VecLen(VecSub(pose.position, pose.target)) / double(autoR);
            CHECK(r >= 0.4 * 0.999 && r <= 8.0 * 1.001);
            const double u = (std::log(r) - logMin) / (logMax - logMin);
            int bin = int(u * kBins);
            if (bin < 0) bin = 0;
            if (bin >= kBins) bin = kBins - 1;
            ++bins[size_t(bin)];
        }
        for (int c : bins) {
            CHECK(double(c) >= 0.8 * double(n) / double(kBins));
        }
    }
}

void TestDeterministicAllModes() {
    for (int n : { 16, 256 }) {
        {
            OrbitParams p;
            p.count = n;
            p.radiusMode = RadiusMode::Fixed;
            const auto a = OrbitRig::Generate(UnitBounds(), p);
            const auto b = OrbitRig::Generate(UnitBounds(), p);
            CHECK(a.size() == b.size());
            for (size_t i = 0; i < a.size() && i < b.size(); ++i)
                CHECK(std::memcmp(&a[i], &b[i], sizeof(OrbitPose)) == 0);
        }
        {
            OrbitParams p;
            p.count = n;
            p.radiusMode = RadiusMode::Shells;
            p.radiusScales = { 0.5f, 1.0f, 2.0f };
            const auto a = OrbitRig::Generate(UnitBounds(), p);
            const auto b = OrbitRig::Generate(UnitBounds(), p);
            CHECK(a.size() == b.size());
            for (size_t i = 0; i < a.size() && i < b.size(); ++i)
                CHECK(std::memcmp(&a[i], &b[i], sizeof(OrbitPose)) == 0);
        }
        {
            OrbitParams p;
            p.count = n;
            p.radiusMode = RadiusMode::LogUniform;
            p.radiusMin = 0.4f;
            p.radiusMax = 8.0f;
            const auto a = OrbitRig::Generate(UnitBounds(), p);
            const auto b = OrbitRig::Generate(UnitBounds(), p);
            CHECK(a.size() == b.size());
            for (size_t i = 0; i < a.size() && i < b.size(); ++i)
                CHECK(std::memcmp(&a[i], &b[i], sizeof(OrbitPose)) == 0);
        }
    }
}

void TestCameraInsideGeometryRefused() {
    // UnitBounds half-diagonal ~= 1.904; a shell scale whose effective radius
    // falls below 1.05x that must be refused, not clamped.
    OrbitParams p;
    p.count = 8;
    p.radiusMode = RadiusMode::Shells;
    p.radiusAbsolute = true;
    p.radiusScales = { 10.0f, 0.5f }; // 0.5 is inside the bounding sphere
    CHECK(OrbitRig::Generate(UnitBounds(), p).empty());

    OrbitParams pl;
    pl.count = 8;
    pl.radiusMode = RadiusMode::LogUniform;
    pl.radiusAbsolute = true;
    pl.radiusMin = 0.1f;
    pl.radiusMax = 10.0f;
    CHECK(OrbitRig::Generate(UnitBounds(), pl).empty());
}

void TestBadScaleLists() {
    OrbitParams empty;
    empty.radiusMode = RadiusMode::Shells;
    CHECK(OrbitRig::Generate(UnitBounds(), empty).empty());

    OrbitParams zero;
    zero.radiusMode = RadiusMode::Shells;
    zero.radiusScales = { 1.0f, 0.0f };
    CHECK(OrbitRig::Generate(UnitBounds(), zero).empty());

    OrbitParams neg;
    neg.radiusMode = RadiusMode::Shells;
    neg.radiusScales = { 1.0f, -2.0f };
    CHECK(OrbitRig::Generate(UnitBounds(), neg).empty());

    OrbitParams nanScale;
    nanScale.radiusMode = RadiusMode::Shells;
    nanScale.radiusScales = { 1.0f, std::nanf("") };
    CHECK(OrbitRig::Generate(UnitBounds(), nanScale).empty());

    OrbitParams dup;
    dup.radiusMode = RadiusMode::Shells;
    dup.radiusScales = { 1.0f, 2.0f, 1.0f };
    CHECK(OrbitRig::Generate(UnitBounds(), dup).empty());

    OrbitParams badRange;
    badRange.radiusMode = RadiusMode::LogUniform;
    badRange.radiusMin = 2.0f;
    badRange.radiusMax = 2.0f; // min == max, not < max
    CHECK(OrbitRig::Generate(UnitBounds(), badRange).empty());

    OrbitParams invRange;
    invRange.radiusMode = RadiusMode::LogUniform;
    invRange.radiusMin = 5.0f;
    invRange.radiusMax = 1.0f;
    CHECK(OrbitRig::Generate(UnitBounds(), invRange).empty());
}

/// `sampling-stats-shells-footgun` (test sampling_stats_unique_directions):
/// Shells mode replays one direction set per scale, so the stats of a Shells
/// result must equal the stats of that direction set alone (Fixed mode), not
/// collapse to a min spacing of ~0 from comparing a direction with its own
/// copy on another shell. Red-proved 2026-10-14 against the pre-fix code.
void TestSamplingStatsUniqueDirections() {
    OrbitParams fixed;
    fixed.count = 64;
    OrbitParams shells = fixed;
    shells.radiusMode = RadiusMode::Shells;
    shells.radiusScales = { 0.4f, 1.0f, 2.0f, 8.0f };
    const auto a = OrbitRig::ComputeSamplingStats(OrbitRig::Generate(UnitBounds(), fixed));
    const auto b = OrbitRig::ComputeSamplingStats(OrbitRig::Generate(UnitBounds(), shells));
    CHECK(a.minAngularSpacingDeg > 1.0);  // control: a real 64-direction spacing
    // Directions are measured from float positions, and shell 0 (scale 0.4)
    // rounds differently from the Fixed radius: equal to rounding, not bitwise.
    CHECK(std::fabs(b.minAngularSpacingDeg - a.minAngularSpacingDeg) < 1e-3);
    CHECK(std::fabs(b.meanNearestNeighbourDeg - a.meanNearestNeighbourDeg) < 1e-3);
    CHECK(std::fabs(b.cvNearestNeighbour - a.cvNearestNeighbour) < 1e-4);
}

/// orbit-repulsion-relaxation, `default-50-seed-stability`: opt-in measurement
/// (NOSP_ORBIT_SEED_SWEEP=1). Same bounds and metrics as
/// .ignore/benchmark_results/orbit_relaxation_stats.md, across 3 relax seeds.
/// Hard check: relaxation never lowers min NN below the raw Fibonacci seed.
void MeasureRelaxSeedStability() {
    const char* env = std::getenv("NOSP_ORBIT_SEED_SWEEP");
    if (env == nullptr || std::strcmp(env, "1") != 0) return;
    const std::uint64_t seeds[] = { 1337u, 7u, 2027u };
    const int steps[] = { 0, 50, 75, 100 };
    const int counts[] = { 256, 1024, 4096 };
    std::printf("seed-sweep: N | relaxSeed | relaxSteps | min NN deg | mean NN deg | min/mean | NN CV | ms\n");
    for (int n : counts) {
        for (std::uint64_t seed : seeds) {
            double rawMin = 0.0;
            for (int k : steps) {
                OrbitParams p;
                p.count = n;
                p.relaxSteps = k;
                p.relaxSeed = seed;
                const auto t0 = std::chrono::steady_clock::now();
                const auto poses = OrbitRig::Generate(UnitBounds(), p);
                const double ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
                const auto st = OrbitRig::ComputeSamplingStats(poses);
                if (k == 0) rawMin = st.minAngularSpacingDeg;
                else CHECK(st.minAngularSpacingDeg >= rawMin);
                std::printf("seed-sweep: %d | %llu | %d | %.3f | %.3f | %.4f | %.4f | %.1f\n", n,
                            static_cast<unsigned long long>(seed), k, st.minAngularSpacingDeg,
                            st.meanNearestNeighbourDeg, st.minAngularSpacingDeg / st.meanNearestNeighbourDeg,
                            st.cvNearestNeighbour, ms);
            }
        }
    }
}


// --- orbit-target-fov-roll-sweeps (plan sections 2.1, 5) ---------------------

std::uint64_t FnvBytes(std::uint64_t h, const void* p, std::size_t n) {
    const unsigned char* b = static_cast<const unsigned char*>(p);
    for (std::size_t i = 0; i < n; ++i) { h ^= b[i]; h *= 1099511628211ull; }
    return h;
}
std::uint64_t FnvFloat(std::uint64_t h, float v) { return FnvBytes(h, &v, sizeof v); }
std::uint64_t FnvVec(std::uint64_t h, Vector3 v) { return FnvFloat(FnvFloat(FnvFloat(h, v.x), v.y), v.z); }

/// FNV-1a over every field of every pose (field by field: no padding bytes).
std::uint64_t HashPoses(const std::vector<OrbitPose>& poses) {
    std::uint64_t h = 14695981039346656037ull;
    for (const OrbitPose& p : poses) {
        const std::int32_t idx = p.index;
        h = FnvBytes(h, &idx, sizeof idx);
        h = FnvVec(h, p.position); h = FnvVec(h, p.target); h = FnvVec(h, p.up);
        h = FnvFloat(h, p.azimuthDeg); h = FnvFloat(h, p.elevationDeg); h = FnvFloat(h, p.radius);
        h = FnvVec(h, p.camera.position); h = FnvVec(h, p.camera.target); h = FnvVec(h, p.camera.up);
        h = FnvFloat(h, p.camera.fovy);
        const std::int32_t pr = p.camera.projection;
        h = FnvBytes(h, &pr, sizeof pr);
    }
    return h;
}

// HTP D: the new roll / pan fields at their defaults reproduce the PRE-CHANGE
// generator byte for byte. Goldens were captured from the generator at commit
// eb6a25a (before roll/pan existed) on the Stanford Bunny bounds, then compared
// with the post-change generator; row order = n {16,256} x mode {fixed, shells
// 0.4/1/4, log-uniform 0.4..8} x up {Y, Z}.
void TestDefaultsBitIdenticalAfterRollPanFields() {
    const BoundingBox b{ { -0.0943804234f, 0.0333098993f, -0.0616791695f },
                         { 0.0607788004f, 0.186996013f, 0.0587146394f } };
    const std::uint64_t golden[12] = {
        0x5470f5d65185b85full, 0x72771005c34510bfull, 0xfc05d007272c6773ull, 0x68b7a36d79683eabull,
        0xd9d47756ee8fbb72ull, 0xeef1469a5eb4931eull, 0xcf1290453b450f1bull, 0x0e7c284d898fb407ull,
        0x12adc0d14ffcf0e3ull, 0x049431340f496307ull, 0xd5d980a1484786deull, 0x4f22c4856de9190aull };
    int row = 0;
    for (int n : { 16, 256 }) {
        for (int mode = 0; mode < 3; ++mode) {
            for (int zup = 0; zup < 2; ++zup) {
                OrbitParams p;
                p.count = n;
                p.yUp = (zup == 0);
                if (mode == 1) { p.radiusMode = nosp::camera::RadiusMode::Shells; p.radiusScales = { 0.4f, 1.0f, 4.0f }; }
                if (mode == 2) { p.radiusMode = nosp::camera::RadiusMode::LogUniform; p.radiusMin = 0.4f; p.radiusMax = 8.0f; }
                const auto poses = OrbitRig::Generate(b, p);
                CHECK(!poses.empty());
                CHECK(HashPoses(poses) == golden[row]);
                for (const OrbitPose& q : poses) {
                    CHECK(q.rollDeg == 0.0f && q.targetOffsetFrac == 0.0f && q.targetBearingDeg == 0.0f);
                }
                ++row;
            }
        }
    }
}

/// Signed angle (deg) of v about unit axis a, measured from u0 (both perpendicular to a).
double SignedAngleDeg(Vector3 u0, Vector3 v, Vector3 a) {
    const double cx = double(u0.y) * v.z - double(u0.z) * v.y;
    const double cy = double(u0.z) * v.x - double(u0.x) * v.z;
    const double cz = double(u0.x) * v.y - double(u0.y) * v.x;
    const double s = cx * a.x + cy * a.y + cz * a.z;
    const double c = double(u0.x) * v.x + double(u0.y) * v.y + double(u0.z) * v.z;
    return std::atan2(s, c) * 180.0 / kPi;
}

// HTP U: roll rotates `up` about the forward axis by exactly rho.
void TestRollRotatesUpAboutForward() {
    OrbitParams base;
    base.count = 64;
    const auto ref = OrbitRig::Generate(UnitBounds(), base);
    for (float rho : { -180.0f, -90.0f, -45.0f, 0.0f, 30.0f, 90.0f, 180.0f }) {
        OrbitParams p = base;
        p.rollDeg = rho;
        const auto poses = OrbitRig::Generate(UnitBounds(), p);
        CHECK(poses.size() == ref.size());
        for (std::size_t i = 0; i < poses.size() && i < ref.size(); ++i) {
            if (std::abs(double(ref[i].elevationDeg)) >= 85.0) continue;
            if (rho == 0.0f) {
                // rho = 0 with no pan is the legacy path: up stays the (non-perpendicular) world up, bit for bit.
                CHECK(std::memcmp(&poses[i].up, &ref[i].up, sizeof(Vector3)) == 0);
                continue;
            }
            const Vector3 d = VecSub(poses[i].target, poses[i].position);
            const float l = VecLen(d);
            const Vector3 f{ d.x / l, d.y / l, d.z / l };
            CHECK_NEAR(Dot(poses[i].up, f), 0.0, 1e-6);
            CHECK_NEAR(VecLen(poses[i].up), 1.0, 1e-6);
            // Orthogonalised base up (the unrolled pose's up is the world up, not perpendicular to f).
            Vector3 u0 = ref[i].up;
            const float k = Dot(u0, f);
            u0 = { u0.x - k * f.x, u0.y - k * f.y, u0.z - k * f.z };
            const float l0 = VecLen(u0);
            u0 = { u0.x / l0, u0.y / l0, u0.z / l0 };
            const double ang = SignedAngleDeg(u0, poses[i].up, f);
            const double diff = std::fmod(ang - double(rho) + 540.0, 360.0) - 180.0; // +-180 are the same roll
            CHECK(std::abs(diff) < 1e-3);
            CHECK(poses[i].rollDeg == rho);
        }
    }
}

// HTP U: the pan target lies at delta*R_bs from the centre, in the image plane.
void TestTargetPanGeometry() {
    const BoundingBox b = UnitBounds();
    const double rbs = 0.5 * std::sqrt(2.0 * 2.0 + 1.0 * 1.0 + 3.0 * 3.0);
    const Vector3 c{ 0.0f, 0.0f, 0.0f };
    OrbitParams base;
    base.count = 32;
    const auto ref = OrbitRig::Generate(b, base);
    for (float delta : { 0.25f, 0.5f, 1.0f }) {
        for (int k = 0; k < 8; ++k) {
            OrbitParams p = base;
            p.targetOffsetFrac = delta;
            p.targetBearingDeg = 45.0f * float(k);
            const auto poses = OrbitRig::Generate(b, p);
            CHECK(poses.size() == ref.size());
            for (std::size_t i = 0; i < poses.size() && i < ref.size(); ++i) {
                // Same position as the unpanned pose: only the aim point moves.
                CHECK(std::memcmp(&poses[i].position, &ref[i].position, sizeof(Vector3)) == 0);
                const Vector3 d = VecSub(poses[i].target, c);
                CHECK_NEAR(VecLen(d), double(delta) * rbs, 1e-5);
                const Vector3 fo = VecSub(c, poses[i].position);
                const float lf = VecLen(fo);
                CHECK_NEAR(Dot(d, Vector3{ fo.x / lf, fo.y / lf, fo.z / lf }), 0.0, 1e-5);
            }
        }
    }
}

} // namespace

int main(int argc, char** argv) {
    g_perf = nosp::test::HasPerfFlag(argc, argv);
    if (g_perf) {
        // orbit_rig_perf: timed sections only (serial, LABELS perf).
        TestRelaxPerformance();
        TestPerformance();
        std::printf("%s: %d checks, %d failures (perf mode)\n", g_failures ? "FAILED" : "PASS", g_checks, g_failures);
        return g_failures == 0 ? 0 : 1;
    }
    MeasureRelaxSeedStability();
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
    TestRelaxImprovesSpacing();
    TestRelaxedOnSphere();
    TestRelaxedHemispheresAndPoles();
    TestRelaxedBandRespected();
    TestRelaxStepsClamped();
    TestRelaxDeterministic();
    TestZeroStepsEqualsLegacySpiral();
    TestNoRingCollinearity();
    TestRelaxPerformance();
    TestPerformance();

    TestFixedModeUnchanged();
    TestShellsShareDirections();
    TestSamplingStatsUniqueDirections();
    TestShellRadiiExact();
    TestLogUniformCoverage();
    TestDeterministicAllModes();
    TestCameraInsideGeometryRefused();
    TestBadScaleLists();
    TestDefaultsBitIdenticalAfterRollPanFields();
    TestRollRotatesUpAboutForward();
    TestTargetPanGeometry();

    if (g_failures == 0) {
        std::printf("PASS: %d checks\n", g_checks);
        return 0;
    }
    std::fprintf(stderr, "FAILED: %d of %d checks\n", g_failures, g_checks);
    return 1;
}

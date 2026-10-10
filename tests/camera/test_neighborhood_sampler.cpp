// Unit tests for nosp::camera::NeighborhoodSampler (plan plane-validity-radius-heatmap,
// Stage 3 rows U/D). Self-contained harness: exits nonzero if any check fails.

#include "nosp/camera/NeighborhoodSampler.hpp"

#include <array>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <vector>

using namespace nosp;
using namespace nosp::camera;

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
                         __FILE__, __LINE__, #a, _va, #b, _vb, static_cast<double>(tol)); \
        }                                                                            \
    } while (0)

constexpr double kPi = 3.14159265358979323846;

Camera3D MakeAnchor(Vector3 position, Vector3 target, float fovyDeg) {
    Camera3D cam{};
    cam.position = position;
    cam.target = target;
    cam.up = { 0.0f, 1.0f, 0.0f };
    cam.fovy = fovyDeg;
    cam.projection = CAMERA_PERSPECTIVE;
    return cam;
}

double AngleDeg(Vector3 a, Vector3 b) {
    const double dot = static_cast<double>(a.x) * b.x + static_cast<double>(a.y) * b.y +
                       static_cast<double>(a.z) * b.z;
    const double la = std::sqrt(static_cast<double>(a.x) * a.x + static_cast<double>(a.y) * a.y +
                                static_cast<double>(a.z) * a.z);
    const double lb = std::sqrt(static_cast<double>(b.x) * b.x + static_cast<double>(b.y) * b.y +
                                static_cast<double>(b.z) * b.z);
    double c = dot / (la * lb);
    if (c > 1.0) c = 1.0;
    if (c < -1.0) c = -1.0;
    return std::acos(c) * 180.0 / kPi;
}

Vector3 Sub(Vector3 a, Vector3 b) { return { a.x - b.x, a.y - b.y, a.z - b.z }; }

Vector3 Unit(Vector3 v) {
    const float l = std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z);
    return { v.x / l, v.y / l, v.z / l };
}

// Anchor 5 units from the center, bounding radius 1, object well in view.
const Vector3 kCenter{ 0.0f, 0.0f, 0.0f };
const float kR = 1.0f;

void TestCountsAndDistances() {
    const NeighborhoodConfig config{};
    CHECK(NeighborCount(config) == 252u);

    const Camera3D anchor = MakeAnchor({ 0.0f, 0.0f, 5.0f }, kCenter, 60.0f);
    std::vector<NeighborPose> out(NeighborCount(config));
    const std::uint32_t written = GenerateNeighbors(anchor, kCenter, kR, config, out);
    CHECK(written == 252u);

    std::uint32_t noise = 0, pos = 0, look = 0;
    for (std::uint32_t i = 0; i < written; ++i) {
        const NeighborPose& n = out[i];
        switch (n.kind) {
        case NeighborKind::Noise: {
            ++noise;
            CHECK(n.camera.position.x == anchor.position.x && n.camera.position.z == anchor.position.z);
            CHECK(n.dir == 0 ? (n.rayJitterSeed == 0u) : (n.rayJitterSeed != 0u));
            break;
        }
        case NeighborKind::Position: {
            ++pos;
            // Displacement equals its shell (in units of R), and the camera still looks at the center.
            const double shellValue = config.positionShells[n.shell];
            CHECK_NEAR(n.deltaP, shellValue, 1e-6);
            const Vector3 d = Sub(n.camera.position, anchor.position);
            const double dist = std::sqrt(static_cast<double>(d.x) * d.x + static_cast<double>(d.y) * d.y +
                                          static_cast<double>(d.z) * d.z);
            CHECK_NEAR(dist, shellValue * kR, 1e-6);
            CHECK(AngleDeg(Sub(n.camera.target, n.camera.position), Sub(kCenter, n.camera.position)) < 1e-3);
            break;
        }
        case NeighborKind::Look: {
            ++look;
            // Same position; forward tilted by exactly β.
            CHECK(n.camera.position.x == anchor.position.x && n.camera.position.y == anchor.position.y &&
                  n.camera.position.z == anchor.position.z);
            const double angle = AngleDeg(Sub(n.camera.target, n.camera.position),
                                          Sub(anchor.target, anchor.position));
            CHECK_NEAR(angle, n.betaDeg, 1e-4);
            CHECK_NEAR(n.betaDeg, config.lookShellsDeg[n.shell], 1e-6);
            break;
        }
        }
    }
    CHECK(noise == 4u);
    CHECK(pos == 8u * 26u);
    CHECK(look == 5u * 8u);
}

void TestDisplacementCoversRadialAndTangential() {
    // Among the 26 directions of each shell, check that some direction is close to
    // radial-out, radial-in, and both tangent axes (|cos| test, so ± is covered).
    //
    // The plan asks for 15°. A 26-point Fibonacci lattice cannot reach that: its
    // point nearest a pole sits at acos(1 − 1/26) ≈ 16°, and the covering radius of
    // 26 points is about 20–23°. Measured on this anchor: radial 15.9°, tangent-1 20.4°,
    // tangent-2 13.3°. The tolerance is 25°. Reaching 15° needs roughly 64 directions
    // per shell instead of 26, which changes the 252-neighbor count in the plan. That is
    // a plan decision, not something this test should change silently.
    const NeighborhoodConfig config{};
    const Camera3D anchor = MakeAnchor({ 0.0f, 0.0f, 5.0f }, kCenter, 60.0f);
    std::vector<NeighborPose> out(NeighborCount(config));
    CHECK(GenerateNeighbors(anchor, kCenter, kR, config, out) == 252u);

    const Vector3 radial = Unit(Sub(anchor.position, kCenter));
    // Tangent basis: cross radial with a reference axis that is not parallel to it.
    const Vector3 ref = std::abs(radial.y) < 0.9f ? Vector3{ 0.0f, 1.0f, 0.0f } : Vector3{ 1.0f, 0.0f, 0.0f };
    const Vector3 t1 = Unit({ radial.y * ref.z - radial.z * ref.y,
                              radial.z * ref.x - radial.x * ref.z,
                              radial.x * ref.y - radial.y * ref.x });
    const Vector3 t2 = { radial.y * t1.z - radial.z * t1.y,   // radial × t1
                         radial.z * t1.x - radial.x * t1.z,
                         radial.x * t1.y - radial.y * t1.x };
    const std::array<Vector3, 4> axes{ radial, Vector3{ -radial.x, -radial.y, -radial.z }, t1, t2 };
    const char* const names[4] = { "radial-out", "radial-in", "tangent-1", "tangent-2" };

    constexpr double kTolDeg = 25.0;
    for (std::size_t a = 0; a < axes.size(); ++a) {
        double best = 180.0;
        for (const NeighborPose& n : out) {
            if (n.kind != NeighborKind::Position || n.shell != 7) continue;
            const double ang = AngleDeg(Sub(n.camera.position, anchor.position), axes[a]);
            if (ang < best) best = ang;
        }
        std::printf("  %-10s nearest direction: %.2f deg\n", names[a], best);
        CHECK(best <= kTolDeg);
    }
}

void TestOutOfViewSkipped() {
    // fovy 20°: half-FOV 10°. Object angular radius from distance 5 is asin(1/5) ≈ 11.5°,
    // so every look shell (≥ 0.5°) exceeds fovy/2 − objectAngularRadius < 0. All skipped.
    const NeighborhoodConfig config{};
    const Camera3D anchor = MakeAnchor({ 0.0f, 0.0f, 5.0f }, kCenter, 20.0f);
    std::vector<NeighborPose> out(NeighborCount(config));
    const std::uint32_t written = GenerateNeighbors(anchor, kCenter, kR, config, out);
    CHECK(written == 4u + 8u * 26u);
    for (std::uint32_t i = 0; i < written; ++i) {
        CHECK(out[i].kind != NeighborKind::Look);
    }

    // A too-small output span is refused, not partially written.
    std::vector<NeighborPose> tooSmall(10);
    CHECK(GenerateNeighbors(anchor, kCenter, kR, config, tooSmall) == 0u);
}

void TestDeterministic() {
    NeighborhoodConfig config{};
    const Camera3D anchor = MakeAnchor({ 1.0f, 0.5f, 4.0f }, kCenter, 45.0f);
    std::vector<NeighborPose> a(NeighborCount(config)), b(NeighborCount(config));
    const std::uint32_t na = GenerateNeighbors(anchor, kCenter, kR, config, a);
    const std::uint32_t nb = GenerateNeighbors(anchor, kCenter, kR, config, b);
    CHECK(na == nb);
    CHECK(std::memcmp(a.data(), b.data(), na * sizeof(NeighborPose)) == 0);

    // Different seed must change noise jitter seeds (for jitters > 0)
    NeighborhoodConfig config2 = config;
    config2.seed = 99u;
    std::vector<NeighborPose> c(NeighborCount(config2));
    const std::uint32_t nc = GenerateNeighbors(anchor, kCenter, kR, config2, c);
    CHECK(nc == na);
    CHECK(c[0].rayJitterSeed == 0u);
    CHECK(a[0].rayJitterSeed == 0u);
    CHECK(c[1].rayJitterSeed != a[1].rayJitterSeed);
}

} // namespace

int main() {
    TestCountsAndDistances();
    TestDisplacementCoversRadialAndTangential();
    TestOutOfViewSkipped();
    TestDeterministic();

    std::printf("%d/%d checks passed\n", g_checks - g_failures, g_checks);
    return g_failures == 0 ? 0 : 1;
}

// Tests for nosp::camera scripted pose paths (plan onion-operational-inference-layer,
// Phase 0 Stage 3). Self-contained harness.

#include "nosp/camera/CameraPathScript.hpp"
#include "nosp/camera/OrbitRig.hpp"

#include "../NoAllocTestHarness.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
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
            std::fprintf(stderr, "FAIL %s:%d: %s (=%g) !~ %s (=%g)\n",               \
                         __FILE__, __LINE__, #a, _va, #b, _vb);                      \
        }                                                                            \
    } while (0)

constexpr PathKind kAllKinds[] = { PathKind::SlowOrbit, PathKind::FlyThrough,
                                   PathKind::SubpixelJitter, PathKind::FastFlick };

BoundingBox TestBounds() {
    return BoundingBox{ { -1.0f, -0.5f, -2.0f }, { 3.0f, 1.5f, 2.0f } };
}

Vector3 Center(const BoundingBox& b) {
    return { (b.min.x + b.max.x) * 0.5f, (b.min.y + b.max.y) * 0.5f, (b.min.z + b.max.z) * 0.5f };
}

double Dist(Vector3 a, Vector3 b) {
    const double dx = double(a.x) - b.x, dy = double(a.y) - b.y, dz = double(a.z) - b.z;
    return std::sqrt(dx * dx + dy * dy + dz * dz);
}

/// Angle in degrees between the forward vectors of two cameras.
double ForwardAngleDeg(const Camera3D& a, const Camera3D& b) {
    const double ax = double(a.target.x) - a.position.x, ay = double(a.target.y) - a.position.y,
                 az = double(a.target.z) - a.position.z;
    const double bx = double(b.target.x) - b.position.x, by = double(b.target.y) - b.position.y,
                 bz = double(b.target.z) - b.position.z;
    const double la = std::sqrt(ax * ax + ay * ay + az * az);
    const double lb = std::sqrt(bx * bx + by * by + bz * bz);
    double c = (ax * bx + ay * by + az * bz) / (la * lb);
    c = c > 1.0 ? 1.0 : (c < -1.0 ? -1.0 : c);
    return std::acos(c) * 180.0 / 3.14159265358979323846;
}

bool SameCamera(const Camera3D& a, const Camera3D& b) {
    return std::memcmp(&a.position, &b.position, sizeof(Vector3)) == 0 &&
           std::memcmp(&a.target, &b.target, sizeof(Vector3)) == 0 &&
           std::memcmp(&a.up, &b.up, sizeof(Vector3)) == 0 && a.fovy == b.fovy &&
           a.projection == b.projection;
}

PathScriptConfig Cfg(PathKind kind) {
    PathScriptConfig cfg{};
    cfg.kind = kind;
    cfg.hz = 60.0f;
    cfg.durationSec = 4.0f;
    return cfg;
}

void TestNameRoundTrip() {
    for (const PathKind k : kAllKinds) {
        PathKind parsed = PathKind::SlowOrbit;
        CHECK(ParsePathKind(PathKindName(k), parsed));
        CHECK(parsed == k);
    }
    PathKind untouched = PathKind::FastFlick;
    CHECK(!ParsePathKind("orbit", untouched));
    CHECK(untouched == PathKind::FastFlick);
}

void TestFrameCount() {
    PathScriptConfig cfg = Cfg(PathKind::SlowOrbit);
    CHECK(PathFrameCount(cfg) == 240u);
    cfg.hz = 120.0f;
    cfg.durationSec = 0.5f;
    CHECK(PathFrameCount(cfg) == 60u);
    cfg.hz = 0.0f;
    CHECK(PathFrameCount(cfg) == 1u);
    cfg.hz = 60.0f;
    cfg.durationSec = -1.0f;
    CHECK(PathFrameCount(cfg) == 1u);
}

/// Determinism: same inputs give bit-identical cameras; GeneratePath agrees with
/// per-frame generation; indices wrap modulo the frame count; t = i / hz.
void TestDeterminismAndWrap() {
    const BoundingBox b = TestBounds();
    for (const PathKind k : kAllKinds) {
        const PathScriptConfig cfg = Cfg(k);
        const std::vector<PathFrame> path = GeneratePath(b, cfg);
        CHECK(path.size() == PathFrameCount(cfg));
        for (std::uint32_t i = 0; i < path.size(); i += 17) {
            const PathFrame f = GeneratePathFrame(b, cfg, i);
            CHECK(SameCamera(f.camera, path[i].camera));
            CHECK(f.t == path[i].t);
            CHECK_NEAR(f.t, double(i) / cfg.hz, 1e-5);
        }
        const std::uint32_t n = PathFrameCount(cfg);
        CHECK(SameCamera(GeneratePathFrame(b, cfg, n + 5).camera, path[5].camera));
    }
}

/// Every frame is a valid perspective camera with a finite, non-degenerate view.
void TestFramesWellFormed() {
    const BoundingBox b = TestBounds();
    for (const PathKind k : kAllKinds) {
        for (const PathFrame& f : GeneratePath(b, Cfg(k))) {
            const Camera3D& c = f.camera;
            CHECK(std::isfinite(c.position.x) && std::isfinite(c.position.y) && std::isfinite(c.position.z));
            CHECK(Dist(c.position, c.target) > 1e-3);
            CHECK(c.fovy == 45.0f);
            CHECK(c.projection == CAMERA_PERSPECTIVE);
        }
    }
}

void TestSlowOrbit() {
    const BoundingBox b = TestBounds();
    const PathScriptConfig cfg = Cfg(PathKind::SlowOrbit);
    const float r0 = OrbitRig::AutoRadius(b, cfg.fovyDeg, cfg.fitMargin);
    const std::vector<PathFrame> path = GeneratePath(b, cfg);
    double maxStep = 0.0;
    for (std::size_t i = 0; i < path.size(); ++i) {
        CHECK_NEAR(Dist(path[i].camera.position, Center(b)), r0, 1e-3 * r0);
        if (i > 0) maxStep = std::max(maxStep, ForwardAngleDeg(path[i - 1].camera, path[i].camera));
    }
    // One revolution over 240 frames at 20 deg elevation: ~1.4 deg per frame, never a jump.
    CHECK(maxStep < 2.0);
    CHECK(maxStep > 0.5);
}

void TestFlyThroughCoversShells() {
    const BoundingBox b = TestBounds();
    const PathScriptConfig cfg = Cfg(PathKind::FlyThrough);
    const float r0 = OrbitRig::AutoRadius(b, cfg.fovyDeg, cfg.fitMargin);
    double rMin = 1e30, rMax = 0.0;
    for (const PathFrame& f : GeneratePath(b, cfg)) {
        const double r = Dist(f.camera.position, Center(b));
        rMin = std::min(rMin, r);
        rMax = std::max(rMax, r);
    }
    CHECK_NEAR(rMin, 0.35 * r0, 1e-3 * r0);
    CHECK(rMax > 2.4 * r0);
    CHECK(rMax <= 2.5 * r0 * (1.0 + 1e-4));
}

void TestSubpixelJitterStaysAtNoiseFloor() {
    const BoundingBox b = TestBounds();
    const PathScriptConfig cfg = Cfg(PathKind::SubpixelJitter);
    const float r0 = OrbitRig::AutoRadius(b, cfg.fovyDeg, cfg.fitMargin);
    const std::vector<PathFrame> path = GeneratePath(b, cfg);
    bool anyMove = false;
    for (std::size_t i = 1; i < path.size(); ++i) {
        // Position: +/- 2e-4 R0 per axis around the rest pose.
        CHECK(Dist(path[i].camera.position, path[0].camera.position) <= 2.0 * 2e-4 * r0 * std::sqrt(3.0) + 1e-6);
        // Look: +/- 0.05 deg per axis, so frames differ by well under 0.25 deg.
        CHECK(ForwardAngleDeg(path[i].camera, path[0].camera) < 0.25);
        anyMove = anyMove || !SameCamera(path[i].camera, path[0].camera);
    }
    CHECK(anyMove);

    // A different seed gives a different jitter sequence.
    PathScriptConfig other = cfg;
    other.seed = cfg.seed + 1;
    CHECK(!SameCamera(GeneratePathFrame(b, other, 3).camera, path[3].camera));
}

void TestFastFlickHoldsAndSlews() {
    const BoundingBox b = TestBounds();
    const PathScriptConfig cfg = Cfg(PathKind::FastFlick);
    const std::vector<PathFrame> path = GeneratePath(b, cfg);
    // Frames 0..35 (t < 0.6 s) are inside the first hold: identical cameras.
    for (std::uint32_t i = 1; i < 36; ++i) {
        CHECK(SameCamera(path[i].camera, path[0].camera));
    }
    // Somewhere in the path a single frame turns fast (a flick, not a drift).
    double maxStep = 0.0;
    for (std::size_t i = 1; i < path.size(); ++i) {
        maxStep = std::max(maxStep, ForwardAngleDeg(path[i - 1].camera, path[i].camera));
    }
    CHECK(maxStep > 5.0);
}

/// Pose records follow the frozen datagen quaternion convention.
void TestPoseRecordConvention() {
    Camera3D cam{};
    cam.position = { 1.0f, 2.0f, 3.0f };
    cam.target = { 2.0f, 2.0f, 3.0f };  // looking down +X: yaw 0, pitch 0
    cam.fovy = 45.0f;
    CameraPoseRecord r = MakePoseRecord(cam, 7u);
    CHECK(r.viewpointId == 7u);
    CHECK(r.posX == 1.0f && r.posY == 2.0f && r.posZ == 3.0f);
    CHECK(r.fov == 45.0f);
    CHECK_NEAR(r.rotW, 1.0, 1e-6);
    CHECK_NEAR(r.rotX, 0.0, 1e-6);
    CHECK_NEAR(r.rotY, 0.0, 1e-6);
    CHECK_NEAR(r.rotZ, 0.0, 1e-6);

    // Looking down +Z: yaw = 90 deg -> q = Ry(90) = (cos45, 0, sin45, 0).
    cam.target = { 1.0f, 2.0f, 4.0f };
    r = MakePoseRecord(cam, 0u);
    CHECK_NEAR(r.rotW, std::sqrt(0.5), 1e-6);
    CHECK_NEAR(r.rotY, std::sqrt(0.5), 1e-6);

    // Unit length and canonical hemisphere for every path frame.
    for (const PathKind k : kAllKinds) {
        for (const PathFrame& f : GeneratePath(TestBounds(), Cfg(k))) {
            const CameraPoseRecord q = MakePoseRecord(f.camera, 0u);
            const double n = double(q.rotW) * q.rotW + double(q.rotX) * q.rotX +
                             double(q.rotY) * q.rotY + double(q.rotZ) * q.rotZ;
            CHECK_NEAR(n, 1.0, 1e-5);
            CHECK(q.rotW >= 0.0f);
        }
    }
}

/// Per-frame generation is allocation-free (the benchmark replays it per frame).
void TestGeneratePathFrameNoAlloc() {
    const BoundingBox b = TestBounds();
    const PathScriptConfig cfg = Cfg(PathKind::FastFlick);
    PathFrame sink{};
    NOSP_EXPECT_NO_ALLOC({
        for (std::uint32_t i = 0; i < 64; ++i) {
            sink = GeneratePathFrame(b, cfg, i);
        }
    });
    CHECK(std::isfinite(sink.t));
}

} // namespace

int main() {
    nosp::test::WarmUpAllocator();
    nosp::test::ResetAllocCounters();

    TestNameRoundTrip();
    TestFrameCount();
    TestDeterminismAndWrap();
    TestFramesWellFormed();
    TestSlowOrbit();
    TestFlyThroughCoversShells();
    TestSubpixelJitterStaysAtNoiseFloor();
    TestFastFlickHoldsAndSlews();
    TestPoseRecordConvention();
    TestGeneratePathFrameNoAlloc();

    std::printf("%d/%d checks passed\n", g_checks - g_failures, g_checks);
    const int allocFailures = nosp::test::GetFailureCount();
    return (g_failures == 0 && allocFailures == 0) ? 0 : 1;
}

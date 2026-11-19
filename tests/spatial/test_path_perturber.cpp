// path_perturber (plan_path_segment_swap_scheduler.md Stage 1 Item 6, D5).
//
//   seeded_and_bounded  same seed -> bit-identical runs, another seed differs; lateral
//                       offset <= 0.25 R from the nominal polyline; look jitter <= 8 deg
//                       (checked with lateralMax = 0, where the bound is exact); frame
//                       count in [(F-1)/2, 2(F-1)] + 1
//   speed_range         no offset or jitter: poses on the polyline, step lengths match
//                       speeds in [0.5, 2] nominal frames, last pose is the last nominal
//   heldout_disjoint    HalfFramePath shares no position with nominal or training runs;
//                       held-out seeds share no position with training runs
//   half_frame_midpoint position = 0.5 (p_f + p_{f+1}), index = f, unit up
//   edge_cases          empty -> empty, one pose -> one pose, HalfFramePath < 2 -> empty
//   camera_rebuilt      Camera3D mirrors position/target, fovy copied, radius = |p - t|

#include "nosp/spatial/PathPerturber.hpp"

#include "nosp/camera/OrbitRig.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <set>
#include <span>
#include <vector>

using namespace nosp::spatial;
using nosp::camera::OrbitPose;

namespace pptest {

inline int g_checks = 0;
inline int g_failures = 0;

#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++pptest::g_checks;                                                          \
        if (!(cond)) {                                                               \
            ++pptest::g_failures;                                                    \
            std::fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);     \
        }                                                                            \
    } while (0)

inline int Finish(const char* suite) {
    std::printf("%s: %d checks, %d failures\n", suite, g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}

constexpr double kPi = 3.14159265358979323846;
constexpr double kRadToDeg = 180.0 / kPi;
constexpr double kDegToRad = kPi / 180.0;

constexpr int kFrames = 360;        ///< Nominal frames on the circle (1 degree apart)
constexpr float kPathRadius = 3.0f; ///< Circle radius around the origin
constexpr float kMeshRadius = 0.5f; ///< R in the 0.25 R offset bound
constexpr float kFovy = 45.0f;

struct D3 {
    double x, y, z;
};

D3 V(const Vector3& v) { return { double(v.x), double(v.y), double(v.z) }; }
D3 Sub(D3 a, D3 b) { return { a.x - b.x, a.y - b.y, a.z - b.z }; }
double Dot(D3 a, D3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
double Norm(D3 a) { return std::sqrt(Dot(a, a)); }

/// Angle between two directions in degrees (0 when either is zero).
double AngleDeg(D3 a, D3 b) {
    const double denom = Norm(a) * Norm(b);
    if (!(denom > 0.0)) return 0.0;
    const double c = std::clamp(Dot(a, b) / denom, -1.0, 1.0);
    return std::acos(c) * kRadToDeg;
}

/// Distance from p to the nominal polyline (consecutive frames, open).
double DistToPolyline(const Vector3& p, const std::vector<OrbitPose>& path) {
    const D3 pp = V(p);
    double best = 1e300;
    for (std::size_t i = 0; i + 1 < path.size(); ++i) {
        const D3 a = V(path[i].position);
        const D3 ab = Sub(V(path[i + 1].position), a);
        const D3 ap = Sub(pp, a);
        const double len2 = Dot(ab, ab);
        const double t = len2 > 0.0 ? std::clamp(Dot(ap, ab) / len2, 0.0, 1.0) : 0.0;
        const D3 q = { a.x + ab.x * t, a.y + ab.y * t, a.z + ab.z * t };
        const double d = Norm(Sub(pp, q));
        if (d < best) best = d;
    }
    return best;
}

bool SameBits(const Vector3& a, const Vector3& b) { return std::memcmp(&a, &b, sizeof(Vector3)) == 0; }

/// Bitwise equality of two runs (index, position, target, up, fovy).
bool SameRun(const std::vector<OrbitPose>& a, const std::vector<OrbitPose>& b) {
    if (a.size() != b.size()) return false;
    for (std::size_t i = 0; i < a.size(); ++i) {
        if (a[i].index != b[i].index || !SameBits(a[i].position, b[i].position) ||
            !SameBits(a[i].target, b[i].target) || !SameBits(a[i].up, b[i].up) ||
            std::memcmp(&a[i].camera.fovy, &b[i].camera.fovy, sizeof(float)) != 0) {
            return false;
        }
    }
    return true;
}

/// Exact bit pattern of a position, used as a set key.
using Key = std::array<std::uint32_t, 3>;

Key PosKey(const Vector3& v) {
    static_assert(sizeof(float) == sizeof(std::uint32_t), "float must be 32 bits");
    Key k{};
    std::memcpy(&k[0], &v.x, sizeof(float));
    std::memcpy(&k[1], &v.y, sizeof(float));
    std::memcpy(&k[2], &v.z, sizeof(float));
    return k;
}

/// Nominal path: frames on a circle of radius kPathRadius in the XZ plane, looking at the origin.
std::vector<OrbitPose> CirclePath() {
    std::vector<OrbitPose> path;
    for (int i = 0; i < kFrames; ++i) {
        const double a = 2.0 * kPi * double(i) / double(kFrames);
        OrbitPose p{};
        p.index = i;
        p.position = Vector3{ float(kPathRadius * std::cos(a)), 0.0f, float(kPathRadius * std::sin(a)) };
        p.target = Vector3{ 0.0f, 0.0f, 0.0f };
        p.up = Vector3{ 0.0f, 1.0f, 0.0f };
        p.azimuthDeg = float(i);
        p.elevationDeg = 0.0f;
        p.radius = kPathRadius;
        p.camera.position = p.position;
        p.camera.target = p.target;
        p.camera.up = p.up;
        p.camera.fovy = kFovy;
        p.camera.projection = CAMERA_PERSPECTIVE;
        path.push_back(p);
    }
    return path;
}

void SeededAndBounded(const std::vector<OrbitPose>& nominal) {
    const std::span<const OrbitPose> nom(nominal);
    const PerturbConfig cfg{};
    const auto a = PerturbPath(nom, kMeshRadius, cfg, 7);
    const auto b = PerturbPath(nom, kMeshRadius, cfg, 7);
    const auto c = PerturbPath(nom, kMeshRadius, cfg, 8);
    CHECK(!a.empty());
    CHECK(SameRun(a, b));
    CHECK(!SameRun(a, c));

    // Lateral offset: the position is at most |offset| <= 0.25 R from the
    // nominal polyline (the nominal position on the polyline is exact).
    double worstLat = 0.0;
    for (const auto& p : a) {
        const double d = DistToPolyline(p.position, nominal);
        if (d > worstLat) worstLat = d;
    }
    CHECK(worstLat <= 0.25 * double(kMeshRadius) + 1e-5);
    CHECK(worstLat > 1e-3); // the offset is actually applied

    // Look jitter, lateral offset disabled: every nominal target is the origin, so the
    // nominal direction at a pose is exactly normalize(origin - position) and the
    // angle to the perturbed direction is exactly the jitter angle.
    PerturbConfig jitterOnly = cfg;
    jitterOnly.lateralMax = 0.0f;
    const auto j = PerturbPath(nom, kMeshRadius, jitterOnly, 7);
    double worstAng = 0.0;
    for (const auto& p : j) {
        const D3 pos = V(p.position);
        const double ang = AngleDeg(Sub(V(p.target), pos), Sub(V(nominal[0].target), pos));
        if (ang > worstAng) worstAng = ang;
    }
    CHECK(worstAng <= double(cfg.lookJitterDeg) + 1e-3);
    CHECK(worstAng > 0.1); // the jitter is actually applied

    // Frame count: K output steps with speeds in [0.5, 2] cover M = F-1 nominal frames,
    // so K in [M/2, 2M] and the count is K + 1.
    const double m = double(kFrames - 1);
    CHECK(double(a.size()) >= 0.5 * m);
    CHECK(double(a.size()) <= 2.0 * m + 1.0);
}

void SpeedRange(const std::vector<OrbitPose>& nominal) {
    const std::span<const OrbitPose> nom(nominal);
    PerturbConfig cfg{};
    cfg.lateralMax = 0.0f;
    cfg.lookJitterDeg = 0.0f;
    const auto run = PerturbPath(nom, kMeshRadius, cfg, 3);
    CHECK(run.size() >= 3);

    double worstDist = 0.0;
    for (const auto& p : run) {
        const double d = DistToPolyline(p.position, nominal);
        if (d > worstDist) worstDist = d;
    }
    CHECK(worstDist <= 1e-4);
    CHECK(SameBits(run.back().position, nominal.back().position));
    CHECK(SameBits(run.back().target, nominal.back().target));

    // One nominal frame is 1 degree of arc on the circle, so a step of s frames is a
    // chord of 2 R sin(s deg / 2). Steps between non-terminal poses use speeds in
    // [0.5, 2]; the terminal step is partial and excluded.
    const double lo = 2.0 * double(kPathRadius) * std::sin(0.5 * 0.5 * kDegToRad);
    const double hi = 2.0 * double(kPathRadius) * std::sin(2.0 * 0.5 * kDegToRad);
    double minStep = 1e300;
    double maxStep = 0.0;
    for (std::size_t i = 0; i + 2 < run.size(); ++i) {
        const double step = Norm(Sub(V(run[i + 1].position), V(run[i].position)));
        if (step < minStep) minStep = step;
        if (step > maxStep) maxStep = step;
    }
    // Tolerance covers the polygon sagitta across frame vertices (about 1e-4 here).
    CHECK(minStep >= lo - 1e-3);
    CHECK(maxStep <= hi + 1e-3);
    CHECK(maxStep - minStep > 1e-3); // speed varies across blocks
}

void HeldoutDisjoint(const std::vector<OrbitPose>& nominal) {
    const std::span<const OrbitPose> nom(nominal);
    const PerturbConfig cfg{};
    const auto half = HalfFramePath(nom);
    CHECK(half.size() == nominal.size() - 1);

    std::set<Key> nominalKeys;
    std::set<Key> halfKeys;
    std::set<Key> trainKeys;
    std::set<Key> heldKeys;
    for (const auto& p : nominal) nominalKeys.insert(PosKey(p.position));
    for (const auto& p : half) halfKeys.insert(PosKey(p.position));
    CHECK(halfKeys.size() == half.size());

    // Every pose of every run is compared, the terminal one included (it is
    // perturbed too). Seed bases are the nosp_swap_scheduler label ones: training
    // 0.., validation 10000.., held-out test 20000...
    for (std::uint64_t seed = 0; seed <= 15; ++seed) {
        const auto run = PerturbPath(nom, kMeshRadius, cfg, seed);
        for (const auto& p : run) trainKeys.insert(PosKey(p.position));
    }
    std::size_t runInNominal = 0;
    for (std::uint64_t base : { std::uint64_t(10000), std::uint64_t(20000) }) {
        for (std::uint64_t seed = base; seed < base + 32; ++seed) {
            const auto run = PerturbPath(nom, kMeshRadius, cfg, seed);
            for (const auto& p : run) {
                heldKeys.insert(PosKey(p.position));
                runInNominal += nominalKeys.count(PosKey(p.position));
            }
        }
    }
    CHECK(runInNominal == 0);

    std::size_t halfInNominal = 0;
    std::size_t halfInTrain = 0;
    std::size_t halfInHeld = 0;
    std::size_t heldInTrain = 0;
    for (const Key& k : halfKeys) {
        halfInNominal += nominalKeys.count(k);
        halfInTrain += trainKeys.count(k);
        halfInHeld += heldKeys.count(k);
    }
    for (const Key& k : heldKeys) heldInTrain += trainKeys.count(k);
    CHECK(halfInNominal == 0);
    CHECK(halfInTrain == 0);
    CHECK(halfInHeld == 0);
    CHECK(heldInTrain == 0);
}

void HalfFrameMidpoint(const std::vector<OrbitPose>& nominal) {
    const auto half = HalfFramePath(std::span<const OrbitPose>(nominal));
    CHECK(half.size() == nominal.size() - 1);

    double worstPos = 0.0;
    double worstUp = 0.0;
    bool indexOk = true;
    bool fovyOk = true;
    for (std::size_t f = 0; f < half.size(); ++f) {
        const D3 a = V(nominal[f].position);
        const D3 b = V(nominal[f + 1].position);
        const D3 mid = { 0.5 * (a.x + b.x), 0.5 * (a.y + b.y), 0.5 * (a.z + b.z) };
        const D3 got = V(half[f].position);
        const double err = Norm(Sub(got, mid));
        if (err > worstPos) worstPos = err;
        const double upLen = Norm(V(half[f].up));
        if (std::abs(upLen - 1.0) > worstUp) worstUp = std::abs(upLen - 1.0);
        if (half[f].index != int(f)) indexOk = false;
        if (half[f].camera.fovy != nominal[f].camera.fovy) fovyOk = false;
    }
    CHECK(worstPos <= 1e-6);
    CHECK(worstUp <= 1e-5);
    CHECK(indexOk);
    CHECK(fovyOk);
}

void EdgeCases(const std::vector<OrbitPose>& nominal) {
    const PerturbConfig cfg{};
    const std::vector<OrbitPose> empty;
    const std::span<const OrbitPose> emptySpan(empty);
    CHECK(PerturbPath(emptySpan, kMeshRadius, cfg, 1).empty());
    CHECK(HalfFramePath(emptySpan).empty());

    const std::vector<OrbitPose> one(nominal.begin(), nominal.begin() + 1);
    const std::span<const OrbitPose> oneSpan(one);
    const auto perturbed = PerturbPath(oneSpan, kMeshRadius, cfg, 1);
    CHECK(perturbed.size() == 1);
    if (perturbed.size() == 1) {
        CHECK(SameBits(perturbed[0].position, one[0].position));
        CHECK(SameBits(perturbed[0].target, one[0].target));
    }
    CHECK(HalfFramePath(oneSpan).empty());
}

/// True when the pose's camera mirrors its position, target and radius, and copies fovy.
bool CameraMatches(const OrbitPose& p) {
    const double radiusErr = std::abs(double(p.radius) - Norm(Sub(V(p.position), V(p.target))));
    return SameBits(p.camera.position, p.position) && SameBits(p.camera.target, p.target) &&
           p.camera.fovy == kFovy && p.camera.projection == CAMERA_PERSPECTIVE && radiusErr <= 1e-5;
}

void CameraRebuilt(const std::vector<OrbitPose>& nominal) {
    const std::span<const OrbitPose> nom(nominal);
    const PerturbConfig cfg{};
    const auto run = PerturbPath(nom, kMeshRadius, cfg, 5);
    const auto half = HalfFramePath(nom);

    bool runOk = !run.empty();
    for (const auto& p : run) runOk = runOk && CameraMatches(p);
    bool halfOk = !half.empty();
    for (const auto& p : half) halfOk = halfOk && CameraMatches(p);
    CHECK(runOk);
    CHECK(halfOk);
}

/// nominalFrameU: one value per output pose, starting at 0, non-decreasing,
/// ending at F - 1; with no lateral offset and no jitter the pose sits on the
/// nominal path at that u; the poses equal the call without the out-parameter.
void NominalFrameU(const std::vector<OrbitPose>& nominal) {
    PerturbConfig cfg;
    cfg.lateralMax = 0.0f;
    cfg.lookJitterDeg = 0.0f;
    std::vector<float> u;
    const auto run = PerturbPath(nominal, 1.0f, cfg, 77, &u);
    const auto plain = PerturbPath(nominal, 1.0f, cfg, 77);
    CHECK(u.size() == run.size());
    CHECK(run.size() == plain.size());
    if (u.empty() || run.size() != plain.size()) return;
    CHECK(u.front() == 0.0f);
    CHECK(u.back() == float(nominal.size() - 1));
    bool monotone = true;
    bool same = true;
    bool onPath = true;
    for (std::size_t i = 0; i < u.size(); ++i) {
        if (i > 0 && u[i] < u[i - 1]) monotone = false;
        same = same && run[i].position.x == plain[i].position.x && run[i].position.z == plain[i].position.z;
        const std::size_t f = std::min<std::size_t>(std::size_t(u[i]), nominal.size() - 2);
        const float t = u[i] - float(f);
        const float ex = nominal[f].position.x + (nominal[f + 1].position.x - nominal[f].position.x) * t;
        const float ez = nominal[f].position.z + (nominal[f + 1].position.z - nominal[f].position.z) * t;
        onPath = onPath && std::fabs(run[i].position.x - ex) < 1e-3f && std::fabs(run[i].position.z - ez) < 1e-3f;
    }
    CHECK(monotone);
    CHECK(same);
    CHECK(onPath);
}

} // namespace pptest

int main() {
    using namespace pptest;
    const std::vector<OrbitPose> nominal = CirclePath();
    CHECK(nominal.size() == static_cast<std::size_t>(kFrames));

    SeededAndBounded(nominal);
    SpeedRange(nominal);
    HeldoutDisjoint(nominal);
    HalfFrameMidpoint(nominal);
    EdgeCases(nominal);
    CameraRebuilt(nominal);
    NominalFrameU(nominal);

    return Finish("path_perturber");
}

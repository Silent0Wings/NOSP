#include "nosp/spatial/PathPerturber.hpp"

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <random>
#include <span>
#include <vector>

namespace nosp::spatial {

namespace {

constexpr double kPi = 3.14159265358979323846;
constexpr double kRadToDeg = 180.0 / kPi;
constexpr double kDegToRad = kPi / 180.0;
/// Floor on the speed multiplier, so a degenerate config cannot stall a run.
constexpr double kMinSpeed = 1e-3;
/// Vector lengths at or below this are treated as degenerate directions.
constexpr double kDegenerateLen = 1e-9;

struct DVec3 {
    double x, y, z;
};

inline DVec3 ToD(const Vector3& v) { return { double(v.x), double(v.y), double(v.z) }; }

inline Vector3 ToF(const DVec3& v) { return Vector3{ float(v.x), float(v.y), float(v.z) }; }

inline DVec3 Add(DVec3 a, DVec3 b) { return { a.x + b.x, a.y + b.y, a.z + b.z }; }

inline DVec3 Sub(DVec3 a, DVec3 b) { return { a.x - b.x, a.y - b.y, a.z - b.z }; }

inline DVec3 Scale(DVec3 a, double s) { return { a.x * s, a.y * s, a.z * s }; }

inline DVec3 Lerp(DVec3 a, DVec3 b, double t) { return Add(a, Scale(Sub(b, a), t)); }

inline double Dot(DVec3 a, DVec3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }

inline DVec3 Cross(DVec3 a, DVec3 b) {
    return { a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x };
}

inline double Length(DVec3 a) { return std::sqrt(Dot(a, a)); }

/// Unit vector of v, or `fallback` (already unit) when v is degenerate.
inline DVec3 Normalize(DVec3 v, DVec3 fallback) {
    const double len = Length(v);
    return len > kDegenerateLen ? Scale(v, 1.0 / len) : fallback;
}

/// Raw 64-bit draw -> [0, 1). Explicit mapping instead of std::uniform_real_distribution,
/// whose output differs between standard libraries (plan D5).
inline double UnitFromBits(std::uint64_t bits) { return double(bits >> 11) * 0x1.0p-53; }

/// Raw 64-bit draw -> [-1, 1).
inline double SignedFromBits(std::uint64_t bits) { return 2.0 * UnitFromBits(bits) - 1.0; }

inline double SafeNonNegative(double x) { return (std::isfinite(x) && x > 0.0) ? x : 0.0; }

/// Block of nominal time u: `blocks` equal ranges of nominal frame index.
inline std::size_t BlockOf(double u, double blockLen, std::size_t blocks) {
    return std::min(blocks - 1, std::size_t(u / blockLen));
}

/// Smoothstep interpolation of one control value per block knot (knot k sits at
/// nominal time k * blockLen). Continuous in u and flat at every knot.
inline double SmoothKnots(const std::vector<double>& knots, double u, double blockLen, std::size_t blocks) {
    const std::size_t b = BlockOf(u, blockLen, blocks);
    const double s = std::clamp(u / blockLen - double(b), 0.0, 1.0);
    const double w = s * s * (3.0 - 2.0 * s);
    return knots[b] + (knots[b + 1] - knots[b]) * w;
}

/// Nominal pose at continuous time u in [0, F-1): positions and targets lerp,
/// up normalized-lerp, `frame` = lower nominal frame of the segment holding u.
struct Sample {
    DVec3 position;
    DVec3 target;
    DVec3 up;
    std::size_t frame;
};

Sample InterpolateNominal(std::span<const camera::OrbitPose> nominal, double u) {
    const std::size_t f = std::min(nominal.size() - 2, std::size_t(u));
    const double a = u - double(f);
    const camera::OrbitPose& p0 = nominal[f];
    const camera::OrbitPose& p1 = nominal[f + 1];
    const DVec3 up0 = Normalize(ToD(p0.up), DVec3{ 0.0, 1.0, 0.0 });
    const DVec3 up1 = Normalize(ToD(p1.up), up0);

    Sample s{};
    s.position = Lerp(ToD(p0.position), ToD(p1.position), a);
    s.target = Lerp(ToD(p0.target), ToD(p1.target), a);
    s.up = Normalize(Lerp(up0, up1, a), up0);
    s.frame = f;
    return s;
}

/// Rodrigues rotation of v about the unit axis k by theta radians.
DVec3 RotateAbout(DVec3 v, DVec3 k, double theta) {
    const double c = std::cos(theta);
    const double s = std::sin(theta);
    const DVec3 kxv = Cross(k, v);
    const double kv = Dot(k, v) * (1.0 - c);
    return { v.x * c + kxv.x * s + k.x * kv,
             v.y * c + kxv.y * s + k.y * kv,
             v.z * c + kxv.z * s + k.z * kv };
}

/// Output pose with the OrbitRig metadata recomputed from (position - target):
/// Y-up convention as in OrbitRig::SphericalToCartesian (az = atan2(z, x) in
/// [0, 2pi), el = asin(y / r)). The Camera3D is rebuilt from position, target and
/// up, with fovy and projection copied from `source`.
camera::OrbitPose MakePose(int index, const Vector3& position, const Vector3& target, const Vector3& up,
                           const Camera3D& source) {
    const DVec3 offset = Sub(ToD(position), ToD(target));
    const double r = Length(offset);
    double az = std::atan2(offset.z, offset.x);
    if (az < 0.0) az += 2.0 * kPi;
    const double el = r > 0.0 ? std::asin(std::clamp(offset.y / r, -1.0, 1.0)) : 0.0;

    camera::OrbitPose pose{};
    pose.index = index;
    pose.position = position;
    pose.target = target;
    pose.up = up;
    pose.azimuthDeg = float(az * kRadToDeg);
    pose.elevationDeg = float(el * kRadToDeg);
    pose.radius = float(r);

    Camera3D cam{};
    cam.position = position;
    cam.target = target;
    cam.up = up;
    cam.fovy = source.fovy;
    cam.projection = source.projection;
    pose.camera = cam;
    return pose;
}

} // namespace

std::vector<camera::OrbitPose> PerturbPath(std::span<const camera::OrbitPose> nominal, float meshRadius,
                                           const PerturbConfig& cfg, std::uint64_t seed,
                                           std::vector<float>* nominalFrameU) {
    std::vector<camera::OrbitPose> out;
    if (nominalFrameU) nominalFrameU->clear();
    if (nominal.empty()) return out;
    if (nominal.size() == 1) {
        const camera::OrbitPose& only = nominal[0];
        out.push_back(MakePose(0, only.position, only.target, only.up, only.camera));
        if (nominalFrameU) nominalFrameU->push_back(0.0f);
        return out;
    }

    const double last = double(nominal.size() - 1);
    const std::size_t blocks = std::max<std::size_t>(1, cfg.speedBlocks);
    const double blockLen = last / double(blocks);

    // Fixed draw order for determinism: speed per block, then lateral (x, y)
    // per knot, then look jitter per knot.
    std::mt19937_64 rng(seed);
    std::vector<double> speed(blocks);
    std::vector<double> latX(blocks + 1);
    std::vector<double> latY(blocks + 1);
    std::vector<double> jitter(blocks + 1);
    for (std::size_t b = 0; b < blocks; ++b) {
        speed[b] = double(cfg.speedMin) +
                   (double(cfg.speedMax) - double(cfg.speedMin)) * UnitFromBits(rng());
    }
    for (std::size_t k = 0; k <= blocks; ++k) {
        latX[k] = SignedFromBits(rng());
        latY[k] = SignedFromBits(rng());
    }
    for (std::size_t k = 0; k <= blocks; ++k) {
        jitter[k] = SignedFromBits(rng());
    }

    const double lateralBound = SafeNonNegative(double(meshRadius) * double(cfg.lateralMax));
    const double jitterBound = SafeNonNegative(double(cfg.lookJitterDeg) * kDegToRad);

    // One perturbed pose at nominal time u; index is the output frame.
    auto perturbAt = [&](double u, int index) {
        const Sample s = InterpolateNominal(nominal, u);
        const DVec3 view = Sub(s.target, s.position);
        const DVec3 dir = Normalize(view, DVec3{ 0.0, 0.0, -1.0 });

        // Orthonormal frame perpendicular to the view direction: e1 = dir x up,
        // e2 = dir x e1. Falls back to a fixed axis when up is parallel to dir.
        DVec3 e1 = Cross(dir, s.up);
        if (!(Length(e1) > kDegenerateLen)) e1 = Cross(dir, DVec3{ 1.0, 0.0, 0.0 });
        if (!(Length(e1) > kDegenerateLen)) e1 = Cross(dir, DVec3{ 0.0, 0.0, 1.0 });
        e1 = Normalize(e1, DVec3{ 1.0, 0.0, 0.0 });
        const DVec3 e2 = Cross(dir, e1);

        // Smooth lateral offset; the 2-D magnitude is clamped to the bound.
        double ox = SmoothKnots(latX, u, blockLen, blocks) * lateralBound;
        double oy = SmoothKnots(latY, u, blockLen, blocks) * lateralBound;
        const double mag = std::sqrt(ox * ox + oy * oy);
        if (mag > lateralBound) {
            const double k = lateralBound / mag;
            ox *= k;
            oy *= k;
        }
        const DVec3 position = Add(s.position, Add(Scale(e1, ox), Scale(e2, oy)));

        // Smooth look jitter: rotate the view vector about e1 (perpendicular to
        // the view direction), so the angle to the nominal direction equals theta.
        const double theta = std::clamp(SmoothKnots(jitter, u, blockLen, blocks) * jitterBound,
                                        -jitterBound, jitterBound);
        const DVec3 target = Add(position, RotateAbout(view, e1, theta));

        return MakePose(index, ToF(position), ToF(target), ToF(s.up), nominal[s.frame].camera);
    };

    double u = 0.0;
    while (u < last) {
        const double s = speed[BlockOf(u, blockLen, blocks)];
        out.push_back(perturbAt(u, int(out.size())));
        if (nominalFrameU) nominalFrameU->push_back(float(u));
        u += (s >= kMinSpeed) ? s : kMinSpeed;
    }

    // The run always ends at the last nominal frame's place on the path, perturbed
    // like every other frame, so a held-out run shares no pose with the nominal
    // path or a training run (plan rule 6; audit finding 6).
    out.push_back(perturbAt(last, int(out.size())));
    if (nominalFrameU) nominalFrameU->push_back(float(last));
    return out;
}

std::vector<camera::OrbitPose> HalfFramePath(std::span<const camera::OrbitPose> nominal) {
    std::vector<camera::OrbitPose> out;
    if (nominal.size() < 2) return out;
    out.reserve(nominal.size() - 1);
    for (std::size_t f = 0; f + 1 < nominal.size(); ++f) {
        const Sample m = InterpolateNominal(nominal, double(f) + 0.5);
        out.push_back(MakePose(int(f), ToF(m.position), ToF(m.target), ToF(m.up), nominal[f].camera));
    }
    return out;
}

} // namespace nosp::spatial

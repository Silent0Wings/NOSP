#include "nosp/camera/CameraPathScript.hpp"

#include "nosp/camera/OrbitRig.hpp"

#include <algorithm>
#include <cmath>

namespace nosp::camera {
namespace {

constexpr double kPi = 3.14159265358979323846;
constexpr double kDegToRad = kPi / 180.0;

/// splitmix64 finalizer: stateless 64-bit -> 64-bit bijective hash. Paths derive
/// every pseudo-random quantity from (seed, index) hashes so any frame can be
/// evaluated independently with no generator state (determinism contract).
std::uint64_t Hash64(std::uint64_t x) noexcept {
    x += 0x9E3779B97F4A7C15ull;
    x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9ull;
    x = (x ^ (x >> 27)) * 0x94D049BB133111EBull;
    return x ^ (x >> 31);
}

/// Uniform double in [0, 1) from the top 53 bits of a hash.
double Uniform01(std::uint64_t h) noexcept {
    return static_cast<double>(h >> 11) * (1.0 / 9007199254740992.0);
}

/// Uniform double in [-1, 1).
double UniformS1(std::uint64_t h) noexcept {
    return 2.0 * Uniform01(h) - 1.0;
}

Vector3 BoundsCenter(const BoundingBox& b) noexcept {
    return { (b.min.x + b.max.x) * 0.5f,
             (b.min.y + b.max.y) * 0.5f,
             (b.min.z + b.max.z) * 0.5f };
}

/// Assemble a look-at-center camera from spherical angles (degrees, Y-up).
Camera3D MakeCamera(Vector3 center, float radius, float azDeg, float elDeg, float fovyDeg) noexcept {
    const Vector3 offset = OrbitRig::SphericalToCartesian(radius,
                                                          static_cast<float>(azDeg * kDegToRad),
                                                          static_cast<float>(elDeg * kDegToRad),
                                                          true);
    Camera3D cam{};
    cam.position = { center.x + offset.x, center.y + offset.y, center.z + offset.z };
    cam.target = center;
    cam.up = { 0.0f, 1.0f, 0.0f };
    cam.fovy = fovyDeg;
    cam.projection = CAMERA_PERSPECTIVE;
    return cam;
}

/// SlowOrbit: inspection turntable. One full azimuth revolution over the path
/// duration at fixed elevation and the auto-fit radius.
Camera3D FrameSlowOrbit(Vector3 center, float r0, const PathScriptConfig& cfg, double t) noexcept {
    const double duration = cfg.durationSec > 0.0f ? static_cast<double>(cfg.durationSec) : 1.0;
    const double azDeg = 360.0 * (t / duration);
    return MakeCamera(center, r0, static_cast<float>(azDeg), 20.0f, cfg.fovyDeg);
}

/// FlyThrough: radial zoom through concentric shells. Fixed azimuth/elevation;
/// the radius oscillates in log space between 0.35*R0 and 2.5*R0 for 3 cycles,
/// starting and ending at the innermost shell.
Camera3D FrameFlyThrough(Vector3 center, float r0, const PathScriptConfig& cfg, double t) noexcept {
    const double duration = cfg.durationSec > 0.0f ? static_cast<double>(cfg.durationSec) : 1.0;
    constexpr double kCycles = 3.0;
    constexpr double kInnerScale = 0.35;
    constexpr double kOuterScale = 2.5;
    const double u = 0.5 * (1.0 - std::cos(2.0 * kPi * kCycles * t / duration)); // 0..1..0
    const double rMin = kInnerScale * r0;
    const double rMax = kOuterScale * r0;
    const double radius = rMin * std::pow(rMax / rMin, u);
    return MakeCamera(center, static_cast<float>(radius), 30.0f, 15.0f, cfg.fovyDeg);
}

/// SubpixelJitter: resting pose plus deterministic sub-pixel noise. Position
/// jitter is +/- 2e-4 * R0 per axis; look jitter is +/- 0.05 degrees per axis,
/// applied by offsetting the target inside the plane perpendicular to the
/// forward vector so the deviation is angular (not a re-aim at the center).
Camera3D FrameSubpixelJitter(Vector3 center, float r0, const PathScriptConfig& cfg,
                             std::uint32_t frameIndex) noexcept {
    Camera3D cam = MakeCamera(center, r0, 45.0f, 25.0f, cfg.fovyDeg);

    const std::uint64_t base = Hash64(cfg.seed ^ (static_cast<std::uint64_t>(frameIndex) * 0xD1B54A32D192ED03ull));
    const double jpx = UniformS1(Hash64(base ^ 0x01ull));
    const double jpy = UniformS1(Hash64(base ^ 0x02ull));
    const double jpz = UniformS1(Hash64(base ^ 0x03ull));
    const double jlx = UniformS1(Hash64(base ^ 0x04ull));
    const double jly = UniformS1(Hash64(base ^ 0x05ull));

    const double posAmp = 2.0e-4 * static_cast<double>(r0);
    cam.position.x += static_cast<float>(jpx * posAmp);
    cam.position.y += static_cast<float>(jpy * posAmp);
    cam.position.z += static_cast<float>(jpz * posAmp);

    // Forward / right / up basis at the jittered position.
    const double fx = static_cast<double>(center.x) - cam.position.x;
    const double fy = static_cast<double>(center.y) - cam.position.y;
    const double fz = static_cast<double>(center.z) - cam.position.z;
    const double dist = std::sqrt(fx * fx + fy * fy + fz * fz);
    if (dist > 1e-12) {
        const double nx = fx / dist, ny = fy / dist, nz = fz / dist;
        // right = normalize(cross(forward, worldUp)); worldUp = (0, 1, 0)
        double rx = -nz, ry = 0.0, rz = nx;
        const double rl = std::sqrt(rx * rx + ry * ry + rz * rz);
        if (rl > 1e-12) {
            rx /= rl; rz /= rl;
            // up = cross(right, forward)
            const double ux = ry * nz - rz * ny;
            const double uy = rz * nx - rx * nz;
            const double uz = rx * ny - ry * nx;
            constexpr double kLookJitterRad = 0.05 * kDegToRad;
            const double ox = jlx * std::tan(kLookJitterRad) * dist;
            const double oy = jly * std::tan(kLookJitterRad) * dist;
            cam.target.x = static_cast<float>(static_cast<double>(center.x) + ox * rx + oy * ux);
            cam.target.y = static_cast<float>(static_cast<double>(center.y) + ox * ry + oy * uy);
            cam.target.z = static_cast<float>(static_cast<double>(center.z) + ox * rz + oy * uz);
        }
    }
    return cam;
}

/// FastFlick: sudden pans. Holds of 0.6 s on deterministic sphere directions
/// connected by 0.15 s smoothstep slews. The direction sequence is hash-driven
/// (azimuth in [0, 360), elevation in [-35, 35]); azimuth deltas wrap the short
/// way around the circle.
Camera3D FrameFastFlick(Vector3 center, float r0, const PathScriptConfig& cfg, double t) noexcept {
    constexpr double kHoldSec = 0.6;
    constexpr double kSlewSec = 0.15;
    constexpr double kPeriod = kHoldSec + kSlewSec;

    const auto directionOf = [&cfg](std::uint64_t segment, double& azDeg, double& elDeg) {
        const std::uint64_t h = Hash64(cfg.seed ^ (segment * 0x9E3779B97F4A7C15ull));
        azDeg = 360.0 * Uniform01(Hash64(h ^ 0xA5A5A5A5A5A5A5A5ull));
        elDeg = -35.0 + 70.0 * Uniform01(Hash64(h ^ 0x5A5A5A5A5A5A5A5Aull));
    };

    const auto segment = static_cast<std::uint64_t>(std::floor(t / kPeriod));
    const double u = t - static_cast<double>(segment) * kPeriod;

    double az0 = 0.0, el0 = 0.0, az1 = 0.0, el1 = 0.0;
    directionOf(segment, az0, el0);

    double azDeg = az0;
    double elDeg = el0;
    if (u >= kHoldSec) {
        directionOf(segment + 1, az1, el1);
        double dAz = az1 - az0;
        dAz -= 360.0 * std::floor((dAz + 180.0) / 360.0); // wrap to [-180, 180)
        const double w01 = (u - kHoldSec) / kSlewSec;
        const double w = w01 * w01 * (3.0 - 2.0 * w01); // smoothstep
        azDeg = az0 + dAz * w;
        elDeg = el0 + (el1 - el0) * w;
    }
    return MakeCamera(center, r0, static_cast<float>(azDeg), static_cast<float>(elDeg), cfg.fovyDeg);
}

} // namespace

bool ParsePathKind(std::string_view name, PathKind& out) noexcept {
    if (name == "slow_orbit")     { out = PathKind::SlowOrbit;     return true; }
    if (name == "fly_through")    { out = PathKind::FlyThrough;    return true; }
    if (name == "subpixel_jitter"){ out = PathKind::SubpixelJitter; return true; }
    if (name == "fast_flick")     { out = PathKind::FastFlick;     return true; }
    return false;
}

std::string_view PathKindName(PathKind kind) noexcept {
    switch (kind) {
    case PathKind::SlowOrbit:      return "slow_orbit";
    case PathKind::FlyThrough:     return "fly_through";
    case PathKind::SubpixelJitter: return "subpixel_jitter";
    case PathKind::FastFlick:      return "fast_flick";
    }
    return "unknown";
}

std::uint32_t PathFrameCount(const PathScriptConfig& config) noexcept {
    if (!(config.hz > 0.0f) || !(config.durationSec > 0.0f)) {
        return 1;
    }
    const double frames = std::floor(static_cast<double>(config.hz) * config.durationSec + 0.5);
    if (frames < 1.0) {
        return 1;
    }
    constexpr double kMax = static_cast<double>(UINT32_MAX);
    return static_cast<std::uint32_t>(frames > kMax ? kMax : frames);
}

PathFrame GeneratePathFrame(const BoundingBox& bounds,
                            const PathScriptConfig& config,
                            std::uint32_t frameIndex) noexcept {
    const std::uint32_t count = PathFrameCount(config);
    const std::uint32_t i = frameIndex % count;

    const Vector3 center = BoundsCenter(bounds);
    const float r0 = OrbitRig::AutoRadius(bounds, config.fovyDeg, config.fitMargin);
    const double t = config.hz > 0.0f ? static_cast<double>(i) / config.hz : 0.0;

    PathFrame frame{};
    frame.t = static_cast<float>(t);
    switch (config.kind) {
    case PathKind::SlowOrbit:      frame.camera = FrameSlowOrbit(center, r0, config, t); break;
    case PathKind::FlyThrough:     frame.camera = FrameFlyThrough(center, r0, config, t); break;
    case PathKind::SubpixelJitter: frame.camera = FrameSubpixelJitter(center, r0, config, i); break;
    case PathKind::FastFlick:      frame.camera = FrameFastFlick(center, r0, config, t); break;
    }
    return frame;
}

std::vector<PathFrame> GeneratePath(const BoundingBox& bounds, const PathScriptConfig& config) {
    const std::uint32_t count = PathFrameCount(config);
    std::vector<PathFrame> frames;
    frames.reserve(count);
    for (std::uint32_t i = 0; i < count; ++i) {
        frames.push_back(GeneratePathFrame(bounds, config, i));
    }
    return frames;
}

CameraPoseRecord MakePoseRecord(const Camera3D& cam, std::uint32_t id) noexcept {
    CameraPoseRecord rec{};
    rec.posX = cam.position.x;
    rec.posY = cam.position.y;
    rec.posZ = cam.position.z;
    rec.fov = cam.fovy;
    rec.viewpointId = id;

    const double dx = double(cam.target.x) - double(cam.position.x);
    const double dy = double(cam.target.y) - double(cam.position.y);
    const double dz = double(cam.target.z) - double(cam.position.z);
    const double len = std::sqrt(dx * dx + dy * dy + dz * dz);
    double ux = 0.0, uy = 0.0, uz = -1.0;
    if (len > 1e-12) {
        ux = dx / len;
        uy = dy / len;
        uz = dz / len;
    }

    const double yaw = std::atan2(uz, ux);
    const double sy = std::max(-1.0, std::min(1.0, uy));
    const double pitch = std::asin(sy);

    const double cy = std::cos(yaw * 0.5);
    const double wy = std::sin(yaw * 0.5);
    const double cp = std::cos(pitch * 0.5);
    const double sp = std::sin(pitch * 0.5);

    // q = Ry(yaw) * Rx(pitch) = (cy*cp, cy*sp, wy*cp, -wy*sp)
    double w = cy * cp;
    double x = cy * sp;
    double y = wy * cp;
    double z = -wy * sp;
    if (w < 0.0) { // canonical hemisphere: qw >= 0
        w = -w; x = -x; y = -y; z = -z;
    }

    rec.rotW = float(w);
    rec.rotX = float(x);
    rec.rotY = float(y);
    rec.rotZ = float(z);
    return rec;
}

} // namespace nosp::camera

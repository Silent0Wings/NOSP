#include "nosp/spatial/PathRaySet.hpp"

#include "nosp/camera/ViewpointMetricProfiler.hpp"
#include "nosp/spatial/DatasetProvenance.hpp" // ComputeSha256Hex
#include "nosp/spatial/PathPerturber.hpp"     // HalfFramePath

#include <array>
#include <bit>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {

namespace {

/// GenerateRayGrid clamps M to this range; values outside it are refused here
/// instead, so a fingerprint always names the grid that was really traced.
constexpr std::uint32_t kMinGridResolution = 16;
constexpr std::uint32_t kMaxGridResolution = 128;

/// Jitter seed of frame `frame` in Jitter mode (PathRaySet.hpp). Never 0: a 0
/// seed means pixel centres, and a jittered frame must differ from its Train frame.
std::uint32_t JitterSeedOfFrame(std::uint32_t seed, std::uint32_t frame) {
    const std::uint32_t s = seed * 0x9E3779B1u + frame + 1u;
    return s != 0u ? s : 1u; // wrap to 0 is practically unreachable; keep the guarantee anyway
}

/// Appends a 32-bit value in little-endian byte order (canonical, host-independent).
void AppendU32(std::vector<std::uint8_t>& bytes, std::uint32_t v) {
    // resize + index rather than push_back: GCC 14 reports a false
    // -Wfree-nonheap-object on the inlined push_back reallocation path.
    const std::size_t at = bytes.size();
    bytes.resize(at + 4);
    for (std::size_t i = 0; i < 4; ++i)
        bytes[at + i] = static_cast<std::uint8_t>((v >> (8 * i)) & 0xFFu);
}

void AppendF32(std::vector<std::uint8_t>& bytes, float v) {
    AppendU32(bytes, std::bit_cast<std::uint32_t>(v));
}

void AppendVec3(std::vector<std::uint8_t>& bytes, const Vector3& v) {
    AppendF32(bytes, v.x);
    AppendF32(bytes, v.y);
    AppendF32(bytes, v.z);
}

/// Decodes one lowercase or uppercase hex digit; returns 0xFF for anything else.
std::uint8_t HexNibble(char c) {
    if (c >= '0' && c <= '9') return static_cast<std::uint8_t>(c - '0');
    if (c >= 'a' && c <= 'f') return static_cast<std::uint8_t>(c - 'a' + 10);
    if (c >= 'A' && c <= 'F') return static_cast<std::uint8_t>(c - 'A' + 10);
    return 0xFFu;
}

/// SHA-256 of `bytes`, decoded from ComputeSha256Hex's hex digest into `out`.
bool DigestInto(const std::vector<std::uint8_t>& bytes, std::array<std::uint8_t, 32>& out) {
    const std::string hex = ComputeSha256Hex(std::span<const std::uint8_t>(bytes.data(), bytes.size()));
    if (hex.size() != 64) return false;
    for (std::size_t i = 0; i < 32; ++i) {
        const std::uint8_t hi = HexNibble(hex[2 * i]);
        const std::uint8_t lo = HexNibble(hex[2 * i + 1]);
        out[i] = static_cast<std::uint8_t>((hi << 4) | lo);
    }
    return true;
}

} // namespace

bool PathRaySet::Build(std::span<const camera::OrbitPose> poses, const PathRayConfig& cfg,
                       const std::string& poseSha256Hex, PathRaySet& out, std::string& err) {
    out = PathRaySet{}; // refusal leaves `out` empty

    if (cfg.gridResolution < kMinGridResolution || cfg.gridResolution > kMaxGridResolution) {
        err = "path ray set: grid resolution " + std::to_string(cfg.gridResolution) + " outside [16, 128]";
        return false;
    }
    if (cfg.mode != PathRayMode::Train && cfg.mode != PathRayMode::HalfFrame &&
        cfg.mode != PathRayMode::Jitter) {
        err = "path ray set: unknown mode";
        return false;
    }
    if (poses.empty()) {
        err = "path ray set: empty path";
        return false;
    }
    if (poses.size() > static_cast<std::size_t>(std::numeric_limits<std::uint32_t>::max())) {
        err = "path ray set: too many poses";
        return false;
    }

    // Frame source: the nominal poses, or the F - 1 HalfFramePath midpoints.
    std::vector<camera::OrbitPose> halfFrames;
    std::span<const camera::OrbitPose> frames = poses;
    if (cfg.mode == PathRayMode::HalfFrame) {
        if (poses.size() < 2) {
            err = "path ray set: HalfFrame mode needs at least 2 poses";
            return false;
        }
        halfFrames = HalfFramePath(poses);
        if (halfFrames.empty()) {
            err = "path ray set: HalfFramePath produced no frames";
            return false;
        }
        frames = halfFrames;
    }

    const std::uint32_t grid = cfg.gridResolution;
    const std::size_t perFrame = static_cast<std::size_t>(grid) * grid;
    const std::size_t frameCount = frames.size();

    // One scratch grid reused for every frame; the batch is appended to rays_.
    std::vector<Ray> scratch;
    scratch.reserve(perFrame);
    out.rays_.reserve(frameCount * perFrame);
    for (std::size_t f = 0; f < frameCount; ++f) {
        const std::uint32_t jitterSeed =
            (cfg.mode == PathRayMode::Jitter) ? JitterSeedOfFrame(cfg.seed, static_cast<std::uint32_t>(f)) : 0u;
        camera::ViewpointMetricProfiler::GenerateRayGrid(frames[f].camera, grid, cfg.aspectRatio, scratch,
                                                         jitterSeed);
        if (scratch.size() != perFrame) {
            out = PathRaySet{};
            err = "path ray set: frame " + std::to_string(f) + " ray grid is empty (invalid camera or aspect)";
            return false;
        }
        out.rays_.insert(out.rays_.end(), scratch.begin(), scratch.end());
    }

    out.cfg_ = cfg;
    out.frameCount_ = static_cast<std::uint32_t>(frameCount);
    out.raysPerFrame_ = static_cast<std::uint32_t>(perFrame);

    // Fingerprint over canonical little-endian bytes: pose sha text (length-prefixed),
    // config, then every ray as origin + direction float32.
    std::vector<std::uint8_t> bytes;
    bytes.reserve(4 + poseSha256Hex.size() + 4 + 4 + 1 + 4 + out.rays_.size() * 24);
    AppendU32(bytes, static_cast<std::uint32_t>(poseSha256Hex.size()));
    for (const char c : poseSha256Hex) bytes.push_back(static_cast<std::uint8_t>(c));
    AppendU32(bytes, grid);
    AppendF32(bytes, cfg.aspectRatio);
    bytes.push_back(static_cast<std::uint8_t>(cfg.mode));
    AppendU32(bytes, cfg.seed);
    for (const Ray& ray : out.rays_) {
        AppendVec3(bytes, ray.position);
        AppendVec3(bytes, ray.direction);
    }

    if (!DigestInto(bytes, out.fingerprint_)) {
        out = PathRaySet{};
        err = "path ray set: fingerprint digest has unexpected length";
        return false;
    }

    err.clear();
    return true;
}

std::span<const Ray> PathRaySet::FrameRange(std::uint32_t firstFrame, std::uint32_t frameCount) const noexcept {
    if (firstFrame > frameCount_ || frameCount > frameCount_ - firstFrame) return {};
    const std::size_t begin = static_cast<std::size_t>(firstFrame) * raysPerFrame_;
    const std::size_t length = static_cast<std::size_t>(frameCount) * raysPerFrame_;
    return std::span<const Ray>(rays_.data() + begin, length);
}

} // namespace nosp::spatial

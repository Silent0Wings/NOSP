#pragma once

// Per-frame camera ray batches for a camera path (plan_path_specialized_partition.md
// Stage 1 Item 1; reused by plan_path_segment_swap_scheduler.md). Every frame
// contributes the labeler's M x M camera ray grid
// (camera::ViewpointMetricProfiler::GenerateRayGrid), stored contiguously, so the
// rays of a frame range (one swap segment) are one span.
//
// Modes (D4 held-out definition):
//   Train      the frame poses, no jitter
//   HalfFrame  the HalfFramePath midpoints (F - 1 frames), no jitter
//   Jitter     the frame poses with GenerateRayGrid jitterSeed = seed * 0x9E3779B1 + f + 1
//              (never 0, so a jittered frame never equals its Train frame)

#include "nosp/camera/OrbitRig.hpp"

#include <array>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

namespace nosp::spatial {

enum class PathRayMode : std::uint8_t { Train = 0, HalfFrame = 1, Jitter = 2 };

struct PathRayConfig {
    std::uint32_t gridResolution = 64;  ///< M (GenerateRayGrid clamps to [16, 128]; other values refused)
    float aspectRatio = 1.0f;
    PathRayMode mode = PathRayMode::Train;
    std::uint32_t seed = 0;             ///< Jitter mode only
};

class PathRaySet {
public:
    /// Builds the ray batches. `poseSha256Hex` (64 hex chars, or empty for an
    /// in-memory path) is folded into the fingerprint. False with `err` (and
    /// `out` empty) for an empty path, a HalfFrame path with < 2 poses, a
    /// gridResolution outside [16, 128], or a frame whose grid comes back empty.
    [[nodiscard]] static bool Build(std::span<const camera::OrbitPose> poses, const PathRayConfig& cfg,
                                    const std::string& poseSha256Hex, PathRaySet& out, std::string& err);

    [[nodiscard]] std::uint32_t FrameCount() const noexcept { return frameCount_; }
    [[nodiscard]] std::uint32_t RaysPerFrame() const noexcept { return raysPerFrame_; }
    [[nodiscard]] std::span<const Ray> Rays() const noexcept { return rays_; }

    /// Rays of frames [firstFrame, firstFrame + frameCount). Empty when out of range.
    [[nodiscard]] std::span<const Ray> FrameRange(std::uint32_t firstFrame, std::uint32_t frameCount) const noexcept;

    /// Equal frame weight 1 / F (D2).
    [[nodiscard]] double FrameWeight() const noexcept { return frameCount_ ? 1.0 / double(frameCount_) : 0.0; }

    [[nodiscard]] const PathRayConfig& Config() const noexcept { return cfg_; }

    /// SHA-256 over the pose sha256 text, the config (M, aspect bits, mode, seed)
    /// and the canonical bytes of every ray (origin, direction as float32).
    [[nodiscard]] std::array<std::uint8_t, 32> Fingerprint() const noexcept { return fingerprint_; }

private:
    std::vector<Ray> rays_;
    std::uint32_t frameCount_ = 0;
    std::uint32_t raysPerFrame_ = 0;
    PathRayConfig cfg_{};
    std::array<std::uint8_t, 32> fingerprint_{};
};

} // namespace nosp::spatial
